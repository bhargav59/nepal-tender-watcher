"""SQLite storage layer with deterministic change detection and run audit log."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from tender_watcher.models import DiffResult, Notice, utc_now_iso

TRACKED_FIELDS = ("title", "url", "organization", "published_date", "deadline", "status")


class TenderDatabase:
    """Manage notices and scrape run history inside a single SQLite file."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        if str(self.db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if str(self.db_path) != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.initialize()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> TenderDatabase:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def initialize(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                source          TEXT    NOT NULL,
                started_at      TEXT    NOT NULL,
                finished_at     TEXT,
                status          TEXT    NOT NULL,
                fetched_count   INTEGER NOT NULL DEFAULT 0,
                new_count       INTEGER NOT NULL DEFAULT 0,
                updated_count   INTEGER NOT NULL DEFAULT 0,
                unchanged_count INTEGER NOT NULL DEFAULT 0,
                error_message   TEXT
            );

            CREATE TABLE IF NOT EXISTS notices (
                uid             TEXT PRIMARY KEY,
                source          TEXT NOT NULL,
                notice_id       TEXT NOT NULL,
                title           TEXT NOT NULL,
                url             TEXT NOT NULL,
                organization    TEXT NOT NULL DEFAULT '',
                published_date  TEXT NOT NULL DEFAULT '',
                deadline        TEXT NOT NULL DEFAULT '',
                status          TEXT NOT NULL DEFAULT '',
                raw_hash        TEXT NOT NULL,
                first_seen_at   TEXT NOT NULL,
                last_seen_at    TEXT NOT NULL,
                last_changed_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_notices_source ON notices(source);
            CREATE INDEX IF NOT EXISTS idx_notices_last_seen ON notices(last_seen_at);
            """
        )
        self.conn.commit()

    def start_run(self, source: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO runs (source, started_at, status) VALUES (?, ?, 'running')",
            (source.lower(), utc_now_iso()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def fail_run(self, run_id: int, error_message: str) -> None:
        self.conn.execute(
            "UPDATE runs SET finished_at = ?, status = 'failed', error_message = ? WHERE id = ?",
            (utc_now_iso(), error_message[:1000], run_id),
        )
        self.conn.commit()

    def apply_notices(
        self,
        source: str,
        notices: Iterable[Notice],
        run_id: int | None = None,
        dry_run: bool = False,
    ) -> DiffResult:
        """Diff ``notices`` against stored rows and persist changes unless ``dry_run``."""
        now = utc_now_iso()
        unique: dict[str, Notice] = {}
        for notice in notices:
            unique[notice.uid] = notice

        if run_id is None and not dry_run:
            run_id = self.start_run(source)
        result = DiffResult(source=source.lower(), run_id=run_id or 0, fetched_count=len(unique))

        for notice in unique.values():
            existing = self.conn.execute(
                "SELECT * FROM notices WHERE uid = ?", (notice.uid,)
            ).fetchone()
            if existing is None:
                result.new.append(notice)
                if not dry_run:
                    self.conn.execute(
                        """
                        INSERT INTO notices (
                            uid, source, notice_id, title, url, organization,
                            published_date, deadline, status, raw_hash,
                            first_seen_at, last_seen_at, last_changed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            notice.uid,
                            notice.source,
                            notice.notice_id,
                            notice.title,
                            notice.url,
                            notice.organization,
                            notice.published_date,
                            notice.deadline,
                            notice.status,
                            notice.raw_hash,
                            now,
                            now,
                            now,
                        ),
                    )
            elif existing["raw_hash"] != notice.raw_hash:
                changes: dict[str, tuple[str, str]] = {}
                for field_name in TRACKED_FIELDS:
                    old_val = existing[field_name]
                    new_val = getattr(notice, field_name)
                    if old_val != new_val:
                        changes[field_name] = (old_val, new_val)
                result.updated.append((notice, changes))
                if not dry_run:
                    self.conn.execute(
                        """
                        UPDATE notices
                        SET title = ?, url = ?, organization = ?, published_date = ?,
                            deadline = ?, status = ?, raw_hash = ?,
                            last_seen_at = ?, last_changed_at = ?
                        WHERE uid = ?
                        """,
                        (
                            notice.title,
                            notice.url,
                            notice.organization,
                            notice.published_date,
                            notice.deadline,
                            notice.status,
                            notice.raw_hash,
                            now,
                            now,
                            notice.uid,
                        ),
                    )
            else:
                result.unchanged_count += 1
                if not dry_run:
                    self.conn.execute(
                        "UPDATE notices SET last_seen_at = ? WHERE uid = ?",
                        (now, notice.uid),
                    )

        if not dry_run and run_id is not None:
            self.conn.execute(
                """
                UPDATE runs
                SET finished_at = ?, status = 'ok', fetched_count = ?,
                    new_count = ?, updated_count = ?, unchanged_count = ?
                WHERE id = ?
                """,
                (
                    now,
                    result.fetched_count,
                    len(result.new),
                    len(result.updated),
                    result.unchanged_count,
                    run_id,
                ),
            )
            self.conn.commit()

        return result

    def list_notices(self, source: str | None = None, limit: int | None = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM notices"
        params: list[Any] = []
        if source:
            query += " WHERE source = ?"
            params.append(source.lower())
        query += " ORDER BY last_changed_at DESC, uid ASC"
        if limit is not None:
            query += " LIMIT ?"
            params.append(int(limit))
        rows = self.conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def list_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (int(limit),)
        ).fetchall()
        return [dict(r) for r in rows]
