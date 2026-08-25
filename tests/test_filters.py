"""Offline validation of the rule engine against the real config.yaml.

Run:  python3 tests/test_filters.py
No network required — this proves the include/exclude/location/YOE logic.
"""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from jobradar.filters import matches_rules  # noqa: E402
from jobradar.models import Job  # noqa: E402
from jobradar.connectors.workday import _norm_location  # noqa: E402

PROFILES = yaml.safe_load(open(Path(__file__).resolve().parent.parent / "profiles.yaml"))["profiles"]
SWE = PROFILES["swe"]
PM = PROFILES["pm"]


def job(title, location="", remote=None, desc=""):
    return Job(platform="test", company="acme", raw_id="1", title=title,
               url="http://x", location=location, remote=remote, description=desc)


# (profile, job, expected_pass, note)
CASES = [
    # ---- SWE profile ----
    (SWE, job("Senior Software Engineer", "Remote - US", True), False, "senior excluded"),
    (SWE, job("Staff Software Engineer", "Remote - US", True), False, "staff excluded"),
    (SWE, job("Engineering Manager", "Remote - US", True), False, "manager excluded"),
    (SWE, job("Software Engineer II", "Remote - US", True), True, "level II kept"),
    (SWE, job("Full Stack Engineer", "Washington, DC", False), True, "DC hybrid kept"),
    (SWE, job("Backend Engineer", "Arlington, VA", False), True, "DC-metro kept"),
    (SWE, job("Software Engineer", "New York, NY", False), False, "NYC-only dropped"),
    (SWE, job("Software Engineer", "San Francisco, CA", True), False, "SF flag-remote dropped"),
    (SWE, job("Software Engineer", "New York, NY", True), False, "NY flag-remote dropped"),
    (SWE, job("Software Engineer", "Austin, TX", True), False, "place+flag dropped"),
    (SWE, job("Software Engineer", "San Francisco, New York, Remote", True), True, "has remote kept"),
    # ---- Workday-normalized locations (via _norm_location) ----
    (SWE, job("Software Engineer", _norm_location("USA.VA.Reston"), None), True, "workday Reston kept"),
    (SWE, job("Software Engineer", _norm_location("US-CA-Santa Clara"), True), False, "workday Santa Clara dropped"),
    (SWE, job("Software Engineer", _norm_location("USA, NY, New York City"), None), False, "workday NYC dropped"),
    (SWE, job("Software Engineer", "London, UK", True), False, "remote-UK dropped"),
    (SWE, job("Software Engineer", "Toronto, ON", True), False, "remote-Canada dropped"),
    (SWE, job("Software Engineer", "Remote - Colombia", True), False, "remote-Colombia dropped"),
    (SWE, job("Software Engineer", "Remote - Philippines", True), False, "remote-Philippines dropped"),
    (SWE, job("Software Engineer", "Bengaluru, India", False), False, "India dropped"),
    (SWE, job("Product Manager", "Remote - US", True), False, "PM title not SWE"),
    (SWE, job("Software Engineer", "Remote (USA)", True), True, "remote USA kept"),
    (SWE, job("Software Engineer", "United States", None), True, "US-nationwide kept"),
    (SWE, job("Software Engineer", "New York, United States", None), False, "city+US dropped"),
    (SWE, job("Software Engineer", "Chicago, United States", True), False, "Chicago+US dropped"),
    (SWE, job("Software Engineer", "McLean, VA", False), True, "McLean hybrid kept"),
    (SWE, job("Software Engineer", "Remote - US", True, "8+ years required"), False, "8yrs dropped"),
    (SWE, job("Software Engineer", "Remote - US", True, "2-4 years experience"), True, "2-4yrs kept"),
    # ---- PM profile ----
    (PM, job("Lead Product Manager", "Remote, US", True), False, "PM lead excluded"),
    (PM, job("Senior Product Manager", "Remote, US", True), False, "PM senior excluded"),
    (PM, job("Product Management Intern", "New York, NY", False), False, "PM intern excluded"),
    (PM, job("Associate Product Manager", "Remote, US", True), True, "APM kept"),
    (PM, job("Product Manager", "New York, NY", False), False, "PM NYC dropped (remote/DC only)"),
    (PM, job("Product Manager", "United States", None), True, "PM US-nationwide kept"),
    (PM, job("Product Manager", "Berlin, Germany", True), False, "PM remote-Germany dropped"),
    (PM, job("Software Engineer", "Remote, US", True), False, "SWE title not PM"),
]


def main():
    fails = 0
    for profile, j, expected, note in CASES:
        got, reason = matches_rules(j, profile)
        ok = got == expected
        flag = "ok " if ok else "FAIL"
        if not ok:
            fails += 1
        print(f"[{flag}] {note:28} -> {got}  ({reason})")
    print(f"\n{len(CASES) - fails}/{len(CASES)} passed")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
