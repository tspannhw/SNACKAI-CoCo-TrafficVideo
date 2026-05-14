# NiFi Traffic Video Capture & Analysis Pipeline

Apache NiFi 2.x flow definition for capturing traffic camera video from the 511NY API, uploading to Snowflake, and triggering Cortex AI analysis.

## Pipeline Overview

```
┌─────────────────┐     ┌──────────────┐     ┌───────────┐     ┌──────────────────┐
│ GenerateFlowFile│────▶│ InvokeHTTP   │────▶│ SplitJson │────▶│EvaluateJsonPath  │
│ (5 min timer)   │     │ (511NY API)  │     │ ($[*])    │     │(extract fields)  │
└─────────────────┘     └──────────────┘     └───────────┘     └──────────────────┘
                                                                         │
                                                                         ▼
┌─────────────────┐     ┌──────────────────────┐     ┌──────────────────────────────┐
│ RouteOnAttribute│────▶│ ExecuteStreamCommand  │────▶│ UpdateAttribute              │
│ (has video_url) │     │ (ffmpeg 30s capture)  │     │ (set filename, mime, batch)  │
└─────────────────┘     └──────────────────────┘     └──────────────────────────────┘
                                                                         │
                                                                         ▼
┌─────────────────┐     ┌──────────────────────┐     ┌──────────────────────────────┐
│ PutSQL          │────▶│ PutSQL               │────▶│ PutSQL                       │
│ (MERGE camera)  │     │ (PUT to @VIDEOS)     │     │ (INSERT TRAFFIC_VIDEOS)      │
└─────────────────┘     └──────────────────────┘     └──────────────────────────────┘
                                                                         │
                                                                         ▼
                        ┌──────────────────────┐     ┌──────────────────────────────┐
                        │ InvokeHTTP           │◀────│ PutSQL                       │
                        │ (Slack #edge-alerts) │     │ (CALL ANALYZE_TRAFFIC_VIDEO) │
                        └──────────────────────┘     └──────────────────────────────┘
```

## Import Instructions

### Step 1: Import the Flow Definition

1. Open NiFi 2.x UI (https://your-nifi-host:8443/nifi)
2. Right-click on the canvas → **Upload Flow Definition**
3. Select `traffic_video_flow.json`
4. The flow will appear as a Process Group

**Alternative (NiFi CLI):**
```bash
nifi import-flow-definition \
  --file traffic_video_flow.json \
  --baseUrl https://your-nifi-host:8443
```

### Step 2: Configure Parameter Context

The flow uses a Parameter Context named **"Traffic Video Pipeline Parameters"**. After import, navigate to:

**Controller Settings → Parameter Contexts → Traffic Video Pipeline Parameters**

Set the following parameters:

| Parameter | Description | Example |
|-----------|-------------|---------|
| `api.511ny.key` | 511NY developer API key (register at 511ny.org) | `your-api-key` |
| `snowflake.account.url` | Snowflake account identifier | `abc12345.us-east-1.snowflakecomputing.com` |
| `snowflake.user` | Snowflake service account username | `SVC_NIFI` |
| `snowflake.role` | Snowflake role | `DEMO_ROLE` |
| `snowflake.private.key.path` | Path to RSA .p8 key file | `/opt/nifi/certs/snowflake_rsa_key.p8` |
| `snowflake.private.key.password` | Private key passphrase | (sensitive) |
| `slack.webhook.url` | Slack webhook for #edge-alerts | `https://hooks.slack.com/services/...` |
| `ffmpeg.path` | Path to ffmpeg binary | `/usr/bin/ffmpeg` |
| `video.capture.duration.seconds` | Clip duration | `30` |
| `video.max.filesize.bytes` | Max file size | `50000000` |

### Step 3: Configure Controller Services

#### Snowflake JDBC Connection Pool

1. Navigate to **Controller Settings → Controller Services**
2. Find **"Snowflake JDBC Connection Pool"**
3. Verify/update properties:
   - **Database Connection URL:** `jdbc:snowflake://{account_url}/?db=DEMO&schema=DEMO&warehouse=INGEST&role=DEMO_ROLE`
   - **Database Driver Class Name:** `net.snowflake.client.jdbc.SnowflakeDriver`
   - **Database Driver Location(s):** `/opt/nifi/drivers/snowflake-jdbc.jar`
   - **Database User:** Your Snowflake service account
   - **Private Key File:** Path to RSA private key
4. Click **Enable** (lightning bolt icon)

**Driver Setup:**
```bash
# Download Snowflake JDBC driver
wget -O /opt/nifi/drivers/snowflake-jdbc.jar \
  "https://repo1.maven.org/maven2/net/snowflake/snowflake-jdbc/3.19.0/snowflake-jdbc-3.19.0.jar"
```

### Step 4: Prerequisites on NiFi Host

#### FFmpeg Installation

```bash
# Ubuntu/Debian
sudo apt-get install -y ffmpeg

# RHEL/CentOS
sudo yum install -y ffmpeg

# macOS
brew install ffmpeg

# Verify
ffmpeg -version
```

#### Snowflake Key-Pair Authentication

Generate and configure key-pair auth (never use passwords):

```bash
# Generate RSA key pair
openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out snowflake_rsa_key.p8 -v1 PBE-SHA1-RC4-128

# Extract public key
openssl rsa -in snowflake_rsa_key.p8 -pubout -out snowflake_rsa_key.pub

# Copy to NiFi certs directory
sudo cp snowflake_rsa_key.p8 /opt/nifi/certs/
sudo chown nifi:nifi /opt/nifi/certs/snowflake_rsa_key.p8
sudo chmod 600 /opt/nifi/certs/snowflake_rsa_key.p8
```

Then assign the public key to your Snowflake user:
```sql
ALTER USER SVC_NIFI SET RSA_PUBLIC_KEY='MIIBIjANBgkqh...';
```

#### Temp Directory Permissions

```bash
# Ensure NiFi user can write video files to /tmp
sudo mkdir -p /tmp
sudo chmod 1777 /tmp
```

### Step 5: Snowflake Objects (Prerequisites)

Ensure these exist in Snowflake before starting the flow:

```sql
-- Internal stage for video files
CREATE STAGE IF NOT EXISTS DEMO.DEMO.VIDEOS
  DIRECTORY = (ENABLE = TRUE)
  ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE');

-- Camera metadata table
CREATE TABLE IF NOT EXISTS DEMO.DEMO.TRAFFIC_CAMERAS_511NY (
    camera_id       VARCHAR(100) PRIMARY KEY,
    camera_name     VARCHAR(500),
    video_url       VARCHAR(2000),
    latitude        DOUBLE,
    longitude       DOUBLE,
    roadway_name    VARCHAR(500),
    direction_of_travel VARCHAR(100),
    image_url       VARCHAR(2000),
    updated_ts      TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- Video tracking table
CREATE TABLE IF NOT EXISTS DEMO.DEMO.TRAFFIC_VIDEOS (
    video_id        VARCHAR(100) PRIMARY KEY,
    camera_id       VARCHAR(100),
    camera_name     VARCHAR(500),
    filename        VARCHAR(500),
    video_url       VARCHAR(2000),
    latitude        DOUBLE,
    longitude       DOUBLE,
    roadway_name    VARCHAR(500),
    direction_of_travel VARCHAR(100),
    capture_timestamp   TIMESTAMP_NTZ,
    duration_seconds    INTEGER DEFAULT 30,
    status          VARCHAR(50) DEFAULT 'PENDING',
    analysis_result VARIANT,
    created_ts      TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- Stored procedure (must exist)
-- DEMO.DEMO.ANALYZE_TRAFFIC_VIDEO(VARCHAR) → uses Cortex AI
```

### Step 6: Start the Flow

1. Select all processors (Ctrl+A)
2. Click the **Play** button (▶) in the toolbar
3. Monitor the flow:
   - Check for backpressure (yellow/red indicators)
   - Review bulletins for errors
   - Verify data in Snowflake tables

## Monitoring & Troubleshooting

### Common Issues

| Issue | Cause | Fix |
|-------|-------|-----|
| 511NY API returns 429 | Rate limit exceeded (10/60s) | Reduce timer or add batch limiting |
| FFmpeg timeout | Stream URL unreachable or slow | Increase penalty duration on processor 06 |
| PUT to stage fails | Auth issue or stage doesn't exist | Verify DBCP service is enabled and stage exists |
| Slack notification fails | Webhook URL expired | Update `slack.webhook.url` parameter |
| ANALYZE_TRAFFIC_VIDEO hangs | Large video or Cortex overload | Set concurrency to 1, increase yield |

### Backpressure Settings

The flow uses conservative backpressure:
- API/metadata processors: 10,000 objects / 1 GB
- Video binary processors: 100 objects / 10 GB (large files)
- FFmpeg capture connection: 10 min expiration (prevents queue buildup from slow streams)

### Health Checks

```sql
-- Recent video captures
SELECT * FROM DEMO.DEMO.TRAFFIC_VIDEOS
ORDER BY created_ts DESC LIMIT 10;

-- Failed analyses
SELECT * FROM DEMO.DEMO.TRAFFIC_VIDEOS
WHERE status = 'PENDING' AND created_ts < DATEADD('hour', -1, CURRENT_TIMESTAMP());

-- Camera coverage
SELECT COUNT(*) AS total, COUNT(video_url) AS with_video
FROM DEMO.DEMO.TRAFFIC_CAMERAS_511NY;
```

## Architecture Decisions

- **PutSQL over PutDatabaseRecord**: Simpler for single-row operations with parameterized SQL; avoids record reader/writer configuration overhead
- **MERGE for cameras**: Idempotent upsert prevents duplicate camera records across polling cycles
- **ExecuteStreamCommand for FFmpeg**: Streams binary output directly to FlowFile content, avoiding temp file management in NiFi
- **Sequential Snowflake operations**: Camera metadata → Stage upload → Video record → Analysis ensures referential integrity
- **Backpressure on FFmpeg**: Limited to 100 queued items to prevent disk exhaustion from concurrent captures
- **Key-pair auth only**: Per project requirements, never use password authentication

## File Structure

```
scripts/nifi/
├── README.md                    # This file
└── traffic_video_flow.json      # NiFi 2.x flow definition (import via UI or CLI)
```
