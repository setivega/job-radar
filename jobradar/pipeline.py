from __future__ import annotations

import os
import time

from . import filters, llm, notify
from .connectors.adzuna import AdzunaConnector
from .connectors.ashby import AshbyConnector
from .connectors.base import make_session
from .connectors.greenhouse import GreenhouseConnector
from .connectors.lever import LeverConnector
from .connectors.workable import WorkableConnector
from .connectors.workday import WorkdayConnector
from .store import Store

_ATS = {
    "greenhouse": GreenhouseConnector,
    "lever": LeverConnector,
    "ashby": AshbyConnector,
    "workable": WorkableConnector,
    "workday": WorkdayConnector,
}


def build_connectors(companies, settings, session, log):
    timeout = settings.get("request_timeout", 10)
    workers = settings.get("max_workers", 16)
    conns = []
    for platform, cls in _ATS.items():
        slugs = companies.get(platform)
        if slugs:
            conns.append(cls(slugs, session, timeout=timeout,
                             max_workers=workers, log=log))
    az = settings.get("adzuna", {})
    if az.get("enabled"):
        conns.append(AdzunaConnector(
            az.get("queries", []), session,
            app_id=os.environ.get(az.get("app_id_env", "ADZUNA_APP_ID")),
            app_key=os.environ.get(az.get("app_key_env", "ADZUNA_APP_KEY")),
            country=az.get("country", "us"),
            timeout=timeout, max_workers=workers, log=log,
        ))
    return conns


def fetch_all(conns, log):
    by_id = {}
    for c in conns:
        t = time.time()
        js = c.fetch()
        msg = f"  {c.platform}: {len(js)} postings ({time.time() - t:.1f}s)"
        failed = getattr(c, "failed", [])
        if failed:
            shown = ", ".join(failed[:4]) + ("…" if len(failed) > 4 else "")
            msg += f" — {len(failed)} unreachable ({shown})"
        log(msg)
        for j in js:
            by_id[j.id] = j
    return list(by_id.values())


def run(config, companies, profile_filter=None, dry_run=False,
        use_llm=True, prime=False, log=print):
    settings = config.get("settings", {})
    session = make_session()
    store = Store(settings.get("db_path", "data/seen.db"))
    conns = build_connectors(companies, settings, session, log)
    conn_by_platform = {c.platform: c for c in conns}

    log("Fetching sources...")
    all_jobs = fetch_all(conns, log)
    log(f"Total unique postings pulled: {len(all_jobs)}")

    llm_cfg = settings.get("llm", {})
    llm_on = use_llm and not prime and llm.available(llm_cfg)
    if prime:
        log("PRIME mode: marking current matches as seen, no notifications.")
    elif use_llm and not llm_on:
        log("LLM filter: OFF (no ANTHROPIC_API_KEY or disabled) — rules only")
    else:
        log(f"LLM filter: {'ON (' + llm_cfg.get('model', '') + ')' if llm_on else 'OFF'}")

    cap = llm_cfg.get("max_candidates_per_run", 60)
    ncfg = settings.get("notify", {})
    profiles = config.get("profiles", {})
    results = {}

    for pid, profile in profiles.items():
        if profile_filter and pid != profile_filter:
            continue
        if profile.get("hidden"):  # archived search — don't poll/match it
            continue
        label = profile.get("label", pid)
        log(f"\n[{pid}] {label}")

        candidates = [
            j for j in all_jobs
            if filters.matches_rules(j, profile)[0] and store.is_new(pid, j.id)
        ]
        log(f"  rule-passing new candidates: {len(candidates)}")

        if prime:
            for j in candidates:
                store.mark(pid, j)
            log(f"  primed {len(candidates)} existing postings (silenced)")
            results[pid] = []
            continue

        matches = []
        used = 0
        deferred = 0
        for i, j in enumerate(candidates):
            if llm_on and used >= cap:
                deferred = len(candidates) - i
                break
            reason = "rules ok"
            if llm_on:
                conn = conn_by_platform.get(j.platform)
                if conn:
                    conn.enrich(j)  # lazy-load description for the LLM
                ok, reason = llm.classify(j, profile.get("llm_criteria", ""),
                                          llm_cfg.get("model"))
                used += 1
                if not ok:
                    if not dry_run:
                        store.mark(pid, j)  # remember rejects; don't re-spend on them
                    continue
            matches.append({"job": j, "reason": reason})

        if deferred:
            log(f"  deferred {deferred} candidates (LLM cap {cap}) — next run")

        notify.console(label, matches)
        if not dry_run:
            if ncfg.get("jsonl", True):
                notify.jsonl(f"data/matches-{pid}.jsonl", pid, matches)
            wh = ncfg.get("webhook", {})
            if wh.get("enabled"):
                notify.webhook(session, os.environ.get(wh.get("url_env", "JOB_WEBHOOK_URL")),
                               label, matches)
            em = ncfg.get("email", {})
            if em.get("enabled"):
                notify.email(em, label, matches)
            for m in matches:
                store.mark(pid, m["job"])
                store.record_match(pid, m["job"], m["reason"])
        results[pid] = matches

    tracked = [p for p in profiles if not profile_filter or p == profile_filter]
    log("\nTotal seen in DB — " + ", ".join(f"{p}: {store.count(p)}" for p in tracked))
    return results
