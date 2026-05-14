"""
Traffic Video AI Dashboard - Streamlit in Snowflake
Powered by Snowflake Cortex AI (gemini-3.1-pro)
"""
import streamlit as st
from snowflake.snowpark.context import get_active_session

st.set_page_config(page_title="Traffic Video AI", layout="wide", page_icon="🚦")

session = get_active_session()


@st.cache_data(ttl=60)
def get_metrics():
    """Fetch summary metrics."""
    df = session.sql("""
        SELECT
            COUNT(*) AS total_videos,
            COALESCE(SUM(vehicle_count), 0) AS total_vehicles,
            COALESCE(SUM(CASE WHEN incidents_detected THEN 1 ELSE 0 END), 0) AS incident_count,
            COUNT(DISTINCT camera_id) AS cameras_active
        FROM DEMO.DEMO.TRAFFIC_VIDEOS
        WHERE processing_status = 'completed'
    """).to_pandas()
    return df.iloc[0] if len(df) > 0 else None


@st.cache_data(ttl=60)
def get_analyses(density_filter=None, incidents_only=False):
    """Fetch video analysis results."""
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
    return session.sql(query).to_pandas()


@st.cache_data(ttl=60)
def get_cameras():
    """Fetch camera locations."""
    return session.sql("""
        SELECT camera_id, camera_name, latitude, longitude, roadway, direction
        FROM DEMO.DEMO.TRAFFIC_CAMERAS_511NY
        WHERE is_active = TRUE AND latitude IS NOT NULL AND longitude IS NOT NULL
    """).to_pandas()


@st.cache_data(ttl=60)
def get_density_distribution():
    """Get traffic density distribution."""
    return session.sql("""
        SELECT traffic_density, COUNT(*) AS count
        FROM DEMO.DEMO.TRAFFIC_VIDEOS
        WHERE processing_status = 'completed' AND traffic_density IS NOT NULL
        GROUP BY traffic_density
    """).to_pandas()


# Header
st.markdown("""
<div style="background: linear-gradient(135deg, #042e41 0%, #29B5E8 100%);
            padding: 1.5rem; border-radius: 10px; margin-bottom: 1rem;">
    <h1 style="color: white; margin: 0;">Traffic Video AI</h1>
    <p style="color: #b3dfff; margin: 0;">Powered by Snowflake Cortex &middot; gemini-3.1-pro</p>
</div>
""", unsafe_allow_html=True)

# Sidebar Filters
with st.sidebar:
    st.header("Filters")
    density_filter = st.selectbox(
        "Traffic Density",
        ['All', 'empty', 'light', 'moderate', 'heavy', 'gridlock']
    )
    incidents_only = st.checkbox("Incidents Only", value=False)
    st.divider()
    if st.button("Analyze Pending Videos", type="primary"):
        with st.spinner("Running AI analysis..."):
            result = session.sql("CALL DEMO.DEMO.ANALYZE_ALL_PENDING_VIDEOS()").collect()
            st.success(f"Analysis complete: {result}")
            st.cache_data.clear()
    st.divider()
    st.caption("Data refreshes every 60 seconds")

# Metrics Row
metrics = get_metrics()
if metrics is not None:
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Videos Analyzed", f"{int(metrics['TOTAL_VIDEOS']):,}")
    col2.metric("Vehicles Detected", f"{int(metrics['TOTAL_VEHICLES']):,}")
    col3.metric("Incidents", f"{int(metrics['INCIDENT_COUNT']):,}")
    col4.metric("Active Cameras", f"{int(metrics['CAMERAS_ACTIVE']):,}")

# Map + Charts Row
map_col, chart_col = st.columns(2)

with map_col:
    st.subheader("Camera Locations")
    cameras = get_cameras()
    if len(cameras) > 0:
        import pydeck as pdk
        layer = pdk.Layer(
            "ScatterplotLayer",
            data=cameras,
            get_position=["LONGITUDE", "LATITUDE"],
            get_radius=3000,
            get_fill_color=[41, 181, 232, 180],
            pickable=True,
        )
        view_state = pdk.ViewState(
            latitude=cameras["LATITUDE"].mean() if len(cameras) > 0 else 42.5,
            longitude=cameras["LONGITUDE"].mean() if len(cameras) > 0 else -74.0,
            zoom=6,
            pitch=0,
        )
        st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view_state,
                                  map_style="mapbox://styles/mapbox/dark-v10"))
    else:
        st.info("No camera data available. Run ./manage.sh fetch to ingest cameras.")

with chart_col:
    st.subheader("Traffic Density Distribution")
    dist = get_density_distribution()
    if len(dist) > 0:
        st.bar_chart(dist.set_index("TRAFFIC_DENSITY")["COUNT"])
    else:
        st.info("No analysis data yet.")

    # Vehicle counts chart
    analyses = get_analyses(density_filter, incidents_only)
    if len(analyses) > 0:
        st.subheader("Vehicle Counts by Camera")
        vehicle_data = analyses.groupby("CAMERA_NAME")["VEHICLE_COUNT"].sum().sort_values(ascending=False).head(10)
        st.bar_chart(vehicle_data)

# Analysis Results Table
st.subheader("Recent Video Analysis Results")
analyses = get_analyses(density_filter, incidents_only)
if len(analyses) > 0:
    # Highlight incidents
    def highlight_incidents(row):
        if row.get("INCIDENTS_DETECTED"):
            return ["background-color: rgba(239,68,68,0.1)"] * len(row)
        return [""] * len(row)

    display_cols = ["CAMERA_NAME", "ROADWAY", "TRAFFIC_DENSITY", "VEHICLE_COUNT",
                    "CONGESTION_LEVEL", "WEATHER_VISIBILITY", "INCIDENTS_DETECTED",
                    "AI_SUMMARY", "CAPTURE_TIMESTAMP"]
    available_cols = [c for c in display_cols if c in analyses.columns]
    st.dataframe(
        analyses[available_cols].style.apply(highlight_incidents, axis=1),
        use_container_width=True,
        height=400,
    )
else:
    st.info("No analysis results matching filters. Adjust filters or run analysis.")
