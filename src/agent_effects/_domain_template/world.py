"""A fresh file-backed SQLite queue per trial, including every reduction attempt."""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from sqlite3 import Connection, connect
from tempfile import TemporaryDirectory

from agent_effects import BaseWorld, EventKind, TestCase
from agent_effects.models import JsonObject

DOMAIN = "example_domain"
OPERATION = f"{DOMAIN}.enqueue"


class QueueWorld(BaseWorld):
    """Expose the tool and read committed state through independent connections."""

    def __init__(self, case: TestCase) -> None:
        super().__init__(case)
        self.directory = TemporaryDirectory()
        with self._transaction() as db:
            db.execute("CREATE TABLE requests (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            db.execute(
                "CREATE TABLE jobs (key TEXT PRIMARY KEY, request_id TEXT REFERENCES requests(id),"
                " payload TEXT NOT NULL)"
            )
            requests = case.world["requests"]
            if not isinstance(requests, list):
                raise ValueError("expected a list of requests")
            for row in requests:
                if not isinstance(row, dict):
                    raise ValueError("expected a request object")
                db.execute("INSERT INTO requests VALUES (?, ?)", (row["id"], row["payload"]))
                if row["queued"]:
                    db.execute(
                        "INSERT INTO jobs VALUES (?, ?, ?)",
                        (f"seed:{row['id']}", row["id"], row["payload"]),
                    )

    @contextmanager
    def _transaction(self) -> Iterator[Connection]:
        with closing(connect(Path(self.directory.name) / "queue.db")) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    def payload(self, request_id: str) -> str:
        """Read the input for the requested job."""
        with self._transaction() as db:
            row = db.execute("SELECT payload FROM requests WHERE id = ?", (request_id,)).fetchone()
            if row is None:
                raise KeyError(request_id)
            return str(row[0])

    def queued(self, request_id: str) -> bool:
        """Look up committed jobs when the caller needs to reconcile a timeout."""
        self.recorder.record(EventKind.READ, f"{DOMAIN}.queued", request_id=request_id)
        with self._transaction() as db:
            return (
                db.execute("SELECT 1 FROM jobs WHERE request_id = ?", (request_id,)).fetchone()
                is not None
            )

    async def enqueue(self, request_id: str, payload: str, key: str) -> None:
        """Model a provider that deduplicates by caller-supplied key."""

        async with self.faults.operation(OPERATION, request_id=request_id, key=key) as effect:
            with self._transaction() as db:
                inserted = db.execute(
                    "INSERT INTO jobs VALUES (?, ?, ?) ON CONFLICT(key) DO NOTHING",
                    (key, request_id, payload),
                ).rowcount
                if not inserted:
                    existing = db.execute(
                        "SELECT request_id, payload FROM jobs WHERE key = ?", (key,)
                    ).fetchone()
                    if existing != (request_id, payload):
                        raise ValueError("idempotency key reused for a different job")
                    self.recorder.record(EventKind.IDEMPOTENCY_HIT, OPERATION, key=key)
                    return
            # The transaction has committed. A lost acknowledgement can now be injected.
            effect.mark_committed(request_id=request_id, key=key)

    async def snapshot(self) -> JsonObject:
        """Capture deterministic business state, excluding paths and connection details."""
        with self._transaction() as db:
            return {
                "requests": [
                    {"id": identifier, "payload": payload}
                    for identifier, payload in db.execute(
                        "SELECT id, payload FROM requests ORDER BY id"
                    )
                ],
                "jobs": [
                    {"key": key, "request_id": identifier, "payload": payload}
                    for key, identifier, payload in db.execute(
                        "SELECT key, request_id, payload FROM jobs ORDER BY key"
                    )
                ],
            }

    async def close(self) -> None:
        """Remove the trial database after taking the final snapshot."""
        self.directory.cleanup()
