"""Persistence for obligation sets, trials, versioned decisions and formal runs."""

import json
import time
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

Decision = Literal["accepted", "rejected", "spec_gap", "bad_data", "deferred"]


class DecisionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    obligation_id: str = Field(min_length=1, max_length=120)
    based_on: int = Field(ge=0)  # Revision the reviewer was looking at; 0 means undecided.


class DecisionInput(BaseModel):
    """One answer, given to every member of a group at once."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    items: list[DecisionItem] = Field(min_length=1, max_length=500)
    decision: Decision
    reviewer: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=1000)
    seconds: float = Field(default=0, ge=0, le=86400)  # Active review time for this answer.


class Conflict(ValueError):
    """Someone else decided first."""


class ObligationStore:
    def __init__(self, library):
        self.library = library
        with library.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS obligation_sets(
                    id TEXT PRIMARY KEY, spec TEXT NOT NULL, stage TEXT NOT NULL,
                    status TEXT NOT NULL, error TEXT, options TEXT NOT NULL,
                    report TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS obligations(
                    set_id TEXT NOT NULL, id TEXT NOT NULL, position INTEGER NOT NULL,
                    document TEXT NOT NULL, PRIMARY KEY(set_id,id)
                );
                CREATE TABLE IF NOT EXISTS obligation_trials(
                    set_id TEXT NOT NULL, id TEXT NOT NULL, document TEXT NOT NULL,
                    PRIMARY KEY(set_id,id)
                );
                CREATE TABLE IF NOT EXISTS obligation_decisions(
                    set_id TEXT NOT NULL, id TEXT NOT NULL, revision INTEGER NOT NULL,
                    batch TEXT NOT NULL, document TEXT NOT NULL,
                    PRIMARY KEY(set_id,id,revision)
                );
                CREATE TABLE IF NOT EXISTS obligation_runs(
                    id TEXT PRIMARY KEY, set_id TEXT NOT NULL, environment TEXT NOT NULL,
                    options TEXT NOT NULL, items TEXT NOT NULL, status TEXT NOT NULL,
                    baseline TEXT, error TEXT, created REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS obligation_attempts(
                    run_id TEXT NOT NULL, id TEXT NOT NULL, document TEXT NOT NULL,
                    PRIMARY KEY(run_id,id)
                );
            """)

    # Sets

    def create(self, spec, options):
        key = uuid4().hex
        with self.library.db() as db:
            db.execute(
                "INSERT INTO obligation_sets(id,spec,stage,status,options,created)"
                " VALUES(?,?,'propose','queued',?,?)",
                (key, spec, json.dumps(options), time.time()),
            )
        return {"id": key, "stage": "propose", "status": "queued"}

    def sets(self, spec=None):
        query = "SELECT id,spec,stage,status,created FROM obligation_sets"
        arguments = ()
        if spec:
            query, arguments = query + " WHERE spec=?", (spec,)
        with self.library.db() as db:
            return [dict(r) for r in db.execute(query + " ORDER BY created DESC", arguments)]

    def set(self, key):
        with self.library.db() as db:
            row = db.execute("SELECT * FROM obligation_sets WHERE id=?", (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return {
            **dict(row),
            "options": json.loads(row["options"]),
            "report": json.loads(row["report"]),
        }

    def update(self, key, *, options=None, report=None, **columns):
        if options is not None:
            columns["options"] = json.dumps(options)
        if report is not None:
            columns["report"] = json.dumps(report, ensure_ascii=False)
        assert columns.keys() <= {"stage", "status", "error", "options", "report"}
        assignments = ",".join(f"{name}=?" for name in columns)
        with self.library.db() as db:
            db.execute(
                f"UPDATE obligation_sets SET {assignments} WHERE id=?", (*columns.values(), key)
            )

    def queue_trial(self, key, options):
        """Atomic, so that two clicks cannot start two trials."""
        with self.library.db() as db:
            changed = db.execute(
                "UPDATE obligation_sets SET stage='trial',status='queued',error=NULL,options=?"
                " WHERE id=? AND (status='done' OR (stage='trial' AND status='error'))",
                (json.dumps(options), key),
            ).rowcount
            if not changed:
                raise ValueError("Bộ nghĩa vụ đang chạy hoặc chưa đề xuất xong")
            db.execute("DELETE FROM obligation_trials WHERE set_id=?", (key,))

    def save_obligations(self, key, documents):
        with self.library.db() as db:
            db.execute("DELETE FROM obligations WHERE set_id=?", (key,))
            db.executemany(
                "INSERT INTO obligations VALUES(?,?,?,?)",
                [
                    (key, d["obligation"]["id"], i, json.dumps(d, ensure_ascii=False))
                    for i, d in enumerate(documents)
                ],
            )

    def obligations(self, key):
        with self.library.db() as db:
            return [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT document FROM obligations WHERE set_id=? ORDER BY position", (key,)
                )
            ]

    def save_trial(self, key, identifier, document):
        with self.library.db() as db:
            db.execute(
                "INSERT OR REPLACE INTO obligation_trials VALUES(?,?,?)",
                (key, identifier, json.dumps(document, ensure_ascii=False)),
            )

    def trials(self, key):
        with self.library.db() as db:
            return {
                row["id"]: json.loads(row["document"])
                for row in db.execute(
                    "SELECT id,document FROM obligation_trials WHERE set_id=?", (key,)
                )
            }

    # Decisions

    def decide(self, key, answer):
        """Append one revision per member, or none at all when any member has moved on."""
        batch, moment = uuid4().hex, datetime.now(UTC).isoformat()
        trials = self.trials(key)
        known = {d["obligation"]["id"] for d in self.obligations(key)}
        chosen = [item.obligation_id for item in answer.items]
        if len(set(chosen)) != len(chosen) or set(chosen) - known:
            raise ValueError("Danh sách nghĩa vụ không hợp lệ")
        if missing := [i for i in chosen if i not in trials]:
            raise ValueError(f"Nghĩa vụ {missing[0]} chưa được chạy thử")
        if answer.decision == "accepted":
            for identifier in chosen:
                if trials[identifier]["outcome"] not in ("consistent", "conflict"):
                    raise ValueError(f"Nghĩa vụ {identifier} chưa có kết quả để chấp nhận")
        with self.library.db() as db:
            db.execute("BEGIN IMMEDIATE")
            for item in answer.items:
                current = db.execute(
                    "SELECT COALESCE(MAX(revision),0) FROM obligation_decisions"
                    " WHERE set_id=? AND id=?",
                    (key, item.obligation_id),
                ).fetchone()[0]
                if current != item.based_on:
                    raise Conflict("Quyết định đã được người khác thay đổi; hãy tải lại")
                document = {
                    "decision": answer.decision,
                    "reviewer": answer.reviewer,
                    "reason": answer.reason,
                    "at": moment,
                    "seconds": answer.seconds,
                    "group_size": len(chosen),
                    "outcome": trials[item.obligation_id]["outcome"],
                }
                db.execute(
                    "INSERT INTO obligation_decisions VALUES(?,?,?,?,?)",
                    (key, item.obligation_id, current + 1, batch, json.dumps(document)),
                )
        return {"batch": batch, "decided": len(chosen)}

    def decisions(self, key):
        """Every revision, oldest first: {obligation id: [decision, ...]}."""
        history = {}
        with self.library.db() as db:
            for row in db.execute(
                "SELECT * FROM obligation_decisions WHERE set_id=? ORDER BY revision", (key,)
            ):
                history.setdefault(row["id"], []).append(
                    {
                        "revision": row["revision"],
                        "batch": row["batch"],
                        **json.loads(row["document"]),
                    }
                )
        return history

    # Formal runs

    def create_run(self, set_id, environment, options, items, baseline=None):
        key = uuid4().hex
        with self.library.db() as db:
            db.execute(
                "INSERT INTO obligation_runs VALUES(?,?,?,?,?,'queued',?,NULL,?)",
                (
                    key,
                    set_id,
                    environment,
                    json.dumps(options),
                    json.dumps(items, ensure_ascii=False),
                    baseline,
                    time.time(),
                ),
            )
        return {"id": key, "status": "queued"}

    def run(self, key):
        with self.library.db() as db:
            row = db.execute("SELECT * FROM obligation_runs WHERE id=?", (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return {
            **dict(row),
            "options": json.loads(row["options"]),
            "items": json.loads(row["items"]),
        }

    def runs(self, set_id):
        with self.library.db() as db:
            return [
                dict(r)
                for r in db.execute(
                    "SELECT id,environment,status,baseline,created FROM obligation_runs"
                    " WHERE set_id=? ORDER BY created DESC",
                    (set_id,),
                )
            ]

    def finish_run(self, key, status, error=None):
        with self.library.db() as db:
            db.execute(
                "UPDATE obligation_runs SET status=?,error=? WHERE id=?", (status, error, key)
            )

    def save_attempt(self, run_id, identifier, document):
        with self.library.db() as db:
            db.execute(
                "INSERT INTO obligation_attempts VALUES(?,?,?)",
                (run_id, identifier, json.dumps(document, ensure_ascii=False)),
            )

    def attempts(self, run_id):
        with self.library.db() as db:
            return [
                json.loads(row[0])
                for row in db.execute(
                    "SELECT document FROM obligation_attempts WHERE run_id=? ORDER BY rowid",
                    (run_id,),
                )
            ]

    # Worker

    def claim(self):
        """Next queued job as (kind, id), after marking interrupted ones."""
        with self.library.db() as db:
            for table in ("obligation_sets", "obligation_runs"):
                db.execute(
                    f"UPDATE {table} SET status='error',error='Worker interrupted'"
                    " WHERE status='running'"
                )
            for kind, table in (("set", "obligation_sets"), ("run", "obligation_runs")):
                row = db.execute(
                    f"SELECT id FROM {table} WHERE status='queued' ORDER BY created LIMIT 1"
                ).fetchone()
                if row:
                    db.execute(f"UPDATE {table} SET status='running' WHERE id=?", (row[0],))
                    return kind, row[0]
        return None
