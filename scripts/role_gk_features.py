"""Keeper role features (fmptool.rating.rolesys.gk_features_season) for every league season.
Writes outputs/rating/roles/gk_features/<league>_<season>.csv. Usage: python scripts/role_gk_features.py [--budget 160]"""
import argparse, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fmptool.rating import rolesys  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--budget', type=float, default=1e9); args = ap.parse_args()
t0 = time.time(); dst = rolesys.R / 'roles' / 'gk_features'; dst.mkdir(parents=True, exist_ok=True)
for d in sorted((rolesys.R / 'actions').glob('*/*')):
    out = dst / f'{d.parent.name}_{d.name}.csv'
    if out.exists() and out.stat().st_mtime >= (d / 'actions.csv.gz').stat().st_mtime:
        continue
    if time.time() - t0 > args.budget:
        print('budget reached'); break
    rolesys.gk_features_season(d.parent.name, d.name).to_csv(out, index=False)
    print(d.parent.name, d.name, round(time.time() - t0), 's', flush=True)
