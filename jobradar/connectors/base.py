from __future__ import annotations

import concurrent.futures as cf

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def make_session() -> requests.Session:
    s = requests.Session()
    retry = Retry(
        total=1, backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
    )
    adapter = HTTPAdapter(max_retries=retry, pool_maxsize=32)
    s.mount("https://", adapter)
    s.headers.update({"User-Agent": "job-radar/1.0 (personal job search)"})
    return s


class Connector:
    """Base ATS connector: fetches postings for a list of company slugs."""

    platform = "base"

    def __init__(self, companies, session, timeout=10, max_workers=16, log=print):
        self.companies = companies or []
        self.session = session
        self.timeout = timeout
        self.max_workers = max_workers
        self.log = log
        self.failed = []

    def fetch_company(self, slug):  # -> list[Job]
        raise NotImplementedError

    def enrich(self, job):
        """Fill in an expensive field (e.g. description) on demand. Default no-op
        for connectors that already return full data in the listing call."""
        return job

    def fetch(self):
        self.failed = []
        jobs = []
        if not self.companies:
            return jobs
        workers = max(1, min(self.max_workers, len(self.companies)))
        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            for res in ex.map(self._safe, self.companies):
                jobs.extend(res)
        return jobs

    def _label(self, slug):
        if isinstance(slug, str):
            return slug
        return str(slug.get("tenant") or slug.get("name") or slug.get("slug") or slug)

    def _safe(self, slug):
        try:
            return self.fetch_company(slug)
        except Exception:  # one unreachable board shouldn't kill the run
            self.failed.append(self._label(slug))
            return []
