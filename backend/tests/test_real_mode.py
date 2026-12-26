"""DEMO_MODE=false: what must be true before the app may hold a real Magic Hour key."""

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.__main__ import startup_lines
from app.catalog.catalog import Catalog
from app.config import Settings
from app.main import create_app
from app.precheck import planner_report, report
from app.providers.fake import FakeVideoProvider, first_frame
from app.providers.magic_hour import MagicHourProvider


@pytest.fixture
def real_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={
        "demo_mode": False, "magic_hour_api_key": SecretStr("mh-secret"), "host": "127.0.0.1",
        "default_budget": 500, "default_final_resolution": "480p"})


def test_needs_a_key(real_settings: Settings) -> None:
    with pytest.raises(RuntimeError, match="MAGIC_HOUR_API_KEY"):
        create_app(real_settings.model_copy(update={"magic_hour_api_key": SecretStr(" ")}))


def test_refuses_to_expose_a_real_key_to_the_network(real_settings: Settings) -> None:
    with pytest.raises(RuntimeError, match="HOST=127.0.0.1"):
        create_app(real_settings.model_copy(update={"host": "0.0.0.0"}))


def test_refuses_a_model_that_is_not_in_the_catalog(real_settings: Settings) -> None:
    with pytest.raises(RuntimeError, match="nope"):
        create_app(real_settings.model_copy(update={"video_models": "nope"}))


def test_demo_mode_never_builds_the_real_provider(settings: Settings) -> None:
    keyed = settings.model_copy(update={"magic_hour_api_key": SecretStr("mh-secret")})
    assert isinstance(create_app(keyed).state.gate._provider, FakeVideoProvider)


def test_the_test_plan_costs_437_with_rerolls_and_uses_only_allowed_models(
    real_settings: Settings,
) -> None:
    app = create_app(real_settings)
    assert isinstance(app.state.gate._provider, MagicHourProvider)
    with TestClient(app) as client:
        run = client.post("/api/runs", json={"idea": "a mug that keeps coffee hot"}).json()

    assert {shot["model"] for shot in run["shots"]} == {"ltx-2.5"}
    assert run["forecast"]["total"] == 437
    assert run["forecast"]["anchor"] + run["forecast"]["finals"] == 293
    assert run["budget"] == 500
    assert run["demo_mode"] is False


def test_the_scripted_plan_stays_inside_the_allowed_models(real_settings: Settings) -> None:
    only_wan = real_settings.model_copy(update={"video_models": "wan-3.0"})
    with TestClient(create_app(only_wan)) as client:
        run = client.post("/api/runs", json={"idea": "a mug"}).json()
    assert {shot["model"] for shot in run["shots"]} == {"wan-3.0"}


def test_demo_runs_never_carry_over_into_real_spending() -> None:
    demo, real = Settings(demo_mode=True), Settings(demo_mode=False)
    assert demo.database_url != real.database_url
    assert Settings(demo_mode=False, database_url="sqlite:///mine.db").database_url == "sqlite:///mine.db"


def test_a_whole_video_through_the_real_provider(real_settings: Settings, tiny_clip: Path) -> None:
    """Idea to finished MP4 with Magic Hour's answers mocked: 1 still and 3 clips are bought."""
    bought: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.startswith("/v1/estimate/"):
            return httpx.Response(200, json={"estimated_credits": 5 if "image" in path else 96})
        if path == "/v1/files/upload-urls":
            return httpx.Response(200, json={"items": [
                {"upload_url": "https://storage.test/put", "file_path": "api-assets/1.png"}]})
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "POST":
            bought.append(path)
            return httpx.Response(200, json={"id": str(len(bought))})
        if "-projects/" in path:
            still = "image" in path
            return httpx.Response(200, json={
                "status": "complete", "credits_charged": 5 if still else 96,
                "downloads": [{"url": f"https://cdn.test/{'a.png' if still else 'a.mp4'}"}]})
        return httpx.Response(200, content=tiny_clip.read_bytes() if path == "/a.mp4" else first_frame("x"))

    app = create_app(real_settings)
    app.state.gate._provider._http = httpx.Client(transport=httpx.MockTransport(handler))
    with TestClient(app) as client:
        run = client.post("/api/runs", json={"idea": "a mug that keeps coffee hot"}).json()
        url = f"/api/runs/{run['id']}"
        assert bought == []  # planning is free
        client.post(f"{url}/approve", json={"budget": 500, "forecast_total": 437})
        assert bought == ["/v1/ai-image-generator"]  # stops at the first frame
        client.post(f"{url}/anchor/accept")
        run = client.get(url).json()
        assert run["status"] == "DRAFTS_READY"
        assert all(shot["check"] is None for shot in run["shots"])
        for shot in run["shots"]:
            client.post(f"{url}/shots/{shot['id']}/approve")
        client.post(f"{url}/finalize")
        run = client.get(url).json()

    assert run["status"] == "FINAL_READY"
    assert bought == ["/v1/ai-image-generator"] + ["/v1/image-to-video"] * 3
    assert run["tally"]["spent"] == 293
    assert (real_settings.media_dir / run["id"] / "final.mp4").stat().st_size > 0


def test_no_scripted_verdict_on_real_video(real_settings: Settings) -> None:
    app = create_app(real_settings)
    assert app.state.check_factory is None


def test_startup_says_credits_are_real(real_settings: Settings) -> None:
    text = "\n".join(startup_lines(real_settings, environ={}))
    assert "REAL Magic Hour credits" in text
    assert "mh-secret" not in text


def _account(reload_status: str = "disabled", credits: int = 790) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"  # the pre-check may never create anything
        if request.url.path == "/v1/account":
            return httpx.Response(200, json={
                "credits": credits, "tier": "free", "auto_reload": {"status": reload_status}})
        price = 5 if request.url.path == "/v1/estimate/image" else 96
        return httpx.Response(200, json={"estimated_credits": price})

    return httpx.Client(transport=httpx.MockTransport(handler))


def _precheck(settings: Settings, http: httpx.Client) -> str:
    return "\n".join(report(MagicHourProvider("mh-secret", http, retry_wait=0),
                            Catalog.load(), settings))


def test_precheck_prints_the_live_cost(real_settings: Settings) -> None:
    text = _precheck(real_settings, _account())
    assert "790 credits" in text
    assert "293 credits" in text
    assert "auto reload" not in text.lower()


def test_precheck_warns_about_auto_reload_and_a_low_balance(real_settings: Settings) -> None:
    text = _precheck(real_settings, _account("active", 100))
    assert "Auto Reload is active" in text
    assert "not enough" in text


KEY_OK = {"data": {"limit_remaining": None, "is_free_tier": False}}


def _openrouter(settings: Settings, key: httpx.Response, gone: str = "", blind: str = "",
                ) -> tuple[list[str], bool]:
    """The planner check against a mocked OpenRouter that no longer serves `gone` and whose
    `blind` model takes text only."""
    ids = {settings.planner_model, settings.small_job_model, settings.fallback_model,
           settings.vision_model, settings.vision_fallback_model, settings.edit_model} - {gone}
    models = [{"id": name, "supported_parameters": ["structured_outputs"],
               "architecture": {"input_modalities": ["text"] if name == blind else ["text", "image"]}}
              for name in ids]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"  # free calls only: never a completion
        return key if request.url.path == "/api/v1/key" else httpx.Response(200, json={"data": models})

    keyed = settings.model_copy(update={"openrouter_api_key": SecretStr("sk-or-secret")})
    lines, ok = planner_report(keyed, httpx.Client(transport=httpx.MockTransport(handler)))
    assert "sk-or-secret" not in "\n".join(lines)
    return lines, ok


def test_precheck_passes_a_working_planner(real_settings: Settings) -> None:
    lines, ok = _openrouter(real_settings, httpx.Response(200, json=KEY_OK))
    assert ok and len(lines) == 1 and real_settings.planner_model in lines[0]


def test_precheck_stops_on_a_refused_openrouter_key(real_settings: Settings) -> None:
    refused = httpx.Response(401, json={"error": {"message": "User not found."}})
    lines, ok = _openrouter(real_settings, refused)
    assert not ok and "OPENROUTER_API_KEY" in lines[0]


def test_precheck_stops_on_a_key_with_nothing_left(real_settings: Settings) -> None:
    spent = httpx.Response(200, json={"data": {"limit_remaining": 0, "is_free_tier": False}})
    lines, ok = _openrouter(real_settings, spent)
    assert not ok and "limit" in lines[0]


def test_precheck_names_a_model_openrouter_dropped(real_settings: Settings) -> None:
    lines, ok = _openrouter(real_settings, httpx.Response(200, json=KEY_OK),
                            gone=real_settings.vision_model)
    text = "\n".join(lines)
    assert not ok and "VISION_MODEL" in text and real_settings.vision_model in text


def test_precheck_names_a_vision_model_that_cannot_see(real_settings: Settings) -> None:
    lines, ok = _openrouter(real_settings, httpx.Response(200, json=KEY_OK),
                            blind=real_settings.vision_model)
    assert not ok and "images" in "\n".join(lines)


def test_precheck_without_an_openrouter_key_uses_the_built_in_plan(real_settings: Settings) -> None:
    lines, ok = planner_report(real_settings, httpx.Client())
    assert ok and "built-in" in lines[0]


def test_precheck_survives_openrouter_being_down(real_settings: Settings) -> None:
    lines, ok = _openrouter(real_settings, httpx.Response(503, text="down"))
    assert not ok and "503" in lines[0]


def test_precheck_counts_every_picture(real_settings: Settings) -> None:
    full = real_settings.model_copy(update={"look_takes": 3, "shot_previews": True})
    text = _precheck(full, _account())
    assert "3 × 5 = 15 credits" in text  # photos to pick from; 3 shots, so the pictures too
    assert "A picture per shot (flux-2-klein, 640px): 3 × 5 = 15 credits" in text
    assert "One full video, no re-rolls: 318 credits" in text
