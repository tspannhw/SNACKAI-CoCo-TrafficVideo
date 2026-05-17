# Import python packages
import streamlit as st
import os
import pandas as pd

st.set_page_config(page_title="Raw Traffic Videos", layout="wide")
st.title("Raw Traffic Videos Dashboard")

conn = st.connection("snowflake", ttl=os.getenv("SNOWFLAKE_CONNECTION_TTL"))
session = conn.session()

df = session.sql("SELECT * FROM DEMO.DEMO.RAW_TRAFFIC_VIDEOS").to_pandas()

st.subheader("Key Metrics")
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Videos", len(df))
col2.metric("Unique Cameras", df["CAMERA_ID"].nunique())
col3.metric("Avg Duration (s)", f"{df['VIDEO_DURATION_SECONDS'].mean():.1f}")
col4.metric("Avg Size (KB)", f"{df['VIDEO_SIZE_BYTES'].mean() / 1024:.1f}")

col5, col6, col7 = st.columns(3)
col5.metric("Roadways", df["ROADWAY"].nunique())
col6.metric("Directions", df["DIRECTION"].nunique())
col7.metric("Date Range", f"{df['CAPTURE_TIMESTAMP'].min().strftime('%m/%d')} - {df['CAPTURE_TIMESTAMP'].max().strftime('%m/%d')}")

st.divider()

left, right = st.columns(2)

with left:
    st.subheader("Videos per Camera")
    camera_counts = df.groupby("CAMERA_NAME").size().reset_index(name="COUNT")
    st.bar_chart(camera_counts, x="CAMERA_NAME", y="COUNT")

with right:
    st.subheader("Videos by Direction")
    direction_counts = df.groupby("DIRECTION").size().reset_index(name="COUNT")
    st.bar_chart(direction_counts, x="DIRECTION", y="COUNT")

left2, right2 = st.columns(2)

with left2:
    st.subheader("Videos by Roadway")
    roadway_counts = df.groupby("ROADWAY").size().reset_index(name="COUNT")
    st.bar_chart(roadway_counts, x="ROADWAY", y="COUNT")

with right2:
    st.subheader("Video Size Distribution (KB)")
    size_df = df[["VIDEO_FILENAME", "VIDEO_SIZE_BYTES"]].copy()
    size_df["SIZE_KB"] = size_df["VIDEO_SIZE_BYTES"] / 1024
    st.bar_chart(size_df, x="VIDEO_FILENAME", y="SIZE_KB")

st.divider()

st.subheader("Capture Timeline")
timeline_df = df[["CAPTURE_TIMESTAMP", "CAMERA_NAME"]].copy()
timeline_df["CAPTURE_HOUR"] = pd.to_datetime(timeline_df["CAPTURE_TIMESTAMP"]).dt.floor("h")
hourly_counts = timeline_df.groupby("CAPTURE_HOUR").size().reset_index(name="VIDEO_COUNT")
st.line_chart(hourly_counts, x="CAPTURE_HOUR", y="VIDEO_COUNT")

st.divider()

st.subheader("Camera Locations")
map_df = df[["LATITUDE", "LONGITUDE"]].dropna()
if not map_df.empty:
    try:
        st.map(map_df, latitude="LATITUDE", longitude="LONGITUDE")
    except Exception:
        st.dataframe(df[["CAMERA_NAME", "LATITUDE", "LONGITUDE"]].drop_duplicates(), use_container_width=True, hide_index=True)

st.divider()

st.subheader("Video Quality Variance (Encoding/Compression Analysis)")
st.caption("Cameras ranked by coefficient of variation in bitrate (bytes/second). High variance may indicate encoding or compression issues.")

quality_df = df[df["VIDEO_DURATION_SECONDS"] > 0].copy()
quality_df["BYTES_PER_SECOND"] = quality_df["VIDEO_SIZE_BYTES"] / quality_df["VIDEO_DURATION_SECONDS"]

quality_stats = quality_df.groupby(["CAMERA_ID", "CAMERA_NAME"]).agg(
    VIDEO_COUNT=("BYTES_PER_SECOND", "count"),
    AVG_BYTES_PER_SECOND=("BYTES_PER_SECOND", "mean"),
    STDDEV_BYTES_PER_SECOND=("BYTES_PER_SECOND", "std"),
    MIN_BYTES_PER_SECOND=("BYTES_PER_SECOND", "min"),
    MAX_BYTES_PER_SECOND=("BYTES_PER_SECOND", "max"),
).reset_index()

quality_stats = quality_stats[quality_stats["VIDEO_COUNT"] > 1].copy()
quality_stats["CV_PCT"] = (quality_stats["STDDEV_BYTES_PER_SECOND"] / quality_stats["AVG_BYTES_PER_SECOND"] * 100).round(2)
quality_stats = quality_stats.sort_values("CV_PCT", ascending=False)

q_left, q_right = st.columns(2)

with q_left:
    st.bar_chart(quality_stats, x="CAMERA_NAME", y="CV_PCT")

with q_right:
    threshold = 20.0
    flagged = quality_stats[quality_stats["CV_PCT"] > threshold]
    if not flagged.empty:
        st.warning(f"{len(flagged)} camera(s) exceed {threshold}% bitrate variance — possible encoding issues")
    else:
        st.success("All cameras within normal bitrate variance range")
    display_cols = ["CAMERA_NAME", "VIDEO_COUNT", "AVG_BYTES_PER_SECOND", "CV_PCT", "MIN_BYTES_PER_SECOND", "MAX_BYTES_PER_SECOND"]
    st.dataframe(quality_stats[display_cols].round(2), use_container_width=True, hide_index=True)

st.divider()

st.subheader("Quality vs. Time-of-Day Correlation")
st.caption("Correlates bitrate variance with capture hour to determine if encoding issues cluster during peak traffic periods.")

corr_df = df[df["VIDEO_DURATION_SECONDS"] > 0].copy()
corr_df["CAPTURE_TIMESTAMP"] = pd.to_datetime(corr_df["CAPTURE_TIMESTAMP"])
corr_df["HOUR"] = corr_df["CAPTURE_TIMESTAMP"].dt.hour
corr_df["BYTES_PER_SECOND"] = corr_df["VIDEO_SIZE_BYTES"] / corr_df["VIDEO_DURATION_SECONDS"]

hourly_quality = corr_df.groupby("HOUR").agg(
    VIDEO_COUNT=("BYTES_PER_SECOND", "count"),
    AVG_BPS=("BYTES_PER_SECOND", "mean"),
    STDDEV_BPS=("BYTES_PER_SECOND", "std"),
    MIN_BPS=("BYTES_PER_SECOND", "min"),
    MAX_BPS=("BYTES_PER_SECOND", "max"),
).reset_index()
hourly_quality["CV_PCT"] = (hourly_quality["STDDEV_BPS"] / hourly_quality["AVG_BPS"] * 100).round(2)
hourly_quality["BPS_RANGE"] = hourly_quality["MAX_BPS"] - hourly_quality["MIN_BPS"]

corr_left, corr_right = st.columns(2)

with corr_left:
    st.markdown("**Avg Bitrate & Variance by Hour**")
    chart_data = hourly_quality[["HOUR", "AVG_BPS", "STDDEV_BPS"]].copy()
    chart_data = chart_data.rename(columns={"AVG_BPS": "Avg Bytes/s", "STDDEV_BPS": "Std Dev"})
    st.bar_chart(chart_data, x="HOUR", y=["Avg Bytes/s", "Std Dev"])

with corr_right:
    st.markdown("**Bitrate Range (Max - Min) by Hour**")
    range_chart = hourly_quality[["HOUR", "BPS_RANGE"]].copy()
    st.bar_chart(range_chart, x="HOUR", y="BPS_RANGE")

peak_hour_row = hourly_quality[hourly_quality["VIDEO_COUNT"] == hourly_quality["VIDEO_COUNT"].max()]
if not peak_hour_row.empty:
    peak_h = int(peak_hour_row.iloc[0]["HOUR"])
    peak_cv = peak_hour_row.iloc[0]["CV_PCT"]
    peak_count = int(peak_hour_row.iloc[0]["VIDEO_COUNT"])
    if pd.notna(peak_cv) and peak_cv > 20:
        st.warning(f"Peak hour ({peak_h}:00, {peak_count} videos) has {peak_cv}% bitrate variance — encoding issues correlate with high-traffic capture periods")
    elif pd.notna(peak_cv):
        st.success(f"Peak hour ({peak_h}:00, {peak_count} videos) has {peak_cv}% variance — within acceptable range")

camera_hour_quality = corr_df.groupby(["CAMERA_NAME", "HOUR"]).agg(
    COUNT=("BYTES_PER_SECOND", "count"),
    AVG_BPS=("BYTES_PER_SECOND", "mean"),
    STDDEV_BPS=("BYTES_PER_SECOND", "std"),
).reset_index()
camera_hour_quality["CV_PCT"] = (camera_hour_quality["STDDEV_BPS"] / camera_hour_quality["AVG_BPS"] * 100).round(2)

high_var = camera_hour_quality[(camera_hour_quality["CV_PCT"] > 20) & (camera_hour_quality["COUNT"] > 1)]
if not high_var.empty:
    st.markdown("**Cameras with High Variance at Specific Hours**")
    st.dataframe(high_var[["CAMERA_NAME", "HOUR", "COUNT", "AVG_BPS", "CV_PCT"]].sort_values("CV_PCT", ascending=False).round(2), use_container_width=True, hide_index=True)

st.markdown("**Hourly Quality Summary**")
st.dataframe(hourly_quality[["HOUR", "VIDEO_COUNT", "AVG_BPS", "STDDEV_BPS", "CV_PCT", "MIN_BPS", "MAX_BPS"]].round(2), use_container_width=True, hide_index=True)

st.divider()

st.subheader("Top 5 Cameras by Storage Consumption")
storage_df = df.groupby(["CAMERA_ID", "CAMERA_NAME"]).agg(
    VIDEO_COUNT=("VIDEO_ID", "count"),
    TOTAL_SIZE_MB=("VIDEO_SIZE_BYTES", lambda x: round(x.sum() / 1024 / 1024, 2)),
    AVG_DURATION_S=("VIDEO_DURATION_SECONDS", "mean"),
).reset_index().sort_values("TOTAL_SIZE_MB", ascending=False).head(5)

s_left, s_right = st.columns(2)
with s_left:
    st.bar_chart(storage_df, x="CAMERA_NAME", y="TOTAL_SIZE_MB")
with s_right:
    st.dataframe(storage_df[["CAMERA_NAME", "VIDEO_COUNT", "TOTAL_SIZE_MB", "AVG_DURATION_S"]].round(2), use_container_width=True, hide_index=True)

st.divider()

st.subheader("Data Collection Gaps")
st.caption("Identifies cameras with missing or incomplete video sequences. Large gaps indicate data collection failures.")

gap_df = df.sort_values(["CAMERA_ID", "CAPTURE_TIMESTAMP"]).copy()
gap_df["CAPTURE_TIMESTAMP"] = pd.to_datetime(gap_df["CAPTURE_TIMESTAMP"])
gap_df["PREV_CAPTURE"] = gap_df.groupby("CAMERA_ID")["CAPTURE_TIMESTAMP"].shift(1)
gap_df["GAP_MINUTES"] = (gap_df["CAPTURE_TIMESTAMP"] - gap_df["PREV_CAPTURE"]).dt.total_seconds() / 60

gap_summary = df.groupby(["CAMERA_ID", "CAMERA_NAME"]).agg(
    TOTAL_VIDEOS=("VIDEO_ID", "count"),
    FIRST_CAPTURE=("CAPTURE_TIMESTAMP", "min"),
    LAST_CAPTURE=("CAPTURE_TIMESTAMP", "max"),
).reset_index()

gap_details = gap_df.dropna(subset=["GAP_MINUTES"]).groupby("CAMERA_ID").agg(
    MAX_GAP_MINUTES=("GAP_MINUTES", "max"),
    AVG_GAP_MINUTES=("GAP_MINUTES", "mean"),
).reset_index()

gap_summary = gap_summary.merge(gap_details, on="CAMERA_ID", how="left")
gap_summary["MAX_GAP_MINUTES"] = gap_summary["MAX_GAP_MINUTES"].round(0)
gap_summary["AVG_GAP_MINUTES"] = gap_summary["AVG_GAP_MINUTES"].round(0)
gaps_over_1hr = gap_df[gap_df["GAP_MINUTES"] > 60].groupby("CAMERA_ID").size().reset_index(name="GAPS_OVER_1HR")
gap_summary = gap_summary.merge(gaps_over_1hr, on="CAMERA_ID", how="left")
gap_summary["GAPS_OVER_1HR"] = gap_summary["GAPS_OVER_1HR"].fillna(0).astype(int)
gap_summary = gap_summary.sort_values("MAX_GAP_MINUTES", ascending=False, na_position="last")

g_left, g_right = st.columns(2)

with g_left:
    single_video = gap_summary[gap_summary["TOTAL_VIDEOS"] == 1]
    multi_video = gap_summary[gap_summary["TOTAL_VIDEOS"] > 1]

    if not single_video.empty:
        st.error(f"{len(single_video)} camera(s) have only 1 video — no sequence to analyze")
        st.dataframe(single_video[["CAMERA_NAME", "TOTAL_VIDEOS", "FIRST_CAPTURE"]].reset_index(drop=True), use_container_width=True, hide_index=True)

    if not multi_video.empty:
        has_large_gaps = multi_video[multi_video["MAX_GAP_MINUTES"] > 60]
        if not has_large_gaps.empty:
            st.warning(f"{len(has_large_gaps)} camera(s) have gaps exceeding 1 hour")
        else:
            st.success("No cameras with gaps exceeding 1 hour")

with g_right:
    chart_df = gap_summary[gap_summary["MAX_GAP_MINUTES"].notna()].copy()
    if not chart_df.empty:
        chart_df["MAX_GAP_HOURS"] = (chart_df["MAX_GAP_MINUTES"] / 60).round(1)
        st.bar_chart(chart_df, x="CAMERA_NAME", y="MAX_GAP_HOURS")

st.dataframe(
    gap_summary[["CAMERA_NAME", "TOTAL_VIDEOS", "FIRST_CAPTURE", "LAST_CAPTURE", "MAX_GAP_MINUTES", "AVG_GAP_MINUTES", "GAPS_OVER_1HR"]],
    use_container_width=True, hide_index=True
)

st.divider()

st.subheader("Capture Patterns: Time-of-Day & Day-of-Week")
st.caption("Analyzes video capture scheduling to identify peak traffic monitoring periods and scheduling anomalies.")

pattern_df = df.copy()
pattern_df["CAPTURE_TIMESTAMP"] = pd.to_datetime(pattern_df["CAPTURE_TIMESTAMP"])
pattern_df["HOUR"] = pattern_df["CAPTURE_TIMESTAMP"].dt.hour
pattern_df["DAY_OF_WEEK"] = pattern_df["CAPTURE_TIMESTAMP"].dt.day_name()
pattern_df["DOW_NUM"] = pattern_df["CAPTURE_TIMESTAMP"].dt.dayofweek

p_left, p_right = st.columns(2)

with p_left:
    st.markdown("**Videos by Hour of Day**")
    hourly = pattern_df.groupby("HOUR").size().reset_index(name="VIDEO_COUNT")
    all_hours = pd.DataFrame({"HOUR": range(24)})
    hourly = all_hours.merge(hourly, on="HOUR", how="left").fillna(0)
    hourly["VIDEO_COUNT"] = hourly["VIDEO_COUNT"].astype(int)
    st.bar_chart(hourly, x="HOUR", y="VIDEO_COUNT")

    peak_hour = hourly.loc[hourly["VIDEO_COUNT"].idxmax(), "HOUR"]
    st.info(f"Peak capture hour: {int(peak_hour)}:00 ({hourly['VIDEO_COUNT'].max()} videos)")

with p_right:
    st.markdown("**Videos by Day of Week**")
    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    daily = pattern_df.groupby("DAY_OF_WEEK").size().reset_index(name="VIDEO_COUNT")
    all_days = pd.DataFrame({"DAY_OF_WEEK": day_order})
    daily = all_days.merge(daily, on="DAY_OF_WEEK", how="left").fillna(0)
    daily["VIDEO_COUNT"] = daily["VIDEO_COUNT"].astype(int)
    st.bar_chart(daily, x="DAY_OF_WEEK", y="VIDEO_COUNT")

    missing_days = daily[daily["VIDEO_COUNT"] == 0]["DAY_OF_WEEK"].tolist()
    if missing_days:
        st.warning(f"No captures on: {', '.join(missing_days)}")
    else:
        st.success("All days of week have captures")

st.markdown("**Heatmap: Hour vs Day of Week**")
heatmap_data = pattern_df.groupby(["DAY_OF_WEEK", "HOUR"]).size().reset_index(name="COUNT")
pivot = heatmap_data.pivot(index="DAY_OF_WEEK", columns="HOUR", values="COUNT").reindex(day_order).fillna(0).astype(int)
st.dataframe(pivot, use_container_width=True)

st.markdown("**Scheduling Anomaly Detection**")
anomaly_col1, anomaly_col2 = st.columns(2)

with anomaly_col1:
    active_hours = hourly[hourly["VIDEO_COUNT"] > 0]["HOUR"].tolist()
    inactive_hours = hourly[hourly["VIDEO_COUNT"] == 0]["HOUR"].tolist()
    st.markdown(f"- **Active hours:** {', '.join(f'{h}:00' for h in sorted(active_hours))}")
    if len(active_hours) < 8:
        st.warning(f"Only {len(active_hours)} active hours — limited time coverage")
    total_possible_hours = 24 * pattern_df["CAPTURE_TIMESTAMP"].dt.date.nunique()
    coverage_pct = round(len(active_hours) / 24 * 100, 1)
    st.metric("Hourly Coverage", f"{coverage_pct}%")

with anomaly_col2:
    camera_hour_coverage = pattern_df.groupby("CAMERA_ID")["HOUR"].nunique().reset_index(name="UNIQUE_HOURS")
    camera_hour_coverage = camera_hour_coverage.merge(
        df[["CAMERA_ID", "CAMERA_NAME"]].drop_duplicates(), on="CAMERA_ID"
    )
    low_coverage = camera_hour_coverage[camera_hour_coverage["UNIQUE_HOURS"] <= 1]
    if not low_coverage.empty:
        st.warning(f"{len(low_coverage)} camera(s) capture in only 1 hour — possible scheduling issue")
        st.dataframe(low_coverage[["CAMERA_NAME", "UNIQUE_HOURS"]], use_container_width=True, hide_index=True)
    else:
        st.success("All cameras capture across multiple hours")

st.divider()

st.subheader("Business Hours Coverage (9:00–17:00)")
st.caption("Identifies cameras with zero or low captures during business hours to prioritize maintenance scheduling.")

biz_df = df.copy()
biz_df["CAPTURE_TIMESTAMP"] = pd.to_datetime(biz_df["CAPTURE_TIMESTAMP"])
biz_df["HOUR"] = biz_df["CAPTURE_TIMESTAMP"].dt.hour
biz_df["IS_BUSINESS_HOUR"] = biz_df["HOUR"].between(9, 17)

biz_summary = biz_df.groupby(["CAMERA_ID", "CAMERA_NAME", "ROADWAY", "DIRECTION"]).agg(
    TOTAL_VIDEOS=("VIDEO_ID", "count"),
    BIZ_HOUR_VIDEOS=("IS_BUSINESS_HOUR", "sum"),
).reset_index()
biz_summary["BIZ_HOUR_VIDEOS"] = biz_summary["BIZ_HOUR_VIDEOS"].astype(int)
biz_summary["OFF_HOUR_VIDEOS"] = biz_summary["TOTAL_VIDEOS"] - biz_summary["BIZ_HOUR_VIDEOS"]
biz_summary["BIZ_HOUR_PCT"] = (biz_summary["BIZ_HOUR_VIDEOS"] / biz_summary["TOTAL_VIDEOS"] * 100).round(1)

biz_hours_covered = biz_df[biz_df["IS_BUSINESS_HOUR"]].groupby("CAMERA_ID")["HOUR"].nunique().reset_index(name="UNIQUE_BIZ_HOURS")
biz_summary = biz_summary.merge(biz_hours_covered, on="CAMERA_ID", how="left")
biz_summary["UNIQUE_BIZ_HOURS"] = biz_summary["UNIQUE_BIZ_HOURS"].fillna(0).astype(int)
biz_summary["MAINTENANCE_PRIORITY"] = biz_summary["UNIQUE_BIZ_HOURS"].apply(
    lambda x: "CRITICAL" if x == 0 else ("HIGH" if x <= 2 else ("MEDIUM" if x <= 4 else "LOW"))
)
biz_summary = biz_summary.sort_values("UNIQUE_BIZ_HOURS")

b_left, b_right = st.columns(2)

with b_left:
    critical = biz_summary[biz_summary["MAINTENANCE_PRIORITY"] == "CRITICAL"]
    high = biz_summary[biz_summary["MAINTENANCE_PRIORITY"] == "HIGH"]
    if not critical.empty:
        st.error(f"{len(critical)} camera(s) with ZERO business-hour captures — immediate maintenance needed")
    elif not high.empty:
        st.warning(f"{len(high)} camera(s) cover only 1-2 business hours — schedule maintenance")
    else:
        st.success("All cameras have adequate business-hour coverage")
    st.bar_chart(biz_summary, x="CAMERA_NAME", y="UNIQUE_BIZ_HOURS")

with b_right:
    st.markdown("**Business vs Off-Hours Split**")
    split_chart = biz_summary[["CAMERA_NAME", "BIZ_HOUR_VIDEOS", "OFF_HOUR_VIDEOS"]].copy()
    st.bar_chart(split_chart, x="CAMERA_NAME", y=["BIZ_HOUR_VIDEOS", "OFF_HOUR_VIDEOS"])

st.dataframe(
    biz_summary[["CAMERA_NAME", "ROADWAY", "DIRECTION", "TOTAL_VIDEOS", "BIZ_HOUR_VIDEOS", "UNIQUE_BIZ_HOURS", "BIZ_HOUR_PCT", "MAINTENANCE_PRIORITY"]],
    use_container_width=True, hide_index=True
)

st.divider()


cameras = ["All"] + sorted(df["CAMERA_NAME"].dropna().unique().tolist())
selected_camera = st.selectbox("Filter by Camera", cameras)

directions = ["All"] + sorted(df["DIRECTION"].dropna().unique().tolist())
selected_direction = st.selectbox("Filter by Direction", directions)

filtered_df = df.copy()
if selected_camera != "All":
    filtered_df = filtered_df[filtered_df["CAMERA_NAME"] == selected_camera]
if selected_direction != "All":
    filtered_df = filtered_df[filtered_df["DIRECTION"] == selected_direction]

st.divider()

st.subheader("Export: Quality & Gap Report")
st.caption("Download combined camera quality variance and data collection gap analysis for incident reporting and maintenance scheduling.")

report_df = session.sql("SELECT * FROM DEMO.DEMO.CAMERA_QUALITY_GAP_REPORT ORDER BY BITRATE_CV_PCT DESC").to_pandas()

exp_left, exp_right = st.columns(2)
with exp_left:
    high_risk = report_df[report_df["QUALITY_RISK"] == "HIGH"]
    critical_gaps = report_df[report_df["GAP_SEVERITY"] == "CRITICAL"]
    st.metric("High Quality Risk Cameras", len(high_risk))
    st.metric("Critical Gap Cameras", len(critical_gaps))
with exp_right:
    st.metric("Total Cameras in Report", len(report_df))
    needs_maintenance = report_df[(report_df["QUALITY_RISK"] == "HIGH") | (report_df["GAP_SEVERITY"] == "CRITICAL")]
    st.metric("Cameras Needing Maintenance", len(needs_maintenance))

st.dataframe(report_df, use_container_width=True, hide_index=True)

csv_data = report_df.to_csv(index=False)
st.download_button(
    label="Download CSV Report",
    data=csv_data,
    file_name="camera_quality_gap_report.csv",
    mime="text/csv",
)
