"""Fit P(scores) and P(concedes) on 2021/22-2024/25 clean matches; validate on 2025/26. Saves models + report."""
import glob, json, os, pickle, time
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

FEAT = '/home/claude/rating/feat'; MOD = '/home/claude/rating/models'
TRAIN = ['2021-2022', '2022-2023', '2023-2024', '2024-2025']; VALID = '2025-2026'
NEG_FRAC = 0.20; SEED = 7
rng = np.random.default_rng(SEED)


def load(seasons, label, sample):
    Xs, ys, ws, meta = [], [], [], []
    for f in sorted(glob.glob(f'{FEAT}/*.npz')):
        lg, s = os.path.basename(f)[:-4].split('__')
        if s not in seasons:
            continue
        d = np.load(f, allow_pickle=True)
        keep = d['ok'].copy() if sample else np.ones(len(d['ok']), bool)
        y = d[label]; w = np.ones(len(y), np.float32)
        if sample:
            neg_keep = rng.random(len(y)) < NEG_FRAC
            keep &= y | neg_keep; w[~y] = 1 / NEG_FRAC
        Xs.append(d['X'][keep]); ys.append(y[keep]); ws.append(w[keep])
        meta.append(pd.DataFrame({'league': lg, 'ok': d['ok'][keep], 'type': d['type'][keep]}))
        cols = list(d['cols'])
    X = np.concatenate(Xs); cat = [c.endswith('_cat') for c in cols]
    X[:, cat] = np.where(X[:, cat] < 0, np.nan, X[:, cat])     # -1 (no previous action) -> missing
    return X, np.concatenate(ys), np.concatenate(ws), pd.concat(meta, ignore_index=True), cols, cat


def report(y, p, base):
    return dict(n=int(len(y)), rate=float(y.mean()), brier=float(brier_score_loss(y, p)),
                brier_base=float(brier_score_loss(y, np.full(len(y), base))),
                logloss=float(log_loss(y, p.clip(1e-6, 1 - 1e-6))), auc=float(roc_auc_score(y, p)))


out = {}
for label in ['scores', 'concedes']:
    t0 = time.time()
    X, y, w, _, cols, cat = load(TRAIN, label, sample=True)
    print(label, 'train rows', len(y), 'positives', int(y.sum()), flush=True)
    m = HistGradientBoostingClassifier(learning_rate=0.08, max_iter=600, max_leaf_nodes=63, min_samples_leaf=200,
                                       l2_regularization=1.0, categorical_features=np.array(cat), early_stopping=True,
                                       validation_fraction=0.1, n_iter_no_change=25, random_state=SEED)
    m.fit(X, y, sample_weight=w)
    print(label, 'fitted', m.n_iter_, 'iterations', round(time.time() - t0), 's', flush=True)
    base = float(np.average(y, weights=w))
    del X, y, w
    Xv, yv, _, mv, _, _ = load([VALID], label, sample=False)
    pv = m.predict_proba(Xv)[:, 1]
    r = {'all': report(yv, pv, base), 'clean': report(yv[mv.ok.values], pv[mv.ok.values], base)}
    r['by_league'] = {lg: report(yv[mv.league.values == lg], pv[mv.league.values == lg], base)
                      for lg in sorted(mv.league.unique())}
    dec = pd.qcut(pv, 10, labels=False, duplicates='drop')
    r['calibration'] = pd.DataFrame({'pred': pv, 'obs': yv, 'dec': dec}).groupby('dec').mean().round(5).to_dict('list')
    top = pv >= np.quantile(pv, 0.99)
    r['top1pct'] = dict(pred=float(pv[top].mean()), obs=float(yv[top].mean()))
    out[label] = r
    pickle.dump(dict(model=m, cols=cols, cat=cat, base=base), open(f'{MOD}/{label}.pkl', 'wb'))
    print(label, json.dumps({k: r[k] for k in ['all', 'clean', 'top1pct']}), flush=True)
json.dump(out, open(f'{MOD}/validation.json', 'w'), indent=1)
