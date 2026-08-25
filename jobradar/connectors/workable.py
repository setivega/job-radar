from __future__ import annotations

from .base import Connector
from ..models import Job, html_to_text


class WorkableConnector(Connector):
    """Workable hosted boards. The widget endpoint returns every posting *with*
    its description in one call, so no enrich() is needed. The slug is the
    segment in a board's apply.workable.com/<slug> URL."""

    platform = "workable"

    def fetch_company(self, slug):
        url = f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true"
        r = self.session.get(url, timeout=self.timeout)
        if r.status_code != 200:
            return []
        out = []
        for j in r.json().get("jobs", []):
            loc = ", ".join(p for p in (j.get("city"), j.get("state"),
                                        j.get("country")) if p)
            is_remote = bool(j.get("telecommuting"))
            if is_remote:  # make remoteness visible to the location filter
                loc = ("Remote, " + loc) if loc else "Remote"
            short = j.get("shortcode", "")
            out.append(Job(
                platform=self.platform, company=slug,
                raw_id=str(short or j.get("code") or j.get("title")),
                title=(j.get("title") or "").strip(),
                url=j.get("shortlink") or f"https://apply.workable.com/{slug}/j/{short}/",
                location=loc,
                remote=is_remote or None,
                description=html_to_text(j.get("description", "")),
                posted_at=j.get("published_on") or j.get("created_at"),
            ))
        return out
