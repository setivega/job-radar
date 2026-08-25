from __future__ import annotations

import datetime as dt
import re

from .base import Connector
from ..models import Job, html_to_text

_URL_RE = re.compile(r"https://([^.]+)\.([^.]+)\.myworkdayjobs\.com/(.+)")


def _rel_to_iso(text):
    """Workday lists relative dates ('Posted 3 Days Ago'); approximate to a date."""
    t = (text or "").lower()
    days = None
    if "today" in t:
        days = 0
    elif "yesterday" in t:
        days = 1
    else:
        m = re.search(r"(\d+)\+?\s*day", t)
        if m:
            days = int(m.group(1))
        else:
            m = re.search(r"(\d+)\+?\s*month", t)
            if m:
                days = int(m.group(1)) * 30
    if days is None:
        return None
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


def _norm_location(text):
    """'US-CA-Santa Clara' / 'USA.VA.Reston' / 'USA, NY, New York City' ->
    'Santa Clara, CA' / 'Reston, VA' / 'New York City, NY'. Drops the country
    prefix so it doesn't read as a blanket US-remote signal."""
    t = (text or "").strip()
    if not t or re.match(r"\d+\s+locations", t, re.I):
        return t
    parts = [p.strip() for p in re.split(r"[.\-/|,]", t) if p.strip()]
    if not parts:
        return t
    if parts[0].upper() in ("US", "USA", "UNITEDSTATES"):
        parts = parts[1:]
    if len(parts) >= 2 and len(parts[0]) == 2 and parts[0].isalpha():
        # "ST", "City..." -> "City..., ST"
        return f"{' '.join(parts[1:])}, {parts[0].upper()}"
    return ", ".join(parts)


class WorkdayConnector(Connector):
    """Workday Recruiting (cxs API). Each company is a dict:
        {tenant: salesforce, host: wd12, site: External_Career_Site}
    Read those three straight off the company's careers URL:
        https://<tenant>.<host>.myworkdayjobs.com/<site>"""

    platform = "workday"
    page_size = 20      # Workday caps a page at 20
    max_pages = 5       # -> up to 100 most-recent postings per tenant

    def fetch_company(self, entry):
        tenant, host, site = entry["tenant"], entry.get("host", "wd1"), entry["site"]
        # Big boards (gov contractors etc.) bury relevant roles among thousands;
        # an optional per-entry `search` narrows the query server-side.
        search = entry.get("search", "")
        base = f"https://{tenant}.{host}.myworkdayjobs.com"
        api = f"{base}/wday/cxs/{tenant}/{site}/jobs"
        out = []
        for page in range(self.max_pages):
            body = {"appliedFacets": {}, "limit": self.page_size,
                    "offset": page * self.page_size, "searchText": search}
            r = self.session.post(api, json=body, timeout=self.timeout)
            if r.status_code != 200:
                break
            d = r.json()
            posts = d.get("jobPostings", [])
            for j in posts:
                out.append(self._job(tenant, host, site, base, j))
            if not posts or (page + 1) * self.page_size >= (d.get("total") or 0):
                break
        return out

    def _job(self, tenant, host, site, base, j):
        path = j.get("externalPath", "")
        loc = _norm_location(j.get("locationsText", ""))
        remote = "remote" in (j.get("remoteType") or "").lower()
        if remote:
            loc = ("Remote, " + loc) if loc else "Remote"
        req = (j.get("bulletFields") or [None])[0] or path
        return Job(
            platform=self.platform, company=tenant, raw_id=str(req),
            title=(j.get("title") or "").strip(),
            url=f"{base}/{site}{path}",
            location=loc,
            remote=remote or None,
            description="",  # filled by enrich()
            posted_at=_rel_to_iso(j.get("postedOn", "")),
        )

    def enrich(self, job):
        if job.description:
            return job
        m = _URL_RE.match(job.url or "")
        if not m:
            return job
        tenant, host, rest = m.groups()
        site, _, tail = rest.partition("/job/")
        path = "/job/" + tail if tail else ""
        detail = f"https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{path}"
        try:
            r = self.session.get(detail, timeout=self.timeout)
            if r.status_code == 200:
                info = r.json().get("jobPostingInfo", {})
                job.description = html_to_text(info.get("jobDescription", ""))
                if info.get("startDate"):
                    job.posted_at = info["startDate"]
                if re.search(r"\d+\s+locations", job.location or "", re.I) and info.get("location"):
                    loc = _norm_location(info["location"])
                    if "remote" in (info.get("remoteType") or "").lower():
                        loc = ("Remote, " + loc) if loc else "Remote"
                    job.location = loc or job.location
        except Exception as e:
            self.log(f"  ! enrich workday {job.company}: {type(e).__name__}")
        return job
