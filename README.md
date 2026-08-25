# job-radar

A personal job-board radar. It polls company **ATS boards directly** (Greenhouse,
Lever, Ashby, Workable, Workday) plus an optional aggregator, filters postings to
*your* exact criteria, and shows the matches in a local dashboard with one-click
**Apply** links — so you can be early to the roles that fit.

Built around two ideas:
- **Poll the source, not LinkedIn.** ATS boards show a role the moment it's posted,
  before it propagates to the big job sites — that's the "first 100 applicants" edge.
- **Searches are yours to shape.** Each tab is a saved search with its own titles,
  locations, and rules. Ships with a **PM** search (roles that don't require prior PM
  experience); an archived **SWE** search is one click from active.

---

## Quick start

Requires **Python 3.11+** and macOS or Linux.

```bash
git clone <your-repo-url> job-radar
cd job-radar
python3 -m pip install -r requirements.txt
```

Open the dashboard:

```bash
python3 serve.py
```

Then visit **http://127.0.0.1:8765**. Empty at first — run one poll to fill it:

```bash
python3 run.py
```

Reload the dashboard and you'll see matches. (After this, set it to poll itself —
see *Run it automatically* below.)

---

## Using the dashboard

- **Tabs = searches.** Click a tab to see its matches. **＋ New search** adds one;
  **⚙ Filters** edits or deletes them. A deleted search becomes *Archived* (restorable).
- **Match cards** are sorted newest-first. Each has **Apply ↗** (opens the real posting),
  **✓ Applied**, and **Hide**.
- **Three filter rows:**
  - status — New / Applied / Hidden / All
  - **show — All / Remote / Onsite (DC)**
  - posted — 24h / 3 days / 1 week / 2 weeks / 1 month / 3 months
- **⚙ Filters** tab: edit each search's title rules, locations, and the plain-English
  LLM rule. **Save** applies on the next poll.

---

## Get the full set of roles (recommended)

Direct ATS polling only sees the companies in `companies.yaml`. To catch roles from
**every** employer (including ones on no ATS you poll), turn on the **Adzuna** aggregator
— it's free and it's the difference between finding a handful and finding all of them.

1. Sign up at **https://developer.adzuna.com** and copy your **App ID** + **App Key**.
2. Create your local secrets file and paste them in:
   ```bash
   cp scripts/secrets.example.sh scripts/secrets.sh
   # edit scripts/secrets.sh — uncomment and fill ADZUNA_APP_ID / ADZUNA_APP_KEY
   ```
3. That's it. `scripts/secrets.sh` is gitignored, so your keys never get committed.

Optional: add an `ANTHROPIC_API_KEY` in the same file to enable the **LLM filter**,
which makes the fuzzy calls rules can't — e.g. rejecting PM roles that quietly require
prior PM experience. Get one at https://console.anthropic.com.

---

## Run it automatically

The poller is a batch job — it updates a local database and exits. You do **not** need
to keep the dashboard (or any server) running for polling to happen.

On macOS, install it as a background job that polls every 30 minutes:

```bash
scripts/install_launchagent.sh      # start (also runs once immediately)
scripts/uninstall_launchagent.sh    # stop
```

Logs land in `logs/poll.out.log`. Change the cadence by editing `StartInterval` in
`scripts/install_launchagent.sh` and re-running it. Only requirement: your machine is
on (asleep is fine — it runs the missed slot on wake).

Open `python3 serve.py` whenever you want to look; it reads the same database.

---

## Make it yours

- **`profiles.yaml`** — your searches. Each has `title_include` / `title_exclude`
  (regex), `location_include` (DC-metro terms), `remote_us_ok`, an optional `yoe_max`,
  and an `llm_criteria` sentence. Edit here or in the dashboard's Filters tab.
- **`companies.yaml`** — the boards polled directly. Add a company by reading its slug
  from the careers URL:
  - `boards.greenhouse.io/<slug>` → greenhouse
  - `jobs.lever.co/<slug>` → lever
  - `jobs.ashbyhq.com/<slug>` → ashby (case-sensitive)
  - `apply.workable.com/<slug>` → workable
  - `<tenant>.<host>.myworkdayjobs.com/<site>` → workday `{tenant, host, site}`
    (add `search: <keyword>` for big boards so relevant roles aren't buried)
  Run `python3 run.py --list-sources` to confirm it loads.
- **`config.yaml`** — settings: LLM model, Adzuna queries, notifications (email/webhook).

---

## How it works

```
ATS connectors ─▶ normalize ─▶ rule filter ─▶ [LLM gate] ─▶ dedup ─▶ dashboard / alerts
(greenhouse/lever/              (title/loc/    (optional     (SQLite)
 ashby/workable/workday          YOE/remote)    precision)
 + adzuna breadth)
```

- **Rule filter** — fast, deterministic; the location rule accepts only genuinely
  remote-US or DC-metro roles (non-US roles are rejected outright).
- **LLM gate** *(optional)* — Claude Haiku answers a yes/no per posting.
- **Dedup** — SQLite (`data/seen.db`) remembers what you've seen, so you only get new roles.

## Command reference

```bash
python3 serve.py                 # dashboard at http://127.0.0.1:8765
python3 run.py                   # one poll (all searches)
python3 run.py --profile pm      # one search only
python3 run.py --no-llm          # skip the LLM filter
python3 run.py --list-sources    # show configured boards
python3 tests/test_filters.py    # run the filter tests
```

Dependencies: `requests`, `pyyaml` (+ `anthropic` only if you use the LLM filter).
