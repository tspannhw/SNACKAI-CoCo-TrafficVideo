# Architecture: Traffic Video AI Analysis System

## Overview

This system provides real-time traffic intelligence by capturing live video streams from 511NY traffic cameras, storing them in Snowflake, and analyzing them using the Cortex AI `AI_COMPLETE` function with the `gemini-3.1-pro` multimodal model.

## Design Decisions

### Why gemini-3.1-pro?
- **Video native**: Only model in Snowflake Cortex that supports video files directly
- **1M token context window**: Can process longer videos without truncation
- **Structured JSON output**: Native schema enforcement via 5th argument
- **Cost-effective**: Compared to frame-by-frame image analysis approaches
- Alternative: `gemini-2.5-flash` for higher volume, lower cost, shorter videos

### Why Internal Stage (not External)?
- **Server-side encryption**: Required for Cortex AI file processing
- **Directory enabled**: Allows querying file metadata via `DIRECTORY()` function
- **No egress costs**: Video stays within Snowflake infrastructure
- **Simpler security**: No IAM roles or storage integration required

### Why ffmpeg for Capture?
- **HLS stream support**: 511NY provides `.m3u8` HLS streams, not raw files
- **Duration control**: `-t 30` captures exactly 30 seconds
- **Size control**: `-fs 50000000` caps at 50MB (Cortex AI file limit)
- **Copy mode**: `-c copy` avoids re-encoding (fast, preserves quality)
- **Cross-platform**: Works on macOS, Linux, Windows

### Why MERGE over INSERT?
- **Idempotent ingestion**: Same camera can be re-ingested without duplicates
- **Upsert semantics**: Camera metadata updates naturally
- **Safer batch processing**: Partial failures don't create inconsistent state

## Data Flow

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         INGESTION LAYER                                       │
│                                                                               │
│   511NY API ─────┐                                                           │
│   (10 calls/60s) │                                                           │
│                   ▼                                                           │
│   ┌──────────────────────────┐     ┌──────────────────────────┐             │
│   │  Python: fetch_cameras.py │ OR  │  Apache NiFi 2.x Flow    │             │
│   │  - API call              │     │  - GenerateFlowFile       │             │
│   │  - ffmpeg capture 30s    │     │  - InvokeHTTP             │             │
│   │  - PUT to stage          │     │  - ExecuteStreamCommand   │             │
│   │  - INSERT metadata       │     │  - PutSQL                 │             │
│   └──────────────────────────┘     └──────────────────────────┘             │
│                   │                              │                            │
└───────────────────┼──────────────────────────────┼────────────────────────────┘
                    │                              │
                    ▼                              ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         STORAGE LAYER (Snowflake)                             │
│                                                                               │
│   @DEMO.DEMO.VIDEOS (Internal Stage, SSE, Directory Enabled)                 │
│   ├── traffic_CAM001_20260505_120000.mp4                                     │
│   ├── traffic_CAM002_20260505_120000.mp4                                     │
│   └── ...                                                                    │
│                                                                               │
│   DEMO.DEMO.TRAFFIC_CAMERAS_511NY (Camera metadata)                          │
│   DEMO.DEMO.TRAFFIC_VIDEOS (Analysis results + metadata)                     │
│   DEMO.DEMO.TRAFFIC_VIDEO_ALERTS (Incident alerts)                           │
└─────────────────────────────────────────────────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         AI ANALYSIS LAYER                                     │
│                                                                               │
│   CALL DEMO.DEMO.ANALYZE_TRAFFIC_VIDEO('filename.mp4')                       │
│                                                                               │
│   ┌──────────────────────────────────────────────────────────────────────┐  │
│   │  AI_COMPLETE('gemini-3.1-pro',                                        │  │
│   │    'Traffic analyst prompt...',                                        │  │
│   │    TO_FILE('@DEMO.DEMO.VIDEOS', filename),                           │  │
│   │    {},                                                                │  │
│   │    { 'type': 'json', 'schema': {...} }                               │  │
│   │  )                                                                    │  │
│   └──────────────────────────────────────────────────────────────────────┘  │
│                                                                               │
│   Output: Structured JSON with traffic density, vehicle counts, incidents,   │
│           road conditions, weather, lane usage, and natural language summary  │
└─────────────────────────────────────────────────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         PRESENTATION LAYER                                    │
│                                                                               │
│   ┌─────────────┐  ┌─────────────┐  ┌──────────────┐  ┌────────────────┐  │
│   │  Streamlit   │  │  Streamlit   │  │  React App   │  │ Cortex Search  │  │
│   │  in Snowflake│  │  Local       │  │  Vite+TW     │  │ (NL queries)   │  │
│   │  (PyDeck Map)│  │  (+ Upload)  │  │  (MapLibre)  │  │                │  │
│   └─────────────┘  └─────────────┘  └──────────────┘  └────────────────┘  │
│                                                                               │
│   ┌──────────────────────────────────────────────────────────────────────┐  │
│   │  Snowflake Alert → Slack Webhook (#edge-alerts)                       │  │
│   │  Triggers on: incidents_detected = TRUE within last 6 minutes         │  │
│   └──────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Cost Considerations

| Operation | Cost Driver | Estimate |
|-----------|-------------|----------|
| Video capture | ffmpeg (local CPU) | Free |
| Stage upload | PUT (network) | Minimal |
| AI_COMPLETE (video) | Token processing | ~$0.01-0.05/video |
| Cortex Search | Index maintenance | ~$0.005/query |
| Warehouse (INGEST) | XS compute | ~$2/hour active |

### Optimization Strategies
- Use `gemini-2.5-flash-lite` for routine monitoring (lower cost)
- Reserve `gemini-3.1-pro` for incident investigation
- 30-second videos balance analysis quality vs. cost
- Batch processing via `ANALYZE_ALL_PENDING_VIDEOS` for warehouse efficiency
- Alert schedule (5 min) keeps compute costs low

## Security Architecture

```
Authentication:
  ├── Snowflake: RSA Key-Pair (no passwords)
  ├── 511NY API: Developer Key (env var)
  └── Slack: Webhook URL (env var)

Data Protection:
  ├── Videos: Server-side encryption (SSE) on internal stage
  ├── Credentials: .env file (git-ignored)
  ├── Secrets: Never in source control
  └── Network: Snowflake privatelink endpoints

Access Control:
  ├── ACCOUNTADMIN: DDL operations (one-time setup)
  ├── SNOWFLAKE.CORTEX_USER: AI function access
  ├── Stage READ: Required for TO_FILE()
  └── Table WRITE: Required for stored procedures
```

## Monitoring & Observability

1. **Snowflake Alert**: `TRAFFIC_VIDEO_INCIDENT_ALERT` checks every 5 minutes for new incidents
2. **Slack Notifications**: Real-time alerts to #edge-alerts channel
3. **Processing Status**: `processing_status` column tracks pipeline state (pending/completed/failed)
4. **`./manage.sh status`**: Local system health check
5. **TRAFFIC_VIDEO_ALERTS table**: Audit trail of all triggered alerts

## Future Enhancements

- **Cortex Agent**: Conversational interface for traffic queries using Cortex Search
- **Snowpipe Streaming V2**: Real-time video metadata ingestion without batch
- **Dynamic Tables**: Auto-refresh materialized views of analysis results
- **Iceberg Tables**: Open format for cross-cloud analytics
- **MCP Server**: Managed MCP server for tool-based traffic analysis
- **Semantic View**: Business-friendly query interface for analysts
- **Resource Budgets**: Credit limits on AI function usage
- **Guardrails**: Content safety filters on prompts and responses
