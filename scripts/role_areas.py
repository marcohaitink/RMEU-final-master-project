"""Areas of play per player-team-season for every league season (fmptool.rating.roles), skipping done ones.
Writes outputs/rating/roles/areas/<league>_<season>.csv. Usage: python scripts/role_areas.py [--budget 160]"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fmptool.rating import roles  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('--budget', type=float, default=1e9, help='stop starting new seasons after this many seconds')
args = ap.parse_args()
t0 = time.time()
dst = roles.R / 'roles' / 'areas'
dst.mkdir(parents=True, exist_ok=True)
todo = []
for d in sorted((roles.R / 'actions').glob('*/*')):
    out = dst / f'{d.parent.name}_{d.name}.csv'
    src = d / 'actions.csv.gz'
    if src.exists() and (not out.exists() or out.stat().st_mtime < src.stat().st_mtime):
        todo.append((d.parent.name, d.name, out))
for key, season, out in todo:
    if time.time() - t0 > args.budget:
        break
    t = time.time()
    roles.areas_season(key, season).to_csv(out, index=False)
    print(f'{key} {season}: {time.time() - t:.0f}s', flush=True)
left = sum(not o.exists() for *_, o in todo)
print('remaining', left)
