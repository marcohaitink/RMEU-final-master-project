"""Match and season ratings (player rating step 4b) for every league season.

    python scripts/rating_ratings.py            # apply the saved calibration to all seasons
    python scripts/rating_ratings.py --refit    # refit the calibration first (references, reliability)

Needs outputs/rating/player_matches/ (scripts/rating_player_matches.py). Calibration: outputs/rating/models/
calibration.json. Writes outputs/rating/ratings/<league>/<season>/match_ratings.csv.gz and season_ratings.csv
(season percentiles pool all 8 leagues of the same season, so every season is recomputed together).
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

from fmptool import paths  # noqa: E402
from fmptool.rating import calibrate as cb  # noqa: E402

R = paths.OUTPUTS / 'rating'
CAL = R / 'models' / 'calibration.json'


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--refit', action='store_true'); a = ap.parse_args()
    t0 = time.time()
    pm = pd.concat([pd.read_csv(f) for f in sorted((R / 'player_matches').glob('*/*.csv.gz'))], ignore_index=True)
    pm['pass_end_ok'] = pm.pass_end_ok.astype(bool)
    print('player-matches', len(pm), round(time.time() - t0), 's', flush=True)
    if a.refit or not CAL.exists():
        cal = cb.fit(pm); CAL.write_text(json.dumps(cal))
        print('calibration fitted', round(time.time() - t0), 's', flush=True)
    cal = json.loads(CAL.read_text())
    mr = cb.match_ratings(pm, cal); print('match ratings', round(time.time() - t0), 's', flush=True)
    st = cb.season_ratings(pm, cal); print('season ratings', round(time.time() - t0), 's', flush=True)
    for (lg, s), x in mr.groupby(['league', 'season']):
        d = R / 'ratings' / lg / s; d.mkdir(parents=True, exist_ok=True)
        x.round(5).to_csv(d / 'match_ratings.csv.gz', index=False, compression='gzip')
        st[(st.league == lg) & (st.season == s)].round(5).to_csv(d / 'season_ratings.csv', index=False)
    print('written', round(time.time() - t0), 's')


if __name__ == '__main__':
    main()
