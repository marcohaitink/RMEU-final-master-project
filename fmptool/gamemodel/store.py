"""Season store: what the club pages, the league explorer and the weekly reports need for one league-season, computed
once from the event data and saved as small files that any page build can read without touching the events.

    from fmptool.gamemodel import store
    store.build('la-liga')                      # latest season on disk -> outputs/store/la-liga/2026-2027/
    S = store.load('la-liga')                   # dict of tables / arrays / JSON (see FILES)
    store.build_all()                           # every league, latest season

Files (one folder per league-season; CSV / JSON / NPZ, so pandas 2 and 3 can both read them - no pickles):
    meta.json         league, season, data status ('GW15 (...)'), teams (data name, display name, id, slug), build time
    metrics.csv       team x metric: the four phase tables (bui. / pro. / fin. / tra.) and Part 3 (def.)
    reliability.csv   per metric and per dimension: odd vs even game weeks -> r_full (Spearman-Brown) and r_proj (36)
    dimensions.json   the platform dimensions (DIMS) with their metrics, signs, labels and reliability
    dim_scores.csv    team x dimension: composite score (mean of sign-adjusted z) and league percentile (_pct)
    results.csv       one row per team and played match (from _fixtures.csv: results can be newer than the events)
    table.csv         league table from results.csv
    upcoming.csv      fixtures not played yet (kick-off in UTC, as in _fixtures.csv)
    roster.json       per team: most used formation, XI (common_xi) with card positions, squad usage
    coaches.json      per team: current coach and the season's earlier coaches with their record in the league
    maps.npz          pitch grids per team and league average (24 x 16, fine 72 x 48), 18-zone shares and counts per
                      match, direction roses (6 x 3 zones x 12 sectors) - no raw event positions
    map_stats.csv     team x stat behind the map captions (per-match counts, completion, heights, ...)
    samples.csv       small plotted sets per team: shots, shots conceded, crosses, corners, free kicks, goal kicks,
                      set-piece shots (kind, team, x0, y0, x1, y1, value, flag, label)
"""
from __future__ import annotations
import datetime, json, os, subprocess
from pathlib import Path

import numpy as np, pandas as pd

from fmptool import leagues, paths
from fmptool.gamemodel import core as gc, buildup as bu, progression as pg, finishing as fn, att_transition as tr, \
    def_organisation as do, lineup as gl

STORE = Path(os.environ.get('FMPTOOL_STORE', paths.OUTPUTS / 'store'))
FILES = ('meta.json', 'metrics.csv', 'reliability.csv', 'dimensions.json', 'dim_scores.csv', 'results.csv',
         'table.csv', 'upcoming.csv', 'roster.json', 'coaches.json', 'maps.npz', 'map_stats.csv', 'samples.csv')
N_TARGET = 36                   # reliability projected to this many matches per team

# ------------------------------------------------------------------------------------------------ dimensions
# name -> (group, kind, metrics [(metric, sign, label, unit, dir)]); kind 'style' = neutral colours, 'effect' = good /
# bad; dir: +1 higher is better, -1 lower is better, 0 style. Press / Denial = the Part 3 profile-map composites
# (do.PROFILE_X / PROFILE_Y), screened on 8 leagues at GW12-15 2026/27: Press r 0.81 (worst league 0.74), Denial 0.65
# (worst 0.26, Primeira Liga) - outputs/notes/HANDOFF.md.
DIMS = {
    'Possession': ('Attack', 'style', [
        ('pro.touches_pm', 1, 'Middle-third touches per match', '', 0),
        ('bui.short_exit_pct', 1, 'Build-up exits by short pass / carry', '%', 0),
        ('tra.out_kept_pct', 1, 'Regains kept into a settled attack', '%', 0)]),
    'Build-up patience': ('Attack', 'style', [
        ('bui.passes_per_episode', 1, 'Passes per build-up episode', '', 0),
        ('bui.gk_long_pct', -1, 'Long goal kicks', '%', 0)]),
    'Box access': ('Attack', 'style', [
        ('pro.box_after_pct', 1, 'Progression episodes reaching the box', '%', 1),
        ('fin.box_entries_pm', 1, 'Box entries per match', '', 1)]),
    'Central play': ('Attack', 'style', [
        ('fin.zone14_ep_pct', 1, 'Final-third episodes through Zone 14', '%', 0),
        ('fin.entry_cross_share_pct', -1, 'Box entries by cross', '%', 0)]),
    'Left-side bias': ('Attack', 'style', [
        ('pro.entry_left_pct', 1, 'Final-third entries on the left', '%', 0)]),
    'Chance creation': ('Attack', 'effect', [
        ('fin.xg_pm', 1, 'Settled-attack xG per match', '', 1),
        ('tra.xg_pm', 1, 'Transition xG per match', '', 1)]),
    'Ball winning': ('Defence', 'style', [
        ('tra.regains_pm', 1, 'Open-play regains per match', '', 1),
        ('tra.regain_final_pct', 1, 'Regains in the final third', '%', 1)]),
    'Press': ('Defence', 'style', [
        ('def.ppda', -1, 'PPDA (opponent passes per defensive action; lower = more intense)', '', 0),
        ('def.exit_vs_opp', -1, 'Opponents getting out of their build-up, vs their own average', ' pts', 0),
        ('def.press_regains_pm', 1, 'Regains after the opponent build-up per match', '', 0)]),
    'Denial': ('Defence', 'effect', [
        ('def.through_pm', -1, 'Opponent entries into the own third per match', '', -1),
        ('def.box_spells_pm', -1, 'Opponent spells reaching the box per match', '', -1),
        ('def.org_shots_pm', -1, 'Organised open-play shots conceded per match', '', -1)]),
}
PROVISIONAL = set()             # always tagged 'provisional'; also tagged in a league where the dimension is 'noisy'
PHASE_LINK = {'bui': 'buildup', 'pro': 'progression', 'fin': 'finishing', 'tra': 'attacking-transition',
              'def': 'defensive-organisation'}


def pct(s):
    """League percentile 0-100 (rank based, ties averaged)."""
    return (s.rank(method='average') - 1) / max(len(s.dropna()) - 1, 1) * 100


def dim_scores(A, dims=None):
    """team x dimension composite scores: mean of sign-adjusted z-scores of the dimension's metrics."""
    dims = dims or DIMS
    z = (A - A.mean()) / A.std(ddof=0).replace(0, 1)
    return pd.DataFrame({d: sum(s * z[m] for m, s, *_ in ms) / len(ms) for d, (_, _, ms) in dims.items()})


# ------------------------------------------------------------------------------------------------ metrics
def _clear_caches():
    for m in (do, tr, fn):
        m._CACHE.clear()


def extra_metrics(D, pe=None):
    """Metrics that are not in a phase table but back findings or analyst-note facts (prefix xtra.):
    wb_left_carry_pct / wb_right_carry_pct = share of the wing-backs' middle-third receptions they carry on (NaN for
    a side with < 20 receptions, e.g. a back four); win_entry_drop_pts = final-third entries (% of progression
    episodes) when drawing minus when winning (> 0 = fewer entries when ahead)."""
    pe = pg.progression_episodes(D) if pe is None else pe
    wb = pg.wingback_receptions(D); out = {}
    for side in ('left', 'right'):
        g = wb[wb.side == side].groupby('team')
        out[f'wb_{side}_carry_pct'] = (g.carried.mean() * 100).where(g.size() >= 20)
    drop = {}
    for t, x in pe.groupby('team'):
        st = pg.outcome_mix(x, 'state')
        ent = lambda s_: st.loc[s_, pg.ENTRY_ORDER].sum() if s_ in st.index else np.nan
        drop[t] = ent('drawing') - ent('winning')
    out['win_entry_drop_pts'] = pd.Series(drop)
    return pd.DataFrame(out)


def metrics_table(D):
    """team x metric for every phase table (Parts 1-3), columns prefixed bui. / pro. / fin. / tra. / def., plus
    extra_metrics (xtra.)."""
    pe = pg.progression_episodes(D)
    parts = {'bui': bu.team_table(bu.buildup_episodes(D), D), 'pro': pg.team_table(pe, D),
             'fin': fn.team_table(fn.finishing_episodes(D), D), 'tra': tr.team_table(tr.transition_episodes(D), D),
             'def': do.team_table(D), 'xtra': extra_metrics(D, pe)}
    A = pd.concat({k: v.apply(pd.to_numeric, errors='coerce') for k, v in parts.items()}, axis=1)
    A.columns = [f'{p}.{c}' for p, c in A.columns]
    return A.sort_index()


def _sub(D, ids):
    """D restricted to the matches `ids`; results and table (results()) then stop at the last of those matches."""
    out = {k: (v[v.match_id.isin(ids)] if isinstance(v, pd.DataFrame) and 'match_id' in v else v)
           for k, v in D.items()}
    out['results_until'] = str(out['matches'].date.max())[:10] if len(out['matches']) else ''
    return out


def reliability(D, n_target=N_TARGET):
    """Odd vs even game weeks: per metric of metrics_table and per dimension, Pearson r across teams, corrected to
    the full sample (Spearman-Brown, r_full) and projected to n_target matches per team (r_proj)."""
    M = D['matches']; wk = sorted(M.week.unique()); ids = lambda w: set(M[M.week.isin(w)].match_id)
    O = metrics_table(_sub(D, ids(wk[0::2]))); E = metrics_table(_sub(D, ids(wk[1::2])))
    _clear_caches()
    O, E = O.join(dim_scores(O)), E.join(dim_scores(E))
    n = float(fn._matches_per_team(D).median()); k = n_target / n; rows = {}
    for c in O.columns:
        a, b = O[c], E[c].reindex(O.index); m = a.notna() & b.notna()
        ok = m.sum() > 4 and a[m].std() > 0 and b[m].std() > 0
        r = np.corrcoef(a[m], b[m])[0, 1] if ok else np.nan
        rf = 2 * r / (1 + r) if pd.notna(r) and r > -1 else np.nan
        rp = k * max(rf, 0) / (1 + (k - 1) * max(rf, 0)) if pd.notna(rf) else np.nan
        rows[c] = dict(r_full=round(float(rf), 3) if pd.notna(rf) else np.nan,
                       r_proj=round(float(rp), 3) if pd.notna(rp) else np.nan, n_matches=round(n, 1))
    out = pd.DataFrame(rows).T
    out['band'] = [do._band(r) if pd.notna(r) else 'noisy' for r in out.r_full]
    out.index.name = 'metric'
    return out


# ------------------------------------------------------------------------------------------------ results
def results(D):
    """(results, table, upcoming) from _fixtures.csv in the season folder (falls back to the matches in D)."""
    fx_path = os.path.join(D.get('season_dir') or '', '_fixtures.csv')
    if os.path.exists(fx_path):
        fx = pd.read_csv(fx_path)
    else:
        m = D['matches']
        fx = pd.DataFrame(dict(match_id=m.match_id, date=m.date.astype(str).str[:10], time='', week=m.week,
                               home=m.home, away=m.away, home_id=m.home_id, away_id=m.away_id, status='Played',
                               home_ft=np.nan, away_ft=np.nan))
    played = fx[(fx.status == 'Played') & fx.home_ft.notna()].sort_values('date')
    if D.get('results_until'):                                       # a subset of the season (_sub): stop there
        played = played[played.date.astype(str).str[:10] <= D['results_until']]
        fx = fx.assign(status=np.where(fx.date.astype(str).str[:10] > D['results_until'], 'Fixture', fx.status))
    rows = []
    for r in played.itertuples():
        for me, opp, gf, ga, ha in ((r.home, r.away, r.home_ft, r.away_ft, 'H'),
                                    (r.away, r.home, r.away_ft, r.home_ft, 'A')):
            rows.append(dict(team=me, opp=opp, ha=ha, gf=int(gf), ga=int(ga), date=str(r.date)[:10], week=int(r.week),
                             match_id=r.match_id))
    R = pd.DataFrame(rows)
    R['res'] = np.select([R.gf > R.ga, R.gf == R.ga], ['W', 'D'], 'L'); R['pts'] = R.res.map({'W': 3, 'D': 1, 'L': 0})
    g = R.groupby('team')
    T = pd.DataFrame(dict(mp=g.size(), w=g.res.agg(lambda s: (s == 'W').sum()), d=g.res.agg(lambda s: (s == 'D').sum()),
                          l=g.res.agg(lambda s: (s == 'L').sum()), gf=g.gf.sum(), ga=g.ga.sum(), pts=g.pts.sum()))
    T['gd'] = T.gf - T.ga
    T = T.sort_values(['pts', 'gd', 'gf'], ascending=False); T['rank'] = range(1, len(T) + 1)
    T['form'] = [''.join(R[R.team == t].sort_values('date').res.tail(5)) for t in T.index]
    T.index.name = 'team'
    up = fx[fx.status != 'Played'].sort_values(['date', 'time'])
    return R, T, up


# ------------------------------------------------------------------------------------------------ line-ups, coaches
def roster(D, team):
    from fmptool.gamemodel import report as gr
    fu = gl.formation_usage(D, team); fid, roles = gl.team_roles(D, team)
    xi = gl.common_xi(D, team, roles=roles); pu = gl.player_usage(D, team)
    lay = gl.xi_layout(fid) or {}
    xy = {r: lay.get(r) or gr.xi_position(r, roles) for r in roles}
    return dict(formation=gl.formation_name(fid), formation_id=fid, starts=int(fu.iloc[0]), n=int(fu.sum()),
                others=[[gl.formation_name(k), int(v)] for k, v in fu.iloc[1:4].items()],
                rule=gl.XI_RULE_TEXT[gl.XI_RULE],
                xi=[dict(role=r.role, player=r.player, x=xy[r.role][0], y=xy[r.role][1], minutes=round(r.total_minutes))
                    for r in xi.itertuples()],
                squad=[dict(player=p, main_role=r.main_role, apps=int(r.apps), starts=int(r.starts),
                            minutes=int(round(r.minutes))) for p, r in pu.iterrows()])


def coaches(D, R):
    """Per team: coaches of this season (from _coaches.csv) with their league record, xG difference per match and
    most used formation while in charge."""
    path = os.path.join(D.get('season_dir') or '', '_coaches.csv')
    if not os.path.exists(path): return {}
    co = pd.read_csv(path); M = D['matches']
    id2t = dict(zip(M.home_id, M.home)) | dict(zip(M.away_id, M.away))
    start = str(M.date.min())[:10]
    xg = D['shots'].groupby(['match_id', 'team']).xg.sum()
    xg_tot = D['shots'].groupby('match_id').xg.sum()
    s = D['segments']; sf = s[s.starter].drop_duplicates(['match_id', 'team'])
    out = {}
    for tid, c in co.groupby('team_id'):
        t = id2t.get(tid)
        if t is None: continue
        mine = R[R.team == t]; rows = []
        for r in c.sort_values('start').itertuples():
            end = str(r.end) if isinstance(r.end, str) and r.end else '9999'
            if end < start: continue
            s0 = max(str(r.start), start)
            rr = mine[(mine.date >= s0) & (mine.date <= end)]
            ev = [m for m in rr.match_id if m in xg_tot.index]
            xgd = [2 * xg.get((m, t), 0) - xg_tot[m] for m in ev]                     # own xG - opponent xG
            f = sf[(sf.team == t) & sf.match_id.isin(ev)].formation.astype(int).value_counts()
            mean = lambda v: round(float(np.mean(v)), 2) if len(v) else None
            rows.append(dict(name=r.name, nationality=r.nationality, start=str(r.start),
                             end='' if end == '9999' else end,
                             active=bool(r.active), n=int(len(rr)), w=int((rr.res == 'W').sum()),
                             d=int((rr.res == 'D').sum()), l=int((rr.res == 'L').sum()), ppg=mean(rr.pts),
                             gf=mean(rr.gf), ga=mean(rr.ga), xgd=mean(xgd), n_events=len(ev),
                             formation=gl.formation_name(f.index[0]) if len(f) else '',
                             formation_share=round(100 * f.iloc[0] / f.sum()) if len(f) else 0))
        out[t] = rows
    return out


# ------------------------------------------------------------------------------------------------ pitch maps
# own frame: x 0-100 towards the opponent goal, y 0 = right touchline. 18 zones = 6 bands x 3 lanes, numbered 1-18
NX, NY, NXF, NYF = 24, 16, 72, 48
_K = np.array([[1, 2, 1], [2, 4, 2], [1, 2, 1]]) / 16
LANE_Y = (100 / 3, 200 / 3)                                  # right | centre | left
BAND_X = (100 / 6, 200 / 6, 50, 400 / 6, 500 / 6)
NSEC = 12                                                    # 30-degree sectors, 0 = straight forward, + = left
ZONED = ('touches', 'crosses', 'shots', 'regains', 'defence', 'conceded', 'goalkicks')
GRIDDED = ZONED + ('carries', 'corners', 'spshots')


def _flag(s):
    """Boolean flag column: NaN -> False (no object downcasting, pandas 3 safe)."""
    return s.eq(True) if s.dtype == object else s.fillna(0).astype(bool)


def _grid(x, y, n, nx=NX, ny=NY):
    h, _, _ = np.histogram2d(np.clip(np.asarray(x, float), 0, 99.99), np.clip(np.asarray(y, float), 0, 99.99),
                             bins=[nx, ny], range=[[0, 100], [0, 100]])
    p = np.pad(h / max(n, 1), 1, mode='edge')
    return sum(_K[i, j] * p[i:i + nx, j:j + ny] for i in range(3) for j in range(3))


def _zone_counts(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float); z = np.zeros((6, 3))
    np.add.at(z, (np.digitize(x, BAND_X), 2 - np.digitize(y, LANE_Y)), 1)
    return z


def _rose(df, n):
    x0, y0 = df.x.values.astype(float), df.y.values.astype(float)
    fwd = (df.x1.values - x0) * gc.PITCH_X / 100; left = (df.y1.values - y0) * gc.PITCH_Y / 100      # metres
    ang = np.degrees(np.arctan2(left, fwd)); sec = ((ang + 15) // 30).astype(int) % NSEC
    qi = np.digitize(x0, BAND_X); lj = 2 - np.digitize(y0, LANE_Y)
    cnt = np.zeros((6, 3, NSEC)); np.add.at(cnt, (qi, lj, sec), 1)
    ok = np.zeros((6, 3)); np.add.at(ok, (qi, lj), df.ok.values.astype(float))
    ln = np.zeros((6, 3)); np.add.at(ln, (qi, lj), np.hypot(fwd, left))
    fw = np.zeros((6, 3)); np.add.at(fw, (qi, lj), (np.abs(ang) < 45).astype(float))
    tot = cnt.sum(axis=2)
    with np.errstate(invalid='ignore', divide='ignore'):
        return dict(pm=cnt / max(n, 1), share=tot / max(tot.sum(), 1) * 100, ok=np.nan_to_num(ok / tot * 100),
                    len=np.nan_to_num(ln / tot), fwd=np.nan_to_num(fw / tot * 100))


def _corner_zone(x, y, ex, ey):
    if not (ex >= 83 and 21.1 <= ey <= 78.9): return 'short / outside box'
    if 45.2 <= ey <= 54.8: return 'between posts'
    return 'near post side' if (ey > 50) == (y > 50) else 'far post side'


def map_layers(D):
    """The event sets behind the maps, one row per event with team (= the team the map belongs to) and x / y."""
    M = D['matches']; id2t = dict(zip(M.home_id, M.home)) | dict(zip(M.away_id, M.away))
    E = D['e'].assign(team=lambda d: d.contestantId.map(id2t))
    t = D['touches']; tt = t[t.own & ~_flag(t.set_piece) & (t.phase != 'set_piece')]
    ca = D['carries']; cx = fn.crosses(D); rg = tr.transition_episodes(D); da = gc.def_actions(E)
    SH = D['shots']; sh = SH[~_flag(SH.sp) & ~_flag(SH.q_penalty) & ~_flag(SH.q_own_goal)]
    sh_c = sh.assign(team=sh.opp, x=100 - sh.x, y=100 - sh.y)                    # conceded, defending team's frame
    corn = E[(E.typeId == 1) & _flag(E.q_corner)]
    corn = corn.assign(zone=[_corner_zone(*v) for v in zip(corn.x, corn.y, corn.q_end_x, corn.q_end_y)])
    fk = E[(E.typeId == 1) & _flag(E.q_free_kick) & (E.x >= 50)]
    fk = fk.assign(box=(fk.q_end_x >= 83) & fk.q_end_y.between(21.1, 78.9))
    sps = SH[_flag(SH.sp) & ~_flag(SH.q_penalty) & ~_flag(SH.q_own_goal)]
    sps = sps.assign(kind=np.select([_flag(sps.q_direct_fk), _flag(sps.q_from_corner), _flag(sps.q_throw_in_set_piece)],
                                    ['direct FK', 'corner', 'throw-in'], 'free kick'))
    gk = E[(E.typeId == 1) & _flag(E.q_goal_kick)]
    pas = E[(E.typeId == 1) & ~(_flag(E.q_corner) | _flag(E.q_free_kick) | _flag(E.q_throw_in) | _flag(E.q_goal_kick)
                                | _flag(E.q_kick_off)) & E.q_end_x.notna()]
    return dict(touches=(tt, 'x', 'y'), carries=(ca, 'x', 'y'), crosses=(cx, 'x0', 'y0'), shots=(sh, 'x', 'y'),
                regains=(rg, 'x_reg', 'y_reg'), defence=(da, 'x', 'y'), conceded=(sh_c, 'x', 'y'),
                corners=(corn, 'q_end_x', 'q_end_y'), spshots=(sps, 'x', 'y'), goalkicks=(gk, 'q_end_x', 'q_end_y'),
                fk=fk, passes=pas, fk_direct=SH[_flag(SH.q_direct_fk)])


def maps(D, L=None):
    """Arrays for maps.npz: grid/<layer>/<team> (24 x 16, events per match, smoothed), fine/<layer>/<team> (72 x 48,
    for the zoom), zones/<layer>/<team> (% of the team's events per zone, 6 x 3), zpm/<layer>/<team> (events per match
    per zone), rose/<passes|carries>/<field>/<team>; <team> = '_league' for the average of the league's teams."""
    L = L or map_layers(D); M = D['matches']
    teams = sorted(set(M.home) | set(M.away)); n_ev = pd.concat([M.home, M.away]).value_counts()
    out = {}
    for k in GRIDDED:
        df, xc, yc = L[k]
        for t in teams:
            d = df[df.team == t]
            out[f'grid/{k}/{t}'] = _grid(d[xc], d[yc], n_ev[t])
            if k in ZONED:
                out[f'fine/{k}/{t}'] = _grid(d[xc], d[yc], n_ev[t], NXF, NYF)
                zc = _zone_counts(d[xc], d[yc]); out[f'zpm/{k}/{t}'] = zc / n_ev[t]
                out[f'zones/{k}/{t}'] = zc / max(len(d), 1) * 100
    flow = {'passes': L['passes'].assign(x1=L['passes'].q_end_x, y1=L['passes'].q_end_y, ok=L['passes'].outcome == 1),
            'carries': L['carries'][0].assign(x1=L['carries'][0].end_x, y1=L['carries'][0].end_y, ok=True)}
    for k, df in flow.items():
        for t in teams:
            for f, a in _rose(df[df.team == t], n_ev[t]).items(): out[f'rose/{k}/{f}/{t}'] = a
    for key in sorted({k.rsplit('/', 1)[0] for k in out}):                              # league averages
        out[f'{key}/_league'] = np.mean([out[f'{key}/{t}'] for t in teams], axis=0)
    return {k: np.asarray(v, dtype=np.float32) for k, v in out.items()}


def map_stats(D, L=None):
    """team x stat behind the map captions (ranks are computed by the page from these, for any league size)."""
    L = L or map_layers(D); M = D['matches']
    teams = sorted(set(M.home) | set(M.away)); n = pd.concat([M.home, M.away]).value_counts().reindex(teams)
    pm = lambda df: df.groupby('team').size().reindex(teams).fillna(0) / n
    pm_sum = lambda df, c: df.groupby('team')[c].sum().reindex(teams).fillna(0) / n
    tt, ca, cx, sh, rg, da, sh_c = (L[k][0] for k in ('touches', 'carries', 'crosses', 'shots', 'regains', 'defence',
                                                       'conceded'))
    corn, sps, gk = L['corners'][0], L['spshots'][0], L['goalkicks'][0]
    pas, fk, fd = L['passes'], L['fk'], L['fk_direct']
    gkt = bu.goal_kick_table(D).reindex(teams)
    cz = pd.crosstab(corn.team, corn.zone, normalize='index').reindex(teams).fillna(0) * 100
    czk = {'near post side': 'near', 'between posts': 'between', 'far post side': 'far', 'short / outside box': 'short'}
    st = pd.DataFrame({
        'matches': n, 'touches_pm': pm(tt),
        'touches_att_half_pct': tt.assign(h=tt.x >= 50).groupby('team').h.mean() * 100,
        'passes_pm': pm(pas), 'pass_ok_pct': pas.assign(o=pas.outcome == 1).groupby('team').o.mean() * 100,
        'carries_pm': pm(ca), 'carry_prog_pct': ca.groupby('team').progressive.mean() * 100,
        'crosses_pm': pm(cx), 'cross_ok_pct': cx.groupby('team').completed.mean() * 100,
        'shots_pm': pm(sh), 'xg_per_shot': sh.groupby('team').xg.mean(),
        'regains_pm': pm(rg), 'regain_height': rg.groupby('team').x_reg.mean(),
        'def_actions_pm': pm(da), 'def_height': da.groupby('team').x.mean(),
        'def_median_x': da.groupby('team').x.median(),                  # block height band on the club page
        'shots_conceded_pm': pm(sh_c), 'xg_conceded_pm': pm_sum(sh_c, 'xg'),
        'corners_pm': pm(corn), **{f'corner_{v}_pct': cz[k] if k in cz else 0.0 for k, v in czk.items()},
        'fk_opp_half_pm': pm(fk), 'fk_box_pct': fk.groupby('team').box.mean() * 100,
        'fk_direct_shots': fd.groupby('team').size().reindex(teams).fillna(0),
        'fk_direct_goals': fd.groupby('team').goal.sum().reindex(teams).fillna(0),
        'goalkicks_pm': pm(gk), 'gk_short_pct': gkt.short_pct, 'gk_long_pct': gkt.long_pct,
        'gk_long_completed_pct': gkt.long_completed_pct,
        'sp_shots_pm': pm(sps), 'sp_xg_pm': pm_sum(sps, 'xg'),
        'xg_all_pm': D['shots'].groupby('team').xg.sum().reindex(teams).fillna(0) / n,          # all shots, set
        'xga_all_pm': D['shots'].groupby('opp').xg.sum().reindex(teams).fillna(0) / n,          # pieces included
        'sp_goals': sps.groupby('team').goal.sum().reindex(teams).fillna(0),
    })
    st.index.name = 'team'
    return st.astype(float)


def samples(D, L=None):
    """Small plotted sets: shots, conceded, crosses, corners, fks, fk_direct, spshots, goalkicks (label = receiver of
    a completed short goal kick)."""
    L = L or map_layers(D); r = lambda v: np.round(np.asarray(v, float), 1); rows = []

    def add(kind, df, x0, y0, x1=None, y1=None, value=None, flag=None, label=None):
        fl = flag(df) if callable(flag) else (df[flag] if flag else pd.Series(0, index=df.index))
        rows.append(pd.DataFrame(dict(kind=kind, team=df.team.values, x0=r(df[x0]), y0=r(df[y0]),
                                      x1=r(df[x1]) if x1 else np.nan, y1=r(df[y1]) if y1 else np.nan,
                                      value=np.round(df[value].astype(float).values, 3) if value else np.nan,
                                      flag=np.asarray(fl).astype(int), label=df[label].values if label else '')))
    goal = lambda d: _flag(d.goal)
    add('shots', L['shots'][0], 'x', 'y', value='xg', flag=goal)
    add('conceded', L['conceded'][0], 'x', 'y', value='xg', flag=goal)
    add('crosses', L['crosses'][0], 'x0', 'y0', 'x1', 'y1', flag=lambda d: _flag(d.completed))
    add('corners', L['corners'][0], 'x', 'y', 'q_end_x', 'q_end_y', label='zone')
    add('fks', L['fk'], 'x', 'y', 'q_end_x', 'q_end_y', flag='box')
    add('fk_direct', L['fk_direct'], 'x', 'y', value='xg', flag=goal)
    add('spshots', L['spshots'][0], 'x', 'y', value='xg', flag=goal, label='kind')
    o = D['touches']; o = o[o.own]
    g = o[(o.typeId == 1) & _flag(o.q_goal_kick)].join(o.groupby('seq_id')[['playerName']].shift(-1), rsuffix='_rec')
    g = g.assign(rec=np.where((g.outcome == 1) & (g.q_end_x < gc.THIRD1), g.playerName_rec.fillna(''), ''))
    add('goalkicks', g, 'x', 'y', 'q_end_x', 'q_end_y', flag=lambda d: d.outcome == 1, label='rec')
    return pd.concat(rows, ignore_index=True)


# ------------------------------------------------------------------------------------------------ build / load
def _git_commit():
    try:
        return subprocess.run(['git', '-C', str(paths.ROOT), 'rev-parse', '--short', 'HEAD'], capture_output=True,
                              text=True, timeout=10).stdout.strip() or None
    except Exception:                                   # noqa: BLE001 - no git: no stamp
        return None


def _np(o):
    if isinstance(o, np.integer): return int(o)
    if isinstance(o, np.floating): return None if np.isnan(o) else float(o)
    if isinstance(o, np.ndarray): return o.tolist()
    raise TypeError(type(o))


def folder(league, season=None):
    lg = leagues.get(league)
    return STORE / lg.key / (leagues.season_key(season) if season else leagues.latest_season(lg.key))


def build(league, season=None, out=None, D=None, verbose=True):
    """Compute and write the store of one league-season; returns its folder."""
    from fmptool.gamemodel import report as gr
    t0 = datetime.datetime.now(); lg = leagues.get(league)
    _clear_caches()
    D = D or gc.build_all(leagues.season_dir(lg.key, season))
    out = Path(out or folder(lg.key, D['season'])); out.mkdir(parents=True, exist_ok=True)
    log = (lambda *a: print(f'[{lg.key}]', *a, flush=True)) if verbose else (lambda *a: None)
    A = metrics_table(D); log('metrics', A.shape)
    rel = reliability(D); _clear_caches(); log('reliability')
    S = dim_scores(A); P = S.apply(pct)
    sc = S.join(P.add_suffix('_pct')).round(4); sc.index.name = 'team'
    R, T, up = results(D)
    L = map_layers(D); arr = maps(D, L); log('maps', len(arr), 'arrays')
    M = D['matches']; teams = sorted(set(M.home) | set(M.away))
    id_of = dict(zip(M.home, M.home_id)) | dict(zip(M.away, M.away_id))
    num = lambda v: None if pd.isna(v) else float(v)
    dims = [dict(name=d, group=g, kind=k, r_full=num(rel.at[d, 'r_full']), r_proj=num(rel.at[d, 'r_proj']),
                 band=rel.at[d, 'band'],                    # per league: 'reliable' / 'indicative' / 'noisy'
                 provisional=d in PROVISIONAL or rel.at[d, 'band'] == 'noisy',
                 metrics=[dict(metric=m, sign=s, label=lab, unit=u, dir=dr, phase=PHASE_LINK[m[:3]],
                               r_full=num(rel.at[m, 'r_full'])) for m, s, lab, u, dr in ms])
            for d, (g, k, ms) in DIMS.items()]
    st = gc.data_status(D)
    meta = dict(league=lg.key, league_name=lg.name, country=lg.country, season=D['season'],
                season_label=gc.season_text(D['season']), status=st['text'], round=st['round'],
                n_matches=st['n_matches'], last_date=st['last_date'], team_matches=st['team_matches'],
                teams=[dict(team=t, name=gc.display_name(t), id=id_of[t], slug=gr._slug(gc.display_name(t)))
                       for t in teams],
                built=t0.isoformat(timespec='seconds'), code=_git_commit(), n_target=N_TARGET, files=list(FILES))
    A.round(4).rename_axis('team').to_csv(out / 'metrics.csv'); rel.to_csv(out / 'reliability.csv')
    sc.to_csv(out / 'dim_scores.csv'); R.to_csv(out / 'results.csv', index=False); T.to_csv(out / 'table.csv')
    up.to_csv(out / 'upcoming.csv', index=False)
    map_stats(D, L).round(3).to_csv(out / 'map_stats.csv'); samples(D, L).to_csv(out / 'samples.csv', index=False)
    np.savez_compressed(out / 'maps.npz', **arr)
    _json = lambda name, obj: (out / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=_np),
                                                      encoding='utf-8')
    _json('dimensions.json', dims); _json('roster.json', {t: roster(D, t) for t in teams})
    _json('coaches.json', coaches(D, R)); _json('meta.json', meta)
    log(f'written to {out} in {(datetime.datetime.now() - t0).total_seconds():.0f}s,',
        f'{sum(f.stat().st_size for f in out.iterdir()) / 1e6:.1f} MB')
    return out


def build_all(season=None, **kw):
    """Build the store of every league on disk (latest season, or `season`), one league in memory at a time;
    a failing league is logged and skipped."""
    done = {}
    for lg in leagues.LEAGUES:
        try:
            done[lg.key] = str(build(lg.key, season, **kw))
        except Exception as ex:                                                  # noqa: BLE001 - log and go on
            done[lg.key] = f'FAILED {type(ex).__name__}: {ex}'; print(lg.key, done[lg.key], flush=True)
        _clear_caches()
    return done


def load(league, season=None):
    """Read a stored league-season back: tables as DataFrames, JSON as dicts, maps.npz as a dict of arrays."""
    d = folder(league, season)
    if not (d / 'meta.json').exists():
        raise FileNotFoundError(f'no store at {d} - run store.build({league!r})')
    rd = lambda n, **kw: pd.read_csv(d / n, **kw)
    js = lambda n: json.loads((d / n).read_text(encoding='utf-8'))
    with np.load(d / 'maps.npz') as z:
        arr = {k: z[k] for k in z.files}
    return dict(meta=js('meta.json'), metrics=rd('metrics.csv', index_col=0),
                reliability=rd('reliability.csv', index_col=0), dimensions=js('dimensions.json'),
                dim_scores=rd('dim_scores.csv', index_col=0), results=rd('results.csv'),
                table=rd('table.csv', index_col=0), upcoming=rd('upcoming.csv'), roster=js('roster.json'),
                coaches=js('coaches.json'), maps=arr, map_stats=rd('map_stats.csv', index_col=0),
                samples=rd('samples.csv', keep_default_na=False, na_values=['']), folder=str(d))
