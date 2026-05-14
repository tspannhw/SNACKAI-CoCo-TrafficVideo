#!/usr/bin/env bash
# ============================================================
# deploy.sh - Deploy Traffic Video AI to Snowflake
# ============================================================
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SNOW_CONNECTION="${SNOWFLAKE_CONNECTION_NAME:-tspann1}"

echo "Deploying Traffic Video AI to Snowflake..."

# Run SQL setup
snow sql -f "${PROJECT_DIR}/sql/setup.sql" -c "$SNOW_CONNECTION"

# Upload Streamlit dashboard
snow sql -q "CREATE STAGE IF NOT EXISTS DEMO.DEMO.TRAFFIC_VIDEO_STREAMLIT DIRECTORY = (ENABLE = TRUE);" -c "$SNOW_CONNECTION"
snow sql -q "PUT file://${PROJECT_DIR}/dashboard/dashboard.py @DEMO.DEMO.TRAFFIC_VIDEO_STREAMLIT/ AUTO_COMPRESS=FALSE OVERWRITE=TRUE;" -c "$SNOW_CONNECTION"

# Create Streamlit in Snowflake app
snow sql -q "
CREATE OR REPLACE STREAMLIT DEMO.DEMO.TRAFFIC_VIDEO_DASHBOARD
    ROOT_LOCATION = '@DEMO.DEMO.TRAFFIC_VIDEO_STREAMLIT'
    MAIN_FILE = 'dashboard.py'
    QUERY_WAREHOUSE = 'INGEST'
    TITLE = 'Traffic Video AI Dashboard'
    COMMENT = 'Real-time traffic video analysis powered by Cortex AI gemini-3.1-pro';
" -c "$SNOW_CONNECTION"

echo "Deployment complete!"
echo "Access dashboard: https://app.snowflake.com → Streamlit → Traffic Video AI Dashboard"
