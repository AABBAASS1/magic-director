"""Is a shot's new opening picture right? Asked before its clip is bought (spec F19).

A clip can't leave the picture it starts from, so a picture that is still wrong makes a clip
that is still wrong, at about fifteen times the price. No answer counts as a yes: the user
has already agreed to the price, and a check that is down must not block them.
"""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from app.config import Settings
from app.llm.client import LlmClient, LlmMessage
from app.llm.images import image_part
from app.llm.validated import LlmFailed, validated_call
from app.planning.prompts import fenced

logger = logging.getLogger(__name__)


class PictureVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool
    # When not ok: what is still wrong, in a few words for the user.
    wrong: str = Field(max_length=120)


class PictureChecker(Protocol):
    def still_wrong(self, before: Path | None, after: Path, wanted: str, run_id: str) -> str | None:
        """What is still wrong in `after`, or None when it is fine."""
        ...


def picture_messages(before: Path | None, after: Path, wanted: str) -> list[LlmMessage]:
    pictures = [path for path in (before, after) if path is not None]
    which = "The first picture is the old one, the second the new one." if before else ""
    return [
        {"role": "system", "content": "You check one picture before a video is made from it. "
         "Answer with JSON only, matching the schema you are given. No prose."},
        {"role": "user", "content": [
            {"type": "text", "text": (
                f"{which} The new picture was drawn to make the change below. Answer ok false "
                "only if the change is plainly not there, or if the main object could not exist "
                "as drawn (a second lid, a part from another kind of object, extra fingers). "
                "Ignore blurry or misspelled lettering, small differences and style. In wrong, "
                "say what is still wrong in a few words; leave it empty when ok is true.\n\n"
                f"{fenced('change', wanted)}")},
            *(image_part(path) for path in pictures),
        ]},
    ]


class OpenRouterPictureChecker:
    def __init__(
        self, client: LlmClient, session_factory: Callable[[], Session], settings: Settings
    ) -> None:
        self._client = client
        self._session_factory = session_factory
        self._settings = settings

    def still_wrong(self, before: Path | None, after: Path, wanted: str, run_id: str) -> str | None:
        try:
            with self._session_factory() as session:
                verdict = validated_call(
                    self._client, session, run_id=run_id, purpose="picture",
                    primary=self._settings.edit_model, fallback=self._settings.vision_model,
                    messages=picture_messages(before, after, wanted), schema=PictureVerdict,
                )
        except (LlmFailed, OSError):
            logger.warning("Picture check gave no answer for run %s", run_id, exc_info=True)
            return None
        return None if verdict.ok else (verdict.wrong.strip() or "it doesn't show the change")
