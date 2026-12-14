"""Database engine, table creation and the per-request session dependency."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

import app.runs.models  # noqa: F401  (registers the tables with SQLModel.metadata)


def make_engine(database_url: str) -> Engine:
    # SQLite refuses to share a connection across threads by default; FastAPI
    # runs sync routes in a thread pool, so we turn that check off.
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args)


def init_db(engine: Engine) -> None:
    """Create every table that has been imported into SQLModel's metadata.

    create_all never alters a table that already exists, so a database made by an older
    version would lack newer columns and every query on it would fail. There is no
    migration framework; _add_missing_columns covers the one kind of change we make.
    """
    SQLModel.metadata.create_all(engine)
    _add_missing_columns(engine)


def _add_missing_columns(engine: Engine) -> None:
    """ALTER TABLE ... ADD COLUMN for model columns an existing table lacks.

    Only additive and safe: the column must be nullable or have a plain literal default
    (SQLite cannot add a NOT NULL column without one). Anything else raises, so a change
    that needs a real migration is noticed instead of silently skipped.
    """
    existing = inspect(engine)
    for table in SQLModel.metadata.sorted_tables:
        if not existing.has_table(table.name):
            continue
        have = {column["name"] for column in existing.get_columns(table.name)}
        for column in table.columns:
            if column.name in have:
                continue
            sql_type = column.type.compile(engine.dialect)
            ddl = f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {sql_type}'
            default: object = getattr(column.default, "arg", None)
            if isinstance(default, bool):
                default = int(default)
            elif not isinstance(default, (int, float, str)):
                default = None  # a callable or SQL expression: not a literal we can inline
            if default is not None:
                escaped = default.replace("'", "''") if isinstance(default, str) else None
                literal = f"'{escaped}'" if escaped is not None else str(default)
                ddl += f" DEFAULT {literal}"
            elif not column.nullable:
                raise RuntimeError(
                    f"Cannot add NOT NULL column {table.name}.{column.name} without a default "
                    "to an existing database; it needs a real migration."
                )
            with engine.begin() as connection:
                connection.execute(text(ddl))


def get_session(request: Request) -> Iterator[Session]:
    """FastAPI dependency: one session per request, taken from the app's engine."""
    with Session(request.app.state.engine) as session:
        yield session


def read_snapshot(session: Session) -> None:
    """Make the session's following reads see one consistent moment of the database.

    pysqlite only opens a transaction before a write, so each SELECT of a read-only request
    sees whatever was committed just before it. A response built from several SELECTs (the
    run, then its shots, then its jobs) could mix two moments while a render pass commits.
    An explicit BEGIN takes the read snapshot at the first SELECT and holds it until the
    session ends (it is rolled back on close). Writers wait for that, which is a few ms for
    a GET. Call it first, before any query, and only in read-only paths.
    """
    connection = session.connection()
    if connection.dialect.name == "sqlite":
        connection.exec_driver_sql("BEGIN")
