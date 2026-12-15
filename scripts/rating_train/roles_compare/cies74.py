"""CIES Monthly Report 74 rebuild (role-based technical profiles) on our Opta data, compared with the FM-style roles.
11 variables (MR72/74): aerial won def, interceptions, pick-ups (recoveries), ground challenges won (tackles),
successful tackles | passes | aerial won att, crosses, successful take-ons, key passes, shots.
Team-relative: log ratio to the team average per 90 (outfield regulars), z among all outfield regulars of the league
season (position-free, as CIES). 8 areas; profile = the two areas furthest above teammates, mapped to the 15 MR74
profiles. Run from outputs/rating/roles (features/, cies/): python ../../../scripts/rating_train/roles_compare/cies74.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
import fm2, fm_all4
AREAS = {'ground': ['n_tackle', 'tackle_won_n'], 'air': ['aer_won_def'], 'filter': ['n_interception', 'n_recovery'],
         'play': ['n_pass'], 'infil': ['takeon_won_n', 'n_cross'], 'create': ['n_key'], 'shoot': ['n_shot'],
         'target': ['aer_won_att']}
DEF = {'ground', 'air', 'filter'}
def profile(a, b):
    s = {a, b}
    P = {frozenset({'ground', 'air'}): 'Ground-to-air blocker', frozenset({'air', 'play'}): 'Air blocker playmaker',
         frozenset({'air', 'filter'}): 'Air blocker filter man', frozenset({'ground', 'filter'}): 'Ground blocker filter man',
         frozenset({'ground', 'play'}): 'Ground blocker playmaker', frozenset({'filter', 'play'}): 'Filter man playmaker',
         frozenset({'play', 'infil'}): 'Playmaker infiltrator', frozenset({'play', 'create'}): 'Playmaker creator',
         frozenset({'infil', 'create'}): 'Infiltrator creator', frozenset({'shoot', 'infil'}): 'Shooter infiltrator',
         frozenset({'shoot', 'create'}): 'Shooter creator', frozenset({'target', 'shoot'}): 'Target man shooter'}
    if frozenset(s) in P: return P[frozenset(s)]
    if 'target' in s: return 'Ground-to-air blocker' if a == 'air' else 'Allrounder target man'   # target + air def
    if 'infil' in s and s & DEF: return 'Defensive infiltrator'
    if 'shoot' in s and s & DEF: return 'Defensive shooter'
    if 'create' in s and s & DEF: return 'Playmaker creator'        # unmapped in MR74: closest
    if s == {'shoot', 'play'}: return 'Shooter creator'             # unmapped in MR74: closest
    return '?'
def kappa(a, b):
    a, b = pd.Series(a).astype(str).values, pd.Series(b).astype(str).values
    po = (a == b).mean(); c = set(a) | set(b)
    pe = sum((a == k).mean() * (b == k).mean() for k in c)
    return (po - pe) / (1 - pe)
def lift(x, col):
    same, rnd = [], []
    for _, g in x.groupby(['league', 'season']):
        p = g[col].value_counts(normalize=True); rnd.append((p ** 2).sum())
        for _, t in g.groupby('team_id'):
            v = t[col].values; k = len(v)
            if k > 1: same.append(sum(v[i] == v[j] for i in range(k) for j in range(i + 1, k)) / (k * (k - 1) / 2))
    return np.mean(same) / np.mean(rnd)
def build():
    d = load(False)
    ex = pd.concat([pd.read_csv(f) for f in glob.glob('cies/extra_*.csv')], ignore_index=True)
    d = d.merge(ex.drop(columns='aer_won_all'), on=['league', 'season', 'player_id', 'team_id'], how='left')
    V = sorted({v for vs in AREAS.values() for v in vs}); d[V] = d[V].fillna(0)
    rel = pd.DataFrame(team_rel(d, V), columns=V, index=d.index)
    reg_all = d.minutes >= 900
    z = pd.DataFrame({v: zgroup(d, rel[v], reg_all) for v in V})
    A = pd.DataFrame({k: z[vs].mean(axis=1) for k, vs in AREAS.items()})
    o = np.argsort(-A.values, 1); nm = np.array(A.columns); s = np.sort(-A.values, 1) * -1
    d['a1'], d['a2'] = nm[o[:, 0]], nm[o[:, 1]]
    d['gap23'] = s[:, 1] - s[:, 2]; d['gap12'] = s[:, 0] - s[:, 1]
    d['cies'] = [profile(a, b) for a, b in zip(d.a1, d.a2)]
    for k in A: d['A_' + k] = A[k]
    # FM labels (group regulars) on the same rows
    f1 = fm2.fm_roles(d)[['player_id', 'team_id', 'season', 'role_group', 'fm_role', 'regular']].rename(columns={'role_group': 'grp', 'fm_role': 'fm'})
    f2 = fm_all4.build(d)[['player_id', 'team_id', 'season', 'grp', 'role', 'regular']].rename(columns={'role': 'fm'})
    fm = pd.concat([f1, f2[f2.grp.isin(['DM', 'CM', 'WIDE', 'ST'])]])
    return d.merge(fm, on=['player_id', 'team_id', 'season'], how='left')
if __name__ == '__main__':
    d = build(); d.to_pickle('cies/cies74.pkl')
    ref = d[d.regular.eq(True) & (d.season != '2026-2027')].copy()
    allreg = d[(d.minutes >= 900) & (d.season != '2026-2027')].copy()
    print('unmapped', (d.cies == '?').sum())
    n = nxt(allreg, ['cies', 'a1'])
    print(f'\nALL outfield regulars n={len(allreg)} pairs={len(n)} | CIES profile same {100*(n.cies==n.cies_n).mean():.0f}% kappa {kappa(n.cies, n.cies_n):.2f}'
          f' lift {lift(allreg, "cies"):.2f} | top area same {100*(n.a1==n.a1_n).mean():.0f}% kappa {kappa(n.a1, n.a1_n):.2f}')
    print('\ngroup   n   pairs | FM: k  same  kappa  lift | CIES: k  same  kappa  lift | CIES top area: same kappa')
    for g in ['CB', 'FB', 'DM', 'CM', 'WIDE', 'ST']:
        x = ref[ref.grp == g]; nn = nxt(x, ['fm', 'cies', 'a1'])
        print(f'{g:5s} {len(x):5d} {len(nn):5d} | {x.fm.nunique():2d} {100*(nn.fm==nn.fm_n).mean():4.0f}% {kappa(nn.fm, nn.fm_n):5.2f} {lift(x, "fm"):5.2f}'
              f' | {x.cies.nunique():2d} {100*(nn.cies==nn.cies_n).mean():4.0f}% {kappa(nn.cies, nn.cies_n):5.2f} {lift(x, "cies"):5.2f}'
              f' | {100*(nn.a1==nn.a1_n).mean():4.0f}% {kappa(nn.a1, nn.a1_n):5.2f}')
    x = ref[ref.grp.notna()]; nn = nxt(x, ['fm', 'cies'])
    print(f'pooled 6 groups: FM same {100*(nn.fm==nn.fm_n).mean():.0f}% (group+role: {100*((nn.fm==nn.fm_n)).mean():.0f}%) | CIES same {100*(nn.cies==nn.cies_n).mean():.0f}% kappa {kappa(nn.cies, nn.cies_n):.2f}')
    print('\nprofile shares (all outfield regulars):'); print((allreg.cies.value_counts(normalize=True) * 100).round(1).to_string())
    ct = pd.crosstab(ref.cies, ref.grp, normalize='columns').mul(100).round(0)
    print('\nCIES profile by FM group (% of group):'); print(ct[['CB', 'FB', 'DM', 'CM', 'WIDE', 'ST']].to_string())
    print('\nhow much of the profile is position: share of each profile in its single biggest group')
    ct2 = pd.crosstab(ref.cies, ref.grp); print((ct2.max(1) / ct2.sum(1) * 100).round(0).sort_values().to_string())
    nn = nxt(allreg, ['cies', 'gap23']); q = pd.qcut(nn.gap23, 4)
    print('\nCIES stability by gap between 2nd and 3rd area (quartiles):'); print(nn.groupby(q, observed=True).apply(lambda t: f'{100*(t.cies==t.cies_n).mean():.0f}%').to_string())
    print('median gap 2nd-3rd area (z):', round(allreg.gap23.median(), 2), '| median gap 1st-2nd:', round(allreg.gap12.median(), 2))
