"""
Traffic Video AI - Local Streamlit Dashboard
Connects to Snowflake via snowflake-connector-python
"""
import os
import json
import streamlit as st
import pandas as pd
from pathlib import Path

st.set_page_config(page_title="Traffic Video AI", layout="wide", page_icon="🚦")

# Connection setup
@st.cache_resource
def get_connection():
    """Create Snowflake connection using connections.toml keypair auth."""
    import snowflake.connector
    from dotenv import load_dotenv
    load_dotenv()

    conn_name = os.getenv("SNOWFLAKE_CONNECTION_NAME", "tspann1")

    # Read connections.toml and do keypair auth manually
    # (more reliable than connection_name= which can fail on key loading)
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib

    toml_path = Path.home() / ".snowflake" / "connections.toml"
    if toml_path.exists():
        config = tomllib.loads(toml_path.read_text())
        conn_config = config.get(conn_name, {})
        key_path = conn_config.get("private_key_path")
        if key_path and Path(key_path).exists():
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
            return snowflake.connector.connect(
                account=conn_config.get("account"),
                user=conn_config.get("user"),
                private_key=pkb,
                role=conn_config.get("role"),
                warehouse=conn_config.get("warehouse", "INGEST"),
                database=conn_config.get("database", "DEMO"),
                schema=conn_config.get("schema", "DEMO"),
            )

    # Final fallback: let connector handle it
    return snowflake.connector.connect(connection_name=conn_name)


def run_query(query):
    """Execute query and return pandas DataFrame."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(query)
    columns = [desc[0] for desc in cursor.description]
    data = cursor.fetchall()
    return pd.DataFrame(data, columns=columns)


@st.cache_data(ttl=60)
def get_metrics():
    return run_query("""
        SELECT
            COUNT(*) AS TOTAL_VIDEOS,
            COALESCE(SUM(vehicle_count), 0) AS TOTAL_VEHICLES,
            COALESCE(SUM(CASE WHEN incidents_detected THEN 1 ELSE 0 END), 0) AS INCIDENT_COUNT,
            COUNT(DISTINCT camera_id) AS CAMERAS_ACTIVE
        FROM DEMO.DEMO.TRAFFIC_VIDEOS
        WHERE processing_status = 'completed'
    """)


@st.cache_data(ttl=60)
def get_analyses(density_filter=None, incidents_only=False):
    query = """
        SELECT video_id, camera_id, camera_name, latitude, longitude,
               roadway, direction, video_filename, capture_timestamp,
               traffic_density, vehicle_count, vehicle_types_text,
               pedestrian_count, congestion_level, speed_estimate,
               road_conditions, weather_visibility, incidents_detected,
               incident_types_text, incident_severity, ai_summary,
               processed_at
        FROM DEMO.DEMO.V_TRAFFIC_VIDEO_ANALYSIS
        WHERE 1=1
    """
    if density_filter and density_filter != 'All':
        query += f" AND traffic_density = '{density_filter}'"
    if incidents_only:
        query += " AND incidents_detected = TRUE"
    query += " ORDER BY capture_timestamp DESC LIMIT 100"
    return run_query(query)


@st.cache_data(ttl=60)
def get_cameras():
    return run_query("""
        SELECT camera_id, camera_name, latitude, longitude, roadway, direction
        FROM DEMO.DEMO.TRAFFIC_CAMERAS_511NY
        WHERE is_active = TRUE AND latitude IS NOT NULL AND longitude IS NOT NULL
    """)


@st.cache_data(ttl=120)
def get_nyc_images():
    return run_query("""
        SELECT VIDEOID AS CAMERA_ID, VIDEONAME AS CAMERA_NAME,
               CAST(LATITUDE AS FLOAT) AS LATITUDE, CAST(LONGITUDE AS FLOAT) AS LONGITUDE,
               ROADWAYNAME AS ROADWAY, DIRECTIONOFTRAVEL AS DIRECTION,
               TRAFFIC_CONDITIONS, ROAD_FEATURES, URL2, CREATED_TS
        FROM DEMO.DEMO.NYCTRAFFICIMAGES
        WHERE LATITUDE IS NOT NULL AND LATITUDE != ''
        ORDER BY CREATED_TS DESC LIMIT 200
    """)


@st.cache_data(ttl=60)
def get_density_distribution():
    return run_query("""
        SELECT traffic_density, COUNT(*) AS count
        FROM DEMO.DEMO.TRAFFIC_VIDEOS
        WHERE processing_status = 'completed' AND traffic_density IS NOT NULL
        GROUP BY traffic_density
    """)


# Header
st.markdown("""
<div style="background: linear-gradient(135deg, #042e41 0%, #29B5E8 100%);
            padding: 1.5rem; border-radius: 10px; margin-bottom: 1rem;">
    <h1 style="color: white; margin: 0;">Traffic Video AI</h1>
    <p style="color: #b3dfff; margin: 0;">Powered by Snowflake Cortex &middot; gemini-3.1-pro &middot; Local Mode</p>
</div>
""", unsafe_allow_html=True)

# Sidebar
with st.sidebar:
    st.header("Filters")
    density_filter = st.selectbox(
        "Traffic Density",
        ['All', 'empty', 'light', 'moderate', 'heavy', 'gridlock']
    )
    incidents_only = st.checkbox("Incidents Only", value=False)

    st.divider()
    st.subheader("Actions")

    if st.button("Analyze Pending Videos", type="primary"):
        with st.spinner("Running AI analysis on pending videos..."):
            try:
                result = run_query("CALL DEMO.DEMO.ANALYZE_ALL_PENDING_VIDEOS()")
                st.success(f"Done! {result.to_dict()}")
                st.cache_data.clear()
            except Exception as e:
                st.error(f"Error: {e}")

    st.divider()
    st.subheader("Upload Video")
    uploaded_file = st.file_uploader("Upload MP4 for analysis", type=["mp4", "webm", "mov"])
    if uploaded_file is not None:
        st.video(uploaded_file)
        if st.button("Upload & Analyze"):
            with st.spinner("Uploading to Snowflake stage..."):
                # Save temp file
                import tempfile
                with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp:
                    tmp.write(uploaded_file.read())
                    tmp_path = tmp.name
                try:
                    conn = get_connection()
                    cursor = conn.cursor()
                    cursor.execute(f"PUT file://{tmp_path} @DEMO.DEMO.VIDEOS AUTO_COMPRESS=FALSE OVERWRITE=TRUE")
                    filename = os.path.basename(tmp_path)
                    cursor.execute(f"""
                        INSERT INTO DEMO.DEMO.TRAFFIC_VIDEOS
                        (video_filename, camera_id, capture_timestamp)
                        VALUES ('{filename}', 'MANUAL_UPLOAD', CURRENT_TIMESTAMP())
                    """)
                    cursor.execute(f"CALL DEMO.DEMO.ANALYZE_TRAFFIC_VIDEO('{filename}')")
                    result = cursor.fetchone()
                    st.success("Upload and analysis complete!")
                    st.json(json.loads(result[0]) if result else {})
                    st.cache_data.clear()
                except Exception as e:
                    st.error(f"Error: {e}")
                finally:
                    os.unlink(tmp_path)

    st.divider()
    # Connection status
    try:
        get_connection()
        st.success("Connected to Snowflake")
    except Exception as e:
        st.error(f"Connection error: {e}")

# Main content
try:
    # Metrics Row
    metrics = get_metrics()
    if len(metrics) > 0:
        m = metrics.iloc[0]
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Videos Analyzed", f"{int(m['TOTAL_VIDEOS']):,}")
        col2.metric("Vehicles Detected", f"{int(m['TOTAL_VEHICLES']):,}")
        col3.metric("Incidents", f"{int(m['INCIDENT_COUNT']):,}")
        col4.metric("Active Cameras", f"{int(m['CAMERAS_ACTIVE']):,}")

    # Map + Charts
    map_col, chart_col = st.columns(2)

    with map_col:
        st.subheader("Camera Locations")
        cameras = get_cameras()
        analyses = get_analyses(density_filter, incidents_only)

        if len(cameras) > 0:
            # Use pydeck for interactive clickable map
            import pydeck as pdk

            # Build map data from analyses with valid coordinates
            if len(analyses) > 0:
                map_df = analyses[
                    (analyses["LATITUDE"].notna()) &
                    (analyses["LONGITUDE"].notna()) &
                    (analyses["LATITUDE"] != 0) &
                    (analyses["LONGITUDE"] != 0)
                ].copy()
            else:
                map_df = cameras.copy()

            if len(map_df) > 0:
                # Color by density
                density_color_map = {
                    'empty': [107, 114, 128],
                    'light': [34, 197, 94],
                    'moderate': [234, 179, 8],
                    'heavy': [249, 115, 22],
                    'gridlock': [239, 68, 68],
                }
                if 'TRAFFIC_DENSITY' in map_df.columns:
                    map_df['color'] = map_df['TRAFFIC_DENSITY'].apply(
                        lambda d: density_color_map.get(d, [41, 181, 232])
                    )
                else:
                    map_df['color'] = [[41, 181, 232]] * len(map_df)

                # Set up tooltip
                tooltip_html = (
                    "<b>{CAMERA_NAME}</b><br/>"
                    "Roadway: {ROADWAY}<br/>"
                )
                if 'TRAFFIC_DENSITY' in map_df.columns:
                    tooltip_html += "Density: {TRAFFIC_DENSITY}<br/>Vehicles: {VEHICLE_COUNT}"

                # Calculate center
                center_lat = map_df['LATITUDE'].mean()
                center_lng = map_df['LONGITUDE'].mean()

                layer = pdk.Layer(
                    "ScatterplotLayer",
                    data=map_df,
                    get_position=["LONGITUDE", "LATITUDE"],
                    get_color="color",
                    get_radius=600,
                    pickable=True,
                    auto_highlight=True,
                    highlight_color=[41, 181, 232, 200],
                )

                # NYC Traffic Images layer (cyan dots)
                layers = [layer]
                try:
                    nyc_df = get_nyc_images()
                    if len(nyc_df) > 0:
                        nyc_map = nyc_df[
                            (nyc_df["LATITUDE"].notna()) &
                            (nyc_df["LONGITUDE"].notna()) &
                            (nyc_df["LATITUDE"] != 0) &
                            (nyc_df["LONGITUDE"] != 0)
                        ].copy()
                        if len(nyc_map) > 0:
                            nyc_map['color'] = [[0, 200, 220]] * len(nyc_map)
                            nyc_layer = pdk.Layer(
                                "ScatterplotLayer",
                                data=nyc_map,
                                get_position=["LONGITUDE", "LATITUDE"],
                                get_color="color",
                                get_radius=400,
                                pickable=True,
                                auto_highlight=True,
                                highlight_color=[0, 255, 255, 200],
                            )
                            layers.append(nyc_layer)
                            # Include NYC points in center calculation
                            all_lats = list(map_df['LATITUDE']) + list(nyc_map['LATITUDE'])
                            all_lngs = list(map_df['LONGITUDE']) + list(nyc_map['LONGITUDE'])
                            center_lat = sum(all_lats) / len(all_lats)
                            center_lng = sum(all_lngs) / len(all_lngs)
                except Exception:
                    pass  # NYC data is optional enhancement

                view_state = pdk.ViewState(
                    latitude=center_lat,
                    longitude=center_lng,
                    zoom=8,
                    pitch=0,
                )

                deck = pdk.Deck(
                    layers=layers,
                    initial_view_state=view_state,
                    tooltip={"html": tooltip_html, "style": {"backgroundColor": "#1f2937", "color": "white", "fontSize": "12px"}},
                    map_style="dark",
                )
                st.pydeck_chart(deck)
            else:
                st.info("No cameras with valid coordinates.")

            # Clickable camera list below map
            st.caption("Select a camera for details:")
            cam_names = cameras["CAMERA_NAME"].dropna().unique().tolist()
            selected_cam = st.selectbox(
                "Camera",
                options=[""] + cam_names,
                format_func=lambda x: "Choose a camera..." if x == "" else x,
                label_visibility="collapsed",
            )

            if selected_cam:
                # Show detail for selected camera
                cam_data = analyses[analyses["CAMERA_NAME"] == selected_cam]
                if len(cam_data) > 0:
                    latest = cam_data.iloc[0]
                    detail_col1, detail_col2 = st.columns(2)
                    with detail_col1:
                        st.markdown(f"**Camera:** {latest.get('CAMERA_NAME', 'Unknown')}")
                        st.markdown(f"**Roadway:** {latest.get('ROADWAY', '')} {latest.get('DIRECTION', '')}")
                        st.markdown(f"**Density:** {latest.get('TRAFFIC_DENSITY', 'unknown')}")
                        st.markdown(f"**Vehicles:** {latest.get('VEHICLE_COUNT', 0)}")
                    with detail_col2:
                        st.markdown(f"**Congestion:** {latest.get('CONGESTION_LEVEL', 'unknown')}")
                        st.markdown(f"**Road:** {latest.get('ROAD_CONDITIONS', 'unknown')}")
                        st.markdown(f"**Weather:** {latest.get('WEATHER_VISIBILITY', 'unknown')}")
                        incidents = latest.get('INCIDENTS_DETECTED', False)
                        if incidents:
                            st.error(f"Incident: {latest.get('INCIDENT_TYPES_TEXT', '')} ({latest.get('INCIDENT_SEVERITY', '')})")
                        else:
                            st.success("No incidents")
                    # AI Summary
                    st.markdown(f"**AI Summary:** {latest.get('AI_SUMMARY', 'No analysis available')}")
                else:
                    st.info(f"No analysis data yet for {selected_cam}. Run: ./manage.sh fetch --analyze")
        else:
            st.info("No camera data. Run: ./manage.sh fetch")

    with chart_col:
        st.subheader("Traffic Density Distribution")
        dist = get_density_distribution()
        if len(dist) > 0:
            st.bar_chart(dist.set_index("TRAFFIC_DENSITY")["COUNT"])

        analyses = get_analyses(density_filter, incidents_only)
        if len(analyses) > 0:
            st.subheader("Top Cameras by Vehicle Count")
            top = analyses.groupby("CAMERA_NAME")["VEHICLE_COUNT"].sum().sort_values(ascending=False).head(10)
            st.bar_chart(top)

    # Analysis Results
    st.subheader("Recent Video Analysis Results")
    analyses = get_analyses(density_filter, incidents_only)
    if len(analyses) > 0:
        display_cols = ["CAMERA_NAME", "ROADWAY", "TRAFFIC_DENSITY", "VEHICLE_COUNT",
                        "CONGESTION_LEVEL", "WEATHER_VISIBILITY", "INCIDENTS_DETECTED",
                        "AI_SUMMARY", "CAPTURE_TIMESTAMP"]
        available_cols = [c for c in display_cols if c in analyses.columns]
        st.dataframe(analyses[available_cols], use_container_width=True, height=400)

        # Expandable raw JSON
        with st.expander("Raw Analysis JSON (first result)"):
            row = analyses.iloc[0]
            st.json({k: str(v) for k, v in row.to_dict().items()})
    else:
        st.info("No results matching filters. Run ./manage.sh fetch --analyze to get started.")

except Exception as e:
    st.error(f"Error loading data: {e}")
    st.info("Make sure Snowflake objects are created: ./manage.sh setup")
