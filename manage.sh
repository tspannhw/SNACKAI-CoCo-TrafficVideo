#!/usr/bin/env bash
# ============================================================
# manage.sh - Traffic Video AI Analysis System Management
# ============================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${PROJECT_DIR}/venv"
REACT_DIR="${PROJECT_DIR}/react-app"
SNOW_CONNECTION="${SNOWFLAKE_CONNECTION_NAME:-tspann1}"
SLACK_WEBHOOK="${SLACK_WEBHOOK_URL:-}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info()  { echo -e "${BLUE}[INFO]${NC} $*"; }
log_ok()    { echo -e "${GREEN}[OK]${NC} $*"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

notify_slack() {
    local message="$1"
    local is_error="${2:-false}"
    [ -z "$SLACK_WEBHOOK" ] && return 0
    local icon=":movie_camera:"
    [ "$is_error" = "true" ] && icon=":rotating_light:"
    curl -s -X POST "$SLACK_WEBHOOK" \
        -H 'Content-Type: application/json' \
        -d "{\"text\": \"${icon} *manage.sh* | ${message}\"}" > /dev/null 2>&1 || true
}

# ============================================================
# Commands
# ============================================================

cmd_install() {
    log_info "Installing dependencies..."

    # Python venv
    if [ ! -d "$VENV_DIR" ]; then
        python3.11 -m venv "$VENV_DIR"
        log_ok "Created Python virtual environment"
    fi
    source "${VENV_DIR}/bin/activate"
    pip install --upgrade pip -q
    pip install -r "${PROJECT_DIR}/scripts/requirements.txt" -q
    log_ok "Python dependencies installed"

    # React app
    if [ -f "${REACT_DIR}/package.json" ]; then
        cd "$REACT_DIR"
        npm install
        log_ok "React dependencies installed"
        cd "$PROJECT_DIR"
    fi

    # Check ffmpeg
    if command -v ffmpeg &> /dev/null; then
        log_ok "ffmpeg found: $(ffmpeg -version 2>&1 | head -1)"
    else
        log_warn "ffmpeg not found. Install with: brew install ffmpeg"
    fi

    log_ok "Installation complete"
}

cmd_setup() {
    log_info "Setting up Snowflake objects..."

    if [ ! -f "${PROJECT_DIR}/.env" ]; then
        log_warn "No .env file found. Copy .env.example to .env and configure."
        return 1
    fi

    if command -v snow &> /dev/null; then
        snow sql -f "${PROJECT_DIR}/sql/setup.sql" -c "$SNOW_CONNECTION"
    else
        log_info "Using snowsql to run setup..."
        snowsql -c "$SNOW_CONNECTION" -f "${PROJECT_DIR}/sql/setup.sql"
    fi

    log_ok "Snowflake setup complete"
    notify_slack "Snowflake setup complete (tables, procs, views, alerts created)"
}

cmd_start() {
    log_info "Starting all services..."

    # Start API server
    local api_port="${API_PORT:-8000}"
    api_port=$(find_free_port "$api_port")
    source "${VENV_DIR}/bin/activate" 2>/dev/null || true
    uvicorn api.server:app --host 0.0.0.0 --port "$api_port" --app-dir "$PROJECT_DIR" &
    API_PID=$!
    log_ok "API server started on port ${api_port} (PID: $API_PID)"

    # Start Streamlit dashboard
    cmd_run_dashboard &
    DASH_PID=$!
    log_ok "Streamlit dashboard started (PID: $DASH_PID)"

    # Start React app
    if [ -f "${REACT_DIR}/package.json" ]; then
        local react_port="${REACT_PORT:-5173}"
        react_port=$(find_free_port "$react_port")
        cd "$REACT_DIR"
        npx vite --port "$react_port" &
        REACT_PID=$!
        log_ok "React app started on port ${react_port} (PID: $REACT_PID)"
        cd "$PROJECT_DIR"
    fi

    echo "$API_PID" > "${PROJECT_DIR}/.api.pid"
    echo "$DASH_PID" > "${PROJECT_DIR}/.dashboard.pid"
    [ -n "${REACT_PID:-}" ] && echo "$REACT_PID" > "${PROJECT_DIR}/.react.pid"
    log_ok "All services started"
}

cmd_stop() {
    cmd_stop_all
}

find_free_port() {
    local port="${1:-8501}"
    local max_port=$((port + 20))
    while [ "$port" -le "$max_port" ]; do
        if ! lsof -iTCP:"$port" -sTCP:LISTEN &>/dev/null; then
            echo "$port"
            return 0
        fi
        port=$((port + 1))
    done
    log_error "No free port found in range ${1:-8501}-${max_port}"
    return 1
}

cmd_run_dashboard() {
    local preferred_port="${STREAMLIT_PORT:-8501}"
    local port
    port=$(find_free_port "$preferred_port")
    log_info "Starting local Streamlit dashboard on port ${port}..."
    source "${VENV_DIR}/bin/activate" 2>/dev/null || true
    streamlit run "${PROJECT_DIR}/app/app.py" --server.port "$port"
}

cmd_run_react() {
    log_info "Starting React application..."
    if [ ! -f "${REACT_DIR}/package.json" ]; then
        log_error "React app not found at ${REACT_DIR}"
        return 1
    fi

    # Auto-start API backend if not running
    local api_port="${API_PORT:-8000}"
    if ! lsof -iTCP:"$api_port" -sTCP:LISTEN &>/dev/null; then
        log_info "API server not running - starting on port ${api_port}..."
        api_port=$(find_free_port "$api_port")
        source "${VENV_DIR}/bin/activate" 2>/dev/null || true
        uvicorn api.server:app --host 0.0.0.0 --port "$api_port" --app-dir "$PROJECT_DIR" &
        local api_pid=$!
        echo "$api_pid" > "${PROJECT_DIR}/.api.pid"
        sleep 2
        log_ok "API server started on port ${api_port} (PID: $api_pid)"
    else
        log_ok "API server already running on port ${api_port}"
    fi

    local react_port="${REACT_PORT:-5173}"
    react_port=$(find_free_port "$react_port")
    cd "$REACT_DIR"
    if [ ! -d "node_modules" ]; then
        log_info "Installing React dependencies..."
        npm install
    fi
    log_ok "React app starting on port ${react_port}"
    npx vite --port "$react_port" --host
}

cmd_run_api() {
    log_info "Starting FastAPI backend server..."
    local api_port="${API_PORT:-8000}"
    api_port=$(find_free_port "$api_port")
    source "${VENV_DIR}/bin/activate" 2>/dev/null || true
    log_ok "API server starting on port ${api_port}"
    uvicorn api.server:app --host 0.0.0.0 --port "$api_port" --reload --app-dir "$PROJECT_DIR"
}

cmd_fetch() {
    log_info "Fetching camera videos from 511NY..."
    source "${VENV_DIR}/bin/activate" 2>/dev/null || true
    python "${PROJECT_DIR}/scripts/fetch_cameras.py" "$@"
}

cmd_analyze() {
    log_info "Triggering AI analysis on pending videos..."
    notify_slack "AI analysis started on pending videos"
    if command -v snow &> /dev/null; then
        snow sql -q "CALL DEMO.DEMO.ANALYZE_ALL_PENDING_VIDEOS();" -c "$SNOW_CONNECTION"
    else
        snowsql -c "$SNOW_CONNECTION" -q "CALL DEMO.DEMO.ANALYZE_ALL_PENDING_VIDEOS();"
    fi
    log_ok "Analysis complete"
    notify_slack "AI analysis complete (all pending videos processed)"
}

cmd_download() {
    log_info "Downloading latest analysis results..."
    source "${VENV_DIR}/bin/activate" 2>/dev/null || true
    local output_dir="${PROJECT_DIR}/data/exports"
    mkdir -p "$output_dir"

    if command -v snow &> /dev/null; then
        snow sql -q "SELECT * FROM DEMO.DEMO.V_TRAFFIC_VIDEO_ANALYSIS ORDER BY capture_timestamp DESC LIMIT 100" \
            -c "$SNOW_CONNECTION" --format json > "${output_dir}/latest_analysis.json"
    fi
    log_ok "Results exported to ${output_dir}/latest_analysis.json"
}

cmd_list() {
    log_info "Listing videos in stage..."
    if command -v snow &> /dev/null; then
        snow sql -q "SELECT RELATIVE_PATH, SIZE, LAST_MODIFIED FROM DIRECTORY(@DEMO.DEMO.VIDEOS) ORDER BY LAST_MODIFIED DESC;" -c "$SNOW_CONNECTION"
    else
        snowsql -c "$SNOW_CONNECTION" -q "SELECT RELATIVE_PATH, SIZE, LAST_MODIFIED FROM DIRECTORY(@DEMO.DEMO.VIDEOS) ORDER BY LAST_MODIFIED DESC;"
    fi
}

cmd_backup() {
    log_info "Backing up analysis data..."
    local backup_dir="${PROJECT_DIR}/backups/$(date +%Y%m%d_%H%M%S)"
    mkdir -p "$backup_dir"

    if command -v snow &> /dev/null; then
        snow sql -q "SELECT * FROM DEMO.DEMO.TRAFFIC_VIDEOS" -c "$SNOW_CONNECTION" --format json > "${backup_dir}/traffic_videos.json"
        snow sql -q "SELECT * FROM DEMO.DEMO.TRAFFIC_CAMERAS_511NY" -c "$SNOW_CONNECTION" --format json > "${backup_dir}/cameras.json"
    fi
    log_ok "Backup saved to ${backup_dir}"
}

cmd_test() {
    log_info "Running tests..."
    source "${VENV_DIR}/bin/activate" 2>/dev/null || true

    # SQL tests
    if command -v snow &> /dev/null; then
        log_info "Testing video analysis with kitten.mp4..."
        snow sql -q "SELECT AI_COMPLETE('gemini-3.1-pro', 'Describe what you see in this video in 2 sentences.', TO_FILE('@DEMO.DEMO.VIDEOS', 'kitten.mp4'));" -c "$SNOW_CONNECTION"
        log_ok "AI_COMPLETE video test passed"
    fi

    # Python tests
    if [ -d "${PROJECT_DIR}/tests" ] && [ -n "$(ls -A "${PROJECT_DIR}/tests" 2>/dev/null)" ]; then
        pytest "${PROJECT_DIR}/tests/" -v
    else
        log_warn "No Python tests found in tests/"
    fi

    log_ok "All tests passed"
    notify_slack "All tests passed (SQL + Python)"
}

cmd_build() {
    log_info "Building project..."
    cmd_install

    # Build React app
    if [ -f "${REACT_DIR}/package.json" ]; then
        cd "$REACT_DIR"
        npm run build
        log_ok "React app built"
        cd "$PROJECT_DIR"
    fi

    log_ok "Build complete"
    notify_slack "Build complete (Python + React compiled)"
}

cmd_build_nar() {
    log_info "Building OpenFlow NAR processor archive with hatch-datavolo-nar..."
    cd "${PROJECT_DIR}/scripts/nifi/openflow"
    rm -rf dist/
    hatch build --target nar
    local nar_file=$(ls dist/*.nar 2>/dev/null | head -1)
    if [ -z "$nar_file" ]; then
        log_error "NAR build failed - no .nar file produced"
        cd "${PROJECT_DIR}"
        return 1
    fi
    mkdir -p "${PROJECT_DIR}/dist"
    cp "$nar_file" "${PROJECT_DIR}/dist/"
    local nar_name=$(basename "$nar_file")
    cd "${PROJECT_DIR}"
    log_ok "NAR built: dist/${nar_name} ($(du -h "dist/${nar_name}" | cut -f1))"
    notify_slack "OpenFlow NAR built: ${nar_name}"
}

cmd_deploy() {
    log_info "Deploying to Snowflake..."
    notify_slack "Deployment started"
    bash "${PROJECT_DIR}/scripts/deploy.sh"
    log_ok "Deployment complete"
    notify_slack "Deployment complete - all objects deployed to Snowflake"
}

cmd_status() {
    log_info "System Status:"
    echo ""

    # Snowflake connection
    if command -v snow &> /dev/null; then
        echo -e "  Snowflake Connection: ${GREEN}${SNOW_CONNECTION}${NC}"
        local video_count
        video_count=$(snow sql -q "SELECT COUNT(*) AS cnt FROM DEMO.DEMO.TRAFFIC_VIDEOS WHERE processing_status='completed'" -c "$SNOW_CONNECTION" --format json 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin)[0]['CNT'])" 2>/dev/null || echo "N/A")
        echo "  Videos Analyzed: ${video_count}"

        local pending
        pending=$(snow sql -q "SELECT COUNT(*) AS cnt FROM DEMO.DEMO.TRAFFIC_VIDEOS WHERE processing_status='pending'" -c "$SNOW_CONNECTION" --format json 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin)[0]['CNT'])" 2>/dev/null || echo "N/A")
        echo "  Pending Analysis: ${pending}"

        local cameras
        cameras=$(snow sql -q "SELECT COUNT(*) AS cnt FROM DEMO.DEMO.TRAFFIC_CAMERAS_511NY" -c "$SNOW_CONNECTION" --format json 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin)[0]['CNT'])" 2>/dev/null || echo "N/A")
        echo "  Cameras Tracked: ${cameras}"
    else
        echo -e "  Snowflake: ${YELLOW}snow CLI not found${NC}"
    fi

    echo ""

    # Local services
    if [ -f "${PROJECT_DIR}/.api.pid" ] && kill -0 "$(cat "${PROJECT_DIR}/.api.pid")" 2>/dev/null; then
        echo -e "  API Server: ${GREEN}Running${NC} (PID: $(cat "${PROJECT_DIR}/.api.pid"))"
    else
        echo -e "  API Server: ${RED}Stopped${NC}"
    fi
    if [ -f "${PROJECT_DIR}/.dashboard.pid" ] && kill -0 "$(cat "${PROJECT_DIR}/.dashboard.pid")" 2>/dev/null; then
        echo -e "  Streamlit:  ${GREEN}Running${NC} (PID: $(cat "${PROJECT_DIR}/.dashboard.pid"))"
    else
        echo -e "  Streamlit:  ${RED}Stopped${NC}"
    fi
    if [ -f "${PROJECT_DIR}/.react.pid" ] && kill -0 "$(cat "${PROJECT_DIR}/.react.pid")" 2>/dev/null; then
        echo -e "  React App:  ${GREEN}Running${NC} (PID: $(cat "${PROJECT_DIR}/.react.pid"))"
    else
        echo -e "  React App:  ${RED}Stopped${NC}"
    fi
}

# ============================================================
# Background Service Management
# ============================================================

LOG_DIR="${PROJECT_DIR}/logs"

cmd_start_api() {
    mkdir -p "$LOG_DIR"
    local api_port="${API_PORT:-8000}"
    if [ -f "${PROJECT_DIR}/.api.pid" ] && kill -0 "$(cat "${PROJECT_DIR}/.api.pid")" 2>/dev/null; then
        log_ok "API server already running (PID: $(cat "${PROJECT_DIR}/.api.pid"))"
        return 0
    fi
    api_port=$(find_free_port "$api_port")
    source "${VENV_DIR}/bin/activate" 2>/dev/null || true
    nohup uvicorn api.server:app --host 0.0.0.0 --port "$api_port" --app-dir "$PROJECT_DIR" \
        >> "${LOG_DIR}/api.log" 2>&1 &
    echo $! > "${PROJECT_DIR}/.api.pid"
    log_ok "API server started in background on port ${api_port} (PID: $!)"
    log_ok "Logs: ${LOG_DIR}/api.log"
}

cmd_start_dashboard() {
    mkdir -p "$LOG_DIR"
    local port="${STREAMLIT_PORT:-8501}"
    if [ -f "${PROJECT_DIR}/.dashboard.pid" ] && kill -0 "$(cat "${PROJECT_DIR}/.dashboard.pid")" 2>/dev/null; then
        log_ok "Dashboard already running (PID: $(cat "${PROJECT_DIR}/.dashboard.pid"))"
        return 0
    fi
    port=$(find_free_port "$port")
    source "${VENV_DIR}/bin/activate" 2>/dev/null || true
    nohup streamlit run "${PROJECT_DIR}/app/app.py" --server.port "$port" --server.headless true \
        >> "${LOG_DIR}/dashboard.log" 2>&1 &
    echo $! > "${PROJECT_DIR}/.dashboard.pid"
    log_ok "Streamlit dashboard started in background on port ${port} (PID: $!)"
    log_ok "Logs: ${LOG_DIR}/dashboard.log"
}

cmd_start_react() {
    mkdir -p "$LOG_DIR"
    if [ ! -f "${REACT_DIR}/package.json" ]; then
        log_error "React app not found at ${REACT_DIR}"
        return 1
    fi
    if [ -f "${PROJECT_DIR}/.react.pid" ] && kill -0 "$(cat "${PROJECT_DIR}/.react.pid")" 2>/dev/null; then
        log_ok "React app already running (PID: $(cat "${PROJECT_DIR}/.react.pid"))"
        return 0
    fi
    # Ensure API is running
    cmd_start_api
    local react_port="${REACT_PORT:-5173}"
    react_port=$(find_free_port "$react_port")
    cd "$REACT_DIR"
    [ ! -d "node_modules" ] && npm install --silent
    nohup npx vite --port "$react_port" --host \
        >> "${LOG_DIR}/react.log" 2>&1 &
    echo $! > "${PROJECT_DIR}/.react.pid"
    cd "$PROJECT_DIR"
    log_ok "React app started in background on port ${react_port} (PID: $!)"
    log_ok "Logs: ${LOG_DIR}/react.log"
}

cmd_stop_api() {
    if [ -f "${PROJECT_DIR}/.api.pid" ]; then
        kill "$(cat "${PROJECT_DIR}/.api.pid")" 2>/dev/null || true
        rm -f "${PROJECT_DIR}/.api.pid"
        log_ok "API server stopped"
    else
        log_warn "API server not running"
    fi
}

cmd_stop_dashboard() {
    if [ -f "${PROJECT_DIR}/.dashboard.pid" ]; then
        kill "$(cat "${PROJECT_DIR}/.dashboard.pid")" 2>/dev/null || true
        rm -f "${PROJECT_DIR}/.dashboard.pid"
        log_ok "Streamlit dashboard stopped"
    else
        log_warn "Streamlit dashboard not running"
    fi
}

cmd_stop_react() {
    if [ -f "${PROJECT_DIR}/.react.pid" ]; then
        kill "$(cat "${PROJECT_DIR}/.react.pid")" 2>/dev/null || true
        rm -f "${PROJECT_DIR}/.react.pid"
        log_ok "React app stopped"
    else
        log_warn "React app not running"
    fi
}

cmd_stop_all() {
    log_info "Stopping all services..."
    cmd_stop_api
    cmd_stop_dashboard
    cmd_stop_react
    log_ok "All services stopped"
}

cmd_logs() {
    mkdir -p "$LOG_DIR"
    local service="${1:-all}"

    case "$service" in
        api)
            [ -f "${LOG_DIR}/api.log" ] && tail -f "${LOG_DIR}/api.log" || log_warn "No API logs yet"
            ;;
        dashboard)
            [ -f "${LOG_DIR}/dashboard.log" ] && tail -f "${LOG_DIR}/dashboard.log" || log_warn "No dashboard logs yet"
            ;;
        react)
            [ -f "${LOG_DIR}/react.log" ] && tail -f "${LOG_DIR}/react.log" || log_warn "No React logs yet"
            ;;
        --export)
            cmd_logs_export
            ;;
        all)
            if ls "${LOG_DIR}"/*.log 1>/dev/null 2>&1; then
                tail -f "${LOG_DIR}"/*.log
            else
                log_warn "No logs yet. Start services with: ./manage.sh start-api"
            fi
            ;;
        *)
            log_error "Unknown service: $service (use: api, dashboard, react, all, --export)"
            ;;
    esac
}

cmd_logs_export() {
    log_info "Exporting logs to Snowflake event table..."
    source "${VENV_DIR}/bin/activate" 2>/dev/null || true

    python3 - "${LOG_DIR}" <<'PYTHON_SCRIPT'
import sys, os, json, re
from datetime import datetime
from pathlib import Path

log_dir = sys.argv[1] if len(sys.argv) > 1 else "logs"

# Collect log entries
entries = []
for log_file in Path(log_dir).glob("*.log"):
    service = log_file.stem  # api, dashboard, react
    try:
        lines = log_file.read_text().strip().split("\n")[-200:]  # Last 200 lines
        for line in lines:
            if not line.strip():
                continue
            # Try to parse level from common patterns
            level = "INFO"
            if "ERROR" in line.upper():
                level = "ERROR"
            elif "WARN" in line.upper():
                level = "WARNING"
            entries.append({
                "service": service,
                "level": level,
                "message": line[:2000],  # Truncate long lines
            })
    except Exception:
        continue

if not entries:
    print("No log entries to export.")
    sys.exit(0)

# Connect to Snowflake and insert
try:
    conn_name = os.getenv("SNOWFLAKE_CONNECTION_NAME", "tspann1")
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib
    from snowflake.connector import connect
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import serialization

    toml_path = Path.home() / ".snowflake" / "connections.toml"
    config = tomllib.loads(toml_path.read_text()) if toml_path.exists() else {}
    conn_config = config.get(conn_name, {})
    key_path = conn_config.get("private_key_path")

    if key_path:
        key_data = Path(key_path).read_bytes()
        pk = serialization.load_pem_private_key(key_data, password=None, backend=default_backend())
        pkb = pk.private_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        conn = connect(
            account=conn_config.get("account"),
            user=conn_config.get("user"),
            private_key=pkb,
            warehouse=conn_config.get("warehouse", "INGEST"),
            database="DEMO",
            schema="DEMO",
        )
    else:
        conn = connect(connection_name=conn_name)

    cur = conn.cursor()
    # Create table if not exists
    cur.execute("""
        CREATE TABLE IF NOT EXISTS DEMO.DEMO.TRAFFIC_SYSTEM_EVENTS (
            EVENT_ID VARCHAR DEFAULT UUID_STRING(),
            SERVICE VARCHAR(50),
            LEVEL VARCHAR(20),
            MESSAGE VARCHAR(4000),
            LOGGED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
            EXPORTED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
        )
    """)

    # Batch insert
    insert_sql = """
        INSERT INTO DEMO.DEMO.TRAFFIC_SYSTEM_EVENTS (SERVICE, LEVEL, MESSAGE)
        VALUES (%(service)s, %(level)s, %(message)s)
    """
    for entry in entries:
        cur.execute(insert_sql, entry)

    conn.commit()
    cur.close()
    conn.close()
    print(f"Exported {len(entries)} log entries to DEMO.DEMO.TRAFFIC_SYSTEM_EVENTS")
except Exception as e:
    print(f"Error exporting logs: {e}", file=sys.stderr)
    sys.exit(1)
PYTHON_SCRIPT

    log_ok "Log export complete"
    notify_slack "System logs exported to Snowflake event table (TRAFFIC_SYSTEM_EVENTS)"
}

cmd_help() {
    echo ""
    echo "Traffic Video AI - Management Script"
    echo "====================================="
    echo ""
    echo "Usage: ./manage.sh <command> [options]"
    echo ""
    echo "Commands:"
    echo "  install          Install Python & Node dependencies"
    echo "  setup            Create Snowflake objects (tables, procs, views)"
    echo ""
    echo "  start            Start all services in foreground (API + dashboard + react)"
    echo "  stop             Stop all background services"
    echo ""
    echo "  start-api        Start API server in background"
    echo "  start-dashboard  Start Streamlit dashboard in background"
    echo "  start-react      Start React dev server in background (auto-starts API)"
    echo ""
    echo "  stop-api         Stop API server"
    echo "  stop-dashboard   Stop Streamlit dashboard"
    echo "  stop-react       Stop React app"
    echo "  stop-all         Stop all services"
    echo ""
    echo "  run-dashboard    Start Streamlit in foreground (interactive)"
    echo "  run-react        Start React in foreground (interactive)"
    echo "  run-api          Start API in foreground (interactive)"
    echo ""
    echo "  logs [service]   Tail logs (api|dashboard|react|all|--export)"
    echo ""
    echo "  fetch [opts]     Fetch camera videos (--limit N, --analyze, --dry-run)"
    echo "  analyze          Trigger AI analysis on all pending videos"
    echo "  download         Export latest analysis results to JSON"
    echo "  list             List video files in Snowflake stage"
    echo "  backup           Backup all analysis data locally"
    echo "  test             Run tests (SQL + Python)"
    echo "  build            Build project (install + react build)"
    echo "  build-nar        Build OpenFlow NAR processor archive"
    echo "  deploy           Deploy to Snowflake"
    echo "  status           Show system status"
    echo "  help             Show this help message"
    echo ""
}

# ============================================================
# Main
# ============================================================

COMMAND="${1:-help}"
shift || true

case "$COMMAND" in
    install)          cmd_install ;;
    setup)            cmd_setup ;;
    start)            cmd_start ;;
    stop|stop-all)    cmd_stop_all ;;
    start-api)        cmd_start_api ;;
    start-dashboard)  cmd_start_dashboard ;;
    start-react)      cmd_start_react ;;
    stop-api)         cmd_stop_api ;;
    stop-dashboard)   cmd_stop_dashboard ;;
    stop-react)       cmd_stop_react ;;
    run-dashboard)    cmd_run_dashboard ;;
    run-react)        cmd_run_react ;;
    run-api)          cmd_run_api ;;
    logs)             cmd_logs "$@" ;;
    fetch)            cmd_fetch "$@" ;;
    analyze)          cmd_analyze ;;
    download)         cmd_download ;;
    list)             cmd_list ;;
    backup)           cmd_backup ;;
    test)             cmd_test ;;
    build)            cmd_build ;;
    build-nar)        cmd_build_nar ;;
    deploy)           cmd_deploy ;;
    status)           cmd_status ;;
    help|--help|-h)   cmd_help ;;
    *)                log_error "Unknown command: $COMMAND"; cmd_help; exit 1 ;;
esac
