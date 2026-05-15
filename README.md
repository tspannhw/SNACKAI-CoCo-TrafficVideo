# Traffic Video AI

Real-time traffic video analysis powered by **Snowflake Cortex AI** and the **gemini-3.1-pro** multimodal model. Ingests live traffic camera video from the 511NY API, uploads to Snowflake internal stages, and performs AI-driven analysis extracting vehicle counts, congestion levels, incident detection, and road conditions.

**Data sources:** 511NY camera API (200+ cameras statewide) + `DEMO.DEMO.NYCTRAFFICIMAGES` (1,344 analyzed images from 371 NYC cameras).

## Architecture

```
511NY Camera API ──> OpenCV Snapshot ──> @DEMO.DEMO.VIDEOS Stage
                                                │
                                                ▼
                                    AI_COMPLETE(gemini-3.1-pro)
                                                │
                                                ▼
                                    DEMO.DEMO.TRAFFIC_VIDEOS
                                                │
                                ┌───────────────┼───────────────────────┐
                                ▼               ▼                       ▼
                        Streamlit Dashboard  FastAPI + React       Cortex Search
                        (Snowflake + Local)  (port 8000/5173)     (NL queries)
                                                                       │
                                                                       ▼
                                                            Slack Alerts (#edge-alerts)
```

### Pipeline Steps

| # | Step | Tool | Output |
|---|------|------|--------|
| 1 | Discover cameras | 511NY REST API | JSON camera list |
| 2 | Capture snapshot | OpenCV `VideoCapture` | JPEG image |
| 3 | Upload to stage | Snowflake PUT | File in @DEMO.DEMO.VIDEOS |
| 4 | Record metadata | SQL MERGE/INSERT | Camera + video records |
| 5 | AI analysis | Cortex AI gemini-3.1-pro | Structured traffic JSON |
| 6 | Notify | Slack webhook + presigned URL | Alert with image |
| 7 | Present | Streamlit / React / Cortex Search | Interactive dashboards |
| 8 | Alert | Snowflake Alert (5 min) | Incident notifications |

See [docs/PIPELINE_PROCESS.md](docs/PIPELINE_PROCESS.md) for detailed step-by-step.

### Data Flow: React Dashboard

```
Snowflake (V_TRAFFIC_VIDEO_ANALYSIS)
        │
        ▼
FastAPI Backend (api/server.py)
  GET /api/analyses    → Video analysis records (real-time from Snowflake)
  GET /api/metrics     → Aggregated dashboard KPIs
  GET /api/cameras     → Camera list from TRAFFIC_CAMERAS_511NY
  GET /api/health      → Connection health check
        │
        ▼ (Vite proxy localhost:8000)
React App (react-app/src/App.tsx)
  - Auto-refreshes every 60 seconds
  - Loading/error/disconnected states
  - Density filter passed as query param
```

## Quick Start

```bash
# 1. Install dependencies
./manage.sh install

# 2. Configure environment
cp .env.example .env
# Edit .env with your API key and Snowflake credentials

# 3. Setup Snowflake objects
./manage.sh setup

# 4. Fetch and analyze traffic videos
./manage.sh fetch --limit 5 --analyze

# 5. Start dashboards
./manage.sh start
```

## Project Structure

```
trafficvideo/
├── manage.sh                    # Management script (install, setup, start, build-nar)
├── api/
│   └── server.py               # FastAPI backend (serves Snowflake data to React)
├── sql/
│   └── setup.sql               # All Snowflake DDL (tables, procs, views, alerts)
├── scripts/
│   ├── fetch_cameras.py        # Python pipeline (511NY API + OpenCV + upload)
│   ├── requirements.txt        # Python dependencies
│   ├── deploy.sh              # Snowflake deployment script
│   └── nifi/
│       ├── openflow/           # OpenFlow NAR processor (hatch-datavolo-nar)
│       │   ├── pyproject.toml
│       │   └── src/CaptureTrafficVideo/
│       ├── traffic_video_flow.json  # NiFi 2.x flow definition
│       └── README.md               # NiFi setup guide
├── dashboard/
│   └── dashboard.py            # Streamlit in Snowflake dashboard
├── app/
│   └── app.py                  # Local Streamlit dashboard
├── react-app/                  # React + Vite + Tailwind dashboard
├── docs/
│   ├── architecture.md         # Architecture documentation
│   ├── PIPELINE_PROCESS.md     # Step-by-step pipeline process
│   └── slides.md              # Snowflake Summit slide content
├── tests/                      # Test files
└── .env.example               # Environment variable template
```

## Technology Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| AI Model | gemini-3.1-pro | Video multimodal analysis |
| Data Platform | Snowflake | Storage, compute, AI functions |
| Capture | OpenCV (Python) | HLS stream snapshot capture |
| Orchestration | Snowflake OpenFlow | NiFi 2.x CaptureTrafficVideo processor |
| Semantic View | TRAFFIC_VIDEO_SEMANTIC_VIEW | Business-friendly query layer |
| Cortex Agent | TRAFFIC_VIDEO_AGENT | Conversational traffic analyst |
| API Backend | FastAPI + uvicorn | Serves Snowflake data to React |
| Dashboard | Streamlit | Python-native analytics dashboard |
| Dashboard | React + Tailwind | Modern web application |
| Search | Cortex Search | Natural language query over results |
| Alerting | Snowflake Alerts + Slack | Incident notifications |
| Auth | Keypair / PAT | Secure credential-free access |
| NAR Build | hatch-datavolo-nar | OpenFlow processor packaging |

## AI Analysis Output

Each video produces a structured JSON analysis including:

- **Traffic density**: empty, light, moderate, heavy, gridlock
- **Vehicle count**: precise count by type (sedan, SUV, truck, bus, etc.)
- **Congestion level**: free_flow through standstill
- **Incidents**: boolean detection + type classification + severity
- **Road conditions**: surface state, weather visibility
- **Infrastructure**: lane count, signage, construction zones
- **Summary**: Natural language description of the scene

## Commands

```bash
./manage.sh install        # Install Python & Node dependencies
./manage.sh setup          # Create Snowflake objects
./manage.sh start          # Start all services (API + dashboards)
./manage.sh stop           # Stop all services
./manage.sh run-api        # Start FastAPI backend only
./manage.sh run-dashboard  # Start Streamlit only
./manage.sh run-react      # Start React dev server only
./manage.sh fetch [opts]   # Fetch camera videos (--limit N, --analyze, --dry-run)
./manage.sh analyze        # Trigger AI analysis on pending videos
./manage.sh download       # Export results to JSON
./manage.sh list           # List videos in stage
./manage.sh backup         # Backup analysis data
./manage.sh test           # Run tests
./manage.sh build          # Build project
./manage.sh build-nar      # Build OpenFlow NAR processor
./manage.sh deploy         # Deploy to Snowflake
./manage.sh status         # Show system status
```

## Prerequisites

- Python 3.11+
- Node.js 18+ (for React dashboard)
- Snowflake account with Cortex AI enabled
- 511NY developer API key
- Cross-region inference enabled (`ALTER ACCOUNT SET CORTEX_MODELS_ALLOWLIST = 'All'`)
- hatch + hatch-datavolo-nar (for OpenFlow NAR builds)

## Port Configuration

Dashboard ports are flexible. If the default port is busy, the system auto-finds the next available port.

| Variable | Default | Description |
|----------|---------|-------------|
| `API_PORT` | 8000 | FastAPI backend port |
| `STREAMLIT_PORT` | 8501 | Streamlit dashboard port |
| `REACT_PORT` | 5173 | React dev server port |

Set in `.env` or pass as environment variables:
```bash
STREAMLIT_PORT=8510 ./manage.sh run-dashboard
```

## Security

- No credentials stored in source control
- Keypair authentication (RSA) for Snowflake
- API keys via environment variables only
- `.gitignore` blocks `.env`, `*.pem`, `AGENTS.md`, and all credential files
- Rate limiting on 511NY API calls (10/60s)

## Models

| Model | Use Case | Cost | Notes |
|-------|----------|------|-------|
| **gemini-3.1-pro** | Video analysis (primary) | Medium | 1M token context, video native |
| gemini-2.5-flash | Faster, cheaper alternative | Low | Consider for high-volume |
| claude-4-sonnet | Image fallback | Medium | Images only, no video |

## Extending

- **Add more camera sources**: Extend `fetch_cameras.py` with additional APIs
- **Custom prompts**: Modify the prompt in `ANALYZE_TRAFFIC_VIDEO` procedure
- **Additional AI fields**: Add columns to `TRAFFIC_VIDEOS` and update JSON schema
- **Cortex Agent**: Build a conversational agent using Cortex Search service
- **Scheduled ingestion**: Use Snowflake Tasks or NiFi scheduler for continuous monitoring

## References

- [Snowflake Cortex AI Multimodal Video](https://docs.snowflake.com/en/user-guide/snowflake-cortex/ai-multimodal#video-metadata-extraction)
- [511NY Developer API](https://511ny.org/developers)
- [TrafficAI (prior art)](https://github.com/tspannhw/TrafficAI)
- [Snowflake Well-Architected Framework](https://www.snowflake.com/en/product/use-cases/well-architected-framework/)
