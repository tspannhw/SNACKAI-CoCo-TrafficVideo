"""
Tests for Traffic Video AI Analysis System
Run with: pytest tests/ -v
"""
import os
import json


def test_env_example_exists():
    """Verify .env.example has all required keys."""
    env_path = os.path.join(os.path.dirname(__file__), '..', '.env.example')
    assert os.path.exists(env_path), ".env.example must exist"
    with open(env_path) as f:
        content = f.read()
    required_keys = [
        'SNOW_ACCOUNT',
        'SNOW_USER',
        'SNOW_PRIVATE_KEY_PATH',
        'SNOW_WAREHOUSE',
        'SNOW_DATABASE',
        'SNOW_SCHEMA',
        'API_511NY_KEY',
        'SLACK_WEBHOOK_URL',
    ]
    for key in required_keys:
        assert key in content, f"Missing required key: {key}"


def test_sql_setup_file_valid():
    """Verify SQL setup file contains expected objects."""
    sql_path = os.path.join(os.path.dirname(__file__), '..', 'sql', 'setup.sql')
    assert os.path.exists(sql_path), "sql/setup.sql must exist"
    with open(sql_path) as f:
        content = f.read()
    assert 'TRAFFIC_CAMERAS_511NY' in content
    assert 'TRAFFIC_VIDEOS' in content
    assert 'ANALYZE_TRAFFIC_VIDEO' in content
    assert 'ANALYZE_ALL_PENDING_VIDEOS' in content
    assert 'V_TRAFFIC_VIDEO_ANALYSIS' in content
    assert 'TRAFFIC_VIDEO_SEARCH' in content
    assert 'gemini-3.1-pro' in content
    assert 'AI_COMPLETE' in content


def test_gitignore_blocks_secrets():
    """Verify .gitignore blocks sensitive files."""
    gi_path = os.path.join(os.path.dirname(__file__), '..', '.gitignore')
    assert os.path.exists(gi_path), ".gitignore must exist"
    with open(gi_path) as f:
        content = f.read()
    blocked = ['.env', '*.pem', '*.key', 'AGENTS.md', 'credentials.json']
    for item in blocked:
        assert item in content, f".gitignore must block: {item}"


def test_manage_script_executable():
    """Verify manage.sh exists and is executable."""
    script_path = os.path.join(os.path.dirname(__file__), '..', 'manage.sh')
    assert os.path.exists(script_path), "manage.sh must exist"
    assert os.access(script_path, os.X_OK), "manage.sh must be executable"


def test_fetch_script_structure():
    """Verify fetch_cameras.py has expected functions."""
    script_path = os.path.join(os.path.dirname(__file__), '..', 'scripts', 'fetch_cameras.py')
    assert os.path.exists(script_path), "scripts/fetch_cameras.py must exist"
    with open(script_path) as f:
        content = f.read()
    assert 'def fetch_cameras' in content or 'def main' in content
    assert 'ffmpeg' in content
    assert '511ny' in content.lower() or 'getcameras' in content.lower()
    assert 'DEMO.DEMO.VIDEOS' in content or 'VIDEOS' in content


def test_nifi_flow_valid_json():
    """Verify NiFi flow is valid JSON with expected structure."""
    flow_path = os.path.join(os.path.dirname(__file__), '..', 'scripts', 'nifi', 'traffic_video_flow.json')
    assert os.path.exists(flow_path), "NiFi flow JSON must exist"
    with open(flow_path) as f:
        data = json.load(f)
    # Should have processors or process groups
    assert isinstance(data, dict), "Flow must be a JSON object"


def test_react_app_package_json():
    """Verify React app has valid package.json."""
    pkg_path = os.path.join(os.path.dirname(__file__), '..', 'react-app', 'package.json')
    assert os.path.exists(pkg_path), "react-app/package.json must exist"
    with open(pkg_path) as f:
        data = json.load(f)
    assert 'react' in data.get('dependencies', {})
    assert 'scripts' in data
    assert 'dev' in data['scripts']
    assert 'build' in data['scripts']


def test_no_hardcoded_credentials():
    """Scan key files for hardcoded credentials."""
    project_root = os.path.join(os.path.dirname(__file__), '..')
    sensitive_patterns = [
        'password',
        'secret_key',
        'private_key_data',
        'Bearer ',
        'sk-',
    ]
    files_to_check = [
        'scripts/fetch_cameras.py',
        'sql/setup.sql',
        'manage.sh',
    ]
    for filepath in files_to_check:
        full_path = os.path.join(project_root, filepath)
        if os.path.exists(full_path):
            with open(full_path) as f:
                content = f.read().lower()
            for pattern in sensitive_patterns:
                # Allow references in comments/variable names but not actual values
                lines_with_pattern = [
                    line for line in content.split('\n')
                    if pattern.lower() in line and '=' in line and not line.strip().startswith('#')
                ]
                for line in lines_with_pattern:
                    # Should be reading from env, not hardcoded
                    assert 'os.environ' in line or 'os.getenv' in line or \
                           '${' in line or 'env' in line or \
                           'none' in line or '""' in line or "''" in line or \
                           'path' in line or '{' in line, \
                        f"Possible hardcoded credential in {filepath}: {line.strip()}"
