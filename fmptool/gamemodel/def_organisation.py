"""Part 3 - defensive organisation: how a team defends opponent possessions that are not transitions. Metrics for any
TEAM (league context: every table covers all teams), plotly figures and the report chapter (one chapter filling part
3: its sections become the 3.x subsections of gr.REPORT_STRUCTURE). Built subsection by subsection: 3.1 High Press,
3.2 Mid Block, 3.3 Low Block so far; 3.4 Duels and Discipline follows.

Assumptions (draft, 7 Dec 2026):
- 'team' is always the DEFENDING team, 'opp' the team in possession. Every opponent possession that is not a set piece
  (Part 5) and not in the opponent's 10 s transition window (gc.ATT_TRANS_S: the first 10 s after the defending team
  lost the ball = Part 4) belongs to Part 3.
- The three defensive phases follow where the OPPONENT has the ball, mirroring part 1: opponent build-up (own third) =
  high press, opponent progression (middle third) = mid block, opponent final third = low block. No tracking data:
  'high press' means the ball was in the opponent's third, not that the defending block was high.
- Spell = consecutive opponent touches in one third within one sequence (the part-1 episode, seen from the defending
  side). A build-up spell ends in one of: got out (the next opponent touch is in the middle / final third; 'long ball'
  when the last touch in the third was an Opta long ball), won (the opponent's sequence ends with a turnover there, i.e.
  the defending team gains control), stoppage (ball out, foul, period end), other (e.g. a shot from the own third).
- 'Won' counts where the possession ended, not where the defending team collected it: a forced long ball won in
  midfield is a win in the high-press phase. The regain point (the defending team's first touch, att_transition) is
  shown separately.
- Opponent-adjusted metrics ('vs their own average'): for each spell, the outcome minus the same opponent's rate in
  all its matches; the team value is the mean over its spells (schedule effect removed, the opponent's own matches vs
  the team are included in its average).
- Zone PPDA: opponent passes in their own third / the defending team's tackles, interceptions, challenges and fouls
  committed in the same zone (defender frame x >= 66.7), organised play only. A defensive action that wins the ball
  starts the defending team's own sequence, so actions are attached to the opponent sequence they end.
- Reliability (as for the club platform): odd vs even game weeks, Pearson r between the halves corrected to a full
  season with Spearman-Brown, projected to 36 matches; >= 0.7 reliable, 0.5-0.7 indicative, < 0.5 noisy."""
from __future__ import annotations
import sys
import numpy as np, pandas as pd
from fmptool.gamemodel import core as gc
from fmptool.gamemodel import buildup as bu
from fmptool.gamemodel import progression as pg
from fmptool.gamemodel import finishing as fn
from fmptool.gamemodel import att_transition as tr

C, _layout = bu.C, pg._layout
STATES = fn.STATES
THIRDS = tr.THIRDS
PHASES = {'build_up': 'high', 'progression': 'mid', 'finishing': 'low'}     # opponent phase -> defensive phase
RESTART_STARTS = ('goal_kick', 'keeper')       # 'restart' spell = first spell of a possession that began this way
OUTCOMES = {   # how a spell ends, per defensive phase (opponent's view: got out / through = the next third)
    'high': ['got out (pass / carry)', 'got out (long ball)', 'won', 'stoppage', 'other'],
    'mid': ['got through', 'forced back', 'won', 'stoppage', 'other'],
    'low': ['shot', 'won', 'stoppage', 'pushed out', 'other'],
}
SPELL_OUT = OUTCOMES['high']
OUT_COL = {'got out (pass / carry)': C['blue'], 'got out (long ball)': '#7fb0e8', 'got through': C['blue'],
           'forced back': '#7fb0e8', 'shot': C['red'], 'pushed out': '#7fb0e8', 'won': C['aqua'],
           'stoppage': C['orange'], 'other': '#7b5ea7'}
OUT_SHORT = {'got out (pass / carry)': 'pass / carry', 'got out (long ball)': 'long ball'}
SPELL_GREY = ['#52514e', '#898781', '#b4b3ad', '#d6d5cf', '#ecebe6']                      # by position in OUTCOMES
_LIGHT = {'#7fb0e8', '#d6d5cf', '#ecebe6', '#b4b3ad'}                                     # dark text on these
LABEL_MIN = 15.0                # stacked-bar segments narrower than this (%) are named after the bar, not inside
STATE_MIN_PTS, STATE_MIN_Z = tr.STATE_MIN_PTS, tr.STATE_MIN_Z
REL_GOOD, REL_OK = 0.7, 0.5     # reliability bands (full-season corrected r): reliable / indicative / noisy
MIN_N_REL = 13                  # matches per team behind the 'now' reliability; projection to 36 matches
_CACHE = {}
_flag = lambda s: s.fillna(False).astype(bool)


def _cached(name, D, f):
    hit = _CACHE.get(name)
    if hit is not None and hit[0] is D['touches']: return hit[1]
    out = f(); _CACHE[name] = (D['touches'], out); return out


# ------------------------------------------------------------------ spells (one row per opponent spell in a third)
def opponent_spells(D):
    """One row per opponent organised spell (every team as defender): consecutive opponent touches in one third within
    one sequence, set pieces and the opponent's 10 s transition window left out. Columns: team (defending), opp (in
    possession), phase (build_up / progression / finishing), dphase (high / mid / low), match_id, seq_id, start_type,
    restart (first spell of a goal-kick / keeper possession), t0 / t1, x / y of the first touch (possessor frame),
    state (defending team's game state), n_touch, next_phase, outcome (SPELL_OUT), exit, won, and for spells that were
    won the regain (regain_seq, x_reg / y_reg in the defender frame, regain_type, regain_player, regain_role, box,
    n_shots, xg within 10 s from att_transition)."""
    def run():
        t, s = D['touches'], D['seqs']
        org = t[~_flag(t.set_piece) & ~t.transition]
        o = org[org.own & org.phase.isin(PHASES)].copy()
        o['sp'] = ((o.seq_id != o.seq_id.shift()) | (o.phase != o.phase.shift())).cumsum()
        ok = (o.typeId == 1) & (o.outcome == 1); cr = (o.typeId == 1) & _flag(o.q_cross)
        o['in_box'] = pg._in_box(o.x, o.y) | (ok & pg._in_box(o.q_end_x, o.q_end_y))
        o['cross'], o['cross_ok'] = cr, cr & ok
        g = o.groupby('sp'); first, last = g.head(1).set_index('sp'), g.tail(1).set_index('sp')
        sp = pd.DataFrame({
            'match_id': first.match_id, 'seq_id': first.seq_id, 'team': first.opp, 'opp': first.team,
            'phase': first.phase, 'start_type': first.start_type, 't0': first.tsec, 't1': last.tsec,
            'x': first.x, 'y': first.y, 'gd': -first.gd, 'n_touch': g.size(),
            'last_long': (last.typeId == 1) & _flag(last.q_long_ball), 'last_player': last.playerName,
            'last_type': last.typeId, 'last_through': (last.typeId == 1) & _flag(last.q_through_ball),
            'last_cross': (last.typeId == 1) & _flag(last.q_cross),
            'opp_box': g.in_box.any(), 'n_cross': g.cross.sum(), 'n_cross_ok': g.cross_ok.sum(),
        })
        sp['dphase'] = sp.phase.map(PHASES)
        same = sp.seq_id.shift(-1) == sp.seq_id
        sp['next_phase'] = sp.phase.shift(-1).where(same)
        sp['next_x'], sp['next_y'] = sp.x.shift(-1).where(same), sp.y.shift(-1).where(same)   # first touch after
        sp['restart'] = (sp.seq_id != sp.seq_id.shift()) & sp.start_type.isin(RESTART_STARTS)
        end = s.end_type.reindex(sp.seq_id).values; ends = ~same.values
        order = {'build_up': 0, 'progression': 1, 'finishing': 2}
        up = np.array([order.get(n, -1) > order[p] for n, p in zip(sp.next_phase, sp.phase)])
        sp['exit'] = up
        sp['won'] = ends & (end == 'turnover')
        sp['shot'] = ends & (end == 'shot')
        sp['back'] = np.array([-1 < order.get(n, -1) < order[p] for n, p in zip(sp.next_phase, sp.phase)])
        stop = ends & np.isin(end, ['stop_kept', 'stop_lost', 'period_end'])
        won, shot, back = sp.won.values, sp.shot.values, sp.back.values
        dp = sp.dphase.values
        sp['outcome'] = np.select(
            [(dp == 'high') & up & ~sp.last_long.values, (dp == 'high') & up, (dp == 'mid') & up, (dp == 'low') & shot,
             won, stop, (dp == 'mid') & back, (dp == 'low') & back],
            [*OUTCOMES['high'][:2], 'got through', 'shot', 'won', 'stoppage', 'forced back', 'pushed out'], 'other')
        sp['state'] = gc.state_label(sp.gd)
        # the regain that ended a won spell = the next sequence, if it is the defending team's open-play regain
        sid = s.index.to_series(); nxt = sid.shift(-1).where(s.match_id.shift(-1) == s.match_id)
        sp['regain_seq'] = sp.seq_id.map(nxt).where(sp.won)
        ep = tr.transition_episodes(D)
        cols = ['x_reg', 'y_reg', 'third', 'regain_type', 'regain_player', 'regain_role', 'box', 'n_shots', 'xg']
        ok = sp.regain_seq.map(ep.x_reg).notna() & (sp.regain_seq.map(ep.team) == sp.team)
        for c in cols: sp[c] = sp.regain_seq.map(ep[c]).where(ok)
        sp['third'] = pd.Categorical(sp.third, THIRDS)
        sp['press_regain'] = ok
        return sp
    return _cached('spells', D, run)


def press_regains(D):
    """Regains after an opponent build-up spell (high-press phase), every team: the won build-up spells whose next
    sequence is the defending team's open-play regain."""
    sp = opponent_spells(D); return sp[(sp.dphase == 'high') & sp.press_regain]


def zone_ppda_table(D):
    """Per defending team: opponent passes in their own third during organised possession / the team's defensive
    actions (ppda_table set: tackles, interceptions, challenges, fouls committed) in the same zone, organised play
    only. Actions are attached to the opponent sequence they end (a winning tackle starts the team's own sequence)."""
    def run():
        e, s = D['e'], D['seqs']
        S = s.reset_index()[['seq_id', 'match_id', 't0', 'team', 'start_type', 'set_piece']].sort_values('t0')
        S = S.rename(columns={'team': 'pteam'})

        def organised(df, poss_col, exact):
            df = pd.merge_asof(df.sort_values('tsec'), S, left_on='tsec', right_on='t0', by='match_id',
                               direction='backward', allow_exact_matches=exact)
            trans = (df.start_type == 'regain') & (df.tsec - df.t0 <= gc.ATT_TRANS_S)
            return df[(df.pteam == df[poss_col]) & ~_flag(df.set_piece) & ~trans]
        act = e[(e.typeId.isin([7, 8, 45]) | ((e.typeId == 4) & (e.outcome == 0))) & (e.x >= gc.THIRD2)]
        pas = e[(e.typeId == 1) & (e.x < gc.THIRD1)]
        a = organised(act[['match_id', 'team', 'opp', 'tsec']], 'opp', False).groupby('team').size()
        p = organised(pas[['match_id', 'team', 'opp', 'tsec']], 'team', True).groupby('opp').size()
        out = pd.DataFrame({'opp_passes': p, 'actions': a}).fillna(0)
        out['zone_ppda'] = out.opp_passes / out.actions.clip(lower=1)
        return out
    return _cached('zone_ppda', D, run)


def _vs_own_avg(df, col):
    """Mean over the team's spells of (value - the possessing opponent's own average across all its spells), x100."""
    v = df[col].astype(float); base = v.groupby(df.opp).mean()
    return (v - df.opp.map(base)).groupby(df.team).mean() * 100


# ------------------------------------------------------------------ league table
def team_table(D):
    """League context table: one row per defending team (3.1 high press, 3.2 mid block, 3.3 low block)."""
    sp = opponent_spells(D); b = sp[sp.dphase == 'high']; nm = fn._matches_per_team(D)
    pct = lambda m, base=b: m.groupby(base.team).mean() * 100
    rs, op = b[b.restart], b[~b.restart]
    t = D['touches']
    pa = t[t.own & (t.typeId == 1) & (t.phase == 'build_up')]
    pa = pd.DataFrame({'team': pa.opp, 'opp': pa.team, 'long': _flag(pa.q_long_ball)})
    pr = b[b.press_regain]
    out = pd.DataFrame({
        'spells_pm': b.groupby('team').size() / nm,
        'exit_pct': pct(b.exit), 'exit_vs_opp': _vs_own_avg(b, 'exit'),
        'exit_short_pct': pct(b.outcome == SPELL_OUT[0]), 'exit_long_pct': pct(b.outcome == SPELL_OUT[1]),
        'won_pct': pct(b.won), 'won_vs_opp': _vs_own_avg(b, 'won'), 'stop_pct': pct(b.outcome == 'stoppage'),
        'restart_exit_pct': pct(rs.exit, rs), 'restart_won_pct': pct(rs.won, rs),
        'open_exit_pct': pct(op.exit, op), 'open_won_pct': pct(op.won, op),
        'opp_long_pct': pa.long.groupby(pa.team).mean() * 100, 'long_vs_opp': _vs_own_avg(pa, 'long'),
        'press_regains_pm': pr.groupby('team').size() / nm, 'press_regain_height': pr.groupby('team').x_reg.mean(),
        **{f'press_regain_{k}_pct': pct(pr.third == k, pr) for k in THIRDS},
        'press_regain_box_pct': pct(_flag(pr.box), pr), 'press_regain_shot_pct': pct(pr.n_shots > 0, pr),
        'zone_ppda': zone_ppda_table(D).zone_ppda,
    })
    pp = gc.ppda_table(D['e']).groupby('team')[['opp_passes', 'def_actions']].sum()
    out['ppda'] = pp.opp_passes / pp.def_actions.clip(lower=1)
    # 3.2 mid block: opponent spells in the middle third
    m = sp[sp.dphase == 'mid']; th = final_third_entries(D); mr = m[m.press_regain]
    ln = th.lane.astype(str)
    out = out.assign(
        mid_spells_pm=m.groupby('team').size() / nm,
        through_pct=pct(m.exit, m), through_vs_opp=_vs_own_avg(m, 'exit'), through_pm=m.exit.groupby(m.team).sum() / nm,
        back_pct=pct(m.back, m), back_vs_opp=_vs_own_avg(m, 'back'),
        mid_won_pct=pct(m.won, m), mid_won_vs_opp=_vs_own_avg(m, 'won'), mid_stop_pct=pct(m.outcome == 'stoppage', m),
        **{f'entry_{_lane_key(k)}_pct': pct(ln == k, th) for k in gc.LANES},
        entry_wide_pct=pct(ln.isin(['R wing', 'L wing']), th),     # entry_centre_pct = the lane column
        entry_long_pct=pct(th.last_long, th),
        mid_regains_pm=mr.groupby('team').size() / nm,
        mid_regain_tkl_int_pct=pct(mr.regain_type.isin(['tackle', 'interception']), mr),
    )
    # 3.3 low block: opponent spells in the defending team's third, organised open-play shots conceded
    lo = sp[sp.dphase == 'low']; os_ = organised_shots(D); g = os_.groupby('opp')
    cr = sp.groupby('team')[['n_cross', 'n_cross_ok']].sum()
    out = out.assign(
        low_spells_pm=lo.groupby('team').size() / nm,
        box_spells_pm=lo.opp_box.groupby(lo.team).sum() / nm, box_spell_pct=pct(lo.opp_box, lo),
        box_vs_opp=_vs_own_avg(lo, 'opp_box'),
        low_shot_pct=pct(lo.shot, lo), low_won_pct=pct(lo.won, lo), low_out_pct=pct(lo.back, lo),
        org_shots_pm=g.size() / nm, org_xg_pm=g.xg.sum() / nm, org_xg_per_shot=g.xg.mean(),
        org_goals_pm=g.goal.sum() / nm, org_big_chance_pct=g.big_chance.mean() * 100,
        org_shots_in_box_pct=g.in_box.mean() * 100, org_header_pct=g.header.mean() * 100,
        crosses_pm=cr.n_cross / nm, cross_ok_pct=cr.n_cross_ok / cr.n_cross.clip(lower=1) * 100,
    )
    # 3.4 duels and discipline: the team's own events in organised opponent possession, volumes per 100 opponent touches
    du = duel_events(D); gd_ = lambda m: du[m].groupby('team').size()
    ot = D['touches']; ot = ot[ot.own & ~_flag(ot.set_piece) & ~ot.transition].groupby('opp').size()
    p100 = lambda v: v / ot * 100
    tk, ch = gd_(du.typeId == 7), gd_(du.typeId == 45)
    aw, al = gd_((du.typeId == 44) & (du.outcome == 1)), gd_((du.typeId == 44) & (du.outcome == 0))
    fo, fo3 = gd_(du.foul), gd_(du.foul & (du.x < gc.THIRD1))
    out = out.assign(
        duel_win_pct=tk / (tk + ch) * 100, tackles_p100=p100(tk), dribbled_p100=p100(ch),
        interceptions_p100=p100(gd_(du.typeId.isin([8, 74]))), recoveries_p100=p100(gd_(du.typeId == 49)),
        clearances_p100=p100(gd_(du.typeId == 12)), aerial_win_pct=aw / (aw + al) * 100, aerials_p100=p100(aw + al),
        fouls_p100=p100(fo), fouls_own_third_pm=fo3 / nm, fouls_per_duel=fo / (tk + ch),
        cards_pm=D['e'][D['e'].typeId == 17].groupby('team').size().reindex(nm.index).fillna(0) / nm,
    )
    return out.astype(float).reindex(nm.index.sort_values())


def duel_events(D):
    """The defending team's duels and defensive events in organised opponent possession (every team): tackles (7),
    dribbled past (challenge, 45), interceptions (8) and blocked passes (74), ball recoveries (49), clearances (12),
    aerial duels (44, outcome 1 = won) and fouls committed (4, outcome 0; foul = True). Each event is attached to the
    opponent sequence it happens in or ends (a winning tackle starts the team's own sequence); events in the
    opponent's 10 s transition window (part 4) or in set-piece sequences are left out. x in the team's own frame."""
    def run():
        e, s = D['e'], D['seqs']
        S = s.reset_index()[['seq_id', 'match_id', 't0', 'team', 'start_type', 'set_piece']].sort_values('t0')
        ev = e[e.typeId.isin([4, 7, 8, 12, 44, 45, 49, 74])][['match_id', 'team', 'opp', 'tsec', 'typeId', 'outcome',
                                                               'x', 'y', 'playerName', 'role', 'clock']]
        df = pd.merge_asof(ev.sort_values('tsec'), S.rename(columns={'team': 'pteam'}), left_on='tsec',
                           right_on='t0', by='match_id', direction='backward', allow_exact_matches=False)
        trans = (df.start_type == 'regain') & (df.tsec - df.t0 <= gc.ATT_TRANS_S)
        df = df[(df.pteam == df.opp) & ~_flag(df.set_piece) & ~trans].copy()
        df['foul'] = (df.typeId == 4) & (df.outcome == 0)
        return df[(df.typeId != 4) | df.foul]
    return _cached('duels', D, run)


def _lane_key(k): return k.lower().replace(' ', '_').replace('-', '_')


def final_third_entries(D):
    """Opponent middle-third spells that got through (every team as defender), with the first touch in the defending
    team's third in the DEFENDER frame (x_d, y_d: the team attacks left -> right, the entry is near x = 0) and its lane
    as seen by the defending team (R wing = the defending team's right)."""
    sp = opponent_spells(D); th = sp[(sp.dphase == 'mid') & sp.exit].copy()
    th['x_d'], th['y_d'] = 100 - th.next_x, 100 - th.next_y
    th['lane'] = pd.Categorical(np.asarray(gc.lane(th.y_d.values)).astype(str), gc.LANES)
    return th


def organised_shots(D):
    """Open-play shots in organised opponent possession (build-up / progression / finishing phase of the shooting
    team: not its 10 s transition window, no set piece); `opp` = the defending team. Adds in_box, header,
    big_chance and the shot point in the defender frame (x_d, y_d)."""
    def run():
        ops = fn._open_play_shots(D); s = ops[ops.t_phase.isin(PHASES)].copy()
        s['in_box'] = pg._in_box(s.x, s.y); s['header'] = _flag(s.q_head); s['big_chance'] = _flag(s.q_big_chance)
        s['x_d'], s['y_d'] = 100 - s.x, 100 - s.y
        return s
    return _cached('org_shots', D, run)


METRIC_LABELS = {
    'spells_pm': 'Opponent build-up spells per match (organised, own third)',
    'exit_pct': '% of opponent build-up spells that get out of their third',
    'exit_vs_opp': 'Getting out vs the opponents\' own average (points; < 0 = fewer than they usually manage)',
    'exit_short_pct': '% of opponent build-up spells: got out by a pass or carry',
    'exit_long_pct': '% of opponent build-up spells: got out by a long ball',
    'won_pct': '% of opponent build-up spells won (possession ends there)',
    'won_vs_opp': 'Build-up spells won vs the opponents\' own average (points)',
    'stop_pct': '% of opponent build-up spells ending in a stoppage',
    'restart_exit_pct': '% getting out after a goal kick / keeper restart',
    'restart_won_pct': '% won after a goal kick / keeper restart',
    'open_exit_pct': '% getting out in other build-up spells',
    'open_won_pct': '% won in other build-up spells',
    'opp_long_pct': '% of opponent build-up passes that are long balls',
    'long_vs_opp': 'Opponent long-ball share vs their own average (points)',
    'press_regains_pm': 'Regains after an opponent build-up spell, per match',
    'press_regain_height': 'Average height of those regains (Opta x, defending team frame)',
    **{f'press_regain_{k}_pct': f'% of those regains in the defending team\'s {k} third' for k in THIRDS},
    'press_regain_box_pct': '% of those regains reaching the box within 10 s',
    'press_regain_shot_pct': '% of those regains with a shot within 10 s',
    'zone_ppda': 'Zone PPDA: opponent passes in their own third per defensive action there (organised play)',
    'ppda': 'PPDA (standard: opponent passes in their own 60% per defensive action at x >= 40)',
    'mid_spells_pm': 'Opponent spells in the middle third per match (organised)',
    'through_pct': '% of opponent middle-third spells that get into the defending team\'s third',
    'through_vs_opp': 'Getting through vs the opponents\' own average (points)',
    'through_pm': 'Opponent entries into the defending team\'s third per match (from a middle-third spell)',
    'back_pct': '% of opponent middle-third spells forced back into their own third',
    'back_vs_opp': 'Forced back vs the opponents\' own average (points)',
    'mid_won_pct': '% of opponent middle-third spells won (possession ends there)',
    'mid_won_vs_opp': 'Middle-third spells won vs the opponents\' own average (points)',
    'mid_stop_pct': '% of opponent middle-third spells ending in a stoppage',
    **{f'entry_{_lane_key(k)}_pct': f'% of entries into the defending team\'s third in its {k} lane'
       for k in gc.LANES},
    'entry_wide_pct': '% of entries in the two wide lanes',
    'entry_long_pct': '% of entries from a long ball',
    'mid_regains_pm': 'Regains after an opponent middle-third spell, per match',
    'mid_regain_tkl_int_pct': '% of those regains by a tackle or interception',
    'low_spells_pm': 'Opponent spells in the defending team\'s third per match (organised)',
    'box_spells_pm': 'Opponent spells reaching the box per match (touch there or completed pass into it)',
    'box_spell_pct': '% of opponent spells in the defending team\'s third reaching the box',
    'box_vs_opp': 'Reaching the box vs the opponents\' own average (points)',
    'low_shot_pct': '% of opponent spells in the defending team\'s third ending in a shot',
    'low_won_pct': '% of opponent spells in the defending team\'s third won',
    'low_out_pct': '% of opponent spells in the defending team\'s third pushed back to the middle third',
    'org_shots_pm': 'Open-play shots conceded per match, organised opponent possession',
    'org_xg_pm': 'Open-play xG conceded per match, organised opponent possession',
    'org_xg_per_shot': 'xG per shot conceded, organised opponent possession',
    'org_goals_pm': 'Open-play goals conceded per match, organised opponent possession',
    'org_big_chance_pct': '% of those shots that are Opta big chances',
    'org_shots_in_box_pct': '% of those shots from inside the box', 'org_header_pct': '% of those shots headed',
    'crosses_pm': 'Opponent open-play crosses per match (organised)', 'cross_ok_pct': '% of those crosses completed',
    'duel_win_pct': '% of defensive ground duels won (tackles / (tackles + dribbled past))',
    'tackles_p100': 'Tackles per 100 opponent touches (organised play)',
    'dribbled_p100': 'Times dribbled past per 100 opponent touches',
    'interceptions_p100': 'Interceptions and blocked passes per 100 opponent touches',
    'recoveries_p100': 'Ball recoveries per 100 opponent touches',
    'clearances_p100': 'Clearances per 100 opponent touches',
    'aerial_win_pct': '% of aerial duels won (organised opponent possession)',
    'aerials_p100': 'Aerial duels per 100 opponent touches',
    'fouls_p100': 'Fouls committed per 100 opponent touches',
    'fouls_own_third_pm': 'Fouls committed in the own third per match',
    'fouls_per_duel': 'Fouls committed per defensive ground duel', 'cards_pm': 'Cards per match (all phases)',
}
METRIC_DIRECTION = {    # +1 higher is better for the defending team, -1 lower is better, 0 style
    'spells_pm': 0, 'exit_pct': -1, 'exit_vs_opp': -1, 'exit_short_pct': -1, 'exit_long_pct': 0, 'won_pct': 1,
    'won_vs_opp': 1, 'stop_pct': 0, 'restart_exit_pct': -1, 'restart_won_pct': 1, 'open_exit_pct': -1,
    'open_won_pct': 1, 'opp_long_pct': 0, 'long_vs_opp': 0, 'press_regains_pm': 1, 'press_regain_height': 0,
    **{f'press_regain_{k}_pct': 0 for k in THIRDS}, 'press_regain_box_pct': 1, 'press_regain_shot_pct': 1,
    'zone_ppda': 0, 'ppda': 0,
    'mid_spells_pm': 0, 'through_pct': -1, 'through_vs_opp': -1, 'through_pm': -1, 'back_pct': 0, 'back_vs_opp': 0,
    'mid_won_pct': 1, 'mid_won_vs_opp': 1, 'mid_stop_pct': 0, **{f'entry_{_lane_key(k)}_pct': 0 for k in gc.LANES},
    'entry_wide_pct': 0, 'entry_long_pct': 0, 'mid_regains_pm': 1,
    'mid_regain_tkl_int_pct': 0,
    'low_spells_pm': -1, 'box_spells_pm': -1, 'box_spell_pct': -1, 'box_vs_opp': -1, 'low_shot_pct': -1,
    'low_won_pct': 1, 'low_out_pct': 0, 'org_shots_pm': -1, 'org_xg_pm': -1, 'org_xg_per_shot': -1,
    'org_goals_pm': -1, 'org_big_chance_pct': -1, 'org_shots_in_box_pct': 0, 'org_header_pct': 0, 'crosses_pm': 0,
    'cross_ok_pct': -1,
    'duel_win_pct': 1, 'tackles_p100': 0, 'dribbled_p100': -1, 'interceptions_p100': 0, 'recoveries_p100': 0,
    'clearances_p100': 0, 'aerial_win_pct': 1, 'aerials_p100': 0, 'fouls_p100': 0, 'fouls_own_third_pm': -1,
    'fouls_per_duel': 0, 'cards_pm': -1,
}


def _register():
    from fmptool.gamemodel import report as gr
    for k, v in METRIC_DIRECTION.items(): gr.METRIC_DIRECTION.setdefault(k, v)


_register()


def with_rank(tab, team, rel=None):
    """Metric, team value, league average, rank (1 = highest value) and, with rel, the reliability band."""
    out = bu.with_rank(tab, team, labels=METRIC_LABELS)
    if rel is not None:
        out['reliability'] = [f'{_band(rel.at[c, "r_full"])} ({rel.at[c, "r_full"]:.2f})' if c in rel.index else ''
                              for c in out.index]
    return out


# ------------------------------------------------------------------ reliability (odd vs even game weeks)
def _sub(D, ids):
    return {k: (v[v.match_id.isin(ids)] if isinstance(v, pd.DataFrame) and 'match_id' in v else v)
            for k, v in D.items()}


def reliability(D, table=None, n_target=36):
    """Per metric of team_table: Pearson r between odd and even game weeks across teams, corrected to the full
    sample (Spearman-Brown, r_full) and projected to n_target matches (r_proj). Same rule as the club platform."""
    def run():
        f = table or team_table
        saved = {m: dict(m._CACHE) for m in (sys.modules[__name__], tr, fn)}
        M = D['matches']; wk = sorted(M.week.unique())
        ids = lambda w: set(M[M.week.isin(w)].match_id)
        O, E = f(_sub(D, ids(wk[0::2]))), f(_sub(D, ids(wk[1::2])))
        n = float(fn._matches_per_team(D).median()); k = n_target / n; rows = {}
        for c in O.columns:
            a, b = O[c], E[c].reindex(O.index); m = a.notna() & b.notna()
            r = np.corrcoef(a[m], b[m])[0, 1] if m.sum() > 4 else np.nan
            rf = 2 * r / (1 + r) if r > -1 else np.nan
            rp = k * max(rf, 0) / (1 + (k - 1) * max(rf, 0)) if pd.notna(rf) else np.nan
            rows[c] = dict(r_full=round(rf, 2), r_proj=round(rp, 2), band=_band(rf))
        for m, c in saved.items(): m._CACHE.clear(); m._CACHE.update(c)       # keep the full-season caches
        return pd.DataFrame(rows).T
    return _cached('reliability', D, run)


def _band(r):
    return 'reliable' if r >= REL_GOOD else 'indicative' if r >= REL_OK else 'noisy'


# ------------------------------------------------------------------ splits and player tables
def outcome_mix(b, by=None, order=SPELL_OUT):
    """% of spells per outcome (OUTCOMES[...]), optionally per group."""
    if by is None: return (b.outcome.value_counts(normalize=True) * 100).reindex(order).fillna(0)
    return (pd.crosstab(b[by], b.outcome, normalize='index') * 100).reindex(columns=order, fill_value=0)


def state_splits(D, team, cols=('exit', 'won'), dphase='high'):
    """Each game state vs the team's other states: share of spells with each flag in `cols` (e.g. exit, won, opp_box,
    shot), difference in points, z of a two-proportion test (pooled), the league share in the same state and the
    league's own difference between that state and the others; flag = >= STATE_MIN_PTS points and |z| >= STATE_MIN_Z
    (as in att_transition.state_splits)."""
    sp = opponent_spells(D); lg = sp[sp.dphase == dphase]; x = lg[lg.team == team]; rows = []
    for st in STATES:
        a, b = x[x.state == st], x[x.state != st]
        if not len(a) or not len(b): continue
        for c in cols:
            p1, p2, p = a[c].mean(), b[c].mean(), x[c].mean()
            se = np.sqrt(p * (1 - p) * (1 / len(a) + 1 / len(b))) if 0 < p < 1 else np.nan
            ol = lg[(lg.state == st)]; olo = lg[lg.state != st]
            rows.append(dict(state=st, metric=c, n=len(a), share=p1 * 100, other_states=p2 * 100,
                             diff=(p1 - p2) * 100, z=(p1 - p2) / se if se else np.nan,
                             league_same_state=ol[c].mean() * 100, league_diff=(ol[c].mean() - olo[c].mean()) * 100))
    out = pd.DataFrame(rows)
    out['flag'] = (out['diff'].abs() >= STATE_MIN_PTS) & (out.z.abs() >= STATE_MIN_Z)
    return out.round(2)


STATE_COLS = {'high': ('exit', 'won'), 'mid': ('exit', 'back'), 'low': ('opp_box', 'shot')}
_STATE_WORD = {('high', 'exit'): 'get out', ('high', 'won'): 'won', ('mid', 'exit'): 'get through',
               ('mid', 'back'): 'forced back', ('low', 'opp_box'): 'reach the box', ('low', 'shot'): 'shot'}


def _state_text(D, team, dphase='high'):
    """'winning: get out 62% (other states 53%, n=265; league: +5 points in the same state)' for the flagged splits,
    '; '-joined."""
    sp = state_splits(D, team, STATE_COLS[dphase], dphase); f = sp[sp.flag]
    if f.empty: return 'no clear differences between game states'
    return '; '.join(f'{r.state}: {_STATE_WORD[(dphase, r.metric)]} {r.share:.0f}% (other states '
                     f'{r.other_states:.0f}%, n={int(r.n)}; league: {r.league_diff:+.0f} points in the same state)'
                     for r in f.itertuples())


def press_regainers(D, team, min_minutes=270):
    """Per player: regains after an opponent build-up spell (first own touch), per 90, and by type."""
    x = press_regains(D); x = x[x.team == team]
    out = pd.DataFrame({'minutes': fn._minutes(D, team)})
    out['regains'] = x.groupby('regain_player').size()
    for k in tr.TYPE_ORDER: out[k] = (x.regain_type == k).groupby(x.regain_player).sum()
    out = out.fillna(0); out['regains_p90'] = out.regains / out.minutes.clip(lower=1) * 90
    out['role'] = pg._main_role(D, team); out.index.name = 'player'
    out = out[(out.minutes >= min_minutes) & (out.regains > 0)].sort_values('regains_p90', ascending=False)
    out['minutes'] = out.minutes.round()
    return out[['role', 'minutes', 'regains', 'regains_p90'] + tr.TYPE_ORDER].round(2)


WIN_KINDS = {'aerial': ('Aerial duels won', lambda d: d.typeId == 44, lambda d: d.outcome == 1),
             'ground': ('Defensive ground duels won', lambda d: d.typeId.isin([7, 45]), lambda d: d.typeId == 7)}


def win_interval(D, team, kind='aerial', n_boot=2000, level=90, seed=0):
    """The team's duel win rate (WIN_KINDS) with a bootstrap interval over its matches (resampling whole matches),
    the league average of the other teams and whether the interval excludes it ('above' / 'below' / 'within'). A
    second check next to the reliability: a league-wide ranking can be noise (most teams near 50%) while one team is
    still clearly different from the average."""
    du = duel_events(D); _, sel, win = WIN_KINDS[kind]; d = du[sel(du)]
    x = d[d.team == team]; per = x.assign(w=win(x)).groupby('match_id').w.agg(['sum', 'size'])
    rng = np.random.default_rng(seed); i = rng.integers(0, len(per), (n_boot, len(per)))
    bs = per['sum'].values[i].sum(axis=1) / per['size'].values[i].sum(axis=1) * 100
    lo, hi = np.percentile(bs, [(100 - level) / 2, 100 - (100 - level) / 2])
    o = d[d.team != team]; lg = win(o).groupby(o.team).mean().mean() * 100
    return dict(value=win(x).mean() * 100, lo=lo, hi=hi, n=len(x), league=lg,
                verdict='above' if lo > lg else 'below' if hi < lg else 'within')


def duelists(D, team, min_minutes=270):
    """Per player (organised defence): ground duels won (tackles) and lost (dribbled past), aerials won / lost,
    interceptions, recoveries, fouls - totals, per 90 and win rates."""
    du = duel_events(D); x = du[du.team == team]; g = lambda m: x[m].groupby('playerName').size()
    out = pd.DataFrame({'minutes': fn._minutes(D, team)})
    out['duels_won'], out['dribbled'] = g(x.typeId == 7), g(x.typeId == 45)
    aer = x.typeId == 44
    out['aerials_won'], out['aerials_lost'] = g(aer & (x.outcome == 1)), g(aer & (x.outcome == 0))
    out['interceptions'], out['recoveries'], out['fouls'] = g(x.typeId.isin([8, 74])), g(x.typeId == 49), g(x.foul)
    out = out.fillna(0)
    out['duel_win_pct'] = out.duels_won / (out.duels_won + out.dribbled).replace(0, np.nan) * 100
    out['aerial_win_pct'] = out.aerials_won / (out.aerials_won + out.aerials_lost).replace(0, np.nan) * 100
    for c in ('duels_won', 'aerials_won', 'interceptions', 'recoveries', 'fouls'):
        out[f'{c}_p90'] = out[c] / out.minutes.clip(lower=1) * 90
    out['won_p90'] = out.duels_won_p90 + out.aerials_won_p90; out['won'] = out.duels_won + out.aerials_won
    out['role'] = pg._main_role(D, team); out.index.name = 'player'
    out = out[(out.minutes >= min_minutes) & (out.won > 0) & (out.role != 'goalkeeper')]
    out['minutes'] = out.minutes.round()
    return out.sort_values('won_p90', ascending=False)[
        ['role', 'minutes', 'won', 'won_p90', 'duels_won', 'duels_won_p90', 'dribbled', 'duel_win_pct', 'aerials_won',
         'aerials_won_p90', 'aerials_lost', 'aerial_win_pct', 'interceptions_p90', 'recoveries_p90', 'fouls_p90']
    ].round(2)


# ------------------------------------------------------------------ figures
EXIT_CORNERS = {'tr': 'Opponents get out often', 'bl': 'Opponents rarely get out', 'tl': 'Holds in open play',
                'br': 'Holds after restarts'}
PPDA_CORNERS = {'bl': 'Intense in both zones', 'tr': 'Engages little', 'tl': 'Engages in midfield',
                'br': 'Engages the build-up'}


def _scatter(D, team, x, y, xlab, ylab, title, sub, corners, logos=None, xfmt='.1f', yfmt='.1f'):
    fig = pg._league_scatter(team_table(D), team, x, y, xlab, ylab,
                             gc.titled(title) + f'<br><sup>{sub}dashed lines = league averages</sup>', xfmt=xfmt,
                             yfmt=yfmt, logos=logos)
    return fn._corner_pills(fig, corners)


def _fig_outcomes(D, team, dphase, groups, title, sub, height=380):
    """How opponent spells in one third end - team (colour) vs league (greys), one pair of 100% stacked horizontal
    bars per group (grouped y axis); segments >= LABEL_MIN labelled inside, narrower ones named after the bar."""
    import plotly.graph_objects as go
    sp = opponent_spells(D); b = sp[sp.dphase == dphase]; name = gc.display_name(team); order = OUTCOMES[dphase]
    rows = []
    for glab, m in groups(b):
        bt, bl = b[m & (b.team == team)], b[m]
        rows += [(glab, name, outcome_mix(bt, order=order), len(bt), 'team'),
                 (glab, 'League', outcome_mix(bl, order=order), len(bl), 'league')]
    rows = rows[::-1]                        # plotly draws the first row at the bottom
    y = [[r[0] for r in rows], [f'{r[1]} (n={r[3]})' if r[4] == 'team' else r[1] for r in rows]]
    short = lambda k: OUT_SHORT.get(k, k)
    fig = go.Figure()
    for i, k in enumerate(order):
        v = [r[2][k] for r in rows]; cols = [OUT_COL[k] if r[4] == 'team' else SPELL_GREY[i] for r in rows]
        fig.add_bar(y=y, x=v, orientation='h', name=k, marker=dict(color=cols, line=dict(color=C['surface'], width=1)),
                    text=[f'{short(k)} {a:.0f}%' if a >= LABEL_MIN else '' for a in v], textposition='inside',
                    insidetextanchor='middle',
                    textfont=dict(color=[C['ink'] if c in _LIGHT else 'white' for c in cols]),
                    hovertemplate='%{y}<br>' + k + ': %{x:.1f}%<extra></extra>', showlegend=False)
    small = [', '.join(f'{short(k)} {r[2][k]:.0f}%' for k in order if 0.5 <= r[2][k] < LABEL_MIN) for r in rows]
    fig.add_scatter(y=y, x=[101] * len(rows), mode='text', text=small, textposition='middle right',
                    textfont=dict(size=11, color=C['ink2']), showlegend=False, hoverinfo='skip', cliponaxis=False)
    return _layout(fig, gc.titled(title) + f'<br><sup>{sub} · narrow segments named after the bar</sup>',
                   height=height, barmode='stack', margin=dict(l=10, r=20),     # x beyond 100: room for the names
                   xaxis=dict(range=[0, 140], tickvals=list(range(0, 101, 20)), ticksuffix='%', gridcolor=C['grid']),
                   yaxis=dict(tickfont=dict(size=12)), uniformtext=dict(minsize=10, mode='hide'))


def fig_buildup_outcomes(D, team):
    """3.1 Q1: how opponent build-up spells end, after restarts and in other build-up."""
    return _fig_outcomes(
        D, team, 'high',
        lambda b: [('After a goal kick / keeper restart', b.restart), ('Other build-up', ~b.restart)],
        f'How opponent build-up ends against {gc.display_name(team)} (% of spells in their own third)',
        'spell = consecutive opponent touches in their own third, organised play · got out = next touch in the '
        'middle / final third (by a pass or carry, or a long ball) · won = the possession ends there (wherever the '
        'ball is collected)')


def fig_mid_outcomes(D, team):
    """3.2 Q1-Q2: how opponent middle-third spells end."""
    return _fig_outcomes(
        D, team, 'mid', lambda b: [('Middle third', b.team.notna())],
        f'How opponent spells in the middle third end against {gc.display_name(team)} (% of spells)',
        'got through = next opponent touch in the defending team\'s third · forced back = next touch back in their '
        'own third · won = the possession ends there', height=260)


def fig_low_outcomes(D, team):
    """3.3 Q4: how opponent spells in the defending team's third end."""
    return _fig_outcomes(
        D, team, 'low', lambda b: [('All spells', b.team.notna()), ('Spells reaching the box', b.opp_box)],
        f'How opponent spells in {gc.display_name(team)}\'s third end (% of spells)',
        'shot = the possession ends with a shot (open play) · pushed out = next opponent touch back in the middle '
        'third · won = the defending team gains control there')



def fig_exit_scatter(D, team, logos=None):
    """Q1 league scatter: opponents getting out in other build-up (x) vs after restarts (y)."""
    return _scatter(D, team, 'open_exit_pct', 'restart_exit_pct', '% of other build-up spells that get out',
                    '% getting out after a goal kick / keeper restart',
                    'How often opponents play out of their own third (one point per team)',
                    'lower = harder to play through · ', EXIT_CORNERS, logos)


def fig_long_ball_bars(D, team):
    """Q2: every team's opponents' long-ball share in build-up vs their own average (points); team in colour."""
    import plotly.graph_objects as go
    tt = team_table(D).sort_values('long_vs_opp'); names = [gc.display_name(i) for i in tt.index]
    col = [C['blue'] if i == team else '#c3c2b7' for i in tt.index]
    fig = go.Figure(go.Bar(y=names, x=tt.long_vs_opp, orientation='h', marker_color=col,
                           customdata=np.c_[tt.opp_long_pct], text=[f'{v:+.1f}' for v in tt.long_vs_opp],
                           textposition='outside', cliponaxis=False,
                           hovertemplate='%{y}<br>opponents\' long balls: %{customdata[0]:.1f}% of build-up passes<br>'
                                         '%{x:+.1f} points vs their own average<extra></extra>'))
    fig.add_vline(x=0, line=dict(color=C['ink2'], width=1))
    lim = float(tt.long_vs_opp.abs().max()) * 1.25
    return _layout(fig, gc.titled('Do opponents go long? Long-ball share of their build-up passes vs their own '
                                  'average')
                   + '<br><sup>points; > 0 = opponents play more long balls against this team than they usually do '
                     '(Opta long-ball flag, organised build-up passes)</sup>',
                   height=560, showlegend=False, xaxis=dict(range=[-lim, lim], gridcolor=C['grid'], title='points'),
                   margin=dict(l=10, r=30))


def press_sequences(D, team, after_s=3.0):
    """For every regain after an opponent build-up spell: the opponent's on-ball actions from the start of the spell
    to the regain, plus the team's first actions up to `after_s` s after it, in the defending team's frame (the team
    attacks left -> right, the opponent towards x = 0). Same format as bu.loss_sequences (click script)."""
    x = press_regains(D); x = x[x.team == team]
    t, c = D['touches'], D['carries']; lab = gc.match_labels(D['matches'], team); out = {}
    tm = t[t.match_id.isin(x.match_id.unique())]
    for sid, r in x.iterrows():
        rs = D['seqs'].loc[int(r.regain_seq)]
        w = tm[(tm.match_id == r.match_id) & (tm.tsec >= r.t0) & (tm.tsec <= rs.t0 + after_s)].sort_index()
        cw = c[(c.match_id == r.match_id) & (c.tsec >= r.t0) & (c.tsec < rs.t0 + after_s)]
        flip = lambda side, *v: [None if pd.isna(a) else round(float(100 - a if side == 'opp' else a), 1) for a in v]
        rows = []
        for _, e in w.iterrows():
            side = 'team' if e.team == team else 'opp'
            if e.typeId in (1, 2):
                x0, y0, x1, y1 = flip(side, e.x, e.y, e.q_end_x, e.q_end_y); kind, ok = 'pass', bool(e.outcome == 1)
                txt = (f'{e.playerName} pass' + (' (long ball)' if e.q_long_ball is True else '')
                       + ('' if ok else ' (not completed)'))
            else:
                x0, y0 = flip(side, e.x, e.y); x1 = y1 = None; kind, ok = 'other', bool(e.outcome == 1)
                txt = f'{e.playerName} {bu.ACTION_NAMES.get(e.typeId, "action")}'
            rows.append((e.tsec, dict(k=kind, side=side, x0=x0, y0=y0, x1=x1, y1=y1, ok=ok, txt=f'{e.clock} {txt}')))
        acts = [a for _, a in rows]
        for _, cr in cw.sort_values('tsec', ascending=False).iterrows():
            side = 'team' if cr.team == team else 'opp'
            x0, y0, x1, y1 = flip(side, cr.x, cr.y, cr.end_x, cr.end_y)
            pos = sum(1 for ts, _ in rows if ts <= cr.tsec + 1e-6)
            acts.insert(pos, dict(k='carry', side=side, x0=x0, y0=y0, x1=x1, y1=y1, ok=True,
                                  txt=f'{cr.clock} {cr.playerName} carry {cr.dist:.0f} m'))
        start = 'goal kick / keeper restart' if r.restart else 'build-up'
        out[str(sid)] = dict(title=f'{lab.get(r.match_id, "")} · {gc.display_name(r.opp)} {start} → won by '
                                   f'{r.regain_player} ({tr.TYPE_LABEL.get(r.regain_type, r.regain_type)}, '
                                   f'{r.third} third)', actions=acts)
    return out


def _register_script():
    """Click script for the press-regain map: the loss-replay script with its own hint (patched at runtime)."""
    from fmptool.common import plotting as gp
    if 'press_sequences' in gp.SCRIPTS: return
    old = "'Click a yellow / red dot to replay the sequence from the loss to the shot '"
    assert gp.LOSS_SEQUENCES_JS.count(old) == 1, 'plotting.LOSS_SEQUENCES_JS hint changed'
    gp.SCRIPTS['press_sequences'] = gp.LOSS_SEQUENCES_JS.replace(
        old, "'Click a dot to replay the opponent build-up up to the regain '")


def fig_press_regain_map(D, team):
    """Q3: where the team collects the ball after an opponent build-up spell (defending team's frame, attacking
    left -> right, so the opponent's third is on the right), coloured by regain type. Click a dot to replay."""
    from fmptool.common import plotting as gp
    _register_script()
    pr = press_regains(D); x = pr[pr.team == team]
    th = (x.third.value_counts(normalize=True) * 100).reindex(THIRDS).fillna(0)
    lg = (pr.third.value_counts(normalize=True) * 100).reindex(THIRDS).fillna(0)
    lab = gc.match_labels(D['matches'], team)
    fig = gp.plotly_pitch(title=gc.titled(
        f'{gc.display_name(team)}: where the ball is collected after an opponent build-up spell ({len(x)} regains)')
        + '<br><sup>attacking left → right (opponent\'s own third on the right) · own / middle / final third '
        + ' / '.join(f'{v:.0f}%' for v in th) + ' (league ' + ' / '.join(f'{v:.0f}%' for v in lg) + ') · '
        'click a dot to replay the build-up up to the regain</sup>', height=560)
    for k in tr.TYPE_ORDER:
        s = x[x.regain_type == k]
        if s.empty: continue
        hv = [f'{lab.get(m, "")} · {gc.display_name(o)}<br>{p} ({tr.TYPE_LABEL[k]})<br>'
              f'{"after a restart" if rs else "build-up"}{" · shot within 10 s" if n > 0 else ""}'
              '<br><i>click to replay</i>'
              for m, o, p, rs, n in zip(s.match_id, s.opp, s.regain_player, s.restart, s.n_shots)]
        gp.add_points(fig, s.x_reg, s.y_reg, tr.TYPE_COL[k], tr.TYPE_LABEL[k], hv, size=9)
        fig.data[-1].customdata = [str(i) for i in s.index]
    fig.update_layout(meta=dict(gm_js=['press_sequences'], seqs=press_sequences(D, team),
                                colors=dict(team=C['blue'], opp=C['ink'], shot=C['yellow'], goal=C['red'])),
                      legend=dict(orientation='h', y=-0.04))
    return fig


def fig_ppda_scatter(D, team, logos=None):
    """Q4: standard PPDA (x) vs zone PPDA in the opponent's third (y); lower = more intense on both axes."""
    return _scatter(D, team, 'ppda', 'zone_ppda', 'PPDA (opponent passes per defensive action, x ≥ 40)',
                    'Zone PPDA in the opponent\'s third (organised play)',
                    'Pressing intensity: standard PPDA vs PPDA in the opponent\'s third (one point per team)',
                    'lower = more defensive actions per opponent pass · zone PPDA rests on ~1-2 actions per match: '
                    'read the order, not small gaps · ', PPDA_CORNERS, logos)


STATE_TITLE = {'high': 'Opponent build-up against {name}', 'mid': 'Opponent spells in the middle third against {name}',
               'low': 'Opponent spells in {name}\'s third'}


def fig_state(D, team, dphase='high'):
    """Game state: % of opponent spells in one third with each STATE_COLS flag, per state - team (colour) vs league in
    the same state (grey). Flagged splits (state_splits) carry a *."""
    import plotly.graph_objects as go
    cols = STATE_COLS[dphase]; name = gc.display_name(team); fig = go.Figure()
    st = state_splits(D, team, cols, dphase)
    st = st.assign(o=st.state.map(STATES.index), m=st.metric.map(cols.index)).sort_values(['o', 'm'])
    x = [st.state.tolist(), [_STATE_WORD[(dphase, m)] for m in st.metric]]
    fig.add_bar(x=x, y=st.league_same_state, name='league, same state', marker_color='#c3c2b7',
                hovertemplate='%{x}<br>league %{y:.1f}%<extra></extra>')
    fig.add_bar(x=x, y=st.share, name=name, marker_color=[C['blue'] if m == cols[0] else C['aqua'] for m in st.metric],
                text=[f'{v:.0f}%' + (' *' if f else '') for v, f in zip(st.share, st.flag)], textposition='outside',
                customdata=np.c_[st.n, st.other_states, st.z],
                hovertemplate='%{x}<br>' + name + ' %{y:.1f}% (n=%{customdata[0]:.0f})<br>other states '
                              '%{customdata[1]:.1f}% · z %{customdata[2]:.1f}<extra></extra>')
    return _layout(fig, gc.titled(STATE_TITLE[dphase].format(name=name) + ' by game state (% of spells)')
                   + f'<br><sup>game state of {name} · * = differs from the team\'s other states (≥ '
                     f'{STATE_MIN_PTS:.0f} points and |z| ≥ {STATE_MIN_Z}) · grey = league in the same state</sup>',
                   height=400, barmode='group', yaxis=dict(ticksuffix='%', gridcolor=C['grid']),
                   legend=dict(orientation='h', y=-0.25))


# ------------------------------------------------------------------ 3.2 mid block figures
MID_CORNERS = {'tr': 'Wins and pushes back', 'tl': 'Pushes back, wins less', 'br': 'Wins, pushes back less',
               'bl': 'Lets them through'}
LOW_CORNERS = {'tr': 'Often, good chances', 'tl': 'Rarely, good chances', 'br': 'Often, weaker chances',
               'bl': 'Rarely, weaker chances'}


def fig_mid_scatter(D, team, logos=None):
    """3.2 Q4 win or contain: % of middle-third spells forced back (x) vs won (y)."""
    return _scatter(D, team, 'back_pct', 'mid_won_pct', '% of middle-third spells forced back',
                    '% of middle-third spells won', 'Win or contain: what happens to opponent spells in the middle '
                    'third (one point per team)', 'forced back = next touch back in their own third · ', MID_CORNERS,
                    logos)


def fig_entry_lanes(D, team):
    """3.2 Q3: lane of the opponents' entries into the defending team's third, as seen by the defending team -
    team (colour) vs league (grey), horizontal bars ordered from its left wing to its right wing."""
    import plotly.graph_objects as go
    th = final_third_entries(D); name = gc.display_name(team); x = th[th.team == team]
    lanes = gc.LANES[::-1]                     # defending team's left wing at the top
    sh = (x.lane.value_counts(normalize=True) * 100).reindex(lanes).fillna(0)
    lg = (th.lane.value_counts(normalize=True) * 100).reindex(lanes).fillna(0)
    lab = [f'{name}\'s {k}' for k in lanes]
    fig = go.Figure()
    fig.add_bar(y=lab, x=lg, orientation='h', name='league', marker_color='#c3c2b7',
                hovertemplate='%{y}<br>league %{x:.1f}% of entries<extra></extra>')
    fig.add_bar(y=lab, x=sh, orientation='h', name=f'against {name}', marker_color=C['blue'],
                text=[f'{v:.0f}%' for v in sh], textposition='outside', cliponaxis=False,
                hovertemplate='%{y}<br>' + name + ' %{x:.1f}% of entries<extra></extra>')
    return _layout(fig, gc.titled(f'Where opponents enter {name}\'s third (% of {len(x)} entries from a '
                                  'middle-third spell)')
                   + '<br><sup>lane of the first opponent touch in the defending team\'s third, seen from the '
                     'defending team (its left wing at the top) · grey = league</sup>',
                   height=380, barmode='group', xaxis=dict(ticksuffix='%', gridcolor=C['grid']),
                   yaxis=dict(autorange='reversed'), legend=dict(orientation='h', y=-0.18, traceorder='reversed'))


def fig_entry_map(D, team):
    """3.2 Q3: zone map of the opponents' first touches in the defending team's third (defender frame: the team
    attacks left -> right, so its own third is on the left)."""
    from fmptool.common import plotting as gp
    th = final_third_entries(D); x = th[th.team == team]
    lane_sh = (x.lane.value_counts(normalize=True) * 100)
    fig = gp.plotly_pitch(
        title=gc.titled(f'{gc.display_name(team)}: where opponents first touch the ball in its third ({len(x)} '
                        'entries)')
        + '<br><sup>defending team attacking left → right (its own third on the left) · right labels = share per '
          'lane</sup>', lanes=True, lane_labels={ln: f'<b>{lane_sh.get(ln, 0):.0f}%</b>' for ln in gc.LANES},
        height=560)
    return gp.add_zone_heatmap(fig, x.x_d, x.y_d, np.array([0, 100 / 6 / 2, 100 / 6, 25, gc.THIRD1]),
                               np.array(gc.LANE_EDGES[:-1] + [100.0]))


# ------------------------------------------------------------------ 3.3 low block figures
def fig_low_scatter(D, team, logos=None):
    """3.3 Q1-Q3: opponent spells reaching the box per match (x) vs xG per shot conceded (y), organised play."""
    return _scatter(D, team, 'box_spells_pm', 'org_xg_per_shot', 'Opponent spells reaching the box per match',
                    'xG per shot conceded (organised play)',
                    'How often opponents reach the box, and how good their shots are (one point per team)',
                    'organised opponent possession, open play · ', LOW_CORNERS, logos, yfmt='.3f')


def fig_shots_conceded(D, team):
    """3.3 Q2-Q3: organised open-play shots conceded, in the defending team's half (it attacks left -> right, so
    opponents shoot towards x = 0); size = xG, goals in red, headers as diamonds."""
    from fmptool.common import plotting as gp
    s = organised_shots(D); x = s[s.opp == team]; lab = gc.match_labels(D['matches'], team)
    fig = gp.plotly_pitch(
        half=True, height=560,
        title=gc.titled(f'Shots conceded by {gc.display_name(team)} in organised defence ({len(x)} shots, '
                        f'{x.xg.sum():.1f} xG, {int(x.goal.sum())} goals)')
        + f'<br><sup>open play, not in the 10 s after {gc.display_name(team)} lost the ball (part 4) · size = xG · '
          'red = goal · diamond = header</sup>')
    for m, col, nm_ in ((~x.goal, C['blue'], 'no goal'), (x.goal, C['red'], 'goal')):
        for hd, sym in ((False, 'circle'), (True, 'diamond')):
            k = x[m & (x.header == hd)]
            if k.empty: continue
            hv = [f'{lab.get(mi, "")} · {c}<br>{p} ({gc.display_name(t)})<br>xG {g:.2f}'
                  + (' · header' if hd else '') + (' · big chance' if bc else '')
                  for mi, c, p, t, g, bc in zip(k.match_id, k.clock, k.playerName, k.team, k.xg, k.big_chance)]
            gp.add_points(fig, k.x_d, k.y_d, col, nm_ + (', header' if hd else ''), hv,
                          size=(8 + 40 * k.xg).tolist(), symbol=sym)
    return fig



# ------------------------------------------------------------------ 3.4 duels and discipline figures
FOUL_CORNERS = {'tr': 'Many fouls, many near goal', 'tl': 'Few fouls, many near goal',
                'br': 'Many fouls, few near goal', 'bl': 'Few fouls, few near goal'}
ACTIVITY = [('tackles_p100', 'Tackles'), ('interceptions_p100', 'Interceptions / blocked passes'),
            ('recoveries_p100', 'Ball recoveries'), ('clearances_p100', 'Clearances'),
            ('aerials_p100', 'Aerial duels'), ('dribbled_p100', 'Dribbled past')]


def fig_duel_wins(D, team):
    """3.4 Q1-Q2: aerial and ground duel win rates - every team as a grey dot, the team in colour with its bootstrap
    interval (win_interval), dashed = league average of the other teams."""
    import plotly.graph_objects as go
    tt = team_table(D); name = gc.display_name(team); fig = go.Figure()
    rows = [('aerial', 'aerial_win_pct'), ('ground', 'duel_win_pct')]
    for i, (k, c) in enumerate(rows):
        lab = WIN_KINDS[k][0]; w = win_interval(D, team, k); o = tt.drop(team)
        fig.add_scatter(x=o[c], y=[lab] * len(o), mode='markers', marker=dict(size=10, color='#c3c2b7'),
                        text=[gc.display_name(t) for t in o.index], hovertemplate='%{text}: %{x:.1f}%<extra></extra>',
                        showlegend=i == 0, name='other teams')
        fig.add_scatter(x=[w['lo'], w['hi']], y=[lab, lab], mode='lines', line=dict(color=C['blue'], width=6),
                        opacity=.35, hoverinfo='skip', showlegend=i == 0, name='90% interval over its matches')
        fig.add_scatter(x=[w['value']], y=[lab], mode='markers+text', marker=dict(size=16, color=C['blue'],
                        line=dict(color='white', width=2)), text=[f'{w["value"]:.0f}%'], textposition='top center',
                        hovertemplate=f'{name}: %{{x:.1f}}% (n={w["n"]}; 90% interval {w["lo"]:.0f}-{w["hi"]:.0f}%; '
                                      f'{w["verdict"]} the league average)<extra></extra>',
                        showlegend=i == 0, name=name)
        fig.add_scatter(x=[w['league'], w['league']], y=[lab, lab], mode='markers',
                        marker=dict(symbol='line-ns-open', size=26, color=C['ink2'], line=dict(width=2)),
                        hovertemplate=f'league average {w["league"]:.1f}%<extra></extra>', showlegend=i == 0,
                        name='league average')
    return _layout(fig, gc.titled(f'{name}: share of duels won in organised defence')
                   + '<br><sup>grey = the other teams · bar = 90% interval of the team\'s rate over its own matches '
                     '(bootstrap) · vertical mark = league average · an interval clear of the mark = clearly '
                     'different from the average</sup>',
                   height=330, xaxis=dict(ticksuffix='%', gridcolor=C['grid']),
                   yaxis=dict(autorange='reversed'), legend=dict(orientation='h', y=-0.3), margin=dict(l=10))


def fig_activity(D, team):
    """3.4 Q3: defensive events per 100 opponent touches (organised), team (colour) vs league average (grey)."""
    import plotly.graph_objects as go
    tt = team_table(D); name = gc.display_name(team); keys = [k for k, _ in ACTIVITY][::-1]
    labs = [l for _, l in ACTIVITY][::-1]; rk = tt.rank(ascending=False, method='min').loc[team]
    fig = go.Figure()
    fig.add_bar(y=labs, x=tt[keys].mean(), orientation='h', name='league average', marker_color='#c3c2b7',
                hovertemplate='%{y}<br>league %{x:.2f}<extra></extra>')
    fig.add_bar(y=labs, x=tt.loc[team, keys], orientation='h', name=name, marker_color=C['blue'],
                text=[f'{v:.1f}' for v in tt.loc[team, keys]], textposition='outside', cliponaxis=False,
                customdata=[int(rk[k]) for k in keys],
                hovertemplate='%{y}<br>' + name
                + f' %{{x:.2f}} (rank %{{customdata}} of {len(tt)}, 1 = most)<extra></extra>')
    return _layout(fig, gc.titled(f'{name}: defensive events per 100 opponent touches (organised defence)')
                   + '<br><sup>per 100 opponent touches, so teams that face less of the ball are not penalised · '
                     'grey = league average</sup>',
                   height=420, barmode='group', xaxis=dict(gridcolor=C['grid']),
                   legend=dict(orientation='h', y=-0.15, traceorder='reversed'))


def fig_fouls_scatter(D, team, logos=None):
    """3.4 Q4: fouls per 100 opponent touches (x) vs fouls in the own third per match (y)."""
    return _scatter(D, team, 'fouls_p100', 'fouls_own_third_pm', 'Fouls committed per 100 opponent touches',
                    'Fouls committed in the own third per match', 'Discipline: how often, and how close to the own '
                    'goal (one point per team)', 'organised defence · ', FOUL_CORNERS, logos, xfmt='.2f', yfmt='.2f')


def _duel_podium(tab, team_name):
    return fn._stat_podium(tab, team_name, 'Who wins the duels: ground and aerial duels won per 90 in organised '
                           'defence (season total in brackets); outfield players with ≥ 270 minutes',
                           [('duels_won_p90', 'duels_won', 'ground duels won', '.1f', '.0f'),
                            ('aerials_won_p90', 'aerials_won', 'aerials won', '.1f', '.0f')],
                           lambda r: (f'{r.duel_win_pct:.0f}% ground' if pd.notna(r.duel_win_pct) else '')
                           + (f' · {r.aerial_win_pct:.0f}% aerial' if pd.notna(r.aerial_win_pct) else ''))


# ------------------------------------------------------------------ league context (part 3)
PROFILE_X = ('Press', [('ppda', -1), ('exit_vs_opp', -1), ('press_regains_pm', +1)])
PROFILE_Y = ('Denial', [('through_pm', -1), ('box_spells_pm', -1), ('org_shots_pm', -1)])
PROFILE_QUADRANTS = {'tr': 'Presses, allows little', 'tl': 'Waits, allows little', 'br': 'Presses, allows more',
                     'bl': 'Waits, allows more'}
PROFILE_SHORT = {'ppda': 'PPDA (lower = more)', 'exit_vs_opp': 'opponents get out vs own avg',
                 'press_regains_pm': 'regains after opponent build-up', 'through_pm': 'opponent entries into own third',
                 'box_spells_pm': 'opponent spells reaching the box', 'org_shots_pm': 'shots conceded'}


def profile_table(D):
    from fmptool.common import display as gd
    tab = team_table(D); out = {}
    for nm_, spec in (PROFILE_X, PROFILE_Y):
        sc, pc, _ = gd.composite_scores(tab, spec); out[f'{nm_.lower()}_score'] = sc; out[f'{nm_.lower()}_pct'] = pc
    return pd.DataFrame(out).round(2).sort_values('denial_pct', ascending=False)


def fig_def_profile(D, team, logos=None):
    from fmptool.common import display as gd
    return gd.fig_profile_map(team_table(D), team, PROFILE_X, PROFILE_Y,
                              title=gc.titled('How much a team presses, and how little it allows'),
                              subtitle='League percentile of each composite index (50 = league midpoint) · Press = '
                                       'style, Denial = what opponents get · hover a team for the metrics behind it',
                              quadrants=PROFILE_QUADRANTS, logos=logos, labels=PROFILE_SHORT)


FUNNEL = [   # (key, label, direction for the defending team: -1 = fewer is better, 0 = volume / style, grey)
    ('buildup', 'Opponent build-up spells', 0), ('got_out', 'Got out of their third', -1),
    ('mid', 'Middle-third spells', 0), ('entries', 'Entered the team\'s third', -1),
    ('box', 'Reached the box', -1), ('shots', 'Shots', -1), ('xg', 'xG', -1), ('goals', 'Goals', -1)]
FUNNEL_TOL = 5.0


def funnel_table(D):
    """Per defending team and match, organised opponent possession: build-up spells, those that got out, middle-third
    spells, entries into the team's third, spells reaching the box, open-play shots, xG, goals."""
    sp = opponent_spells(D); nm = fn._matches_per_team(D); tt = team_table(D)
    b, m = sp[sp.dphase == 'high'], sp[sp.dphase == 'mid']
    return pd.DataFrame({'buildup': b.groupby('team').size() / nm, 'got_out': b.exit.groupby(b.team).sum() / nm,
                         'mid': m.groupby('team').size() / nm, 'entries': tt.through_pm, 'box': tt.box_spells_pm,
                         'shots': tt.org_shots_pm, 'xg': tt.org_xg_pm, 'goals': tt.org_goals_pm}).astype(float)


def fig_funnel(D, team):
    """Bars: the opponents' chain against the team, per match, as an index of the league average (= 100). Steps where
    fewer is better: aqua below, red above; volume steps grey; within FUNNEL_TOL grey."""
    import plotly.graph_objects as go
    f = funnel_table(D); me, avg = f.loc[team], f.mean(); idx = me / avg * 100
    rk = f.rank(ascending=True, method='min').loc[team].astype(int)
    keys = [k for k, _, _ in FUNNEL]; lab = [l for _, l, _ in FUNNEL]
    col = [C['grey'] if d == 0 or abs(idx[k] - 100) < FUNNEL_TOL else C['aqua'] if idx[k] < 100 else C['red']
           for k, _, d in FUNNEL]
    os_ = organised_shots(D); n_sh = int((os_.opp == team).sum()); n_gl = int(os_[os_.opp == team].goal.sum())
    fig = go.Figure(go.Bar(
        x=lab, y=idx[keys], marker=dict(color=col, line=dict(color=C['surface'], width=1)),
        text=[f'{v:.0f}' for v in idx[keys]], textposition='outside', cliponaxis=False,
        customdata=np.c_[me[keys], avg[keys], rk[keys]],
        hovertemplate='%{x}<br>against ' + gc.display_name(team) + ': %{customdata[0]:.2f} per match (rank '
                      '%{customdata[2]:.0f} of ' + str(len(f)) + ', 1 = fewest)<br>league average: '
                      '%{customdata[1]:.2f}<br>index %{y:.0f}<extra></extra>'))
    fig.add_hline(y=100, line=dict(color=C['ink2'], dash='dash', width=1.5),
                  annotation=dict(text='league average = 100', font=dict(size=11, color=C['ink2'])),
                  annotation_position='top right')
    top = max(150, float(idx[keys].max()) + 15)
    return _layout(fig, gc.titled(f'What opponents get against {gc.display_name(team)} in organised play, per match '
                                  'vs the league average (league = 100)')
                   + f'<br><sup>below 100 = less than against an average team · xG and goals rest on {n_sh} shots and '
                     f'{n_gl} goals · grey = volume steps, or within {FUNNEL_TOL:.0f} of the average · hover a '
                     'bar for the values and the rank</sup>',
                   height=440, showlegend=False, yaxis=dict(range=[0, top], gridcolor=C['grid'], title='index'),
                   xaxis=dict(title=None))


# ------------------------------------------------------------------ report chapter
CHAPTER_ID = 'defensive-organisation'    # = the part id: the chapter fills part 3 (gr.write_report)
QUESTIONS_DEF_ORG = {                    # note key -> (section id = 3.x subsection id, title)
    'Q1': ('do-high', 'High Press'),
    'Q2': ('do-mid', 'Mid Block'),
    'Q3': ('do-low', 'Low Block'),
    'Q4': ('do-duels', 'Duels and Discipline'),
}


def report_structure():
    """gr.REPORT_STRUCTURE with the 3.x subsections filled in (until report.py carries them)."""
    from fmptool.gamemodel import report as gr
    subs = [v for v in QUESTIONS_DEF_ORG.values()]
    return [(pid, t, subs if pid == CHAPTER_ID and not s else s) for pid, t, s in gr.REPORT_STRUCTURE]


DEF_ORG_METHOD = """
**Glossary**
- **Defensive organisation**: the team defending an opponent possession in open play, outside the first 10 s after
  the team lost the ball (that window is part 4, Defensive Transition) and outside set pieces (part 5).
- **High press / mid block / low block**: named after where the **opponent** has the ball - in their own third, the
  middle third, the defending team's third - mirroring build-up / progression / finishing in part 1.
- **Spell**: consecutive opponent touches in one third within one possession. A build-up spell **gets out** when the
  next opponent touch is in the middle or final third (by a long ball when the last touch in the third was an Opta
  long ball), is **won** when the possession ends there because the defending team gains control (wherever it then
  collects the ball), or ends in a **stoppage**.
- **Restart**: the first spell of a possession that began with a goal kick or a goalkeeper restart.
- **Vs their own average**: for each spell, the outcome minus the same opponent's rate in all its matches; averaged
  over the team's spells. Removes the effect of who the team has played.
- **Regain after a build-up spell**: the defending team's first touch of the possession that follows a won spell
  (same regain point and type as 2.1).
- **PPDA**: opponent passes in their own 60% per defensive action (tackle, interception, challenge, foul committed)
  at x >= 40. **Zone PPDA**: the same in the opponent's own third only, organised play only.
- **Got through / forced back** (3.2): a middle-third spell whose next opponent touch is in the defending team's
  third / back in the opponent's own third. **Entry lane**: lane of that first touch, seen from the defending team.
- **Box reached** (3.3): an opponent touch in the box, or a completed pass ending there, during the spell.
  **Pushed out**: the next opponent touch is back in the middle third.
- **Shots conceded in organised defence**: open-play shots from organised opponent possession - not in the 10 s
  after the team lost the ball (part 4), no set pieces (part 5), no penalties or own goals.
- **Duels** (3.4): ground duel won = a tackle (Opta 7), lost = dribbled past (challenge, 45); aerial duels (44) won /
  lost. Volumes per 100 opponent touches in organised play, so teams that face less of the ball are comparable.
  Fouls = fouls committed; cards count all phases.
- **Interval over its matches**: the team's win rate recomputed on 2,000 resamples of its own matches (90% range).
  Clear of the league average = the team is different from an average side, even when the league-wide ranking is
  noisy (most teams sit close to each other).
- **Profile map**: Press = mean z-score of (-PPDA, -getting out vs own average, +regains after opponent build-up);
  Denial = mean z-score of (-entries into the own third, -opponent spells reaching the box, -shots conceded), both
  as league percentiles. Press is style (neutral), Denial is effectiveness.
- **Reliability**: odd vs even game weeks, correlation across the league's teams corrected to a full season
  (Spearman-Brown); reliable >= 0.7, indicative 0.5-0.7, noisy < 0.5.

**Limits**
- No tracking data: 'high press' says where the ball was, not where the defending block stood or how many players
  pressed. Line height and compactness are not modelled.
- Defensive actions in the opponent's third are rare for every team (about 1-2 per match in organised play), so zone
  PPDA is noisy; individual pressers cannot be ranked. The build-up outcomes rest on hundreds of spells per team.
- 'Won' includes long balls the opponent hits into midfield and loses: it measures the possession ending, not a
  turnover forced high up the pitch.
- Shots after a press regain are few: the shot rate is what happened this season, not a stable trait.
- Entry lanes say where opponents arrive, not whether the block 'showed them wide' on purpose (no positions).
- Duel win rates are noisy league-wide: use the team's interval, not its rank. Opta logs a tackle only when the
  ball is won or knocked away, so 'ground duels' leave out duels where nobody touched the ball.
- Box defending: cross completion, headers and shot rates per spell are noise at team level so far (teams swap
  places between halves of the season). Describe them as this season, not as a weakness or strength.
"""


def def_org_findings(D, team, rel=None):
    """Auto-generated, number-backed statements per section (keys 'Q1'...; 3.1 = 'Q1'). Team-agnostic wording."""
    from fmptool.gamemodel import report as gr
    R, P = gr._rank, gr._pct
    tt = team_table(D); T = tt.loc[team]; name = gc.display_name(team)
    sp = opponent_spells(D); b = sp[(sp.dphase == 'high') & (sp.team == team)]; pr = b[b.press_regain]
    rel = rel if rel is not None else reliability(D)
    pa = press_regains(D)
    ty, tyl = pr.regain_type.value_counts(normalize=True) * 100, pa.regain_type.value_counts(normalize=True) * 100
    rl = lambda c: (f'{rel.at[c, "band"]}, r = {rel.at[c, "r_full"]:.2f}'
                    + (' - this season only, not a stable trait' if rel.at[c, 'band'] == 'noisy' else '')
                    if c in rel.index else '')
    F = {}
    F['Q1'] = [
        f'Against {name}, opponents get out of their own third in {P(T.exit_pct)} of their organised build-up spells '
        f'({R(tt.exit_pct, team)}; league {P(tt.exit_pct.mean())}); vs those opponents\' own average '
        f'{T.exit_vs_opp:+.1f} points ({R(tt.exit_vs_opp, team)}; {rl("exit_vs_opp")}).',
        f'After a goal kick or keeper restart: {P(T.restart_exit_pct)} get out ({R(tt.restart_exit_pct, team)}; '
        f'league {P(tt.restart_exit_pct.mean())}), {P(T.restart_won_pct)} won. Other build-up: '
        f'{P(T.open_exit_pct)} get out ({R(tt.open_exit_pct, team)}; league {P(tt.open_exit_pct.mean())}).',
        f'{P(T.won_pct)} of build-up spells end with {name} winning the ball ({R(tt.won_pct, team)}; league '
        f'{P(tt.won_pct.mean())}); {P(T.exit_long_pct)} get out by a long ball (league '
        f'{P(tt.exit_long_pct.mean())}).',
        f'Opponents\' build-up passes are long balls {P(T.opp_long_pct)} of the time, {T.long_vs_opp:+.1f} points vs '
        f'their own average ({R(tt.long_vs_opp, team)}; {rl("long_vs_opp")}).',
        f'{T.press_regains_pm:.1f} regains per match after an opponent build-up spell ({R(tt.press_regains_pm, team)}; '
        f'league {tt.press_regains_pm.mean():.1f}): own / middle / final third {P(T.press_regain_own_pct)} / '
        f'{P(T.press_regain_middle_pct)} / {P(T.press_regain_final_pct)} (league {P(tt.press_regain_own_pct.mean())} '
        f'/ {P(tt.press_regain_middle_pct.mean())} / {P(tt.press_regain_final_pct.mean())}; '
        f'{rl("press_regain_middle_pct")}: where the ball is collected varies from match to match).',
        'By type: ' + ', '.join(f'{tr.TYPE_LABEL[k]} {ty.get(k, 0):.0f}% (league {tyl.get(k, 0):.0f}%)'
                                for k in tr.TYPE_ORDER) + '.',
        f'{P(T.press_regain_shot_pct, 1)} of those regains lead to a shot within 10 s '
        f'({R(tt.press_regain_shot_pct, team)}; league {P(tt.press_regain_shot_pct.mean(), 1)}; '
        f'{rl("press_regain_shot_pct")}).',
        f'Pressing intensity: PPDA {T.ppda:.1f} ({R(tt.ppda, team)}; league {tt.ppda.mean():.1f}; {rl("ppda")}); '
        f'zone PPDA in the opponent\'s third {T.zone_ppda:.0f} ({R(tt.zone_ppda, team)}; league '
        f'{tt.zone_ppda.mean():.0f}; {rl("zone_ppda")}; {int(zone_ppda_table(D).at[team, "actions"])} actions).',
        f'By game state: {_state_text(D, team)}.',
    ]
    th = final_third_entries(D); x = th[th.team == team]
    ls = (x.lane.value_counts(normalize=True) * 100).reindex(gc.LANES[::-1]).fillna(0)
    F['Q2'] = [
        f'Opponents get from the middle third into {name}\'s third in {P(T.through_pct)} of their spells '
        f'({R(tt.through_pct, team)}; league {P(tt.through_pct.mean())}; {rl("through_pct")}): '
        f'{T.through_pm:.1f} entries per match ({R(tt.through_pm, team)}; league {tt.through_pm.mean():.1f}).',
        f'{P(T.back_pct)} of their middle-third spells are forced back into their own third ({R(tt.back_pct, team)}; '
        f'league {P(tt.back_pct.mean())}; {rl("back_pct")}) and {P(T.mid_won_pct)} are won '
        f'({R(tt.mid_won_pct, team)}; league {P(tt.mid_won_pct.mean())}; {rl("mid_won_pct")}).',
        f'{P(T.entry_wide_pct)} of the entries come down the two wide lanes ({R(tt.entry_wide_pct, team)}; league '
        f'{P(tt.entry_wide_pct.mean())}; {rl("entry_wide_pct")}), {P(T.entry_centre_pct)} through the centre (league '
        f'{P(tt.entry_centre_pct.mean())}; {rl("entry_centre_pct")}). From {name}\'s left wing to its right: '
        + ' / '.join(f'{v:.0f}%' for v in ls) + '.',
        f'{P(T.entry_long_pct)} of the entries come from a long ball (league {P(tt.entry_long_pct.mean())}); '
        f'{T.mid_regains_pm:.1f} regains per match after a middle-third spell ({R(tt.mid_regains_pm, team)}; league '
        f'{tt.mid_regains_pm.mean():.1f}).',
        f'By game state: {_state_text(D, team, "mid")}.',
    ]
    F['Q3'] = [
        f'Opponents have {T.low_spells_pm:.1f} spells per match in {name}\'s third ({R(tt.low_spells_pm, team)}; '
        f'league {tt.low_spells_pm.mean():.1f}; {rl("low_spells_pm")}); {T.box_spells_pm:.1f} reach the box '
        f'({R(tt.box_spells_pm, team)}; league {tt.box_spells_pm.mean():.1f}; {rl("box_spells_pm")}).',
        f'Open-play shots conceded in organised defence: {T.org_shots_pm:.1f} per match ({R(tt.org_shots_pm, team)}; '
        f'league {tt.org_shots_pm.mean():.1f}; {rl("org_shots_pm")}), {T.org_xg_pm:.2f} xG '
        f'({R(tt.org_xg_pm, team)}; league {tt.org_xg_pm.mean():.2f}; {rl("org_xg_pm")}), {T.org_goals_pm:.2f} goals '
        f'({R(tt.org_goals_pm, team)}; {rl("org_goals_pm")}).',
        f'xG per shot conceded {T.org_xg_per_shot:.3f} ({R(tt.org_xg_per_shot, team)}; league '
        f'{tt.org_xg_per_shot.mean():.3f}; {rl("org_xg_per_shot")}); {P(T.org_big_chance_pct)} big chances '
        f'({R(tt.org_big_chance_pct, team)}; league {P(tt.org_big_chance_pct.mean())}; {rl("org_big_chance_pct")}).',
        f'Of the opponent spells in {name}\'s third, {P(T.low_shot_pct)} end in a shot, {P(T.low_won_pct)} are won '
        f'and {P(T.low_out_pct)} pushed back out (league {P(tt.low_shot_pct.mean())} / {P(tt.low_won_pct.mean())} / '
        f'{P(tt.low_out_pct.mean())}; shot rate {rl("low_shot_pct")}).',
        f'Crosses: {T.crosses_pm:.1f} per match ({R(tt.crosses_pm, team)}; league {tt.crosses_pm.mean():.1f}; '
        f'{rl("crosses_pm")}), {P(T.cross_ok_pct)} completed ({R(tt.cross_ok_pct, team)}; league '
        f'{P(tt.cross_ok_pct.mean())}; {rl("cross_ok_pct")}); {P(T.org_header_pct)} of the shots conceded are headers '
        f'({R(tt.org_header_pct, team)}; {rl("org_header_pct")}).',
        f'By game state: {_state_text(D, team, "low")}.',
    ]
    wa, wg = win_interval(D, team, 'aerial'), win_interval(D, team, 'ground')
    rk_rel = lambda c: f'league ranking {rel.at[c, "band"]}, r = {rel.at[c, "r_full"]:.2f}'
    vtxt = {'above': 'clearly above the league average', 'below': 'clearly below the league average',
            'within': 'not clearly different from the league average'}
    F['Q4'] = [
        f'Aerial duels won in organised defence: {P(T.aerial_win_pct)} ({R(tt.aerial_win_pct, team)}; league '
        f'{P(tt.aerial_win_pct.mean())}; {rk_rel("aerial_win_pct")}); 90% interval over {name}\'s matches '
        f'{wa["lo"]:.0f}-{wa["hi"]:.0f}% (n={wa["n"]}): {vtxt[wa["verdict"]]}.',
        f'Defensive ground duels won: {P(T.duel_win_pct)} ({R(tt.duel_win_pct, team)}; league '
        f'{P(tt.duel_win_pct.mean())}; {rk_rel("duel_win_pct")}); 90% interval {wg["lo"]:.0f}-{wg["hi"]:.0f}% '
        f'(n={wg["n"]}): {vtxt[wg["verdict"]]}. Dribbled past {T.dribbled_p100:.2f} times per 100 opponent touches '
        f'({R(tt.dribbled_p100, team)}; league {tt.dribbled_p100.mean():.2f}; {rl("dribbled_p100")}).',
        f'Per 100 opponent touches: {T.tackles_p100:.1f} tackles ({R(tt.tackles_p100, team)}), '
        f'{T.interceptions_p100:.1f} interceptions / blocked passes ({R(tt.interceptions_p100, team)}), '
        f'{T.recoveries_p100:.1f} ball recoveries ({R(tt.recoveries_p100, team)}; {rl("recoveries_p100")}), '
        f'{T.clearances_p100:.1f} clearances ({R(tt.clearances_p100, team)}).',
        f'Fouls: {T.fouls_p100:.2f} per 100 opponent touches ({R(tt.fouls_p100, team)}; league '
        f'{tt.fouls_p100.mean():.2f}; {rl("fouls_p100")}), {T.fouls_own_third_pm:.2f} per match in the own third '
        f'({R(tt.fouls_own_third_pm, team)}; league {tt.fouls_own_third_pm.mean():.2f}; {rl("fouls_own_third_pm")}); '
        f'{T.cards_pm:.1f} cards per match ({R(tt.cards_pm, team)}; {rl("cards_pm")}).',
        'Most duels won per 90 (≥ 270 min): ' + ', '.join(
            f'{p_} {r.won_p90:.1f} ({int(r.duels_won)} ground, {int(r.aerials_won)} aerial)'
            for p_, r in duelists(D, team).head(3).iterrows()) + '.',
    ]
    pt = profile_table(D); px, py = pt.at[team, 'press_pct'], pt.at[team, 'denial_pct']
    quad = PROFILE_QUADRANTS[('t' if py >= 50 else 'b') + ('r' if px >= 50 else 'l')]
    fu = funnel_table(D); fi = fu.loc[team] / fu.mean() * 100
    F['league'] = [
        f'Profile map: Press at the {gr._ord(int(round(px)))} league percentile, Denial at the '
        f'{gr._ord(int(round(py)))} - "{quad.lower()}" side of the map.',
        f'Against {name}, opponents get out of their own third in {P(T.exit_pct)} of their build-up spells '
        f'({R(tt.exit_pct, team)}) and into {name}\'s third {T.through_pm:.1f} times per match '
        f'({R(tt.through_pm, team)}); {T.box_spells_pm:.1f} spells per match reach the box '
        f'({R(tt.box_spells_pm, team)}).',
        f'Organised defence concedes {T.org_shots_pm:.1f} open-play shots and {T.org_xg_pm:.2f} xG per match '
        f'({R(tt.org_shots_pm, team)} / {R(tt.org_xg_pm, team)}), {T.org_xg_per_shot:.3f} xG per shot '
        f'({R(tt.org_xg_per_shot, team)}).',
        'What opponents get, per match vs the league average (= 100): ' + ', '.join(
            f'{lb.lower() if k != "xg" else lb} {fi[k]:.0f}' for k, lb, _ in FUNNEL) + '.',
    ]
    return F


def def_org_note_context(D, team, rel=None):
    """Every field for the part-3 note templates: each team_table column ({exit_pct:.0f}, {exit_pct.rank},
    {exit_pct.avg:.0f}), {rel[exit_vs_opp]} ('reliable (0.77)'), {start[restart].exit:.0f} / .won / .n,
    {start[other].exit:.0f}, {third[middle].share:.0f} / .avg (press regains), {type[recovery].share:.0f},
    {state[winning].exit:.0f} / .won / .n, {state_splits}, {exit_profile}, {ppda_profile}, {regainer[1]},
    {n_matches}, {n_spells}, {n_press_regains}, {zone_actions}. List them with gr.note_fields(...)."""
    from fmptool.gamemodel import report as gr
    NV, G, ns = gr.NoteValue, gr._Group, gr._ns
    tt = team_table(D); sp = opponent_spells(D); b = sp[(sp.dphase == 'high') & (sp.team == team)]
    pr_all = press_regains(D); pr = pr_all[pr_all.team == team]; ctx = {}
    for c in tt.columns: ctx[c] = NV(tt.at[team, c], tt[c], team)
    rel = rel if rel is not None else reliability(D)
    ctx['rel'] = G({c: f'{r.band} ({r.r_full:.2f})' for c, r in rel.iterrows()})
    ctx['start'] = G({k: ns(n=int(m.sum()), exit=NV(b[m].exit.mean() * 100), won=NV(b[m].won.mean() * 100))
                      for k, m in (('restart', b.restart), ('other', ~b.restart))})
    th, thl = pr.third.value_counts(normalize=True) * 100, pr_all.third.value_counts(normalize=True) * 100
    ctx['third'] = G({k: ns(share=NV(th.get(k, 0)), avg=NV(thl.get(k, 0))) for k in THIRDS})
    ty, tyl = pr.regain_type.value_counts(normalize=True) * 100, pr_all.regain_type.value_counts(normalize=True) * 100
    ctx['type'] = G({k: ns(share=NV(ty.get(k, 0)), avg=NV(tyl.get(k, 0))) for k in tr.TYPE_ORDER})
    st = state_splits(D, team)
    ctx['state'] = G({s: ns(n=int(g.n.iloc[0]), **{m: NV(v) for m, v in g.set_index('metric').share.items()})
                      for s, g in st.groupby('state')})
    ctx['state_splits'] = _state_text(D, team)
    ctx['mid_state_splits'] = _state_text(D, team, 'mid'); ctx['low_state_splits'] = _state_text(D, team, 'low')
    th = final_third_entries(D); x = th[th.team == team]
    ls, ll = x.lane.value_counts(normalize=True) * 100, th.lane.value_counts(normalize=True) * 100
    ctx['lane'] = G({k: ns(share=NV(ls.get(k, 0)), avg=NV(ll.get(k, 0))) for k in gc.LANES})
    for dp in ('mid', 'low'):
        st_ = state_splits(D, team, STATE_COLS[dp], dp)
        ctx[f'{dp}_state'] = G({s_: ns(n=int(g.n.iloc[0]), **{m: NV(v) for m, v in g.set_index('metric').share.items()})
                                for s_, g in st_.groupby('state')})
    ctx['mid_profile'] = MID_CORNERS[fn._corner(tt, team, 'back_pct', 'mid_won_pct')]
    ctx['low_profile'] = LOW_CORNERS[fn._corner(tt, team, 'box_spells_pm', 'org_xg_per_shot')]
    os_ = organised_shots(D); xs = os_[os_.opp == team]
    ctx['n_org_shots'] = len(xs); ctx['org_xg_total'] = NV(xs.xg.sum()); ctx['org_goals_total'] = int(xs.goal.sum())
    ctx['n_entries'] = len(x)
    for k in WIN_KINDS:
        w = win_interval(D, team, k)
        ctx[f'{k}_win'] = ns(value=NV(w['value']), lo=NV(w['lo']), hi=NV(w['hi']), n=w['n'], league=NV(w['league']),
                             verdict=w['verdict'])
    dl = duelists(D, team)
    ctx['duelist'] = G({i + 1: f'{p_} {r.won_p90:.1f} ({int(r.duels_won)} ground, {int(r.aerials_won)} aerial)'
                        for i, (p_, r) in enumerate(dl.head(5).iterrows())})
    ctx['foul_profile'] = FOUL_CORNERS[fn._corner(tt, team, 'fouls_p100', 'fouls_own_third_pm')]
    pt = profile_table(D); dp, tp = pt.at[team, 'press_pct'], pt.at[team, 'denial_pct']
    q = PROFILE_QUADRANTS[('t' if tp >= 50 else 'b') + ('r' if dp >= 50 else 'l')]
    ctx['profile'] = ns(press=gr._ord(int(round(dp))), denial=gr._ord(int(round(tp))), quadrant=q.lower(), name=q)
    f = funnel_table(D); fa = f.mean()
    ctx['funnel'] = G({k: ns(pm=NV(f.at[team, k], f[k], team), avg=NV(fa[k]), index=NV(f.at[team, k] / fa[k] * 100),
                             diff=NV(f.at[team, k] / fa[k] * 100 - 100)) for k, _, _ in FUNNEL})
    ctx['exit_profile'] = EXIT_CORNERS[fn._corner(tt, team, 'open_exit_pct', 'restart_exit_pct')]
    ctx['ppda_profile'] = PPDA_CORNERS[fn._corner(tt, team, 'ppda', 'zone_ppda')]
    rg = press_regainers(D, team)
    ctx['regainer'] = G({i + 1: f'{p} {r.regains_p90:.2f} ({int(r.regains)} regains)'
                         for i, (p, r) in enumerate(rg.head(5).iterrows())})
    ctx['n_matches'] = int(b.match_id.nunique()); ctx['n_spells'] = len(b); ctx['n_press_regains'] = len(pr)
    ctx['zone_actions'] = int(zone_ppda_table(D).at[team, 'actions'])
    return ctx


Q1_COLS = ['spells_pm', 'exit_pct', 'exit_vs_opp', 'restart_exit_pct', 'open_exit_pct', 'won_pct', 'won_vs_opp',
           'exit_long_pct', 'opp_long_pct', 'long_vs_opp', 'press_regains_pm', 'press_regain_height',
           'press_regain_middle_pct', 'press_regain_final_pct', 'press_regain_shot_pct', 'ppda', 'zone_ppda']


Q2_COLS = ['mid_spells_pm', 'through_pct', 'through_vs_opp', 'through_pm', 'back_pct', 'back_vs_opp', 'mid_won_pct',
           'mid_won_vs_opp', 'entry_wide_pct', 'entry_centre_pct', 'entry_long_pct', 'mid_regains_pm',
           'mid_regain_tkl_int_pct']
Q3_COLS = ['low_spells_pm', 'box_spells_pm', 'box_spell_pct', 'box_vs_opp', 'low_shot_pct', 'low_won_pct',
           'low_out_pct', 'org_shots_pm', 'org_xg_pm', 'org_xg_per_shot', 'org_goals_pm', 'org_big_chance_pct',
           'org_shots_in_box_pct', 'org_header_pct', 'crosses_pm', 'cross_ok_pct']


Q4_COLS = ['aerial_win_pct', 'aerials_p100', 'duel_win_pct', 'dribbled_p100', 'tackles_p100', 'interceptions_p100',
           'recoveries_p100', 'clearances_p100', 'fouls_p100', 'fouls_own_third_pm', 'fouls_per_duel', 'cards_pm']


def def_org_chapter(D, team, notes=None):
    """Defensive Organisation chapter for report.write_report (gr.REPORT_STRUCTURE has the 3.x subsections). Its
    id is the part id, so it fills part 3: sections whose id is a 3.x subsection id become the subsections, the
    glossary closes it; the League context goes on top. notes: {'assessment': free text, 'league' | 'Q1'..:
    markdown with {placeholders} - see
    def_org_note_context}; a non-empty section note replaces that section's auto findings."""
    from fmptool.gamemodel import report as gr
    rel = reliability(D)
    if notes: notes = gr.fill_notes(notes, def_org_note_context(D, team, rel))
    notes = notes or {}; ctx = gr._Ctx(); F = def_org_findings(D, team, rel)
    name = gc.display_name(team); tt = team_table(D); logos = gr.team_logos(tt.index)
    body = {}
    # build in page order: the first plotly figure built is the one that loads plotly.js
    league = (gr._summary(F['league'], notes.get('league'))
              + gr._plotly(fig_def_profile(D, team, logos=logos), ctx)
              + gr._plotly(fig_funnel(D, team), ctx)
              + gr._details('All defensive-organisation metrics: value, league average, rank (1 = highest value), '
                            'reliability', gr._table(with_rank(tt, team, rel))))
    body['Q1'] = (gr._plotly(fig_buildup_outcomes(D, team), ctx)
                  + gr._plotly(fig_exit_scatter(D, team, logos=logos), ctx)
                  + gr._plotly(fig_long_ball_bars(D, team), ctx)
                  + gr._plotly(fig_press_regain_map(D, team), ctx)
                  + gr._plotly(fig_ppda_scatter(D, team, logos=logos), ctx)
                  + gr._plotly(fig_state(D, team), ctx)
                  + gr._details('High press metrics: value, league average, rank (1 = highest value), reliability',
                                gr._table(with_rank(tt[Q1_COLS], team, rel)))
                  + gr._details('Players: regains after an opponent build-up spell (≥ 270 min)',
                                gr._table(press_regainers(D, team), digits=2)))
    body['Q2'] = (gr._plotly(fig_mid_outcomes(D, team), ctx)
                  + gr._plotly(fig_mid_scatter(D, team, logos=logos), ctx)
                  + gr._plotly(fig_entry_lanes(D, team), ctx)
                  + gr._plotly(fig_entry_map(D, team), ctx)
                  + gr._plotly(fig_state(D, team, 'mid'), ctx)
                  + gr._details('Mid block metrics: value, league average, rank (1 = highest value), reliability',
                                gr._table(with_rank(tt[Q2_COLS], team, rel))))
    body['Q3'] = (gr._plotly(fig_low_scatter(D, team, logos=logos), ctx)
                  + gr._plotly(fig_shots_conceded(D, team), ctx)
                  + gr._plotly(fig_low_outcomes(D, team), ctx)
                  + gr._plotly(fig_state(D, team, 'low'), ctx)
                  + gr._details('Low block metrics: value, league average, rank (1 = highest value), reliability',
                                gr._table(with_rank(tt[Q3_COLS], team, rel))))
    body['Q4'] = (gr._plotly(fig_duel_wins(D, team), ctx)
                  + _duel_podium(duelists(D, team), name)
                  + gr._plotly(fig_activity(D, team), ctx)
                  + gr._plotly(fig_fouls_scatter(D, team, logos=logos), ctx)
                  + gr._details('Duels and discipline metrics: value, league average, rank (1 = highest value), '
                                'reliability', gr._table(with_rank(tt[Q4_COLS], team, rel)))
                  + gr._details('Players: duels, interceptions, recoveries, fouls in organised defence (≥ 270 min)',
                                gr._table(duelists(D, team), digits=1)))
    sec = [('league', 'League context', league)]
    sec += [(sid, t, gr._summary(F[k], notes.get(k)) + body[k])
            for k, (sid, t) in QUESTIONS_DEF_ORG.items() if k in body]
    return dict(id=CHAPTER_ID, title='Defensive Organisation', sections=sec, ctx=ctx, intro=DEF_ORG_METHOD,
                assessment=notes.get('assessment'))
