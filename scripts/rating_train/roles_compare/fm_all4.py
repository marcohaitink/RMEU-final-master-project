"""FM-style roles (Football Manager 26) for the remaining groups: GK, DM, CM, central AM, wide attackers (W + wide AMs),
ST. In-possession role = specialist with the highest z-composite above TAU, else the standard role; nearest role;
out-of-possession band. Features: team-relative activity (log ratio to team average per 90) and location shares,
z within the group in the league season (regulars >= 900 min, >= 60% in the group)."""
from common import *
TAU, BAND = 0.5, 0.35
REL = ['n_touch', 'n_pass', 'n_prog_pass', 'n_long', 'n_cross', 'n_key', 'n_box_entry', 'n_prog_carry', 'n_take_on', 'n_shot',
       'n_tackle', 'n_interception', 'n_recovery', 'n_aerial', 'n_clear']
ROLES = {
 'DM':  ('Defensive Midfielder', {'Deep-Lying Playmaker': ['z_prog_pass', 'z_long', 'z_pass'],
                                  'Half-Back': ['s_deep_central', 's_deep']}),
 'CM':  ('Central Midfielder', {'Box-to-Box Midfielder': ['s_box', 'z_prog_carry', 'z_take_on', 'z_recovery'],
                                'Channel Midfielder': ['s_halfspace_f3', 'z_cross', 'z_key'],
                                'Midfield Playmaker': ['z_pass', 'z_prog_pass', 's_central_mid'],
                                'Attacking Midfielder': ['z_key', 'z_pass', 'z_prog_pass', 'z_entropy'],
                                'Outlet AM': ['s_final3', 'z_shot', '-z_touch', 's_halfspace_f3', 'z_prog_carry']}),
 'WIDE': ('Winger', {'Inside Forward': ['z_shot', 's_box'],
                     'Wide Playmaker': ['z_key', 'z_pass', 's_halfspace_f3'],
                     'Wide Outlet': ['s_wide', 's_final3', '-z_touch'],
                     'Wide Midfielder': ['-s_final3', '-z_shot', '-z_take_on', 'z_recovery']}),
 'ST':  ('Centre Forward', {'Target Forward': ['z_aerial', '-s_wide'],
                            'Poacher': ['s_box', '-z_touch'],
                            'Deep-Lying Forward': ['-s_final3', 'z_pass', 'z_key'],
                            'Channel Forward': ['s_wide_f3', 'z_prog_carry', 'z_cross']}),
}
OOP = {   # out of possession: (label if high, label if low) on a composite
 'DM': ('Pressing', 'Screening'), 'CM': ('Pressing', 'Screening'),
 'WIDE': ('Tracking', 'Stays high'), 'ST': ('Tracking', 'Stays high')}
def build(d):
    d = d.copy()
    d['n_aerial'] = d.n_aerial_won + d.n_aerial_lost; d['n_clear'] = d.n_clear_head + d.n_clear_foot
    side = d.left_share + d.right_share
    d['grp'] = np.select([d.role_group == 'AM' & (side >= 0.5) if False else (d.role_group == 'AM') & (side >= 0.5),
                          d.role_group == 'AM', d.role_group == 'W'], ['WIDE', 'CM', 'WIDE'], d.role_group)
    reg = (d.minutes >= 900) & (d.role_share >= 0.6)
    rel = pd.DataFrame(team_rel(d, REL), columns=['z_' + c[2:] for c in REL], index=d.index)
    t = d[[c for c in d if c.startswith('t_')]].values.astype(float); tp = t / np.maximum(t.sum(1, keepdims=True), 1)
    ent = -(np.where(tp > 0, tp * np.log(tp), 0)).sum(1)
    n = d.n_touch
    sh = pd.DataFrame({
        's_final3': d.n_touch_final3 / n, 's_box': gridsum(d, 't_', [10, 11], [0, 1]) / n,
        's_wide': gridsum(d, 't_', range(12), [3]) / n, 's_wide_f3': gridsum(d, 't_', range(8, 12), [2, 3]) / n,
        's_halfspace_f3': gridsum(d, 't_', range(8, 12), [1, 2]) / n, 's_deep': gridsum(d, 't_', range(4), range(4)) / n,
        's_deep_central': gridsum(d, 't_', range(4), [0, 1]) / n, 's_central_mid': d.n_touch_central_mid / n,
        'z_entropy': ent,
        'def_height': d.def_x_sum / d.n_def_step.where(d.n_def_step > 0),
        'def_vol': np.log((d.n_tackle + d.n_interception + d.n_recovery + d.n_foul) / d.minutes * 90 + EPS)}, index=d.index)
    F = pd.concat([rel, sh], axis=1)
    out = []
    for g, (std, roles) in ROLES.items():
        m = d.grp == g; x = d[m].copy(); r = reg[m]
        z = F[m].groupby([x.league, x.season]).transform(lambda v: (v - v[r.loc[v.index]].mean()) / v[r.loc[v.index]].std())
        sc = pd.DataFrame(index=x.index)
        for role, parts in roles.items():
            sc[role] = sum((-z[p[1:]] if p.startswith('-') else z[p]) for p in parts) / len(parts)
        sc[std] = TAU
        if g == 'CM':        # shared pool; AM slots: Attacking Midfielder vs Outlet AM (closer profile), CM slots: CM roles
            am = (x.role_group == 'AM').values
            cre, outl = sc['Attacking Midfielder'].copy(), sc['Outlet AM'].copy()
            for c in sc:
                if c in ('Attacking Midfielder', 'Outlet AM'): sc[c] = np.nan
                else: sc[c] = np.where(am, np.nan, sc[c])
            dlt = pd.Series(outl - cre, index=x.index)          # outlet vs creator, standardised among AM-slot regulars
            ref_am = dlt[am & r.values]
            dz = ((dlt - ref_am.groupby([x.league, x.season]).transform('mean').reindex(x.index).fillna(ref_am.mean()))
                  / ref_am.std()).values
            sc['Outlet AM'] = np.where(am, np.where(dz > 0, 1.0 + dz, np.nan), np.nan)
            sc['Attacking Midfielder'] = np.where(am, np.where(dz > 0, 1.0, 1.0 - dz), np.nan)
            sc['Central Midfielder'] = np.where(~am, TAU, np.nan)
        v = sc.fillna(-99).values; o = np.argsort(-v, 1); nm = np.array(sc.columns)
        x['role'] = nm[o[:, 0]]; x['near'] = nm[o[:, 1]]
        x['margin'] = np.take_along_axis(v, o[:, :1], 1)[:, 0] - np.take_along_axis(v, o[:, 1:2], 1)[:, 0]
        hi, lo = OOP[g]
        oop = (z['def_height'] + z['def_vol']) / 2 if g in ('WIDE', 'ST') else (z['def_height'] - z['z_interception']) / 2 + 0 * z['def_vol']
        x['oop_score'] = oop
        x['oop'] = np.where(oop >= BAND, hi, np.where(oop <= -BAND, lo, 'Balanced'))
        for c in sc: x['sc_' + c] = sc[c]
        x['regular'] = r
        out.append(x)
    return pd.concat(out)
def build_gk(gk):
    """Keepers, two roles (Marco, 12 Dec): Sweeper Keeper vs Traditional by build-up involvement:
    open-play passes per 90, short goal-kick share, minus long-ball share (z within league season, regulars)."""
    x = gk.copy()
    x['long_share'] = x.gk_long / x.gk_pass.where(x.gk_pass > 0)
    x['open90'] = x.gk_open_pass / x.minutes * 90
    x['short_gk'] = x.gk_goalkick_short / x.gk_goalkick.where(x.gk_goalkick > 0)
    r = x.minutes >= 900
    z = x[['long_share', 'open90', 'short_gk']].groupby([x.league, x.season]).transform(
        lambda v: (v - v[r.loc[v.index]].mean()) / v[r.loc[v.index]].std())
    x['buildup'] = (z.open90 + z.short_gk - z.long_share) / 3
    x['role'] = np.where(x.buildup >= 0, 'Sweeper Keeper', 'Traditional Keeper')
    x['near'] = np.where(x.role == 'Sweeper Keeper', 'Traditional Keeper', 'Sweeper Keeper')
    x['margin'] = x.buildup.abs()
    x['oop'] = ''; x['oop_score'] = np.nan
    x['grp'] = 'GK'; x['regular'] = r
    return x
if __name__ == '__main__':
    from sklearn.metrics import cohen_kappa_score
    a = build(load(False))
    gk = build_gk(pd.concat([pd.read_csv(f) for f in glob.glob('gk_features/*.csv')], ignore_index=True))
    allr = pd.concat([a, gk], ignore_index=True); allr.to_pickle('fm_all4.pkl')
    ref = allr[allr.regular & (allr.season != '2026-2027')]
    print('group  n     same-role  kappa  team-lift  oop-same  oop-kappa   role shares')
    import importlib; from fm2 import *  # noqa
    def lift(x, col):
        same, rnd = [], []
        for _, g in x.groupby(['league', 'season']):
            p = g[col].value_counts(normalize=True); rnd.append((p ** 2).sum())
            for _, t in g.groupby('team_id'):
                v = t[col].values; k = len(v)
                if k > 1: same.append(sum(v[i] == v[j] for i in range(k) for j in range(i + 1, k)) / (k * (k - 1) / 2))
        return np.mean(same) / np.mean(rnd) if same else np.nan
    for g in ['GK', 'DM', 'CM', 'WIDE', 'ST']:
        x = ref[ref.grp == g]; nn = nxt(x, ['role', 'oop'])
        print(f'{g:5s} {len(x):5d}  {100*(nn.role==nn.role_n).mean():6.0f}%  {cohen_kappa_score(nn.role, nn.role_n):5.2f}  {lift(x, "role"):6.2f}   '
              f'{100*(nn.oop==nn.oop_n).mean():5.0f}%  {cohen_kappa_score(nn.oop, nn.oop_n):5.2f}    {x.role.value_counts(normalize=True).round(2).to_dict()}')
    for g in ['GK', 'DM', 'CM', 'WIDE', 'ST']:
        x = ref[(ref.grp == g) & (ref.season == '2025-2026') & ref.league.isin(['serie-a', 'premier-league', 'la-liga', 'bundesliga'])]
        print(f'\n== {g}')
        for role, gg in x.groupby('role'):
            print(f'   {role:22s}', ', '.join(gg.sort_values('minutes', ascending=False).player.head(9)))
        print('   out of possession:', x.oop.value_counts(normalize=True).round(2).to_dict())
    i = allr[(allr.team == 'Internazionale') & (allr.season == '2025-2026') & (allr.minutes >= 600) & allr.grp.isin(['GK', 'DM', 'CM', 'WIDE', 'ST'])]
    print('\nInter 2025/26:'); print(i[['player', 'grp', 'minutes', 'role', 'near', 'margin', 'oop']].sort_values('grp').round(2).to_string(index=False))
