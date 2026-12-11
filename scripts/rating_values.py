"""VAEP values per action from the exported models (numpy only - no scikit-learn needed). Use for new data, e.g. the
weekly update of the current season; the historical seasons were valued in the cloud with the same models.

    python scripts/rating_values.py                     # every league, current season (rebuilt when actions changed)
    python scripts/rating_values.py serie-a 2025-2026   # one league / season
    python scripts/rating_values.py --budget 150

Needs outputs/rating/actions/<league>/<season>/actions.csv.gz (scripts/rating_actions.py) and the models in
outputs/rating/models/ (vaep_scores.npz, vaep_concedes.npz, priors.json).
Writes outputs/rating/values/<league>/<season>/values.csv.gz (match_id, action_id, p_scores, p_concedes, offensive,
defensive, vaep).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fmptool import leagues, paths  # noqa: E402
from fmptool.rating import vaep  # noqa: E402

R = paths.OUTPUTS / 'rating'
MOD = R / 'models'


def run_one(league, season, models, priors):
    src = R / 'actions' / league / season / 'actions.csv.gz'
    dst = R / 'values' / league / season / 'values.csv.gz'
    if not src.exists():
        return 'no actions'
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return 'up to date'
    t0 = time.time()
    a = pd.read_csv(src, low_memory=False).sort_values(['match_id', 'action_id'], kind='stable').reset_index(drop=True)
    X = vaep.features(a)
    assert list(X.columns) == list(models['scores']['cols']), 'feature columns differ from the trained model'
    ps = vaep.predict_proba(models['scores'], X.values)
    pc = vaep.predict_proba(models['concedes'], X.values)
    v = vaep.values(a, ps, pc, penalty_prior=priors['penalty_prior'], corner_prior=priors['corner_prior'])
    v.insert(0, 'action_id', a.action_id.values); v.insert(0, 'match_id', a.match_id.values)
    dst.parent.mkdir(parents=True, exist_ok=True)
    v.round(5).to_csv(dst, index=False, compression='gzip')
    return f'{len(v)} actions, {round(time.time() - t0)} s'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('league', nargs='?'); ap.add_argument('season', nargs='?')
    ap.add_argument('--budget', type=float, default=0)
    a = ap.parse_args()
    models = {k: dict(np.load(MOD / f'vaep_{k}.npz', allow_pickle=True)) for k in ['scores', 'concedes']}
    priors = json.loads((MOD / 'priors.json').read_text())
    t0 = time.time()
    for lg in ([a.league] if a.league else [x.key for x in leagues.LEAGUES]):
        for s in ([a.season] if a.season else [leagues.seasons(lg)[-1]]):
            if a.budget and time.time() - t0 > a.budget:
                print('budget reached'); return
            print(lg, s, run_one(lg, s, models, priors), flush=True)


if __name__ == '__main__':
    main()
