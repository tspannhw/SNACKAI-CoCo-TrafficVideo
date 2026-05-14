# Traffic Video AI - Snowflake Summit 2026
## 50-Slide Presentation

Template: https://docs.google.com/presentation/d/1XSvBgsXFbbn8idGt3Adhs_4iboiTJZu1XPSmNHCeROs

---

### Slide 1: Title

**Traffic Video AI Analysis System**

Real-Time Traffic Intelligence with Snowflake Cortex AI + OpenFlow

Timothy Spann | Snowflake Summit 2026

---

### Slide 2: About the Speaker

- Timothy Spann — Senior Solutions Engineer, Snowflake
- Apache NiFi committer, streaming data specialist
- github.com/tspannhw
- Focus: Real-time data pipelines, AI/ML integration, edge computing

---

### Slide 3: Agenda

1. The Problem (slides 4-6)
2. Solution Architecture (slides 7-12)
3. Data Sources (slides 13-17)
4. OpenFlow Integration (slides 18-23)
5. Cortex AI Deep Dive (slides 24-29)
6. Dashboards & Visualization (slides 30-36)
7. Alerting & Monitoring (slides 37-40)
8. Security & Governance (slides 41-43)
9. Lessons Learned (slides 44-47)
10. Future Roadmap (slides 48-50)

---

### Slide 4: The Problem

- 200+ live traffic cameras streaming 24/7 across New York State
- 371 NYC-specific camera feeds with AI image analysis
- Manual monitoring is impossible at scale
- Incidents go undetected for minutes — secondary crashes happen
- No structured data from raw video/image feeds

---

### Slide 5: Business Impact

- **Secondary crashes**: 20-30% of highway fatalities
- **Congestion cost**: $87B+ annually in the US (INRIX 2023)
- **Response time**: Each minute of delay increases severity
- **Insurance**: Real-time data reduces claim processing time 40%

**Opportunity**: Automated AI analysis turns cameras into intelligent sensors

---

### Slide 6: Goal

Transform passive traffic cameras into an **active intelligence network**:

- Detect incidents in real-time (< 5 minutes)
- Quantify traffic conditions (density, vehicle counts, types)
- Alert operations teams via Slack
- Provide searchable history via natural language queries
- Zero additional hardware — just software + AI

---

### Slide 7: Architecture Overview

```
511NY API → OpenFlow → Snowflake Stage → Cortex AI → Dashboards + Alerts
```

- **Source:** 511NY + NYC traffic camera APIs
- **Capture:** OpenCV pure-Python snapshot
- **Storage:** Snowflake internal stage (SSE)
- **AI:** Cortex AI gemini-3.1-pro
- **Output:** Structured JSON + Slack alerts + dashboards

---

### Slide 8: End-to-End Data Flow

| Step | Action | Technology |
|------|--------|-----------|
| 1 | Discover cameras | 511NY REST API |
| 2 | Capture snapshot | OpenCV VideoCapture |
| 3 | Upload to stage | Snowflake PUT |
| 4 | Record metadata | SQL MERGE/INSERT |
| 5 | AI analysis | Cortex AI gemini-3.1-pro |
| 6 | Notify | Slack webhook |
| 7 | Present | Streamlit / React |
| 8 | Alert | Snowflake Alert |

---

### Slide 9: Snowflake Components Used

- **Internal Stage** — SSE-encrypted video/image storage
- **AI_COMPLETE** — Multimodal AI inference
- **TO_FILE** — Reference stage files in AI prompts
- **Stored Procedures** — Encapsulate analysis logic
- **Cortex Search** — Natural language queries
- **Alerts** — Automated incident detection
- **GET_PRESIGNED_URL** — Temporary public URLs for Slack

---

### Slide 10: Why Snowflake for Video AI?

| Traditional | Snowflake Approach |
|-------------|-------------------|
| Separate object storage | Internal stage (TO_FILE) |
| Deploy ML model | AI_COMPLETE (managed) |
| Build API gateway | Stored procedures |
| Provision search cluster | Cortex Search (managed) |
| Configure alerting | Snowflake Alerts (serverless) |

**Result:** 90% less infrastructure to manage

---

### Slide 11: Technology Stack

| Layer | Technology | Why |
|-------|-----------|-----|
| Camera API | 511NY REST API | Free, real-time, 500+ cameras |
| Capture | OpenCV (Python) | Pure Python, no binaries |
| Storage | Snowflake Stage | SSE, Cortex AI compatible |
| AI | Cortex AI gemini-3.1-pro | Video-native multimodal |
| Search | Cortex Search | NL queries over analysis |
| Orchestration | OpenFlow (NiFi 2.x) | Visual, scheduled, scalable |
| Dashboards | Streamlit + React | Interactive, real-time |
| Build | hatch-datavolo-nar | Official NAR packaging |

---

### Slide 12: Cost Model

| Operation | Cost | Frequency |
|-----------|------|-----------|
| AI analysis (per image) | ~$0.01-0.05 | Per camera per cycle |
| Cortex Search query | ~$0.005 | Per user query |
| INGEST warehouse (XS) | ~$2/hour active | Only during analysis |
| Stage storage | Standard rates | ~50KB per snapshot |

**Estimate:** $5-15/day for 200 cameras analyzed every 5 minutes

---

### Slide 13: Data Source — 511NY API

- **Endpoint:** `GET /api/getcameras?key={key}&format=json`
- **Coverage:** 200+ cameras across New York State
- **Data:** Camera ID, Name, HLS stream URL, GPS coordinates, roadway
- **Rate limit:** 10 calls per 60 seconds
- **Cost:** Free developer API key

---

### Slide 14: Data Source — NYCTRAFFICIMAGES

- **Table:** `DEMO.DEMO.NYCTRAFFICIMAGES`
- **Records:** 1,344 analyzed images from 371 NYC cameras
- **Coverage:** Manhattan, Bronx, bridges, major highways
- **AI fields:** traffic_conditions (JSON), road_features (JSON), image_text
- **Location:** GPS coordinates for every camera
- **Timespan:** June 2025 — May 2026

---

### Slide 15: NYC Data — Sample Analysis

```json
{
  "movement": "Flowing normally",
  "vehicle_types": ["Cars", "SUVs", "Taxis"],
  "volume": "Light to moderate",
  "road_features": {
    "bike_lanes": "Red painted bike lanes",
    "crosswalks": "Visible zebra crossings",
    "lanes": "Multiple lanes"
  }
}
```

Camera: 1 Avenue @ 124 Street, Manhattan

---

### Slide 16: Combined Coverage Map

- **Blue dots:** 511NY cameras (upstate NY, thruways, bridges)
- **Cyan dots:** NYC traffic images (Manhattan streets, avenues)
- **Together:** 500+ camera locations across entire state
- Interactive pydeck/React maps with click-to-detail
- Color-coded by traffic density

---

### Slide 17: Data Schema Comparison

| Field | 511NY Videos | NYC Images |
|-------|-------------|------------|
| Camera ID | camera_id | VIDEOID |
| Location | lat/lng (FLOAT) | lat/lng (VARCHAR→FLOAT) |
| AI Output | ai_summary | image_text (JSON) |
| Traffic | traffic_density enum | traffic_conditions JSON |
| Capture | video/snapshot | snapshot only |
| Source | HLS stream capture | Pre-captured images |

---

### Slide 18: Snowflake OpenFlow

- NiFi 2.x managed service inside Snowflake
- No infrastructure to manage
- Visual flow design in browser
- Python processor support (Medium/Large runtime)
- Auto-scaling, secure by default

---

### Slide 19: CaptureTrafficVideo Processor

- **Type:** FlowFileTransform (NiFi 2.x Python API)
- **Input:** JSON camera metadata
- **Output:** JPEG snapshot binary + attributes
- **Dependencies:** `opencv-python-headless` (PyPI runtime install)
- **Version:** 1.1.0
- **NAR size:** 4KB (no bundled deps)

---

### Slide 20: Building the NAR

```bash
# Install build tools
pip install hatch hatch-datavolo-nar

# Build
cd scripts/nifi/openflow
hatch build --target nar

# Output: dist/com.snowflake.trafficvideo-1.1.0.nar (4KB)
```

Key: dependencies NOT bundled — platform mismatch (macOS dev → Linux runtime)

---

### Slide 21: NAR Packaging Lessons

| Issue | Root Cause | Fix |
|-------|-----------|-----|
| "Missing MANIFEST entry" | Unix LF line endings | CRLF + first zip entry |
| "Missing dependency values" | Partial Nar-Dependency-* | All 3 or none |
| numpy ImportError | macOS .so on Linux | Don't bundle deps |
| "No processors discovered" | Missing class Java | Add implements declaration |

**Solution:** Use `hatch-datavolo-nar` — handles all of this correctly

---

### Slide 22: OpenFlow Runtime Requirements

- **Size:** Medium or Large (Python not supported on Small)
- **Max Python processors:** 2 (Medium) / 4 (Large)
- **EAI required:** For PyPI access (pypi.org, files.pythonhosted.org)
- **Python version:** 3.14 (as of May 2026)
- **Dependency install:** Automatic via ProcessorDetails.dependencies

---

### Slide 23: Example OpenFlow Flow

```
GenerateFlowFile (timer: 5 min)
  → InvokeHTTP (GET 511NY cameras API)
  → SplitJson ($[*])
  → EvaluateJsonPath (extract fields)
  → RouteOnAttribute (has VideoUrl)
  → CaptureTrafficVideo (snapshot)
  → PutSnowflakeStage (@DEMO.DEMO.VIDEOS)
  → ExecuteSQL (CALL ANALYZE_TRAFFIC_VIDEO)
  → InvokeHTTP (POST Slack webhook)
```

---

### Slide 24: Cortex AI — AI_COMPLETE

```sql
SELECT AI_COMPLETE(
  'gemini-3.1-pro',
  'You are a traffic analyst...',
  TO_FILE('@DEMO.DEMO.VIDEOS', :filename),
  {},
  { 'type': 'json', 'schema': {...} }
);
```

- **5 arguments:** model, prompt, file, options, output_schema
- **TO_FILE:** References staged file directly (no download needed)
- **Structured output:** JSON schema enforcement

---

### Slide 25: The Traffic Analyst Prompt

```
You are an expert traffic analyst. Analyze this traffic camera image.
Provide structured assessment of:
- Traffic density and flow
- Vehicle count by type
- Incident detection
- Road and weather conditions
- Lane utilization
Return JSON matching the provided schema.
```

**Why structured:** Eliminates post-processing, direct INSERT into Snowflake columns

---

### Slide 26: AI Output Schema

```json
{
  "traffic_density": "moderate",
  "vehicle_count": 14,
  "vehicle_types": ["sedan", "SUV", "truck", "bus"],
  "incidents_detected": false,
  "road_conditions": "dry",
  "weather_conditions": "clear",
  "congestion_level": "free_flow",
  "summary": "Moderate traffic on I-87 NB..."
}
```

17 structured fields per analysis

---

### Slide 27: Why gemini-3.1-pro?

| Model | Video | Images | Cost | Context |
|-------|-------|--------|------|---------|
| **gemini-3.1-pro** | Native | Native | Medium | 1M tokens |
| gemini-2.5-flash | No | Native | Low | 128K |
| claude-4-sonnet | No | Native | Medium | 200K |
| llama-4-maverick | No | Limited | Low | 128K |

**Only gemini-3.1-pro** supports video files directly via TO_FILE

---

### Slide 28: Stored Procedure Pattern

```sql
CREATE OR REPLACE PROCEDURE ANALYZE_TRAFFIC_VIDEO(filename VARCHAR)
RETURNS VARCHAR
LANGUAGE SQL
AS
BEGIN
  -- Call AI_COMPLETE with video/image
  -- Parse JSON response
  -- UPDATE TRAFFIC_VIDEOS with results
  -- Set processing_status = 'completed'
  RETURN :ai_response;
END;
```

Encapsulates full analysis lifecycle in one callable unit

---

### Slide 29: Batch Processing

```sql
CREATE OR REPLACE PROCEDURE ANALYZE_ALL_PENDING_VIDEOS()
-- Finds all videos with status='pending'
-- Calls ANALYZE_TRAFFIC_VIDEO for each
-- Returns count of processed videos
```

- Triggered by Streamlit UI button
- Scheduled via Snowflake Task
- Or triggered by OpenFlow after batch upload

---

### Slide 30: Streamlit Dashboard (Local)

- **PyDeck scatter map** with two layers:
  - 511NY cameras (color-coded by density)
  - NYC images (cyan dots)
- **Metrics row:** Total videos, vehicles, incidents, active cameras
- **Filters:** Traffic density, incidents-only
- **Camera selector:** Click for AI analysis detail
- **Upload:** Manual MP4/snapshot analysis

---

### Slide 31: Streamlit in Snowflake

- Same dashboard deployed natively in Snowflake
- Uses `snowflake.snowpark` session (no external connection)
- `CREATE STREAMLIT` + stage upload
- Accessible via Snowsight
- No infrastructure to manage

---

### Slide 32: React Dashboard

- **Framework:** Vite + TypeScript + Tailwind CSS
- **Map:** Custom SVG with auto-fit bounds
- **Data:** Real-time from FastAPI backend (60s refresh)
- **Features:** Click-to-detail panels, density filters, incident badges
- **NYC layer:** Cyan dots for NYCTRAFFICIMAGES cameras

---

### Slide 33: FastAPI Backend

```python
@app.get("/api/analyses")    # Video analysis records
@app.get("/api/metrics")     # Aggregated KPIs
@app.get("/api/cameras")     # Camera list
@app.get("/api/nyc-images")  # NYC traffic images
@app.get("/api/health")      # Connection status
```

- Reads from Snowflake via keypair auth
- Serves React dashboard via Vite proxy
- CORS configured for local development

---

### Slide 34: Cortex Search Integration

```sql
CREATE CORTEX SEARCH SERVICE TRAFFIC_VIDEO_SEARCH
  ON ai_summary
  WAREHOUSE = INGEST
  TARGET_LAG = '1 hour'
  AS (SELECT * FROM V_TRAFFIC_VIDEO_ANALYSIS);
```

**User query:** "Show me cameras with heavy traffic on I-90"
**Returns:** Matching analysis records ranked by relevance

---

### Slide 35: Map Visualization Design

| Feature | Streamlit | React |
|---------|-----------|-------|
| Base map | PyDeck (Carto dark) | Custom SVG |
| 511NY dots | ScatterplotLayer (density color) | Positioned divs |
| NYC dots | ScatterplotLayer (cyan) | Smaller cyan dots |
| Interaction | Tooltip + selectbox | Click → slide panel |
| Auto-center | Mean of all coordinates | Auto-fit bounds + padding |

---

### Slide 36: Dashboard Demo Screenshots

*(Insert live demo screenshots here)*

- Full map view with 500+ cameras
- Click detail panel showing AI analysis
- Metrics grid with real-time counts
- Density filter in action

---

### Slide 37: Slack Alerting

```json
{
  "blocks": [
    { "type": "header", "text": "Traffic Video Analyzed" },
    { "type": "section", "text": "Camera: ...\nDensity: heavy" },
    { "type": "image", "image_url": "<presigned_url>" }
  ]
}
```

- Webhook delivery (no bot token needed)
- Image via `GET_PRESIGNED_URL` (1-hour expiry)
- Channel: #edge-alerts

---

### Slide 38: Snowflake Alert

```sql
CREATE OR REPLACE ALERT TRAFFIC_VIDEO_INCIDENT_ALERT
  WAREHOUSE = INGEST
  SCHEDULE = '5 MINUTE'
  IF (EXISTS (
    SELECT 1 FROM TRAFFIC_VIDEOS
    WHERE incidents_detected = TRUE
      AND capture_timestamp > DATEADD('minute', -6, CURRENT_TIMESTAMP())
  ))
  THEN CALL SYSTEM$SEND_SNOWFLAKE_NOTIFICATION(...);
```

Serverless, 5-minute schedule, zero infrastructure

---

### Slide 39: Monitoring Stack

| Layer | Tool | What |
|-------|------|------|
| Pipeline | manage.sh status | Service health |
| Data | processing_status column | Pipeline state |
| Alerts | TRAFFIC_VIDEO_ALERTS table | Audit trail |
| Logs | logs/ directory | Service logs |
| Snowflake | TRAFFIC_SYSTEM_EVENTS | Event table export |
| Manual | manage.sh logs --export | Log to Snowflake |

---

### Slide 40: Presigned URL Pattern

```sql
SELECT GET_PRESIGNED_URL(
  @DEMO.DEMO.VIDEOS,
  'traffic_Skyline-10012_20260512.jpg',
  3600  -- 1 hour expiry
);
```

**Use cases:**
- Slack image blocks (webhook, no auth needed)
- Temporary public access to staged files
- Dashboard image previews

---

### Slide 41: Security Architecture

```
Authentication:
  ├── Snowflake: RSA Key-Pair (connections.toml)
  ├── 511NY API: Developer Key (env var)
  ├── Slack: Webhook URL (env var)
  └── OpenFlow: Programmatic Access Token

Data Protection:
  ├── Videos/Images: SSE on internal stage
  ├── Credentials: .env (git-ignored)
  ├── AGENTS.md: git-ignored (has webhooks)
  └── No passwords anywhere
```

---

### Slide 42: Git Security

- `.gitignore` blocks: `.env`, `*.pem`, `*.p8`, `AGENTS.md`, `of.txt`
- No Slack webhook URLs in tracked files
- Connection name (`tspann1`) is safe — just a profile reference
- Actual credentials in `~/.snowflake/connections.toml` (system file)
- All secrets via environment variables only

---

### Slide 43: Well-Architected Framework Alignment

| Pillar | Implementation |
|--------|---------------|
| **Security** | Keypair auth, SSE stage, no passwords |
| **Reliability** | MERGE idempotent, status tracking, alerts |
| **Performance** | XS warehouse, batch analysis, Cortex Search |
| **Cost** | Cheapest viable model, serverless alerts |
| **Sustainability** | Incremental processing, no redundant compute |

---

### Slide 44: Lesson — OpenFlow Python Runtime

- OpenFlow runs **Python 3.14 on Linux**
- Developer laptop: macOS arm64, Python 3.11
- **Never bundle** native `.so` files (numpy, OpenCV)
- Let `ProcessorDetails.dependencies` trigger PyPI install at runtime
- Correct wheels downloaded automatically for target platform

---

### Slide 45: Lesson — NAR Packaging

| Attempt | Error | Fix |
|---------|-------|-----|
| Shell script | "Missing MANIFEST" | Use hatch-datavolo-nar |
| Bundled deps (53MB) | numpy ImportError | Don't bundle (4KB) |
| Version 2.0.0 | "Missing dependency" | Omit Nar-Dependency-* |
| Wrong package dir | No processors found | Use src/PackageName/ layout |

**Final answer:** `hatch build --target nar` with `dependencies = []` in pyproject.toml

---

### Slide 46: Lesson — Connection Management

```python
# DON'T: snowflake.connector.connect(connection_name="x")
# (can fail with None private key on some versions)

# DO: Read connections.toml manually
config = tomllib.loads(toml_path.read_text())
conn_config = config.get("tspann1", {})
key_path = conn_config.get("private_key_path")
# Then do keypair auth explicitly
```

Always read and parse the toml yourself for reliable keypair auth

---

### Slide 47: Lesson — Slack Image Delivery

| Approach | Works? | Issue |
|----------|--------|-------|
| Incoming webhook + image block | No | Can't attach files |
| Bot token + files.upload | Deprecated | Old API |
| Presigned URL + image block | Yes | 1-hour expiry, no bot needed |

**Winner:** `GET_PRESIGNED_URL()` → Slack Block Kit `image` block

---

### Slide 48: Future — Cortex Agent

```sql
CREATE CORTEX AGENT traffic_analyst
  TOOLS = (traffic_search, analyze_video, get_camera_status)
  RESOURCE_BUDGET = 100
  SKILLS = (traffic_analysis_skill);
```

- Conversational interface for traffic queries
- Tool-based: search history, trigger analysis, get status
- Resource budgets prevent runaway costs
- Skills for reusable traffic analysis patterns

---

### Slide 49: Future — Additional Capabilities

- **Snowpipe Streaming V2** — Real-time metadata ingestion
- **Dynamic Tables** — Auto-refresh materialized analysis views
- **Semantic View** — Business-friendly query layer for analysts
- **MCP Server** — Tool-based AI agent integration
- **Iceberg Tables** — Cross-cloud analytics compatibility
- **Multi-region** — Deploy capture closer to cameras

---

### Slide 50: Resources & Links

| Resource | Link |
|----------|------|
| GitHub | github.com/tspannhw |
| OpenFlow Python Guide | docs.snowflake.com/.../processors-python-ext-guide |
| Cortex AI Functions | docs.snowflake.com/.../cortex-llm-functions |
| 511NY API | 511ny.org/developers |
| Well-Architected | snowflake.com/well-architected-framework |
| hatch-datavolo-nar | pypi.org/project/hatch-datavolo-nar |
| Slides Template | (Google Slides link) |

**Thank you! Questions?**
