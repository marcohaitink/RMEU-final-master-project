"""Role systems to compare (12 Dec 2026): FM-style (Football Manager 26: in- and out-of-possession roles) and Opta-style
(after Stats Perform Role Discovery: spatial profiles + value -> Gaussian mixture over all outfielders).
Step 1 here: one feature table per league season, per player-team (all outfielders), shared by both systems.

Spatial grids are folded across the pitch (lateral bins = distance from the centre line, centre -> touchline), so left
and right players with the same job look alike. Coordinates: Opta units, own team attacking towards x = 100.
  t_<i>_<j>   on-ball actions (carries excluded), 12 bins along x by 4 lateral bins
  pe_<i>_<j>  end points of the player's passes (6 x 4)
  d_<i>_<j>   defensive actions: tackles, interceptions, recoveries, blocks, clearances, fouls (6 x 4)
Counts by action family, VAEP by family, pass profile, defensive height, back-three and side shares from segments.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from fmptool import paths
from fmptool.gamemodel import core

R = paths.OUTPUTS / 'rating'
DEF = ['tackle', 'interception', 'recovery', 'shot_block', 'pass_block', 'clearance', 'foul']
PASS = ['pass', 'cross']


def _grid(df, nx, ny, prefix, xcol='x', ycol='y'):
    ix = np.clip((df[xcol] / 100 * nx).astype(int), 0, nx - 1)
    lat = (df[ycol] - 50).abs()
    iy = np.clip((lat / 50 * ny).astype(int), 0, ny - 1)
    key = prefix + ix.astype(str) + '_' + iy.astype(str)
    g = pd.crosstab([df.player_id, df.team_id], key)
    cols = [f'{prefix}{i}_{j}' for i in range(nx) for j in range(ny)]
    return g.reindex(columns=cols, fill_value=0)


def features_season(key, season):
    d = R / 'actions' / key / season
    a = pd.read_csv(d / 'actions.csv.gz', low_memory=False,
                    usecols=['match_id', 'action_id', 'team_id', 'team', 'player_id', 'player', 'is_gk', 'type', 'result',
                             'bodypart', 'x', 'y', 'end_x', 'end_y', 'duel_loser_id', 'xg_proxy'])
    v = pd.read_csv(R / 'values' / key / season / 'values.csv.gz', usecols=['match_id', 'action_id', 'vaep'])
    a = a.merge(v, on=['match_id', 'action_id'], how='left').sort_values(['match_id', 'action_id']).reset_index(drop=True)
    seg = pd.read_csv(d / 'segments.csv.gz')
    teams = a.groupby('match_id').team_id.unique()
    a = a[a.player_id.notna() & ~a.is_gk.fillna(False).astype(bool)].copy()
    T, ok = a.type, a.result == 'success'
    prog = pd.Series(core.is_progressive(a.x, a.y, a.end_x, a.end_y), index=a.index).fillna(False).astype(bool)
    dx, dy = (a.end_x - a.x) * 1.05, (a.end_y - a.y) * 0.68
    plen = np.hypot(dx, dy)
    isp = T.isin(PASS)
    nxt = a.groupby('match_id')[['type', 'team_id', 'player_id']].shift(-1)
    key_pass = isp & ok & nxt.type.isin(['shot', 'shot_freekick']) & (nxt.team_id == a.team_id) & (nxt.player_id != a.player_id)
    box_end = (a.end_x >= 83) & a.end_y.between(21.1, 78.9)
    vv = a.vaep.fillna(0)
    f = pd.DataFrame({
        'player_id': a.player_id, 'team_id': a.team_id,
        'n_touch': T != 'carry', 'n_pass': isp, 'n_pass_ok': isp & ok, 'n_prog_pass': isp & ok & prog,
        'n_long': isp & (plen >= 30), 'n_back': isp & (dx < -2), 'n_side': isp & (dx.abs() < dy.abs()),
        'pass_len': np.where(isp, plen, 0.0), 'n_cross': T == 'cross', 'n_key': key_pass,
        'n_box_entry': (isp | (T == 'carry')) & ok & box_end & (a.x < 83),
        'n_carry': T == 'carry', 'n_prog_carry': (T == 'carry') & prog, 'carry_len': np.where(T == 'carry', plen, 0.0),
        'n_take_on': T == 'take_on', 'n_shot': T.isin(['shot', 'shot_freekick']), 'xg': np.where(T.isin(['shot', 'shot_freekick']), a.xg_proxy.fillna(0), 0.0),
        'n_tackle': T == 'tackle', 'n_interception': T == 'interception', 'n_recovery': T == 'recovery',
        'n_block': T.isin(['shot_block', 'pass_block']), 'n_clear_head': (T == 'clearance') & a.bodypart.eq('head'),
        'n_clear_foot': (T == 'clearance') & ~a.bodypart.eq('head'), 'n_foul': T == 'foul', 'n_aerial_won': T == 'aerial',
        'n_bad_touch': T == 'bad_touch',
        'def_x_sum': np.where(T.isin(['tackle', 'interception', 'foul']), a.x, 0.0), 'n_def_step': T.isin(['tackle', 'interception', 'foul']),
        'n_touch_opp_half': (T != 'carry') & (a.x >= 50), 'n_touch_final3': (T != 'carry') & (a.x >= 66.7),
        'n_touch_wide_adv': (T != 'carry') & (a.x >= 50) & ((a.y - 50).abs() >= 30),
        'n_touch_central_mid': (T != 'carry') & a.x.between(33.3, 66.7) & ((a.y - 50).abs() < 20),
        'v_pass': np.where(isp, vv, 0), 'v_carry': np.where(T.isin(['carry', 'take_on']), vv, 0),
        'v_shot': np.where(T.isin(['shot', 'shot_freekick', 'shot_penalty']), vv, 0), 'v_def': np.where(T.isin(DEF), vv, 0),
        'v_total': vv})
    c = f.groupby(['player_id', 'team_id']).sum(numeric_only=True)
    lost = a[(T == 'aerial') & a.duel_loser_id.notna()]
    if len(lost):
        lt = [next((t for t in teams[m] if t != tm), None) for m, tm in zip(lost.match_id, lost.team_id)]
        ll = lost.assign(lt=lt).groupby(['duel_loser_id', 'lt']).size()
        ll.index.names = ['player_id', 'team_id']
        c['n_aerial_lost'] = ll.reindex(c.index).fillna(0)
    grids = [_grid(a[T != 'carry'], 12, 4, 't_'), _grid(a[isp].assign(x=a.end_x, y=a.end_y), 6, 4, 'pe_'),
             _grid(a[T.isin(DEF)], 6, 4, 'd_')]
    c = c.join(grids, how='left').fillna(0)
    # minutes, group and slot shares from the formation segments
    cbf = set(seg.loc[seg.role == 'centre-back', 'formation'])            # formations with a middle centre-back
    s = seg.assign(outer3=seg.role.isin(['left centre-back', 'right centre-back']) & seg.formation.isin(cbf),
                   mid3=seg.role.eq('centre-back'), wb=seg.role.str.contains('wing-back'),
                   left=seg.role.str.contains('left'), right=seg.role.str.contains('right'))
    for k in ['outer3', 'mid3', 'wb', 'left', 'right']:
        s[k] = s[k] * s.sec
    m = s.groupby(['playerId', 'contestantId'])[['sec', 'outer3', 'mid3', 'wb', 'left', 'right']].sum()
    m['matches'] = seg.groupby(['playerId', 'contestantId']).match_id.nunique()
    m.index.names = ['player_id', 'team_id']
    rg = (seg.groupby(['playerId', 'contestantId', 'role_group']).sec.sum().reset_index()
          .sort_values('sec', ascending=False).drop_duplicates(['playerId', 'contestantId']).set_index(['playerId', 'contestantId']))
    rg.index.names = ['player_id', 'team_id']
    out = c.join(m, how='inner')
    out = out[out.sec > 0]
    out['minutes'] = out.sec / 60
    for k in ['outer3', 'mid3', 'wb', 'left', 'right']:
        out[k + '_share'] = out[k] / out.sec
    out['role_group'] = rg.role_group.reindex(out.index)
    out['role_share'] = (rg.sec / m.sec).reindex(out.index)
    out = out.drop(columns=['sec', 'outer3', 'mid3', 'wb', 'left', 'right']).reset_index()
    out = out[out.role_group != 'GK']
    names = a.drop_duplicates('player_id', keep='last').set_index('player_id').player
    tnames = a.drop_duplicates('team_id').set_index('team_id').team
    out.insert(0, 'team', out.team_id.map(tnames))
    out.insert(0, 'player', out.player_id.map(names))
    out.insert(0, 'season', season)
    out.insert(0, 'league', key)
    return out
