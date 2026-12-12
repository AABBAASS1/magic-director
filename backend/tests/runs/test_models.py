from sqlmodel import Session, select

from app.runs.models import Job, JobKind, JobState, Run, RunStatus, ShotRow, ShotStatus


def test_tables_round_trip(session: Session) -> None:
    run = Run(idea="a cat ad", status=RunStatus.PLANNED, budget=2500, final_resolution="1080p",
              reroll_rate=0.5, reroll_source="assumption")
    session.add(run)
    session.commit()
    shot = ShotRow(run_id=run.id, index=0, description="cat", prompt="a cat", model="ltx-2.5",
                   seconds=4, status=ShotStatus.PENDING)
    session.add(shot)
    session.commit()
    job = Job(run_id=run.id, shot_id=shot.id, kind=JobKind.DRAFT, model="ltx-2.5",
              resolution="480p", seconds=4, prompt="a cat", quote=96, state=JobState.RESERVED)
    session.add(job)
    session.commit()
    run_id, shot_id = run.id, shot.id
    session.expunge_all()

    loaded_run = session.exec(select(Run)).one()
    assert loaded_run.status == RunStatus.PLANNED
    assert loaded_run.status.value == "PLANNED"
    assert loaded_run.overrun == 0
    assert loaded_run.created_at is not None
    loaded_shot = session.exec(select(ShotRow)).one()
    assert (loaded_shot.run_id, loaded_shot.policy, loaded_shot.draft_attempts) == (run_id, "draft", 0)
    loaded_job = session.exec(select(Job)).one()
    assert (loaded_job.shot_id, loaded_job.quote, loaded_job.charged) == (shot_id, 96, None)
