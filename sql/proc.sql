CREATE OR REPLACE PROCEDURE DEMO.DEMO.ANALYZE_TRAFFIC_VIDEO("P_VIDEO_FILENAME" VARCHAR)
RETURNS OBJECT
LANGUAGE SQL
EXECUTE AS OWNER
AS '
DECLARE
    result VARIANT;
    video_file FILE;
BEGIN
    -- Refresh stage directory to pick up new files
    ALTER STAGE DEMO.DEMO.VIDEOS REFRESH;

    -- Sync Raw
    CALL DEMO.DEMO.SP_INSERT_MISSING_VIDEO(:P_VIDEO_FILENAME);
    
    -- Run AI_COMPLETE with traffic-optimized prompt and JSON schema
    SELECT AI_COMPLETE(
        ''gemini-3.1-pro'',
        ''You are an expert traffic analyst reviewing live traffic camera video footage. '' ||
        ''Analyze this traffic video carefully and extract detailed traffic intelligence. '' ||
        ''Count vehicles precisely by type. Assess congestion levels, detect any incidents, '' ||
        ''note road conditions, weather visibility, and any safety concerns. '' ||
        ''Pay attention to: traffic flow direction, lane usage, pedestrian activity, '' ||
        ''traffic signal states, construction zones, and unusual events. '' ||
        ''Respond in JSON format with the required fields.'',
        TO_FILE(''@DEMO.DEMO.VIDEOS'', :P_VIDEO_FILENAME),
        {},
        {
            ''type'': ''json'',
            ''schema'': {
                ''type'': ''object'',
                ''properties'': {
                    ''traffic_density'':      {''type'': ''string'', ''enum'': [''empty'', ''light'', ''moderate'', ''heavy'', ''gridlock'']},
                    ''vehicle_count'':        {''type'': ''integer''},
                    ''vehicle_types'':        {''type'': ''array'', ''items'': {''type'': ''string''}},
                    ''pedestrian_count'':     {''type'': ''integer''},
                    ''congestion_level'':     {''type'': ''string'', ''enum'': [''free_flow'', ''light_congestion'', ''moderate_congestion'', ''heavy_congestion'', ''standstill'']},
                    ''speed_estimate'':       {''type'': ''string''},
                    ''road_conditions'':      {''type'': ''string''},
                    ''weather_visibility'':   {''type'': ''string'', ''enum'': [''clear'', ''hazy'', ''foggy'', ''rainy'', ''snowy'', ''night_clear'', ''night_limited'']},
                    ''weather_conditions'':   {''type'': ''string''},
                    ''time_of_day_detected'': {''type'': ''string'', ''enum'': [''dawn'', ''morning'', ''midday'', ''afternoon'', ''dusk'', ''night'']},
                    ''lighting_conditions'':  {''type'': ''string''},
                    ''incidents_detected'':   {''type'': ''boolean''},
                    ''incident_types'':       {''type'': ''array'', ''items'': {''type'': ''string''}},
                    ''incident_severity'':    {''type'': ''string'', ''enum'': [''none'', ''minor'', ''moderate'', ''severe'', ''critical'']},
                    ''lane_count'':           {''type'': ''integer''},
                    ''lane_usage'':           {''type'': ''string''},
                    ''notable_observations'': {''type'': ''array'', ''items'': {''type'': ''string''}},
                    ''signage_detected'':     {''type'': ''array'', ''items'': {''type'': ''string''}},
                    ''infrastructure_notes'': {''type'': ''string''},
                    ''summary'':             {''type'': ''string''}
                },
                ''required'': [''traffic_density'', ''vehicle_count'', ''vehicle_types'',
                            ''congestion_level'', ''road_conditions'', ''weather_visibility'',
                            ''incidents_detected'', ''incident_types'', ''notable_observations'', ''summary'']
            }
        }
    ) INTO :result;

    -- Update the record if it exists, otherwise insert new
    MERGE INTO DEMO.DEMO.TRAFFIC_VIDEOS AS target
    USING (SELECT :P_VIDEO_FILENAME AS video_filename) AS source
    ON target.video_filename = source.video_filename
       AND target.processing_status = ''pending''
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
        processing_status       = ''completed'',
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
        ''completed'',
        CURRENT_TIMESTAMP(),
        CURRENT_TIMESTAMP()
    );

    RETURN PARSE_JSON(:result);
EXCEPTION
    WHEN OTHER THEN
        -- Update status to failed if record exists
        UPDATE DEMO.DEMO.TRAFFIC_VIDEOS
        SET processing_status = ''failed'',
            processing_error = SQLSTATE || '' - '' || SQLERRM,
            processed_at = CURRENT_TIMESTAMP()
        WHERE video_filename = :P_VIDEO_FILENAME
            AND processing_status = ''pending'';
        RETURN OBJECT_CONSTRUCT(''error'', TRUE, ''sqlstate'', SQLSTATE, ''message'', SQLERRM);
END;
';
