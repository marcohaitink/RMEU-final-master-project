"""Cache for the percentile-assignment test (15 Dec 2026): per league season, every outfielder of the FM groups with
the production features z-scored within his group (regulars as reference), the current role and the regular flag.
Run from the repo root: python scripts/rating_train/roles_compare/pct_cache.py [budget_s]
-> outputs/rating/roles/pct_assign/z_<league>_<season>.csv.gz"""
import sys, time
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from fmptool import leagues
from fmptool.rating import roles, rolesys
OUT = Path('outputs/rating/roles/pct_assign')
t0, budget = time.time(), float(sys.argv[1]) if len(sys.argv) > 1 else 150
for lg in leagues.LEAGUES:
    for s in ['2021-2022', '2022-2023', '2023-2024', '2024-2025', '2025-2026']:
        dst = OUT / f'z_{lg.key}_{s}.csv.gz'
        if dst.exists():
            continue
        if time.time() - t0 > budget:
            sys.exit('budget reached')
        feat = rolesys.features_season(lg.key, s)
        cur = roles.fm_frame(feat, 900)[['player_id', 'team_id', 'role']]
        d, F = roles._features(feat.reset_index(drop=True)); d['grp'] = roles._group_of(d)
        reg = ((d.minutes >= 900) & (d.role_share >= 0.6)).values
        parts = []
        for g in ['CB', 'FB', 'DM', 'CM', 'WIDE', 'ST']:
            m = (d.grp == g).values
            if not m.any():
                continue
            Fm = F[m]; r = reg[m]
            z = (Fm - Fm[r].mean()) / Fm[r].std()
            meta = d.loc[m, ['league', 'season', 'player', 'player_id', 'team', 'team_id', 'minutes', 'grp', 'role_group',
                             'outer3_share', 'left_share', 'right_share']].copy()
            meta['regular'] = r
            parts.append(pd.concat([meta, z], axis=1))
        x = pd.concat(parts).merge(cur, on=['player_id', 'team_id'], how='left')
        x.to_csv(dst, index=False); print(lg.key, s, len(x), f'{time.time() - t0:.0f}s', flush=True)
