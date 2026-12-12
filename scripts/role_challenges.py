"""Opta challenges (typeId 45: player dribbled past by an opponent's take-on) per player-team-season, from the raw
event files (not in the action tables). Writes outputs/rating/roles/challenges/<league>_<season>.csv; skips done
seasons. Usage: python scripts/role_challenges.py [--budget 160]"""
import argparse, glob, os, sys, time
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fmptool import leagues, paths  # noqa: E402
from fmptool.common import io  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--budget', type=float, default=1e9); args = ap.parse_args()
t0 = time.time(); dst = paths.OUTPUTS / 'rating' / 'roles' / 'challenges'
for d in sorted((paths.OUTPUTS / 'rating' / 'actions').glob('*/*')):
    key, season = d.parent.name, d.name
    out = dst / f'{key}_{season}.csv'
    files = sorted(glob.glob(os.path.join(leagues.season_dir(key, season), '*.parquet')))
    if out.exists() and out.stat().st_mtime >= max(os.path.getmtime(f) for f in files):
        continue
    if time.time() - t0 > args.budget:
        print('budget reached'); break
    rows = []
    for f in files:
        e, meta = io._read_one(f)
        c = e.loc[e.typeId == 45, ['playerId', 'contestantId']]
        if len(c):
            rows.append(c.value_counts().rename('challenges').reset_index())
    r = pd.concat(rows).groupby(['playerId', 'contestantId']).challenges.sum().reset_index()
    r.columns = ['player_id', 'team_id', 'dribbled_past']
    r.to_csv(out, index=False); print(key, season, len(files), 'files', round(time.time() - t0), 's', flush=True)
