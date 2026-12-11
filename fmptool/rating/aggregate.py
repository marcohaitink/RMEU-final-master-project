"""Player rating, step 4a: player-match table (one row per player and match) from action values, shots faced and
played minutes. Pure pandas/numpy.

Categories (SofaScore-like):
  shooting    shot creation = xG of the shot - P(score) just before it (+ the shot's small defensive part). The
              outcome is kept apart as finishing (below), so a missed chance is not counted twice.
  passing     passes, crosses, throw-ins, free kicks / corners delivered, goal kicks (keeper distribution included);
              assists: xa (xG of the shot a pass set up) and ast_goal (1 - xG when scored), weighted in calibrate.py
  dribbling   carries, take-ons, bad touches
  defending   (clearances also clr_danger = P(concede) just before, weighted in calibrate.py) tackles, interceptions,
              recoveries, clearances, shot / pass blocks, fouls (with cards), aerial duels.
              Aerials: VAEP gives their swing to the pass that led to the duel (Opta codes that pass won / lost by
              the duel), so a duel is valued from models/duel_values.json instead: half the gap in the next state
              (P(score) - P(concede)) between winning and losing at that spot (2021/22-2024/25). Winner +, loser -.
  goalkeeping VAEP of claims, pick-ups, punches, smothers, sweeper actions (saves: see shot-stopping below)
Outcome components (weighted in calibrate.py: in full / halved for a match rating, shrunk for a season):
  fin_goals   sum over goals of (1 - xG); fin_misses sum over other shots of (-xG); fin_np, shots_np: non-penalty
  ss_saves    sum over shots on target saved of post-shot xG; ss_conceded sum over goals conceded of (psxg - 1);
              shot_stopping_np, shots_faced_np: non-penalty (season)
xG = the action table's xG proxy (core.fit_xg); penalties use the penalty prior (models/priors.json).
Minutes and the match role group come from the played-time segments (role group = most minutes in that match).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SHOT_TYPES = ['shot', 'shot_freekick', 'shot_penalty']
PASS_TYPES = {'pass', 'cross', 'throw_in', 'freekick_short', 'freekick_crossed', 'corner_short', 'corner_crossed',
              'goalkick'}
CATEGORY = {**{t: 'passing' for t in ['pass', 'cross', 'throw_in', 'freekick_short', 'freekick_crossed',
                                      'corner_short', 'corner_crossed', 'goalkick']},
            **{t: 'dribbling' for t in ['carry', 'take_on', 'bad_touch']},
            **{t: 'defending' for t in ['tackle', 'interception', 'recovery', 'clearance', 'shot_block', 'pass_block',
                                        'foul', 'aerial']},
            **{t: 'goalkeeping' for t in ['keeper_claim', 'keeper_punch', 'keeper_pick_up', 'keeper_smother',
                                          'keeper_sweeper']}}
CATS = ['shooting', 'passing', 'dribbling', 'defending', 'goalkeeping']
OUTCOME = ['fin_goals', 'fin_misses', 'fin_np', 'shots', 'shots_np', 'xg', 'npxg', 'goals', 'ss_saves', 'ss_conceded',
           'shot_stopping_np', 'shots_faced', 'shots_faced_np', 'psxg_faced', 'goals_conceded']


def duel_value(x, y, table):
    """Aerial duel value for the winner at (x, y) from models/duel_values.json (loser: minus it)."""
    xb = np.clip(np.digitize(x, table['x_edges'][1:-1]), 0, 9); yb = np.clip(np.digitize(y, table['y_edges'][1:-1]), 0, 2)
    return np.asarray(table['value'])[xb, yb]


def gk_expected_value(types, danger, table):
    """Expected VAEP of a keeper action given its type and the danger just before it (P(concede)), from
    models/gk_expected.json."""
    b = np.clip(np.digitize(danger, table['edges'][1:-1]), 0, 9)
    t = pd.Series(types).map({k: i for i, k in enumerate(table['types'])}).values
    out = np.full(len(b), np.nan)
    ok = ~pd.isna(t)
    out[ok] = np.asarray(table['expected'])[t[ok].astype(int), b[ok]]
    return out


def player_matches(actions, values, segments, shots, match_ok=None, penalty_prior=0.8144, duel_table=None,
                   gk_table=None):
    """actions (actions.csv.gz incl. result, xg_proxy), values (values.csv.gz), segments (segments.csv.gz), shots
    (shots.csv.gz with psxg / prevented) of one league season -> player-match table."""
    a = actions[['match_id', 'action_id', 'team_id', 'team', 'player_id', 'player', 'type', 'result', 'xg_proxy', 'x',
                 'y']].merge(
        values[['match_id', 'action_id', 'p_scores', 'p_concedes', 'offensive', 'defensive', 'vaep']],
        on=['match_id', 'action_id'])
    a = a[a.player_id.notna()].sort_values(['match_id', 'action_id']).reset_index(drop=True)
    # assists: the teammate's successful pass / cross / set-piece delivery directly before the shot (a carry by the
    # shooter in between is allowed). The assister gets xa (the shot's non-penalty xG) and ast_goal (1 - xG if scored).
    a['xa'] = 0.0; a['ast_goal'] = 0.0; a['assists'] = 0.0
    shot_rows = np.flatnonzero(a.type.isin(SHOT_TYPES[:2]).values)          # open-play shots and direct free kicks
    mid, team, ply, typ, res = (a[c].values for c in ['match_id', 'team_id', 'player_id', 'type', 'result'])
    xgv = a.xg_proxy.fillna(0.0).values
    for i in shot_rows:
        j = i - 1
        if j >= 0 and typ[j] == 'carry' and ply[j] == ply[i] and mid[j] == mid[i]:
            j -= 1
        if (j >= 0 and mid[j] == mid[i] and team[j] == team[i] and ply[j] != ply[i] and typ[j] in PASS_TYPES
                and res[j] == 'success'):
            a.at[j, 'xa'] += xgv[i]
            if res[i] == 'success':
                a.at[j, 'ast_goal'] += 1 - xgv[i]; a.at[j, 'assists'] += 1
    # clearances: danger faced = P(concede) just before the clearance (VAEP itself values a routine clearance ~0)
    a['clr_danger'] = np.where(a.type == 'clearance', a.p_concedes + a.defensive, 0.0)
    # shots: creation (xG - before) and finishing (goal - xG)
    sh = a.type.isin(SHOT_TYPES)
    xg = np.where(a.type == 'shot_penalty', penalty_prior, a.xg_proxy.fillna(0.0))
    before = a.p_scores - a.offensive                        # P(score) before the shot, as used by vaep.values
    goal = sh & (a.result == 'success')
    a['cat'] = a.type.map(CATEGORY)
    a.loc[sh, 'cat'] = 'shooting'
    a['val'] = a.vaep
    a.loc[sh, 'val'] = (xg - before + a.defensive)[sh]
    a['fin_goals'] = np.where(goal, 1 - xg, 0.0)
    a['fin_misses'] = np.where(sh & ~goal, -xg, 0.0)
    np_shot = sh & (a.type != 'shot_penalty')
    a['fin_np'] = np.where(np_shot, goal.astype(float) - xg, 0.0)
    a['shots'] = sh.astype(float); a['shots_np'] = np_shot.astype(float)
    a['xg'] = np.where(sh, xg, 0.0); a['npxg'] = np.where(np_shot, xg, 0.0); a['goals'] = goal.astype(float)
    a = a[a.cat.notna()]                                     # keeper_save: valued by shot-stopping instead
    a['gk_resid'] = 0.0                                       # keeper actions: value above the expected for the moment
    if gk_table is not None:
        k = a.cat.eq('goalkeeping')
        a.loc[k, 'gk_resid'] = a.vaep[k] - gk_expected_value(a.type[k].values, (a.p_concedes + a.defensive)[k].values,
                                                             gk_table)
    if duel_table is not None:                               # aerials: fixed duel value (VAEP credits the pass)
        ae = a.type == 'aerial'
        a.loc[ae, 'val'] = duel_value(a.x[ae].values, a.y[ae].values, duel_table)
    # aerial duels: one row per duel (the winner's, actions.py v3); the loser gets minus the duel's value
    if 'duel_loser_id' in actions.columns:
        lo = a.merge(actions[['match_id', 'action_id', 'duel_loser_id', 'duel_loser', 'duel_loser_team']],
                     on=['match_id', 'action_id'])
        lo = lo[(lo.type == 'aerial') & lo.duel_loser_id.notna()]
        lost = pd.DataFrame({'match_id': lo.match_id, 'player_id': lo.duel_loser_id, 'player': lo.duel_loser,
                             'team_id': lo.duel_loser_team, 'team': None, 'type': 'aerial_lost', 'cat': 'defending',
                             'val': -lo.val})
        a = pd.concat([a, lost], ignore_index=True)
        for c in ['fin_goals', 'fin_misses', 'fin_np', 'shots', 'shots_np', 'xg', 'npxg', 'goals', 'gk_resid', 'xa',
                  'ast_goal', 'assists', 'clr_danger']:
            a[c] = a[c].fillna(0.0)
    v = a.pivot_table(index=['match_id', 'player_id'], columns='cat', values='val', aggfunc='sum')
    v = v.reindex(columns=CATS).fillna(0.0)
    oth = a.groupby(['match_id', 'player_id']).agg(team_id=('team_id', 'first'), team=('team', 'first'),
                                                    player=('player', 'last'), n_actions=('val', 'size'),
                                                    gk_n=('cat', lambda c: int((c == 'goalkeeping').sum())),
                                                    gk_resid=('gk_resid', 'sum'),
                                                    xa=('xa', 'sum'), ast_goal=('ast_goal', 'sum'), assists=('assists', 'sum'),
                                                    clr_danger=('clr_danger', 'sum'),
                                                    **{c: (c, 'sum') for c in ['fin_goals', 'fin_misses', 'fin_np',
                                                                              'shots', 'shots_np', 'xg', 'npxg',
                                                                              'goals']})
    # shot-stopping by the keeper faced
    s = shots.assign(save=lambda d: np.where(d.goal.astype(bool), 0.0, d.psxg),
                     conc=lambda d: np.where(d.goal.astype(bool), d.psxg - 1, 0.0))
    ss = s.groupby(['match_id', 'keeper_id']).agg(ss_saves=('save', 'sum'), ss_conceded=('conc', 'sum'),
                                                  shots_faced=('goal', 'size'), psxg_faced=('psxg', 'sum'),
                                                  goals_conceded=('goal', 'sum'))
    snp = s[~s.penalty.astype(bool)].groupby(['match_id', 'keeper_id']).agg(
        shot_stopping_np=('prevented', 'sum'), shots_faced_np=('goal', 'size'))
    ss = ss.join(snp).fillna(0.0); ss.index.names = ['match_id', 'player_id']
    # minutes and role from segments
    seg = segments[segments.sec > 0]
    mins = seg.groupby(['match_id', 'playerId']).agg(sec=('sec', 'sum'), team_id_seg=('contestantId', 'first'),
                                                     starter=('starter', 'max'))
    rg = seg.groupby(['match_id', 'playerId', 'role_group']).sec.sum().reset_index().sort_values('sec')
    rg = rg.groupby(['match_id', 'playerId']).tail(1).set_index(['match_id', 'playerId']).role_group
    mins['role_group'] = rg; mins.index.names = ['match_id', 'player_id']
    pm = mins.join(v, how='left').join(oth, how='left').join(ss, how='left')
    for c in CATS + OUTCOME + ['n_actions', 'gk_n', 'gk_resid', 'xa', 'ast_goal', 'assists', 'clr_danger']:
        pm[c] = pm[c].fillna(0.0)
    pm['base'] = pm[CATS].sum(axis=1)                       # everything except outcome components
    pm['team_id'] = pm.team_id.fillna(pm.team_id_seg)
    pm['minutes'] = pm.sec / 60
    pm = pm.drop(columns=['sec', 'team_id_seg']).reset_index()
    names = actions.dropna(subset=['player_id']).drop_duplicates('player_id').set_index('player_id').player
    pm['player'] = pm.player.fillna(pm.player_id.map(names))
    tnames = actions.drop_duplicates('team_id').set_index('team_id').team
    pm['team'] = pm.team.fillna(pm.team_id.map(tnames))
    pm['pass_end_ok'] = pm.match_id.map(match_ok).fillna(True).astype(bool) if match_ok is not None else True
    cols = ['match_id', 'team_id', 'team', 'player_id', 'player', 'role_group', 'starter', 'minutes', 'n_actions',
            'gk_n', 'gk_resid', 'xa', 'ast_goal', 'assists', 'clr_danger', 'base'] + CATS + OUTCOME + ['pass_end_ok']
    return pm[cols]
