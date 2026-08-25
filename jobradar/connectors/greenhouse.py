from __future__ import annotations

from .base import Connector
from ..models import Job, html_to_text


class GreenhouseConnector(Connector):
    platform = "greenhouse"

    def fetch_company(self, slug):
        # Lightweight listing (no descriptions) — fast, small. Descriptions are
        # lazy-loaded per posting via enrich() only for postings that survive
        # the title/location filter.
        url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=false"
        r = self.session.get(url, timeout=self.timeout)
        if r.status_code != 200:
            return []
        out = []
        for j in r.json().get("jobs", []):
            loc = (j.get("location") or {}).get("name", "") or ""
            out.append(Job(
                platform=self.platform,
                company=slug,
                raw_id=str(j.get("id")),
                title=(j.get("title") or "").strip(),
                url=j.get("absolute_url", ""),
                location=loc,
                remote=("remote" in loc.lower()) or None,
                description="",  # filled on demand by enrich()
                posted_at=j.get("first_published") or j.get("updated_at"),
            ))
        return out

    def enrich(self, job):
        if job.description:
            return job
        url = f"https://boards-api.greenhouse.io/v1/boards/{job.company}/jobs/{job.raw_id}"
        try:
            r = self.session.get(url, timeout=self.timeout)
            if r.status_code == 200:
                job.description = html_to_text(r.json().get("content", ""))
        except Exception as e:
            self.log(f"  ! enrich {job.company}/{job.raw_id}: {type(e).__name__}: {e}")
        return job
