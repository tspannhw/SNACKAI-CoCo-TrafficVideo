-- ============================================================
-- Traffic Video AI - Semantic View
-- ============================================================
-- Provides a business-friendly semantic layer over traffic video
-- analysis data for Cortex Analyst text-to-SQL queries.
--
-- Usage:
--   SELECT * FROM SEMANTIC_VIEW(DEMO.DEMO.TRAFFIC_VIDEO_SEMANTIC_VIEW
--     METRICS total_videos, incident_count
--     DIMENSIONS roadway, traffic_density
--   );
--
-- Used by: TRAFFIC_VIDEO_AGENT (Cortex Agent)
-- ============================================================

CREATE OR REPLACE SEMANTIC VIEW DEMO.DEMO.TRAFFIC_VIDEO_SEMANTIC_VIEW
    TABLES (
        VIDEOS AS DEMO.DEMO.V_TRAFFIC_VIDEO_ANALYSIS
            PRIMARY KEY (VIDEO_ID)
            WITH SYNONYMS = ('traffic_videos', 'video_analysis', 'traffic_data', 'camera_analysis')
            COMMENT = 'Traffic video analysis results from Cortex AI gemini-3.1-pro.'
    )
    FACTS (
        VIDEOS.LATITUDE AS latitude COMMENT = 'GPS latitude of camera location.',
        VIDEOS.LONGITUDE AS longitude COMMENT = 'GPS longitude of camera location.',
        VIDEOS.VEHICLE_COUNT AS vehicle_count WITH SYNONYMS = ('vehicles', 'car_count', 'num_vehicles') COMMENT = 'Vehicles detected by AI.',
        VIDEOS.PEDESTRIAN_COUNT AS pedestrian_count WITH SYNONYMS = ('pedestrians', 'people_count') COMMENT = 'Pedestrians detected.',
        VIDEOS.LANE_COUNT AS lane_count WITH SYNONYMS = ('lanes', 'number_of_lanes') COMMENT = 'Traffic lanes visible.',
        VIDEOS.VIDEO_SIZE_BYTES AS video_size_bytes COMMENT = 'File size in bytes.',
        VIDEOS.VIDEO_DURATION_SECONDS AS video_duration_seconds WITH SYNONYMS = ('duration', 'clip_length') COMMENT = 'Video duration in seconds.'
    )
    DIMENSIONS (
        VIDEOS.CAMERA_ID AS camera_id WITH SYNONYMS = ('cam_id', 'camera_identifier') COMMENT = 'Unique camera ID.',
        VIDEOS.CAMERA_NAME AS camera_name WITH SYNONYMS = ('cam_name', 'location_name') COMMENT = 'Camera name with location.',
        VIDEOS.ROADWAY AS roadway WITH SYNONYMS = ('road', 'street', 'highway', 'route') COMMENT = 'Roadway name.',
        VIDEOS.DIRECTION AS direction WITH SYNONYMS = ('direction_of_travel', 'heading') COMMENT = 'Traffic direction.',
        VIDEOS.VIDEO_FILENAME AS video_filename WITH SYNONYMS = ('filename') COMMENT = 'Stage filename.',
        VIDEOS.TRAFFIC_DENSITY AS traffic_density WITH SYNONYMS = ('density', 'congestion', 'how_busy') COMMENT = 'Traffic density: empty/light/moderate/heavy/gridlock.',
        VIDEOS.CONGESTION_LEVEL AS congestion_level WITH SYNONYMS = ('flow_status', 'traffic_flow') COMMENT = 'Congestion level.',
        VIDEOS.ROAD_CONDITIONS AS road_conditions WITH SYNONYMS = ('road_surface', 'pavement') COMMENT = 'Road surface conditions.',
        VIDEOS.WEATHER_CONDITIONS AS weather_conditions WITH SYNONYMS = ('weather') COMMENT = 'Weather conditions.',
        VIDEOS.WEATHER_VISIBILITY AS weather_visibility WITH SYNONYMS = ('visibility') COMMENT = 'Visibility level.',
        VIDEOS.LIGHTING_CONDITIONS AS lighting_conditions WITH SYNONYMS = ('lighting') COMMENT = 'Lighting conditions.',
        VIDEOS.INCIDENTS_DETECTED AS incidents_detected WITH SYNONYMS = ('has_incident', 'accident', 'crash') COMMENT = 'Boolean: incident detected.',
        VIDEOS.INCIDENT_TYPES_TEXT AS incident_types_text WITH SYNONYMS = ('incident_type', 'accident_type') COMMENT = 'Type of incident.',
        VIDEOS.INCIDENT_SEVERITY AS incident_severity WITH SYNONYMS = ('severity') COMMENT = 'Incident severity.',
        VIDEOS.VEHICLE_TYPES_TEXT AS vehicle_types_text WITH SYNONYMS = ('car_types', 'vehicle_mix') COMMENT = 'Vehicle types detected.',
        VIDEOS.AI_SUMMARY AS ai_summary WITH SYNONYMS = ('summary', 'description') COMMENT = 'AI-generated scene summary.',
        VIDEOS.AI_MODEL_USED AS ai_model_used COMMENT = 'AI model name.',
        VIDEOS.PROCESSING_STATUS AS processing_status WITH SYNONYMS = ('status') COMMENT = 'Pipeline status.',
        VIDEOS.CAPTURE_TIMESTAMP AS capture_timestamp WITH SYNONYMS = ('captured_at', 'when_captured', 'timestamp') COMMENT = 'When captured.',
        VIDEOS.PROCESSED_AT AS processed_at WITH SYNONYMS = ('analyzed_at') COMMENT = 'When analyzed.'
    )
    METRICS (
        VIDEOS.TOTAL_VIDEOS AS COUNT(DISTINCT videos.video_id) COMMENT = 'Total analyzed videos.',
        VIDEOS.TOTAL_VEHICLES AS SUM(videos.vehicle_count) COMMENT = 'Sum of all vehicles detected.',
        VIDEOS.INCIDENT_COUNT AS COUNT(CASE WHEN videos.incidents_detected = TRUE THEN 1 END) COMMENT = 'Videos with incidents.',
        VIDEOS.CAMERAS_ACTIVE AS COUNT(DISTINCT videos.camera_id) COMMENT = 'Distinct cameras.',
        VIDEOS.AVG_VEHICLES AS AVG(videos.vehicle_count) COMMENT = 'Average vehicles per video.'
    )
    COMMENT = 'Semantic view for Traffic Video AI analysis. Supports NL queries about traffic conditions, incidents, vehicle counts, and camera coverage across New York State.'
    AI_SQL_GENERATION 'Use lowercase for traffic_density: empty, light, moderate, heavy, gridlock. For incidents use incidents_detected = TRUE. Time queries use capture_timestamp.';
