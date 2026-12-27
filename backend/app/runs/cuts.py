"""Reading the versions of a finished video and the changes typed for it (spec F19).

Only reads. app.runs.final_edits makes them; the run's read model and the progress
estimate need them too, so they live apart from both.
"""

from pydantic import BaseModel, TypeAdapter
from sqlmodel import Session, col, select

from app.assembly.look import Look
from app.budget.ledger import BudgetLedger
from app.runs.models import Cut, FinalEdit, Run


class CutClip(BaseModel):
    """One shot inside one version."""

    shot_id: str
    # The paid render it comes from; its look is applied to that file.
    job_id: str
    prompt: str
    # The picture the clip started from, which a later remake starts from too.
    picture: str | None
    look: Look
    # The file that is joined and shown: the render itself, or a graded copy of it.
    path: str


class EditStep(BaseModel):
    """One shot a remake buys."""

    shot_id: str
    number: int
    prompt: str
    # What to change in the opening picture first; None keeps the picture.
    picture: str | None
    price: int


_CLIPS = TypeAdapter(list[CutClip])
_STEPS = TypeAdapter(list[EditStep])


def clips_json(clips: list[CutClip]) -> str:
    return _CLIPS.dump_json(clips).decode()


def steps_json(steps: list[EditStep]) -> str:
    return _STEPS.dump_json(steps).decode()


def steps_of(edit: FinalEdit) -> list[EditStep]:
    return _STEPS.validate_json(edit.steps_json)


def current_clips(session: Session, run: Run) -> list[CutClip]:
    """The clips of the version on screen; empty until the video is first changed."""
    cut = session.get(Cut, run.current_cut_id) if run.current_cut_id else None
    return _CLIPS.validate_json(cut.clips_json) if cut else []


def cuts_of(session: Session, run_id: str) -> list[Cut]:
    return list(session.exec(
        select(Cut).where(Cut.run_id == run_id).order_by(col(Cut.number))
    ).all())


def latest_edit(session: Session, run_id: str) -> FinalEdit | None:
    """The newest typed change, or None if the user cancelled it."""
    edit = session.exec(
        select(FinalEdit).where(FinalEdit.run_id == run_id)
        .order_by(col(FinalEdit.created_at).desc())
    ).first()
    return edit if edit is not None and edit.status != "cancelled" else None


def rendering_edit(session: Session, run_id: str) -> FinalEdit | None:
    return session.exec(
        select(FinalEdit).where(FinalEdit.run_id == run_id, FinalEdit.status == "rendering")
    ).first()


def new_cap(ledger: BudgetLedger, edit: FinalEdit) -> int | None:
    """The cap this proposal needs, if the current one does not cover its price."""
    if edit.status != "proposed" or edit.quote <= ledger.available:
        return None
    return ledger.budget + edit.quote - ledger.available
