from __future__ import annotations

import json
import os
import smtplib
import ssl
from datetime import datetime, timezone
from email.mime.text import MIMEText
from pathlib import Path


def _loc(job):
    return job.location or ("remote" if job.remote else "—")


def console(profile_label, matches):
    if not matches:
        print(f"  no new matches for {profile_label}")
        return
    print(f"  ★ {len(matches)} NEW for {profile_label}:")
    for m in matches:
        j = m["job"]
        print(f"    • {j.title}  @ {j.company}  [{_loc(j)}]")
        if m.get("reason"):
            print(f"        {m['reason']}")
        print(f"        {j.url}")


def jsonl(path, profile_id, matches):
    if not matches:
        return
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        for m in matches:
            j = m["job"]
            f.write(json.dumps({
                "ts": datetime.now(timezone.utc).isoformat(),
                "profile": profile_id,
                "title": j.title,
                "company": j.company,
                "platform": j.platform,
                "location": j.location,
                "remote": j.remote,
                "url": j.url,
                "posted_at": j.posted_at,
                "reason": m.get("reason"),
            }) + "\n")


def webhook(session, url, profile_label, matches):
    """Slack- or Discord-style incoming webhook (both accept {'text': ...})."""
    if not url or not matches:
        return
    lines = [f"*{len(matches)} new — {profile_label}*"]
    for m in matches[:25]:
        j = m["job"]
        lines.append(f"• <{j.url}|{j.title}> @ {j.company} [{_loc(j)}]")
    try:
        session.post(url, json={"text": "\n".join(lines)}, timeout=10)
    except Exception as e:
        print(f"  ! webhook failed: {type(e).__name__}: {e}")


def email(cfg, profile_label, matches):
    if not matches:
        return
    host = cfg.get("smtp_host")
    port = int(cfg.get("smtp_port", 587))
    user = os.environ.get(cfg.get("user_env", ""))
    pw = os.environ.get(cfg.get("password_env", ""))
    to = cfg.get("to")
    frm = cfg.get("from") or user
    if not (host and user and pw and to):
        print("  ! email enabled but SMTP creds/recipient missing (check env vars)")
        return
    body = []
    for m in matches:
        j = m["job"]
        body.append(f"{j.title} @ {j.company} [{_loc(j)}]\n"
                    f"{m.get('reason', '')}\n{j.url}\n")
    msg = MIMEText("\n".join(body))
    msg["Subject"] = f"[job-radar] {len(matches)} new — {profile_label}"
    msg["From"] = frm
    msg["To"] = to
    try:
        ctx = ssl.create_default_context()
        with smtplib.SMTP(host, port) as s:
            s.starttls(context=ctx)
            s.login(user, pw)
            s.sendmail(frm, [to], msg.as_string())
    except Exception as e:
        print(f"  ! email failed: {type(e).__name__}: {e}")
