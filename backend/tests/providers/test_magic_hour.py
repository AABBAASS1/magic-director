"""MagicHourProvider: request shapes, prices, and which failures may have cost money.

Every test uses httpx.MockTransport; nothing here touches the network.
"""

import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from sqlmodel import Session

from app.catalog.catalog import Catalog
from app.providers.base import JobSpec, ProviderRejected
from app.providers.magic_hour import MagicHourProvider
from app.runs.models import JobKind, JobState, Run, RunStatus, utc_now
from app.spend.gate import BudgetExceeded, SpendGate

SECRET = "mh-secret"
Handler = Callable[[httpx.Request], httpx.Response]


class FakeApi:
    """A tiny Magic Hour: answers by path and records every request."""

    def __init__(self) -> None:
        self.seen: list[httpx.Request] = []
        self.answers: dict[str, list[httpx.Response | Exception]] = {}
        self.price_per_second = 24

    def on(self, path: str, *answers: httpx.Response | Exception) -> None:
        self.answers[path] = list(answers)

    def calls(self, path: str) -> list[httpx.Request]:
        return [r for r in self.seen if r.url.path == path]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        path = request.url.path
        if self.answers.get(path):
            queue = self.answers[path]
            answer = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(answer, Exception):
                raise answer
            return answer
        if path == "/v1/estimate/video":
            seconds = float(request.url.params["end_seconds"])
            return httpx.Response(200, json={"estimated_credits": int(seconds * self.price_per_second)})
        if path == "/v1/estimate/image":
            return httpx.Response(200, json={"estimated_credits": 5})
        if path == "/v1/files/upload-urls":
            return httpx.Response(200, json={"items": [{
                "upload_url": "https://storage.test/put?sig=1", "file_path": "api-assets/a/1.png",
                "expires_at": "x"}]})
        if request.url.host == "storage.test":
            return httpx.Response(200)
        if path in ("/v1/image-to-video", "/v1/ai-image-generator", "/v1/ai-image-editor"):
            return httpx.Response(200, json={"id": "abc", "credits_charged": 96})
        raise AssertionError(f"unexpected request {request.method} {request.url}")


@pytest.fixture
def api() -> FakeApi:
    return FakeApi()


@pytest.fixture
def real(api: FakeApi) -> MagicHourProvider:
    return MagicHourProvider(
        SECRET, httpx.Client(transport=httpx.MockTransport(api)), retry_wait=0)


@pytest.fixture
def anchor(tmp_path: Path) -> Path:
    path = tmp_path / "anchor.png"
    path.write_bytes(b"png-bytes")
    return path


def clip(anchor: Path | None) -> JobSpec:
    return JobSpec(shot_id="s1", kind=JobKind.FINAL, model="ltx-2.5", resolution="480p", seconds=4,
                   prompt="a mug steams", image_path=str(anchor) if anchor else None)


STILL = JobSpec(shot_id="anchor", kind=JobKind.ANCHOR, model="z-image-turbo", resolution="640px",
                seconds=0, prompt="a mug")


# ---- quote -----------------------------------------------------------------------


def test_quotes_a_clip_with_the_free_estimate_endpoint(
    real: MagicHourProvider, api: FakeApi, anchor: Path
) -> None:
    assert real.quote(clip(anchor)) == 96

    [request] = api.seen
    assert request.method == "GET"
    assert dict(request.url.params) == {
        "tool": "image-to-video", "model": "ltx-2.5", "resolution": "480p", "end_seconds": "4",
        "audio": "false"}
    assert request.headers["Authorization"] == f"Bearer {SECRET}"


def test_quotes_a_still(real: MagicHourProvider, api: FakeApi) -> None:
    assert real.quote(STILL) == 5
    assert dict(api.seen[0].url.params) == {
        "tool": "ai-image-generator", "model": "z-image-turbo", "resolution": "640px",
        "image_count": "1"}


@pytest.mark.parametrize("answer", [httpx.Response(401, json={"message": "bad key"}),
                                    httpx.ConnectError("no network"),
                                    httpx.Response(200, json={"estimated_credits": 0}),
                                    httpx.Response(200, text="<html>"),
                                    httpx.Response(200, json={})])
def test_no_price_means_no_job(
    real: MagicHourProvider, api: FakeApi, anchor: Path, answer: httpx.Response | Exception
) -> None:
    api.on("/v1/estimate/video", answer)
    with pytest.raises(ProviderRejected):
        real.quote(clip(anchor))


# ---- submit ----------------------------------------------------------------------


def test_submits_a_clip_from_the_uploaded_anchor(
    real: MagicHourProvider, api: FakeApi, anchor: Path
) -> None:
    assert real.submit(clip(anchor)) == "video:abc"

    [put] = [r for r in api.seen if r.method == "PUT"]
    assert put.content == b"png-bytes"
    assert "Authorization" not in put.headers  # the signed URL is storage, not the API
    [create] = api.calls("/v1/image-to-video")
    assert json.loads(create.content) == {
        "name": "Imagine Engine", "model": "ltx-2.5", "resolution": "480p", "end_seconds": 4,
        "audio": False, "assets": {"image_file_path": "api-assets/a/1.png"},
        "style": {"prompt": "a mug steams"}}
    assert create.headers["Idempotency-Key"]


def test_submits_a_vertical_still(real: MagicHourProvider, api: FakeApi) -> None:
    assert real.submit(STILL) == "image:abc"
    [create] = api.calls("/v1/ai-image-generator")
    assert json.loads(create.content) == {
        "name": "Imagine Engine", "model": "z-image-turbo", "resolution": "640px",
        "image_count": 1, "aspect_ratio": "9:16", "style": {"prompt": "a mug"}}


def test_a_clip_without_an_anchor_is_refused(real: MagicHourProvider, api: FakeApi) -> None:
    with pytest.raises(ProviderRejected):
        real.submit(clip(None))
    assert api.seen == []


def test_a_failed_upload_never_reaches_the_paid_call(
    real: MagicHourProvider, api: FakeApi, anchor: Path
) -> None:
    api.on("/put", httpx.Response(500))
    with pytest.raises(ProviderRejected):
        real.submit(clip(anchor))
    assert api.calls("/v1/image-to-video") == []


def test_a_4xx_is_a_certain_no_and_says_why(
    real: MagicHourProvider, api: FakeApi, anchor: Path
) -> None:
    api.on("/v1/image-to-video", httpx.Response(422, json={"message": "Not enough credits"}))
    with pytest.raises(ProviderRejected, match="Not enough credits"):
        real.submit(clip(anchor))
    assert len(api.calls("/v1/image-to-video")) == 1


@pytest.mark.parametrize("trouble", [httpx.ReadTimeout("slow"), httpx.Response(502)])
def test_an_unknown_outcome_is_retried_with_the_same_key(
    real: MagicHourProvider, api: FakeApi, anchor: Path, trouble: httpx.Response | Exception
) -> None:
    api.on("/v1/image-to-video", trouble, httpx.Response(200, json={"id": "abc"}))
    assert real.submit(clip(anchor)) == "video:abc"
    first, second = api.calls("/v1/image-to-video")
    assert first.headers["Idempotency-Key"] == second.headers["Idempotency-Key"]


def test_two_jobs_never_share_a_key(real: MagicHourProvider, api: FakeApi, anchor: Path) -> None:
    real.submit(clip(anchor))
    real.submit(clip(anchor))
    first, second = api.calls("/v1/image-to-video")
    assert first.headers["Idempotency-Key"] != second.headers["Idempotency-Key"]


@pytest.mark.parametrize("trouble", [httpx.ReadTimeout("slow"), httpx.Response(502),
                                     httpx.Response(200, text="not json")])
def test_still_unknown_after_retries_is_not_a_rejection(
    real: MagicHourProvider, api: FakeApi, anchor: Path, trouble: httpx.Response | Exception
) -> None:
    api.on("/v1/image-to-video", trouble)
    with pytest.raises(Exception) as caught:
        real.submit(clip(anchor))
    assert not isinstance(caught.value, ProviderRejected)


@pytest.mark.parametrize("later", [401, 409, 429])
def test_a_4xx_after_a_timeout_stays_unknown(
    real: MagicHourProvider, api: FakeApi, anchor: Path, later: int
) -> None:
    """The first try may have been accepted, so a later 4xx proves nothing about it."""
    api.on("/v1/image-to-video", httpx.ReadTimeout("slow"), httpx.Response(later, json={}))
    with pytest.raises(Exception) as caught:
        real.submit(clip(anchor))
    assert not isinstance(caught.value, ProviderRejected)


# ---- poll and fetch --------------------------------------------------------------


def project(status: str, charged: int = 96, **extra: object) -> httpx.Response:
    return httpx.Response(200, json={"id": "abc", "status": status, "credits_charged": charged,
                                     "downloads": [], "error": None, **extra})


@pytest.mark.parametrize(("status", "state"), [
    ("queued", "queued"), ("draft", "queued"), ("rendering", "running"), ("complete", "succeeded")])
def test_poll_maps_states(real: MagicHourProvider, api: FakeApi, status: str, state: str) -> None:
    api.on("/v1/video-projects/abc", project(status))
    answer = real.poll("video:abc")
    assert answer.state == state
    assert answer.credits_charged == (96 if state == "succeeded" else None)


def test_poll_of_a_still_asks_for_the_image(real: MagicHourProvider, api: FakeApi) -> None:
    api.on("/v1/image-projects/abc", project("complete", 5))
    assert real.poll("image:abc").credits_charged == 5


def test_a_refunded_failure_says_why(real: MagicHourProvider, api: FakeApi) -> None:
    api.on("/v1/video-projects/abc",
           project("error", 0, error={"code": "x", "message": "Bad image"}))
    answer = real.poll("video:abc")
    assert (answer.state, answer.error) == ("failed", "Bad image")


@pytest.mark.parametrize("status", ["error", "canceled"])
def test_a_failure_that_was_charged_is_not_settled_as_free(
    real: MagicHourProvider, api: FakeApi, status: str
) -> None:
    api.on("/v1/video-projects/abc", project(status, 96))
    with pytest.raises(RuntimeError, match="96"):
        real.poll("video:abc")


@pytest.mark.parametrize("blip", [httpx.ReadTimeout("slow"), httpx.Response(503),
                                  httpx.Response(429)])
def test_a_network_blip_does_not_abandon_a_paid_clip(
    real: MagicHourProvider, api: FakeApi, blip: httpx.Response | Exception
) -> None:
    api.on("/v1/video-projects/abc", blip)
    assert real.poll("video:abc").state == "running"


def test_fetch_saves_the_file_without_sending_the_key(
    real: MagicHourProvider, api: FakeApi, tmp_path: Path
) -> None:
    api.on("/v1/video-projects/abc",
           project("complete", downloads=[{"url": "https://cdn.test/a.mp4", "expires_at": "x"}]))
    api.on("/a.mp4", httpx.ReadTimeout("slow"), httpx.Response(200, content=b"mp4"))
    dest = tmp_path / "run" / "job.mp4"

    assert real.fetch("video:abc", dest) == dest

    assert dest.read_bytes() == b"mp4"
    assert list(dest.parent.iterdir()) == [dest]  # no half-written leftovers
    assert all("Authorization" not in r.headers for r in api.calls("/a.mp4"))


def test_errors_never_contain_the_key(real: MagicHourProvider, api: FakeApi, anchor: Path) -> None:
    api.on("/v1/estimate/video", httpx.Response(401, json={"message": f"bad key {SECRET}"}))
    with pytest.raises(ProviderRejected) as caught:
        real.quote(clip(anchor))
    assert SECRET not in str(caught.value)


# ---- behind the SpendGate --------------------------------------------------------


def test_the_gate_stops_real_jobs_at_the_budget(
    real: MagicHourProvider, api: FakeApi, anchor: Path, session: Session
) -> None:
    """Budget 200, clips 96 each: two are created, the third never reaches the paid call."""
    run = Run(idea="mug", status=RunStatus.DRAFTING, budget=200, final_resolution="480p",
              reroll_rate=0.5, reroll_source="assumption", plan_validated_at=utc_now(),
              approved_at=utc_now())
    session.add(run)
    session.commit()
    gate = SpendGate(real)
    for _ in range(2):
        assert gate.submit(session, run, clip(anchor)).state == JobState.SUBMITTED

    with pytest.raises(BudgetExceeded):
        gate.submit(session, run, clip(anchor))

    assert len(api.calls("/v1/image-to-video")) == 2


def test_the_gate_uses_the_live_price_not_the_catalog(
    real: MagicHourProvider, api: FakeApi, anchor: Path, session: Session
) -> None:
    api.price_per_second = 60  # Magic Hour raised its price; our catalog still says 24
    run = Run(idea="mug", status=RunStatus.DRAFTING, budget=200, final_resolution="480p",
              reroll_rate=0.5, reroll_source="assumption", plan_validated_at=utc_now(),
              approved_at=utc_now())
    session.add(run)
    session.commit()
    assert Catalog.load().cost("ltx-2.5", "480p", 4) == 96

    with pytest.raises(BudgetExceeded):
        SpendGate(real).submit(session, run, clip(anchor))

    assert api.calls("/v1/image-to-video") == []


def test_a_shot_picture_is_an_image_edit_of_the_chosen_look(tmp_path: Path) -> None:
    look = tmp_path / "look.png"
    look.write_bytes(b"png")
    api = FakeApi()
    provider = MagicHourProvider(SECRET, httpx.Client(transport=httpx.MockTransport(api)))
    spec = JobSpec(shot_id="s1", kind=JobKind.STILL, model="flux-2-klein", resolution="640px",
                   seconds=0, prompt="pouring", image_path=str(look))

    assert provider.quote(spec) == 5
    assert dict(api.calls("/v1/estimate/image")[0].url.params) == {
        "tool": "ai-image-editor", "model": "flux-2-klein", "resolution": "640px",
        "image_count": "1"}
    assert provider.submit(spec) == "image:abc"
    body = json.loads(api.calls("/v1/ai-image-editor")[0].content)
    assert body["assets"] == {"image_file_paths": ["api-assets/a/1.png"]}
    assert body["style"] == {"prompt": "pouring"}
    assert (body["model"], body["resolution"], body["image_count"], body["aspect_ratio"]) == (
        "flux-2-klein", "640px", 1, "9:16")


def test_the_balance_is_a_free_read_and_unknown_when_there_is_no_answer(
    real: MagicHourProvider, api: FakeApi
) -> None:
    api.on("/v1/account", httpx.Response(200, json={"credits": 32, "tier": "free"}))
    assert real.balance() == 32
    api.on("/v1/account", httpx.Response(403, json={"message": "no"}))
    assert real.balance() is None
