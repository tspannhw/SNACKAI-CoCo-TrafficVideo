"""
Traffic Video AI - FastAPI Backend
Serves real-time data from Snowflake to the React dashboard.

Usage:
    uvicorn api.server:app --port 8000 --reload
"""

import logging
import os
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

# Load env from project root
load_dotenv(Path(__file__).parent.parent / ".env", override=True)

SNOW_WAREHOUSE = os.getenv("SNOW_WAREHOUSE", "INGEST")
SNOW_DATABASE = os.getenv("SNOW_DATABASE", "DEMO")
SNOW_SCHEMA = os.getenv("SNOW_SCHEMA", "DEMO")
SNOWFLAKE_CONNECTION_NAME = os.getenv("SNOWFLAKE_CONNECTION_NAME", "tspann1")
SNOW_ACCOUNT = os.getenv("SNOW_ACCOUNT")
SNOW_USER = os.getenv("SNOW_USER")
SNOW_PRIVATE_KEY_PATH = os.getenv("SNOW_PRIVATE_KEY_PATH")

VIEW_ANALYSIS = f"{SNOW_DATABASE}.{SNOW_SCHEMA}.V_TRAFFIC_VIDEO_ANALYSIS"
TABLE_CAMERAS = f"{SNOW_DATABASE}.{SNOW_SCHEMA}.TRAFFIC_CAMERAS_511NY"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Snowflake Connection
# ---------------------------------------------------------------------------


def get_snowflake_connection():
    """Create a Snowflake connection using keypair auth via connections.toml."""
    from snowflake.connector import connect

    if SNOWFLAKE_CONNECTION_NAME:
        try:
            import tomllib
        except ImportError:
            import tomli as tomllib

        toml_path = Path.home() / ".snowflake" / "connections.toml"
        if toml_path.exists():
            with open(toml_path, "rb") as f:
                config = tomllib.load(f)
            conn_config = config.get(SNOWFLAKE_CONNECTION_NAME, {})
            key_path = conn_config.get("private_key_path")
            if key_path:
                from cryptography.hazmat.backends import default_backend
                from cryptography.hazmat.primitives import serialization

                key_data = Path(key_path).read_bytes()
                private_key = serialization.load_pem_private_key(
                    key_data, password=None, backend=default_backend()
                )
                pkb = private_key.private_bytes(
                    encoding=serialization.Encoding.DER,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.NoEncryption(),
                )
                return connect(
                    account=conn_config.get("account"),
                    user=conn_config.get("user"),
                    private_key=pkb,
                    role=conn_config.get("role"),
                    warehouse=conn_config.get("warehouse", SNOW_WAREHOUSE),
                    database=SNOW_DATABASE,
                    schema=SNOW_SCHEMA,
                )
        return connect(connection_name=SNOWFLAKE_CONNECTION_NAME)

    if not all([SNOW_ACCOUNT, SNOW_USER, SNOW_PRIVATE_KEY_PATH]):
        raise EnvironmentError(
            "Set SNOWFLAKE_CONNECTION_NAME or SNOW_ACCOUNT + SNOW_USER + SNOW_PRIVATE_KEY_PATH"
        )

    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import serialization

    key_data = Path(SNOW_PRIVATE_KEY_PATH).read_bytes()
    private_key = serialization.load_pem_private_key(
        key_data, password=None, backend=default_backend()
    )
    pkb = private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return connect(
        account=SNOW_ACCOUNT,
        user=SNOW_USER,
        private_key=pkb,
        warehouse=SNOW_WAREHOUSE,
        database=SNOW_DATABASE,
        schema=SNOW_SCHEMA,
    )


# ---------------------------------------------------------------------------
# FastAPI App
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Startup/shutdown lifecycle."""
    logger.info("Traffic Video AI API starting - connecting to Snowflake...")
    yield
    logger.info("Traffic Video AI API shutting down")


app = FastAPI(
    title="Traffic Video AI API",
    description="Real-time traffic video analysis data from Snowflake Cortex",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://localhost:5176"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/health")
def health_check():
    """Health check endpoint."""
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.get("/api/analyses")
def get_analyses(limit: int = 50, density: str | None = None):
    """Fetch video analyses from Snowflake.

    Args:
        limit: Max number of results (default 50).
        density: Optional filter by traffic_density (empty, light, moderate, heavy, gridlock).
    """
    sql = f"""
        SELECT
            VIDEO_ID,
            CAMERA_ID,
            CAMERA_NAME,
            LATITUDE,
            LONGITUDE,
            ROADWAY,
            DIRECTION,
            VIDEO_FILENAME,
            VIDEO_SIZE_BYTES,
            VIDEO_DURATION_SECONDS,
            CAPTURE_TIMESTAMP,
            AI_MODEL_USED,
            TRAFFIC_DENSITY,
            VEHICLE_COUNT,
            VEHICLE_TYPES_TEXT,
            PEDESTRIAN_COUNT,
            CONGESTION_LEVEL,
            SPEED_ESTIMATE,
            ROAD_CONDITIONS,
            WEATHER_VISIBILITY,
            WEATHER_CONDITIONS,
            TIME_OF_DAY_DETECTED,
            LIGHTING_CONDITIONS,
            INCIDENTS_DETECTED,
            INCIDENT_TYPES_TEXT,
            INCIDENT_SEVERITY,
            LANE_COUNT,
            LANE_USAGE,
            NOTABLE_OBSERVATIONS_TEXT,
            AI_SUMMARY,
            PROCESSING_STATUS,
            PROCESSED_AT
        FROM {VIEW_ANALYSIS}
        WHERE PROCESSING_STATUS = 'completed'
    """
    params = {}
    if density and density != "all":
        sql += " AND TRAFFIC_DENSITY = %(density)s"
        params["density"] = density

    sql += " ORDER BY CAPTURE_TIMESTAMP DESC LIMIT %(limit)s"
    params["limit"] = limit

    try:
        conn = get_snowflake_connection()
        cur = conn.cursor()
        cur.execute(sql, params)
        columns = [desc[0].lower() for desc in cur.description]
        rows = cur.fetchall()
        cur.close()
        conn.close()

        results = []
        for row in rows:
            record = dict(zip(columns, row))
            # Normalize types for JSON serialization
            for key, val in record.items():
                if isinstance(val, datetime):
                    record[key] = val.isoformat()
                elif val is None and key in ("vehicle_count", "pedestrian_count", "lane_count"):
                    record[key] = 0
                elif val is None and key in ("latitude", "longitude"):
                    record[key] = 0.0
                elif val is None:
                    record[key] = ""
            # Ensure boolean
            record["incidents_detected"] = bool(record.get("incidents_detected"))
            results.append(record)

        return results

    except Exception as exc:
        logger.error("Failed to fetch analyses from Snowflake: %s", exc)
        raise HTTPException(status_code=503, detail=f"Snowflake unavailable: {exc}")


@app.get("/api/metrics")
def get_metrics():
    """Fetch aggregated dashboard metrics from Snowflake."""
    sql = f"""
        SELECT
            COUNT(*) AS total_videos,
            COALESCE(SUM(COALESCE(VEHICLE_COUNT, 0)), 0) AS total_vehicles,
            COUNT(CASE WHEN INCIDENTS_DETECTED = TRUE THEN 1 END) AS incident_count,
            COUNT(DISTINCT CAMERA_ID) AS cameras_active,
            COALESCE(MODE(TRAFFIC_DENSITY), 'unknown') AS avg_congestion
        FROM {VIEW_ANALYSIS}
        WHERE PROCESSING_STATUS = 'completed'
    """
    try:
        conn = get_snowflake_connection()
        cur = conn.cursor()
        cur.execute(sql)
        row = cur.fetchone()
        cur.close()
        conn.close()

        if row:
            return {
                "total_videos": row[0],
                "total_vehicles": row[1],
                "incident_count": row[2],
                "cameras_active": row[3],
                "avg_congestion": row[4] or "unknown",
            }
        return {
            "total_videos": 0,
            "total_vehicles": 0,
            "incident_count": 0,
            "cameras_active": 0,
            "avg_congestion": "unknown",
        }

    except Exception as exc:
        logger.error("Failed to fetch metrics from Snowflake: %s", exc)
        raise HTTPException(status_code=503, detail=f"Snowflake unavailable: {exc}")


@app.get("/api/cameras")
def get_cameras():
    """Fetch camera list from Snowflake."""
    sql = f"""
        SELECT
            CAMERA_ID,
            CAMERA_NAME,
            LATITUDE,
            LONGITUDE,
            ROADWAY,
            DIRECTION,
            VIDEO_URL,
            IS_ACTIVE
        FROM {TABLE_CAMERAS}
        ORDER BY CAMERA_NAME
    """
    try:
        conn = get_snowflake_connection()
        cur = conn.cursor()
        cur.execute(sql)
        columns = [desc[0].lower() for desc in cur.description]
        rows = cur.fetchall()
        cur.close()
        conn.close()

        results = []
        for row in rows:
            record = dict(zip(columns, row))
            for key, val in record.items():
                if val is None:
                    record[key] = "" if isinstance(val, str) else 0
            record["is_active"] = bool(record.get("is_active", True))
            results.append(record)

        return results

    except Exception as exc:
        logger.error("Failed to fetch cameras from Snowflake: %s", exc)
        raise HTTPException(status_code=503, detail=f"Snowflake unavailable: {exc}")


@app.get("/api/nyc-images")
def get_nyc_images(limit: int = 200):
    """Fetch NYC traffic camera image analyses from NYCTRAFFICIMAGES table."""
    sql = f"""
        SELECT
            VIDEOID AS camera_id,
            VIDEONAME AS camera_name,
            CAST(LATITUDE AS FLOAT) AS latitude,
            CAST(LONGITUDE AS FLOAT) AS longitude,
            ROADWAYNAME AS roadway,
            DIRECTIONOFTRAVEL AS direction,
            FILENAME AS filename,
            URL2 AS url,
            LOCATION AS location,
            TRAFFIC_CONDITIONS AS traffic_conditions,
            ROAD_FEATURES AS road_features,
            IMAGE_TEXT AS image_text,
            CREATED_TS AS capture_timestamp
        FROM DEMO.DEMO.NYCTRAFFICIMAGES
        WHERE LATITUDE IS NOT NULL AND LATITUDE != ''
        ORDER BY CREATED_TS DESC
        LIMIT %(limit)s
    """
    try:
        conn = get_snowflake_connection()
        cur = conn.cursor()
        cur.execute(sql, {"limit": limit})
        columns = [desc[0].lower() for desc in cur.description]
        rows = cur.fetchall()
        cur.close()
        conn.close()

        results = []
        for row in rows:
            record = dict(zip(columns, row))
            for key, val in record.items():
                if isinstance(val, datetime):
                    record[key] = val.isoformat()
                elif val is None:
                    record[key] = ""
            # Ensure numeric lat/lng
            try:
                record["latitude"] = float(record["latitude"]) if record["latitude"] else 0.0
                record["longitude"] = float(record["longitude"]) if record["longitude"] else 0.0
            except (ValueError, TypeError):
                record["latitude"] = 0.0
                record["longitude"] = 0.0
            results.append(record)

        return results

    except Exception as exc:
        logger.error("Failed to fetch NYC images from Snowflake: %s", exc)
        raise HTTPException(status_code=503, detail=f"Snowflake unavailable: {exc}")
