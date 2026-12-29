#!/usr/bin/env python3
"""Download new Scoresway match events from the terminal - the same run as the local web app (scoresway_app/app.py)
with a season-id file uploaded, Parquet output, JSON deleted after verified conversion, output
data/scoresway_eventing_data. The season ids come from the season folders on disk (their names end in the id), so the
weekly run needs no id file. Run it before the weekly update:

    python scripts/download_events.py                 # current season of every league and cup in the file
    python scripts/download_events.py --league "Serie A" "UEFA Champions League"
    python scripts/download_events.py --all-seasons   # every season on disk / in the file (slower)
    python scripts/download_events.py --dry-run       # list what would run, no network
    python scripts/download_events.py --ids scoresway_app/seasons_all.json    # from a file: needed once for a new
                                                      # season, whose folders do not exist yet

Then: python scoresway_app/scoresway_fixtures.py --all ; python scripts/weekly_update.py ; scripts/publish.sh "..."

Matches already on disk are skipped; matches without event data in the feed stay in each season's
no_event_data.json (--retry-no-events to try them again). Uses app.run_season, so the app and this script stay in
sync. Needs requests + pyarrow (Marco's venv). Ctrl+C stops after the current request.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'scoresway_app'))
from fmptool import leagues  # noqa: E402


def entries_on_disk(data_dir):
    """[{league, season, id}] of every season folder (<competition>_<2026-2027>_<id>) of our leagues, cups and the
    competitions collected for one club (leagues.CLUB_ONLY)."""
    out = []
    for lg in leagues.LEAGUES + leagues.EUROPE + leagues.CLUB_ONLY:
        for d in sorted(Path(data_dir).glob(f'{lg.folder}_*')):
            season, _, sid = d.name[len(lg.folder) + 1:].partition('_')
            if d.is_dir() and season[4:5] == '-' and sid:
                out.append(dict(league=lg.name, season=season.replace('-', '/'), id=sid))
    return out


def old_season_warnings(entries, expected):
    """One warning per league / cup whose newest folder is older than the season being played: folders cannot show a
    season that has not been downloaded yet, so its first run needs --ids."""
    latest = {}
    for e in entries:
        latest[e['league']] = max(latest.get(e['league'], ''), e['season'].replace('/', '-'))
    return [f'{lg}: newest season on disk is {s}, {expected} is being played - run once with --ids FILE'
            for lg, s in latest.items() if s < expected]


def one_club_only(list_matches, entries):
    """Wrap the scraper's list_matches: for a competition collected for one club (Serie C: Inter U23) keep only that
    club's matches, so the other ~1,100 matches of the season are never requested. Other seasons pass through."""
    team = {}
    for e in entries:
        try:
            t = leagues.only_team(e['league'])
        except KeyError:                       # a season-id file can name competitions we do not know
            continue
        if t:
            team[e['id']] = t[0]

    def listed(session, outlet, tmcl):
        matches = list_matches(session, outlet, tmcl)
        if tmcl not in team:
            return matches
        return [m for m in matches
                if team[tmcl] in {c.get('id') for c in m.get('matchInfo', {}).get('contestant') or []}]
    return listed


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 allow_abbrev=False)
    ap.add_argument('--ids', help='season-id file, as uploaded to the app (default: the season folders on disk)')
    ap.add_argument('--out', dest='out_dir', default=str(ROOT / 'data' / 'scoresway_eventing_data'))
    ap.add_argument('--league', nargs='*', help='only these leagues / cups (names as listed by --dry-run)')
    ap.add_argument('--all-seasons', action='store_true', help='every season in the file, not only the latest')
    ap.add_argument('--delay', type=float, default=0.5, help='seconds between downloads (app default 0.5)')
    ap.add_argument('--retry-no-events', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    # scoresway_app/ is local only (the Mac): imported here so the rest of this file can be tested anywhere
    import app                                  # scoresway_app/app.py: the web app's download worker
    import scoresway_matchevents as sm
    if a.ids:
        ids = Path(a.ids)
        entries, problems = app.parse_upload(ids.name, ids.read_text(encoding='utf-8'))
    else:
        entries = entries_on_disk(a.out_dir)
        problems = old_season_warnings(entries, leagues.expected_season())
    for p in problems:
        print('!', p)
    if a.league:
        want = {x.lower() for x in a.league}
        entries = [e for e in entries if e['league'].lower() in want]
    if not a.all_seasons:                      # latest season per league / cup ('2026/2027' > '2025/2026')
        latest = {}
        for e in entries:
            latest[e['league']] = max(latest.get(e['league'], ''), e['season'])
        entries = [e for e in entries if e['season'] == latest[e['league']]]
    if not entries:
        sys.exit('nothing to download (check --league names)')
    print(f"{len(entries)} season(s) -> {a.out_dir}")
    for e in entries:
        only = leagues.only_team(e['league']) if e['league'].lower() in leagues._BY else None
        print(f"  {e['league']} {e['season']}  ({e['id']})" + (f"  - {only[1]} matches only" if only else ''))
    if a.dry_run:
        return
    if not sm.pyarrow_available():
        sys.exit('Parquet output needs pyarrow: pip install pyarrow (or run from the project venv)')

    sm.list_matches = one_club_only(sm.list_matches, entries)
    app.log = lambda msg: print(f"{time.strftime('%H:%M:%S')}  {msg}", flush=True)   # app logs to its web page
    opts = {'format': 'parquet', 'delete_json': True, 'dataset': 'events', 'out': a.out_dir, 'delay': max(0.0, a.delay),
            'workers': 1, 'all_statuses': False, 'outlet': sm.DEFAULT_OUTLET, 'retry_no_events': a.retry_no_events}
    t0, results = time.time(), []
    for e in entries:
        s = {'id': e['id'], 'kind': 'season', 'league': e['league'], 'season': e['season'], 'status': 'queued',
             'total': 0, 'done': 0, 'skipped': 0, 'converted': 0, 'failed': 0, 'bytes_json': 0, 'bytes_pq': 0,
             'format': 'parquet', 'verify': None, 'current': '', 'error': '', 'folder': ''}
        try:
            app.run_season(s, opts)
        except KeyboardInterrupt:
            app.RUN['cancel'].set()
            print('\nstopped')
            break
        results.append(s)
        if s['status'] == 'cancelled':
            break

    print(f"\nSummary ({time.time() - t0:.0f} s)")
    bad = 0
    for s in results:
        new = s['done'] - s['skipped'] - s['converted'] - s['failed']
        flag = '' if s['status'] == 'done' else f"  <- {s['status']}{': ' + s['error'] if s['error'] else ''}"
        bad += bool(flag)
        print(f"  {s['league']:24s} {s['season']:10s} new {new:3d}  on disk {s['skipped']:4d}  failed {s['failed']}{flag}")
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
