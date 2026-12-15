"""Percentile-based role assignment vs the current raw-score argmax (15 Dec 2026). Recipe scores are computed for
every player of the group (no gate), ranked among the group's regulars (mid-rank percentile, league season); gates
only decide eligibility (Advanced WB: final-third z > 1; Overlapping CB: outer CB of a back three; CM group: CM slots
CM roles, AM slots Attacking Midfielder / Outlet AM). Role = eligible specialist with the highest percentile if it
reaches T, else the standard role (a standard role with a recipe competes on its own percentile, floor T).
Run from the repo root after pct_cache.py."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from fmptool.rating import roles
CFG = roles.CFG['groups']
WINGER = {'none': None, 'W1 wide+cross+take-on': ['s_wide', 'z_cross', 'z_take_on'], 'W2 wide+cross': ['s_wide', 'z_cross'],
          'W3 wide F3+cross+take-on': ['s_wide_f3', 'z_cross', 'z_take_on']}
def recipes(g, winger=None):
    c = CFG[g]; R = {k: v['mean'] for k, v in c['roles'].items()}
    if c.get('am_split'):
        R.update(dict(c['am_split'].values()))
    std = c.get('standard_recipe') or (winger if g == 'WIDE' else None)
    return R, std
def pct_rank(ref, v):
    p = np.sort(ref[~np.isnan(ref)]); return (np.searchsorted(p, v, 'left') + np.searchsorted(p, v, 'right')) / 2 / len(p) * 100
def assign(x, g, T, winger=None):
    c = CFG[g]; R, stdr = recipes(g, winger); std = c['standard']
    reg = x.regular.values
    P = {}
    for role, parts in R.items():
        raw = roles._recipe(x, parts).values.astype(float)
        P[role] = pct_rank(raw[reg], raw)
    elig = pd.DataFrame(True, index=x.index, columns=list(R))
    for role, spec in c['roles'].items():
        if spec.get('gate'):
            elig[role] &= (x[spec['gate'][0]] > spec['gate'][1]).values
        if spec.get('only_outer3'):
            elig[role] &= (x.outer3_share >= 0.5).values
    if c.get('am_split'):
        am = (x.role_group == 'AM').values; amr = [v[0] for v in c['am_split'].values()]
        for role in R:
            elig[role] &= am if role in amr else ~am
    S = pd.DataFrame({r: np.where(elig[r], P[r], -1) for r in R}, index=x.index)
    if stdr:
        raw = roles._recipe(x, stdr).values.astype(float); S[std] = np.fmax(T, pct_rank(raw[reg], raw))
    else:
        S[std] = T
    if c.get('am_split'):
        S[std] = np.where((x.role_group == 'AM').values, -1, S[std])   # AM slots: no standard role (as now)
    return S.idxmax(axis=1)
def kappa(a, b):
    a, b = np.asarray(a, str), np.asarray(b, str); po = (a == b).mean()
    pe = sum((a == k).mean() * (b == k).mean() for k in set(a) | set(b)); return (po - pe) / (1 - pe)
def stab(x, col):
    y = x[x.regular].copy(); y['s0'] = y.season.str[:4].astype(int)
    n = y.merge(y.assign(s0=y.s0 - 1)[['player_id', 's0', col]], on=['player_id', 's0'], suffixes=('', '_n'))
    return (n[col] == n[col + '_n']).mean() * 100, kappa(n[col], n[col + '_n'])
if __name__ == '__main__':
    f = pd.concat([pd.read_csv(p) for p in glob.glob('outputs/rating/roles/pct_assign/z_*.csv.gz')], ignore_index=True)
    print('group  variant                      same  kappa  changed  shares (regulars)')
    for g in ['CB', 'FB', 'DM', 'CM', 'WIDE', 'ST']:
        x = f[f.grp == g].copy()
        s, k = stab(x, 'role'); print(f'{g:5s}  {"current":28s} {s:4.0f}% {k:5.2f}     -    ', x[x.regular].role.value_counts(normalize=True).round(2).to_dict())
        for T in [60, 69, 75]:
            for wn, w in (WINGER.items() if g == 'WIDE' else [('', None)]):
                parts = [assign(xx, g, T, w) for _, xx in x.groupby(['league', 'season'])]
                x['new'] = pd.concat(parts).reindex(x.index)
                s, k = stab(x, 'new'); ch = (x[x.regular].new != x[x.regular].role).mean() * 100
                print(f'{g:5s}  {"pct T=" + str(T) + " " + wn:28s} {s:4.0f}% {k:5.2f}  {ch:5.0f}%   ', x[x.regular].new.value_counts(normalize=True).round(2).to_dict())


def assign_hybrid(x, g, winger=None, tau=0.5):
    """Hybrid (15 Dec 2026): a specialist role is eligible when its raw recipe score >= tau (gates as now); among
    eligible roles the highest percentile wins; none eligible -> standard role. A standard role with a recipe (DM,
    WIDE Winger) is eligible like a specialist. AM slots: Attacking Midfielder vs Outlet AM by percentile (no
    threshold, as now). Returns role, raw scores and percentiles."""
    c = CFG[g]; R, stdr = recipes(g, winger); std = c['standard']; reg = x.regular.values
    if stdr:
        R = dict(R, **{std: stdr})
    raw = pd.DataFrame({r: roles._recipe(x, p).values.astype(float) for r, p in R.items()}, index=x.index)
    P = pd.DataFrame({r: pct_rank(raw[r].values[reg], raw[r].values) for r in R}, index=x.index)
    elig = raw >= tau
    for role, spec in c['roles'].items():
        if spec.get('gate'):
            elig[role] &= (x[spec['gate'][0]] > spec['gate'][1]).values
        if spec.get('only_outer3'):
            elig[role] &= (x.outer3_share >= 0.5).values
    role = pd.Series(std, index=x.index)
    if c.get('am_split'):
        am = (x.role_group == 'AM').values; amr = [v[0] for v in c['am_split'].values()]
        for r in R:
            elig[r] &= ~am if r not in amr else am
            if r in amr:
                elig[r] = am                                # AM slots always get one of the two
    S = P.where(elig, -1.0)
    best = S.idxmax(axis=1); ok = S.max(axis=1) >= 0
    role[ok] = best[ok]
    return role, raw, P


if __name__ == '__main__' and '--hybrid' in sys.argv:
    print('\nHYBRID (raw >= 0.5 eligible, highest percentile wins)')
    for g in ['CB', 'FB', 'DM', 'CM', 'WIDE', 'ST']:
        x = f[f.grp == g].copy()
        for wn, w in ([('none', None), ('W1', WINGER['W1 wide+cross+take-on'])] if g == 'WIDE' else [('', None)]):
            x['hyb'] = pd.concat([assign_hybrid(xx, g, w)[0] for _, xx in x.groupby(['league', 'season'])]).reindex(x.index)
            s, k = stab(x, 'hyb'); ch = (x[x.regular].hyb != x[x.regular].role).mean() * 100
            print(f'{g:5s} hybrid {wn:5s} {s:4.0f}% {k:5.2f}  changed {ch:4.0f}%  ', x[x.regular].hyb.value_counts(normalize=True).round(2).to_dict())
