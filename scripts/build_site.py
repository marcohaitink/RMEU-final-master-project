"""Build the Model of Play platform of the website from the season store (fmptool.gamemodel.store) - no event data.

    python scripts/build_site.py                 # every league in the store, latest season
    python scripts/build_site.py --league serie-a la-liga
    python scripts/build_site.py --no-images     # data only (thumbnails take longest)

Writes into docs/mop/ (served by GitHub Pages with the rest of docs/):
    data/index.json                                   leagues, seasons, clubs (landing page explorer) + home club
    data/<league>/<season>/league.json                table, strip plot, league map averages, dimension meta
    data/<league>/<season>/league.fine.json           league-average fine grids (zoom, 'vs league' mode; lazy)
    data/<league>/<season>/clubs/<club>.json          one club page
    data/<league>/<season>/clubs/<club>.fine.json     the club's fine grids for the zoom (lazy)
    logos/<club>.svg                                  club logos (assets/logos via report.find_logo)
    img/<league>/<club>/<player>.webp                 128 px headshots (assets/players, cropped 240 px files)
    reports/<league>/<season>/<club>.html             published full reports (home club, live)
    reports/frozen/<league>/<season>/<file>.html      the home club's next opponent, frozen before the match
    data/europe/<season>/<ucl|uel|uecl>.json          European cups: league-phase table and every match (calendar
                                                      only - metrics stay league-only); clubs of the 150 also get a
                                                      `europe` block on their club page, index.json an `europe` list
and updates the data stamp in docs/assets/js/site.js (SITE.dataThrough / SITE.updated).

Run after `store.build_all()` and `scripts/build_reports.py` (the reports are copied, not built here). Everything a
page shows is derived: per-match rates, shares, percentiles, smoothed grids, and small plotted sets (shots, crosses,
corners, free kicks, goal kicks) - no raw event positions behind the heat maps or the zoom.
"""
import argparse, colorsys, datetime, io, json, os, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np, pandas as pd                                                          # noqa: E402
from fmptool import leagues, paths                                                       # noqa: E402
from fmptool.gamemodel import core as gc, report as gr, store                            # noqa: E402
from fmptool.gamemodel import notes as gn                                                # noqa: E402,F401

HOME = dict(league='serie-a', team='Internazionale')
DISPLAY = {'Internazionale': 'Inter Milan'}
MOP = paths.DOCS / 'mop'
THUMB = 128
TZ = {'serie-a': 'Europe/Rome', 'premier-league': 'Europe/London', 'la-liga': 'Europe/Madrid',
      'bundesliga': 'Europe/Berlin', 'ligue-1': 'Europe/Paris', 'primeira-liga': 'Europe/Lisbon',
      'eredivisie': 'Europe/Amsterdam', 'belgian-pro-league': 'Europe/Brussels'}
ZONED = store.ZONED


# ------------------------------------------------------------------------------------------------ helpers
def r(v, d=2):
    if v is None or (isinstance(v, float) and not np.isfinite(v)): return None
    return round(float(v), d)


def arr(a, d=3):
    return np.round(np.asarray(a, dtype=float), d).tolist()


def quant(a):
    """Fine grid -> {'s': max, 'q': ints 0-999} (3 characters a cell instead of ~7)."""
    a = np.asarray(a, dtype=float); m = float(a.max()) if a.size else 0.0
    return {'s': r(m, 6), 'q': (np.round(a / m * 999).astype(int) if m > 0 else np.zeros_like(a, int)).tolist()}


def pct(s):
    return store.pct(s)


def rank_of(s, team, asc=False):
    return int(s.rank(ascending=asc, method='min')[team])


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return path.stat().st_size


# club colour (moved from outputs/notes/club_colours.py): the home-shirt colour that needs the least darkening for
# white text at 4.5:1 (WCAG AA), ties to the most saturated; black / white / grey kits -> black
def _rgb(h): return [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
def _hex(c): return '#' + ''.join(f'{round(x * 255):02x}' for x in c)


def _lum(h):
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    a, b, c = _rgb(h); return 0.2126 * f(a) + 0.7152 * f(b) + 0.0722 * f(c)


def _readable(h):
    hh, l, s = colorsys.rgb_to_hls(*_rgb(h)); out = h
    while 1.05 / (_lum(out) + 0.05) < 4.5 and l > 0:
        l -= 0.02; out = _hex(colorsys.hls_to_rgb(hh, max(l, 0), s))
    return out


def club_colour(s1, s2=None):
    c = [h for h in (s1, s2) if isinstance(h, str) and len(h) == 7]
    col = [h for h in c if colorsys.rgb_to_hsv(*_rgb(h))[1] >= 0.25]
    if not col: return '#000000'
    drop = lambda h: colorsys.rgb_to_hls(*_rgb(h))[1] - colorsys.rgb_to_hls(*_rgb(_readable(h)))[1]
    return _readable(min(col, key=lambda h: (round(drop(h), 2), -colorsys.rgb_to_hsv(*_rgb(h))[1])))


def abbr(role):
    rr = role.split(' (')[0]
    if 'goalkeeper' in rr: return 'GK'
    if rr == 'striker': return 'ST'
    return ''.join(w[0] for w in rr.replace('-', ' ').split()).upper()


def thumb(src, dest):
    from PIL import Image
    if dest.exists() and dest.stat().st_mtime >= src.stat().st_mtime: return
    im = Image.open(src).convert('RGBA')
    if '-portrait-' in src.name and '-h240-' not in src.name: im = gr._head_crop(im)
    im.thumbnail((THUMB, THUMB), Image.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True); im.save(dest, 'WEBP', quality=82, method=6)


# ------------------------------------------------------------------------------------------------ captions
def captions(st, t, n):
    """Map captions from map_stats (ranks out of the league's n teams)."""
    R = lambda c, asc=False: f'{rank_of(st[c], t, asc)}/{n}'
    v = st.loc[t]
    return {
        'touches': f"{v.touches_pm:.0f} per match ({R('touches_pm')}) · {v.touches_att_half_pct:.0f}% in the attacking "
                   f"half ({R('touches_att_half_pct')})",
        'passes': f"{v.passes_pm:.0f} per match ({R('passes_pm')}) · {v.pass_ok_pct:.0f}% completed ({R('pass_ok_pct')})",
        'carries': f"{v.carries_pm:.1f} per match ({R('carries_pm')}) · {v.carry_prog_pct:.0f}% progressive",
        'crosses': f"{v.crosses_pm:.1f} per match ({R('crosses_pm')}) · {v.cross_ok_pct:.0f}% completed",
        'shots': f"{v.shots_pm:.1f} per match ({R('shots_pm')}) · {v.xg_per_shot:.3f} xG per shot ({R('xg_per_shot')})",
        'regains': f"{v.regains_pm:.1f} per match ({R('regains_pm')}) · average height {v.regain_height:.0f} "
                   f"({R('regain_height')})",
        'defence': f"{v.def_actions_pm:.1f} per match ({R('def_actions_pm')}) · median height {v.def_median_x * 1.05:.0f} m "
                   f"from the own goal ({R('def_median_x')}; league {st.def_median_x.mean() * 1.05:.0f} m)",
        'conceded': f"{v.shots_conceded_pm:.1f} per match ({R('shots_conceded_pm', True)} fewest) · "
                    f"{v.xg_conceded_pm:.2f} xG per match ({R('xg_conceded_pm', True)} lowest)",
        'corners': f"{v.corners_pm:.1f} per match ({R('corners_pm')}) · near post {v.corner_near_pct:.0f}% · between "
                   f"posts {v.corner_between_pct:.0f}% · far post {v.corner_far_pct:.0f}% · short {v.corner_short_pct:.0f}%",
        'freekicks': f"{v.fk_opp_half_pm:.1f} in the opponent half per match · {v.fk_box_pct:.0f}% into the box "
                     f"({R('fk_box_pct')}) · {int(v.fk_direct_shots)} direct shots, {int(v.fk_direct_goals)} goals",
        'goalkicks': f"{v.goalkicks_pm:.1f} per match · {v.gk_short_pct:.0f}% short ({R('gk_short_pct')}) · "
                     f"{v.gk_long_pct:.0f}% long, {v.gk_long_completed_pct:.0f}% of them completed",
        'spshots': f"{v.sp_shots_pm:.1f} per match ({R('sp_shots_pm')}) · {v.sp_xg_pm:.2f} xG per match "
                   f"({R('sp_xg_pm')}) · {int(v.sp_goals)} goals",
    }


# ------------------------------------------------------------------------------------------------ one league
RATINGS = paths.OUTPUTS / 'rating' / 'ratings'
CATS90 = ['shooting', 'passing', 'dribbling', 'defending', 'goalkeeping', 'finishing', 'shot_stopping']


BREAKDOWN = ['shooting', 'passing', 'dribbling', 'defending', 'goalkeeping', 'total', 'pct', 'xg', 'shots', 'goals', 'xa',
             'assists', 'conceded', 'psxg_faced', 'errors', 'err_n', 'err_goal_n', 'dp_n', 'goals_conceded', 'ga_on',
             'takeon_won_n', 'takeon_lost_n', 'disp_n', 'foul_won_n', 'tackle_won_n', 'tackle_lost_n', 'aerial_won_n',
             'aerial_lost_n', 'foul_comm_n', 'yellow_n', 'red_n', 'pen_foul_n']


def breakdown(x):
    """Rating breakdown of one player-match (BREAKDOWN order): category values as used in the match value
    (shooting incl. goal / miss terms, passing incl. the assist bonus), total, percentile within the role, and a few
    supporting numbers."""
    from fmptool.rating import calibrate as C
    g = lambda k: getattr(x, k, 0) or 0
    err = -(C.ERR_XG_W * g('err_xg') + C.ERR_GOAL_W * g('err_goal_term'))
    v = [x.shooting_m, x.passing + C.AST_W * (x.ast_goal or 0), x.dribbling, x.defending, x.goalkeeping_m, x.total,
         x.match_pct, x.xg, x.shots, x.goals, x.xa, x.assists, x.goals_conceded, x.psxg_faced, err, g('err_n'),
         g('err_goal_n'), g('dp_n'), g('ga_cost'), g('ga_on')] + [g(k) for k in ['takeon_won_n', 'takeon_lost_n', 'disp_n',
         'foul_won_n', 'tackle_won_n', 'tackle_lost_n', 'aerial_won_n', 'aerial_lost_n', 'foul_comm_n', 'yellow_n', 'red_n', 'pen_foul_n']]
    return [None if pd.isna(a) else round(float(a), 3) for a in v]


def club_ratings(key, season, team):
    """Player ratings for one club (fmptool.rating; scripts/rating_ratings.py): season rating + percentile within the
    league role, last 5 match ratings, and every match's ratings by date. None when the ratings are not built."""
    d = RATINGS / key / season
    if not (d / 'season_ratings.csv').exists():
        return None
    if getattr(club_ratings, 'key', None) != (key, season):
        club_ratings.st = pd.read_csv(d / 'season_ratings.csv')
        club_ratings.mr = pd.read_csv(d / 'match_ratings.csv.gz', low_memory=False)
        club_ratings.key = (key, season)
    st, mr = club_ratings.st, club_ratings.mr
    rated = mr[mr.rating.notna()].sort_values('date')
    mine = st[st.team.str.split(' / ').apply(lambda ts: team in ts)]
    players = {}
    for p in mine.itertuples():
        last = rated[rated.player_id == p.player_id].tail(5)
        players[p.player] = dict(
            role=p.role, min=int(round(p.minutes)), apps=int(p.matches), rating=r(p.season_rating, 2),
            pct=None if pd.isna(p.pct_role) else int(round(100 * p.pct_role)),
            pool=None if pd.isna(p.pct_role_n) else int(p.pct_role_n), rel=r(p.reliability, 2),
            avg=r(p.avg_match_rating, 2), ranked=bool(p.rankable),
            cats={c: r(getattr(p, c + '_90'), 3) for c in CATS90 if hasattr(p, c + '_90')},
            last5=[[m.date, m.team if m.team != team else '', r(m.rating, 1), int(round(m.minutes))]
                   for m in last.itertuples()],
            roll5=r(last.rating.mean(), 2) if len(last) else None)
    matches = {}
    for date, g in rated[rated.team == team].groupby('date'):
        g = g.sort_values(['starter', 'minutes'], ascending=False)
        matches[date] = dict(team=r(np.average(g.rating, weights=g.minutes), 2),
                             players=[[x.player, x.role_group, int(round(x.minutes)), r(x.rating, 1), int(bool(x.starter)),
                                       breakdown(x)] for x in g.itertuples()])
    contrib = []                                          # goal contributions (Opta's own goal / assist tags)
    try:
        from fmptool.rating import contrib as rcontrib
        cg = rcontrib.contributions(key, season)
        tid = mr.loc[mr.team == team, 'team_id'].iloc[0] if 'team_id' in mr and (mr.team == team).any() else None
        cg = cg[cg.team_id == tid] if tid is not None else cg.iloc[0:0]
        nm = st.drop_duplicates('player_id').set_index('player_id').player
        mins = st.drop_duplicates('player_id').set_index('player_id').minutes
        cg = cg.assign(ga=cg.goals + cg.assists).query('ga > 0').sort_values(['ga', 'goals'], ascending=False)
        contrib = [[nm.get(c.player_id, c.player), int(c.goals), int(c.assists), int(c.pen_goals),
                    int(round(mins.get(c.player_id, 0)))] for c in cg.itertuples()]
    except Exception as ex:                               # never block the site on this card
        print('goal contributions skipped:', ex)
    typ = RATINGS.parent / 'models' / 'role_typical_match.json'
    typical = json.loads(typ.read_text())['roles'] if typ.exists() else {}
    return dict(scale='Match rating 3-10 (6.78 = average); season rating from value per 90, shrunk by reliability; '
                      'percentile within the league role (regulars only)', players=players, matches=matches,
                contrib=contrib, typical=typical, breakdown_cols=BREAKDOWN)


def build_league(key, season=None, images=True, log=print, europe=None):
    S = store.load(key, season); meta = S['meta']; lg = leagues.get(key); season = meta['season']
    sd = Path(leagues.season_dir(key, season))
    out = MOP / 'data' / key / season
    teams = [x['team'] for x in meta['teams']]; n = len(teams)
    name = {x['team']: DISPLAY.get(x['team'], x['name']) for x in meta['teams']}
    slug = {t: gr._slug(v) for t, v in name.items()}
    clubs_csv = pd.read_csv(sd / '_clubs.csv') if (sd / '_clubs.csv').exists() else pd.DataFrame()
    by_id = {r_.team_id: r_ for r_ in clubs_csv.itertuples()} if len(clubs_csv) else {}
    id_of = {x['team']: x['id'] for x in meta['teams']}
    A, rel, P = S['metrics'], S['reliability'], S['dim_scores']
    dims = S['dimensions']; dnames = [d['name'] for d in dims]
    T, R, up, st, M = S['table'], S['results'], S['upcoming'], S['map_stats'], S['maps']
    sam = S['samples']

    # logos
    logo = {}
    for t in teams:
        f = gr.find_logo(name[t])
        if f:
            dst = MOP / 'logos' / f'{slug[t]}{Path(f).suffix}'; dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists() or dst.stat().st_size != Path(f).stat().st_size: shutil.copyfile(f, dst)
            logo[t] = f'logos/{dst.name}'
        else:
            logo[t] = ''

    # upcoming fixtures in the league's local time
    if len(up):
        ko = pd.to_datetime(up.date.astype(str) + ' ' + up.time.fillna('00:00:00').astype(str), utc=True,
                            errors='coerce').dt.tz_convert(TZ.get(key, 'UTC'))
        up = up.assign(date=ko.dt.strftime('%Y-%m-%d').values, time=ko.dt.strftime('%H:%M').values)

    # dimensions: percentiles, style similarity
    pc = {d: P[f'{d}_pct'] for d in dnames}
    style = [d['name'] for d in dims if d['kind'] == 'style']
    Ssc = P[style]
    heat_order = P[f'{dnames[0]}_pct'].sort_values(ascending=False).index.tolist()

    # season card
    nm = T.mp
    xg_for, xg_ag = st.xg_all_pm, st.xga_all_pm
    gfpm, gapm = T.gf / nm, T.ga / nm

    # report links: home club live, frozen next opponent
    reports = {}
    rep_src = paths.OUTPUTS / 'reports' / key / season
    if key == HOME['league']:
        live = rep_src / f'{slug[HOME["team"]]}.html'
        if live.exists():
            dst = MOP / 'reports' / key / season / live.name; dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(live, dst)
            reports[HOME['team']] = dict(kind='live', note=f'Updated weekly · data to {meta["status"]}',
                                         href=f'report.html?r={key}/{season}/{live.stem}')
    # frozen opponent reports of the home club's upcoming matches, any competition, kept in the opponent's league
    for mf, man in upcoming_frozen():
        if man['league'] != key: continue
        dst = MOP / 'reports' / 'frozen' / key / season / mf.with_suffix('.html').name
        dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(mf.with_suffix('.html'), dst)
        reports[man['team']] = frozen_entry(man, key, season, dst.stem)

    # league file
    table = [dict(key=t, name=name[t], **{k: int(T.at[t, k]) for k in ('rank', 'mp', 'w', 'd', 'l', 'gf', 'ga', 'gd',
                                                                         'pts')},
                  form=list(T.at[t, 'form'])) for t in T.index]
    light = {t: dict(name=name[t], slug=slug[t], logo=logo[t],
                     col=club_colour(*(getattr(by_id[id_of[t]], c, None) for c in ('shirt1', 'shirt2')))
                     if id_of[t] in by_id else '#000000',
                     x=r(pc[dnames[0]][t], 1), y=r(pc['Box access'][t], 1) if 'Box access' in pc else None,
                     rank=int(T.at[t, 'rank']) if t in T.index else None) for t in teams}
    league_maps = {k.split('/')[1]: arr(v) for k, v in M.items() if k.startswith('grid/') and k.endswith('/_league')}
    league_zones = {k.split('/')[1]: arr(v, 1) for k, v in M.items() if k.startswith('zones/') and k.endswith('/_league')}
    league_zpm = {k.split('/')[1]: arr(v, 2) for k, v in M.items() if k.startswith('zpm/') and k.endswith('/_league')}
    rose = lambda team: {k: {f: arr(M[f'rose/{k}/{f}/{team}'], 2) for f in ('pm', 'share', 'ok', 'len', 'fwd')}
                         for k in ('passes', 'carries')}
    league = dict(league=key, league_name=lg.name, country=lg.country, season=season,
                  season_label=meta['season_label'], status=meta['status'], week=meta['round'],
                  results_to=str(R.date.max()) if len(R) else '', n_teams=n, built=meta['built'],
                  code=meta.get('code'), teams=light, order=sorted(teams, key=lambda t: name[t]), table=table,
                  heat=dict(teams=heat_order, dims=dnames,
                            z=[[r(pc[d][t], 1) for d in dnames] for t in heat_order]),
                  dims=[{k: d[k] for k in ('name', 'group', 'kind', 'band', 'provisional', 'r_full')} for d in dims],
                  league_maps=league_maps, league_zones=league_zones, league_zpm=league_zpm, league_rose=rose('_league'),
                  home=HOME['team'] if key == HOME['league'] else None)
    size = dump(out / 'league.json', league)
    size += dump(out / 'league.fine.json', {k: quant(M[f'fine/{k}/_league']) for k in ZONED})

    # clubs
    n_img = 0; prof = None
    for t in teams:
        s = slug[t]; ro = S['roster'][t]; co = S['coaches'].get(t, [])
        rs = R[R.team == t].sort_values('date', ascending=False)
        cards = []
        for d in dims:
            mets = []
            for m in d['metrics']:
                v = A.at[t, m['metric']]
                mets.append(dict(label=m['label'], value=r(v, 2 if abs(v) < 3 else 1), unit=m['unit'],
                                 avg=r(A[m['metric']].mean(), 2 if abs(v) < 3 else 1),
                                 rank=rank_of(A[m['metric']], t), pct=r(pct(A[m['metric']])[t], 1), dir=m['dir'],
                                 rel=r(m['r_full'], 2), phase=m['phase']))
            cards.append(dict(dim=d['name'], group=d['group'], kind=d['kind'], provisional=d['provisional'],
                              pct=r(pc[d['name']][t], 1), rel=r(d['r_full'], 2), metrics=mets))
        dist = ((Ssc - Ssc.loc[t]) ** 2).sum(axis=1).pow(.5).drop(t).sort_values()
        sim = (1 - dist / ((Ssc - Ssc.mean()) ** 2).sum(axis=1).pow(.5).max() / 2).clip(0, 1) * 100
        cur = next((c for c in co if c['active']), co[-1] if co else None)
        prev = [c for c in co if c is not cur]
        rec = lambda c: f"{c['w']}-{c['d']}-{c['l']}" if c and c.get('n') else '–'
        venue = getattr(by_id.get(id_of[t]), 'venue', '') if id_of[t] in by_id else ''
        coach = dict(name=cur['name'] if cur else '', venue=venue if isinstance(venue, str) else '',
                     changes=[dict(name=c['name'], end=c['end']) for c in prev if c['end']])
        coach2 = dict(current=dict(name=cur['name'], nat=cur['nationality'], start=cur['start'], n=cur['n'],
                                   rec=rec(cur), ppg=cur['ppg'], gf=cur['gf'], ga=cur['ga'], xgd=cur['xgd'],
                                   n_ev=cur['n_events'], formation=cur['formation'], f_share=cur['formation_share'])
                      if cur else {},
                      previous=[dict(name=c['name'], end=c['end'], n=c['n'], rec=rec(c), ppg=c['ppg'],
                                     formation=c['formation']) for c in prev])
        squad = sorted(ro['squad'], key=lambda p: -p['minutes'])
        roster = dict(formation=ro['formation'], share=round(100 * ro['starts'] / max(ro['n'], 1)), n=ro['n'],
                      others=ro['others'], rule=ro['rule'],
                      xi=[dict(player=p['player'], role=abbr(p['role']), x=p['x'], y=p['y'], min=p['minutes'])
                          for p in ro['xi'] if p['player']],
                      squad=[dict(player=p['player'], role=abbr(p['main_role']), apps=p['apps'], starts=p['starts'],
                                  min=p['minutes']) for p in squad])
        players = [dict(name=p['player'], role=abbr(p['main_role']), min=p['minutes']) for p in squad[:11]]
        # headshots
        img = {}
        for p in squad:                                   # images=False: link the thumbnails already made, make none
            dst = MOP / 'img' / key / s / f'{gr._slug(p["player"])}.webp'
            if images:
                f = gr.find_portrait(p['player'], name[t])
                if f: thumb(Path(f), dst)
            img[p['player']] = f'img/{key}/{s}/{dst.name}' if dst.exists() else ''
            n_img += bool(img[p['player']])
        # maps
        sm = sam[sam.team == t]
        rows = lambda k, cols: [[(None if pd.isna(x) else (round(float(x), 3) if isinstance(x, (float, np.floating))
                                                             else x)) for x in rw] for rw in sm[sm.kind == k][cols].values.tolist()]
        gks = sm[sm.kind == 'goalkicks']
        maps = dict(rose=rose(t), nev=int(st.at[t, 'matches']), def_med=r(st.at[t, 'def_median_x'], 2),
                    grids={k.split('/')[1]: arr(v) for k, v in M.items() if k.startswith('grid/') and k.endswith(f'/{t}')},
                    zones={k: arr(M[f'zones/{k}/{t}'], 1) for k in ZONED},
                    zpm={k: arr(M[f'zpm/{k}/{t}'], 2) for k in ZONED},
                    cap=captions(st, t, n),
                    crosses=[[a, b, x, y, int(f)] for a, b, x, y, f in rows('crosses', ['x0', 'y0', 'x1', 'y1', 'flag'])],
                    shots=rows('shots', ['x0', 'y0', 'value', 'flag']),
                    conceded=rows('conceded', ['x0', 'y0', 'value', 'flag']),
                    corners=rows('corners', ['x0', 'y0', 'x1', 'y1']),
                    fks=rows('fks', ['x0', 'y0', 'x1', 'y1', 'flag']),
                    fk_direct=rows('fk_direct', ['x0', 'y0', 'value', 'flag']),
                    spshots=rows('spshots', ['x0', 'y0', 'value', 'flag', 'label']),
                    goalkicks=[[a, b, x, y, int(x < gc.THIRD1), int(f)] for a, b, x, y, f in
                               gks[['x0', 'y0', 'x1', 'y1', 'flag']].values.tolist()],
                    gk_rec=[[p, int(c)] for p, c in gks[gks.label.fillna('') != ''].label.value_counts().head(5).items()])
        mine_up = up[(up.home == t) | (up.away == t)].head(5) if len(up) else up
        club = dict(name=name[t], logo=logo[t], slug=s, col=light[t]['col'],
                    rank=int(T.at[t, 'rank']), mp=int(T.at[t, 'mp']), rec=f"{T.at[t, 'w']}-{T.at[t, 'd']}-{T.at[t, 'l']}",
                    gd=int(T.at[t, 'gd']), pts=int(T.at[t, 'pts']), form=list(T.at[t, 'form']),
                    season=dict(gf=r(gfpm[t]), ga=r(gapm[t]), xg=r(xg_for[t]), xga=r(xg_ag[t])),
                    season_pct=dict(gf=r(pct(gfpm)[t], 1), ga=r(100 - pct(gapm)[t], 1), xg=r(pct(xg_for)[t], 1),
                                    xga=r(100 - pct(xg_ag)[t], 1)),
                    cards=cards, similar=[[name[o], round(float(sim[o]))] for o in dist.index[:5]],
                    matches=[dict(date=m.date, week=int(m.week), opp=name.get(m.opp, m.opp), ha=m.ha,
                                  score=f'{m.gf}-{m.ga}', res=m.res, opp_logo_key=m.opp) for m in rs.itertuples()],
                    upcoming=[dict(date=m.date, time=m.time, week=int(m.week), ha='H' if m.home == t else 'A',
                                   opp=name.get(m.away if m.home == t else m.home, m.away if m.home == t else m.home),
                                   opp_logo_key=m.away if m.home == t else m.home) for m in mine_up.itertuples()],
                    x=light[t]['x'], y=light[t]['y'], coach=coach, coach2=coach2, roster=roster, players=players,
                    maps=maps, report=reports.get(t), img=img, europe=(europe or {}).get(str(id_of[t]), []))
        size += dump(out / 'clubs' / f'{s}.json', club)
        size += dump(out / 'clubs' / f'{s}.fine.json', {k: quant(M[f'fine/{k}/{t}']) for k in ZONED})
        rt = club_ratings(key, season, t)
        if rt is not None:
            size += dump(out / 'clubs' / f'{s}.ratings.json', rt)
            if prof is None:                              # player pages: one profile build per league
                from fmptool.rating import profile as rprof
                prof = rprof.build_profiles(key, season)
            pl = prof.get(t, {})
            # player pages load one small file per player; <club>.players.json is only the index (name -> slug,
            # role, minutes), so a player page no longer downloads the whole squad's maps (~250 KB per club)
            pdir = out / 'clubs' / f'{s}.players'
            if pdir.exists(): shutil.rmtree(pdir)
            index = {}
            for nm, pr in pl.items():
                pr['slug'] = gr._slug(nm)
                index[nm] = dict(slug=pr['slug'], role=pr.get('role'), min=(pr.get('usage') or {}).get('min'))
                size += dump(pdir / f"{pr['slug']}.json", pr)
            size += dump(out / 'clubs' / f'{s}.players.json', index)
    reps = ', '.join(f"{name[t]} ({v['kind']})" for t, v in reports.items()) or 'none'
    log(f'[{key}] {n} clubs, {n_img} headshots, data {size / 1e6:.1f} MB, reports: {reps}')
    return dict(key=key, name=lg.name, country=lg.country, season=season, season_label=meta['season_label'],
                status=meta['status'], week=meta['round'], n_teams=n,
                reports=[dict(team=name[t], slug=slug[t], logo=logo[t], **v) for t, v in reports.items()],
                clubs=[dict(name=x['name'], slug=light[x['key']]['slug'], logo=light[x['key']]['logo'],
                            rank=x['rank'], pts=x['pts']) for x in table])


# ------------------------------------------------------------------------------------------------ European cups
EURO_TZ = 'Europe/Paris'                 # UEFA kick-offs are shown in CET/CEST
ZONES = [(8, 'r16', 'Round of 16'), (24, 'po', 'Knockout play-offs'), (99, 'out', 'Eliminated')]


def scope_clubs():
    """{Opta id: league, season, slug, name, logo, href} for the clubs of the 150 (store meta + logos on the site)."""
    out = {}
    for lg in leagues.LEAGUES:
        for mf in sorted((paths.OUTPUTS / 'store' / lg.key).glob('*/meta.json'))[-1:]:
            meta = json.loads(mf.read_text(encoding='utf-8'))
            for x in meta['teams']:
                nm = DISPLAY.get(x['team'], x['name']); sl = gr._slug(nm)
                lf = next(iter(sorted((MOP / 'logos').glob(f'{sl}.*'))), None)
                out[str(x['id'])] = dict(league=lg.key, season=meta['season'], slug=sl, name=nm, team=x['team'],
                                         logo=f'logos/{lf.name}' if lf else '',
                                         href=f"club.html#{lg.key}/{meta['season']}/{sl}")
    return out


def europe_data(season=None):
    """Every European cup of the season on disk: league-phase table (UEFA order: points, goal difference, goals,
    away goals, wins, away wins) and all matches with round labels; plus {Opta id: [club blocks]} for the 150."""
    sys.path.insert(0, str(ROOT / 'scripts')); import build_reports as br
    scope = scope_clubs(); comps, by_club = [], {}
    for lg in leagues.EUROPE:
        try:
            sd = Path(leagues.season_dir(lg.key, season))
        except FileNotFoundError:
            continue
        fx = br._fixtures(lg.key, sd.name.split('_')[1])
        ko = pd.to_datetime(fx.date.astype(str) + ' ' + fx.time.fillna('00:00:00').astype(str).str.rstrip('Z'),
                            utc=True, errors='coerce').dt.tz_convert(EURO_TZ)
        fx = fx.assign(ldate=ko.dt.strftime('%Y-%m-%d').values, ltime=ko.dt.strftime('%H:%M').values)
        nm = lambda i, n: scope[i]['name'] if i in scope else n
        played = lambda r: r.status == 'Played' and pd.notna(r.home_ft)
        # league-phase table
        T = {}
        ls = fx[fx.stage == 'League Stage'].sort_values(['date', 'time'])
        for r in ls.itertuples():
            for side, i, n in (('h', r.home_id, r.home), ('a', r.away_id, r.away)):
                T.setdefault(i, dict(id=i, name=nm(i, n), mp=0, w=0, d=0, l=0, gf=0, ga=0, agf=0, aw=0, form=[]))
            if not played(r): continue
            hg, ag = int(r.home_ft), int(r.away_ft)
            for i, gf, ga, away in ((r.home_id, hg, ag, 0), (r.away_id, ag, hg, 1)):
                t = T[i]; res = 'W' if gf > ga else 'D' if gf == ga else 'L'
                t['mp'] += 1; t['gf'] += gf; t['ga'] += ga; t[res.lower()] += 1; t['form'].append(res)
                if away: t['agf'] += gf; t['aw'] += res == 'W'
        for t in T.values(): t['pts'] = 3 * t['w'] + t['d']; t['gd'] = t['gf'] - t['ga']
        table = sorted(T.values(), key=lambda t: (-t['pts'], -t['gd'], -t['gf'], -t['agf'], -t['w'], -t['aw'], t['name']))
        for k, t in enumerate(table, 1):
            t.update(rank=k, zone=next(z for lim, z, _ in ZONES if k <= lim), form=t['form'][-5:],
                     logo=scope[t['id']]['logo'] if t['id'] in scope else '',
                     href=scope[t['id']]['href'] if t['id'] in scope else '')
            for x in ('agf', 'aw'): t.pop(x)
        # matches
        ms = []
        for _, r in fx.sort_values(['date', 'time']).iterrows():
            ms.append(dict(id=r.match_id, date=r.ldate, time=r.ltime, label=br._label(lg.key, r, fx),
                           stage=r.stage if isinstance(r.stage, str) else '',
                           home=nm(r.home_id, r.home), away=nm(r.away_id, r.away), home_id=r.home_id, away_id=r.away_id,
                           score=f'{int(r.home_ft)}-{int(r.away_ft)}' if played(r) else ''))
        ab = br.EURO_ABBR[lg.key]; rk = {t['id']: t for t in table}
        comps.append(dict(key=lg.key, name=lg.name, abbr=ab, season=sd.name.split('_')[1], n_played=sum(bool(m['score']) for m in ms),
                          phase_done=bool(len(ls)) and all(ls.status == 'Played'), zones=[[l, z, t] for l, z, t in ZONES],
                          table=table, matches=ms))
        for i in set(fx.home_id) | set(fx.away_id):
            if i not in scope: continue
            mine = []
            for m in ms:
                if i not in (m['home_id'], m['away_id']): continue
                h = m['home_id'] == i; o = m['away_id'] if h else m['home_id']
                sc = m['score'].split('-') if m['score'] else None
                gf, ga = (sc if h else sc[::-1]) if sc else (None, None)
                mine.append(dict(date=m['date'], time=m['time'], label=m['label'], stage=m['stage'], ha='H' if h else 'A',
                                 opp=m['away'] if h else m['home'], opp_logo=scope[o]['logo'] if o in scope else '',
                                 opp_href=scope[o]['href'] if o in scope else '',
                                 score=f'{gf}-{ga}' if sc else '',
                                 res=('W' if int(gf) > int(ga) else 'D' if gf == ga else 'L') if sc else ''))
            t = rk.get(i)
            by_club.setdefault(i, []).append(dict(comp=lg.key, name=lg.name, abbr=ab, matches=mine,
                                                  rank=t['rank'] if t else None, n=len(table), pts=t['pts'] if t else None,
                                                  zone=t['zone'] if t else None,
                                                  out=None if t else re.sub(r' (1st|2nd) leg$', '', next((m['label'] for m in reversed(mine)), ''))))
    return comps, by_club


def build_europe(season=None):
    """Write data/europe/<season>/<comp>.json; returns (index entries, {Opta id: club blocks})."""
    comps, by_club = europe_data(season); idx = []
    for c in comps:
        dump(MOP / 'data' / 'europe' / c['season'] / f"{c['key']}.json", c)
        idx.append(dict({k: c[k] for k in ('key', 'name', 'abbr', 'season', 'n_played', 'phase_done', 'zones')},
                        table=[{k: t[k] for k in ('id', 'rank', 'name', 'logo', 'href', 'mp', 'w', 'd', 'l', 'gf', 'ga',
                                                   'gd', 'pts', 'form', 'zone')} for t in c['table']]))
        print(f"[{c['key']}] {c['name']}: {c['n_played']} matches played, {len(c['table'])} clubs in the league phase")
    return idx, by_club


def upcoming_frozen():
    """[(manifest path, manifest)] of frozen reports for the home club's matches from today on, soonest first."""
    today = datetime.date.today().isoformat(); out = []
    for mf in sorted((paths.OUTPUTS / 'reports' / 'frozen').glob('*/*/*.json')):
        man = json.loads(mf.read_text(encoding='utf-8'))
        if man.get('for_team') == HOME['team'] and man['match']['date'] >= today and mf.with_suffix('.html').exists():
            out.append((mf, man))
    return sorted(out, key=lambda x: x[1]['match']['date'])


def frozen_entry(man, key, season, stem):
    m = man['match']; lab = m.get('label') or f"GW{m['week']}"
    return dict(kind='frozen', team_key=man['team'], league=key, date=m['date'],
                href=f'report.html?r=frozen/{key}/{season}/{stem}',
                note=f"Next opponent · built before {gc.display_name(m['home'])} vs {gc.display_name(m['away'])} "
                     f"({lab}, {m['date']}) · data to {man['status']}")


def stamp_site(home):
    """SITE.dataThrough / SITE.updated in docs/assets/js/site.js from the home league's store."""
    p = paths.DOCS / 'assets' / 'js' / 'site.js'; s = p.read_text(encoding='utf-8')
    s = re.sub(r"dataThrough: '[^']*'", f"dataThrough: 'Matchweek {home['week']}'", s)
    s = re.sub(r"updated: '[^']*'", f"updated: '{datetime.date.today().strftime('%-d %b %Y')}'", s)
    p.write_text(s, encoding='utf-8')


def build(keys=None, season=None, images=True):
    """Build the site data of `keys` (default: every league) and update index.json and the site.js stamp; the other
    leagues in index.json are kept as they are. Returns {league: summary}."""
    gr.ASSETS_DIR = str(paths.ASSETS_DIR)
    for k, v in DISPLAY.items(): gc.set_team_name(k, v)
    idx_path = MOP / 'data' / 'index.json'
    idx = json.loads(idx_path.read_text(encoding='utf-8')) if idx_path.exists() else {'leagues': []}
    have = {x['key']: x for x in idx['leagues']}; done = {}
    eu_idx, eu_clubs = build_europe(season)
    for key in keys or [x.key for x in leagues.LEAGUES]:
        try:
            have[key] = done[key] = build_league(key, season, images=images, europe=eu_clubs)
        except FileNotFoundError as ex:
            print(f'[{key}] skipped: {ex}')
    order = [x.key for x in leagues.LEAGUES]
    idx = dict(built=datetime.datetime.now().isoformat(timespec='seconds'), home=dict(HOME, name='Inter Milan',
               slug='inter-milan'), leagues=sorted(have.values(), key=lambda x: order.index(x['key'])), europe=eu_idx)
    # every upcoming frozen opponent report is listed with the home league (menu, builder), soonest first
    home = next((x for x in idx['leagues'] if x['key'] == HOME['league']), None)
    if home is not None:
        fz = []
        for x in idx['leagues']:
            fz += [r for r in x.get('reports', []) if r.get('kind') == 'frozen']
        home['reports'] = [r for r in home.get('reports', []) if r.get('kind') != 'frozen'] + \
            sorted({r['href']: r for r in fz if r.get('date', '') >= datetime.date.today().isoformat()}.values(),
                   key=lambda r: r.get('date', ''))                  # played matches drop out
    dump(idx_path, idx)
    if HOME['league'] in have: stamp_site(have[HOME['league']])
    tot = sum(f.stat().st_size for f in MOP.rglob('*') if f.is_file())
    print(f'docs/mop: {tot / 1e6:.1f} MB in total')
    return done


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], allow_abbrev=False)
    ap.add_argument('--league', nargs='*', default=[x.key for x in leagues.LEAGUES])
    ap.add_argument('--season', help='default: latest in the store')
    ap.add_argument('--no-images', action='store_true')
    a = ap.parse_args()
    build(a.league, a.season, images=not a.no_images)


if __name__ == '__main__':
    main()
