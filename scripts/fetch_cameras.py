#!/usr/bin/env python3
"""
fetch_cameras.py - Fetch 511NY traffic camera streams, capture video clips,
upload to Snowflake stage, and insert metadata.

Usage:
    python fetch_cameras.py --limit 5 --analyze
    python fetch_cameras.py --dry-run --limit 2
"""

import argparse
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv
from snowflake.connector import connect
from snowflake.connector.connection import SnowflakeConnection

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

load_dotenv(override=True)

SNOW_ACCOUNT = os.getenv("SNOW_ACCOUNT")
SNOW_USER = os.getenv("SNOW_USER")
SNOW_PRIVATE_KEY_PATH = os.getenv("SNOW_PRIVATE_KEY_PATH")
SNOW_WAREHOUSE = os.getenv("SNOW_WAREHOUSE", "INGEST")
SNOW_DATABASE = os.getenv("SNOW_DATABASE", "DEMO")
SNOW_SCHEMA = os.getenv("SNOW_SCHEMA", "DEMO")
SNOWFLAKE_CONNECTION_NAME = os.getenv("SNOWFLAKE_CONNECTION_NAME")

API_511NY_KEY = os.getenv("API_511NY_KEY")
SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "")
SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN", "")
SLACK_CHANNEL = os.getenv("SLACK_CHANNEL", "#edge-alerts")

API_URL = "https://511ny.org/api/getcameras"
STAGE_NAME = f"@{SNOW_DATABASE}.{SNOW_SCHEMA}.VIDEOS"
TABLE_CAMERAS = f"{SNOW_DATABASE}.{SNOW_SCHEMA}.TRAFFIC_CAMERAS_511NY"
TABLE_VIDEOS = f"{SNOW_DATABASE}.{SNOW_SCHEMA}.TRAFFIC_VIDEOS"

RATE_LIMIT_CALLS = 10
RATE_LIMIT_WINDOW = 60  # seconds
FFMPEG_TIMEOUT = 90  # seconds
MAX_RETRIES = 3
RETRY_BACKOFF = 5  # seconds

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S%z",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def send_slack_notification(message: str, is_error: bool = False, blocks: list | None = None) -> None:
    """Send a notification to the Slack webhook.
    
    Args:
        message: Plain text fallback message.
        is_error: If True, uses error styling.
        blocks: Optional Slack Block Kit blocks for rich formatting.
    """
    if not SLACK_WEBHOOK_URL:
        logger.warning("SLACK_WEBHOOK_URL not configured, skipping notification")
        return

    icon = ":rotating_light:" if is_error else ":movie_camera:"
    payload: dict = {"text": f"{icon} *Traffic Video AI*\n{message}"}
    if blocks:
        payload["blocks"] = blocks

    try:
        resp = requests.post(SLACK_WEBHOOK_URL, json=payload, timeout=10)
        resp.raise_for_status()
    except requests.RequestException as exc:
        logger.warning("Failed to send Slack notification: %s", exc)


def notify_pipeline_start(limit: int, analyze: bool) -> None:
    """Send Slack notification when pipeline starts."""
    blocks = [
        {"type": "section", "text": {"type": "mrkdwn",
            "text": f":rocket: *Traffic Video AI - Pipeline Started*\n"
                    f"Cameras: {limit} | Analyze: {analyze} | "
                    f"Time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"}},
    ]
    send_slack_notification(f"Pipeline started (limit={limit}, analyze={analyze})", blocks=blocks)


def notify_pipeline_complete(processed: int, errors: int, elapsed: float) -> None:
    """Send Slack notification when pipeline completes."""
    status_icon = ":white_check_mark:" if errors == 0 else ":warning:"
    blocks = [
        {"type": "section", "text": {"type": "mrkdwn",
            "text": f"{status_icon} *Traffic Video AI - Pipeline Complete*\n"
                    f"Processed: *{processed}* | Errors: *{errors}* | "
                    f"Duration: *{elapsed:.1f}s*"}},
    ]
    send_slack_notification(
        f"Completed: {processed} processed, {errors} errors, {elapsed:.1f}s",
        is_error=(errors > 0),
        blocks=blocks,
    )


def notify_incident_detected(camera_name: str, filename: str, analysis: dict) -> None:
    """Send Slack alert when AI detects a traffic incident."""
    incident_types = ", ".join(analysis.get("incident_types", [])) or "Unknown"
    blocks = [
        {"type": "section", "text": {"type": "mrkdwn",
            "text": f":rotating_light: *INCIDENT DETECTED*\n"
                    f"*Camera:* {camera_name}\n"
                    f"*Type:* {incident_types}\n"
                    f"*Summary:* {analysis.get('summary', 'N/A')}\n"
                    f"*File:* `{filename}`"}},
    ]
    send_slack_notification(
        f"Incident at {camera_name}: {incident_types}",
        is_error=True,
        blocks=blocks,
    )


def load_private_key() -> bytes:
    """Load the RSA private key from the configured path."""
    key_path = Path(SNOW_PRIVATE_KEY_PATH)
    if not key_path.exists():
        raise FileNotFoundError(f"Private key not found: {key_path}")

    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives import serialization

    key_data = key_path.read_bytes()
    private_key = serialization.load_pem_private_key(
        key_data, password=None, backend=default_backend()
    )
    pkb = private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return pkb


def get_snowflake_connection() -> SnowflakeConnection:
    """Create a Snowflake connection using keypair auth or connection name."""
    if SNOWFLAKE_CONNECTION_NAME:
        logger.info("Connecting via connection name: %s", SNOWFLAKE_CONNECTION_NAME)
        # Read connection config from ~/.snowflake/connections.toml
        # The connector may not handle private_key_path correctly with connection_name,
        # so we read the toml and build the connection manually.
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
        # Fallback to direct connection_name (works if no keypair issues)
        return connect(connection_name=SNOWFLAKE_CONNECTION_NAME)

    if not all([SNOW_ACCOUNT, SNOW_USER, SNOW_PRIVATE_KEY_PATH]):
        raise EnvironmentError(
            "Set SNOW_ACCOUNT, SNOW_USER, and SNOW_PRIVATE_KEY_PATH "
            "or SNOWFLAKE_CONNECTION_NAME"
        )

    pkb = load_private_key()
    return connect(
        account=SNOW_ACCOUNT,
        user=SNOW_USER,
        private_key=pkb,
        warehouse=SNOW_WAREHOUSE,
        database=SNOW_DATABASE,
        schema=SNOW_SCHEMA,
    )


def fetch_cameras_from_api() -> list[dict]:
    """Fetch cameras from 511NY API with retry logic."""
    if not API_511NY_KEY:
        raise EnvironmentError("API_511NY_KEY environment variable is required")

    params = {"key": API_511NY_KEY, "format": "json"}

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info("Fetching cameras from 511NY API (attempt %d)", attempt)
            resp = requests.get(API_URL, params=params, timeout=30)
            resp.raise_for_status()
            cameras = resp.json()
            logger.info("Received %d cameras from API", len(cameras))
            return cameras
        except requests.RequestException as exc:
            logger.warning("API request failed (attempt %d): %s", attempt, exc)
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_BACKOFF * attempt)
            else:
                raise


def capture_video(hls_url: str, output_path: str) -> bool:
    """Capture 30 seconds of HLS stream as MP4 using ffmpeg."""
    cmd = [
        "ffmpeg",
        "-y",
        "-i", hls_url,
        "-t", "30",
        "-c", "copy",
        "-movflags", "+faststart",
        "-fs", "50000000",  # 50MB cap
        output_path,
    ]

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            logger.info("Capturing video (attempt %d): %s", attempt, hls_url[:80])
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=FFMPEG_TIMEOUT,
            )
            if result.returncode == 0 and Path(output_path).exists():
                size_mb = Path(output_path).stat().st_size / (1024 * 1024)
                logger.info("Captured %.1f MB: %s", size_mb, output_path)
                return True
            logger.warning(
                "ffmpeg failed (attempt %d): returncode=%d stderr=%s",
                attempt,
                result.returncode,
                result.stderr[:200] if result.stderr else "N/A",
            )
        except subprocess.TimeoutExpired:
            logger.warning("ffmpeg timed out (attempt %d)", attempt)
        except FileNotFoundError:
            logger.error("ffmpeg not found in PATH")
            return False

        if attempt < MAX_RETRIES:
            time.sleep(RETRY_BACKOFF)

    return False


def capture_snapshot(hls_url: str, output_path: str) -> bool:
    """Capture a single JPEG frame from the HLS stream using ffmpeg."""
    cmd = [
        "ffmpeg",
        "-y",
        "-i", hls_url,
        "-frames:v", "1",
        "-q:v", "2",
        output_path,
    ]
    try:
        logger.info("Capturing snapshot from: %s", hls_url[:80])
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0 and Path(output_path).exists():
            size_kb = Path(output_path).stat().st_size / 1024
            logger.info("Snapshot captured: %.1f KB", size_kb)
            return True
        logger.warning("Snapshot capture failed: %s", result.stderr[:200] if result.stderr else "N/A")
    except subprocess.TimeoutExpired:
        logger.warning("Snapshot capture timed out")
    except FileNotFoundError:
        logger.error("ffmpeg not found in PATH")
    return False


def send_slack_analysis_with_image(
    camera: dict,
    filename: str,
    analysis: dict,
    snapshot_path: str | None = None,
    snapshot_url: str | None = None,
) -> None:
    """Send analysis results with snapshot image to Slack.

    Strategy for image delivery (in priority order):
      1. If snapshot_url is provided (presigned URL from Snowflake stage),
         includes it as an image block in the webhook message.
      2. If SLACK_BOT_TOKEN is set and snapshot_path exists,
         uploads the file directly via files.upload API.
      3. Otherwise, sends text-only Block Kit message via webhook.

    Args:
        camera:        Camera dict from 511NY API.
        filename:      Video filename in Snowflake stage.
        analysis:      Parsed AI analysis result dict.
        snapshot_path: Local path to JPEG snapshot file.
        snapshot_url:  Presigned URL to the snapshot in Snowflake stage.
    """
    if not SLACK_WEBHOOK_URL and not SLACK_BOT_TOKEN:
        return

    camera_name = camera.get("Name", "Unknown")
    camera_id = camera.get("ID", "unknown")
    roadway = camera.get("RoadwayName", "")
    direction = camera.get("DirectionOfTravel", "")
    lat = camera.get("Latitude", "N/A")
    lng = camera.get("Longitude", "N/A")

    density = analysis.get("traffic_density", "unknown")
    vehicles = analysis.get("vehicle_count", 0)
    congestion = analysis.get("congestion_level", "unknown")
    summary = analysis.get("summary", analysis.get("ai_summary", "No summary"))
    incidents = analysis.get("incidents_detected", False)

    # Density emoji
    density_emoji = {
        "empty": ":white_circle:",
        "light": ":large_green_circle:",
        "moderate": ":large_yellow_circle:",
        "heavy": ":large_orange_circle:",
        "gridlock": ":red_circle:",
    }.get(density, ":black_circle:")

    ts_str = datetime.now(timezone.utc).strftime("%H:%M UTC")

    # Build the Slack message with optional image block
    blocks = [
        {
            "type": "header",
            "text": {"type": "plain_text", "text": f"Traffic Analysis: {camera_name}"},
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Camera:*\n{camera_name}"},
                {"type": "mrkdwn", "text": f"*Roadway:*\n{roadway} {direction}"},
                {"type": "mrkdwn", "text": f"*Density:* {density_emoji}\n{density}"},
                {"type": "mrkdwn", "text": f"*Vehicles:*\n{vehicles}"},
                {"type": "mrkdwn", "text": f"*Congestion:*\n{congestion}"},
                {"type": "mrkdwn", "text": f"*Location:*\n{lat}, {lng}"},
            ],
        },
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*AI Summary:*\n{summary[:500]}"},
        },
    ]

    if incidents:
        incident_types = ", ".join(analysis.get("incident_types", [])) or "Unknown type"
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn",
                     "text": f":rotating_light: *INCIDENT DETECTED*\n{incident_types}"},
        })

    # Include snapshot image via presigned URL (works with webhooks, no bot token needed)
    if snapshot_url:
        blocks.append({
            "type": "image",
            "image_url": snapshot_url,
            "alt_text": f"Traffic snapshot: {camera_name} - {density} density",
        })

    blocks.append({
        "type": "context",
        "elements": [
            {"type": "mrkdwn",
             "text": f":camera: Snapshot | :film_frames: `{filename}` | :clock1: {ts_str} | :robot_face: gemini-3.1-pro"},
        ],
    })

    send_slack_notification(
        f"Analysis: {camera_name} | {density} | {vehicles} vehicles",
        blocks=blocks,
    )
    logger.info("Slack analysis sent for %s (image: %s)", camera_name, "yes" if snapshot_url else "no")


def _upload_snapshot_to_slack(
    snapshot_path: str,
    camera_name: str,
    camera_id: str,
    roadway: str,
    direction: str,
    density: str,
    density_emoji: str,
    vehicles: int,
    congestion: str,
    summary: str,
    incidents: bool,
    filename: str,
    ts_str: str,
) -> None:
    """Upload snapshot image to Slack using the files.upload API.

    This uses Slack's files.upload v1 endpoint which accepts multipart
    file data and posts the image directly into the channel.

    Requires: SLACK_BOT_TOKEN with scopes: files:write, chat:write
    """
    comment_lines = [
        f"{density_emoji} *Traffic Analysis: {camera_name}*",
        f"*Roadway:* {roadway} {direction}",
        f"*Density:* {density} | *Vehicles:* {vehicles} | *Congestion:* {congestion}",
        f"*AI Summary:* {summary[:300]}",
    ]
    if incidents:
        comment_lines.append(":rotating_light: *INCIDENT DETECTED*")
    comment_lines.append(f":film_frames: `{filename}` | :clock1: {ts_str}")

    initial_comment = "\n".join(comment_lines)

    try:
        resp = requests.post(
            "https://slack.com/api/files.upload",
            headers={"Authorization": f"Bearer {SLACK_BOT_TOKEN}"},
            data={
                "channels": SLACK_CHANNEL,
                "initial_comment": initial_comment,
                "title": f"Snapshot: {camera_name} ({density})",
                "filename": f"snapshot_{camera_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.jpg",
            },
            files={"file": open(snapshot_path, "rb")},
            timeout=30,
        )
        result = resp.json()
        if result.get("ok"):
            logger.info("Snapshot uploaded to Slack: %s", camera_name)
        else:
            logger.warning("Slack file upload failed: %s", result.get("error", "unknown"))
            # Fallback to webhook text-only
            send_slack_notification(
                f"Analysis: {camera_name} | {density} | {vehicles} vehicles\n{summary[:200]}",
            )
    except requests.RequestException as exc:
        logger.warning("Slack file upload request failed: %s", exc)
        # Fallback to webhook
        send_slack_notification(
            f"Analysis: {camera_name} | {density} | {vehicles} vehicles",
        )


def get_presigned_url(conn: SnowflakeConnection, filename: str, expiry_seconds: int = 3600) -> str | None:
    """Generate a presigned URL for a file in Snowflake stage.

    This URL is publicly accessible (no auth needed) and can be used in
    Slack image blocks. Default expiry is 1 hour.

    Args:
        conn:           Active Snowflake connection.
        filename:       Filename in the @DEMO.DEMO.VIDEOS stage.
        expiry_seconds: URL validity period (default: 3600 = 1 hour).

    Returns:
        Presigned URL string, or None if generation failed.
    """
    try:
        sql = f"SELECT GET_PRESIGNED_URL({STAGE_NAME}, %(filename)s, %(expiry)s) AS url"
        cur = conn.cursor()
        cur.execute(sql, {"filename": filename, "expiry": expiry_seconds})
        result = cur.fetchone()
        cur.close()
        if result and result[0]:
            logger.info("Generated presigned URL for %s (expires in %ds)", filename, expiry_seconds)
            return result[0]
    except Exception as exc:
        logger.warning("Failed to generate presigned URL for %s: %s", filename, exc)
    return None


def upload_to_stage(conn: SnowflakeConnection, local_path: str, stage_name: str) -> bool:
    """Upload a local file to Snowflake internal stage via PUT."""
    try:
        put_sql = f"PUT 'file://{local_path}' '{stage_name}' AUTO_COMPRESS=FALSE OVERWRITE=TRUE"
        logger.info("Uploading to stage: %s", stage_name)
        cur = conn.cursor()
        cur.execute(put_sql)
        result = cur.fetchone()
        logger.info("PUT result: %s", result)
        cur.close()
        return True
    except Exception as exc:
        logger.error("Failed to upload to stage: %s", exc)
        return False


def insert_camera_metadata(conn: SnowflakeConnection, camera: dict) -> None:
    """Insert or update camera metadata into TRAFFIC_CAMERAS_511NY."""
    sql = f"""
        MERGE INTO {TABLE_CAMERAS} AS target
        USING (
            SELECT
                %(id)s AS camera_id,
                %(name)s AS camera_name,
                %(latitude)s AS latitude,
                %(longitude)s AS longitude,
                %(direction)s AS direction,
                %(roadway)s AS roadway,
                %(url)s AS image_url,
                %(video_url)s AS video_url,
                %(county)s AS county,
                %(region)s AS region
        ) AS source
        ON target.camera_id = source.camera_id
        WHEN MATCHED THEN UPDATE SET
            camera_name = source.camera_name,
            latitude = source.latitude,
            longitude = source.longitude,
            direction = source.direction,
            roadway = source.roadway,
            image_url = source.image_url,
            video_url = source.video_url,
            county = source.county,
            region = source.region,
            is_active = TRUE,
            last_seen_at = CURRENT_TIMESTAMP(),
            updated_at = CURRENT_TIMESTAMP()
        WHEN NOT MATCHED THEN INSERT (
            camera_id, camera_name, latitude, longitude,
            direction, roadway, image_url, video_url,
            county, region, is_active, last_seen_at, created_at, updated_at
        ) VALUES (
            source.camera_id, source.camera_name, source.latitude, source.longitude,
            source.direction, source.roadway, source.image_url, source.video_url,
            source.county, source.region, TRUE, CURRENT_TIMESTAMP(),
            CURRENT_TIMESTAMP(), CURRENT_TIMESTAMP()
        )
    """
    params = {
        "id": camera.get("ID", ""),
        "name": camera.get("Name", ""),
        "latitude": camera.get("Latitude"),
        "longitude": camera.get("Longitude"),
        "direction": camera.get("DirectionOfTravel", ""),
        "roadway": camera.get("RoadwayName", ""),
        "url": camera.get("Url", ""),
        "video_url": camera.get("VideoUrl", ""),
        "county": camera.get("County", ""),
        "region": camera.get("Region", ""),
    }
    cur = conn.cursor()
    cur.execute(sql, params)
    cur.close()


def insert_video_record(
    conn: SnowflakeConnection, camera: dict, filename: str, stage_path: str
) -> None:
    """Insert a pending video record into TRAFFIC_VIDEOS."""
    sql = f"""
        INSERT INTO {TABLE_VIDEOS} (
            camera_id, camera_name, latitude, longitude, roadway, direction,
            video_url_source, video_filename, video_stage, processing_status,
            capture_timestamp, created_at
        ) VALUES (
            %(camera_id)s, %(camera_name)s, %(latitude)s, %(longitude)s,
            %(roadway)s, %(direction)s, %(video_url)s,
            %(video_filename)s, %(video_stage)s, 'pending',
            CURRENT_TIMESTAMP(), CURRENT_TIMESTAMP()
        )
    """
    params = {
        "camera_id": camera.get("ID", ""),
        "camera_name": camera.get("Name", ""),
        "latitude": camera.get("Latitude"),
        "longitude": camera.get("Longitude"),
        "roadway": camera.get("RoadwayName", ""),
        "direction": camera.get("DirectionOfTravel", ""),
        "video_url": camera.get("VideoUrl", ""),
        "video_filename": filename,
        "video_stage": stage_path,
    }
    cur = conn.cursor()
    cur.execute(sql, params)
    cur.close()


def call_analyze_procedure(
    conn: SnowflakeConnection,
    filename: str,
    camera: dict | None = None,
    snapshot_path: str | None = None,
) -> None:
    """Call the ANALYZE_TRAFFIC_VIDEO stored procedure and send results to Slack."""
    sql = f"CALL {SNOW_DATABASE}.{SNOW_SCHEMA}.ANALYZE_TRAFFIC_VIDEO(%(filename)s)"
    try:
        logger.info("Calling ANALYZE_TRAFFIC_VIDEO for %s", filename)
        cur = conn.cursor()
        cur.execute(sql, {"filename": filename})
        result = cur.fetchone()
        logger.info("Analysis result: %s", result)
        cur.close()

        # Parse result and notify Slack with analysis details + snapshot
        if result and result[0]:
            try:
                analysis = json.loads(result[0]) if isinstance(result[0], str) else result[0]

                # Generate presigned URL for snapshot if it was uploaded
                snapshot_url = None
                if snapshot_path and Path(snapshot_path).exists():
                    snapshot_filename = Path(snapshot_path).name
                    snapshot_url = get_presigned_url(conn, snapshot_filename)

                # Send full analysis with image to Slack
                if camera:
                    send_slack_analysis_with_image(
                        camera, filename, analysis,
                        snapshot_path=snapshot_path,
                        snapshot_url=snapshot_url,
                    )

                # Additional alert for incidents
                if analysis.get("incidents_detected"):
                    camera_name = camera.get("Name", "Unknown") if camera else "Unknown"
                    notify_incident_detected(camera_name, filename, analysis)
            except (json.JSONDecodeError, TypeError):
                pass
    except Exception as exc:
        logger.warning("ANALYZE_TRAFFIC_VIDEO failed for %s: %s", filename, exc)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch 511NY traffic camera videos and upload to Snowflake"
    )
    parser.add_argument(
        "--limit", type=int, default=10, help="Max cameras to process (default: 10)"
    )
    parser.add_argument(
        "--analyze", action="store_true", help="Trigger AI analysis after upload"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Fetch cameras but skip capture/upload"
    )
    args = parser.parse_args()

    start_time = time.time()
    processed = 0
    errors = 0

    logger.info("Starting fetch_cameras.py (limit=%d, analyze=%s, dry_run=%s)",
                args.limit, args.analyze, args.dry_run)

    try:
        # Fetch camera list
        cameras = fetch_cameras_from_api()

        # Filter to cameras with video streams that are not disabled/blocked
        video_cameras = [
            c for c in cameras
            if c.get("VideoUrl")
            and not c.get("Disabled", False)
            and not c.get("Blocked", False)
        ]
        logger.info("Found %d cameras with active video streams", len(video_cameras))

        if args.dry_run:
            for cam in video_cameras[: args.limit]:
                logger.info(
                    "[DRY RUN] Would process: %s (%s) - %s",
                    cam.get("ID"),
                    cam.get("Name"),
                    cam.get("VideoUrl", "")[:60],
                )
            logger.info("[DRY RUN] Complete. %d cameras would be processed.",
                        min(args.limit, len(video_cameras)))
            return

        # Notify pipeline start
        notify_pipeline_start(args.limit, args.analyze)

        # Connect to Snowflake
        conn = get_snowflake_connection()
        logger.info("Connected to Snowflake")

        # Use warehouse
        conn.cursor().execute(f"USE WAREHOUSE {SNOW_WAREHOUSE}")

        # Process cameras with rate limiting
        batch_start = time.time()
        batch_count = 0

        with tempfile.TemporaryDirectory(prefix="traffic_videos_") as tmp_dir:
            for camera in video_cameras[: args.limit]:
                # Rate limiting
                batch_count += 1
                if batch_count >= RATE_LIMIT_CALLS:
                    elapsed = time.time() - batch_start
                    if elapsed < RATE_LIMIT_WINDOW:
                        sleep_time = RATE_LIMIT_WINDOW - elapsed + 1
                        logger.info("Rate limit: sleeping %.1f seconds", sleep_time)
                        time.sleep(sleep_time)
                    batch_start = time.time()
                    batch_count = 0

                camera_id = camera.get("ID", "unknown")
                video_url = camera.get("VideoUrl", "")
                ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                filename = f"traffic_{camera_id}_{ts}.mp4"
                local_path = os.path.join(tmp_dir, filename)

                logger.info("Processing camera %s: %s", camera_id, camera.get("Name"))

                # Insert/update camera metadata
                try:
                    insert_camera_metadata(conn, camera)
                except Exception as exc:
                    logger.error("Failed to insert camera metadata for %s: %s", camera_id, exc)

                # Capture video
                if not capture_video(video_url, local_path):
                    logger.warning("Skipping camera %s: video capture failed", camera_id)
                    errors += 1
                    continue

                # Capture a snapshot frame for Slack
                snapshot_path = os.path.join(tmp_dir, f"snapshot_{camera_id}_{ts}.jpg")
                capture_snapshot(video_url, snapshot_path)

                # Upload to stage
                stage_path = f"{STAGE_NAME}/{filename}"
                if not upload_to_stage(conn, local_path, STAGE_NAME):
                    logger.warning("Skipping camera %s: upload failed", camera_id)
                    errors += 1
                    continue

                # Upload snapshot to stage too (for later reference)
                if Path(snapshot_path).exists():
                    snapshot_stage_name = f"snapshot_{camera_id}_{ts}.jpg"
                    upload_to_stage(conn, snapshot_path, STAGE_NAME)

                # Insert video record
                try:
                    insert_video_record(conn, camera, filename, stage_path)
                except Exception as exc:
                    logger.error("Failed to insert video record for %s: %s", camera_id, exc)
                    errors += 1
                    continue

                # Optionally trigger analysis
                if args.analyze:
                    call_analyze_procedure(conn, filename, camera, snapshot_path)

                processed += 1
                logger.info("Successfully processed camera %s (%d/%d)",
                            camera_id, processed, args.limit)

                # Clean up local file immediately
                try:
                    os.remove(local_path)
                except OSError:
                    pass

        conn.close()

        # Summary
        elapsed = time.time() - start_time
        summary = (
            f"Completed: {processed} videos captured and uploaded, "
            f"{errors} errors, {elapsed:.1f}s elapsed"
        )
        logger.info(summary)
        notify_pipeline_complete(processed, errors, elapsed)

    except Exception as exc:
        error_msg = f"Fatal error: {exc}"
        logger.exception(error_msg)
        send_slack_notification(error_msg, is_error=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
