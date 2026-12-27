"""The real Magic Hour API behind the VideoProvider interface.

What matters most here is telling three outcomes apart, because the SpendGate acts on them:

- certainly not accepted (a 4xx, or a failure before the create call): ProviderRejected, so
  the gate releases the credits;
- unknown (a timeout or 5xx on the create call): retried with the same Idempotency-Key, which
  makes Magic Hour return the original project instead of making a second one. If it is still
  unknown, any other exception, so the gate keeps the credits held;
- accepted: the project id comes back and is polled until it ends.
"""

import os
import tempfile
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from pydantic import BaseModel

from app.job_kind import IMAGE_KINDS, JobKind
from app.providers.base import JobSpec, JobState, JobStatus, ProviderRejected

BASE_URL = "https://api.magichour.ai"
PROJECT_NAME = "Imagine Engine"  # what the clips are called in the Magic Hour library
CREATE_TRIES = 3
DOWNLOAD_TRIES = 3
_API_TIMEOUT = httpx.Timeout(60.0, connect=10.0)
_FILE_TIMEOUT = httpx.Timeout(120.0, connect=10.0)
_STATES: dict[str, JobState] = {
    "draft": "queued",
    "queued": "queued",
    "rendering": "running",
    "complete": "succeeded",
    "error": "failed",
    "canceled": "failed",
}


class Account(BaseModel):
    credits: int
    tier: str
    auto_reload: str


class MagicHourProvider:
    def __init__(self, api_key: str, http: httpx.Client, *, retry_wait: float = 2.0) -> None:
        self._key = api_key
        self._http = http
        self._retry_wait = retry_wait

    # ---- free calls ----------------------------------------------------------------

    def account(self) -> Account:
        """Balance and plan. Free."""
        body = self._free_get("/v1/account", {})
        return Account(credits=body["credits"], tier=body["tier"],
                       auto_reload=(body.get("auto_reload") or {}).get("status", "disabled"))

    def balance(self) -> int | None:
        """None when Magic Hour doesn't say: it still refuses a job the account can't pay."""
        try:
            return self.account().credits
        except (ProviderRejected, KeyError, ValueError):
            return None

    def quote(self, spec: JobSpec) -> int:
        """The live price from Magic Hour's estimate endpoint. Free.

        No price means no job, so every failure is a ProviderRejected: nothing was submitted.
        """
        if spec.kind in IMAGE_KINDS:
            tool = "ai-image-editor" if spec.kind == JobKind.STILL else "ai-image-generator"
            body = self._free_get("/v1/estimate/image", {
                "tool": tool, "model": spec.model,
                "resolution": spec.resolution, "image_count": 1})
        else:
            body = self._free_get("/v1/estimate/video", {
                "tool": "image-to-video", "model": spec.model, "resolution": spec.resolution,
                "end_seconds": spec.seconds, "audio": False})
        credits = body.get("estimated_credits")
        if not isinstance(credits, int) or credits <= 0:
            raise ProviderRejected("Magic Hour did not return a price, so nothing was submitted")
        return credits

    def _free_get(self, path: str, params: dict[str, str | int | bool]) -> dict[str, Any]:
        try:
            response = self._http.get(BASE_URL + path, params=params, headers=self._headers(),
                                      timeout=_API_TIMEOUT)
        except httpx.HTTPError as error:
            raise ProviderRejected(f"Could not reach Magic Hour: {type(error).__name__}") from error
        if response.status_code != 200:
            raise ProviderRejected(self._explain(response))
        try:
            return _json_object(response)
        except ValueError as error:
            raise ProviderRejected("Magic Hour sent an answer this app can't read") from error

    # ---- the paid call -------------------------------------------------------------

    def submit(self, spec: JobSpec) -> str:
        if spec.kind == JobKind.ANCHOR:
            return "image:" + self._create("/v1/ai-image-generator", {
                "name": PROJECT_NAME, "model": spec.model, "resolution": spec.resolution,
                "image_count": 1, "aspect_ratio": spec.aspect, "style": {"prompt": spec.prompt}})
        if spec.image_path is None:
            raise ProviderRejected("This shot has no first frame to start from")
        if spec.kind == JobKind.STILL:
            return "image:" + self._create("/v1/ai-image-editor", {
                "name": PROJECT_NAME, "model": spec.model, "resolution": spec.resolution,
                "image_count": 1, "aspect_ratio": spec.aspect,
                "assets": {"image_file_paths": [self._upload(Path(spec.image_path))]},
                "style": {"prompt": spec.prompt}})
        return "video:" + self._create("/v1/image-to-video", {
            "name": PROJECT_NAME, "model": spec.model, "resolution": spec.resolution,
            "end_seconds": spec.seconds, "audio": False,
            "assets": {"image_file_path": self._upload(Path(spec.image_path))},
            "style": {"prompt": spec.prompt}})

    def _upload(self, image: Path) -> str:
        """Put the first frame in Magic Hour's storage (free) and return its file_path."""
        try:
            data = image.read_bytes()
            response = self._http.post(
                BASE_URL + "/v1/files/upload-urls", headers=self._headers(), timeout=_API_TIMEOUT,
                json={"items": [{"type": "image", "extension": image.suffix.lstrip(".").lower()}]})
            if response.status_code != 200:
                raise ProviderRejected(self._explain(response))
            slot = _json_object(response)["items"][0]
            # A signed storage URL: it carries its own auth, so our key is not sent to it.
            self._http.put(slot["upload_url"], content=data, timeout=_FILE_TIMEOUT).raise_for_status()
            return str(slot["file_path"])
        except (OSError, httpx.HTTPError, ValueError, KeyError, IndexError) as error:
            raise ProviderRejected(
                f"The first frame could not be uploaded: {type(error).__name__}") from error

    def _create(self, path: str, body: dict[str, object]) -> str:
        headers = {**self._headers(), "Idempotency-Key": str(uuid4())}
        maybe_accepted = False
        problem = "no answer"
        for attempt in range(CREATE_TRIES):
            if attempt:
                time.sleep(self._retry_wait)
            try:
                response = self._http.post(BASE_URL + path, json=body, headers=headers,
                                           timeout=_API_TIMEOUT)
            except httpx.ConnectError as error:
                if not maybe_accepted:  # the request never left this computer
                    raise ProviderRejected("Could not reach Magic Hour") from error
                continue
            except httpx.HTTPError as error:
                maybe_accepted, problem = True, type(error).__name__
                continue
            if response.status_code >= 500:
                maybe_accepted, problem = True, f"HTTP {response.status_code}"
                continue
            if response.status_code >= 400:
                if not maybe_accepted:
                    raise ProviderRejected(self._explain(response))
                problem = self._explain(response)
                break  # says nothing about the earlier try, which may have been accepted
            return str(_json_object(response)["id"])
        raise RuntimeError(f"Magic Hour may have accepted this job ({problem})")

    # ---- after submit --------------------------------------------------------------

    def poll(self, provider_job_id: str) -> JobStatus:
        try:
            project = self._project(provider_job_id)
        except (httpx.TransportError, _Busy):
            # The clip is still being made whether or not we can hear about it.
            return JobStatus(state="running", credits_charged=None, error=None)
        state = _STATES.get(str(project.get("status")))
        if state is None:
            raise RuntimeError(f"Unknown Magic Hour status {project.get('status')!r}")
        charged = project.get("credits_charged")
        if state == "succeeded":
            return JobStatus(state=state, credits_charged=charged, error=None)
        if state == "failed":
            if charged:
                raise RuntimeError(f"The job ended as {project['status']} but {charged} credits "
                                   "are not refunded yet")
            message = (project.get("error") or {}).get("message") or f"Job {project['status']}"
            return JobStatus(state=state, credits_charged=None, error=str(message))
        return JobStatus(state=state, credits_charged=None, error=None)

    def fetch(self, provider_job_id: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(DOWNLOAD_TRIES):
            try:
                url = self._project(provider_job_id)["downloads"][0]["url"]
                self._download(url, dest)
                return dest
            except (httpx.HTTPError, _Busy, IndexError):
                if attempt == DOWNLOAD_TRIES - 1:
                    raise
                time.sleep(self._retry_wait)
        raise AssertionError("unreachable")

    def _download(self, url: str, dest: Path) -> None:
        """Stream to a temp file beside dest, then rename, so dest is never half-written."""
        fd, tmp_name = tempfile.mkstemp(dir=dest.parent, suffix=dest.suffix)
        try:
            with os.fdopen(fd, "wb") as out, self._http.stream(
                "GET", url, timeout=_FILE_TIMEOUT, follow_redirects=True
            ) as response:
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    out.write(chunk)
            os.replace(tmp_name, dest)
        finally:
            Path(tmp_name).unlink(missing_ok=True)

    def _project(self, provider_job_id: str) -> dict[str, Any]:
        """The project behind "video:<id>" or "image:<id>"."""
        kind, _, project_id = provider_job_id.partition(":")
        response = self._http.get(f"{BASE_URL}/v1/{kind}-projects/{project_id}",
                                  headers=self._headers(), timeout=_API_TIMEOUT)
        if response.status_code == 429 or response.status_code >= 500:
            raise _Busy(f"HTTP {response.status_code}")
        if response.status_code != 200:
            raise RuntimeError(self._explain(response))
        return _json_object(response)

    # ---- helpers -------------------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key}"}

    def _explain(self, response: httpx.Response) -> str:
        """Magic Hour's own error message, with our key removed in case it is echoed back."""
        try:
            message = str(_json_object(response).get("message") or "")
        except ValueError:
            message = ""
        text = f"Magic Hour said no (HTTP {response.status_code})"
        return f"{text}: {message.replace(self._key, '***')[:300]}" if message else text


class _Busy(Exception):
    """A 429 or 5xx on a read: ask again later."""


def _json_object(response: httpx.Response) -> dict[str, Any]:
    body = response.json()  # ValueError if it is not JSON
    if not isinstance(body, dict):
        raise ValueError("expected a JSON object")
    return body
