from __future__ import annotations

import datetime as dt

from .base import Connector
from ..models import Job, html_to_text


def _ms_to_iso(v):
    if not v:
        return None
    try:
        return dt.datetime.utcfromtimestamp(v / 1000).isoformat() + "Z"
    except Exception:
        return None


class LeverConnector(Connector):
    platform = "lever"

    def fetch_company(self, slug):
        url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
        r = self.session.get(url, timeout=self.timeout)
        if r.status_code != 200:
            return []
        out = []
        for j in r.json():
            cats = j.get("categories") or {}
            all_locs = cats.get("allLocations") or []
            loc = ", ".join(all_locs) if all_locs else (cats.get("location") or "")
            wt = (j.get("workplaceType") or "").lower()
            desc = j.get("descriptionPlain") or html_to_text(j.get("description", ""))
            out.append(Job(
                platform=self.platform,
                company=slug,
                raw_id=str(j.get("id")),
                title=(j.get("text") or "").strip(),
                url=j.get("hostedUrl") or j.get("applyUrl", ""),
                location=loc,
                remote=(wt == "remote") or ("remote" in loc.lower()) or None,
                description=desc,
                posted_at=_ms_to_iso(j.get("createdAt")),
            ))
        return out
