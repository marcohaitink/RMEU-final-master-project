"""Build model-of-play reports from the modules and the notes files (no notebook). Run from the repository root.

    python scripts/build_reports.py --league serie-a --team Inter                # one report
    python scripts/build_reports.py --league serie-a --all                       # every club of the league
    python scripts/build_reports.py --league la-liga --team "Real Madrid" --team Barcelona
    python scripts/build_reports.py --league serie-a --team Inter --publish      # also docs/reports/model-of-play.html
    python scripts/build_reports.py --league serie-a --team Inter --findings     # print the auto findings only
    python scripts/build_reports.py --freeze-next-opponent                       # freeze the home team's next opponent
    python scripts/build_reports.py --next-match                                 # show it (league or European cup)
    python scripts/build_reports.py --render-frozen outputs/reports/frozen/serie-a/2026-2027/torino_before_gw15.json

Reports go to outputs/reports/<league>/<season>/<club slug>.html with build_log.json beside them (a club that fails is
skipped and logged; the others are still built). The season is loaded once; all clubs share it.

Analyst notes: notes/<club slug>.md (fmptool.gamemodel.notes) - one box at the top of each report part, empty when
there is no note; facts the notes rest on are checked against this build's numbers and flagged when they no longer
hold. Teams: data name ('Internazionale'), display name ('Inter Milan'), slug ('inter-milan') or an unambiguous part
of a name ('Inter').

Frozen opponent reports are frozen as data: a small manifest (league, season, club, the match it was built for, and
the ids of every league match played before it). Rendering a manifest rebuilds the report from exactly those
matches, so the numbers stay as they were before the match while layout and wording follow the current code.
"""
import argparse, datetime, json, os, sys, time, traceback, warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fmptool import leagues, paths                                                       # noqa: E402
from fmptool.gamemodel import core as gc, buildup as bu, progression as pg, finishing as fn, report as gr, \
    att_transition as tr, def_organisation as do, store, notes as gn                    # noqa: E402

HOME = dict(league='serie-a', team='Internazionale', name='Inter Milan')   # the club the site is built around
DISPLAY = {'Internazionale': 'Inter Milan'}                                 # data name -> display name
OUT = paths.OUTPUTS / 'reports'
FROZEN = OUT / 'frozen'


def setup():
    gr.ASSETS_DIR = str(paths.ASSETS_DIR)
    for k, v in DISPLAY.items(): gc.set_team_name(k, v)


def resolve(teams, names):
    """Data names for the given names (data / display name, slug or an unambiguous part of a name)."""
    out = []
    for n in names:
        k = n.strip().lower()
        exact = [t for t in teams if k in (t.lower(), gc.display_name(t).lower(), gr._slug(gc.display_name(t)))]
        part = [t for t in teams if k in t.lower() or k in gc.display_name(t).lower()]
        hit = exact or part
        if len(hit) != 1:
            sys.exit(f'team {n!r}: {"no match" if not hit else "ambiguous: " + ", ".join(hit)} '
                     f'(clubs: {", ".join(sorted(gc.display_name(t) for t in teams))})')
        out.append(hit[0])
    return out


def episodes(D):
    return dict(bu=bu.buildup_episodes(D), pg=pg.progression_episodes(D), fn=fn.finishing_episodes(D),
                tr=tr.transition_episodes(D))


def chapters(D, E, team):
    return [gr.buildup_chapter(E['bu'], D, team), pg.progression_chapter(E['pg'], D, team),
            fn.finishing_chapter(E['fn'], D, team), tr.transition_chapter(E['tr'], D, team),
            do.def_org_chapter(D, team)]


def stamp(D, extra=None):
    st = gc.data_status(D); code = store._git_commit()
    return ' · '.join(x for x in (extra, f'data to {st["text"]}', f'code {code}' if code else None) if x)


def build_one(D, E, metrics, team, path, extra_stamp=None, notes_extra=None):
    slug = gr._slug(gc.display_name(team))
    N = gn.check(gn.load(slug, notes_extra), metrics, team)
    gr.write_report(str(path), team, chapters(D, E, team), front=[gr.lineup_section(D, team)], notes=N,
                    stamp=stamp(D, extra_stamp))
    return dict(stale=gn.stale(N), notes=sorted(k for k, v in N.items() if v.text))


def build(league, season, teams, out=None, publish=False, D=None):
    t0 = time.time()
    D = D or gc.build_all(leagues.season_dir(league, season))
    E = episodes(D); metrics = store.metrics_table(D)
    all_teams = sorted(set(D['matches'].home) | set(D['matches'].away))
    todo = all_teams if teams == ['*'] else resolve(all_teams, teams)
    out = Path(out or OUT / league / D['season']); out.mkdir(parents=True, exist_ok=True)
    print(f'{leagues.get(league).name} {D["season"]}: loaded in {time.time() - t0:.0f}s, {len(todo)} report(s)'
          f' -> {out}', flush=True)
    log = {}
    for t in todo:
        t1 = time.time(); path = out / f'{gr._slug(gc.display_name(t))}.html'
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter('always')
            try:
                r = build_one(D, E, metrics, t, path)
                r.update(ok=True, mb=round(path.stat().st_size / 1e6, 1))
            except Exception as ex:                                         # noqa: BLE001 - skip, log, go on
                r = dict(ok=False, error=f'{type(ex).__name__}: {ex}', traceback=traceback.format_exc()[-2000:])
        r.update(sec=round(time.time() - t1, 1), warnings=sorted({f'{x.category.__name__}: {str(x.message)[:140]}'
                                                                   for x in w if x.category is not ResourceWarning}))
        log[t] = r
        print(f'  {gc.display_name(t):28s} {"OK  " + str(r["mb"]) + " MB" if r["ok"] else "FAILED " + r["error"][:120]}'
              f'  {r["sec"]}s' + (f'  stale notes: {r["stale"]}' if r.get('stale') else ''), flush=True)
        if r['ok'] and publish and league == HOME['league'] and t == HOME['team']:
            Path(paths.REPORT_FILE).parent.mkdir(parents=True, exist_ok=True)
            Path(paths.REPORT_FILE).write_bytes(path.read_bytes()); print(f'  published -> {paths.REPORT_FILE}')
    (out / 'build_log.json').write_text(json.dumps(dict(built=datetime.datetime.now().isoformat(timespec='seconds'),
                                                        status=gc.data_status(D)['text'], reports=log), indent=1,
                                                   default=str, ensure_ascii=False), encoding='utf-8')
    bad = [t for t, r in log.items() if not r['ok']]
    print(f'{len(log) - len(bad)} built, {len(bad)} failed{": " + ", ".join(bad) if bad else ""} '
          f'({time.time() - t0:.0f}s)')
    return 1 if bad else 0


def findings(league, season, team):
    D = gc.build_all(leagues.season_dir(league, season)); E = episodes(D)
    t = resolve(sorted(set(D['matches'].home)), [team])[0]
    parts = {'Build-up': gr.buildup_findings(E['bu'], D, t), 'Progression': pg.progression_findings(E['pg'], D, t),
             'Finishing': fn.finishing_findings(E['fn'], D, t),
             'Attacking transition': tr.transition_findings(E['tr'], D, t),
             'Defensive organisation': do.def_org_findings(D, t, do.reliability(D))}
    for part, F in parts.items():
        print(f'\n=== {part}')
        for k, v in F.items():
            print(k); [print('  -', s) for s in v]


# ------------------------------------------------------------------------------------------------ frozen reports
OPP_NOTES = gn.NOTES_DIR / 'opponents'          # match notes of frozen opponent reports: <file stem>.md


def next_fixture(league, team, season=None, required=True):
    import pandas as pd
    fx = pd.read_csv(Path(leagues.season_dir(league, season)) / '_fixtures.csv')
    up = fx[(fx.status != 'Played') & ((fx.home == team) | (fx.away == team))].sort_values(['date', 'time'])
    if not len(up):
        if required: sys.exit(f'no upcoming match for {team}')
        return None
    return up.iloc[0]


EURO_ABBR = {'ucl': 'UCL', 'uel': 'UEL', 'uecl': 'UECL'}
STAGE_ABBR = {'1st Qualifying Round': 'Q1', '2nd Qualifying Round': 'Q2', '3rd Qualifying Round': 'Q3',
              'League Stage': 'MD', 'Knockout Round Play-offs': 'KO PO', 'Play-offs': 'PO', 'Round of 16': 'R16',
              'Quarter-finals': 'QF', 'Semi-finals': 'SF', 'Final': 'Final'}


def _fixtures(key, season=None):
    import pandas as pd
    try:
        fx = pd.read_csv(Path(leagues.season_dir(key, season)) / '_fixtures.csv', dtype={'home_id': str, 'away_id': str})
    except FileNotFoundError:
        return None
    if 'stage' not in fx: fx['stage'] = None
    return fx


def _label(key, r, fx):
    """'GW15' (league), 'UCL MD7' (league phase), 'UCL R16 1st leg' / 'UEL QF 2nd leg' (two-legged rounds),
    'UCL 2nd Qualifying Round'..."""
    import pandas as pd
    if not leagues.is_europe(key): return f'GW{int(r["week"])}'
    ab, st = EURO_ABBR[key], (r.get('stage') if isinstance(r.get('stage'), str) else '') or ''
    if st == 'League Stage' and pd.notna(r.get('week')): return f'{ab} MD{int(r["week"])}'
    lab = f'{ab} {STAGE_ABBR.get(st, st)}'.strip()
    pair = {r['home_id'], r['away_id']}
    legs = fx[(fx.stage == st) & fx.apply(lambda x: {x.home_id, x.away_id} == pair, axis=1)].sort_values(['date', 'time'])
    if len(legs) == 2:
        lab += ' 1st leg' if legs.iloc[0].match_id == r['match_id'] else ' 2nd leg'
    return lab


def scope_league(team_id, season=None):
    """(league key, data name) of a club among the 150 of LEAGUES, by Opta id; (None, None) for any other club."""
    import pandas as pd
    for lg in leagues.LEAGUES:
        try:
            cl = pd.read_csv(Path(leagues.season_dir(lg.key, season)) / '_clubs.csv', dtype={'team_id': str})
        except FileNotFoundError:
            continue
        hit = cl[cl.team_id == str(team_id)]
        if len(hit):
            fx = _fixtures(lg.key, season)          # the data name, as the event data has it (= fixtures name)
            row = fx[fx.home_id == str(team_id)]
            return lg.key, (row.iloc[0].home if len(row) else hit.iloc[0].team)
    return None, None


def next_match(team=None, league=None, season=None, today=None):
    """The home club's next match in any competition: its league plus the European cups of the season. Returns a
    dict (date, time, week, home, away, label, competition, comp_key, opponent, opponent_id, opp_league - None when
    the opponent is not one of the 150 clubs) or None."""
    import pandas as pd
    league, team = league or HOME['league'], team or HOME['team']
    today = today or datetime.date.today().isoformat()
    hfx = _fixtures(league, season)
    tid = next(iter(set(hfx[hfx.home == team].home_id)), None)
    rows = []
    for key in [league] + [x.key for x in leagues.EUROPE]:
        fx = _fixtures(key, season)
        if fx is None: continue
        up = fx[(fx.status != 'Played') & (fx.date.astype(str).str[:10] >= today)
                & ((fx.home_id == tid) | (fx.away_id == tid))]
        for _, r in up.iterrows():
            rows.append((str(r.date)[:10], str(r.time or ''), key, r, fx))
    if not rows: return None
    d, t, key, r, fx = sorted(rows, key=lambda x: (x[0], x[1]))[0]
    home_side = r.home_id == tid
    opp_id = r.away_id if home_side else r.home_id
    opp_lg, opp = scope_league(opp_id, season)
    name = lambda side: team if r[f'{side}_id'] == tid else (opp or r[side])
    return dict(date=d, time=t, week=int(r.week) if pd.notna(r.week) else 0,
                home=name('home'), away=name('away'), label=_label(key, r, fx),
                competition=leagues.get(key).name, comp_key=key, opponent=opp or r['away' if home_side else 'home'],
                opponent_id=opp_id, opp_league=opp_lg)


def _parts():
    """[(part id, title, [(sub id, title)])] of the report outline - the building blocks of a tailored report."""
    return [dict(id=pid, title=t, subs=[dict(id=i, title=x) for i, x in subs]) for pid, t, subs in gr.REPORT_STRUCTURE]


def freeze(league, team, opponent, match, season=None, D=None):
    """Write the manifest of `opponent`'s report as before `match`, an empty match-notes file (one section per report
    part, notes/opponents/<stem>.md - kept if it exists) and render the report; returns the manifest path.
    The manifest lists the report's parts: the tailored opponent report starts from this frozen content."""
    D = D or gc.build_all(leagues.season_dir(league, season)); M = D['matches']
    ids = sorted(M[M.date.astype(str).str[:10] < str(match['date'])[:10]].match_id)
    d = FROZEN / league / D['season']; d.mkdir(parents=True, exist_ok=True)
    label = match.get('label') or f'GW{int(match["week"])}'           # 'GW15' (league) or 'UCL MD6' (Europe)
    league_gw = label.startswith('GW')
    stem = f'{gr._slug(gc.display_name(opponent))}_before_{"gw%02d" % int(match["week"]) if league_gw else gr._slug(label)}'
    notes_file = OPP_NOTES / f'{stem}.md'
    title = (f'{gc.display_name(opponent)} - before {gc.display_name(match["home"])} vs '
             f'{gc.display_name(match["away"])} ({label}, {str(match["date"])[:10]})')
    if not notes_file.exists():
        notes_file.parent.mkdir(parents=True, exist_ok=True)
        notes_file.write_text(gn.template(title, [x['id'] for x in _parts()]), encoding='utf-8')
    man = dict(league=league, season=D['season'], team=opponent, name=gc.display_name(opponent), for_team=team,
               match=dict(date=str(match['date'])[:10], week=int(match.get('week') or 0), home=match['home'],
                          away=match['away'], label=label, competition=match.get('competition') or leagues.get(league).name),
               match_ids=ids, n_matches=len(ids), status=gc.data_status(store._sub(D, set(ids)))['text'],
               notes=str(notes_file.relative_to(paths.ROOT)), parts=_parts(),
               frozen=datetime.datetime.now().isoformat(timespec='seconds'), code=store._git_commit())
    p = d / f'{stem}.json'
    p.write_text(json.dumps(man, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f'frozen: {p} ({len(ids)} matches, {man["status"]}); match notes: {man["notes"]}')
    render_frozen(p, D=D)
    return p


def render_frozen(manifest, D=None):
    man = json.loads(Path(manifest).read_text(encoding='utf-8'))
    D = D or gc.build_all(leagues.season_dir(man['league'], man['season']))
    store._clear_caches()
    Ds = store._sub(D, set(man['match_ids']))
    E = episodes(Ds); metrics = store.metrics_table(Ds)
    m = man['match']; vs = gc.display_name(man['for_team'])
    extra = (f'frozen before {gc.display_name(m["home"])} vs {gc.display_name(m["away"])} '
             f'({m.get("label") or "GW%s" % m["week"]}, {m["date"]})')
    out = Path(manifest).with_suffix('.html')
    notes_extra = paths.ROOT / man['notes'] if man.get('notes') else None
    r = build_one(Ds, E, metrics, man['team'], out, extra_stamp=extra, notes_extra=notes_extra)
    store._clear_caches()
    print(f'rendered: {out} ({out.stat().st_size / 1e6:.1f} MB) - next opponent of {vs}'
          + (f', stale notes {r["stale"]}' if r['stale'] else ''))
    return out


def archive_played(league=None, today=None):
    """Move frozen reports whose match date has passed to frozen/<league>/<season>/archive/. Returns the moved stems."""
    today = today or datetime.date.today().isoformat(); moved = []
    for mf in FROZEN.glob(f'{league or "*"}/*/*.json'):
        man = json.loads(mf.read_text(encoding='utf-8'))
        if man['match']['date'] >= today: continue
        arch = mf.parent / 'archive'; arch.mkdir(exist_ok=True)
        for f in (mf, mf.with_suffix('.html')):
            if f.exists(): f.replace(arch / f.name)
        moved.append(mf.stem)
    return moved


def ensure_next_frozen(league=None, team=None, season=None, D=None, rerender=False):
    """Freeze the home club's next opponent if that match has no frozen report yet (the numbers stay as they are
    now, before the match). An existing one is kept; rerender=True re-renders it from its manifest (e.g. after the
    match notes were written). Returns (manifest path or None, 'created' / 'kept' / 'rendered' / 'no fixture')."""
    league, team = league or HOME['league'], team or HOME['team']
    m = next_match(team, league, season)
    if m is None: return None, 'no fixture'
    opp, olg = m['opponent'], m['opp_league']
    if olg is None:                         # not one of the 150 clubs: European-matches-only light report (to come)
        return None, f'outside scope: {opp} ({m["label"]}, {m["date"]})'
    if olg != league: D = None              # the opponent's own league data
    hits = [p for p in FROZEN.glob('*/*/*.json')
            if json.loads(p.read_text(encoding='utf-8'))['match']['date'] == str(m['date'])[:10]
            and json.loads(p.read_text(encoding='utf-8'))['team'] == opp]
    if hits:
        man = json.loads(hits[0].read_text(encoding='utf-8'))
        if 'notes' not in man:                                  # manifest from before 8 Dec: add notes file + parts
            nf = OPP_NOTES / f'{hits[0].stem}.md'
            if not nf.exists():
                nf.parent.mkdir(parents=True, exist_ok=True)
                mt = man['match']
                nf.write_text(gn.template(f'{man["name"]} - before {gc.display_name(mt["home"])} vs '
                                          f'{gc.display_name(mt["away"])} (GW{mt["week"]}, {mt["date"]})',
                                          [x['id'] for x in _parts()]), encoding='utf-8')
            man.update(notes=str(nf.relative_to(paths.ROOT)), parts=_parts())
            hits[0].write_text(json.dumps(man, indent=1, ensure_ascii=False), encoding='utf-8')
        if rerender or not hits[0].with_suffix('.html').exists():
            render_frozen(hits[0], D=D); return hits[0], 'rendered'
        return hits[0], 'kept'
    return freeze(olg, team, opp, m, season, D=D), 'created'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], allow_abbrev=False)
    ap.add_argument('--league', default=HOME['league'], help=f'league key: {", ".join(x.key for x in leagues.LEAGUES)}')
    ap.add_argument('--season', help='e.g. 2026-2027 (default: latest on disk)')
    ap.add_argument('--team', action='append', default=[], help='club (repeatable)')
    ap.add_argument('--all', action='store_true', help='every club of the league')
    ap.add_argument('--out', help='output folder (default outputs/reports/<league>/<season>/)')
    ap.add_argument('--publish', action='store_true', help=f'copy the {HOME["name"]} report to {paths.REPORT_FILE}')
    ap.add_argument('--findings', action='store_true', help='print the auto findings of --team, build nothing')
    ap.add_argument('--freeze-next-opponent', action='store_true',
                    help=f'freeze the report of {HOME["name"]}\'s next opponent (kept if it exists, then re-rendered '
                         f'with its match notes, notes/opponents/<file>.md)')
    ap.add_argument('--render-frozen', metavar='MANIFEST', help='re-render a frozen report from its manifest')
    ap.add_argument('--freeze-opponent', metavar='TEAM',
                    help=f'freeze TEAM (of --league) before a match against {HOME["name"]} in any competition; with '
                         '--date YYYY-MM-DD, --venue home|away (TEAM\'s side) and --label (e.g. "UCL MD6")')
    ap.add_argument('--date'); ap.add_argument('--venue', choices=['home', 'away'], default='home')
    ap.add_argument('--label', help='round label shown on the report, e.g. "UCL MD6" (default GW<week>)')
    ap.add_argument('--next-match', action='store_true', help=f'print {HOME["name"]}\'s next match (any competition)')
    a = ap.parse_args()
    if a.next_match:
        print(json.dumps(next_match(season=a.season), indent=1, ensure_ascii=False)); return 0
    setup()
    if a.render_frozen: return render_frozen(a.render_frozen) and 0
    if a.freeze_opponent:
        if not a.date: sys.exit('--freeze-opponent needs --date YYYY-MM-DD')
        D = gc.build_all(leagues.season_dir(a.league, a.season))
        opp = resolve(sorted(set(D['matches'].home) | set(D['matches'].away)), [a.freeze_opponent])[0]
        home, away = (opp, HOME['team']) if a.venue == 'home' else (HOME['team'], opp)
        lab = a.label or ''
        comp = {'UCL': 'UEFA Champions League', 'UEL': 'UEFA Europa League', 'UECL': 'UEFA Conference League'}
        m = dict(date=a.date, week=int(''.join(c for c in lab.split()[-1] if c.isdigit()) or 0) if lab else 0,
                 home=home, away=away, label=lab or None, competition=comp.get(lab.split()[0]) if lab else None)
        return freeze(a.league, HOME['team'], opp, m, a.season, D=D) and 0
    if a.freeze_next_opponent:
        p, how = ensure_next_frozen(season=a.season, rerender=True)
        print(f'next opponent: {how}' + (f' ({p})' if p else '')); return 0
    if a.findings:
        if len(a.team) != 1: sys.exit('--findings needs exactly one --team')
        return findings(a.league, a.season, a.team[0])
    if not a.all and not a.team: sys.exit('give --team (repeatable) or --all')
    return build(a.league, a.season, ['*'] if a.all else a.team, a.out, a.publish)


if __name__ == '__main__':
    sys.exit(main())
