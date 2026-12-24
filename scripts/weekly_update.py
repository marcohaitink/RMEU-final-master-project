"""Weekly update of the Model of Play tool - run from the repository root once the new matches are downloaded.

Every week, in this order:

    1. download (separate, Mac only - Scoresway answers only there; skips a league that fails):
         python scripts/download_events.py ; python scoresway_app/scoresway_fixtures.py --all   (never --out)
    2. update everything (this script):
         python scripts/weekly_update.py
    3. read outputs/updates/changes_<season>_gwNN.md, then write or update the analyst notes:
         notes/inter-milan.md                         the live Inter report
         notes/opponents/<next opponent file>.md      the frozen next-opponent report (empty file made by step 2)
    4. after editing notes, rebuild the reports and the site only (no store rebuild):
         python scripts/weekly_update.py --steps reports,site --no-images
    5. publish: scripts/publish.sh

Steps (--steps, default all of them, always in this order):
    data     merge nested download copies into each league's season folder; count new matches per league
    store    rebuild the season store of every league (fmptool.gamemodel.store) and archive it per round:
             outputs/store_archive/<league>/<season>/gwNN/ (a re-run in the same round overwrites that round)
    ratings  player ratings for the current season (fmptool.rating): action tables, VAEP values, shots faced,
             player-match tables, then match / season ratings of all leagues (scripts/rating_*.py, each skips what
             is unchanged). Models and calibration stay fixed; refit by hand (scripts/rating_ratings.py --refit,
             scripts/rating_train/) at most once a season.
    reports  Inter's live report (outputs/reports/..., copied to docs/reports/model-of-play.html and archived as
             outputs/report-archive/inter-milan_<season>_gwNN.html); freeze the next opponent if that match has
             no frozen report yet, otherwise re-render it with its match notes; move frozen reports of played
             matches to frozen/<league>/<season>/archive/
    notes    outputs/updates/changes_<season>_gwNN.md: new matches per league, what moved for Inter since the
             previous archived round, analyst notes to re-check, the next opponent
    site     docs/mop data for every league (scripts/build_site.py)
Options: --league (store / site only these leagues), --no-images (site: skip new headshot thumbnails).
Stale analyst notes are reported, never block the update.
"""
import argparse, datetime, glob, json, os, shutil, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / 'scripts'))

import pandas as pd                                                                       # noqa: E402
from fmptool import leagues, paths                                                       # noqa: E402
from fmptool.gamemodel import core as gc, store, notes as gn, update as gu               # noqa: E402
import build_reports as br                                                                # noqa: E402
import build_site as bs                                                                   # noqa: E402

STEPS = ['data', 'store', 'ratings', 'reports', 'notes', 'site']
HOME = br.HOME
ARCHIVE = paths.OUTPUTS / 'store_archive'
BANDS = ['very low', 'low', 'middle', 'high', 'very high']
band = lambda p: BANDS[min(4, int(p // 20))]


def _meta(league, season=None):
    try:
        return json.loads((store.folder(league, season) / 'meta.json').read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None


def step_data(keys):
    """Merge nested downloads; {league: number of match files}."""
    out = {}
    for k in keys:
        try:
            sd = leagues.season_dir(k)
        except FileNotFoundError:
            print(f'[{k}] no season folder - skipped'); continue
        new = gu.sync_nested(str(sd))
        out[k] = len(glob.glob(os.path.join(str(sd), '*.parquet')))
        if new: print(f'[{k}] {len(new)} match files merged from a nested download')
    return out


def archive_store(league):
    m = _meta(league)
    dst = ARCHIVE / league / m['season'] / f'gw{m["round"]:02d}'
    if dst.exists(): shutil.rmtree(dst)
    shutil.copytree(store.folder(league, m['season']), dst)
    return dst


def previous_archive(league, season, rnd):
    """Archived store folder of the latest round before `rnd` (None for the first archived round)."""
    d = ARCHIVE / league / season
    prev = sorted(p for p in d.glob('gw*') if int(p.name[2:]) < rnd) if d.exists() else []
    return prev[-1] if prev else None


def step_store(keys, home_D=None):
    """Rebuild and archive the store of every league; keeps the home league's D for the reports step."""
    out = {}
    for k in keys:
        before = _meta(k); t0 = time.time()
        try:
            D = gc.build_all(leagues.season_dir(k))
            store.build(k, D=D, verbose=False)
        except Exception as ex:                                                 # noqa: BLE001 - log, go on
            print(f'[{k}] FAILED {type(ex).__name__}: {ex}'); continue
        now = _meta(k); a = archive_store(k)
        new = now['n_matches'] - (before['n_matches'] if before and before['season'] == now['season'] else 0)
        out[k] = dict(before=before and before['n_matches'], now=now['n_matches'], new=new, status=now['status'])
        print(f'[{k}] {leagues.get(k).name}: {new:+d} matches ({now["n_matches"]} played), data to {now["status"]} '
              f'- {time.time() - t0:.0f}s, archived {a.relative_to(paths.ROOT)}', flush=True)
        if k == HOME['league']: home_D = D
        else: del D
        store._clear_caches()
    return out, home_D


def step_ratings(keys):
    """Player ratings, current season of each league (outputs/rating/...); then ratings of all leagues together."""
    import subprocess
    import numpy as np
    import rating_actions as ra, rating_values as rv, rating_shots as rs, rating_player_matches as rp
    models = {k: dict(np.load(rv.MOD / f'vaep_{k}.npz', allow_pickle=True)) for k in ['scores', 'concedes']}
    priors = json.loads((rv.MOD / 'priors.json').read_text())
    for k in keys:
        s = leagues.seasons(k)[-1]
        steps = [ra.run_one(k, s) or 'actions up to date', rv.run_one(k, s, models, priors), rs.run_one(k, s),
                 rp.run_one(k, s)]
        print(f'  ratings {k} {s}: ' + ' | '.join(str(x)[:48] for x in steps), flush=True)
    subprocess.run([sys.executable, str(ROOT / 'scripts' / 'rating_ratings.py')], check=True)


def step_reports(D=None):
    """Inter's live report (published + archived per round) and the frozen next opponent."""
    br.setup(); lg = HOME['league']
    D = D or gc.build_all(leagues.season_dir(lg))
    br.build(lg, None, [HOME['team']], publish=True, D=D)
    m = _meta(lg); slug = br.gr._slug(HOME['name'])
    live = br.OUT / lg / m['season'] / f'{slug}.html'
    if live.exists():
        paths.REPORT_ARCHIVE.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(live, paths.REPORT_ARCHIVE / f'{slug}_{m["season"]}_gw{m["round"]:02d}.html')
    moved = br.archive_played()          # any league folder: European opponents are frozen in their own league
    if moved: print(f'frozen reports of played matches archived: {", ".join(moved)}')
    p, how = br.ensure_next_frozen(D=D, rerender=True)
    print(f'next opponent report: {how}' + (f' ({Path(p).relative_to(paths.ROOT)})' if p else ''))
    return dict(next=str(p) if p else None, how=how, moved=moved)


# ------------------------------------------------------------------------------------------------ change notes
def _load_arch(d):
    rd = lambda n, **kw: pd.read_csv(d / n, **kw)
    return dict(meta=json.loads((d / 'meta.json').read_text(encoding='utf-8')),
                dims=json.loads((d / 'dimensions.json').read_text(encoding='utf-8')),
                scores=rd('dim_scores.csv', index_col=0), metrics=rd('metrics.csv', index_col=0),
                table=rd('table.csv', index_col=0), roster=json.loads((d / 'roster.json').read_text(encoding='utf-8')))


def _inter_section(now, prev, team):
    L = []; T = now['table']; t = T.loc[team]
    L.append(f'- Table: {int(t["rank"])} of {len(T)}, {int(t.pts)} pts from {int(t.mp)} matches ({t.form})'
             + (f' - was {int(prev["table"].at[team, "rank"])}, {int(prev["table"].at[team, "pts"])} pts'
                if prev is not None and team in prev['table'].index else ''))
    rows = []
    for d in now['dims']:
        p1 = float(now['scores'].at[team, f'{d["name"]}_pct'])
        p0 = float(prev['scores'].at[team, f'{d["name"]}_pct']) if prev is not None else None
        mark = ''
        if p0 is not None and (band(p0) != band(p1) or abs(p1 - p0) >= 10): mark = ' **<-**'
        rows.append(f'| {d["name"]}{" (provisional)" if d["provisional"] else ""} | {p1:.0f} ({band(p1)}) | '
                    + (f'{p0:.0f} ({band(p0)}) | {p1 - p0:+.0f}{mark} |' if p0 is not None else '- | - |'))
    L += ['', '| Dimension | Now (pct) | Previous round | Change |', '|---|---|---|---|'] + rows
    if prev is not None:
        lab = {m['metric']: m['label'] for d in now['dims'] for m in d['metrics']}
        A1, A0 = now['metrics'], prev['metrics']
        r1 = A1.rank(ascending=False, method='min').loc[team]; r0 = A0.rank(ascending=False, method='min').loc[team]
        mv = (r0 - r1).dropna(); mv = mv[mv.abs() >= 4].sort_values(key=abs, ascending=False).head(12)
        if len(mv):
            L += ['', f'Biggest rank moves (1 = highest value, of {len(A1)}):']
            L += [f'- {lab[k] + " (`" + k + "`)" if k in lab else "`" + k + "`"}: {int(r0[k])} -> {int(r1[k])}' for k in mv.index]
        x1 = {p['role']: p['player'] for p in now['roster'][team]['xi']}
        x0 = {p['role']: p['player'] for p in prev['roster'][team]['xi']}
        ch = [f'{r}: {x0.get(r, "-")} -> {p}' for r, p in x1.items() if x0.get(r) != p]
        L += ['', 'Most used XI: ' + ('; '.join(ch) if ch else 'unchanged')]
    return L


def _notes_section(slug, metrics, team, rnd, extra=None):
    N = gn.check(gn.load(slug, extra), metrics, team); L = []
    for part, n in N.items():
        if n.stale: L += [f'- **{part}**: facts no longer holding: ' + '; '.join(n.stale)]
        if n.text and n.gw and n.gw < rnd - 1: L += [f'- **{part}**: written at GW{n.gw}, now GW{rnd} - re-read']
        if n.text and n.facts and not n.stale and not (n.gw and n.gw < rnd - 1):
            L += [f'- {part}: OK ({len(n.facts)} facts hold)']
    empty = [p for p, n in N.items() if not n.text]
    if empty: L += [f'- empty: {", ".join(empty)}']
    return L or ['- no notes yet']


def step_notes(counts, rep):
    lg = HOME['league']; m = _meta(lg); team = HOME['team']; rnd = m['round']
    now = _load_arch(store.folder(lg)); pa = previous_archive(lg, m['season'], rnd)
    prev = _load_arch(pa) if pa else None
    L = [f'# Weekly update - {datetime.date.today().isoformat()} - {leagues.get(lg).name} {m["season_label"]}, '
         f'data to {m["status"]}', '', '## New matches', '', '| League | New | Played | Data to |', '|---|---|---|---|']
    for k, c in counts.items():
        L.append(f'| {leagues.get(k).name} | {c["new"]:+d} | {c["now"]} | {c["status"]} |')
    L += ['', f'## {HOME["name"]} (compared with GW{pa.name[2:]})' if pa else f'## {HOME["name"]} (first archived round)',
          ''] + _inter_section(now, prev, team)
    L += ['', f'## Analyst notes - notes/{br.gr._slug(HOME["name"])}.md', '']
    L += _notes_section(br.gr._slug(HOME['name']), now['metrics'], team, rnd)
    if rep and rep.get('next'):
        man = json.loads(Path(rep['next']).read_text(encoding='utf-8')); opp = man['team']
        mt = man['match']; T = now['table']
        style = ', '.join(f'{d["name"].lower()} {band(float(now["scores"].at[opp, d["name"] + "_pct"]))}'
                          for d in now['dims'])
        ro = now['roster'][opp]
        L += ['', f'## Next opponent - {man["name"]}', '',
              f'- {gc.display_name(mt["home"])} vs {gc.display_name(mt["away"])}, GW{mt["week"]}, {mt["date"]}',
              f'- Table: {int(T.at[opp, "rank"])} of {len(T)}, {int(T.at[opp, "pts"])} pts, form {T.at[opp, "form"]}',
              f'- Most used formation {ro["formation"]} ({ro["starts"]} of {ro["n"]} starts)',
              f'- Style (league percentile bands): {style}',
              f'- Frozen report ({rep["how"]}): {Path(rep["next"]).with_suffix(".html").relative_to(paths.ROOT)}'
              f' - data to {man["status"]}',
              f'- Match notes to write: {man["notes"]}', '']
        L += _notes_section(br.gr._slug(man['name']), now['metrics'], opp, rnd, paths.ROOT / man['notes'])
    paths.UPDATES_DIR.mkdir(parents=True, exist_ok=True)
    out = paths.UPDATES_DIR / f'changes_{m["season"]}_gw{rnd:02d}.md'
    out.write_text('\n'.join(L) + '\n', encoding='utf-8')
    print(f'change notes: {out.relative_to(paths.ROOT)}')
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], allow_abbrev=False)
    ap.add_argument('--steps', default=','.join(STEPS), help=f'comma-separated, from {",".join(STEPS)}')
    ap.add_argument('--league', nargs='*', default=[x.key for x in leagues.LEAGUES])
    ap.add_argument('--no-images', action='store_true')
    a = ap.parse_args()
    steps = [s.strip() for s in a.steps.split(',') if s.strip()]
    bad = [s for s in steps if s not in STEPS]
    if bad: sys.exit(f'unknown step(s) {bad}; choose from {STEPS}')
    t0 = time.time(); br.setup(); D = None; rep = None
    counts = {k: dict(new=0, now=(_meta(k) or {}).get('n_matches', 0), status=(_meta(k) or {}).get('status', '-'))
              for k in a.league}
    if 'data' in steps: step_data(a.league)
    if 'store' in steps: counts, D = step_store(a.league)
    if 'ratings' in steps: step_ratings(a.league)
    if 'reports' in steps: rep = step_reports(D)
    if 'notes' in steps:
        if rep is None:                                       # reports step skipped: use the current frozen report
            fz = sorted(br.FROZEN.glob(f'{HOME["league"]}/*/*.json'),
                        key=lambda f: json.loads(f.read_text(encoding='utf-8'))['match']['date'])
            rep = dict(next=str(fz[0]), how='kept') if fz else None
        step_notes(counts, rep)
    if 'site' in steps: bs.build(a.league, images=not a.no_images)
    print(f'\ndone in {time.time() - t0:.0f}s. Next: read the change notes, update the analyst notes, then '
          f'`python scripts/weekly_update.py --steps reports,site --no-images` and `scripts/publish.sh`.')


if __name__ == '__main__':
    main()
