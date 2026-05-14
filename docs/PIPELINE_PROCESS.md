# Traffic Video AI - Pipeline Process (Step-by-Step)

## End-to-End Data Flow

```
511NY Camera API ──> Capture Snapshot ──> Snowflake Stage ──> Cortex AI ──> Dashboards + Slack
NYCTRAFFICIMAGES ──────────────────────────────────────────────────────────> Dashboards (maps)
```

## Data Sources

| Source | Table | Records | Coverage |
|--------|-------|---------|----------|
| 511NY API (live) | TRAFFIC_CAMERAS_511NY | 200+ cameras | Statewide NY |
| NYC Images (batch) | NYCTRAFFICIMAGES | 1,344 images / 371 cameras | NYC (Manhattan, Bronx, bridges) |

Both sources provide GPS coordinates and are displayed together on dashboard maps
(511NY as density-colored dots, NYC as cyan dots).

---

## Step 1: Camera Discovery

**Source:** 511NY Public Traffic Camera API  
**Action:** Fetch list of all active traffic cameras in New York State

```
GET https://511ny.org/api/getcameras?key={API_KEY}&format=json
```

**Output:** JSON array of ~200+ cameras with:
- `ID` — Unique camera identifier (e.g., `Skyline-10012`)
- `Name` — Human-readable location
- `VideoUrl` — HLS stream URL (`.m3u8` playlist)
- `Latitude` / `Longitude` — GPS coordinates
- `RoadwayName` — Road name (e.g., `NY 33`, `I-90`)
- `DirectionOfTravel` — Camera facing direction

**Rate limit:** 10 calls per 60 seconds

---

## Step 2: Video/Snapshot Capture

**Tool:** OpenCV (`cv2.VideoCapture`) — pure Python, no ffmpeg binary needed  
**Action:** Connect to HLS stream and capture a single JPEG frame

```python
cap = cv2.VideoCapture(video_url)
ret, frame = cap.read()
_, jpeg_bytes = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
```

**Output:** JPEG image (typically 20-80KB per frame)  
**Timeout:** 15 seconds max connection wait  
**Naming:** `traffic_{camera_id}_{timestamp}.jpg`

---

## Step 3: Upload to Snowflake Stage

**Target:** `@DEMO.DEMO.VIDEOS` (internal stage, SSE encrypted, directory enabled)  
**Action:** PUT the JPEG/MP4 file to Snowflake internal stage

```sql
PUT file:///tmp/traffic_Skyline-10012_20260512.jpg @DEMO.DEMO.VIDEOS
    AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
```

**Why internal stage:**
- Server-side encryption required for Cortex AI `TO_FILE()`
- No egress costs (data stays in Snowflake)
- `DIRECTORY()` function for file metadata queries

---

## Step 4: Insert Metadata Record

**Target:** `DEMO.DEMO.TRAFFIC_CAMERAS_511NY` and `DEMO.DEMO.TRAFFIC_VIDEOS`  
**Action:** MERGE camera metadata (upsert), INSERT video record with `status='pending'`

```sql
MERGE INTO DEMO.DEMO.TRAFFIC_CAMERAS_511NY AS tgt
USING (...) AS src ON tgt.camera_id = src.camera_id
WHEN MATCHED THEN UPDATE SET ...
WHEN NOT MATCHED THEN INSERT ...;

INSERT INTO DEMO.DEMO.TRAFFIC_VIDEOS
    (video_id, camera_id, camera_name, filename, ...)
VALUES (..., 'pending', CURRENT_TIMESTAMP());
```

---

## Step 5: Cortex AI Analysis

**Model:** `gemini-3.1-pro` (video-native multimodal, 1M token context)  
**Action:** Call stored procedure that invokes `AI_COMPLETE` with the staged file

```sql
CALL DEMO.DEMO.ANALYZE_TRAFFIC_VIDEO('traffic_Skyline-10012_20260512.jpg');
```

**Under the hood:**
```sql
SELECT AI_COMPLETE(
    'gemini-3.1-pro',
    'You are a traffic analyst. Analyze this image...',
    TO_FILE('@DEMO.DEMO.VIDEOS', :filename),
    {},
    { 'type': 'json', 'schema': { ... } }
);
```

**AI Output (structured JSON):**
- `traffic_density` — low / moderate / heavy / gridlock
- `vehicle_count` — integer count of visible vehicles
- `vehicle_types` — car, truck, bus, motorcycle, bicycle
- `incidents_detected` — boolean
- `incident_description` — text if incident found
- `road_conditions` — dry / wet / snowy / icy
- `weather_conditions` — clear / rain / snow / fog
- `lane_usage` — description of lane utilization
- `summary` — natural language 2-3 sentence description

**The procedure updates** `TRAFFIC_VIDEOS` with AI results and sets `status='completed'`.

---

## Step 6: Slack Notification

**Target:** `#edge-alerts` Slack channel  
**Action:** Send Block Kit message with analysis summary and snapshot image

```json
{
  "blocks": [
    { "type": "header", "text": "Traffic Video Analyzed" },
    { "type": "section", "text": "Camera: NY 33 at Northampton St\nDensity: moderate\nVehicles: 12" },
    { "type": "image", "image_url": "<presigned_url>", "alt_text": "snapshot" }
  ]
}
```

**Image delivery:** `GET_PRESIGNED_URL(@DEMO.DEMO.VIDEOS, filename, 3600)` generates
a temporary S3 URL accessible by Slack for 1 hour.

---

## Step 7: Dashboard Presentation

### Streamlit (Local + Snowflake)
- Interactive pydeck map with clickable camera locations
- Real-time metrics (total videos, vehicles, incidents)
- Camera detail panel with latest AI analysis
- Trigger ad-hoc analysis from the UI

### React App (Vite + TypeScript)
- MapLibre-based interactive camera map
- Auto-refreshing analysis feed (60s interval)
- Slide-in detail panels
- FastAPI backend serving Snowflake data

### Cortex Search
- Natural language queries over all video analysis text
- Service: `TRAFFIC_VIDEO_SEARCH`
- Query: "Show me cameras with heavy traffic on I-90"

---

## Step 8: Automated Alerting

**Snowflake Alert:** `TRAFFIC_VIDEO_INCIDENT_ALERT`  
**Schedule:** Every 5 minutes  
**Condition:** Any new video with `incidents_detected = TRUE` in last 6 minutes

```sql
CREATE OR REPLACE ALERT DEMO.DEMO.TRAFFIC_VIDEO_INCIDENT_ALERT
    WAREHOUSE = INGEST
    SCHEDULE = '5 MINUTE'
    IF (EXISTS (
        SELECT 1 FROM DEMO.DEMO.TRAFFIC_VIDEOS
        WHERE incidents_detected = TRUE
          AND capture_timestamp > DATEADD('minute', -6, CURRENT_TIMESTAMP())
    ))
    THEN CALL SYSTEM$SEND_SNOWFLAKE_NOTIFICATION(...);
```

---

## Deployment Options

| Method | Best For |
|--------|----------|
| `./manage.sh run` | Local development (Python script) |
| `./manage.sh run-dashboard` | Local Streamlit dashboard |
| `./manage.sh run-react` | Local React app |
| Snowflake OpenFlow | Production (CaptureTrafficVideo processor) |
| Snowflake Task + Procedure | Serverless scheduled analysis |

---

## Technology Stack

| Layer | Technology | Why |
|-------|-----------|-----|
| Camera API | 511NY REST API | Free, real-time, 200+ cameras |
| Capture | OpenCV (Python) | Pure Python, no binaries, cross-platform |
| Storage | Snowflake Internal Stage | SSE encryption, Cortex AI compatible |
| AI | Cortex AI `gemini-3.1-pro` | Video-native, structured JSON output |
| Search | Cortex Search Service | Natural language over analysis text |
| Alerts | Snowflake Alerts | Serverless, 5-min schedule |
| Notifications | Slack Webhooks | Real-time team alerts |
| Dashboards | Streamlit + React | Interactive maps, auto-refresh |
| Orchestration | OpenFlow (NiFi 2.x) | Visual flow, scheduled, scalable |
| Build | hatch-datavolo-nar | Official NiFi Python NAR builder |
