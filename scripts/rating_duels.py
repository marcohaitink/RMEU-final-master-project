"""Raw-event counts the action tables leave out (fmptool.rating.duels) for every league season, skipping cached ones.
Usage: python scripts/rating_duels.py [--budget 160] [--season 2026-2027]"""
import argparse, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fmptool.rating import duels  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--budget', type=float, default=1e9); ap.add_argument('--season')
a = ap.parse_args(); t0 = time.time()
for d in sorted((duels.R / 'actions').glob('*/*')):
    if a.season and d.name != a.season:
        continue
    if time.time() - t0 > a.budget:
        print('budget reached'); break
    t = time.time(); duels.counts(d.parent.name, d.name)
    if time.time() - t > 0.5:
        print(d.parent.name, d.name, round(time.time() - t), 's', flush=True)
print('done', round(time.time() - t0), 's')
