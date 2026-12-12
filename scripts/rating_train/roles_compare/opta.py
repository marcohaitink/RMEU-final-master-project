"""Opta-style roles (after Stats Perform Role Discovery): spatial profiles (NMF of touch, pass-end and defensive grids),
value (VAEP by family per 90, the Possession Value analogue), pass completion and involvement -> Gaussian mixture
over all outfielders (>= 900 min). Movement chains / Chain2Vec are left out."""
from common import *
from sklearn.decomposition import NMF
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler
import pickle, sys
d = load(False)
reg = (d.minutes >= 900)
fit = reg & (d.season != '2026-2027')
def shares(prefix):
    c = [x for x in d if x.startswith(prefix)]
    m = d[c].values.astype(float); return m / np.maximum(m.sum(1, keepdims=True), 1), c
blocks, models = [], {}
for prefix, k in [('t_', 8), ('pe_', 5), ('d_', 5)]:
    m, c = shares(prefix)
    nmf = NMF(k, init='nndsvda', max_iter=600, random_state=0).fit(m[fit.values])
    w = nmf.transform(m); w = w / np.maximum(w.sum(1, keepdims=True), 1e-9)
    blocks.append(pd.DataFrame(w, columns=[f'{prefix}nmf{i}' for i in range(k)], index=d.index)); models[prefix] = (nmf, c)
rate_cols = ['n_touch', 'n_pass', 'n_prog_pass', 'n_long', 'n_cross', 'n_key', 'n_box_entry', 'n_prog_carry', 'n_take_on',
             'n_shot', 'n_tackle', 'n_interception', 'n_recovery', 'n_block', 'n_clear_head', 'n_clear_foot', 'n_aerial_won']
rel = pd.DataFrame(team_rel(d, rate_cols), columns=['rel_' + c[2:] for c in rate_cols], index=d.index)
val = per90(d, ['v_pass', 'v_carry', 'v_shot', 'v_def']).add_prefix('p90_')
oth = pd.DataFrame({'pass_pct': d.n_pass_ok / d.n_pass.where(d.n_pass > 0), 'xg90': d.xg / d.minutes * 90,
                    'pass_len': d.pass_len / d.n_pass.where(d.n_pass > 0), 'back_share': d.n_back / d.n_pass.where(d.n_pass > 0)}, index=d.index)
X = pd.concat(blocks + [rel, val, oth], axis=1).fillna(0)
W = {c: (2.0 if c.startswith(('t_', 'pe_', 'd_')) else 1.0) for c in X}     # spatial profile weighted up, as in Role Discovery's first stage
sc = StandardScaler().fit(X[fit])
Z = sc.transform(X) * np.array([W[c] for c in X])
if len(sys.argv) > 1 and sys.argv[1] == 'bic':
    for k in [10, 12, 14, 16, 18, 20, 22, 24]:
        g = GaussianMixture(k, covariance_type='diag', random_state=0, n_init=2).fit(Z[fit.values])
        print(k, round(g.bic(Z[fit.values])))
    sys.exit()
K = int(sys.argv[1]) if len(sys.argv) > 1 else 18
g = GaussianMixture(K, covariance_type='diag', random_state=0, n_init=3).fit(Z[fit.values])
P = g.predict_proba(Z)
d['op_cluster'] = P.argmax(1); d['op_prob'] = P.max(1)
for i in range(K): d[f'op_p{i}'] = P[:, i]
d = pd.concat([d, X.add_prefix('X_')], axis=1)
d['regular'] = reg
d.to_pickle('opta.pkl'); pickle.dump((models, sc, g, list(X.columns)), open('opta_model.pkl', 'wb'))
# describe clusters: group mix, distinctive features, examples
ref = d[fit]
Xz = pd.DataFrame(sc.transform(X[fit]), columns=X.columns, index=ref.index)
for c in range(K):
    m = ref.op_cluster == c
    mix = ref[m].role_group.value_counts(normalize=True).head(3).round(2).to_dict()
    top = Xz[m].mean().sort_values()
    s = ref[m & (ref.season == '2025-2026') & ref.league.isin(['serie-a', 'premier-league', 'la-liga', 'bundesliga'])].sort_values('minutes', ascending=False)
    print(f'\n[{c}] n={m.sum()} {mix} | + {", ".join(top.index[-5:][::-1])} | - {", ".join(top.index[:3])}')
    print('    ', ', '.join(s.player.head(9)))
