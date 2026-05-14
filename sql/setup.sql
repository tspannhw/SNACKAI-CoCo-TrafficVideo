-- ============================================================
-- Traffic Video AI Analysis System - SQL Setup
-- Uses Snowflake Cortex AI_COMPLETE with gemini-3.1-pro
-- for multimodal video analysis of traffic camera feeds
-- ============================================================
-- IMPORTANT: Run CORTEX_BASE_MODELS_REFRESH first if gemini-3.1-pro is not visible
-- IMPORTANT: Ensure cross-region inference is enabled for your account
-- ============================================================

USE WAREHOUSE INGEST;
USE DATABASE DEMO;
USE SCHEMA DEMO;

-- ============================================================
-- Step 1: Enable Gemini model access
-- ============================================================
-- NOTE: These require ACCOUNTADMIN. Run separately if needed.
-- CALL SNOWFLAKE.MODELS.CORTEX_BASE_MODELS_REFRESH();
-- ALTER ACCOUNT SET CORTEX_MODELS_ALLOWLIST = 'All';

-- ============================================================
-- Step 2: Ensure VIDEOS stage exists with directory enabled
-- ============================================================
CREATE STAGE IF NOT EXISTS DEMO.DEMO.VIDEOS
    DIRECTORY = (ENABLE = TRUE)
    ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')
    COMMENT = 'Stage for traffic camera video files for Cortex AI analysis';

-- ============================================================
-- Step 3: Camera metadata table from 511NY API
-- ============================================================
CREATE OR REPLACE TABLE DEMO.DEMO.TRAFFIC_CAMERAS_511NY (
    camera_id           VARCHAR(100)    NOT NULL PRIMARY KEY,
    camera_name         VARCHAR(500),
    latitude            FLOAT,
    longitude           FLOAT,
    video_url           VARCHAR(2000),
    image_url           VARCHAR(2000),
    roadway             VARCHAR(500),
    direction           VARCHAR(100),
    county              VARCHAR(100),
    region              VARCHAR(100),
    is_active           BOOLEAN         DEFAULT TRUE,
    last_seen_at        TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP(),
    created_at          TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP(),
    updated_at          TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP()
)
COMMENT = '511NY traffic camera metadata with video and image URLs';

-- ============================================================
-- Step 4: Main video analysis results table
-- ============================================================
CREATE OR REPLACE TABLE DEMO.DEMO.TRAFFIC_VIDEOS (
    video_id                VARCHAR(100)    NOT NULL PRIMARY KEY DEFAULT UUID_STRING(),
    camera_id               VARCHAR(100)    NOT NULL,
    camera_name             VARCHAR(500),
    latitude                FLOAT,
    longitude               FLOAT,
    roadway                 VARCHAR(500),
    direction               VARCHAR(100),
    video_url_source        VARCHAR(2000),
    video_filename          VARCHAR(500)    NOT NULL,
    video_stage             VARCHAR(200)    DEFAULT '@DEMO.DEMO.VIDEOS',
    video_size_bytes        NUMBER(38,0),
    video_duration_seconds  NUMBER(10,2),
    capture_timestamp       TIMESTAMP_NTZ   NOT NULL,
    -- AI Analysis: Raw JSON
    ai_analysis_raw         VARIANT,
    ai_model_used           VARCHAR(100)    DEFAULT 'gemini-3.1-pro',
    -- AI Analysis: Structured fields (extracted from JSON)
    traffic_density         VARCHAR(50),
    vehicle_count           NUMBER(10,0),
    vehicle_types           ARRAY,
    pedestrian_count        NUMBER(10,0),
    congestion_level        VARCHAR(50),
    speed_estimate          VARCHAR(100),
    road_conditions         VARCHAR(200),
    weather_visibility      VARCHAR(100),
    weather_conditions      VARCHAR(200),
    time_of_day_detected    VARCHAR(50),
    lighting_conditions     VARCHAR(100),
    incidents_detected      BOOLEAN         DEFAULT FALSE,
    incident_types          ARRAY,
    incident_severity       VARCHAR(50),
    lane_count              NUMBER(5,0),
    lane_usage              VARCHAR(500),
    notable_observations    ARRAY,
    signage_detected        ARRAY,
    infrastructure_notes    VARCHAR(1000),
    -- Processing metadata
    processing_status       VARCHAR(20)     DEFAULT 'pending',
    processing_error        VARCHAR(2000),
    processed_at            TIMESTAMP_NTZ,
    created_at              TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP()
)
COMMENT = 'Traffic camera video analysis results from Cortex AI gemini-3.1-pro';

-- ============================================================
-- Step 5: Stored Procedure - Analyze a single traffic video
-- ============================================================
CREATE OR REPLACE PROCEDURE DEMO.DEMO.ANALYZE_TRAFFIC_VIDEO(
    P_VIDEO_FILENAME VARCHAR
)
RETURNS OBJECT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    result VARIANT;
    video_file FILE;
BEGIN
    -- Refresh stage directory to pick up new files
    ALTER STAGE DEMO.DEMO.VIDEOS REFRESH;

    -- Run AI_COMPLETE with traffic-optimized prompt and JSON schema
    SELECT AI_COMPLETE(
        'gemini-3.1-pro',
        'You are an expert traffic analyst reviewing live traffic camera video footage. ' ||
        'Analyze this traffic video carefully and extract detailed traffic intelligence. ' ||
        'Count vehicles precisely by type. Assess congestion levels, detect any incidents, ' ||
        'note road conditions, weather visibility, and any safety concerns. ' ||
        'Pay attention to: traffic flow direction, lane usage, pedestrian activity, ' ||
        'traffic signal states, construction zones, and unusual events. ' ||
        'Respond in JSON format with the required fields.',
        TO_FILE('@DEMO.DEMO.VIDEOS', :P_VIDEO_FILENAME),
        {},
        {
            'type': 'json',
            'schema': {
                'type': 'object',
                'properties': {
                    'traffic_density':      {'type': 'string', 'enum': ['empty', 'light', 'moderate', 'heavy', 'gridlock']},
                    'vehicle_count':        {'type': 'integer'},
                    'vehicle_types':        {'type': 'array', 'items': {'type': 'string'}},
                    'pedestrian_count':     {'type': 'integer'},
                    'congestion_level':     {'type': 'string', 'enum': ['free_flow', 'light_congestion', 'moderate_congestion', 'heavy_congestion', 'standstill']},
                    'speed_estimate':       {'type': 'string'},
                    'road_conditions':      {'type': 'string'},
                    'weather_visibility':   {'type': 'string', 'enum': ['clear', 'hazy', 'foggy', 'rainy', 'snowy', 'night_clear', 'night_limited']},
                    'weather_conditions':   {'type': 'string'},
                    'time_of_day_detected': {'type': 'string', 'enum': ['dawn', 'morning', 'midday', 'afternoon', 'dusk', 'night']},
                    'lighting_conditions':  {'type': 'string'},
                    'incidents_detected':   {'type': 'boolean'},
                    'incident_types':       {'type': 'array', 'items': {'type': 'string'}},
                    'incident_severity':    {'type': 'string', 'enum': ['none', 'minor', 'moderate', 'severe', 'critical']},
                    'lane_count':           {'type': 'integer'},
                    'lane_usage':           {'type': 'string'},
                    'notable_observations': {'type': 'array', 'items': {'type': 'string'}},
                    'signage_detected':     {'type': 'array', 'items': {'type': 'string'}},
                    'infrastructure_notes': {'type': 'string'},
                    'summary':             {'type': 'string'}
                },
                'required': ['traffic_density', 'vehicle_count', 'vehicle_types',
                            'congestion_level', 'road_conditions', 'weather_visibility',
                            'incidents_detected', 'incident_types', 'notable_observations', 'summary']
            }
        }
    ) INTO :result;

    -- Update the record if it exists, otherwise insert new
    MERGE INTO DEMO.DEMO.TRAFFIC_VIDEOS AS target
    USING (SELECT :P_VIDEO_FILENAME AS video_filename) AS source
    ON target.video_filename = source.video_filename
       AND target.processing_status = 'pending'
    WHEN MATCHED THEN UPDATE SET
        ai_analysis_raw         = PARSE_JSON(:result),
        traffic_density         = PARSE_JSON(:result):traffic_density::VARCHAR,
        vehicle_count           = PARSE_JSON(:result):vehicle_count::NUMBER,
        vehicle_types           = PARSE_JSON(:result):vehicle_types,
        pedestrian_count        = PARSE_JSON(:result):pedestrian_count::NUMBER,
        congestion_level        = PARSE_JSON(:result):congestion_level::VARCHAR,
        speed_estimate          = PARSE_JSON(:result):speed_estimate::VARCHAR,
        road_conditions         = PARSE_JSON(:result):road_conditions::VARCHAR,
        weather_visibility      = PARSE_JSON(:result):weather_visibility::VARCHAR,
        weather_conditions      = PARSE_JSON(:result):weather_conditions::VARCHAR,
        time_of_day_detected    = PARSE_JSON(:result):time_of_day_detected::VARCHAR,
        lighting_conditions     = PARSE_JSON(:result):lighting_conditions::VARCHAR,
        incidents_detected      = PARSE_JSON(:result):incidents_detected::BOOLEAN,
        incident_types          = PARSE_JSON(:result):incident_types,
        incident_severity       = PARSE_JSON(:result):incident_severity::VARCHAR,
        lane_count              = PARSE_JSON(:result):lane_count::NUMBER,
        lane_usage              = PARSE_JSON(:result):lane_usage::VARCHAR,
        notable_observations    = PARSE_JSON(:result):notable_observations,
        signage_detected        = PARSE_JSON(:result):signage_detected,
        infrastructure_notes    = PARSE_JSON(:result):infrastructure_notes::VARCHAR,
        processing_status       = 'completed',
        processed_at            = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (
        video_filename, ai_analysis_raw, traffic_density, vehicle_count, vehicle_types,
        pedestrian_count, congestion_level, speed_estimate, road_conditions,
        weather_visibility, weather_conditions, time_of_day_detected, lighting_conditions,
        incidents_detected, incident_types, incident_severity, lane_count, lane_usage,
        notable_observations, signage_detected, infrastructure_notes,
        processing_status, processed_at, capture_timestamp
    ) VALUES (
        :P_VIDEO_FILENAME,
        PARSE_JSON(:result),
        PARSE_JSON(:result):traffic_density::VARCHAR,
        PARSE_JSON(:result):vehicle_count::NUMBER,
        PARSE_JSON(:result):vehicle_types,
        PARSE_JSON(:result):pedestrian_count::NUMBER,
        PARSE_JSON(:result):congestion_level::VARCHAR,
        PARSE_JSON(:result):speed_estimate::VARCHAR,
        PARSE_JSON(:result):road_conditions::VARCHAR,
        PARSE_JSON(:result):weather_visibility::VARCHAR,
        PARSE_JSON(:result):weather_conditions::VARCHAR,
        PARSE_JSON(:result):time_of_day_detected::VARCHAR,
        PARSE_JSON(:result):lighting_conditions::VARCHAR,
        PARSE_JSON(:result):incidents_detected::BOOLEAN,
        PARSE_JSON(:result):incident_types,
        PARSE_JSON(:result):incident_severity::VARCHAR,
        PARSE_JSON(:result):lane_count::NUMBER,
        PARSE_JSON(:result):lane_usage::VARCHAR,
        PARSE_JSON(:result):notable_observations,
        PARSE_JSON(:result):signage_detected,
        PARSE_JSON(:result):infrastructure_notes::VARCHAR,
        'completed',
        CURRENT_TIMESTAMP(),
        CURRENT_TIMESTAMP()
    );

    RETURN PARSE_JSON(:result);
EXCEPTION
    WHEN OTHER THEN
        -- Update status to failed if record exists
        UPDATE DEMO.DEMO.TRAFFIC_VIDEOS
        SET processing_status = 'failed',
            processing_error = SQLSTATE || ' - ' || SQLERRM,
            processed_at = CURRENT_TIMESTAMP()
        WHERE video_filename = :P_VIDEO_FILENAME
            AND processing_status = 'pending';
        RETURN OBJECT_CONSTRUCT('error', TRUE, 'sqlstate', SQLSTATE, 'message', SQLERRM);
END;
$$;

-- ============================================================
-- Step 6: Batch analysis procedure - process all pending videos
-- ============================================================
CREATE OR REPLACE PROCEDURE DEMO.DEMO.ANALYZE_ALL_PENDING_VIDEOS()
RETURNS OBJECT
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    processed_count NUMBER DEFAULT 0;
    error_count NUMBER DEFAULT 0;
    cur CURSOR FOR
        SELECT video_filename
        FROM DEMO.DEMO.TRAFFIC_VIDEOS
        WHERE processing_status = 'pending'
        ORDER BY created_at;
BEGIN
    FOR rec IN cur DO
        BEGIN
            CALL DEMO.DEMO.ANALYZE_TRAFFIC_VIDEO(rec.video_filename);
            processed_count := processed_count + 1;
        EXCEPTION
            WHEN OTHER THEN
                error_count := error_count + 1;
        END;
    END FOR;

    RETURN OBJECT_CONSTRUCT(
        'processed', processed_count,
        'errors', error_count,
        'total', processed_count + error_count
    );
END;
$$;

-- ============================================================
-- Step 7: Flattened view for dashboards and search
-- ============================================================
CREATE OR REPLACE VIEW DEMO.DEMO.V_TRAFFIC_VIDEO_ANALYSIS AS
SELECT
    tv.video_id,
    tv.camera_id,
    tv.camera_name,
    tv.latitude,
    tv.longitude,
    tv.roadway,
    tv.direction,
    tv.video_filename,
    tv.video_size_bytes,
    tv.video_duration_seconds,
    tv.capture_timestamp,
    tv.ai_model_used,
    tv.traffic_density,
    tv.vehicle_count,
    ARRAY_TO_STRING(tv.vehicle_types, ', ') AS vehicle_types_text,
    tv.pedestrian_count,
    tv.congestion_level,
    tv.speed_estimate,
    tv.road_conditions,
    tv.weather_visibility,
    tv.weather_conditions,
    tv.time_of_day_detected,
    tv.lighting_conditions,
    tv.incidents_detected,
    ARRAY_TO_STRING(tv.incident_types, ', ') AS incident_types_text,
    tv.incident_severity,
    tv.lane_count,
    tv.lane_usage,
    ARRAY_TO_STRING(tv.notable_observations, '. ') AS notable_observations_text,
    ARRAY_TO_STRING(tv.signage_detected, ', ') AS signage_text,
    tv.infrastructure_notes,
    tv.ai_analysis_raw:summary::VARCHAR AS ai_summary,
    tv.processing_status,
    tv.processed_at,
    tv.created_at,
    -- Searchable text blob for Cortex Search
    CONCAT_WS(' | ',
        tv.camera_name,
        tv.roadway,
        tv.traffic_density,
        tv.congestion_level,
        tv.road_conditions,
        tv.weather_visibility,
        ARRAY_TO_STRING(tv.vehicle_types, ', '),
        ARRAY_TO_STRING(tv.incident_types, ', '),
        ARRAY_TO_STRING(tv.notable_observations, '. '),
        tv.ai_analysis_raw:summary::VARCHAR
    ) AS searchable_text
FROM DEMO.DEMO.TRAFFIC_VIDEOS tv
WHERE tv.processing_status = 'completed';

-- ============================================================
-- Step 8: Cortex Search service for natural language queries
-- ============================================================
CREATE OR REPLACE CORTEX SEARCH SERVICE DEMO.DEMO.TRAFFIC_VIDEO_SEARCH
    ON searchable_text
    ATTRIBUTES camera_name, roadway, traffic_density, congestion_level, incidents_detected
    WAREHOUSE = INGEST
    TARGET_LAG = '1 hour'
    COMMENT = 'Search service for traffic video AI analysis results'
AS (
    SELECT
        video_id,
        camera_name,
        roadway,
        traffic_density,
        congestion_level,
        incidents_detected,
        searchable_text,
        capture_timestamp
    FROM DEMO.DEMO.V_TRAFFIC_VIDEO_ANALYSIS
);

-- ============================================================
-- Step 9: Notification integration for Slack alerts
-- ============================================================
-- CREATE OR REPLACE NOTIFICATION INTEGRATION TRAFFIC_VIDEO_SLACK
--     TYPE = QUEUE
--     NOTIFICATION_PROVIDER = WEBHOOK
--     WEBHOOK_URL = '<YOUR_SLACK_WEBHOOK_URL>'
--     ALLOWED_RECIPIENTS = ('<YOUR_SLACK_WEBHOOK_URL>')
--     COMMENT = 'Slack webhook for traffic video incident alerts';

-- ============================================================
-- Step 10: Alert for high-congestion or incidents
-- ============================================================
CREATE OR REPLACE ALERT DEMO.DEMO.TRAFFIC_VIDEO_INCIDENT_ALERT
    WAREHOUSE = INGEST
    SCHEDULE = '5 MINUTE'
    IF (EXISTS (
        SELECT 1
        FROM DEMO.DEMO.TRAFFIC_VIDEOS
        WHERE processing_status = 'completed'
          AND incidents_detected = TRUE
          AND processed_at > DATEADD('minute', -6, CURRENT_TIMESTAMP())
    ))
    THEN
        INSERT INTO DEMO.DEMO.TRAFFIC_VIDEO_ALERTS (
            alert_type, video_id, camera_name, roadway, incident_types, severity, alert_timestamp
        )
        SELECT
            'INCIDENT_DETECTED',
            video_id,
            camera_name,
            roadway,
            incident_types,
            incident_severity,
            CURRENT_TIMESTAMP()
        FROM DEMO.DEMO.TRAFFIC_VIDEOS
        WHERE processing_status = 'completed'
          AND incidents_detected = TRUE
          AND processed_at > DATEADD('minute', -6, CURRENT_TIMESTAMP());

-- Alerts table
CREATE TABLE IF NOT EXISTS DEMO.DEMO.TRAFFIC_VIDEO_ALERTS (
    alert_id            VARCHAR(100)    DEFAULT UUID_STRING() PRIMARY KEY,
    alert_type          VARCHAR(50)     NOT NULL,
    video_id            VARCHAR(100),
    camera_name         VARCHAR(500),
    roadway             VARCHAR(500),
    incident_types      ARRAY,
    severity            VARCHAR(50),
    acknowledged        BOOLEAN         DEFAULT FALSE,
    alert_timestamp     TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP()
)
COMMENT = 'Traffic video incident alerts from AI analysis';

-- ============================================================
-- Step 11: Resource budget for Cortex Agent usage
-- ============================================================
-- CREATE OR REPLACE RESOURCE MONITOR TRAFFIC_VIDEO_AI_BUDGET
--     WITH CREDIT_QUOTA = 100
--     FREQUENCY = MONTHLY
--     START_TIMESTAMP = IMMEDIATELY
--     TRIGGERS
--         ON 75 PERCENT DO NOTIFY
--         ON 90 PERCENT DO NOTIFY
--         ON 100 PERCENT DO SUSPEND;

-- ============================================================
-- Step 12: Grants (informational - managed by platform team)
-- ============================================================
-- GRANT USAGE ON STAGE DEMO.DEMO.VIDEOS TO ROLE DATA_ENGINEER;
-- GRANT SELECT ON TABLE DEMO.DEMO.TRAFFIC_VIDEOS TO ROLE DATA_ANALYST;
-- GRANT SELECT ON VIEW DEMO.DEMO.V_TRAFFIC_VIDEO_ANALYSIS TO ROLE DATA_ANALYST;

-- ============================================================
-- Verification: Test with existing kitten.mp4
-- ============================================================
-- INSERT INTO DEMO.DEMO.TRAFFIC_VIDEOS (video_filename, camera_id, capture_timestamp)
-- VALUES ('kitten.mp4', 'TEST_001', CURRENT_TIMESTAMP());
-- CALL DEMO.DEMO.ANALYZE_TRAFFIC_VIDEO('kitten.mp4');
-- SELECT * FROM DEMO.DEMO.TRAFFIC_VIDEOS WHERE video_filename = 'kitten.mp4';
