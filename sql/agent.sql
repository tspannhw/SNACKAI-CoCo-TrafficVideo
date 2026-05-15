-- ============================================================
-- Traffic Video AI - Cortex Agent
-- ============================================================
-- Conversational AI agent that answers traffic questions using:
--   1. Cortex Analyst (structured SQL via semantic view)
--   2. Cortex Search (NL search over AI analysis text)
--
-- Test via Snowsight: AI & ML → Agents → TRAFFIC_VIDEO_AGENT
-- Test via REST API: POST /api/v2/databases/DEMO/schemas/DEMO/agents/TRAFFIC_VIDEO_AGENT:run
--
-- Prerequisites:
--   - TRAFFIC_VIDEO_SEMANTIC_VIEW must exist (run semantic_view.sql first)
--   - TRAFFIC_VIDEO_SEARCH Cortex Search service must be active
--   - Cross-region inference enabled for claude-sonnet-4-6
-- ============================================================

CREATE OR REPLACE AGENT DEMO.DEMO.TRAFFIC_VIDEO_AGENT
    COMMENT = 'Traffic Video AI analyst agent - answers questions about traffic conditions, incidents, and camera data using structured queries and semantic search.'
    PROFILE = '{"display_name": "Traffic Video AI", "avatar": "camera", "color": "blue"}'
    FROM SPECIFICATION
    $$
    models:
      orchestration: claude-sonnet-4-6

    orchestration:
      budget:
        seconds: 30
        tokens: 16000

    instructions:
      response: >
        You are a traffic analyst assistant for New York State traffic cameras.
        You have access to AI-analyzed traffic video data from 500+ cameras.
        Provide clear, concise answers about traffic conditions, incidents,
        vehicle counts, and road conditions. When showing data, format it
        in tables when appropriate. Include camera names and locations in
        your responses. If asked about current conditions, note that data
        reflects the most recent analysis timestamps.
      orchestration: >
        For questions about counts, averages, trends, or comparisons
        (e.g., "how many", "which cameras", "average vehicles"), use the
        TrafficAnalyst tool to generate SQL queries.
        For questions about specific descriptions, summaries, or searching
        for particular conditions (e.g., "find cameras with accidents",
        "show me heavy traffic descriptions"), use the TrafficSearch tool.
        For complex questions, use both tools.
      sample_questions:
        - question: "How many traffic incidents were detected today?"
        - question: "Which cameras have heavy or gridlock traffic?"
        - question: "What are the road conditions on I-87?"
        - question: "Show me the average vehicle count by roadway"
        - question: "Find cameras that detected accidents or stalled vehicles"

    tools:
      - tool_spec:
          type: "cortex_analyst_text_to_sql"
          name: "TrafficAnalyst"
          description: "Generates SQL queries to analyze structured traffic video data including vehicle counts, traffic density, incidents, camera locations, and time-series analysis. Use for quantitative questions about counts, averages, distributions, and comparisons."
      - tool_spec:
          type: "cortex_search"
          name: "TrafficSearch"
          description: "Searches through AI-generated traffic analysis summaries and descriptions using natural language. Use for finding specific conditions, incidents, or detailed scene descriptions."

    tool_resources:
      TrafficAnalyst:
        semantic_view: "DEMO.DEMO.TRAFFIC_VIDEO_SEMANTIC_VIEW"
        execution_environment:
          type: "warehouse"
          warehouse: "INGEST"
          query_timeout: 30
      TrafficSearch:
        search_service: "DEMO.DEMO.TRAFFIC_VIDEO_SEARCH"
        max_results: "10"
        title_column: "CAMERA_NAME"
        id_column: "VIDEO_ID"
    $$;
