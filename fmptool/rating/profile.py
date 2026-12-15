"""Player profiles for the site's player page: season stats (per 90, totals, percentile within the league role),
touch grid, shots, key passes, positions played, usage, league matches with ratings, European matches with minutes,
and bio from the Opta squad feed (_players.csv, scoresway_fixtures.py). Pure pandas/numpy.

Inputs (outputs/rating/...): actions, values, segments, shots, ratings of one league season; European event folders of
the same season for European minutes (cached in outputs/rating/profile/europe_minutes_<season>.csv).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from fmptool import leagues, paths
from fmptool.gamemodel import core

R = paths.OUTPUTS / 'rating'
SHOTS = ['shot', 'shot_freekick', 'shot_penalty']
PASSES = ['pass', 'cross', 'throw_in', 'freekick_short', 'freekick_crossed', 'corner_short', 'corner_crossed', 'goalkick']
GRID = (12, 8)                        # touch grid: 12 along the pitch (own goal -> opponent goal), 8 across

# stat: (group, label, kind, lower_is_better). kind: 'n' count (per 90 + total), 'pct' rate in %, 'v' value (per 90)
# Percentiles: within the league role among regulars (same pool as the ratings), mid-rank for ties, and always
# 'higher = better' (flipped for lower-is-better stats such as fouls, cards, goals conceded).
STATS = {
    'goals': ('Attacking', 'Goals', 'n', False), 'np_xg': ('Attacking', 'Non-penalty xG', 'v', False),
    'shots': ('Attacking', 'Shots', 'n', False), 'on_target': ('Attacking', 'Shots on target', 'n', False),
    'finishing': ('Attacking', 'Finishing (np goals - xG)', 'v', False),
    'assists': ('Passing & creation', 'Assists', 'n', False), 'xa': ('Passing & creation', 'xA', 'v', False),
    'key_passes': ('Passing & creation', 'Key passes', 'n', False), 'passes': ('Passing & creation', 'Passes', 'n', False),
    'pass_acc': ('Passing & creation', 'Pass accuracy', 'pct', False),
    'prog_passes': ('Passing & creation', 'Progressive passes', 'n', False),
    'crosses': ('Passing & creation', 'Crosses (accurate)', 'n', False),
    'prog_carries': ('Carrying & duels', 'Progressive carries', 'n', False),
    'take_ons': ('Carrying & duels', 'Take-ons won', 'n', False),
    'take_on_pct': ('Carrying & duels', 'Take-on success', 'pct', False),
    'aerials': ('Carrying & duels', 'Aerials won', 'n', False), 'aerial_pct': ('Carrying & duels', 'Aerial success', 'pct', False),
    'lost_control': ('Carrying & duels', 'Lost control (bad touches)', 'n', True),
    'tackles': ('Defending', 'Tackles won', 'n', False), 'interceptions': ('Defending', 'Interceptions', 'n', False),
    'recoveries': ('Defending', 'Recoveries', 'n', False), 'clearances': ('Defending', 'Clearances', 'n', False),
    'blocks': ('Defending', 'Blocks', 'n', False), 'fouls': ('Defending', 'Fouls committed', 'n', True),
    'cards': ('Defending', 'Cards (yellow + red)', 'n', True),
    'saves': ('Goalkeeping', 'Saves', 'n', False), 'conceded': ('Goalkeeping', 'Goals conceded', 'n', True),
    'prevented': ('Goalkeeping', 'Goals prevented (np, post-shot xG - goals)', 'v', False),
    'claims': ('Goalkeeping', 'Claims + punches', 'n', False), 'sweeper': ('Goalkeeping', 'Sweeper actions', 'n', False),
}
GK_ONLY = {k for k, v in STATS.items() if v[0] == 'Goalkeeping'}


def _counts(a, shots):
    """Per player totals from the action table (one league season) and the shots-faced table."""
    a = a[a.player_id.notna()].sort_values(['match_id', 'action_id'])
    T = a.type; ok = a.result == 'success'
    sh = T.isin(SHOTS); pen = T == 'shot_penalty'
    xg = a.xg_proxy.fillna(0.0)
    prog = pd.Series(core.is_progressive(a.x, a.y, a.end_x, a.end_y), index=a.index).fillna(False).astype(bool)
    # key passes / assists: the teammate's successful delivery directly before a non-penalty shot (as aggregate.py)
    nxt = a.groupby('match_id')[['type', 'player_id', 'team_id', 'result', 'xg_proxy']].shift(-1)
    nxt2 = a.groupby('match_id')[['type', 'player_id', 'team_id', 'result', 'xg_proxy']].shift(-2)
    carry_between = (nxt.type == 'carry') & (nxt2.type.isin(SHOTS[:2])) & (nxt.player_id == nxt2.player_id)
    tgt = nxt.where(~carry_between, nxt2)
    key = (T.isin(PASSES) & ok & tgt.type.isin(SHOTS[:2]) & (tgt.team_id == a.team_id)
           & (tgt.player_id != a.player_id))
    assist = key & (tgt.result == 'success')
    on_t = shots.assign(player_id=shots.player_id.astype(str)).groupby('player_id').size()
    d = pd.DataFrame({
        'player_id': a.player_id, 'goals': sh & ok, 'np_goals': sh & ok & ~pen, 'np_xg': np.where(sh & ~pen, xg, 0.0),
        'shots': sh, 'key_passes': key, 'assists': assist, 'xa': np.where(key, tgt.xg_proxy.fillna(0.0), 0.0),
        'passes': T.isin(PASSES), 'passes_ok': T.isin(PASSES) & ok, 'prog_passes': T.isin(PASSES) & ok & prog,
        'crosses': T.isin(['cross', 'corner_crossed', 'freekick_crossed']) & ok,
        'prog_carries': (T == 'carry') & prog, 'take_ons': (T == 'take_on') & ok, 'take_on_att': T == 'take_on',
        'aerials': T == 'aerial', 'lost_control': T == 'bad_touch', 'tackles': (T == 'tackle') & ok,
        'interceptions': T == 'interception', 'recoveries': T == 'recovery', 'clearances': T == 'clearance',
        'blocks': T.isin(['shot_block', 'pass_block']), 'fouls': T == 'foul',
        'cards': a.result.isin(['yellow_card', 'red_card']), 'claims': T.isin(['keeper_claim', 'keeper_punch']),
        'sweeper': T == 'keeper_sweeper'})
    c = d.groupby('player_id').sum(numeric_only=True)
    lost = a[(T == 'aerial') & a.duel_loser_id.notna()].groupby('duel_loser_id').size()
    c['aerials_lost'] = lost.reindex(c.index).fillna(0)
    c['on_target'] = on_t.reindex(c.index.astype(str)).fillna(0).values
    c['finishing'] = c.np_goals - c.np_xg
    c['pass_acc'] = 100 * c.passes_ok / c.passes.where(c.passes > 0)
    c['take_on_pct'] = 100 * c.take_ons / c.take_on_att.where(c.take_on_att > 0)
    c['aerial_pct'] = 100 * c.aerials / (c.aerials + c.aerials_lost).where(c.aerials + c.aerials_lost > 0)
    gk = shots.assign(keeper_id=shots.keeper_id.astype(str))
    g = gk.groupby('keeper_id').agg(faced=('goal', 'size'), conceded=('goal', 'sum'))
    gnp = gk[~gk.penalty.astype(bool)].groupby('keeper_id').prevented.sum()
    c['conceded'] = g.conceded.reindex(c.index.astype(str)).fillna(0).values
    c['saves'] = (g.faced - g.conceded).reindex(c.index.astype(str)).fillna(0).values
    c['prevented'] = gnp.reindex(c.index.astype(str)).fillna(0).values
    return c


def _maps(a, shots_faced):
    """Touch grid, shots and key passes per player (coordinates in Opta units, own team attacking left -> right)."""
    a = a[a.player_id.notna()].sort_values(['match_id', 'action_id'])
    out = {}
    on = shots_faced[['event_id']].assign(on=True)
    on['event_id'] = on.event_id.astype('int64')
    sh = a[a.type.isin(SHOTS)].copy()
    sh['ev'] = sh.event_id.fillna(-1).astype('int64')
    sh = sh.merge(on, left_on='ev', right_on='event_id', how='left', suffixes=('', '_on'))
    sh['outcome'] = np.select([sh.result == 'owngoal', sh.result == 'success', sh.on.eq(True), sh.end_x >= 99.9],
                              ['og', 'goal', 'saved', 'off'], 'blocked')
    nxt = a.groupby('match_id')[['type', 'player_id', 'team_id', 'result']].shift(-1)
    kp = a[a.type.isin(PASSES) & (a.result == 'success') & nxt.type.isin(SHOTS[:2]) & (nxt.team_id == a.team_id)
           & (nxt.player_id != a.player_id)].assign(assist=lambda d: (nxt.result.loc[d.index] == 'success').astype(int))
    tx = np.clip((a.x / 100 * GRID[0]).astype(int), 0, GRID[0] - 1); ty = np.clip((a.y / 100 * GRID[1]).astype(int), 0, GRID[1] - 1)
    touch = a.type != 'carry'
    for pid, g in a[touch].groupby('player_id'):
        grid = np.zeros(GRID, int)
        np.add.at(grid, (tx[g.index], ty[g.index]), 1)
        out[pid] = dict(grid=grid.T.tolist(), n=int(len(g)))
    for pid, g in sh.groupby('player_id'):
        out.setdefault(pid, {})['shots'] = [[round(r.x, 1), round(r.y, 1), round(float(r.xg_proxy or 0), 2), r.outcome,
                                             1 if r.type == 'shot_penalty' else 0] for r in g.itertuples()]
    for pid, g in kp.groupby('player_id'):
        out.setdefault(pid, {})['key_passes'] = [[round(r.x, 1), round(r.y, 1), round(r.end_x, 1), round(r.end_y, 1),
                                                  int(r.assist)] for r in g.itertuples()]
    return out


# ------------------------------------------------------------------------------------------------ role pitch maps
# The player page's top row depends on the role (player.js): GK shots faced / box command / distribution; CB defensive
# actions / duels / progression; FB the same with crosses + final-third entries; DM-CM touches (or receptions) /
# progression / ball winning; AM touches / progression / chances; W-ST touches / shots / chances.
# Coordinates: Opta units, own team attacking left -> right (keepers: own goal at x = 0).
CAP = 400                                         # most items kept per list (the oldest are dropped beyond it)
LONG_M = 30                                       # long pass: 30 m or more
FINAL3 = 200 / 3


def _flag(s):
    return s.astype(str).str.lower().isin(['true', '1', '1.0'])


def _lines(df, cols, cap=CAP):
    df = df.tail(cap)
    def cell(v):
        if isinstance(v, (float, np.floating)):
            return round(float(v), 1)
        return int(v) if isinstance(v, (bool, np.bool_, np.integer)) else v
    return [[cell(v) for v in row] for row in df[cols].itertuples(index=False)]


def _role_maps(a, shots):
    """Extra per-player pitch data for the role-specific rows (see above)."""
    a = a[a.player_id.notna()].sort_values(['match_id', 'action_id']).copy()
    T, ok = a.type, a.result == 'success'
    sp = _flag(a.set_piece); gk = _flag(a.is_gk)
    a['m'] = core.dist_m(a.x, a.y, a.end_x, a.end_y)
    prog = pd.Series(core.is_progressive(a.x, a.y, a.end_x, a.end_y), index=a.index).fillna(False).astype(bool)
    nxt = a.groupby('match_id')[['player_id', 'team_id']].shift(-1)
    out = {}

    def put(key, df, cols, cap=CAP):
        for pid, g in df.groupby('player_id'):
            out.setdefault(pid, {})[key] = _lines(g, cols, cap)

    # defensive actions: T tackle won, I interception, B block, C clearance, R recovery
    code = {'tackle': 'T', 'interception': 'I', 'shot_block': 'B', 'pass_block': 'B', 'clearance': 'C', 'recovery': 'R'}
    d = a[T.isin(list(code)) & ~gk & ((T != 'tackle') | ok)].assign(k=lambda x: x.type.map(code))
    put('def', d, ['x', 'y', 'k'])
    # duels: tackles won / lost (g) and aerials won / lost (a); being dribbled past is not in the action table
    tk = a[(T == 'tackle') & ~gk].assign(kind='g', won=lambda x: (x.result == 'success').astype(int))
    aw = a[T == 'aerial'].assign(kind='a', won=1)
    al = a[(T == 'aerial') & a.duel_loser_id.notna()].assign(player_id=lambda x: x.duel_loser_id, kind='a', won=0,
                                                              x=lambda x: 100 - x.x, y=lambda x: 100 - x.y)
    du = pd.concat([tk, aw, al]).sort_values(['match_id', 'action_id'])
    put('duels', du[du.player_id.isin(a.loc[~gk, 'player_id'])], ['x', 'y', 'kind', 'won'])
    # progression: open-play progressive passes (completed; l = long) and carries
    pp = a[T.isin(['pass', 'cross']) & ok & prog & ~sp & ~gk].assign(k=lambda x: np.where(x.m >= LONG_M, 'l', 'p'))
    pc = a[(T == 'carry') & prog & ~sp & ~gk].assign(k='c')
    put('prog', pd.concat([pp, pc]).sort_values(['match_id', 'action_id']), ['x', 'y', 'end_x', 'end_y', 'k'])
    # crosses (open play, all) and final-third entries (completed open-play passes / carries, crosses excluded)
    cr = a[(T == 'cross') & ~sp].assign(ok=lambda x: (x.result == 'success').astype(int))
    put('crosses', cr, ['x', 'y', 'end_x', 'end_y', 'ok'])
    en = a[T.isin(['pass', 'carry']) & (ok | (T == 'carry')) & ~sp & ~gk & (a.x < FINAL3) & (a.end_x >= FINAL3)]
    put('entries', en.assign(k=np.where(en.type == 'carry', 'c', 'p')), ['x', 'y', 'end_x', 'end_y', 'k'])
    # ball winning: regains (recoveries, interceptions, tackles won); s = own-team shot within 10 s (same period)
    won = T.isin(['recovery', 'interception']) | ((T == 'tackle') & ok)
    rg = a[won & ~gk][['match_id', 'team_id', 'periodId', 't', 'player_id', 'x', 'y', 'action_id']]
    shx = a[T.isin(SHOTS)][['match_id', 'team_id', 'periodId', 't']].rename(columns={'t': 'ts'})
    j = rg.reset_index().merge(shx, on=['match_id', 'team_id', 'periodId'])
    hit = set(j[(j.ts > j.t) & (j.ts <= j.t + 10)]['index'])
    put('regains', rg.assign(s=rg.index.isin(hit).astype(int)), ['x', 'y', 's'])
    # receptions (derived): end point of a teammate's completed open-play pass when this player has the next action
    rc = a[T.isin(['pass', 'cross', 'throw_in']) & ok & ~sp & (nxt.team_id == a.team_id)
           & (nxt.player_id != a.player_id) & nxt.player_id.notna()].assign(player_id=lambda x: nxt.player_id.loc[x.index])
    tx = np.clip((rc.end_x / 100 * GRID[0]).fillna(0).astype(int), 0, GRID[0] - 1)
    ty = np.clip((rc.end_y / 100 * GRID[1]).fillna(0).astype(int), 0, GRID[1] - 1)
    for pid, g in rc.groupby('player_id'):
        grid = np.zeros(GRID, int); np.add.at(grid, (tx[g.index], ty[g.index]), 1)
        out.setdefault(pid, {})['receptions'] = dict(grid=grid.T.tolist(), n=int(len(g)))
    # --- keepers
    keepers = set(a.loc[gk, 'player_id'])
    # shots on target faced, in the keeper's frame (own goal at x = 0): x, y, post-shot xG, goal, penalty, mouth y, z
    sf = shots[shots.keeper_id.isin(keepers)].assign(player_id=lambda x: x.keeper_id, kx=lambda x: 100 - x.x,
                                                     ky=lambda x: 100 - x.y, g=lambda x: _flag(x.goal).astype(int),
                                                     pen=lambda x: _flag(x.penalty).astype(int),
                                                     p100=lambda x: (100 * x.psxg.fillna(0)).round().astype(int))
    put('faced', sf.sort_values(['match_id', 't']), ['kx', 'ky', 'p100', 'g', 'pen', 'gm_y', 'gm_z'])  # p100: psxG*100
    # box command: claims (C), punches (P), smothers (S), sweeper actions (W)
    bc = a[gk & T.isin(['keeper_claim', 'keeper_punch', 'keeper_smother', 'keeper_sweeper'])]
    put('command', bc.assign(k=bc.type.map({'keeper_claim': 'C', 'keeper_punch': 'P', 'keeper_smother': 'S',
                                            'keeper_sweeper': 'W'})), ['x', 'y', 'k'])
    # crosses into his box while he was on the pitch (between his first and last action of the match), keeper frame
    win = a[gk].groupby(['match_id', 'player_id', 'team_id']).t.agg(['min', 'max']).reset_index()
    xb = a[T.isin(['cross', 'corner_crossed', 'freekick_crossed']) & (a.end_x >= 83) & a.end_y.between(21.1, 78.9)]
    xb = xb[['match_id', 'team_id', 't', 'end_x', 'end_y']].merge(win, on='match_id', suffixes=('', '_gk'))
    xb = xb[(xb.team_id != xb.team_id_gk) & (xb.t >= xb['min'] - 60) & (xb.t <= xb['max'] + 60)]
    for pid, g in xb.groupby('player_id'):
        pts = [[round(100 - r.end_x, 1), round(100 - r.end_y, 1)] for r in g.itertuples()]
        out.setdefault(pid, {})['crosses_faced'] = pts[-CAP:]
    # distribution: passes, goal kicks and throws; short = ends in his own third (as the goal-kick definition)
    ds = a[gk & T.isin(PASSES)].assign(ok=lambda x: (x.result == 'success').astype(int),
                                       gkk=lambda x: (x.type == 'goalkick').astype(int))
    put('dist', ds, ['x', 'y', 'end_x', 'end_y', 'ok', 'gkk'], cap=600)
    return out


def europe_minutes(season):
    """Minutes per player in the European cups of `season` (cached): match_id, date, comp, home, away, score,
    team_id, player_id, minutes, starter."""
    dst = R / 'profile' / f'europe_minutes_{season}.csv'
    dirs = []
    for e in leagues.EUROPE:
        try:
            dirs.append(Path(leagues.season_dir(e.key, season)))
        except Exception:
            pass
    newest = max((f.stat().st_mtime for d in dirs for f in d.iterdir()), default=0)
    if dst.exists() and dst.stat().st_mtime >= newest:      # rebuilt when new cup matches are downloaded
        return pd.read_csv(dst)
    from fmptool.common import io as gm_io
    rows = []
    for e in leagues.EUROPE:
        try:
            sd = leagues.season_dir(e.key, season)
        except Exception:
            continue
        if not sd or not Path(sd).exists():
            continue
        ev, ms = gm_io.load_season(sd)
        seg = core.slot_segments(ev, {})
        seg = seg.groupby(['match_id', 'contestantId', 'playerId']).agg(sec=('sec', 'sum'), starter=('starter', 'max'))
        seg = seg.reset_index().merge(ms[['match_id', 'date', 'home', 'away', 'home_id', 'away_ft', 'home_ft']],
                                      on='match_id')
        seg['comp'] = getattr(e, 'abbr', e.key.upper())
        rows.append(seg)
        del ev
    out = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    if len(out):
        out['minutes'] = (out.sec / 60).round().astype(int)
        out['score'] = out.home_ft.astype('Int64').astype(str) + '-' + out.away_ft.astype('Int64').astype(str)
        out = out.rename(columns={'contestantId': 'team_id', 'playerId': 'player_id'})[
            ['match_id', 'date', 'comp', 'home', 'away', 'home_id', 'score', 'team_id', 'player_id', 'minutes', 'starter']]
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(dst, index=False)
    return out


def bio(key, season):
    """player_id -> bio dict from _players.csv (Opta squad feed), when downloaded."""
    f = Path(leagues.season_dir(key, season)) / '_players.csv'
    if not f.exists():
        return {}
    p = pd.read_csv(f).drop_duplicates('player_id', keep='last')
    out = {}
    for r in p.itertuples():
        out[r.player_id] = {k: (None if pd.isna(getattr(r, k)) else getattr(r, k)) for k in
                            ['first_name', 'last_name', 'shirt', 'position', 'birth_date', 'nationality', 'height',
                             'weight', 'foot']}
    return out


def build_profiles(key, season):
    """One league season -> {team: {player name: profile}} (team = data name, as in the ratings)."""
    d = R / 'actions' / key / season
    a = pd.read_csv(d / 'actions.csv.gz', low_memory=False)
    seg = pd.read_csv(d / 'segments.csv.gz')
    shots = pd.read_csv(R / 'shots' / key / season / 'shots.csv.gz')
    st = pd.read_csv(R / 'ratings' / key / season / 'season_ratings.csv')
    mr = pd.read_csv(R / 'ratings' / key / season / 'match_ratings.csv.gz', low_memory=False)
    c = _counts(a, shots)
    mp = _maps(a, shots)
    for pid, extra in _role_maps(a, shots).items():
        mp.setdefault(pid, {}).update(extra)
    st = st.set_index('player_id')
    mins = st.minutes.reindex(c.index).fillna(0)
    per90 = c.div(mins.where(mins > 0), axis=0) * 90
    # percentiles within league role among regulars (same pool as the ratings)
    role = st.role.reindex(c.index); pool_min = float(st.pool_min.iloc[0]) if len(st) else 270
    pct = pd.DataFrame(index=c.index, columns=list(STATS), dtype=float)
    for r_, idx in role.groupby(role).groups.items():
        reg = [i for i in idx if mins[i] >= pool_min]
        for k, (_, _, kind, low) in STATS.items():
            base = c[k] if kind == 'pct' else per90[k]
            pool = np.sort(base.loc[reg].dropna().values)
            if len(pool):
                v = base.loc[idx].values          # mid-rank for ties (all zeros -> 50th, not 100th)
                p_ = (np.searchsorted(pool, v, side='left') + np.searchsorted(pool, v, side='right')) / 2 / len(pool) * 100
                pct.loc[idx, k] = np.where(np.isnan(v), np.nan, 100 - p_ if low else p_)   # higher = better, always
    # rating categories per 90 (season_ratings) with percentile within the league role among regulars
    CAT = [('shooting', 'Shooting'), ('passing', 'Passing'), ('dribbling', 'Dribbling'), ('defending', 'Defending'),
           ('goalkeeping', 'Goalkeeping'), ('shot_stopping', 'Shot-stopping'), ('finishing', 'Finishing')]
    cat_pct = pd.DataFrame(index=st.index, columns=[k for k, _ in CAT], dtype=float)
    for r_, g in st.groupby('role'):
        reg = g[g.minutes >= pool_min]
        for k, _ in CAT:
            col = k + '_90'
            if col not in st or not len(reg):
                continue
            pool = np.sort(reg[col].dropna().values); v = g[col].values
            cat_pct.loc[g.index, k] = (np.searchsorted(pool, v, 'left') + np.searchsorted(pool, v, 'right')) / 2 / len(pool) * 100
    # positions played (formation role names) and usage
    pos = seg.groupby(['playerId', 'role']).sec.sum().reset_index()
    team_games = mr.groupby('team').match_id.nunique()
    euro = europe_minutes(season)
    bios = bio(key, season)
    from fmptool.rating import roles as rroles          # role profiles (CB / FB so far)
    try:
        rprof = rroles.role_scores(key, season, pool_min)
    except Exception as ex:                             # never block the site on the role layer
        print('role profiles skipped:', ex); rprof = {}
    team_ids = a.dropna(subset=['team_id']).drop_duplicates('team').set_index('team').team_id
    names = a.dropna(subset=['player_id']).drop_duplicates('player_id', keep='last').set_index('player_id').player
    out = {}
    for pid, s in st.iterrows():
        if pid not in c.index:
            continue
        teams = s.team.split(' / ')
        is_gk = s.role == 'GK'
        stats = []
        for k, (grp, label, kind, low) in STATS.items():
            show = grp in ('Goalkeeping', 'Passing & creation', 'Defending') if is_gk else grp != 'Goalkeeping'
            if not show:
                continue
            tot = c.at[pid, k]; p90 = per90.at[pid, k]; pc = pct.at[pid, k]
            stats.append([grp, label, kind, int(low), None if pd.isna(tot) else round(float(tot), 2),
                          None if (kind == 'pct' or pd.isna(p90)) else round(float(p90), 2),
                          None if pd.isna(pc) else int(round(pc))])
        pp = pos[pos.playerId == pid].sort_values('sec', ascending=False)
        my = mr[mr.player_id == pid].sort_values('date')
        lm = [[m.date, m.team, int(round(m.minutes)), int(bool(m.starter)),
               None if pd.isna(m.rating) else round(float(m.rating), 1)] for m in my.itertuples()]
        eu = euro[euro.player_id == pid] if len(euro) else euro
        em = [[e.date[:10], e.comp, e.home, e.away, e.score, int(e.minutes), int(bool(e.starter))]
              for e in eu.sort_values('date').itertuples()] if len(eu) else []
        prof = dict(id=pid, name=names.get(pid, s.player), role=s.role,
                    usage=dict(apps=int(s.matches), starts=int(s.starts), min=int(round(s.minutes)),
                               share=int(round(100 * s.minutes / max(1, 90 * team_games.reindex(teams).max())))),
                    positions=[[r_.role, int(round(r_.sec / 60))] for r_ in pp.itertuples() if isinstance(r_.role, str)],
                    cats=[[lab, round(float(s[k + '_90']), 3), None if pd.isna(cat_pct.at[pid, k]) else int(round(cat_pct.at[pid, k]))]
                          for k, lab in CAT if (k + '_90') in s and not pd.isna(s[k + '_90'])
                          and (k not in ('goalkeeping', 'shot_stopping') or is_gk) and (k != 'finishing' or not is_gk)],
                    stats=stats, maps=mp.get(pid, {}), league_matches=lm, europe_matches=em, bio=bios.get(pid))
        for t in teams:
            pr = dict(prof, role_profile=rprof.get((pid, team_ids.get(t))))
            out.setdefault(t, {})[prof['name']] = pr
    return out
