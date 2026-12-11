"""Player rating, step 1: Opta events -> action table for VAEP (SPADL-like, one row per on-ball or defensive action).

Built on the game-model pipeline (core.prepare_events, add_roles, build_sequences, build_carries, fit_xg,
slot_segments), so roles, carries, possessions and the xG proxy are the approved ones.

Conventions
- Coordinates stay in Opta units (0-100 both axes), every action in the ACTING team's attacking frame (left -> right),
  as Opta delivers them. Opta y = 0 is the right touchline. Convert to metres with core.PITCH_X / PITCH_Y.
- Order: Opta file order (chronological); a carry is placed right before the touch it ends at.
- Periods 1 and 2 only (league matches).

Differences from socceraction's Opta -> SPADL converter (deliberate)
- Outfield blocks (type 10 without keeper) are `shot_block`, not `keeper_save`; blocked passes (74) are `pass_block`.
- Ball recoveries (49) are kept as `recovery`: Opta's regain event, valued by VAEP from its context.
- Carries use the approved definition (same player, >= 5 m, <= 10 s, no keepers), not SPADL's 3 m dribbles.
- Aerial duels (44) are actions (`aerial`), added 11 Dec after the SofaScore check. Opta logs a duel as two simultaneous
  events (one per player, in no fixed order), which made the game state flip team inside one duel. Pairs are merged
  (version 3): the winner's event stays (success), placed where the pair starts, with the loser in duel_loser_id /
  duel_loser / duel_loser_team; aggregate.py gives the loser minus the duel's value. Unpaired aerials stay as logged. Challenges (45), attempted tackles (83) and dispossessions (50) are not actions: they are duel
  records around an action that is already in the table.
- Ball touches (61) only when unsuccessful (`bad_touch`, lost the ball).
- Cards are attached to the card-receiver's own foul in the 15 preceding events (result yellow_card / red_card);
  cards without such a foul (dissent, after the whistle) are dropped - the man difference is in `men_diff` anyway.
"""
from __future__ import annotations

import gc

import numpy as np
import pandas as pd

from fmptool.common import io as gm_io
from fmptool.gamemodel import core

VERSION = 3  # 1: 11 Dec first build; 2: + aerial duels; 3: aerial pairs merged (winner's action only)

# ---------------- role groups (8, agreed 11 Dec) ----------------
ROLE_GROUPS = ['GK', 'CB', 'FB', 'DM', 'CM', 'AM', 'W', 'ST']


def role_group(role):
    """Opta formation-slot role name -> one of ROLE_GROUPS (None when unknown). Wide midfielders of a flat four or
    five (left/right midfielder) count as wingers; left/right forwards of a front three too."""
    if not isinstance(role, str):
        return None
    r = role.split(' (')[0]
    if r == 'goalkeeper':
        return 'GK'
    if r.endswith('centre-back'):
        return 'CB'
    if r.endswith('-back'):  # left-back, right-back, left/right wing-back
        return 'FB'
    if r.endswith('defensive midfielder'):
        return 'DM'
    if r.endswith('attacking midfielder'):
        return 'AM'
    if r.endswith('central midfielder'):
        return 'CM'
    if r.endswith('striker'):
        return 'ST'
    if r.endswith(('winger', 'forward', 'left midfielder', 'right midfielder')):
        return 'W'
    return None


# ---------------- extra qualifiers (not in core.CORE_QUALS) ----------------
EXTRA_QUALS = {
    'right_foot': (20, 'flag'), 'left_foot': (72, 'flag'), 'other_body': (21, 'flag'),
    'blocked_x': (146, 'num'), 'blocked_y': (147, 'num'), 'yellow': (31, 'flag'), 'gk_hands': (123, 'flag'),
}

KEEPER_TYPES = {10: 'keeper_save', 11: 'keeper_claim', 41: 'keeper_punch', 52: 'keeper_pick_up', 54: 'keeper_smother',
                59: 'keeper_sweeper'}
SIMPLE_TYPES = {3: 'take_on', 7: 'tackle', 8: 'interception', 12: 'clearance', 44: 'aerial', 49: 'recovery',
                74: 'pass_block'}
COLS = ['match_id', 'periodId', 't', 'event_id', 'typeId', 'team_id', 'team', 'opp', 'is_home', 'player_id', 'player',
        'role', 'role_group', 'is_gk', 'type', 'result', 'bodypart', 'x', 'y', 'end_x', 'end_y', 'gd', 'men_diff',
        'poss_id', 'seq_id', 'own', 'phase', 'set_piece', 'big_chance', 'xg_proxy', 'duel_loser_id', 'duel_loser',
        'duel_loser_team']


def _extra_qualifiers(raw):
    q = gm_io.add_qualifier_columns(raw[['id', 'qualifier']], list(EXTRA_QUALS), spec=EXTRA_QUALS)
    return q.drop(columns=['qualifier', '_q'])


def _pass_type(a):
    return np.select(
        [a.q_corner & a.q_cross, a.q_corner, a.q_free_kick & a.q_cross, a.q_free_kick, a.q_throw_in, a.q_goal_kick,
         a.q_cross],
        ['corner_crossed', 'corner_short', 'freekick_crossed', 'freekick_short', 'throw_in', 'goalkick', 'cross'],
        'pass',
    )


def _bodypart(a):
    head = a.q_head | a.q_head_pass
    hands = a.type.str.startswith('keeper_') | a.q_gk_hands | a.q_throw_in
    other = a.q_other_body | hands
    return np.select([head, other], ['head', 'other'], 'foot')


NEED = ['match_id', 'periodId', 't', 'id', 'typeId', 'outcome', 'contestantId', 'team', 'opp', 'is_home', 'playerId',
        'playerName', 'role', 'is_gk', 'x', 'y', 'gd', 'men_diff', 'q_end_x', 'q_end_y', 'q_own_goal', 'q_corner',
        'q_cross', 'q_free_kick', 'q_throw_in', 'q_goal_kick', 'q_head', 'q_head_pass', 'q_gk_hands', 'q_other_body',
        'q_penalty', 'q_direct_fk', 'q_blocked', 'q_blocked_x', 'q_blocked_y', 'q_goal_mouth_y', 'q_big_chance']


def event_actions(e):
    """Prepared events (core.prepare_events + add_roles, with EXTRA_QUALS columns) -> actions, one per Opta event."""
    ty, oc = e.typeId, e.outcome
    shot = ty.isin(list(core.SHOTS))
    keep = (
        ty.isin([1, 2]) | ty.isin(list(SIMPLE_TYPES)) | ty.isin(list(KEEPER_TYPES)) | shot
        | ((ty == 4) & (oc == 0)) | ((ty == 61) & (oc == 0))
    )
    a = e.loc[keep, NEED].copy()
    ty, oc = a.typeId, a.outcome
    shot = ty.isin(list(core.SHOTS)); own_goal = (ty == 16) & a.q_own_goal
    a['type'] = 'non_action'
    p = ty.isin([1, 2]); a.loc[p, 'type'] = _pass_type(a[p])
    for k, v in SIMPLE_TYPES.items():
        a.loc[ty == k, 'type'] = v
    for k, v in KEEPER_TYPES.items():
        a.loc[(ty == k) & a.is_gk, 'type'] = v
    a.loc[(ty == 10) & ~a.is_gk, 'type'] = 'shot_block'
    a.loc[(ty.isin([11, 41, 52, 54, 59])) & ~a.is_gk, 'type'] = 'clearance'  # rare outfield 'keeper' events
    a.loc[shot, 'type'] = np.select([a.q_penalty[shot], a.q_direct_fk[shot]], ['shot_penalty', 'shot_freekick'], 'shot')
    a.loc[ty == 4, 'type'] = 'foul'
    a.loc[ty == 61, 'type'] = 'bad_touch'
    a.loc[own_goal, 'type'] = 'bad_touch'
    # results
    a['result'] = np.where(oc == 1, 'success', 'fail')
    a.loc[ty == 2, 'result'] = 'offside'
    a.loc[shot, 'result'] = np.where((ty[shot] == 16), 'success', 'fail')
    a.loc[own_goal, 'result'] = 'owngoal'
    a.loc[ty.isin([8, 49, 74]) | (a.type == 'shot_block'), 'result'] = 'success'
    a.loc[ty.isin([4, 61]), 'result'] = 'fail'
    # end points
    a['end_x'] = a.x; a['end_y'] = a.y
    a.loc[p, 'end_x'] = a.q_end_x[p]; a.loc[p, 'end_y'] = a.q_end_y[p]
    s = shot & ~own_goal
    blk = s & a.q_blocked & a.q_blocked_x.notna()
    on_line = s & ~a.q_blocked & a.q_goal_mouth_y.notna()
    a.loc[on_line, 'end_x'] = 100.0; a.loc[on_line, 'end_y'] = a.q_goal_mouth_y[on_line]
    a.loc[blk, 'end_x'] = a.q_blocked_x[blk]; a.loc[blk, 'end_y'] = a.q_blocked_y[blk]
    a[['end_x', 'end_y']] = a[['end_x', 'end_y']].fillna(a[['x', 'y']].set_axis(['end_x', 'end_y'], axis=1)).clip(0, 100)
    a['bodypart'] = _bodypart(a)
    return a


def merge_aerial_pairs(a, max_gap=3):
    """Aerial duels: Opta logs two simultaneous type-44 events (winner outcome 1, loser 0). Keep the winner's row,
    record the loser on it and drop the loser's row. Returns (actions without the losers' rows, order key (_ord)
    for the kept winners, number of pairs)."""
    a['duel_loser_id'] = None; a['duel_loser'] = None; a['duel_loser_team'] = None
    ae = a[a.typeId == 44]
    idx, mid, team, res = ae.index.values, ae.match_id.values, ae.contestantId.values, ae.result.values
    drop, ordk = [], {}
    i = 0
    while i < len(idx) - 1:
        if idx[i + 1] - idx[i] <= max_gap and mid[i] == mid[i + 1] and team[i] != team[i + 1] and res[i] != res[i + 1]:
            w, l = (i, i + 1) if res[i] == 'success' else (i + 1, i)
            a.at[idx[w], 'duel_loser_id'] = a.at[idx[l], 'playerId']
            a.at[idx[w], 'duel_loser'] = a.at[idx[l], 'playerName']
            a.at[idx[w], 'duel_loser_team'] = a.at[idx[l], 'contestantId']
            drop.append(idx[l]); ordk[idx[w]] = float(min(idx[i], idx[i + 1]))
            i += 2
        else:
            i += 1
    return a.drop(index=drop), pd.Series(ordk, dtype=float), len(drop)


def attach_cards(e, a, look_back=15):
    """Card events -> result yellow_card / red_card on the receiver's own foul in the preceding `look_back` events."""
    pos = pd.Series(np.arange(len(e)), index=e.index)
    foul_rows = e.index[(e.typeId == 4) & (e.outcome == 0)]
    fouls_by_player = {}
    for i in foul_rows:
        fouls_by_player.setdefault((e.at[i, 'match_id'], e.at[i, 'playerId']), []).append(i)
    n_hit = 0
    cards = e[(e.typeId == 17) & e.playerId.notna()]
    for i, r in cards.iterrows():
        cand = [j for j in fouls_by_player.get((r.match_id, r.playerId), []) if 0 < pos[i] - pos[j] <= look_back]
        if not cand:
            continue
        j = cand[-1]; n_hit += 1
        a.at[j, 'result'] = 'red_card' if (r.q_red or r.q_second_yellow) else 'yellow_card'
    return n_hit, len(cards)


def carry_actions(c, e):
    """core.build_carries output -> carry actions (placed before the touch they end at)."""
    a = pd.DataFrame(index=c.index)
    end = e.loc[c.index]
    a['match_id'] = c.match_id; a['periodId'] = end.periodId; a['t'] = end.t - c.dt.round().astype(int)
    a['event_id'] = np.nan; a['typeId'] = 0
    for k in ['contestantId', 'team', 'opp', 'is_home', 'playerId', 'playerName', 'role', 'is_gk', 'gd', 'men_diff']:
        a[k] = end[k]
    a['type'] = 'carry'; a['result'] = 'success'; a['bodypart'] = 'foot'
    a['x'] = c.x; a['y'] = c.y; a['end_x'] = c.end_x; a['end_y'] = c.end_y
    a['poss_id'] = c.poss_id; a['seq_id'] = c.seq_id; a['own'] = True; a['phase'] = c.phase
    return a


def broken_lineups(ev):
    """Matches whose line-up / formation event lacks players (q30) or slots (q131) - core.formation_slots cannot read
    them. Known case: Belenenses - Benfica, 27 Nov 2021 (Belenenses started with nine, abandoned at 7-0)."""
    x = ev[ev.typeId.isin([34, 40])]
    bad = set()
    for mid, q in zip(x.match_id, x.qualifier):
        d = {int(z['qualifierId']): z['value'] for z in q}
        if not d.get(30) or not d.get(131):
            bad.add(mid)
    return bad


def build_actions(season_dir):
    """One league season folder -> dict(actions, segments, matches, stats)."""
    # memory: the device has ~3 GB; a full season peaked at 3.9 GB when everything stayed alive -> free as we go
    ev, ms = gm_io.load_season(season_dir)
    bad = broken_lineups(ev)
    if bad:
        ev = ev[~ev.match_id.isin(bad)].reset_index(drop=True); ms = ms[~ms.match_id.isin(bad)].reset_index(drop=True)
    e = core.prepare_events(ev, ms)
    e, roles = core.add_roles(e, ev)
    seg = core.slot_segments(ev, roles)
    xq = _extra_qualifiers(ev).set_index('id')
    del ev; gc.collect()
    for k in xq.columns:
        e[k] = e['id'].map(xq[k])
    del xq
    e.index = pd.RangeIndex(len(e))
    n_events = len(e)
    t, s = core.build_sequences(e)
    del s
    seq_cols = t[['poss_id', 'seq_id', 'own', 'phase', 'set_piece']]
    c = core.build_carries(t)
    del t; gc.collect()
    xg = core.fit_xg(e).xg
    a = event_actions(e)
    hits, n_cards = attach_cards(e, a)
    a, duel_ord, n_pairs = merge_aerial_pairs(a)
    for k in seq_cols.columns:
        a[k] = seq_cols[k].reindex(a.index)
    a['big_chance'] = a.q_big_chance
    a['xg_proxy'] = xg.reindex(a.index)
    a['event_id'] = a['id']
    ca = carry_actions(c, e)
    del e, c, seq_cols; gc.collect()
    a['_ord'] = a.index.astype(float); ca['_ord'] = ca.index.astype(float) - 0.5
    a.loc[duel_ord.index, '_ord'] = duel_ord.values
    out = pd.concat([a, ca], ignore_index=True).sort_values('_ord', kind='stable').reset_index(drop=True)
    out = out.rename(columns={'contestantId': 'team_id', 'playerId': 'player_id', 'playerName': 'player'})
    out['role_group'] = out.role.map(role_group)
    out = out[COLS]
    out['action_id'] = out.groupby('match_id').cumcount()
    seg['role_group'] = seg.role.map(role_group)
    stats = dict(excluded_matches=sorted(bad), aerial_pairs_merged=n_pairs, events=n_events, actions=len(out), carries=len(ca), cards=n_cards, cards_linked=hits,
                 no_role=int(out.role_group.isna().sum()))
    return dict(actions=out, segments=seg, matches=ms, stats=stats)
