"""KPI candidates per player-team-season (fmptool.rating.roles.kpis_season) for every league season.
Writes outputs/rating/roles/kpis/<league>_<season>.csv. Usage: python scripts/role_kpis.py [--budget 160]"""
import argparse, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fmptool.rating import roles  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--budget', type=float, default=1e9); args = ap.parse_args()
t0 = time.time(); dst = roles.R / 'roles' / 'kpis'; dst.mkdir(parents=True, exist_ok=True)
for d in sorted((roles.R / 'actions').glob('*/*')):
    out = dst / f'{d.parent.name}_{d.name}.csv'
    deps = [d / 'actions.csv.gz', roles.R / 'roles' / 'challenges' / f'{d.parent.name}_{d.name}.csv']
    if out.exists() and all(not p.exists() or p.stat().st_mtime <= out.stat().st_mtime for p in deps):
        continue
    if time.time() - t0 > args.budget:
        print('budget reached'); break
    roles.kpis_season(d.parent.name, d.name).to_csv(out, index=False)
    print(d.parent.name, d.name, round(time.time() - t0), 's', flush=True)
