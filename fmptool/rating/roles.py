"""Role profiles (layer on top of the rating). Step 1: CIES-style areas of play per player-team-season.

Six areas of play (CIES Football Observatory, Monthly Report 98), counted as ACTIVITY (attempts, not success) from the
action tables, per 90, then as a percentile among teammates (same team-season, >= MIN_TEAM minutes, keepers excluded):
  ground     tackles, interceptions, recoveries, blocks, clearances not headed
  aerial     aerial duels (won or lost), headed clearances
  distrib    open-play passes
  creation   key passes (pass before a teammate's shot) + open-play crosses
  take_on    take-on attempts + progressive carries
  finishing  non-penalty shots
Extra style features (for checking / later clustering): mean x of on-ball actions, share of touches in the final third,
share of touches in the central lane (inverted full-backs), mean pass length, share of team actions while on the pitch.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from fmptool import paths
from fmptool.gamemodel import core

R = paths.OUTPUTS / 'rating'
AREAS = ['ground', 'aerial', 'distrib', 'creation', 'take_on', 'finishing']
MIN_TEAM = 900          # minutes for a teammate to enter the comparison pool
SHOTS = ['shot', 'shot_freekick']


def areas_season(key, season):
    d = R / 'actions' / key / season
    a = pd.read_csv(d / 'actions.csv.gz', low_memory=False,
                    usecols=['match_id', 'action_id', 'team_id', 'team', 'player_id', 'player', 'is_gk', 'type',
                             'result', 'bodypart', 'x', 'y', 'end_x', 'end_y', 'duel_loser_id', 'set_piece'])
    seg = pd.read_csv(d / 'segments.csv.gz')
    a = a[a.player_id.notna()].sort_values(['match_id', 'action_id']).reset_index(drop=True)
    T = a.type
    head = a.bodypart.eq('head')
    prog = pd.Series(core.is_progressive(a.x, a.y, a.end_x, a.end_y), index=a.index).fillna(False).astype(bool)
    nxt = a.groupby('match_id')[['type', 'team_id', 'player_id']].shift(-1)
    key_pass = (T.isin(['pass', 'cross']) & (a.result == 'success') & nxt.type.isin(SHOTS)
                & (nxt.team_id == a.team_id) & (nxt.player_id != a.player_id))
    plen = np.hypot((a.end_x - a.x) * 1.05, (a.end_y - a.y) * 0.68)
    f = pd.DataFrame({
        'player_id': a.player_id, 'team_id': a.team_id,
        'ground': T.isin(['tackle', 'interception', 'recovery', 'shot_block', 'pass_block']) | ((T == 'clearance') & ~head),
        'aerial': (T == 'aerial') | ((T == 'clearance') & head),
        'distrib': T == 'pass',
        'creation': key_pass | (T == 'cross'),
        'take_on': (T == 'take_on') | ((T == 'carry') & prog),
        'finishing': T.isin(SHOTS),
        'touch': T != 'carry', 'x_sum': np.where(T != 'carry', a.x, 0.0),
        'final3': (T != 'carry') & (a.x >= 66.7), 'central': (T != 'carry') & a.y.between(33.3, 66.7),
        'pass_n': T == 'pass', 'pass_len': np.where(T == 'pass', plen, 0.0)})
    c = f.groupby(['player_id', 'team_id']).sum(numeric_only=True)
    # aerial duels lost (merged pairs keep the winner's row)
    lost = a[(T == 'aerial') & a.duel_loser_id.notna()]
    lost = lost.assign(lt=np.nan)
    if len(lost):
        # loser's team = the other team of the match
        teams = a.groupby('match_id').team_id.unique()
        lost['lt'] = [next((t for t in teams[m] if t != tm), None) for m, tm in zip(lost.match_id, lost.team_id)]
        ll = lost.groupby(['duel_loser_id', 'lt']).size()
        ll.index.names = ['player_id', 'team_id']
        c['aerial'] = c.aerial.add(ll.reindex(c.index).fillna(0), fill_value=0)
    team_touch = f.groupby('team_id').touch.sum()
    # minutes and role mix from the formation segments
    seg['side'] = np.where(seg.role.str.contains('left'), 'L', np.where(seg.role.str.contains('right'), 'R', 'C'))
    seg['wb'] = seg.role.str.contains('wing-back')
    m = seg.groupby(['playerId', 'contestantId']).agg(sec=('sec', 'sum'), matches=('match_id', 'nunique'))
    m.index.names = ['player_id', 'team_id']
    g = seg.groupby(['playerId', 'contestantId', 'role_group']).sec.sum().reset_index()
    g = g.sort_values('sec', ascending=False).drop_duplicates(['playerId', 'contestantId'])
    rg = g.set_index(['playerId', 'contestantId'])
    rg.index.names = ['player_id', 'team_id']
    sd = seg.assign(L=seg.sec * (seg.side == 'L'), Rr=seg.sec * (seg.side == 'R'), WB=seg.sec * seg.wb)
    sd = sd.groupby(['playerId', 'contestantId'])[['L', 'Rr', 'WB', 'sec']].sum()
    sd.index.names = ['player_id', 'team_id']
    out = c.join(m, how='inner')
    out['minutes'] = out.sec / 60
    out['role_group'] = rg.role_group.reindex(out.index)
    out['role_share'] = (rg.sec / m.sec).reindex(out.index)
    out['left_share'] = (sd.L / sd.sec).reindex(out.index)
    out['right_share'] = (sd.Rr / sd.sec).reindex(out.index)
    out['wb_share'] = (sd.WB / sd.sec).reindex(out.index)
    for k in AREAS:
        out[k + '_90'] = out[k] / out.minutes * 90
    out['mean_x'] = out.x_sum / out.touch
    out['final3_share'] = out.final3 / out.touch
    out['central_share'] = out.central / out.touch
    out['pass_len'] = out.pass_len / out.pass_n.where(out.pass_n > 0)
    # share of the team's touches while on the pitch (team touches scaled to his minutes)
    tm = seg.groupby('contestantId').match_id.nunique()
    tid = out.index.get_level_values('team_id')
    out['team_share'] = out.touch / (team_touch.reindex(tid).values * out.minutes.values / (90 * tm.reindex(tid).values))
    # percentiles among teammates (CIES: activity relative to teammates; 50 = team median)
    out = out.reset_index()
    names = a.drop_duplicates('player_id', keep='last').set_index('player_id').player
    tnames = a.drop_duplicates('team_id').set_index('team_id').team
    out['player'] = out.player_id.map(names)
    out['team'] = out.team_id.map(tnames)
    out = out[out.role_group != 'GK']
    for k in AREAS:
        col = []
        for _, t in out.groupby('team_id'):
            pool = np.sort(t.loc[t.minutes >= MIN_TEAM, k + '_90'].values)
            v = t[k + '_90'].values
            p = ((np.searchsorted(pool, v, 'left') + np.searchsorted(pool, v, 'right')) / 2 / max(len(pool), 1) * 100
                 if len(pool) else np.full(len(v), np.nan))
            col.append(pd.Series(p, index=t.index))
        out[k + '_tm'] = pd.concat(col)
    out.insert(0, 'season', season)
    out.insert(0, 'league', key)
    keep = (['league', 'season', 'player_id', 'player', 'team_id', 'team', 'role_group', 'role_share', 'minutes',
             'matches', 'left_share', 'right_share', 'wb_share'] + [k + '_90' for k in AREAS] + [k + '_tm' for k in AREAS]
            + ['mean_x', 'final3_share', 'central_share', 'pass_len', 'team_share'])
    return out[keep]


# ---------------------------------------------------------------------------------------------------------------------
# Step 2: KPI candidates per player-team-season (quality measures: rates, value, possession-adjusted volumes)
DEF_TYPES = ['tackle', 'interception', 'clearance', 'shot_block', 'pass_block', 'recovery']
PASS_TYPES = ['pass', 'cross']


def kpis_season(key, season):
    d = R / 'actions' / key / season
    a = pd.read_csv(d / 'actions.csv.gz', low_memory=False,
                    usecols=['match_id', 'action_id', 'team_id', 'player_id', 'type', 'result', 'bodypart',
                             'x', 'y', 'end_x', 'end_y', 'duel_loser_id', 'xg_proxy'])
    v = pd.read_csv(R / 'values' / key / season / 'values.csv.gz', usecols=['match_id', 'action_id', 'vaep',
                                                                              'offensive', 'defensive'])
    a = a.merge(v, on=['match_id', 'action_id'], how='left')
    a = a.sort_values(['match_id', 'action_id']).reset_index(drop=True)
    seg = pd.read_csv(d / 'segments.csv.gz')
    T, ok = a.type, a.result == 'success'
    # possession share per team-season from on-ball actions (touches, carries excluded)
    tch = a[T != 'carry']
    own = tch.groupby('team_id').size()
    tot = tch.groupby('match_id').size()
    tm_matches = tch.groupby('team_id').match_id.unique()
    poss = pd.Series({t: own[t] / tot[m].sum() for t, m in tm_matches.items()})
    a = a[a.player_id.notna()].copy()
    T, ok = a.type, a.result == 'success'
    prog = pd.Series(core.is_progressive(a.x, a.y, a.end_x, a.end_y), index=a.index).fillna(False).astype(bool)
    plen = np.hypot((a.end_x - a.x) * 1.05, (a.end_y - a.y) * 0.68)
    box_end = (a.end_x >= 83) & a.end_y.between(21.1, 78.9)
    nxt = a.groupby('match_id')[['type', 'team_id', 'player_id', 'xg_proxy']].shift(-1)
    key_pass = (T.isin(PASS_TYPES) & ok & nxt.type.isin(['shot', 'shot_freekick']) & (nxt.team_id == a.team_id)
                & (nxt.player_id != a.player_id))
    isp = T.isin(PASS_TYPES)
    f = pd.DataFrame({
        'player_id': a.player_id, 'team_id': a.team_id,
        'vaep': a.vaep.fillna(0), 'def_vaep': np.where(T.isin(DEF_TYPES), a.vaep.fillna(0), 0),
        'pass_vaep': np.where(isp, a.vaep.fillna(0), 0), 'carry_vaep': np.where(T.isin(['carry', 'take_on']), a.vaep.fillna(0), 0),
        'tackles': T == 'tackle', 'tackles_won': (T == 'tackle') & ok, 'interceptions': T == 'interception',
        'recoveries': T == 'recovery', 'recov_high': (T == 'recovery') & (a.x >= 50), 'blocks': T.isin(['shot_block', 'pass_block']),
        'clearances': T == 'clearance', 'aerial_won': T == 'aerial', 'fouls': T == 'foul',
        'cards': a.result.isin(['yellow_card', 'red_card']), 'bad_touch': T == 'bad_touch',
        'passes': isp, 'passes_ok': isp & ok, 'prog': isp & prog, 'prog_ok': isp & prog & ok,
        'long': isp & (plen >= 30), 'long_ok': isp & (plen >= 30) & ok,
        'final3': isp & ok & (a.x < 66.7) & (a.end_x >= 66.7), 'box_entry': (isp | (T == 'carry')) & ok & box_end & (a.x < 83),
        'carry_prog': (T == 'carry') & prog, 'take_ons': T == 'take_on', 'take_ons_won': (T == 'take_on') & ok,
        'crosses': T == 'cross', 'crosses_ok': (T == 'cross') & ok, 'key_passes': key_pass,
        'xa': np.where(key_pass, nxt.xg_proxy.fillna(0), 0.0)})
    c = f.groupby(['player_id', 'team_id']).sum(numeric_only=True)
    teams = a.groupby('match_id').team_id.unique()
    lost = a[(T == 'aerial') & a.duel_loser_id.notna()]
    if len(lost):
        lt = [next((t for t in teams[m] if t != tm), None) for m, tm in zip(lost.match_id, lost.team_id)]
        ll = lost.assign(lt=lt).groupby(['duel_loser_id', 'lt']).size()
        ll.index.names = ['player_id', 'team_id']
        c['aerial_lost'] = ll.reindex(c.index).fillna(0)
    else:
        c['aerial_lost'] = 0
    ch = R / 'roles' / 'challenges' / f'{key}_{season}.csv'
    dp = pd.read_csv(ch).set_index(['player_id', 'team_id']).dribbled_past if ch.exists() else pd.Series(dtype=float)
    c['dribbled_past'] = dp.reindex(c.index).fillna(0)
    pm = pd.read_csv(R / 'player_matches' / key / f'{season}.csv.gz', low_memory=False)
    tcol = 'team_id' if 'team_id' in pm else None
    if tcol:
        cd = pm.groupby(['player_id', 'team_id']).clr_danger.sum()
        c['clr_danger'] = cd.reindex(c.index).fillna(0)
    m = seg.groupby(['playerId', 'contestantId']).sec.sum() / 60
    m.index.names = ['player_id', 'team_id']
    c['minutes'] = m.reindex(c.index)
    c = c[c.minutes > 0]
    p90 = 90 / c.minutes
    tid = c.index.get_level_values('team_id')
    padj = pd.Series(0.5 / (1 - poss.reindex(tid).values), index=c.index)   # defensive volume vs opponent possession
    k = pd.DataFrame(index=c.index)
    k['minutes'] = c.minutes
    k['possession'] = poss.reindex(tid).values
    # value
    k['vaep_90'] = c.vaep * p90
    k['def_vaep_90'] = c.def_vaep * p90
    k['pass_vaep_90'] = c.pass_vaep * p90
    k['carry_vaep_90'] = c.carry_vaep * p90
    # defending
    k['tackle_duel_pct'] = 100 * c.tackles_won / (c.tackles + c.dribbled_past).where(c.tackles + c.dribbled_past > 0)
    k['dribbled_past_padj'] = c.dribbled_past * p90 * padj
    k['tackles_won_padj'] = c.tackles_won * p90 * padj
    k['interceptions_padj'] = c.interceptions * p90 * padj
    k['recoveries_padj'] = c.recoveries * p90 * padj
    k['recov_high_share'] = 100 * c.recov_high / c.recoveries.where(c.recoveries > 0)
    k['blocks_padj'] = c.blocks * p90 * padj
    k['clearances_padj'] = c.clearances * p90 * padj
    if 'clr_danger' in c:
        k['clr_danger_90'] = c.clr_danger * p90
    k['aerial_pct'] = 100 * c.aerial_won / (c.aerial_won + c.aerial_lost).where(c.aerial_won + c.aerial_lost > 0)
    k['aerials_won_90'] = c.aerial_won * p90
    k['fouls_90'] = c.fouls * p90
    k['cards_90'] = c.cards * p90
    # ball
    k['pass_pct'] = 100 * c.passes_ok / c.passes.where(c.passes > 0)
    k['prog_passes_90'] = c.prog_ok * p90
    k['prog_pass_pct'] = 100 * c.prog_ok / c.prog.where(c.prog > 0)
    k['long_pass_pct'] = 100 * c.long_ok / c.long.where(c.long > 0)
    k['final3_passes_90'] = c.final3 * p90
    k['box_entries_90'] = c.box_entry * p90
    k['prog_carries_90'] = c.carry_prog * p90
    k['take_on_pct'] = 100 * c.take_ons_won / c.take_ons.where(c.take_ons > 0)
    k['take_ons_won_90'] = c.take_ons_won * p90
    k['cross_pct'] = 100 * c.crosses_ok / c.crosses.where(c.crosses > 0)
    k['crosses_ok_90'] = c.crosses_ok * p90
    k['key_passes_90'] = c.key_passes * p90
    k['xa_90'] = c.xa * p90
    k['bad_touch_90'] = c.bad_touch * p90
    k = k.reset_index()
    k.insert(0, 'season', season)
    k.insert(0, 'league', key)
    return k


# ---------------------------------------------------------------------------------------------------------------------
# Step 3: FM-style roles and role scores (config: fmptool/rating/role_kpis.json, agreed 12 Dec 2026; replaces CIES)
import json as _json  # noqa: E402
from pathlib import Path as _Path  # noqa: E402

CFG = _json.loads((_Path(__file__).with_name('role_kpis.json')).read_text(encoding='utf-8'))
EPS = 0.05               # per-90 floor in the log ratio
RANK_MIN = 270           # minutes for a role score (as the season rating)
REL = ['n_touch', 'n_prog_pass', 'n_long', 'n_prog_carry', 'n_box_entry', 'n_cross', 'n_take_on']


def challenges_season(key, season):
    """Opta challenges (typeId 45, dribbled past) per player-team from the raw events, cached by file times."""
    import glob
    import os
    from fmptool import leagues
    from fmptool.common import io
    out = R / 'roles' / 'challenges' / f'{key}_{season}.csv'
    files = sorted(glob.glob(os.path.join(leagues.season_dir(key, season), '*.parquet')))
    if out.exists() and files and out.stat().st_mtime >= max(os.path.getmtime(f) for f in files):
        return pd.read_csv(out)
    rows = []
    for f in files:
        e, _ = io._read_one(f)
        c = e.loc[e.typeId == 45, ['playerId', 'contestantId']]
        if len(c):
            rows.append(c.value_counts().rename('n').reset_index())
    r = (pd.concat(rows).groupby(['playerId', 'contestantId']).n.sum().reset_index() if rows
         else pd.DataFrame(columns=['playerId', 'contestantId', 'n']))
    r.columns = ['player_id', 'team_id', 'dribbled_past']
    out.parent.mkdir(parents=True, exist_ok=True)
    r.to_csv(out, index=False)
    return r


def _gridsum(d, prefix, xs, ys):
    return d[[f'{prefix}{i}_{j}' for i in xs for j in ys]].sum(axis=1)


REL_ALL = ['n_touch', 'n_pass', 'n_prog_pass', 'n_long', 'n_cross', 'n_key', 'n_box_entry', 'n_prog_carry', 'n_take_on',
           'n_shot', 'n_tackle', 'n_interception', 'n_recovery', 'n_aerial', 'n_clear']


def _features(d):
    """Team-relative activity (z_*) and location shares (s_*) for every outfielder of one league season."""
    d = d.copy()
    d['n_aerial'] = d.n_aerial_won + d.get('n_aerial_lost', 0)
    d['n_clear'] = d.n_clear_head + d.n_clear_foot
    played = d.groupby('team_id').matches.max()
    tmin = (900 * np.minimum(1, played / 34)).clip(lower=270).reindex(d.team_id).values
    p90 = d[REL_ALL].div(d.minutes, axis=0) * 90
    tm = p90[d.minutes.values >= tmin].assign(team_id=d.team_id).groupby('team_id')[REL_ALL].mean()
    rel = pd.DataFrame(np.log((p90.values + EPS) / (tm.reindex(d.team_id).values + EPS)),
                       columns=['z_' + c[2:] for c in REL_ALL], index=d.index)
    n = d.n_touch
    t = d[[c for c in d if c.startswith('t_')]].values.astype(float)
    tp = t / np.maximum(t.sum(1, keepdims=True), 1)
    with np.errstate(divide='ignore', invalid='ignore'):
        ent = -(np.where(tp > 0, tp * np.log(tp), 0)).sum(1)
    sh = pd.DataFrame({
        's_wide_adv': d.n_touch_wide_adv / n, 's_central_mid': d.n_touch_central_mid / n,
        's_final3': d.n_touch_final3 / n, 's_opp_half': d.n_touch_opp_half / n,
        's_central_all': _gridsum(d, 't_', range(12), [0, 1]) / n, 's_box': _gridsum(d, 't_', [10, 11], [0, 1]) / n,
        's_wide': _gridsum(d, 't_', range(12), [3]) / n, 's_wide_f3': _gridsum(d, 't_', range(8, 12), [2, 3]) / n,
        's_halfspace_f3': _gridsum(d, 't_', range(8, 12), [1, 2]) / n, 's_deep': _gridsum(d, 't_', range(4), range(4)) / n,
        's_deep_central': _gridsum(d, 't_', range(4), [0, 1]) / n, 'z_entropy': ent,
        's_def_height': d.def_x_sum / d.n_def_step.where(d.n_def_step > 0),
        's_aggr': (d.n_tackle + d.n_interception + d.n_foul) / (d.n_tackle + d.n_interception + d.n_foul + d.n_clear_head
                                                                + d.n_clear_foot + d.n_block).replace(0, np.nan),
        's_def_vol': np.log((d.n_tackle + d.n_interception + d.n_recovery + d.n_foul) / d.minutes * 90 + EPS)},
        index=d.index)
    return d, pd.concat([rel, sh], axis=1)


def _recipe(z, parts):
    return sum((-z[p[1:]] if p.startswith('-') else z[p]) for p in parts) / len(parts)


def _group_of(d):
    side = d.left_share + d.right_share
    am = d.role_group == 'AM'
    return np.select([am & (side >= 0.5), am, d.role_group == 'W'], ['WIDE', 'CM', 'WIDE'], d.role_group)


ROLES_V = 3                  # frame version (hybrid assignment, 15 Dec 2026): older caches are rebuilt
FEAT_LABELS = {
    'z_touch': 'Touches', 'z_pass': 'Passes', 'z_prog_pass': 'Progressive passes', 'z_long': 'Long passes',
    'z_cross': 'Crosses', 'z_key': 'Key passes', 'z_box_entry': 'Box entries', 'z_prog_carry': 'Progressive carries',
    'z_take_on': 'Take-ons', 'z_shot': 'Shots', 'z_tackle': 'Tackles', 'z_interception': 'Interceptions',
    'z_recovery': 'Recoveries', 'z_aerial': 'Aerial duels', 'z_clear': 'Clearances', 'z_entropy': 'Spread of touches',
    's_box': 'Share of touches in the box', 's_wide': 'Share of touches in the wide channels',
    's_final3': 'Share of touches in the final third', 's_wide_f3': 'Share of touches wide in the final third',
    's_halfspace_f3': 'Share of touches in the half-spaces of the final third',
    's_deep': 'Share of touches in his own third', 's_deep_central': 'Share of touches centrally in his own third',
    's_central_mid': 'Share of touches in central midfield', 's_central_all': 'Share of touches in the central lanes',
    's_wide_adv': 'Share of touches in advanced wide areas', 's_opp_half': "Share of touches in the opponent's half"}


def _recipes(g):
    """Every recipe of an outfield group: specialist roles, the AM-slot pair (CM group), the standard role's own
    recipe where it has one (DM, WIDE)."""
    rec = {k: v['mean'] for k, v in g['roles'].items()}
    if g.get('am_split'):
        rec.update(dict(g['am_split'].values()))
    if g.get('standard_recipe'):
        rec[g['standard']] = g['standard_recipe']
    return rec


def _am_roles(g):
    return [v[0] for v in g['am_split'].values()] if g.get('am_split') else []


def _gate(g, role, z, x):
    """Can the player take this role at all (position rules, not the score): Advanced WB final-third gate,
    Overlapping CB outer CBs of a back three, CM group CM roles for CM slots / AM pair for AM slots."""
    ok = pd.Series(True, index=x.index)
    spec = g['roles'].get(role, {})
    if spec.get('gate'):
        ok &= z[spec['gate'][0]] > spec['gate'][1]
    if spec.get('only_outer3'):
        ok &= x.outer3_share >= 0.5
    if g.get('am_split'):
        am = x.role_group == 'AM'
        ok &= am if role in _am_roles(g) else ~am
    return ok


def _assign(x, group):
    """Keepers: Sweeper Keeper vs Traditional Keeper from the build-up score (outfield groups: _finalize)."""
    g = CFG['groups'][group]
    x = x.copy()
    hi, lo = g['roles_hi_lo']
    bu = x['buildup']
    x['role'] = np.where(bu >= 0, hi, lo)
    x['near'] = np.where(bu >= 0, lo, hi)
    x['margin'] = bu.abs()
    x['near_label'] = np.where(bu.abs() < 0.25, 'close', np.where(bu.abs() < 0.6, 'some way off', 'clear'))
    x['fallback'] = False
    x['tag'] = ''
    x['oop'] = ''
    x['style'] = ''
    return x


def _finalize(x):
    """Outfield roles, hybrid (Marco, 15 Dec 2026): a role is eligible when its gate allows it and its raw recipe
    score (rc|) reaches tau; among eligible roles the highest percentile (pc|, mid-rank among the group's regulars
    of the league season) wins; none eligible -> the standard role (fallback). AM slots always take the better of
    Attacking Midfielder / Outlet AM. Also nearest role (highest percentile among the other roles his position
    allows), crossing/carrying tag and out-of-possession band."""
    tau, band = CFG['tau'], CFG['oop_band']
    parts = []
    for group, y in x.groupby('grp', sort=False):
        g = CFG['groups'][group]
        y = y.copy()
        rec = _recipes(g)
        reg = y.regular.values.astype(bool)
        for r in rec:
            raw = y['rc|' + r].values.astype(float)
            y['pc|' + r] = _midrank(pd.Series(raw[reg]), raw)
            y['th|' + r] = float(_midrank(pd.Series(raw[reg]), np.array([tau]))[0])
        P = pd.DataFrame({r: y['pc|' + r].values for r in rec}, index=y.index)
        G = pd.DataFrame({r: y['gt|' + r].values.astype(bool) for r in rec}, index=y.index)
        R = pd.DataFrame({r: y['rc|' + r].values for r in rec}, index=y.index)
        amr = _am_roles(g)
        E = G & (R >= tau)
        for r in amr:
            E[r] = G[r]
        S = P.where(E, -1.0)
        ok = S.max(axis=1) >= 0
        role = pd.Series(g['standard'], index=y.index)
        role[ok] = S.idxmax(axis=1)[ok]
        y['role'] = role
        y['fallback'] = ~ok.values
        near, gap, lab = [], [], []
        std = g['standard']
        for i in y.index:
            r = role[i]
            cand = P.loc[i][G.loc[i]].drop(labels=[r], errors='ignore').dropna()
            if not len(cand):
                near.append(''); gap.append(np.nan); lab.append(''); continue
            n = cand.idxmax(); near.append(n)
            if ok[i]:                       # percentile points between the role and the next one
                d = P.at[i, r] - cand.max(); gap.append(d)
                lab.append('close' if d < 10 else 'some way off' if d < 25 else 'clear')
            else:                           # fallback: how far the closest role is from becoming possible
                d = tau - R.at[i, n]; gap.append(d)
                lab.append('close' if d < 0.15 else 'some way off' if d < 0.4 else 'clear')
        y['near'], y['margin'], y['near_label'] = near, gap, lab
        y['style'] = np.where(y.style_score > 0, 'Crossing', 'Carrying')
        y['tag'] = np.where(y.role.isin(g.get('tagged', [])), y['style'], '')
        hi, lo = g['oop']['labels']
        y['oop'] = np.where(y.oop_score >= band, hi, np.where(y.oop_score <= -band, lo, 'Balanced'))
        parts.append(y)
    return pd.concat(parts).loc[x.index] if parts else x


def fm_frame(feat, pool_min):
    """FM-style roles for the outfield groups of one league season (rolesys.features_season): raw recipe scores
    (rc|, ungated), gates (gt|), the recipe features (fv|), then the hybrid assignment (_finalize)."""
    d, F = _features(feat.reset_index(drop=True))
    d['grp'] = _group_of(d)
    reg = (d.minutes >= pool_min) & (d.role_share >= 0.6)
    out = []
    for group, g in CFG['groups'].items():
        if g.get('keeper'):
            continue
        m = (d.grp == group).values
        if not m.any():
            continue
        x = d[m].copy()
        r = reg[m]
        Fm = F[m]
        z = (Fm - Fm[r].mean()) / Fm[r].std()
        rec = _recipes(g)
        for role, parts in rec.items():
            x['rc|' + role] = _recipe(z, parts)
            x['gt|' + role] = _gate(g, role, z, x).values
        for f in sorted({p.lstrip('-') for v in rec.values() for p in v}):
            x['fv|' + f] = Fm[f]
        x['style_score'] = z['z_cross'] - (z['z_prog_carry'] + z['z_take_on']) / 2
        x['oop_score'] = _recipe(z, g['oop']['mean'])
        x['regular'] = r
        x['roles_v'] = ROLES_V
        out.append(x)
    return _finalize(pd.concat(out))


def gk_frame(gk, pool_min):
    """Keepers: Sweeper Keeper vs Traditional Keeper on build-up involvement (rolesys.gk_features_season)."""
    g = CFG['groups']['GK']
    x = gk.reset_index(drop=True).copy()
    x['long_share'] = x.gk_long / x.gk_pass.where(x.gk_pass > 0)
    x['open90'] = x.gk_open_pass / x.minutes * 90
    x['short_gk'] = x.gk_goalkick_short / x.gk_goalkick.where(x.gk_goalkick > 0)
    r = x.minutes >= pool_min
    f = x[['long_share', 'open90', 'short_gk']]
    z = (f - f[r].mean()) / f[r].std()
    x['buildup'] = _recipe(z, g['buildup'])
    x['oop_score'] = np.nan
    x['regular'] = r
    x['grp'] = 'GK'
    x['role_share'] = 1.0
    x['roles_v'] = ROLES_V
    x = _assign(x, 'GK')
    # keeper KPIs
    x['ss_shrunk'] = 100 * x.gk_prevented_np / (x.gk_shots_np + 485)
    x['open_pass_pct'] = 100 * x.gk_open_pass_ok / x.gk_open_pass.where(x.gk_open_pass > 0)
    x['open_passes_90'] = x.gk_open_pass / x.minutes * 90
    x['long_pass_pct_gk'] = 100 * x.gk_long_ok / x.gk_long.where(x.gk_long > 0)
    x['sweeper_90'] = (x.gk_sweeper + x.gk_out_box) / x.minutes * 90
    x['claim_rate'] = 100 * (x.gk_claim + x.gk_punch) / x.gk_crosses_faced.where(x.gk_crosses_faced > 0)
    x['claims_90'] = (x.gk_claim + x.gk_punch) / x.minutes * 90
    return x


# --- blending with last season (Marco, 12 Dec 2026): below BLEND_MIN minutes the role-style scores are a minutes-
# weighted mix of this season and last season (any of our leagues, same group); last season counts for at most
# BLEND_MIN - this season's minutes, so its weight fades out at BLEND_MIN.
BLEND_MIN = 900
SCORE_COLS_EXTRA = ['style_score', 'oop_score', 'buildup']


def _score_cols(df):
    return [c for c in df.columns if c.startswith('rc|')] + [c for c in SCORE_COLS_EXTRA if c in df.columns]


def frame_season(key, season, pool_min, cache=False):
    """Role-score frame (outfield + keepers) of one league season; cached for completed seasons."""
    from fmptool.rating import rolesys
    dst = R / 'roles' / 'frames' / f'{key}_{season}.csv.gz'
    src = R / 'actions' / key / season / 'actions.csv.gz'
    if cache and dst.exists() and src.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        old = pd.read_csv(dst, low_memory=False)
        if 'roles_v' in old.columns and (old.roles_v == ROLES_V).all():   # older frame versions are rebuilt
            return old
    x = pd.concat([fm_frame(rolesys.features_season(key, season), pool_min),
                   gk_frame(rolesys.gk_features_season(key, season), pool_min)], ignore_index=True)
    if cache:
        keep = (['league', 'season', 'player_id', 'player', 'team_id', 'team', 'grp', 'role_group', 'minutes', 'role',
                 'roles_v'] + _score_cols(x) + [c for c in x.columns if c.startswith('gt|')])
        dst.parent.mkdir(parents=True, exist_ok=True)
        x[keep].to_csv(dst, index=False)
    return x


def previous_season(season):
    a, b = season.split('-')
    return f'{int(a) - 1}-{int(b) - 1}'


def previous_frames(season):
    """Last season's role-score frames for all our leagues (cached)."""
    from fmptool import leagues
    prev = previous_season(season)
    out = []
    for lg in leagues.LEAGUES:
        if (R / 'actions' / lg.key / prev / 'actions.csv.gz').exists():
            out.append(frame_season(lg.key, prev, 900, cache=True))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def blend(cur, prev, blend_min=BLEND_MIN):
    """Re-assign roles of players under blend_min minutes from a minutes-weighted mix with last season's scores."""
    cur = cur.copy()
    cur['blend_prev_min'] = 0.0
    if prev is None or not len(prev):
        return cur
    cols = [c for c in _score_cols(cur) if c in prev.columns]
    pv = prev[['player_id', 'grp', 'minutes'] + cols].copy()
    w = pv.minutes
    agg = pv[cols].mul(w, axis=0).groupby([pv.player_id, pv.grp]).sum(min_count=1)
    wsum = pv[cols].notna().mul(w, axis=0).groupby([pv.player_id, pv.grp]).sum()
    pm = agg / wsum.replace(0, np.nan)
    pmin = w.groupby([pv.player_id, pv.grp]).sum()
    idx = pd.MultiIndex.from_arrays([cur.player_id, cur.grp])
    prev_min = pmin.reindex(idx).fillna(0).values
    wp = np.minimum(prev_min, np.maximum(0, blend_min - cur.minutes.values))
    has = wp > 0
    if not has.any():
        return cur
    P = pm.reindex(idx)
    for c in cols:
        a = cur[c].values.astype(float)
        p = P[c].values.astype(float)
        mix = (cur.minutes.values * a + wp * p) / (cur.minutes.values + wp)
        cur[c] = np.where(has & ~np.isnan(a) & ~np.isnan(p), mix, a)      # role menu follows this season's slot
    cur['blend_prev_min'] = np.where(has, wp, 0.0)
    if (cur.grp != 'GK').all():
        return _finalize(cur)
    parts = []
    for group in cur.grp.unique():
        m = (cur.grp == group).values
        sub = cur[m]
        upd = _assign(sub[has[m]], group) if has[m].any() else sub.iloc[0:0]
        parts.append(pd.concat([sub[~has[m]], upd]))
    return pd.concat(parts).sort_index()


def _midrank(ref, v):
    """Mid-rank percentile (0-100) of v against the non-missing values of ref; NaN stays NaN."""
    p = np.sort(ref.dropna().values.astype(float))
    v = np.asarray(v, float)
    q = (np.searchsorted(p, v, 'left') + np.searchsorted(p, v, 'right')) / 2 / max(len(p), 1) * 100
    return np.where(np.isnan(v) | (len(p) == 0), np.nan, q)


def _radar_prev(prev):
    """Last season's radar percentiles per (player, group): his main row in the group (most minutes), ranked within
    that league's group players with >= 900 min (cached frames hold no regular flag)."""
    out = {}
    if prev is None or not len(prev) or not any(c.startswith('rc|') for c in prev.columns):
        return out
    for (league, group), y in prev.groupby(['league', 'grp']):
        radar = CFG['groups'].get(group, {}).get('radar', [])
        if not radar:
            continue
        y = y.sort_values('minutes', ascending=False).drop_duplicates('player_id')
        pool = y[y.minutes >= 900]
        pct = {r: _midrank(pool['rc|' + r], y['rc|' + r]) for r in radar if 'rc|' + r in y}
        for i, (pid, mins) in enumerate(zip(y.player_id, y.minutes)):
            if mins < 900:
                continue
            key = (pid, group)
            if key in out and out[key][1] >= mins:
                continue
            gt = {r: bool(y['gt|' + r].iloc[i]) if 'gt|' + r in y else True for r in radar}
            out[key] = [[r, None if r not in pct or np.isnan(pct[r][i]) or not gt[r] else int(round(pct[r][i]))]
                        for r in radar], mins
    return {k: dict(axes=v[0], minutes=int(round(v[1]))) for k, v in out.items()}


def _calc_ref(y, g):
    """Group reference for the calculation card: regulars' mean and sd of every recipe feature (as in fm_frame)."""
    reg = y[y.regular.astype(bool)]
    feats = sorted({p.lstrip('-') for v in _recipes(g).values() for p in v})
    return dict(pool=int(len(reg)), feats=feats,
                mean={f: float(reg['fv|' + f].mean()) for f in feats}, sd={f: float(reg['fv|' + f].std()) for f in feats})


def _calc(r, g, ref):
    """One player's role calculation, for the 'How this role was worked out' card: features (value, group mean, sd,
    z), each recipe (terms, score this season, score used after blending, gate, eligible, percentile, threshold)."""
    tau = CFG['tau']
    z = {f: (float(r['fv|' + f]) - ref['mean'][f]) / ref['sd'][f] if pd.notna(r['fv|' + f]) else None for f in ref['feats']}
    rn = lambda v: None if v is None or pd.isna(v) else round(float(v), 3)
    feats = [[f, FEAT_LABELS.get(f, f), rn(r['fv|' + f]), rn(ref['mean'][f]), rn(ref['sd'][f]), rn(z[f])] for f in ref['feats']]
    amr = _am_roles(g)
    recs = []
    for role, parts in _recipes(g).items():
        terms = [[p.lstrip('-'), -1 if p.startswith('-') else 1] for p in parts]
        vals = [z[f] * sg for f, sg in terms if z[f] is not None]
        this = sum(vals) / len(parts) if len(vals) == len(parts) else None
        gate = bool(r['gt|' + role])
        used = float(r['rc|' + role])
        elig = gate and (role in amr or used >= tau)
        recs.append([role, terms, rn(this), rn(used), gate, elig, None if pd.isna(r['pc|' + role]) else int(round(r['pc|' + role])),
                     round(float(r['th|' + role]), 1)])
    return dict(pool=ref['pool'], tau=tau, standard=g['standard'], am_slot=bool(amr) and r.role_group == 'AM',
                feats=feats, recipes=recs)


def _kpi_list(role, style):
    return CFG['kpis'].get(f'{role}|{style}') or CFG['kpis'][role]


def role_scores(key, season, pool_min):
    """Per player-team of every group: role, tag, nearest role, out-of-possession band, score for every role of the
    group (wing roles in the player's own crossing / carrying variant), KPI values + percentiles of his role."""
    from fmptool.rating import rolesys
    challenges_season(key, season)
    feat = rolesys.features_season(key, season)
    prev = previous_frames(season)
    x = blend(fm_frame(feat, pool_min), prev)
    kp = kpis_season(key, season).drop(columns=['minutes', 'possession'])
    x = x.merge(kp, on=['league', 'season', 'player_id', 'team_id'], how='left')
    x['np_xg_90'] = x.xg / x.minutes * 90
    x['shots_90'] = x.n_shot / x.minutes * 90
    x['xg_per_shot'] = x.xg / x.n_shot.where(x.n_shot >= 5)
    x['box_touches_90'] = _gridsum(x, 't_', [10, 11], [0, 1]) / x.minutes * 90
    gk = blend(gk_frame(rolesys.gk_features_season(key, season), pool_min), prev)
    x = pd.concat([x, gk], ignore_index=True)
    low = set(CFG['low'])
    prev_pct = _radar_prev(prev)
    out = {}
    for group, g in CFG['groups'].items():
        y = x[x.grp == group].reset_index(drop=True)
        if not len(y):
            continue
        pool = y[y.regular]
        radar = g.get('radar', [])
        calc_ref = _calc_ref(y, g) if not g.get('keeper') else None
        ks = sorted({k for name, v in CFG['kpis'].items() if name.split('|')[0] in g['order'] for k in v})
        pct = {}
        for k in ks:
            p = np.sort(pool[k].dropna().values)
            v = y[k].values.astype(float)
            q = (np.searchsorted(p, v, 'left') + np.searchsorted(p, v, 'right')) / 2 / max(len(p), 1) * 100
            pct[k] = np.where(np.isnan(v), np.nan, 100 - q if k in low else q)
        for i, r in y.iterrows():
            if r.minutes < RANK_MIN:
                continue
            scores = []
            for role in g['order']:
                vals = [pct[k][i] for k in _kpi_list(role, r['style']) if not np.isnan(pct[k][i])]
                scores.append([role, int(round(np.mean(vals))) if vals else None])
            mine = _kpi_list(r.role, r['style'])
            out[(r.player_id, r.team_id)] = dict(
                group=group, group_label=g['label'], role=r.role, tag=r.tag, near=r.near, margin=None if pd.isna(r.margin) else round(float(r.margin), 2),
                oop=r.oop, oop_score=None if pd.isna(r.oop_score) else round(float(r.oop_score), 2),
                desc=CFG['descriptions'].get(r.role, ''), tag_desc=CFG['descriptions'].get(r.tag, ''),
                oop_desc=CFG['descriptions'].get(r.oop, ''), scores=scores, pool=int(len(pool)), main_kpis=mine,
                blend_prev_min=int(round(r.get('blend_prev_min', 0) or 0)),
                radar=[[role, None if not bool(r.get('gt|' + role, True)) or pd.isna(r.get('pc|' + role))
                        else int(round(r['pc|' + role])), round(float(r['th|' + role]), 1)] for role in radar],
                radar_prev=prev_pct.get((r.player_id, group)),
                fallback=bool(r.get('fallback', False)), near_label=r.get('near_label', ''),
                has_recipe=g.get('keeper') is None and r.role in _recipes(g),
                calc=_calc(r, g, calc_ref) if calc_ref is not None else None,
                kpis=[[k, CFG['labels'].get(k, k), int(k in low), None if pd.isna(r[k]) else round(float(r[k]), 2),
                       None if np.isnan(pct[k][i]) else int(round(pct[k][i]))] for k in mine])
    return out
