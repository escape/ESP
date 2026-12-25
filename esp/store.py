"""SQLite persistence for the registry and the audit ledger.

Two tables:

- ``ads``    political ad records, keyed by ``id``, stored as JSON
- ``ledger`` append-only audit entries, keyed by ``seq``

The ledger table is append-only by trigger: an UPDATE or DELETE raises.
That is a database-level guarantee, not a convention.
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS ads (
    id          TEXT PRIMARY KEY,
    jurisdiction TEXT NOT NULL,
    payer_name  TEXT NOT NULL,
    platform    TEXT NOT NULL,
    spend_amount REAL NOT NULL,
    spend_currency TEXT NOT NULL,
    start_time  TEXT NOT NULL,
    end_time    TEXT NOT NULL,
    cohort_size INTEGER NOT NULL,
    record      TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_ads_jurisdiction ON ads(jurisdiction);
CREATE INDEX IF NOT EXISTS idx_ads_payer ON ads(payer_name);
CREATE INDEX IF NOT EXISTS idx_ads_platform ON ads(platform);
CREATE INDEX IF NOT EXISTS idx_ads_start ON ads(start_time);

CREATE TABLE IF NOT EXISTS ledger (
    seq        INTEGER PRIMARY KEY AUTOINCREMENT,
    id         TEXT NOT NULL UNIQUE,
    prev_hash  TEXT NOT NULL,
    hash       TEXT NOT NULL,
    sig        TEXT NOT NULL,
    entry      TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TRIGGER IF NOT EXISTS ledger_no_update
BEFORE UPDATE ON ledger
BEGIN
    SELECT RAISE(ABORT, 'audit ledger is append-only: UPDATE is not permitted');
END;

CREATE TRIGGER IF NOT EXISTS ledger_no_delete
BEFORE DELETE ON ledger
BEGIN
    SELECT RAISE(ABORT, 'audit ledger is append-only: DELETE is not permitted');
END;
"""


class Store:
    """A thin repository over a SQLite database file."""

    def __init__(self, path: str | pathlib.Path = ":memory:") -> None:
        self.path = str(path)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # -- ads ---------------------------------------------------------------

    def add_ad(self, record: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO ads (
                id, jurisdiction, payer_name, platform,
                spend_amount, spend_currency, start_time, end_time,
                cohort_size, record
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["id"],
                record["jurisdiction"],
                record["payer"]["name"],
                record["publisher"]["platform"],
                record["spend"]["amount"],
                record["spend"]["currency"],
                record["time"]["start"],
                record["time"]["end"],
                record["targeting"]["cohort_size"],
                json.dumps(record, sort_keys=True),
            ),
        )
        self.conn.commit()

    def get_ad(self, ad_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT record FROM ads WHERE id = ?", (ad_id,)
        ).fetchone()
        return json.loads(row["record"]) if row else None

    def list_ads(
        self,
        *,
        payer: str | None = None,
        platform: str | None = None,
        jurisdiction: str | None = None,
        since: str | None = None,
        until: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if payer:
            clauses.append("payer_name LIKE ?")
            params.append(f"%{payer}%")
        if platform:
            clauses.append("platform LIKE ?")
            params.append(f"%{platform}%")
        if jurisdiction:
            clauses.append("jurisdiction = ?")
            params.append(jurisdiction)
        if since:
            clauses.append("start_time >= ?")
            params.append(since)
        if until:
            clauses.append("end_time <= ?")
            params.append(until)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            f"SELECT record FROM ads {where} "
            "ORDER BY start_time DESC, id ASC LIMIT ? OFFSET ?"
        )
        params.extend([limit, offset])
        rows = self.conn.execute(sql, params).fetchall()
        return [json.loads(r["record"]) for r in rows]

    def count_ads(self) -> int:
        return self.conn.execute("SELECT COUNT(*) AS n FROM ads").fetchone()["n"]

    # -- ledger ------------------------------------------------------------

    def append_ledger_entry(self, entry: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO ledger (id, prev_hash, hash, sig, entry)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                entry["id"],
                entry["prev_hash"],
                entry["hash"],
                entry["sig"],
                json.dumps(entry, sort_keys=True),
            ),
        )
        self.conn.commit()

    def ledger_entries(self) -> Iterator[dict[str, Any]]:
        rows = self.conn.execute("SELECT entry FROM ledger ORDER BY seq ASC")
        for row in rows:
            yield json.loads(row["entry"])

    def last_ledger_hash(self) -> str:
        row = self.conn.execute(
            "SELECT hash FROM ledger ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        return row["hash"] if row else "0" * 64

    def ledger_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) AS n FROM ledger").fetchone()["n"]
