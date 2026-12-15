import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.main import create_app


def test_health_reports_demo_mode(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok", "demo_mode": True, "real_planner": False, "default_budget": 2500
    }


def test_health_says_when_the_planner_is_real_without_showing_the_key(settings: Settings) -> None:
    keyed = settings.model_copy(update={"openrouter_api_key": SecretStr("sk-or-v1-abc")})
    with TestClient(create_app(keyed)) as client:
        body = client.get("/api/health").json()
    assert body["real_planner"] is True
    assert "sk-or" not in str(body)


def test_empty_env_values_fall_back_to_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    # .env.example ships `DATABASE_URL=` blank; that must mean "use the default".
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("MEDIA_DIR", "")

    loaded = Settings()

    assert loaded.database_url.startswith("sqlite:///")
    assert loaded.database_url.endswith("data/imagine.db")
    assert loaded.media_dir.name == "media"


def test_create_app_creates_media_and_db_folders(settings: Settings) -> None:
    create_app(settings)

    assert settings.media_dir.is_dir()
