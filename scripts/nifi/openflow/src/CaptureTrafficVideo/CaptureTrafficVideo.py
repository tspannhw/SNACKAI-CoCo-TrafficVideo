"""
CaptureTrafficVideo - Snowflake OpenFlow Python Processor
==========================================================
A NiFi 2.x FlowFileTransform processor that captures traffic camera video
clips and JPEG snapshots from 511NY HLS streams using pure Python (OpenCV).

This processor conforms to the official NiFi Python Extension API:
  - Extends FlowFileTransform
  - Uses PropertyDescriptor for configuration
  - Returns FlowFileTransformResult
  - No subprocess calls (OpenFlow restriction)
  - Single-threaded (OpenFlow requirement)

Packaging:
  Build as NAR: ./manage.sh build-nar
  Upload to OpenFlow via UI or snow CLI

References:
  - https://docs.snowflake.com/en/user-guide/data-integration/openflow/processors-python-ext-guide
  - https://medium.com/@rahul.reddy.ai/building-custom-source-processors-for-snowflake-openflow-a-python-deep-dive-fd9367d2ff8f
  - https://medium.com/snowflake/snowflake-openflow-how-to-create-custom-processors-4b15f4447685

Author: Timothy Spann
Version: 1.0.0
"""

import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from nifiapi.flowfiletransform import FlowFileTransform, FlowFileTransformResult
from nifiapi.properties import PropertyDescriptor, StandardValidators


class CaptureTrafficVideo(FlowFileTransform):
    """
    Captures traffic video clips and snapshots from 511NY HLS camera streams.

    Input:
        FlowFile content: JSON with camera metadata (ID, VideoUrl, Name, etc.)

    Output:
        FlowFile content: JPEG snapshot binary
        Attributes: camera_id, camera_name, video_filename, snapshot_filename,
                   latitude, longitude, roadway, direction, traffic metadata

    Relationships:
        success: Snapshot captured successfully
        failure: Capture failed (stream unavailable, timeout, etc.)

    Runtime Requirements:
        - Snowflake OpenFlow Medium or Large runtime
        - Python dependency: opencv-python-headless
    """

    class Java:
        implements = ["org.apache.nifi.python.processor.FlowFileTransform"]

    class ProcessorDetails:
        version = "1.1.0"
        description = (
            "Captures traffic camera snapshots from 511NY HLS streams using OpenCV. "
            "No external binaries required. Receives camera JSON, outputs JPEG snapshot "
            "with enriched attributes for downstream Snowflake stage upload and AI analysis."
        )
        tags = [
            "traffic", "video", "camera", "511ny", "opencv", "snapshot",
            "hls", "snowflake", "cortex", "openflow",
        ]
        dependencies = ["opencv-python-headless"]

    # ------------------------------------------------------------------
    # Property Descriptors
    # ------------------------------------------------------------------

    CAPTURE_MODE = PropertyDescriptor(
        name="Capture Mode",
        description=(
            "What to capture from the HLS stream. "
            "'snapshot' captures a single JPEG frame (fast, ~3s). "
            "'video' captures multiple frames and writes MP4 (slower, uses more memory)."
        ),
        default_value="snapshot",
        allowable_values=["snapshot", "video"],
        required=True,
    )

    VIDEO_DURATION = PropertyDescriptor(
        name="Video Duration (seconds)",
        description="Duration of video clip to capture (only used in 'video' mode)",
        default_value="10",
        required=False,
        validators=[StandardValidators.POSITIVE_INTEGER_VALIDATOR],
    )

    JPEG_QUALITY = PropertyDescriptor(
        name="JPEG Quality",
        description="Quality of JPEG snapshot output (1-100, higher = better quality, larger file)",
        default_value="85",
        required=True,
        validators=[StandardValidators.POSITIVE_INTEGER_VALIDATOR],
    )

    CONNECTION_TIMEOUT = PropertyDescriptor(
        name="Connection Timeout (seconds)",
        description="Maximum seconds to wait for HLS stream to open",
        default_value="15",
        required=True,
        validators=[StandardValidators.POSITIVE_INTEGER_VALIDATOR],
    )

    OUTPUT_FPS = PropertyDescriptor(
        name="Output FPS",
        description="Framerate for video output (only used in 'video' mode)",
        default_value="15",
        required=False,
        validators=[StandardValidators.POSITIVE_INTEGER_VALIDATOR],
    )

    property_descriptors = [
        CAPTURE_MODE,
        VIDEO_DURATION,
        JPEG_QUALITY,
        CONNECTION_TIMEOUT,
        OUTPUT_FPS,
    ]

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------

    REL_SUCCESS = "success"
    REL_FAILURE = "failure"

    def __init__(self, **kwargs):
        super().__init__()

    def getPropertyDescriptors(self):
        return self.property_descriptors

    # ------------------------------------------------------------------
    # Transform
    # ------------------------------------------------------------------

    def transform(self, context, flowfile):
        """
        Main processing method called by NiFi for each incoming FlowFile.

        Reads camera JSON from FlowFile content, captures snapshot/video
        from the HLS stream URL, and returns the captured image as output.
        """
        import cv2

        # Read properties
        capture_mode = context.getProperty(self.CAPTURE_MODE).getValue()
        jpeg_quality = int(context.getProperty(self.JPEG_QUALITY).getValue())
        conn_timeout = int(context.getProperty(self.CONNECTION_TIMEOUT).getValue())
        video_duration = int(context.getProperty(self.VIDEO_DURATION).getValue())
        output_fps = int(context.getProperty(self.OUTPUT_FPS).getValue())

        # Parse input camera JSON
        try:
            content = flowfile.getContentsAsBytes().decode("utf-8")
            camera = json.loads(content)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            self.logger.error(f"Invalid input JSON: {exc}")
            return FlowFileTransformResult(relationship=self.REL_FAILURE)

        camera_id = camera.get("ID", "unknown")
        camera_name = camera.get("Name", "Unknown Camera")
        video_url = camera.get("VideoUrl", "")

        if not video_url:
            self.logger.error(f"No VideoUrl for camera {camera_id}")
            return FlowFileTransformResult(relationship=self.REL_FAILURE)

        # Generate filenames
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        snapshot_filename = f"snapshot_{camera_id}_{ts}.jpg"
        video_filename = f"traffic_{camera_id}_{ts}.mp4"

        # Build output attributes
        attributes = {
            "camera_id": str(camera_id),
            "camera_name": str(camera_name),
            "latitude": str(camera.get("Latitude", "")),
            "longitude": str(camera.get("Longitude", "")),
            "roadway": str(camera.get("RoadwayName", "")),
            "direction": str(camera.get("DirectionOfTravel", "")),
            "video_url_source": str(video_url),
            "capture_timestamp": datetime.now(timezone.utc).isoformat(),
            "capture_mode": capture_mode,
        }

        # Open HLS stream with OpenCV
        self.logger.info(f"Opening stream for {camera_name}: {video_url[:60]}...")
        cap = cv2.VideoCapture(video_url)

        # Wait for connection with timeout
        start_wait = time.time()
        while not cap.isOpened() and (time.time() - start_wait) < conn_timeout:
            time.sleep(0.5)
            cap.release()
            cap = cv2.VideoCapture(video_url)

        if not cap.isOpened():
            self.logger.error(f"Failed to open stream for {camera_id} after {conn_timeout}s")
            attributes["error"] = "stream_open_failed"
            return FlowFileTransformResult(
                relationship=self.REL_FAILURE,
                attributes=attributes,
            )

        # Get stream info
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 320
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 240
        attributes["resolution"] = f"{width}x{height}"

        if capture_mode == "snapshot":
            # Capture single frame
            output_bytes = self._capture_snapshot(cap, jpeg_quality)
            if output_bytes is None:
                cap.release()
                attributes["error"] = "frame_read_failed"
                return FlowFileTransformResult(
                    relationship=self.REL_FAILURE,
                    attributes=attributes,
                )
            attributes["snapshot_filename"] = snapshot_filename
            attributes["filename"] = snapshot_filename
            attributes["mime.type"] = "image/jpeg"
            attributes["snapshot_size_bytes"] = str(len(output_bytes))
            cap.release()

            self.logger.info(
                f"Snapshot captured: {camera_name} ({len(output_bytes)/1024:.1f} KB)"
            )
            return FlowFileTransformResult(
                relationship=self.REL_SUCCESS,
                contents=output_bytes,
                attributes=attributes,
            )

        else:
            # Video mode: capture multiple frames
            output_bytes = self._capture_video(
                cap, video_duration, output_fps, width, height
            )
            if output_bytes is None:
                cap.release()
                attributes["error"] = "video_capture_failed"
                return FlowFileTransformResult(
                    relationship=self.REL_FAILURE,
                    attributes=attributes,
                )
            attributes["video_filename"] = video_filename
            attributes["filename"] = video_filename
            attributes["mime.type"] = "video/mp4"
            attributes["video_size_bytes"] = str(len(output_bytes))
            attributes["video_duration_seconds"] = str(video_duration)
            cap.release()

            self.logger.info(
                f"Video captured: {camera_name} ({len(output_bytes)/1024:.1f} KB)"
            )
            return FlowFileTransformResult(
                relationship=self.REL_SUCCESS,
                contents=output_bytes,
                attributes=attributes,
            )

    # ------------------------------------------------------------------
    # Private capture methods
    # ------------------------------------------------------------------

    def _capture_snapshot(self, cap, jpeg_quality: int) -> bytes | None:
        """Capture a single JPEG frame from the open VideoCapture."""
        import cv2

        ret, frame = cap.read()
        if not ret or frame is None:
            return None

        encode_params = [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality]
        success, buffer = cv2.imencode(".jpg", frame, encode_params)
        if not success:
            return None

        return buffer.tobytes()

    def _capture_video(
        self, cap, duration: int, fps: int, width: int, height: int
    ) -> bytes | None:
        """Capture video frames and encode as MP4 in memory."""
        import cv2

        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=True) as tmp:
            tmp_path = tmp.name

        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(tmp_path, fourcc, fps, (width, height))

        if not writer.isOpened():
            return None

        target_frames = fps * duration
        frames = 0
        start = time.time()
        max_wall = duration + 15

        while frames < target_frames and (time.time() - start) < max_wall:
            ret, frame = cap.read()
            if not ret:
                time.sleep(0.05)
                ret, frame = cap.read()
                if not ret:
                    break

            if frame.shape[1] != width or frame.shape[0] != height:
                frame = cv2.resize(frame, (width, height))

            writer.write(frame)
            frames += 1

        writer.release()

        video_path = Path(tmp_path)
        if video_path.exists() and frames > 0:
            data = video_path.read_bytes()
            video_path.unlink(missing_ok=True)
            return data

        video_path.unlink(missing_ok=True)
        return None
