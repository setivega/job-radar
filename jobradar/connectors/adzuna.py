from __future__ import annotations

from .base import Connector
from ..models import Job, html_to_text


class AdzunaConnector(Connector):
    """Aggregator breadth layer. Free API — get keys at developer.adzuna.com.

    Each configured query is one Adzuna search; results are fed through the same
    profile filters as ATS postings, so queries can be broad.
    """

    platform = "adzuna"

    def __init__(self, queries, session, app_id, app_key, country="us",
                 timeout=10, max_workers=16, log=print):
        super().__init__([], session, timeout, max_workers, log)
        self.queries = queries or []
        self.app_id = app_id
        self.app_key = app_key
        self.country = country

    def fetch(self):
        if not (self.app_id and self.app_key):
            self.log("  ! adzuna enabled but ADZUNA_APP_ID / ADZUNA_APP_KEY not set")
            return []
        jobs = []
        for q in self.queries:
            try:
                jobs.extend(self._query(q))
            except Exception as e:
                self.log(f"  ! adzuna '{q.get('what')}' failed: {type(e).__name__}: {e}")
        return jobs

    def _query(self, q):
        base = f"https://api.adzuna.com/v1/api/jobs/{self.country}/search/1"
        params = {
            "app_id": self.app_id,
            "app_key": self.app_key,
            "results_per_page": q.get("results_per_page", 50),
            "what": q.get("what", ""),
            "max_days_old": q.get("max_days_old", 3),
            "content-type": "application/json",
        }
        for opt in ("where", "distance", "what_exclude", "what_or"):
            if q.get(opt):
                params[opt] = q[opt]
        r = self.session.get(base, params=params, timeout=self.timeout)
        if r.status_code != 200:
            self.log(f"  ! adzuna HTTP {r.status_code} for '{q.get('what')}'")
            return []
        out = []
        for j in r.json().get("results", []):
            loc = (j.get("location") or {}).get("display_name", "") or ""
            title = j.get("title", "") or ""
            out.append(Job(
                platform=self.platform,
                company=(j.get("company") or {}).get("display_name") or "unknown",
                raw_id=str(j.get("id")),
                title=title.strip(),
                url=j.get("redirect_url", ""),
                location=loc,
                remote=("remote" in (title + " " + loc).lower()) or None,
                description=html_to_text(j.get("description", "")),
                posted_at=j.get("created"),
            ))
        return out
