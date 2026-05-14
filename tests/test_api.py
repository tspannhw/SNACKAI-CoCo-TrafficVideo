"""
Tests for the Traffic Video AI FastAPI backend.
Run with: pytest tests/test_api.py -v
"""

import os
import sys

# Add project root to path so api module is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


def test_api_server_module_imports():
    """Verify api/server.py imports without error."""
    from api import server
    assert hasattr(server, 'app')
    assert hasattr(server, 'get_snowflake_connection')


def test_api_has_required_routes():
    """Verify FastAPI app has the expected route paths."""
    from api.server import app
    routes = [route.path for route in app.routes]
    assert '/api/health' in routes
    assert '/api/analyses' in routes
    assert '/api/metrics' in routes
    assert '/api/cameras' in routes


def test_api_health_endpoint():
    """Test health endpoint returns valid response."""
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get('/api/health')
    assert resp.status_code == 200
    data = resp.json()
    assert data['status'] == 'ok'
    assert 'timestamp' in data


def test_api_analyses_endpoint_requires_snowflake():
    """Test analyses endpoint handles Snowflake connection gracefully."""
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get('/api/analyses')
    # Should either succeed (if Snowflake is available) or return 503
    assert resp.status_code in (200, 503)
    if resp.status_code == 200:
        data = resp.json()
        assert isinstance(data, list)
        # Verify real data structure if records exist
        if len(data) > 0:
            record = data[0]
            assert 'video_id' in record
            assert 'camera_id' in record
            assert 'traffic_density' in record
            assert 'ai_summary' in record
            assert 'incidents_detected' in record
            assert isinstance(record['incidents_detected'], bool)


def test_api_metrics_endpoint_requires_snowflake():
    """Test metrics endpoint handles Snowflake connection gracefully."""
    from fastapi.testclient import TestClient
    from api.server import app

    client = TestClient(app)
    resp = client.get('/api/metrics')
    assert resp.status_code in (200, 503)
    if resp.status_code == 200:
        data = resp.json()
        assert 'total_videos' in data
        assert 'total_vehicles' in data
        assert 'incident_count' in data
        assert 'cameras_active' in data
        assert 'avg_congestion' in data
        assert isinstance(data['total_videos'], int)
        assert isinstance(data['total_vehicles'], int)


def test_api_no_simulated_data():
    """Verify the API module contains no hardcoded sample/simulated data."""
    api_path = os.path.join(os.path.dirname(__file__), '..', 'api', 'server.py')
    with open(api_path) as f:
        content = f.read()
    # Must not contain fake data patterns
    assert 'SAMPLE_' not in content
    assert 'sample_data' not in content
    assert 'mock_' not in content
    assert 'fake_' not in content
    assert 'hardcoded' not in content.lower()


def test_react_app_no_simulated_data():
    """Verify React App.tsx contains no hardcoded sample/simulated data."""
    app_path = os.path.join(os.path.dirname(__file__), '..', 'react-app', 'src', 'App.tsx')
    with open(app_path) as f:
        content = f.read()
    # Must not contain fake data patterns
    assert 'SAMPLE_ANALYSES' not in content
    assert 'SAMPLE_METRICS' not in content
    assert 'Sample data' not in content
    # Must contain real fetch calls
    assert "fetch('/api/analyses" in content
    assert "fetch('/api/metrics" in content
