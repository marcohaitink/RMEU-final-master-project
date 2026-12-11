"""Shots on target faced by keepers, per league season (player rating step 3; resumable).

    python scripts/rating_shots.py [league] [season] [--budget 150]

Needs outputs/rating/actions/... (scripts/rating_actions.py). Writes outputs/rating/shots/<league>/<season>/shots.csv.gz, with post-shot xG (psxg) and goals prevented
(prevented = psxg - goal) once outputs/rating/models/psxg.npz exists (fitted in the cloud: scripts/rating_train/train_psxg.py).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fmptool import leagues, paths  # noqa: E402
from fmptool.rating import shots as rs  # noqa: E402

R = paths.OUTPUTS / 'rating'
PSXG_MODEL = R / 'models' / 'psxg.npz'
_M = {}


def add_psxg(s):
    """psxg = P(goal | shot on target, placement) from the exported model; prevented = psxg - goal (keeper credit)."""
    from fmptool.rating import psxg as px, vaep
    if 'm' not in _M:
        _M['m'] = dict(np.load(PSXG_MODEL, allow_pickle=True))
    s = s.copy()
    s['psxg'] = vaep.predict_proba(_M['m'], px.features(s).values).round(5)
    s['prevented'] = (s.psxg - s.goal.astype(float)).round(5)
    return s


def run_one(league, season):
    src = R / 'actions' / league / season / 'actions.csv.gz'
    dst = R / 'shots' / league / season / 'shots.csv.gz'
    if not src.exists():
        return 'no actions'
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        s = pd.read_csv(dst)
        if 'psxg' in s.columns or not PSXG_MODEL.exists():
            return 'up to date'
        add_psxg(s).to_csv(dst, index=False, compression='gzip')   # older table: add post-shot xG only
        return f'{len(s)} shots: post-shot xG added'
    t0 = time.time()
    a = pd.read_csv(src, usecols=['match_id', 'action_id', 'event_id', 'team_id', 'team', 'opp', 'player_id', 'player',
                                  'is_gk', 'xg_proxy'], low_memory=False)
    s = rs.build_shots(leagues.season_dir(league, season), a)
    if PSXG_MODEL.exists():
        s = add_psxg(s)
    dst.parent.mkdir(parents=True, exist_ok=True)
    s.to_csv(dst, index=False, compression='gzip')
    return f'{len(s)} shots on target, {int(s.goal.sum())} goals, no keeper {int(s.keeper_id.isna().sum())}, ' \
           f'{round(time.time() - t0)} s'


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
