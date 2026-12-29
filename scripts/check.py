#!/usr/bin/env python3
"""Squadra check harness: one command that tells whether a change (or a weekly update) is safe to ship.

    python scripts/check.py                       # every group it can run here
    python scripts/check.py --only unit,site      # a subset of: unit, data, ratings, site
    python scripts/check.py --league serie-a      # data / ratings / site checks for some leagues only
    python scripts/check.py --save-baseline       # store today's ratings as the baseline for the next run
    python scripts/check.py --report out.md       # also write the results as Markdown (the weekly summary uses it)

Groups
    unit     tests/test_*.py (plain functions named test_*, no data needed; pytest runs them too)
    data     each league's current season: calendar, clubs and coaches present; every played match with event data
             on disk (or listed in no_event_data.json); the season store's scores equal the calendar's; one store
             row per club and match; no duplicate match ids
    ratings  season ratings in range (3-10), league mean of rankable players near 6.8, every club with 11+ rated
             players; players whose minutes did not change but whose rating moved more than 0.3 since the
             baseline (a code change that shifts ratings shows up here)
    site     static: index, league, club and player JSON parse and link up; JS parses (node --check); one cache
             tag per page. Browser (needs playwright + chromium): home, Team Analysis with every league and cup tab,
             one club per league with every tab, one player per role, report builder - no page errors, no failed
             requests, no overflowing names, and the regressions fixed in December (away scores shown from the
             club's side, no played match left in the next-opponent menu)
A group whose inputs are missing (no data/, no playwright) is SKIPPED with the reason, never failed.
Exit code 1 when anything failed.
"""
import argparse, datetime, glob, http.server, importlib.util, inspect, json, os, shutil, socketserver, subprocess
import sys, threading, time, traceback
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'scripts'))
from fmptool import leagues, paths  # noqa: E402

GROUPS = ['unit', 'data', 'ratings', 'site']
BASELINE = paths.OUTPUTS / 'checks' / 'ratings_baseline.csv'
TODAY = datetime.date.today().isoformat()


class Result:
    def __init__(self):
        self.rows = []                                   # (group, status, name, detail)

    def add(self, group, ok, name, detail=''):
        self.rows.append((group, 'PASS' if ok else 'FAIL', name, detail))
        if not ok:
            print(f'  FAIL {name}: {detail}', flush=True)

    def skip(self, group, name, why):
        self.rows.append((group, 'SKIP', name, why)); print(f'  SKIP {name}: {why}', flush=True)

    def failed(self):
        return [r for r in self.rows if r[1] == 'FAIL']

    def markdown(self):
        out = [f'# Checks - {TODAY}', '']
        for g in GROUPS:
            rows = [r for r in self.rows if r[0] == g]
            if not rows: continue
            n = {s: sum(r[1] == s for r in rows) for s in ('PASS', 'FAIL', 'SKIP')}
            out += [f'## {g}: {n["PASS"]} passed, {n["FAIL"]} failed, {n["SKIP"]} skipped', '']
            out += [f'- **{s}** {name}' + (f' - {d}' if d else '') for _, s, name, d in rows if s != 'PASS']
            out.append('')
        return '\n'.join(out)


# ------------------------------------------------------------------------------------------------ unit
def check_unit(R):
    files = sorted((ROOT / 'tests').glob('test_*.py'))
    if not files:
        return R.skip('unit', 'tests', 'no tests/test_*.py')
    for f in files:
        spec = importlib.util.spec_from_file_location(f.stem, f); mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception as ex:                          # noqa: BLE001
            R.add('unit', False, f.name, f'import failed: {ex}'); continue
        for name, fn in inspect.getmembers(mod, inspect.isfunction):
            if not name.startswith('test_') or fn.__module__ != mod.__name__: continue
            try:
                fn(); R.add('unit', True, f'{f.stem}.{name}')
            except _Skip as ex:
                R.skip('unit', f'{f.stem}.{name}', str(ex))
            except Exception as ex:                      # noqa: BLE001
                R.add('unit', False, f'{f.stem}.{name}', f'{type(ex).__name__}: {ex}')


class _Skip(Exception):
    pass


def skip(why):
    """Tests call check.skip('reason') (or pytest.skip) when an input is missing."""
    try:
        import pytest
        pytest.skip(why)
    except ImportError:
        raise _Skip(why)


# ------------------------------------------------------------------------------------------------ data
def _current(key):
    try:
        return Path(leagues.season_dir(key))
    except FileNotFoundError:
        return None


def check_data(R, keys):
    import pandas as pd
    if not Path(paths.DATA_ROOT).exists():
        return R.skip('data', 'event data', f'{paths.DATA_ROOT} not found')
    for key in keys + [x.key for x in leagues.EUROPE + leagues.YOUTH]:
        sd = _current(key)
        if sd is None:
            R.skip('data', key, 'no season folder'); continue
        folder_season, now = leagues.latest_season(key), leagues.expected_season()
        R.add('data', folder_season >= now, f'{key}: season being played is downloaded',
              f'newest folder is {folder_season}, {now} has started: download_events.py --ids FILE, once')
        youth = leagues.B_TEAMS.get(key)                 # (team id, name) of the B team we collect this league for
        need = ['_fixtures.csv', '_clubs.csv'] + (['_players.csv'] if youth else
                                                  [] if leagues.is_europe(key) else ['_coaches.csv'])
        miss = [n for n in need if not (sd / n).exists()]
        R.add('data', not miss, f'{key}: calendar files', f'missing {miss}' if miss else '')
        if miss: continue
        fx = pd.read_csv(sd / '_fixtures.csv')
        R.add('data', fx.match_id.is_unique, f'{key}: unique match ids', f'{fx.match_id.duplicated().sum()} duplicates')
        if youth:                                        # ages are the point: comparing a player with his age group
            tid, name = youth
            R.add('data', tid in set(fx.home_id), f'{key}: {name} is in the calendar', f'team id {tid} not found')
            pl = pd.read_csv(sd / '_players.csv')
            for who, d in (('all clubs', pl), (name, pl[pl.team_id == tid])):
                share = d.birth_date.notna().mean() if len(d) else 0
                R.add('data', share >= 0.9, f'{key}: birth dates, {who}', f'{share:.0%} of {len(d)} players')
        played = set(fx[fx.status == 'Played'].match_id)
        on_disk = {p.stem.rsplit('_', 1)[-1] for p in sd.glob('*.parquet')}
        ne = sd / 'no_event_data.json'
        no_ev = {x if isinstance(x, str) else x.get('id') for x in (json.loads(ne.read_text()) if ne.exists() else [])}
        missing = played - on_disk - no_ev
        R.add('data', not missing, f'{key}: event data for played matches',
              f'{len(missing)} played matches without events (download them, or they stay out)' if missing else '')
        if leagues.is_europe(key) or youth: continue
        st = paths.OUTPUTS / 'store' / key / sd.name.split('_')[1] / 'results.csv'
        if not st.exists():
            R.skip('data', f'{key}: store', 'no season store yet'); continue
        rs = pd.read_csv(st)
        home = rs[rs.ha == 'H'].merge(fx[['match_id', 'home_ft', 'away_ft']], on='match_id', how='left')
        bad = home[(home.gf != home.home_ft) | (home.ga != home.away_ft)]
        R.add('data', bad.empty, f'{key}: store scores match the calendar',
              f'{len(bad)} matches differ, e.g. {bad.iloc[0].team} v {bad.iloc[0].opp}' if len(bad) else '')
        dup = rs.duplicated(['team', 'match_id']).sum()
        R.add('data', dup == 0, f'{key}: one store row per club and match', f'{dup} duplicates')
        n_clubs = len(pd.read_csv(sd / '_clubs.csv'))
        n_store = rs.team.nunique()
        R.add('data', n_store == n_clubs, f'{key}: every club in the store', f'store {n_store}, clubs {n_clubs}')


# ------------------------------------------------------------------------------------------------ ratings
def check_ratings(R, keys, save=False):
    import pandas as pd
    frames = []
    for key in keys:
        f = sorted(glob.glob(str(paths.OUTPUTS / 'rating' / 'ratings' / key / '*' / 'season_ratings.csv')))
        if not f:
            R.skip('ratings', key, 'no season_ratings.csv'); continue
        s = pd.read_csv(f[-1]); s['league'] = key; frames.append(s)
        r = s.season_rating.dropna()
        R.add('ratings', r.between(3, 10).all(), f'{key}: ratings within 3-10',
              f'{(~r.between(3, 10)).sum()} outside' if not r.between(3, 10).all() else '')
        rk = s[s.rankable == True].season_rating                                               # noqa: E712
        R.add('ratings', len(rk) > 0 and abs(rk.mean() - 6.8) <= 0.35, f'{key}: rankable mean near 6.8',
              f'mean {rk.mean():.2f} over {len(rk)} players')
        rated = s[s.season_rating.notna()].assign(team=lambda d: d.team.str.split(' / ')).explode('team')
        per_club = rated.groupby('team').size()        # a player who moved counts for both clubs
        thin = per_club[per_club < 11]
        R.add('ratings', thin.empty, f'{key}: 11+ rated players per club',
              ', '.join(f'{t} {n}' for t, n in thin.items()))
    if not frames: return
    now = pd.concat(frames)[['league', 'player_id', 'player', 'team', 'minutes', 'season_rating']]
    if BASELINE.exists():
        base = pd.read_csv(BASELINE)
        m = now.merge(base, on=['league', 'player_id'], suffixes=('', '_base'))
        same = m[(m.minutes - m.minutes_base).abs() < 1]
        moved = same[(same.season_rating - same.season_rating_base).abs() > 0.3]
        R.add('ratings', moved.empty, 'ratings stable where minutes are unchanged',
              f'{len(moved)} players moved > 0.3, e.g. ' + ', '.join(
                  f'{x.player} {x.season_rating_base:.2f} -> {x.season_rating:.2f}' for x in moved.head(3).itertuples())
              if len(moved) else '')
    else:
        R.skip('ratings', 'baseline comparison', 'no baseline yet (run with --save-baseline)')
    if save:
        BASELINE.parent.mkdir(parents=True, exist_ok=True); now.to_csv(BASELINE, index=False)
        print(f'  baseline saved: {BASELINE}')


# ------------------------------------------------------------------------------------------------ site
MOP = paths.DOCS / 'mop'


def check_site_code(R):
    """Checks on the page code alone (run in CI, where there is no site data)."""
    if shutil.which('node'):
        errs = []
        for js in sorted(glob.glob(str(paths.DOCS / '**' / '*.js'), recursive=True)):
            p = subprocess.run(['node', '--check', js], capture_output=True, text=True)
            if p.returncode: errs.append(f'{Path(js).relative_to(paths.DOCS)}: {p.stderr.strip().splitlines()[-1]}')
        R.add('site', not errs, 'JavaScript parses', '; '.join(errs))
    else:
        R.skip('site', 'JavaScript parses', 'node not installed')
    import re
    mixed = []
    for html in sorted(glob.glob(str(paths.DOCS / '**' / '*.html'), recursive=True)):
        if '/data/' in html or '/reports/' in html: continue
        tags = set(re.findall(r'\?v=([0-9a-z]+)', Path(html).read_text(encoding='utf-8', errors='ignore')))
        if len(tags) > 1: mixed.append(f'{Path(html).relative_to(paths.DOCS)} {sorted(tags)}')
    R.add('site', not mixed, 'one cache tag per page', '; '.join(mixed))


def check_site_static(R, keys):
    idx_f = MOP / 'data' / 'index.json'
    if not idx_f.exists():
        return R.skip('site', 'site data', 'docs/mop/data/index.json missing (run build_site.py)')
    idx = json.loads(idx_f.read_text())
    R.add('site', bool(idx.get('leagues')), 'index lists the leagues')
    stale = [r['team'] for L in idx['leagues'] for r in L.get('reports', [])
             if r.get('kind') == 'frozen' and r.get('date', '9999') < TODAY]
    R.add('site', not stale, 'no played match in the next-opponent menu',
          f'{", ".join(stale)} already played: site data is older than the last match (run the weekly update)')
    for L in idx['leagues']:
        if L['key'] not in keys: continue
        base = MOP / 'data' / L['key'] / L['season']
        try:
            lg = json.loads((base / 'league.json').read_text())
        except Exception as ex:                          # noqa: BLE001
            R.add('site', False, f"{L['key']}: league.json", str(ex)); continue
        bad = []
        for k, t in lg['teams'].items():
            for suffix in ('.json', '.players.json'):
                f = base / 'clubs' / f"{t['slug']}{suffix}"
                try:
                    d = json.loads(f.read_text())
                    if suffix == '.json' and d.get('matches'):
                        m = d['matches'][0]           # club's view: 'gf-ga' with a result that agrees
                        gf, ga = map(int, m['score'].split('-'))
                        if (gf > ga) != (m['res'] == 'W') or (gf == ga) != (m['res'] == 'D'):
                            bad.append(f"{t['slug']}: score {m['score']} vs result {m['res']}")
                except FileNotFoundError:
                    bad.append(f'{f.name} missing')
                except Exception as ex:                  # noqa: BLE001
                    bad.append(f'{f.name}: {ex}')
        R.add('site', not bad, f"{L['key']}: club and player files", '; '.join(bad[:4]))


def _serve(folder):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = partial(Quiet, directory=str(folder))
    srv = socketserver.TCPServer(('127.0.0.1', 0), handler); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f'http://127.0.0.1:{srv.server_address[1]}/'


OVERFLOW_JS = """() => [...document.querySelectorAll('.crests b, .mc-card h3, .mc-card h4, .go b, td .mt')]
  .filter(e => e.offsetParent && e.scrollWidth > e.clientWidth + 2).map(e => e.textContent.trim().slice(0, 40))"""


def check_site_browser(R, keys):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return R.skip('site', 'browser checks', 'playwright not installed (pip install -e ".[dev]", then '
                                                '`playwright install chromium`)')
    idx_f = MOP / 'data' / 'index.json'
    if not idx_f.exists():
        return R.skip('site', 'browser checks', 'no site data')
    idx = json.loads(idx_f.read_text())
    srv, url = _serve(paths.DOCS)
    try:
        with sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception as ex:                      # noqa: BLE001
                return R.skip('site', 'browser checks', f'chromium not available: {str(ex).splitlines()[0]}')
            pg = b.new_page(viewport={'width': 1400, 'height': 1000})
            errs = []
            pg.on('pageerror', lambda e: errs.append(f'page error: {e}'))
            pg.on('response', lambda r: r.status >= 400 and not r.url.endswith('favicon.ico')
                  and errs.append(f'{r.status} {r.url.replace(url, "")}'))

            def visit(name, path, actions=()):
                errs.clear()
                try:
                    pg.goto(url + path); pg.wait_for_load_state('networkidle')
                    for a in actions: a()
                    over = pg.evaluate(OVERFLOW_JS)
                except Exception as ex:                  # noqa: BLE001
                    R.add('site', False, name, f'{type(ex).__name__}: {str(ex).splitlines()[0]}'); return
                R.add('site', not errs and not over, name,
                      '; '.join(errs[:3] + [f'overflowing: {", ".join(over[:3])}'] * bool(over)))

            def tabs(sel):
                return [lambda s=s: (pg.click(s), pg.wait_for_timeout(250)) for s in sel]

            visit('home page', 'index.html')
            keys_all = [L['key'] for L in idx['leagues']] + [c['key'] for c in idx.get('europe', [])]
            visit('Team Analysis, every league and cup tab', 'team-analysis.html',
                  tabs([f'#lg-tabs button[data-k="{k}"]' for k in keys_all]))
            club_tabs = tabs([f'.mc-tabs a[data-t="{t}"]' for t in ('ro', 'mt', 'me', 'tb', 'ov')])
            for L in idx['leagues']:
                if L['key'] not in keys: continue
                slug = idx['home']['slug'] if L['key'] == idx['home']['league'] else L['clubs'][0]['slug']
                visit(f"club page {L['key']}/{slug}", f"mop/club.html#{L['key']}/{L['season']}/{slug}", club_tabs)
            H = next(L for L in idx['leagues'] if L['key'] == idx['home']['league'])
            # one player per role from the home club
            pf = MOP / 'data' / H['key'] / H['season'] / 'clubs' / f"{idx['home']['slug']}.players.json"
            if pf.exists():
                seen = {}
                for nm, pl in json.loads(pf.read_text()).items():
                    seen.setdefault(pl.get('role'), pl.get('slug'))
                for role, ps in seen.items():
                    if ps:
                        visit(f'player page ({role})',
                              f"mop/player.html#{H['key']}/{H['season']}/{idx['home']['slug']}/{ps}",
                              tabs(['.mc-tabs a[data-t="se"]', '.mc-tabs a[data-t="ma"]']))
            fz = [r for r in H.get('reports', []) if r.get('kind') == 'frozen']
            if fz:
                rid = fz[0]['href'].split('r=')[-1]
                visit('report builder', f'mop/builder.html?r={rid}')
            b.close()
    finally:
        srv.shutdown()


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], allow_abbrev=False)
    ap.add_argument('--only', default=','.join(GROUPS), help=f'comma-separated: {",".join(GROUPS)}')
    ap.add_argument('--league', nargs='*', default=[x.key for x in leagues.LEAGUES])
    ap.add_argument('--save-baseline', action='store_true')
    ap.add_argument('--report', help='write the results as Markdown to this file')
    a = ap.parse_args()
    want = [g.strip() for g in a.only.split(',') if g.strip()]
    R = Result(); t0 = time.time()
    for g in want:
        print(f'[{g}]', flush=True)
        try:
            if g == 'unit': check_unit(R)
            elif g == 'data': check_data(R, a.league)
            elif g == 'ratings': check_ratings(R, a.league, a.save_baseline)
            elif g == 'site':
                check_site_code(R); check_site_static(R, a.league); check_site_browser(R, a.league)
            else: R.add(g, False, 'unknown group', f'use {GROUPS}')
        except Exception as ex:                          # noqa: BLE001 - a crashing group is a failure, not a stop
            R.add(g, False, 'group crashed', traceback.format_exc().strip().splitlines()[-1])
    md = R.markdown()
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True); Path(a.report).write_text(md, encoding='utf-8')
    n = {s: sum(r[1] == s for r in R.rows) for s in ('PASS', 'FAIL', 'SKIP')}
    print(f'\n{n["PASS"]} passed, {n["FAIL"]} failed, {n["SKIP"]} skipped in {time.time() - t0:.0f}s')
    sys.exit(1 if R.failed() else 0)


if __name__ == '__main__':
    main()
