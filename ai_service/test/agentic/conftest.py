# ai_service/test/agentic/conftest.py

import pytest

from test_tools_common import make_config


@pytest.fixture
def app_config(tmp_path):
    return make_config(tmp_path)