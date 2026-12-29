# Changelog

Milestones, newest first. Detailed session notes from before 24 Dec 2026 are kept locally in
`outputs/notes/HANDOFF_*.md`.

## December 2026
- **29 Dec** - Serie C added to the event download (all clubs, `leagues.YOUTH`), so Inter U23 players can be compared
  with the league and with their age group in a youth section to come. Checks: every played match is on disk, birth
  dates are present. Not in the ratings or reports yet.
- **24 Dec** - Workflow: `CLAUDE.md` and `principles/`, check harness (`scripts/check.py`, `tests/`), pull-request
  flow with CI and Claude review, private data repo (`scripts/data_sync.py`), cloud setup, Tuesday automation
  (`scripts/weekly_mac.sh` + scheduled Claude session), monthly maintenance session.
- **24 Dec** - SofaScore ratings removed from the public repository and blocked, with a check on every tracked
  file; website publishing works in cloud sessions (no rsync), `publish.sh --dry-run`.
- **17 Dec** - Project infographic (two A4 pages).
- **15 Dec** - Player page: role-specific pitch row (GK, CB, FB, DM/CM, AM, W/ST), receptions map; hybrid role
  assignment with role calculation card; role-mix radar; terminal event download (`download_events.py`).
- **14 Dec** - Match rating breakdown; errors and being dribbled past in the rating model; SofaScore-fitted events.
- **12-13 Dec** - FM-style role profiles for all eight groups, blended with last season under 900 minutes; club
  page Goal contributions card.
- **11 Dec** - Player ratings v1-v3: action tables, VAEP-style values on 5 seasons, post-shot xG, match and season
  ratings (3-10), player pages on the site. European cups: calendars with round names, full club and coach lists,
  weekly freeze across competitions, European calendars and league-phase tables on the site.
- **9-10 Dec** - Squadra redesign and wordmark; publishing via `gh-pages`; Borussia Dortmund tailored report;
  European event downloads.
- **8 Dec** - Club platform (150 clubs) in the site; weekly pipeline; tailored opponent report builder; line-up fix
  (Opta slot template, best-fit XI).
- **6-7 Dec** - Team-agnostic refactor; Part 3 Defensive Organisation; metric screening.

## November 2026
- Inter model of play: Build-up, Progression, Finishing, Attacking Transition; first report and notebooks.
