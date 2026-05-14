# CaptureTrafficVideo - Snowflake OpenFlow Python Processor (v1.1.0)

A NiFi 2.x Python processor for Snowflake OpenFlow that captures traffic camera
snapshots from 511NY HLS streams using pure Python (OpenCV).

## Build

```bash
# From project root:
./manage.sh build-nar

# Or directly:
cd scripts/nifi/openflow && hatch build --target nar

# Output: dist/com.snowflake.trafficvideo-1.1.0.nar (4KB)
```

Requires: `pip install hatch hatch-datavolo-nar`

## How It Works

Dependencies (`opencv-python-headless`) are **not bundled** in the NAR.
They are declared in `ProcessorDetails.dependencies` and installed from
PyPI at runtime by OpenFlow's Python venv manager. This ensures the correct
platform-specific binaries (Linux/Python 3.14) are used.

## Deploy to OpenFlow

### Prerequisites

- Snowflake account with OpenFlow enabled
- **Medium or Large runtime** (Python not supported on Small)
- **EAI (External Access Integration)** configured for PyPI access:
  - `pypi.org`
  - `files.pythonhosted.org`

### Upload

```bash
nipyapi --profile <your_profile> ci upload_nar \
    --file_path dist/com.snowflake.trafficvideo-1.1.0.nar
```

### After Upload

1. NiFi installs the NAR (~instant, only 4KB)
2. Drag "CaptureTrafficVideo" from processor palette onto canvas
3. NiFi creates Python venv and downloads `opencv-python-headless` from PyPI
4. Configure properties and connect upstream/downstream
5. Start the processor

## Processor Configuration

| Property | Default | Description |
|----------|---------|-------------|
| Capture Mode | `snapshot` | `snapshot` (JPEG) or `video` (MP4 clip) |
| Video Duration (seconds) | `10` | Clip length in video mode |
| JPEG Quality | `85` | Output quality 1-100 |
| Connection Timeout (seconds) | `15` | Max wait for HLS stream |
| Output FPS | `15` | Video output framerate |

### Input FlowFile

JSON object with 511NY camera metadata:

```json
{
  "ID": "Skyline-10012",
  "Name": "NY 33 at Northampton Street",
  "VideoUrl": "https://s51.nysdot.skyvdn.com:443/rtplive/R5_007/playlist.m3u8",
  "Latitude": 42.9073,
  "Longitude": -78.84394,
  "RoadwayName": "NY 33",
  "DirectionOfTravel": "Eastbound"
}
```

### Output

| Relationship | Content |
|-------------|---------|
| `success` | JPEG/MP4 binary with enriched attributes |
| `failure` | Original FlowFile with error attributes |

### Attributes Written

`camera_id`, `camera_name`, `latitude`, `longitude`, `roadway`, `direction`,
`capture_timestamp`, `filename`, `mime.type`, `resolution`

## Example OpenFlow Flow

```
GenerateFlowFile (timer: 5 min)
  -> InvokeHTTP (GET 511NY cameras API)
  -> SplitJson ($[*])
  -> EvaluateJsonPath (extract fields)
  -> RouteOnAttribute (has VideoUrl)
  -> CaptureTrafficVideo (snapshot mode)
  -> PutSnowflakeStage (@DEMO.DEMO.VIDEOS)
  -> ExecuteSQL (CALL DEMO.DEMO.ANALYZE_TRAFFIC_VIDEO)
  -> InvokeHTTP (POST Slack webhook)
```

## OpenFlow Constraints

| Constraint | Impact |
|-----------|--------|
| No subprocess spawning | Uses OpenCV (pure Python), no ffmpeg |
| Single-threaded | One camera at a time per instance |
| Medium: max 2 Python processors | Plan flow accordingly |
| Large: max 4 Python processors | More capacity |
| EAI required | For PyPI dependency download |

## Upgrading

```bash
# 1. Bump version in pyproject.toml and ProcessorDetails.version
# 2. Rebuild
./manage.sh build-nar
# 3. Upload new NAR (can coexist with old version)
nipyapi ci upload_nar --file_path dist/com.snowflake.trafficvideo-X.Y.Z.nar
```

## File Layout

```
scripts/nifi/openflow/
├── pyproject.toml               # Hatch build config (hatch-datavolo-nar)
├── README.md                    # This file
└── src/
    └── CaptureTrafficVideo/
        ├── __about__.py         # Version string
        ├── __init__.py          # Package init
        └── CaptureTrafficVideo.py  # FlowFileTransform processor
```

## References

- [Snowflake OpenFlow Python Extensions](https://docs.snowflake.com/en/user-guide/data-integration/openflow/processors-python-ext-guide)
- [Building Custom Processors](https://medium.com/snowflake/snowflake-openflow-how-to-create-custom-processors-4b15f4447685)
- [hatch-datavolo-nar](https://pypi.org/project/hatch-datavolo-nar/)
- [511NY Developer API](https://511ny.org/developers)
