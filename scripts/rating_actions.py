"""Build the VAEP action tables (player rating, step 1) for every league season, skipping finished ones.

    python scripts/rating_actions.py                        # all 8 leagues, 2021/22-2026/27
    python scripts/rating_actions.py serie-a 2025-2026      # one league (and optionally one season)
    python scripts/rating_actions.py --budget 150           # stop starting new seasons after 150 s

Output per season: outputs/rating/actions/<league>/<season>/actions.csv.gz, segments.csv.gz, stats.json.
The current season (2026/27) is rebuilt when its event folder has more matches than the stored table.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fmptool import leagues, paths  # noqa: E402
from fmptool.rating import actions as ra  # noqa: E402

OUT = paths.OUTPUTS / 'rating' / 'actions'


def done(out, season_dir):
    st = out / 'stats.json'
    if not st.exists():
        return False
    n_files = len(list(Path(season_dir).glob('*.parquet')))
    d = json.loads(st.read_text())
    return d.get('n_match_files') == n_files and d.get('version', 1) == ra.VERSION


def run_one(league, season):
    sd = leagues.season_dir(league, season)
    out = OUT / league / season
    if done(out, sd):
        return None
    t0 = time.time()
    R = ra.build_actions(sd)
    out.mkdir(parents=True, exist_ok=True)
    R['actions'].to_csv(out / 'actions.csv.gz', index=False, compression='gzip')
    R['segments'].to_csv(out / 'segments.csv.gz', index=False, compression='gzip')
    st = dict(R['stats'], version=ra.VERSION, league=league, season=season, n_match_files=len(list(Path(sd).glob('*.parquet'))),
              matches=len(R['matches']), seconds=round(time.time() - t0))
    (out / 'stats.json').write_text(json.dumps(st, indent=1))
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('league', nargs='?')
    ap.add_argument('season', nargs='?')
    ap.add_argument('--budget', type=float, default=0, help='seconds; 0 = no limit')
    a = ap.parse_args()
    t0 = time.time()
    lgs = [a.league] if a.league else [lg.key for lg in leagues.LEAGUES]
    for lg in lgs:
        for s in ([a.season] if a.season else leagues.seasons(lg)):
            if a.budget and time.time() - t0 > a.budget:
                print('budget reached'); return
            st = run_one(lg, s)
            print(lg, s, 'skipped (done)' if st is None else st, flush=True)


if __name__ == '__main__':
    main()
