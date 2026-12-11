"""Player-match tables (player rating step 4a), per league season; skips seasons whose inputs did not change.

    python scripts/rating_player_matches.py [league] [season] [--budget 150]

Needs actions, values and shots (scripts/rating_actions.py, rating_values.py, rating_shots.py).
Writes outputs/rating/player_matches/<league>/<season>.csv.gz (adds league / season / date columns).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fmptool import leagues, paths  # noqa: E402
from fmptool.rating import aggregate as ag  # noqa: E402

R = paths.OUTPUTS / 'rating'


def run_one(league, season):
    d = R / 'actions' / league / season
    srcs = [d / 'actions.csv.gz', d / 'segments.csv.gz', R / 'values' / league / season / 'values.csv.gz',
            R / 'shots' / league / season / 'shots.csv.gz']
    dst = R / 'player_matches' / league / f'{season}.csv.gz'
    if not all(p.exists() for p in srcs):
        return 'inputs missing: ' + ', '.join(str(p.relative_to(R)) for p in srcs if not p.exists())
    if dst.exists() and dst.stat().st_mtime >= max(p.stat().st_mtime for p in srcs):
        return 'up to date'
    t0 = time.time()
    a = pd.read_csv(srcs[0], usecols=['match_id', 'action_id', 'team_id', 'team', 'player_id', 'player', 'type',
                                      'result', 'xg_proxy', 'x', 'y', 'duel_loser_id', 'duel_loser', 'duel_loser_team'])
    seg = pd.read_csv(srcs[1]); v = pd.read_csv(srcs[2]); s = pd.read_csv(srcs[3])
    q = R / 'match_quality.csv'
    ok = None
    if q.exists():
        qq = pd.read_csv(q, usecols=['match_id', 'pass_end_ok']); ok = dict(zip(qq.match_id, qq.pass_end_ok))
    pr = R / 'models' / 'priors.json'
    pen = json.loads(pr.read_text())['penalty_prior'] if pr.exists() else 0.8144
    dv = R / 'models' / 'duel_values.json'
    duel = json.loads(dv.read_text()) if dv.exists() else None
    gp = R / 'models' / 'gk_expected.json'
    gkt = json.loads(gp.read_text()) if gp.exists() else None
    pm = ag.player_matches(a, v, seg, s, ok, penalty_prior=pen, duel_table=duel, gk_table=gkt)
    pm.insert(0, 'season', season); pm.insert(0, 'league', league)
    dates = {}
    fx = Path(leagues.season_dir(league, season)) / 'matches_index.json'
    if fx.exists():
        dates = {m['id']: m['date'][:10] for m in json.loads(fx.read_text())}
    pm.insert(3, 'date', pm.match_id.map(dates))
    dst.parent.mkdir(parents=True, exist_ok=True)
    pm.round(5).to_csv(dst, index=False, compression='gzip')
    return f'{len(pm)} player-matches, {round(time.time() - t0)} s'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('league', nargs='?'); ap.add_argument('season', nargs='?')
    ap.add_argument('--budget', type=float, default=0)
    a = ap.parse_args()
    t0 = time.time()
    for lg in ([a.league] if a.league else [x.key for x in leagues.LEAGUES]):
        for s in ([a.season] if a.season else leagues.seasons(lg)):
            if a.budget and time.time() - t0 > a.budget:
                print('budget reached'); return
            print(lg, s, run_one(lg, s), flush=True)


if __name__ == '__main__':
    main()
