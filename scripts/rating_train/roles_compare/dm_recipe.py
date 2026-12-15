"""Defensive Midfielder recipe for the DM group (15 Dec 2026): candidates vs the current DM roles (standard role at
a fixed 0.5). Production features (roles._features), z within DM regulars per league season, 2021/22-2025/26.
Run from the repo root. Caches the DM frame in outputs/rating/roles/dm_recipe/dm_z.csv.gz."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from fmptool import leagues
from fmptool.rating import roles, rolesys
CACHE = Path('outputs/rating/roles/dm_recipe/dm_z.csv.gz')
CAND = {'A screen + simple': ['s_central_mid', 'z_interception', '-z_prog_pass', '-z_long'],
        'B screen + recover': ['s_central_mid', 'z_interception', 'z_recovery', '-z_long'],
        'C ball-winner': ['s_central_mid', 'z_interception', 'z_tackle', 'z_recovery'],
        'D screen + recycle': ['s_central_mid', 'z_interception', 'z_pass', '-z_long']}
def frame():
    if CACHE.exists():
        return pd.read_csv(CACHE)
    out = []
    for lg in leagues.LEAGUES:
        for s in ['2021-2022', '2022-2023', '2023-2024', '2024-2025', '2025-2026']:
            feat = rolesys.features_season(lg.key, s)
            d, F = roles._features(feat.reset_index(drop=True)); d['grp'] = roles._group_of(d)
            m = (d.grp == 'DM').values
            r = ((d.minutes >= 900) & (d.role_share >= 0.6)).values[m]
            Fm = F[m]; z = (Fm - Fm[r].mean()) / Fm[r].std()
            x = d.loc[m, ['league', 'season', 'player', 'player_id', 'team', 'team_id', 'minutes']].copy()
            x['regular'] = r
            cols = sorted({p.lstrip('-') for v in CAND.values() for p in v} | {'z_prog_pass', 'z_long', 'z_pass', 's_deep_central', 's_deep'})
            out.append(pd.concat([x, z[cols]], axis=1))
    f = pd.concat(out, ignore_index=True); f.to_csv(CACHE, index=False); return f
def kappa(a, b):
    a, b = np.asarray(a, str), np.asarray(b, str); po = (a == b).mean()
    pe = sum((a == k).mean() * (b == k).mean() for k in set(a) | set(b)); return (po - pe) / (1 - pe)
def assign(z, dm=None):
    sc = pd.DataFrame({'Deep-Lying Playmaker': roles._recipe(z, ['z_prog_pass', 'z_long', 'z_pass']),
                       'Half-Back': roles._recipe(z, ['s_deep_central', 's_deep'])})
    sc['Defensive Midfielder'] = 0.5 if dm is None else np.maximum(0.5, roles._recipe(z, dm))
    return sc.idxmax(axis=1)
def nxt(x, cols):
    x = x.copy(); x['s0'] = x.season.str[:4].astype(int)
    return x.merge(x.assign(s0=x.s0 - 1)[['player_id', 's0'] + cols], on=['player_id', 's0'], suffixes=('', '_n'))
if __name__ == '__main__':
    f = frame(); x = f[f.regular].reset_index(drop=True)
    x['cur'] = assign(x)
    dlp, hb = roles._recipe(x, ['z_prog_pass', 'z_long', 'z_pass']), roles._recipe(x, ['s_deep_central', 's_deep'])
    print(f'DM regulars {len(x)}')
    n = nxt(x, ['cur']); print(f'current      same {100*(n.cur==n.cur_n).mean():.0f}%  kappa {kappa(n.cur, n.cur_n):.2f}  shares',
                                x.cur.value_counts(normalize=True).round(2).to_dict())
    for k, rec in CAND.items():
        x['sc'] = roles._recipe(x, rec); x['role'] = assign(x, rec)
        n = nxt(x, ['role', 'sc'])
        print(f'{k:18s} same {100*(n.role==n.role_n).mean():.0f}%  kappa {kappa(n.role, n.role_n):.2f}  score y2y {n.sc.corr(n.sc_n):.2f}'
              f'  r(DLP) {x.sc.corr(dlp):+.2f} r(HB) {x.sc.corr(hb):+.2f}  changed {100*(x.role!=x.cur).mean():.0f}%  shares',
              x.role.value_counts(normalize=True).round(2).to_dict())
