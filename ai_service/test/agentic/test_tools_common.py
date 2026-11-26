# ai_service/test/agentic/test_tools_common.py
from types import SimpleNamespace


def make_config(tmp_path, *, rapid_api_key="", serper_api_key=""):
    return SimpleNamespace(
        environment="test",
        storage=SimpleNamespace(
            data_dir=tmp_path / "data",
            db_dir=tmp_path / "db",
            pending_review_file=tmp_path / "pending_review.json",
        ),
        domain=SimpleNamespace(
            default_recovery_days=7,
            local_transport_daily_cost_usd=20.0,
        ),
        api=SimpleNamespace(
            rapid_api_key=rapid_api_key,
            skyscanner_cookie=None,
            serper_api_key=serper_api_key,
        ),
    )
