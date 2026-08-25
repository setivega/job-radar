#!/usr/bin/env python3
"""job-radar entrypoint. Run `python run.py --help` for options."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import yaml

from jobradar import config_io
from jobradar.pipeline import run

ROOT = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description="Poll ATS job boards for roles matching your profile.")
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--profiles", default=str(ROOT / "profiles.yaml"))
    ap.add_argument("--companies", default=str(ROOT / "companies.yaml"))
    ap.add_argument("--profile", help="only run one profile id (e.g. swe, pm)")
    ap.add_argument("--no-llm", action="store_true", help="skip the LLM filter (rules only)")
    ap.add_argument("--dry-run", action="store_true", help="don't notify or record as seen")
    ap.add_argument("--prime", action="store_true",
                    help="mark all current matches seen without notifying (run once at setup)")
    ap.add_argument("--list-sources", action="store_true", help="print configured sources and exit")
    args = ap.parse_args()

    os.chdir(ROOT)  # keep data/ and db paths stable regardless of caller cwd
    config = config_io.load_all(args.config, args.profiles)
    companies = yaml.safe_load(open(args.companies))

    if args.list_sources:
        total = 0
        for platform, slugs in companies.items():
            if isinstance(slugs, list):
                total += len(slugs)
                print(f"{platform:12} {len(slugs):4} companies")
        print(f"{'TOTAL':12} {total:4} companies")
        return

    run(config, companies,
        profile_filter=args.profile,
        dry_run=args.dry_run,
        use_llm=not args.no_llm,
        prime=args.prime)


if __name__ == "__main__":
    main()
