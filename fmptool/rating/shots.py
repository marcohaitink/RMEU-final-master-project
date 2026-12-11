"""Player rating, step 3: shots on target faced by keepers (for post-shot xG and keeper shot-stopping).

On target = goals (not own goals) + shots saved by the keeper (type 15 without the outfield-block qualifier 82).
Outfield blocks carry a default goal-mouth height of 19.0 (95% of them) and are left out, as are shots cleared off
the line by a defender (recorded as blocks). Goal-mouth y (q102) / z (q103) are Opta units: posts at y ~45.2 / 54.8,
bar at z ~38.

The keeper faced = the defending team's last action by a goalkeeper (actions table, is_gk) before the shot in the
same match; if there is none yet, the first one after it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from fmptool.common import io as gm_io

SPEC = dict(gm_io.QUALS, other_body=(21, 'flag'), left_foot=(72, 'flag'), right_foot=(20, 'flag'),
            volley=(108, 'flag'), one_on_one=(89, 'flag'))
QNAMES = ['goal_mouth_y', 'goal_mouth_z', 'blocked', 'own_goal', 'penalty', 'direct_fk', 'head', 'other_body',
          'big_chance', 'set_piece', 'from_corner', 'throw_in_set_piece', 'fast_break', 'volley', 'one_on_one']


def shots_on_target(ev):
    s = ev[ev.typeId.isin([15, 16]) & ev.periodId.isin([1, 2])]
    s = gm_io.add_qualifier_columns(s, QNAMES, spec=SPEC).drop(columns=['_q', 'qualifier'])
    on = ((s.typeId == 16) & ~s.q_own_goal) | ((s.typeId == 15) & ~s.q_blocked)
    s = s[on & s.q_goal_mouth_y.notna() & s.q_goal_mouth_z.notna()].copy()
    out = pd.DataFrame({
        'match_id': s.match_id, 'event_id': s.id, 'periodId': s.periodId, 't': s.timeMin * 60 + s.timeSec,
        'team_id': s.contestantId, 'player_id': s.playerId, 'player': s.playerName,
        'x': s.x.clip(0, 100), 'y': s.y.clip(0, 100), 'gm_y': s.q_goal_mouth_y, 'gm_z': s.q_goal_mouth_z,
        'goal': s.typeId == 16, 'penalty': s.q_penalty, 'direct_fk': s.q_direct_fk, 'head': s.q_head,
        'other_body': s.q_other_body, 'big_chance': s.q_big_chance,
        'set_piece': s.q_set_piece | s.q_from_corner | s.q_throw_in_set_piece, 'fast_break': s.q_fast_break,
        'volley': s.q_volley, 'one_on_one': s.q_one_on_one,
    })
    return out.reset_index(drop=True)


def attach_keeper(shots, actions):
    """Adds keeper_id / keeper / gk_team_id and xg_proxy (from the action table, by event id)."""
    a = actions
    sa = a.loc[a.event_id.notna(), ['event_id', 'action_id', 'team_id', 'opp', 'team', 'xg_proxy']].copy()
    sa['event_id'] = sa.event_id.astype('int64')                # float in the CSV (NaN for carries)
    s = shots.assign(event_id=shots.event_id.astype('int64')).merge(sa, on='event_id', how='left', suffixes=('', '_a'))
    s['unmatched'] = s.action_id.isna()                         # shot event not in the action table (should be 0)
    s = s[~s.unmatched].copy(); s['action_id'] = s.action_id.astype('int64')
    k = a.loc[a.is_gk.astype(bool) & a.player_id.notna(), ['match_id', 'action_id', 'team_id', 'player_id', 'player']]
    k = k.rename(columns={'team_id': 'gk_team_id', 'player_id': 'keeper_id', 'player': 'keeper'})
    k['action_id'] = k.action_id.astype('int64')
    # defending team id per match
    teams = a.groupby('match_id').team_id.unique()
    s['gk_team_id'] = [next((t for t in teams.get(m, []) if t != tm), None) for m, tm in zip(s.match_id, s.team_id)]
    s = s.sort_values('action_id'); k = k.sort_values('action_id')
    back = pd.merge_asof(s[['match_id', 'gk_team_id', 'action_id']].reset_index(), k, on='action_id',
                         by=['match_id', 'gk_team_id'], direction='backward').set_index('index')
    fwd = pd.merge_asof(s[['match_id', 'gk_team_id', 'action_id']].reset_index(), k, on='action_id',
                        by=['match_id', 'gk_team_id'], direction='forward').set_index('index')
    s['keeper_id'] = back.keeper_id.fillna(fwd.keeper_id); s['keeper'] = back.keeper.fillna(fwd.keeper)
    return s.drop(columns=['team_id_a']).sort_values(['match_id', 't']).reset_index(drop=True)


def build_shots(season_dir, actions):
    ev, _ = gm_io.load_season(season_dir)
    s = shots_on_target(ev)
    del ev
    return attach_keeper(s, actions)
