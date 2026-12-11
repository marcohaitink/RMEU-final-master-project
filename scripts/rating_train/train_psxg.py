"""Fit post-shot xG (train 2021/22-2024/25, validate 2025/26), export a portable model, keeper reliability checks."""
import glob, json, os, pickle, sys
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
sys.path.insert(0, os.path.dirname(__file__))
import psxg, vaep

D = '/home/claude/rating/shots_data/shots'; MOD = '/home/claude/rating/models'
parts = []
for f in sorted(glob.glob(f'{D}/*/*/shots.csv.gz')):
    lg, s = f.split('/')[-3:-1]
    x = pd.read_csv(f); x['league'] = lg; x['season'] = s; parts.append(x)
S = pd.concat(parts, ignore_index=True)
S = S[S.xg_proxy.notna()].reset_index(drop=True)
X = psxg.features(S); y = S.goal.astype(bool).values
tr = S.season.isin(['2021-2022', '2022-2023', '2023-2024', '2024-2025']).values; va = (S.season == '2025-2026').values
print('shots on target: train', tr.sum(), 'valid', va.sum(), 'goal rate', round(y[tr].mean(), 3))

m = HistGradientBoostingClassifier(learning_rate=0.05, max_iter=800, max_leaf_nodes=15, min_samples_leaf=100,
                                   l2_regularization=1.0, early_stopping=True, validation_fraction=0.15,
                                   n_iter_no_change=40, random_state=7)
m.fit(X.values[tr], y[tr]); p = m.predict_proba(X.values[va])[:, 1]
# baselines: pre-shot xG proxy (rescaled to on-target shots by logistic), and placement-free GBM
lr = LogisticRegression().fit(np.c_[np.log(S.xg_proxy.values[tr] / (1 - S.xg_proxy.values[tr]).clip(1e-6))], y[tr])
pb = lr.predict_proba(np.c_[np.log(S.xg_proxy.values[va] / (1 - S.xg_proxy.values[va]).clip(1e-6))])[:, 1]
no_place = [c for c in X.columns if c not in ('gm_y_abs', 'gm_z', 'to_post', 'to_bar', 'corner', 'far_side')]
m2 = HistGradientBoostingClassifier(learning_rate=0.05, max_iter=800, max_leaf_nodes=15, min_samples_leaf=100,
                                    early_stopping=True, validation_fraction=0.15, n_iter_no_change=40, random_state=7)
m2.fit(X[no_place].values[tr], y[tr]); p2 = m2.predict_proba(X[no_place].values[va])[:, 1]


def rep(pp):
    return dict(brier=round(float(brier_score_loss(y[va], pp)), 4), logloss=round(float(log_loss(y[va], pp)), 4),
                auc=round(float(roc_auc_score(y[va], pp)), 3))


R = {'psxg': rep(p), 'pre_shot_xg_proxy': rep(pb), 'no_placement_gbm': rep(p2), 'n_iter': int(m.n_iter_),
     'rate_valid': float(y[va].mean())}
dec = pd.qcut(p, 10, labels=False, duplicates='drop')
R['calibration'] = pd.DataFrame({'pred': p, 'obs': y[va], 'd': dec}).groupby('d').mean().round(3).to_dict('list')
pen = S.penalty.values[va].astype(bool)
R['penalties'] = dict(pred=float(p[pen].mean()), obs=float(y[va][pen].mean()), n=int(pen.sum()))
print(json.dumps(R, indent=1))
pickle.dump(dict(model=m, cols=list(X.columns)), open(f'{MOD}/psxg.pkl', 'wb'))
ex = vaep.export_model(m, list(X.columns), [False] * X.shape[1])
np.savez_compressed(f'{MOD}/psxg.npz', **ex)
pp = vaep.predict_proba(dict(np.load(f'{MOD}/psxg.npz', allow_pickle=True)), X.values[va])
print('portable vs sklearn max diff', float(np.abs(pp - p).max()))
json.dump(R, open(f'{MOD}/psxg_validation.json', 'w'), indent=1)

# keeper shot-stopping on all seasons (in-sample for training seasons): goals prevented = PSxG - goals
S['psxg'] = vaep.predict_proba(dict(np.load(f'{MOD}/psxg.npz', allow_pickle=True)), X.values)
S['prevented'] = S.psxg - S.goal.astype(float)
S.to_csv('/home/claude/rating/shots_psxg.csv.gz', index=False, compression='gzip')
