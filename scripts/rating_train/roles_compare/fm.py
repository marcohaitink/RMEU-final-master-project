"""FM-style roles (Football Manager 26) for CB and FB: in-possession role by rule scores, out-of-possession tag."""
from common import *
TAU = 0.5            # a specialist role needs its score above this (z units), otherwise the standard role
def fm_roles(d, pool_min=900):
    d = d.copy()
    reg = (d.minutes >= pool_min) & (d.role_share >= 0.6)
    rel = pd.DataFrame(team_rel(d, ['n_touch', 'n_prog_pass', 'n_long', 'n_prog_carry', 'n_box_entry', 'n_cross', 'n_take_on']),
                       columns=['touch', 'prog_pass', 'long', 'prog_carry', 'box_entry', 'cross', 'take_on'], index=d.index)
    sh = pd.DataFrame({
        'wide_adv': d.n_touch_wide_adv / d.n_touch, 'central_mid': d.n_touch_central_mid / d.n_touch,
        'final3': d.n_touch_final3 / d.n_touch, 'opp_half': d.n_touch_opp_half / d.n_touch,
        'wide_deep': gridsum(d, 't_', range(6), [2, 3]) / d.n_touch,
        'central_all': gridsum(d, 't_', range(12), [0, 1]) / d.n_touch,
        'recycle': (d.n_back + d.n_side) / d.n_pass.where(d.n_pass > 0),
        'def_height': d.def_x_sum / d.n_def_step.where(d.n_def_step > 0),
        'aggr': (d.n_tackle + d.n_interception + d.n_foul) / (d.n_tackle + d.n_interception + d.n_foul + d.n_clear_head + d.n_clear_foot + d.n_block).replace(0, np.nan),
    }, index=d.index)
    out = []
    for g in ['CB', 'FB']:
        m = d.role_group == g
        x = d[m].copy(); r = reg[m]
        Z = lambda s: zgroup(x, s[m], r)
        z = {k: Z(rel[k]) for k in rel} | {'s_' + k: Z(sh[k]) for k in sh}
        if g == 'CB':
            outer = x.outer3_share >= 0.5
            sc = pd.DataFrame({
                'Ball-Playing CB': (z['prog_pass'] + z['long']) / 2,
                'Advanced CB': (z['s_central_mid'] + z['prog_carry']) / 2,
                'Overlapping CB': np.where(outer, (z['s_wide_adv'] + z['box_entry'] + z['cross']) / 3, np.nan),
                'Wide CB': np.where(outer, (z['s_wide_deep'] + z['s_recycle']) / 2, np.nan),
            }, index=x.index)
            std_role = 'Centre-Back'
        else:
            sc = pd.DataFrame({
                'Inside FB': (z['s_central_all'] + z['s_central_mid']) / 2,
                'Advanced WB': np.where(z['s_final3'] > 1.0, (z['s_final3'] + z['box_entry']) / 2, np.nan),
                'Wing-Back': (z['s_final3'] + z['cross'] + z['take_on']) / 3,
                'Holding FB': -(z['s_opp_half'] + z['box_entry'] + z['take_on']) / 3,
            }, index=x.index)
            std_role = 'Full-Back'
        top = sc.max(axis=1, skipna=True); best = sc.fillna(-99).idxmax(axis=1)
        x['fm_role'] = np.where(top > TAU, best, std_role)
        for c in sc: x['fm_' + c] = sc[c]
        oop = (z['s_def_height'] + z['s_aggr']) / 2
        x['fm_oop_score'] = oop
        x['fm_oop'] = np.where(oop >= 0, 'Stopping', 'Covering')
        x['regular'] = r
        out.append(x)
    return pd.concat(out)
if __name__ == '__main__':
    d = load(False)
    f = fm_roles(d)
    f.to_pickle('fm.pkl')
    ref = f[f.regular & (f.season != '2026-2027')]
    for g in ['CB', 'FB']:
        x = ref[ref.role_group == g]
        print(f'\n== {g} (n={len(x)})  role shares:', x.fm_role.value_counts(normalize=True).round(2).to_dict(), '| oop:', x.fm_oop.value_counts(normalize=True).round(2).to_dict())
        n = nxt(x, ['fm_role', 'fm_oop', 'fm_oop_score'] + [c for c in x if c.startswith('fm_') and c not in ('fm_role', 'fm_oop', 'fm_oop_score')])
        print('   same role next season', round((n.fm_role == n.fm_role_n).mean() * 100), '% | same oop', round((n.fm_oop == n.fm_oop_n).mean() * 100), '%')
        for c in [c for c in x if c.startswith('fm_') and c not in ('fm_role', 'fm_oop')]:
            print(f'   {c:22s} y2y {n[c].corr(n[c + "_n"]):.2f} | team {team_share(x.dropna(subset=[c]), c):.2f}')
        s = x[(x.season == '2025-2026') & x.league.isin(['serie-a', 'premier-league', 'la-liga', 'bundesliga'])]
        for role, gg in s.groupby('fm_role'):
            print(f'   {role:16s}', ', '.join(gg.sort_values('minutes', ascending=False).player.head(10)))
    inter = f[(f.team == 'Internazionale') & f.season.isin(['2024-2025', '2025-2026', '2026-2027']) & (f.minutes >= 300)]
    print('\nInter:'); print(inter[['season', 'player', 'role_group', 'minutes', 'fm_role', 'fm_oop']].sort_values(['player', 'season']).round(0).to_string(index=False))
