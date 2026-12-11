"""Features + labels per season -> feat/<league>__<season>.npz (X float32, y_scores, y_concedes, match_id, ok)."""
import glob, os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import vaep

SRC = '/mnt/user-data/uploads/FMP/outputs/rating'
OUT = '/home/claude/rating/feat'
q = pd.read_csv(f'{SRC}/match_quality.csv')
ok_match = dict(zip(q.match_id, q.pass_end_ok))
t0 = time.time()
for f in sorted(glob.glob(f'{SRC}/actions/*/*/actions.csv.gz')):
    lg, s = f.split('/')[-3:-1]
    dst = f'{OUT}/{lg}__{s}.npz'
    if os.path.exists(dst):
        continue
    a = pd.read_csv(f, low_memory=False).sort_values(['match_id', 'action_id'], kind='stable').reset_index(drop=True)
    X = vaep.features(a); Y = vaep.labels(a)
    np.savez_compressed(dst, X=X.values, cols=np.array(X.columns), scores=Y.scores.values, concedes=Y.concedes.values,
                        match_id=a.match_id.values.astype(str), ok=a.match_id.map(ok_match).fillna(True).values.astype(bool),
                        type=a.type.values.astype(str))
    print(lg, s, len(a), f'{Y.scores.mean():.4f} {Y.concedes.mean():.4f}', round(time.time() - t0), flush=True)
