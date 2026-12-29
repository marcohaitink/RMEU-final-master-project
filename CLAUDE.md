# CLAUDE.md - working on Squadra

Read by Claude at the start of every session. Keep it short and current: lasting rules here, principles in
`principles/`, history in `CHANGELOG.md`. Anything session-specific belongs in a pull request, not in this file.

## The project
Marco (football analyst, Python + pandas) builds **Squadra** (Italian for *team* and *set square*): a squad-planning
platform that answers *what squad should Inter build for 2027/28, and within what budget?* - due **end of May 2027**.
Data: Opta-format event data scraped from Scoresway (no 360, no tracking), 8 leagues, 5 full seasons + 2026/27,
plus the European cups. Website: <https://marcohaitink.github.io/RMEU-final-master-project/>.

Claude's role: performance analyst + data scientist. Brief code explanations; effort goes into the football
reasoning. State assumptions, what a metric *cannot* tell, and a confidence level for claims.

Sections: Team Analysis (live: club pages, Inter's report, frozen next-opponent reports, report builder), player
ratings and roles (live: player pages), Squad Audit, Coach Audit, Candidate Search, ROI Model, Squad builder
(planned), Blog. How they connect: `principles/product.md`.

## Where things are
- `fmptool/` the package: `gamemodel/` (Team Analysis), `rating/` (VAEP-style ratings, post-shot xG, roles),
  `common/` (loading, plots), `leagues.py` (8 leagues, `EUROPE`, `YOUTH`), `paths.py` (env overrides: `FMPTOOL_DATA`,
  `FMPTOOL_ASSETS`, `FMPTOOL_ROOT`).
- `scripts/` pipelines: `download_events.py`, `weekly_update.py`, `build_reports.py`, `build_site.py`, `rating_*.py`,
  `check.py` (the check harness), `data_sync.py` (private data repo), `publish.sh`, `check_commit.py`.
- `docs/` the website (static HTML/JS; generated data under `docs/mop/{data,img,logos,reports}` is never committed).
- `notes/` analyst notes (live and frozen opponent reports). `tests/` unit tests and data checks.
- Local only (git-ignored): `data/`, `assets/`, `outputs/`. The private data repo `squadra-data` holds the current
  season's events, `outputs/` (minus past-season action tables), logos and the built site data; all seasons and the
  headshot originals stay on the Mac.
- `scoresway_app/` the scraper and `sofascore_app/` (SofaScore ratings, rating calibration): local only, on the Mac.

## Commands
```bash
pip install -e ".[dev]"                          # package + pytest + playwright (dev extra)
python scripts/check.py                          # ALL checks: unit, data, ratings, site (skips what it cannot run)
python scripts/check.py --only unit,site         # a subset: unit, data, ratings, site
python scripts/download_events.py                # Mac only: new match events (Scoresway answers only there)
python scoresway_app/scoresway_fixtures.py --all # Mac only: calendars, clubs, coaches. NEVER add --out (it is
                                                 # read as --outlet and every request gets HTTP 403)
python scripts/weekly_update.py                  # store, ratings, reports, change notes, site
python scripts/weekly_update.py --steps reports,site --no-images   # after editing notes
python scripts/data_sync.py push | pull | status # the private data repo (one snapshot commit)
scripts/publish.sh "message"                     # code -> pull request; --site-only: website -> gh-pages
                                                 # (--dry-run builds it without pushing)
```
The weekly cycle is automated (Tuesday): `scripts/weekly_mac.sh` on the Mac (launchd) downloads, updates, checks
and pushes data; a scheduled Claude session then checks again, summarises and waits for Marco's OK to publish.

## Working rules
- **The repository is public.** Never commit `data/`, `assets/`, `outputs/`, parquet/pkl/docx/pdf, generated site
  data, headshots or raw event positions. `check_commit.py` and CI refuse them. Details: `principles/safety.md`.
- **Changes go through pull requests**: a branch per change, `python scripts/check.py` green before pushing, CI and
  Claude's review on the PR, Marco merges. Nothing is pushed to `main` directly. The website goes live only after
  Marco's OK (`publish.sh --site-only`).
- Every change ships with a way to check it: a test, a data check, or a site smoke check in `scripts/check.py`.
  A bug fixed once gets a check so it cannot come back.
- Never overwrite Marco's notebooks (`notebooks/gamemodel/02_buildup*`, `99_report*`): give cells to paste.
- Edit Marco's modules in place with small changes; keep behaviour unless the task is to change it. New work goes
  in new modules or scripts. Black/ruff-like style, 120-character lines.
- Metrics stay **league-only** (percentiles within the league; European matches fill calendars and results only)
  until the cross-league adjustment exists.
- Never work around a site's refusal (scraper imitating a browser, other hosts for a blocked page): ask Marco.
- Ambiguous but cheap to redo: take the reading that matches the existing structure, do it, say which reading.
  Expensive or irreversible: ask first.

## Environments
- **Marco's Mac**: repo at `/Users/marco/Documents/RMEU/FMP`, venv `.venv` (Python 3.14, pandas 3.1, plotly 7).
  The only place Scoresway answers; runs `weekly_mac.sh`.
- **Cloud session** (preferred for development): attach this repo and `marcohaitink/squadra-data`, then
  `bash scripts/cloud_setup.sh` (installs the package, pulls the data into place). Full pipeline except downloads.
- **Device bridge** (Claude desktop linked to the Mac): a Linux VM with the repo at `~/mnt/FMP`, Python 3.10,
  pandas 2.3, no pyarrow (`fmptool.common.pqlite`), 180 s per command, no network to GitHub or Scoresway, no
  deletes without permission, and it cannot write `.github/` (protected: workflow changes are made in a cloud
  session or by Marco). Use it only for things that must touch the Mac's files.

## Visual language and product rules
`principles/design.md` (palette, type, charts) and `principles/product.md` (honest colouring, small samples,
readability). Definitions of coordinates, possession, roles, xG etc.: `principles/definitions.md`.

## Current state (update when it changes)
- Live: Team Analysis (8 leagues, 150 clubs), Inter's report, frozen next-opponent reports + builder, European
  calendars and league-phase tables, player ratings and FM-style roles with role-specific pitch maps.
- Collected, not used yet: Serie C, all clubs (`leagues.YOUTH`), for a youth section: can Inter U23 players step up?
- In progress: role definitions. Parked: European light report for opponents outside the 150 (first needed
  Slovan Bratislava, UCL MD8, 27 Jan 2027); logos for European clubs outside the 150; cross-league adjustment.
- Next: Squad Audit, Coach Audit, then Candidate Search, ROI Model, Squad builder.
