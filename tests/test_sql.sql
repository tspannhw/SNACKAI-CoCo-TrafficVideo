-- ============================================================
-- Traffic Video AI - SQL Verification Tests
-- Run these to verify the system is working correctly
-- ============================================================

USE WAREHOUSE INGEST;
USE DATABASE DEMO;
USE SCHEMA DEMO;

-- ============================================================
-- Test 1: Verify tables exist
-- ============================================================
SELECT 'TRAFFIC_CAMERAS_511NY' AS test_table, COUNT(*) AS row_count FROM DEMO.DEMO.TRAFFIC_CAMERAS_511NY
UNION ALL
SELECT 'TRAFFIC_VIDEOS', COUNT(*) FROM DEMO.DEMO.TRAFFIC_VIDEOS
UNION ALL
SELECT 'TRAFFIC_VIDEO_ALERTS', COUNT(*) FROM DEMO.DEMO.TRAFFIC_VIDEO_ALERTS;

-- ============================================================
-- Test 2: Verify VIDEOS stage has files
-- ============================================================
SELECT COUNT(*) AS video_file_count,
       SUM(SIZE) AS total_bytes,
       MAX(LAST_MODIFIED) AS latest_upload
FROM DIRECTORY(@DEMO.DEMO.VIDEOS);

-- ============================================================
-- Test 3: Test AI_COMPLETE with existing kitten.mp4
-- (This verifies the model is accessible and video processing works)
-- ============================================================
SELECT AI_COMPLETE(
    'gemini-3.1-pro',
    'Describe what you see in this video in exactly 2 sentences. Focus on the main subject and action.',
    TO_FILE('@DEMO.DEMO.VIDEOS', 'kitten.mp4')
) AS ai_response;

-- ============================================================
-- Test 4: Test structured JSON output with video
-- ============================================================
SELECT AI_COMPLETE(
    'gemini-3.1-pro',
    'Analyze this video and extract information about the subjects, their actions, and the environment.',
    TO_FILE('@DEMO.DEMO.VIDEOS', 'kitten.mp4'),
    {},
    {
        'type': 'json',
        'schema': {
            'type': 'object',
            'properties': {
                'subjects':     {'type': 'array', 'items': {'type': 'string'}},
                'actions':      {'type': 'array', 'items': {'type': 'string'}},
                'environment':  {'type': 'string'},
                'mood':         {'type': 'string'},
                'summary':      {'type': 'string'}
            },
            'required': ['subjects', 'actions', 'environment', 'summary']
        }
    }
) AS structured_response;

-- ============================================================
-- Test 5: Verify stored procedure exists and can be called
-- ============================================================
-- CALL DEMO.DEMO.ANALYZE_TRAFFIC_VIDEO('kitten.mp4');
-- SELECT * FROM DEMO.DEMO.TRAFFIC_VIDEOS WHERE video_filename = 'kitten.mp4';

-- ============================================================
-- Test 6: Verify view works
-- ============================================================
SELECT * FROM DEMO.DEMO.V_TRAFFIC_VIDEO_ANALYSIS LIMIT 5;

-- ============================================================
-- Test 7: Verify Cortex Search service exists
-- ============================================================
SHOW CORTEX SEARCH SERVICES IN DEMO.DEMO;

-- ============================================================
-- Test 8: Check processing status distribution
-- ============================================================
SELECT processing_status, COUNT(*) AS cnt
FROM DEMO.DEMO.TRAFFIC_VIDEOS
GROUP BY processing_status;
