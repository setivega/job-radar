from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from .models import parse_ts


class Store:
    """SQLite dedupe: remembers which (profile, job) pairs we've already handled."""

    def __init__(self, path: str):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS seen(
                   profile TEXT, job_id TEXT, title TEXT, company TEXT,
                   url TEXT, first_seen REAL,
                   PRIMARY KEY (profile, job_id))"""
        )
        # Postings that passed every filter — what the dashboard shows.
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS matches(
                   profile TEXT, job_id TEXT, title TEXT, company TEXT,
                   platform TEXT, location TEXT, remote INTEGER, url TEXT,
                   posted_at TEXT, posted_ts REAL, reason TEXT, first_seen REAL,
                   status TEXT DEFAULT 'new',
                   PRIMARY KEY (profile, job_id))"""
        )
        # migrate older DBs that predate posted_ts
        cols = [r[1] for r in self.db.execute("PRAGMA table_info(matches)")]
        if "posted_ts" not in cols:
            self.db.execute("ALTER TABLE matches ADD COLUMN posted_ts REAL")
        self.db.commit()

    def is_new(self, profile: str, job_id: str) -> bool:
        cur = self.db.execute(
            "SELECT 1 FROM seen WHERE profile=? AND job_id=?", (profile, job_id)
        )
        return cur.fetchone() is None

    def mark(self, profile: str, job) -> None:
        self.db.execute(
            "INSERT OR IGNORE INTO seen VALUES (?,?,?,?,?,?)",
            (profile, job.id, job.title, job.company, job.url, time.time()),
        )
        self.db.commit()

    def count(self, profile: str) -> int:
        return self.db.execute(
            "SELECT COUNT(*) FROM seen WHERE profile=?", (profile,)
        ).fetchone()[0]

    # --- matches (what the dashboard shows) ----------------------------------

    def record_match(self, profile: str, job, reason: str) -> None:
        self.db.execute(
            """INSERT OR IGNORE INTO matches
               (profile, job_id, title, company, platform, location, remote,
                url, posted_at, posted_ts, reason, first_seen, status)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?, 'new')""",
            (profile, job.id, job.title, job.company, job.platform, job.location,
             1 if job.remote else 0, job.url, job.posted_at, parse_ts(job.posted_at),
             reason, time.time()),
        )
        self.db.commit()

    def list_matches(self, profile=None, statuses=None, max_age_days=None):
        q = ("SELECT profile, job_id, title, company, platform, location, remote,"
             " url, posted_at, reason, first_seen, status FROM matches")
        clauses, args = [], []
        if profile:
            clauses.append("profile=?")
            args.append(profile)
        if statuses:
            clauses.append("status IN (%s)" % ",".join("?" * len(statuses)))
            args.extend(statuses)
        if max_age_days:
            clauses.append("posted_ts IS NOT NULL AND posted_ts >= ?")
            args.append(time.time() - float(max_age_days) * 86400)
        if clauses:
            q += " WHERE " + " AND ".join(clauses)
        # newest posting first; unknown dates sink to the bottom
        q += " ORDER BY posted_ts IS NULL, posted_ts DESC, first_seen DESC"
        cols = ["profile", "job_id", "title", "company", "platform", "location",
                "remote", "url", "posted_at", "reason", "first_seen", "status"]
        return [dict(zip(cols, row)) for row in self.db.execute(q, args)]

    def set_status(self, profile: str, job_id: str, status: str) -> None:
        self.db.execute(
            "UPDATE matches SET status=? WHERE profile=? AND job_id=?",
            (status, profile, job_id),
        )
        self.db.commit()

    def match_counts(self, profile: str):
        rows = self.db.execute(
            "SELECT status, COUNT(*) FROM matches WHERE profile=? GROUP BY status",
            (profile,),
        ).fetchall()
        return {status: n for status, n in rows}
