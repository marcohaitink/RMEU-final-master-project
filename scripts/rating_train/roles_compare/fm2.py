"""FM-style roles, revised 12 Dec 2026 after Marco's review:
CB: Centre-Back / Ball-Playing / Advanced / Overlapping (Wide CB dropped: small, blurred with Ball-Playing);
FB: Full-Back / Holding / Inside / Wing-Back / Advanced WB; nearest other role; crossing vs carrying tag for WB / AWB;
out of possession Stopping / Balanced / Covering (middle band)."""
from common import *
TAU = 0.5
OOP_BAND = 0.35
def fm_roles(d, pool_min=900):
    d = d.copy()
    reg = (d.minutes >= pool_min) & (d.role_share >= 0.6)
    rcols = ['n_touch', 'n_prog_pass', 'n_long', 'n_prog_carry', 'n_box_entry', 'n_cross', 'n_take_on']
    rel = pd.DataFrame(team_rel(d, rcols), columns=[c[2:] for c in rcols], index=d.index)
    sh = pd.DataFrame({
        'wide_adv': d.n_touch_wide_adv / d.n_touch, 'central_mid': d.n_touch_central_mid / d.n_touch,
        'final3': d.n_touch_final3 / d.n_touch, 'opp_half': d.n_touch_opp_half / d.n_touch,
        'central_all': gridsum(d, 't_', range(12), [0, 1]) / d.n_touch,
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
            sc = pd.DataFrame({'Ball-Playing CB': (z['prog_pass'] + z['long']) / 2,
                               'Advanced CB': (z['s_central_mid'] + z['prog_carry']) / 2,
                               'Overlapping CB': np.where(outer, (z['s_wide_adv'] + z['box_entry'] + z['cross']) / 3, np.nan)}, index=x.index)
            std = 'Centre-Back'
        else:
            sc = pd.DataFrame({'Inside FB': (z['s_central_all'] + z['s_central_mid']) / 2,
                               'Advanced WB': np.where(z['s_final3'] > 1.0, (z['s_final3'] + z['box_entry']) / 2, np.nan),
                               'Wing-Back': (z['s_final3'] + z['cross'] + z['take_on']) / 3,
                               'Holding FB': -(z['s_opp_half'] + z['box_entry'] + z['take_on']) / 3}, index=x.index)
            std = 'Full-Back'
            # crossing vs carrying (wing roles): crosses vs carries + take-ons, team-relative, z within FBs
            x['style'] = z['cross'] - (z['prog_carry'] + z['take_on']) / 2
        sc[std] = TAU                                   # the standard role is chosen when no specialist clears TAU
        order = np.argsort(-sc.fillna(-99).values, axis=1)
        names = np.array(sc.columns)
        x['fm_role'] = names[order[:, 0]]; x['fm_near'] = names[order[:, 1]]
        x['fm_margin'] = np.take_along_axis(sc.fillna(-99).values, order[:, :1], 1)[:, 0] - np.take_along_axis(sc.fillna(-99).values, order[:, 1:2], 1)[:, 0]
        for c in sc: x['fm_' + c] = sc[c]
        if g == 'FB':
            x['fm_tag'] = np.where(x.fm_role.isin(['Wing-Back', 'Advanced WB']), np.where(x['style'] > 0, 'Crossing', 'Carrying'), '')
        else:
            x['fm_tag'] = ''
        oop = (z['s_def_height'] + z['s_aggr']) / 2
        x['fm_oop_score'] = oop
        x['fm_oop'] = np.where(oop >= OOP_BAND, 'Stopping', np.where(oop <= -OOP_BAND, 'Covering', 'Balanced'))
        x['regular'] = r
        out.append(x)
    return pd.concat(out)
if __name__ == '__main__':
    from sklearn.metrics import cohen_kappa_score
    f = fm_roles(load(False)); f.to_pickle('fm2.pkl')
    ref = f[f.regular & (f.season != '2026-2027')]
    for g in ['CB', 'FB']:
        x = ref[ref.role_group == g].copy(); x['role_tag'] = x.fm_role + ' ' + x.fm_tag
        n = nxt(x, ['fm_role', 'fm_oop', 'role_tag', 'style'] if g == 'FB' else ['fm_role', 'fm_oop', 'role_tag'])
        print(f'\n{g}: shares', x.fm_role.value_counts(normalize=True).round(2).to_dict(), '| oop', x.fm_oop.value_counts(normalize=True).round(2).to_dict())
        for c in ['fm_role', 'role_tag', 'fm_oop']:
            print(f'   {c:9s} same {100*(n[c]==n[c+"_n"]).mean():.0f}%  kappa {cohen_kappa_score(n[c], n[c+"_n"]):.2f}')
        if g == 'FB':
            print('   style score y2y', round(n['style'].corr(n['style_n']), 2), '| tag shares within WB/AWB', x[x.fm_tag != ''].fm_tag.value_counts(normalize=True).round(2).to_dict())
    i = f[(f.team == 'Internazionale') & f.season.isin(['2025-2026', '2026-2027']) & (f.minutes >= 300)]
    print(i[['season', 'player', 'fm_role', 'fm_tag', 'fm_near', 'fm_margin', 'fm_oop']].sort_values(['player', 'season']).round(2).to_string(index=False))
