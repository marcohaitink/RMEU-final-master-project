#!/usr/bin/env python3
"""Download new Scoresway match events from the terminal - the same run as the local web app (scoresway_app/app.py)
with seriaA_26_27.json uploaded, Parquet output, JSON deleted after verified conversion, output
data/scoresway_eventing_data. Run it before the weekly update:

    python scripts/download_events.py                 # current season of every league and cup in the file
    python scripts/download_events.py --league "Serie A" "UEFA Champions League"
    python scripts/download_events.py --all-seasons   # every season in the file (older cup seasons too: slower)
    python scripts/download_events.py --dry-run       # list what would run, no network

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
sys.path.insert(0, str(ROOT / 'scoresway_app'))
import app  # noqa: E402  (scoresway_app/app.py: the web app's download worker)
import scoresway_matchevents as sm  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 allow_abbrev=False)
    ap.add_argument('--ids', default=str(ROOT / 'scoresway_app' / 'seriaA_26_27.json'), help='season-id file (as uploaded to the app)')
    ap.add_argument('--out', dest='out_dir', default=str(ROOT / 'data' / 'scoresway_eventing_data'))
    ap.add_argument('--league', nargs='*', help='only these leagues / cups (names as in the id file)')
    ap.add_argument('--all-seasons', action='store_true', help='every season in the file, not only the latest')
    ap.add_argument('--delay', type=float, default=0.5, help='seconds between downloads (app default 0.5)')
    ap.add_argument('--retry-no-events', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    ids = Path(a.ids)
    entries, problems = app.parse_upload(ids.name, ids.read_text(encoding='utf-8'))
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
        print(f"  {e['league']} {e['season']}  ({e['id']})")
    if a.dry_run:
        return
    if not sm.pyarrow_available():
        sys.exit('Parquet output needs pyarrow: pip install pyarrow (or run from the project venv)')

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
