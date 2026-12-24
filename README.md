# Squadra

Final master project (RMEU). The question: what squad should Inter build for 2027/28, and within what budget?
*Squadra* is Italian for both *team* and *set square*: the squad is planned in steps, like a technical drawing.

1. **Team Analysis** *(live)* – how teams play, phase by phase, each measured against its own league:
   Inter's model of play, every club in eight European leagues, frozen next-opponent reports and a builder for
   tailored, printable opponent reports (`fmptool.gamemodel`, `scripts/`, `docs/mop/`)
2. **Requirements & audit** – Squad Audit and Coach Audit against the model *(planned)*
3. **Value & search** – Candidate Search and ROI Model *(planned)*
4. **Decision & output** – squad builder: fit per euro under the wage cap *(planned)*

Website: <https://marcohaitink.github.io/RMEU-final-master-project/> (GitHub Pages, `gh-pages` branch).

## Repository layout

```
fmptool/                    the Python package
  paths.py                  where data, assets, outputs and the website live (relative to this folder)
  leagues.py                the 8 leagues (key, name, scraper folder) and their season folders
  common/                   shared: event loading (io, pqlite), pitch plots, tables, profile maps
  gamemodel/                Team Analysis
    core.py                 load a season (build_all), possession, phases, roles (Opta slot template), data_status
    lineup.py               formations, roles, most common XI (best_fit), pitch layout of the XI
    buildup.py, progression.py, finishing.py, att_transition.py, def_organisation.py
                            one module per phase: episodes, metrics, findings, report chapter
    report.py               the HTML report (chapters, findings, analyst-note boxes, line-up)
    store.py                the season store: everything the website needs, per league, as CSV / JSON / NPZ
    notes.py                analyst notes (notes/<club>.md) and the facts they rest on
    update.py               merge nested scraper downloads (sync_nested)
scripts/
  weekly_update.py          the weekly pipeline (data -> store -> reports -> change notes -> site)
  build_reports.py          model-of-play reports; freeze / render the next-opponent report
  build_site.py             site data from the store: docs/mop/data, logos, headshot thumbnails, reports
  publish.sh                code -> main, website -> gh-pages
  check_commit.py           refuses data, third-party files, large files and notebooks with outputs
  start_jupyter.sh
notes/                      analyst notes: <club>.md (live reports), opponents/<club>_before_gwNN.md (frozen reports)
notebooks/gamemodel/        one notebook per phase (02_buildup … 06_def_organisation) for exploring and testing
docs/                       the website
  index.html                home: the decision pipeline
  team-analysis.html        Team Analysis: Inter first, then every club of the 8 leagues
  mop/                      club page, report viewer, tailored report builder (+ generated data, not in main)
  squad-audit.html …        planned modules (assets/js/module.js)
  blog/, build_blog.py      the blog (see docs/README.md)
  brand.html, assets/       shared style (assets/css/site.css), shell (assets/js/site.js), logo and favicon
pyproject.toml              package definition and dependencies
requirements.txt            exact versions used for the 2026/27 season
```

Kept local (see `.gitignore`): `data/` (scraped event data, not redistributable), `assets/` (club logos and player
headshots, third-party), `outputs/` (season store and its weekly archive, reports, change notes) and the generated
website data (`docs/mop/data`, `img`, `logos`, `reports`, `docs/reports`), which is published only on `gh-pages`.

## Set up

Requires Python 3.10+ (built with 3.14).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[notebooks]"     # installs fmptool from this folder, plus JupyterLab
nbstripout --install              # strip notebook outputs on every commit (once per clone)
```

## Data

One parquet file per match in `data/scoresway_eventing_data/<League>_<season>_<id>/`, with `_fixtures.csv`,
`_clubs.csv` and `_coaches.csv` beside them, for the leagues in `fmptool/leagues.py` (Serie A, Premier League,
La Liga, Bundesliga, Ligue 1, Primeira Liga, Eredivisie, Belgian Pro League). Team Analysis uses the latest season of
each league; earlier seasons are kept for the candidate search. The event data is not distributed with this
repository; point the code elsewhere with `FMPTOOL_DATA=/path/to/folder`. Logos and headshots come from
`assets/logos/` and `assets/players/<league>/<club>/` (`download_logos.py`, `download_portraits.py`).

## Every week

```bash
# Automated every Tuesday: scripts/weekly_mac.sh (launchd, 06:30) runs steps 1-3 and pushes the private data;
# a scheduled Claude session checks it, sends a summary and publishes the site after your OK. By hand:
# 1. download the new matches (Mac only: Scoresway answers only there; a league that fails is skipped)
python scripts/download_events.py
python scoresway_app/scoresway_fixtures.py --all          # never add --out
# 2. update everything: season store (+ archive per round), ratings, Inter's report, next-opponent freeze,
#    change notes, site
python scripts/weekly_update.py
# 3. check, and sync the private data
python scripts/check.py
python scripts/data_sync.py push
# 4. read outputs/updates/changes_<season>_gwNN.md, update notes/inter-milan.md and notes/opponents/<next>.md,
#    then rebuild reports and site only
python scripts/weekly_update.py --steps reports,site --no-images
# 5. publish the website (code changes go through a pull request: scripts/publish.sh "message")
scripts/publish.sh --site-only
```

Working with Claude: `CLAUDE.md` (rules, commands, environments) and `principles/` (product, design, data handling,
definitions). Every change goes through a pull request; `python scripts/check.py` must pass first.

| Task | How |
|---|---|
| One report, or all clubs of a league | `python scripts/build_reports.py --league serie-a --team Inter` / `--all` |
| Freeze / re-render the next opponent | `python scripts/build_reports.py --freeze-next-opponent` |
| Rebuild the site data only | `python scripts/build_site.py` (`--league …`, `--no-images`) |
| Look at the site locally | `cd docs && python3 -m http.server 8000`, open <http://localhost:8000> |
| Work on a phase | `scripts/start_jupyter.sh`, open `notebooks/gamemodel/0x_….ipynb` |
| Write a blog post | see `docs/README.md` |
| Publish only the website | `scripts/publish.sh --site-only` |
| Code change -> pull request | `scripts/publish.sh "message"` (CI + Claude review, merge on GitHub) |
| Run every check | `python scripts/check.py` (`--only unit,data,ratings,site`) |

CSS and JS links carry a version tag (`?v=…`): change it when those files change so browsers load the new version.

## Analyst notes

`notes/<club slug>.md` has one section per report part (`## attacking-organisation`, …). A comment line under the
heading records the game week and the facts the note rests on, e.g.
`<!-- gw: 14 | facts: bui.passes_per_episode rank <= 3; xtra.win_entry_drop_pts >= 10 -->`. Every build checks the facts
against the new numbers; a note whose facts no longer hold is flagged in the report and in the weekly change notes.
Frozen opponent reports read `notes/opponents/<file>.md`, created empty when the opponent is frozen.

## Method notes

Definitions (possession, sequences, episodes, xG, roles, dimensions, reliability) are in the module docstrings and in
the glossary of each report chapter. Every number is read against the club's own league; dimensions with split-half
reliability below 0.5 in a league are marked provisional. The analysis uses event data only (no tracking, no freeze
frames), and each chapter states what its metrics cannot show. No raw event positions are published: the site shows
derived metrics, smoothed grids and small plotted sets (shots, crosses, set pieces).
