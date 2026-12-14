"""A multi-query read (GET /runs/{id}) must see one moment, not a mix of two.

Without a snapshot, pysqlite runs each SELECT outside a transaction, so a render pass
that commits between "read the shots" and "read the run" produced a response with the
run DRAFTS_READY but a shot still DRAFTING (seen as a flaky restart test).
"""

import threading
import time
from pathlib import Path

from sqlalchemy import text
from sqlmodel import Session

from app.db import make_engine, read_snapshot


def test_snapshot_hides_a_commit_made_between_two_reads(tmp_path: Path) -> None:
    engine = make_engine(f"sqlite:///{tmp_path / 'snap.db'}")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE t (v INTEGER)"))
        conn.execute(text("INSERT INTO t VALUES (1)"))

    def writer() -> None:
        with engine.begin() as conn:
            conn.execute(text("UPDATE t SET v = 2"))

    with Session(engine) as reader:
        read_snapshot(reader)
        first = reader.exec(text("SELECT v FROM t")).one()[0]  # type: ignore[call-overload]
        thread = threading.Thread(target=writer)
        thread.start()
        time.sleep(0.2)  # the writer is now trying to commit
        second = reader.exec(text("SELECT v FROM t")).one()[0]  # type: ignore[call-overload]
        assert (first, second) == (1, 1)
    thread.join(timeout=5)
    assert not thread.is_alive()
    with Session(engine) as after:
        assert after.exec(text("SELECT v FROM t")).one()[0] == 2  # type: ignore[call-overload]
