"""Database engine, table creation and the per-request session dependency."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

import app.runs.models  # noqa: F401  (registers the tables with SQLModel.metadata)


def make_engine(database_url: str) -> Engine:
    # SQLite refuses to share a connection across threads by default; FastAPI
    # runs sync routes in a thread pool, so we turn that check off.
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args)


def init_db(engine: Engine) -> None:
    """Create every table that has been imported into SQLModel's metadata."""
    SQLModel.metadata.create_all(engine)


def get_session(request: Request) -> Iterator[Session]:
    """FastAPI dependency: one session per request, taken from the app's engine."""
    with Session(request.app.state.engine) as session:
        yield session
