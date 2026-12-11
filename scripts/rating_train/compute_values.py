"""Predict P(scores)/P(concedes) for every action of every season and turn them into VAEP values.
Output: values/<league>/<season>/values.csv.gz (match_id, action_id, p_scores, p_concedes, offensive, defensive, vaep)."""
import glob, os, pickle, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import vaep

SRC = '/mnt/user-data/uploads/FMP/outputs/rating/actions'; FEAT = '/home/claude/rating/feat'
OUT = '/home/claude/rating/values'
M = {k: pickle.load(open(f'/home/claude/rating/models/{k}.pkl', 'rb')) for k in ['scores', 'concedes']}

# set-piece priors from training seasons (clean matches): penalty conversion, P(score in 10) at corners
pen, cor = [], []
for f in glob.glob(f'{FEAT}/*.npz'):
    if '2025-2026' in f or '2026-2027' in f:
        continue
    d = np.load(f, allow_pickle=True); t = d['type']; ok = d['ok']
    pen.append(d['scores'][(t == 'shot_penalty') & ok]); cor.append(d['scores'][np.isin(t, ['corner_short', 'corner_crossed']) & ok])
PEN, COR = float(np.concatenate(pen).mean()), float(np.concatenate(cor).mean())
print('priors: penalty', round(PEN, 4), 'corner', round(COR, 4), flush=True)

t0 = time.time()
for f in sorted(glob.glob(f'{SRC}/*/*/actions.csv.gz')):
    lg, s = f.split('/')[-3:-1]
    dst = f'{OUT}/{lg}/{s}/values.csv.gz'
    if os.path.exists(dst):
        continue
    a = pd.read_csv(f, low_memory=False).sort_values(['match_id', 'action_id'], kind='stable').reset_index(drop=True)
    d = np.load(f'{FEAT}/{lg}__{s}.npz', allow_pickle=True); X = d['X'].copy()
    assert len(X) == len(a) and (d['match_id'] == a.match_id.astype(str).values).all()
    cat = np.array(M['scores']['cat']); X[:, cat] = np.where(X[:, cat] < 0, np.nan, X[:, cat])
    ps = M['scores']['model'].predict_proba(X)[:, 1]; pc = M['concedes']['model'].predict_proba(X)[:, 1]
    v = vaep.values(a, ps, pc, penalty_prior=PEN, corner_prior=COR)
    v.insert(0, 'action_id', a.action_id.values); v.insert(0, 'match_id', a.match_id.values)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    v.round(5).to_csv(dst, index=False, compression='gzip')
    print(lg, s, len(v), 'sum vaep per match', round(v.vaep.sum() / a.match_id.nunique(), 3), round(time.time() - t0), flush=True)
