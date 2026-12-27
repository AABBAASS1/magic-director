"""A paid step the Magic Hour account can't cover is stopped before it buys anything."""

import pytest

from app.providers.fake import FakeVideoProvider
from app.runs.models import RunStatus
from app.runs.service import InvalidState, RunService
from tests.runs.helpers import approve_and_accept, approve_as_shown


def test_a_plan_the_account_cannot_pay_is_not_started(
    service: RunService, provider: FakeVideoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = service.create_run("A 15-second ad for a cold brew can", None)
    monkeypatch.setattr(provider, "balance", lambda: 32)
    with pytest.raises(InvalidState, match="You have 32 Magic Hour credits"):
        approve_as_shown(service, run.id)
    service.session.refresh(run)
    assert run.status == RunStatus.PLANNED
    assert provider.submitted_specs == []

    monkeypatch.setattr(provider, "balance", lambda: 100_000)
    assert approve_as_shown(service, run.id).changed


def test_finals_the_account_cannot_pay_are_not_started(
    service: RunService, provider: FakeVideoProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = service.create_run("A 15-second ad for a cold brew can", None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    for shot in service.run_view(run).shots:
        service.approve_shot(run.id, shot.row.id)
    count = len(provider.submitted_specs)
    monkeypatch.setattr(provider, "balance", lambda: 0)
    with pytest.raises(InvalidState, match="Nothing was bought"):
        service.finalize(run.id)
    assert len(provider.submitted_specs) == count
