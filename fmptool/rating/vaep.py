"""Player rating, step 2: VAEP features, labels and action values (pure pandas / numpy; model fitting elsewhere).

VAEP (Decroos et al. 2019): the value of an action = change in the acting team's chance of scoring in the next 10
actions (offensive) minus the change in its chance of conceding (defensive). Two classifiers estimate
P(score) and P(concede) from the game state = the action and the two before it.

Conventions (see actions.py): coordinates in Opta units, every action in its own team's attacking frame. In the game
state, previous actions by the other team are mirrored into the frame of the current action's team.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

PX, PY = 1.05, 0.68  # Opta unit -> metres
N_PREV = 3  # game state = a0, a1, a2
WINDOW = 10  # label window: this action and the next 9, same match and period

TYPES = ['pass', 'cross', 'throw_in', 'freekick_short', 'freekick_crossed', 'corner_short', 'corner_crossed',
         'goalkick', 'carry', 'take_on', 'foul', 'tackle', 'interception', 'recovery', 'clearance', 'shot_block',
         'pass_block', 'shot', 'shot_freekick', 'shot_penalty', 'keeper_save', 'keeper_claim', 'keeper_punch',
         'keeper_pick_up', 'keeper_smother', 'keeper_sweeper', 'bad_touch', 'aerial']
RESULTS = ['fail', 'success', 'offside', 'owngoal', 'yellow_card', 'red_card']
BODYPARTS = ['foot', 'head', 'other']
SHOT_TYPES = {'shot', 'shot_freekick', 'shot_penalty'}
CAT = {'type': TYPES, 'result': RESULTS, 'bodypart': BODYPARTS}


def _codes(s, cats):
    """Category codes 0..n-1; unknown -> n (one extra 'other' level)."""
    return pd.Categorical(s, categories=cats).codes.astype(np.int16).clip(-1, None).astype(float)


def _goal_geometry(x, y):
    dx = (100 - x) * PX; dy = (50 - y) * PY
    return np.hypot(dx, dy), np.arctan2(np.abs(dy), dx)


def features(a):
    """Action table (one match-season or more, sorted by match_id, action_id) -> feature DataFrame (float32).
    Categorical columns end with '_cat' (codes; -1 = missing, i.e. no previous action)."""
    a = a.reset_index(drop=True)
    grp = a.match_id.astype(str) + '|' + a.periodId.astype(str)
    base = {col + '_cat': _codes(a[col], cats) for col, cats in CAT.items()}
    base_num = a[['x', 'y', 'end_x', 'end_y', 't']].astype(float)
    team = a.team_id.values
    out = {}
    for k in range(N_PREV):
        if k == 0:
            sh = {c: v for c, v in base.items()}; num = base_num.copy(); same = np.ones(len(a), bool)
            ok = np.ones(len(a), bool)
        else:
            ok = (grp.shift(k) == grp).values
            sh = {c: pd.Series(v).shift(k).where(ok, -1).values for c, v in base.items()}
            num = base_num.shift(k).where(pd.Series(ok, index=base_num.index), axis=0)
            same = (pd.Series(team).shift(k).values == team) & ok
            flip = ok & ~same                                   # other team's action -> mirror into a0's frame
            for c in ['x', 'end_x']:
                num.loc[flip, c] = 100 - num.loc[flip, c]
            for c in ['y', 'end_y']:
                num.loc[flip, c] = 100 - num.loc[flip, c]
        p = f'a{k}_'
        for c, v in sh.items():
            out[p + c] = v
        x, y, ex, ey = num.x.values, num.y.values, num.end_x.values, num.end_y.values
        out[p + 'x'] = x; out[p + 'y'] = y; out[p + 'end_x'] = ex; out[p + 'end_y'] = ey
        out[p + 'dx'] = (ex - x) * PX; out[p + 'dy'] = (ey - y) * PY
        out[p + 'move'] = np.hypot(out[p + 'dx'], out[p + 'dy'])
        out[p + 'goal_dist'], out[p + 'goal_angle'] = _goal_geometry(x, y)
        out[p + 'end_goal_dist'], out[p + 'end_goal_angle'] = _goal_geometry(ex, ey)
        if k > 0:
            out[p + 'same_team'] = np.where(ok, same.astype(float), np.nan)
            out[p + 'dt'] = a.t.values - num.t.values
            out[p + 'gap'] = np.hypot((a.x.values - ex) * PX, (a.y.values - ey) * PY)  # a_k end -> a0 start
    out['period'] = a.periodId.astype(float).values
    out['clock'] = a.t.astype(float).values
    out['gd'] = a.gd.astype(float).values                     # acting team's goal difference before the action
    out['men_diff'] = a.men_diff.astype(float).values
    out['a0_xg'] = a.xg_proxy.astype(float).values             # NaN except shots (logistic xG proxy, core.fit_xg)
    return pd.DataFrame(out).astype(np.float32)


def labels(a, window=WINDOW):
    """scores / concedes: does the acting team score / concede within this action and the next window-1 actions
    (same match and period)? Own goals count for the other team."""
    a = a.reset_index(drop=True)
    goal = (a.type.isin(SHOT_TYPES) & (a.result == 'success')).values
    og = (a.result == 'owngoal').values
    team = a.team_id.values
    grp = (a.match_id.astype(str) + '|' + a.periodId.astype(str)).values
    scores = np.zeros(len(a), bool); concedes = np.zeros(len(a), bool)
    for i in range(window):
        same_grp = np.r_[grp[i:] == grp[:len(a) - i], np.zeros(i, bool)]
        g = np.r_[goal[i:], np.zeros(i, bool)] & same_grp
        o = np.r_[og[i:], np.zeros(i, bool)] & same_grp
        same_team = np.r_[team[i:] == team[:len(a) - i], np.zeros(i, bool)]
        scores |= (g & same_team) | (o & ~same_team)
        concedes |= (g & ~same_team) | (o & same_team)
    return pd.DataFrame({'scores': scores, 'concedes': concedes})


def values(a, p_scores, p_concedes, penalty_prior=None, corner_prior=None, max_gap_s=10):
    """VAEP values per action. offensive = P_scores(a0) - P_scores(before); defensive = -(P_concedes(a0) -
    P_concedes(before)); 'before' = the previous action's probabilities seen from this team (swapped when the other
    team acted), reset to 0 at the start of a period, after a goal and after a pause > max_gap_s seconds. Penalties
    and corners start from the league priors (their value is the set piece being won, credited to the action that
    won it)."""
    a = a.reset_index(drop=True)
    grp = (a.match_id.astype(str) + '|' + a.periodId.astype(str))
    ps, pc = pd.Series(p_scores), pd.Series(p_concedes)
    same = (a.team_id.shift(1) == a.team_id)
    prev_s = np.where(same, ps.shift(1), pc.shift(1)); prev_c = np.where(same, pc.shift(1), ps.shift(1))
    goal_prev = (a.type.isin(SHOT_TYPES) & (a.result == 'success') | (a.result == 'owngoal')).shift(1, fill_value=False)
    reset = (grp.shift(1) != grp) | goal_prev | ((a.t - a.t.shift(1)) > max_gap_s)
    prev_s = np.where(reset, 0.0, prev_s); prev_c = np.where(reset, 0.0, prev_c)
    if penalty_prior is not None:
        pen = (a.type == 'shot_penalty').values; prev_s[pen] = penalty_prior; prev_c[pen] = 0.0
    if corner_prior is not None:
        cor = a.type.isin(['corner_short', 'corner_crossed']).values; prev_s[cor] = corner_prior
    off = ps.values - prev_s; dfn = -(pc.values - prev_c)
    return pd.DataFrame({'p_scores': ps.values, 'p_concedes': pc.values, 'offensive': off, 'defensive': dfn,
                         'vaep': off + dfn})


# ---------------- portable model (no scikit-learn needed to predict) ----------------
def export_model(model, cols, cat):
    """sklearn HistGradientBoostingClassifier -> dict of numpy arrays (save with np.savez_compressed). Container only."""
    trees = [p[0] for p in model._predictors]
    n = np.array([len(t.nodes) for t in trees]); off = np.r_[0, np.cumsum(n)[:-1]]
    nodes = np.concatenate([t.nodes for t in trees])
    bits = [t.raw_left_cat_bitsets for t in trees]
    boff = np.r_[0, np.cumsum([len(b) for b in bits])[:-1]]
    tree_of = np.repeat(np.arange(len(trees)), n)
    # sklearn >= 1.4 preprocesses: categorical columns first (ordinal-encoded to 0..k-1), then numerical columns
    cat = np.asarray(cat, bool)
    if getattr(model, '_preprocessor', None) is None:              # no categorical features: columns as given
        perm = np.arange(len(cat)); cat_values = np.zeros((0, 1))
    else:
        enc = model._preprocessor.named_transformers_['encoder']
        perm = np.r_[np.flatnonzero(cat), np.flatnonzero(~cat)]
        cats = enc.categories_; k = max(len(c) for c in cats)
        cat_values = np.full((len(cats), k), np.nan)
        for i, c in enumerate(cats):
            cat_values[i, :len(c)] = c
    return dict(perm=perm, cat_values=cat_values,
        baseline=np.array(float(np.ravel(model._baseline_prediction)[0])), tree_offset=off, n_nodes=n,
        value=nodes['value'].astype(np.float64), feature=nodes['feature_idx'].astype(np.int32),
        threshold=nodes['num_threshold'].astype(np.float64), missing_left=nodes['missing_go_to_left'].astype(bool),
        left=(nodes['left'].astype(np.int64) + off[tree_of]), right=(nodes['right'].astype(np.int64) + off[tree_of]),
        is_leaf=nodes['is_leaf'].astype(bool), is_cat=nodes['is_categorical'].astype(bool),
        bitset=(nodes['bitset_idx'].astype(np.int64) + boff[tree_of]),
        bitsets=np.concatenate(bits).astype(np.uint32) if sum(len(b) for b in bits) else np.zeros((0, 8), np.uint32),
        cols=np.array(cols), cat=np.array(cat))


def predict_proba(m, X):
    """Portable prediction: m = dict / NpzFile from export_model, X = features(...) values (categorical -1 = missing).
    Returns P(label) per row; identical to the sklearn model's predict_proba[:, 1]."""
    X = np.asarray(X, dtype=np.float64)[:, np.asarray(m['perm'])]     # sklearn's column order: categorical first
    cv = np.asarray(m['cat_values'])
    for i in range(len(cv)):                                         # raw code -> sklearn's ordinal code (unknown: NaN)
        known = cv[i][~np.isnan(cv[i])]
        pos = np.searchsorted(known, X[:, i]).clip(0, len(known) - 1)
        X[:, i] = np.where(known[pos] == X[:, i], pos, np.nan)
    raw = np.full(len(X), float(m['baseline']))
    value, feature, thr, mleft = m['value'], m['feature'], m['threshold'], m['missing_left']
    left, right, leaf, is_cat, bidx, bits = m['left'], m['right'], m['is_leaf'], m['is_cat'], m['bitset'], m['bitsets']
    rows = np.arange(len(X))
    for t0 in np.asarray(m['tree_offset']):
        node = np.full(len(X), t0, np.int64)
        active = ~leaf[node]
        while active.any():
            r = rows[active]; nd = node[active]
            x = X[r, feature[nd]]
            nan = np.isnan(x)
            go_left = np.where(nan, mleft[nd], x <= thr[nd])
            c = is_cat[nd] & ~nan
            if c.any():
                xc = x[c].astype(np.int64); b = bits[bidx[nd[c]]]
                go_left[c] = (b[np.arange(len(xc)), xc // 32] >> (xc % 32).astype(np.uint32)) & 1 == 1
            node[active] = np.where(go_left, left[nd], right[nd])
            active = ~leaf[node]
        raw += value[node]
    return 1 / (1 + np.exp(-raw))
