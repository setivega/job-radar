from __future__ import annotations

from .base import Connector
from ..models import Job, html_to_text


class AshbyConnector(Connector):
    platform = "ashby"

    def fetch_company(self, slug):
        url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
        r = self.session.get(url, timeout=self.timeout)
        if r.status_code != 200:
            return []
        out = []
        for j in r.json().get("jobs", []):
            loc = j.get("location", "") or ""
            sec = j.get("secondaryLocations") or []
            extra = ", ".join(s.get("location", "") for s in sec if s.get("location"))
            if extra:
                loc = f"{loc}, {extra}" if loc else extra
            is_remote = j.get("isRemote")
            desc = j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", ""))
            out.append(Job(
                platform=self.platform,
                company=slug,
                raw_id=str(j.get("id")),
                title=(j.get("title") or "").strip(),
                url=j.get("jobUrl") or j.get("applyUrl", ""),
                location=loc,
                remote=bool(is_remote) if is_remote is not None else None,
                description=desc,
                posted_at=j.get("publishedAt"),
            ))
        return out
