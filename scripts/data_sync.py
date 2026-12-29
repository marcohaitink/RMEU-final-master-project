#!/usr/bin/env python3
"""Sync the private data (event data of the current season, season store, ratings, reports, logos, the built
website data with its headshot thumbnails) with the private GitHub repository `squadra-data`, so cloud sessions can run the pipeline.

    python scripts/data_sync.py push      # Mac: copy into the local clone, one snapshot commit, force-push
    python scripts/data_sync.py pull      # cloud / another machine: fetch the snapshot, copy it into place
    python scripts/data_sync.py status    # what the snapshot holds (MANIFEST.json) and its size

The data repository holds ONE commit (force-pushed every time), so its history never grows and nothing has to be
cleaned out of it later. It must stay private (principles/safety.md). Past seasons of raw events and action values
stay on the Mac only (they are needed for refitting models, about once a season).

Options: --repo URL (default $SQUADRA_DATA_REPO or github.com/marcohaitink/squadra-data), --clone DIR (default
$SQUADRA_DATA_DIR or ../squadra-data next to this repository), --dry-run.
Needs git (copies files in Python, no rsync).
"""
import argparse, datetime, fnmatch, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fmptool import leagues  # noqa: E402

REPO = os.environ.get('SQUADRA_DATA_REPO', 'https://github.com/marcohaitink/squadra-data.git')
CLONE = Path(os.environ.get('SQUADRA_DATA_DIR', ROOT.parent / 'squadra-data'))

# paths relative to the repository root; folders end with '/'
# headshot originals (assets/players, ~280 MB) stay on the Mac: the site's thumbnails (docs/mop/img) travel instead
FOLDERS = ['outputs/store/', 'outputs/store_archive/', 'outputs/reports/', 'outputs/updates/', 'outputs/checks/',
           'outputs/rating/', 'assets/logos/', 'docs/mop/data/', 'docs/mop/img/', 'docs/mop/logos/', 'docs/mop/reports/',
           'docs/reports/']
NEVER = ['__pycache__/', '.DS_Store', '*.pyc', '.ipynb_checkpoints/']


def current_season():
    seasons = sorted({s for lg in leagues.LEAGUES for s in leagues.seasons(lg.key)})
    return seasons[-1] if seasons else None


def event_folders(season):
    """Event-data folders of the current season (every league and cup), relative to the root."""
    out = []
    for lg in leagues.LEAGUES + leagues.EUROPE + leagues.CLUB_ONLY:
        try:
            out.append(Path(leagues.season_dir(lg.key, season)).relative_to(ROOT).as_posix() + '/')
        except (FileNotFoundError, ValueError):
            pass
    return out


def rating_excludes(season):
    """Past seasons of the two large rating tables stay on the Mac."""
    ex = []
    for big in ('actions', 'values'):
        for d in (ROOT / 'outputs' / 'rating' / big).glob('*/*'):
            if d.is_dir() and d.name != season:
                ex.append(f'/{big}/{d.parent.name}/{d.name}/')
    return ex


def sh(*cmd, cwd=None, check=True, dry=False):
    print('  $', ' '.join(map(str, cmd)))
    if dry: return ''
    return subprocess.run(list(map(str, cmd)), cwd=cwd, check=check, capture_output=True, text=True).stdout


def _excluded(rel, excludes):
    """rel: path inside the copied folder ('a/b.csv'). Patterns: '/x/y/' a folder from the top, 'name/' a folder
    anywhere, else a file-name glob."""
    parts = rel.split('/')
    for e in excludes:
        if e.startswith('/'):
            if ('/' + rel + '/').startswith(e) or ('/' + rel).startswith(e.rstrip('/') + '/'): return True
        elif e.endswith('/'):
            if e.rstrip('/') in parts[:-1]: return True
        elif fnmatch.fnmatch(parts[-1], e): return True
    return False


def mirror(src, dst, delete, excludes=(), dry=False):
    """Copy src into dst (new or changed files: size or mtime differ); with delete, remove files in dst that src
    does not have (or that are excluded)."""
    src, dst = Path(src), Path(dst); ex = NEVER + list(excludes)
    keep, n_copy, n_del = set(), 0, 0
    for f in src.rglob('*'):
        if not f.is_file(): continue
        rel = f.relative_to(src).as_posix()
        if _excluded(rel, ex): continue
        keep.add(rel); t = dst / rel
        st = f.stat()
        if t.exists() and t.stat().st_size == st.st_size and int(t.stat().st_mtime) == int(st.st_mtime): continue
        n_copy += 1
        if not dry:
            t.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, t)
    if delete and dst.exists():
        for t in list(dst.rglob('*')):
            if t.is_file() and t.relative_to(dst).as_posix() not in keep:
                n_del += 1
                if not dry: t.unlink()
    print(f'  {src.name or src}: {n_copy} copied' + (f', {n_del} removed' if delete else ''))


def ensure_clone(repo, clone, dry):
    if (clone / '.git').exists():
        return
    if dry:
        print(f'  would clone {repo} into {clone}'); return
    p = subprocess.run(['git', 'clone', '--depth', '1', '-b', 'main', repo, str(clone)], capture_output=True, text=True)
    if p.returncode and not (clone / '.git').exists():        # an empty repository has no main branch yet
        p = subprocess.run(['git', 'clone', repo, str(clone)], capture_output=True, text=True)
    if p.returncode:
        if 'empty repository' in (p.stderr + p.stdout) or (clone / '.git').exists():
            return
        sys.exit(f'Could not clone {repo}:\n{p.stderr}\nCreate it first (private!):  gh repo create '
                 f'marcohaitink/squadra-data --private   - or attach it to the cloud session.')


def manifest(season, folders, base=ROOT):
    m = dict(built=datetime.datetime.now().isoformat(timespec='seconds'), season=season, folders={})
    for f in folders:
        p = base / f
        if p.exists():
            files = [x for x in p.rglob('*') if x.is_file()]
            m['folders'][f] = dict(files=len(files), mb=round(sum(x.stat().st_size for x in files) / 1e6, 1))
    stores = sorted((ROOT / 'outputs' / 'store').glob(f'*/{season}/meta.json'))
    m['leagues'] = {s.parts[-3]: json.loads(s.read_text()).get('status') for s in stores}
    return m


def push(a):
    season = current_season()
    folders = FOLDERS + event_folders(season)
    ensure_clone(a.repo, a.clone, a.dry_run)
    total = 0
    for f in folders:
        src = ROOT / f
        if not src.exists(): continue
        ex = rating_excludes(season) if f == 'outputs/rating/' else []
        mirror(src, a.clone / f, delete=True, excludes=ex, dry=a.dry_run)
    # drop folders of earlier seasons that are no longer current
    for d in (a.clone / 'data' / 'scoresway_eventing_data').glob('*') if (a.clone / 'data').exists() else []:
        if d.is_dir() and f'data/scoresway_eventing_data/{d.name}/' not in folders and not a.dry_run:
            shutil.rmtree(d)
    m = manifest(season, folders, a.clone if not a.dry_run else ROOT)
    total = sum(v['mb'] for v in m['folders'].values())
    print(f'snapshot: {total:.0f} MB in {len(m["folders"])} folders, season {season}')
    if a.dry_run: return
    (a.clone / 'MANIFEST.json').write_text(json.dumps(m, indent=1), encoding='utf-8')
    (a.clone / 'README.md').write_text('# squadra-data (PRIVATE)\n\nOne snapshot of the private data of '
                                       'Squadra, written by `scripts/data_sync.py push`. Never make it public.\n')
    g = lambda *c: sh('git', *c, cwd=a.clone)
    g('checkout', '-q', '--orphan', 'snapshot-tmp')
    g('add', '-A')
    g('-c', 'user.name=squadra-sync', '-c', 'user.email=squadra-sync@users.noreply.github.com',
      'commit', '-q', '-m', f'Snapshot {m["built"][:10]} - season {season}')
    g('branch', '-M', 'main')
    g('push', '-q', '--force', 'origin', 'main')
    g('gc', '-q', '--prune=now')
    print('pushed: squadra-data main is now this snapshot')


def pull(a):
    if (a.clone / '.git').exists():
        sh('git', 'fetch', '-q', '--depth', '1', 'origin', 'main', cwd=a.clone, dry=a.dry_run)
        sh('git', 'reset', '-q', '--hard', 'origin/main', cwd=a.clone, dry=a.dry_run)
    else:
        ensure_clone(a.repo, a.clone, a.dry_run)
    mf = a.clone / 'MANIFEST.json'
    if not mf.exists():
        sys.exit('The data repository has no snapshot yet: run `python scripts/data_sync.py push` on the Mac.')
    m = json.loads(mf.read_text())
    for f in list(m['folders']):
        mirror(a.clone / f, ROOT / f, delete=False, dry=a.dry_run)   # never deletes local files (past seasons)
    print(f'pulled snapshot of {m["built"]} (season {m["season"]}): ' +
          ', '.join(f'{k} {v}' for k, v in m.get('leagues', {}).items()))


def status(a):
    mf = a.clone / 'MANIFEST.json'
    if not mf.exists():
        print(f'no snapshot in {a.clone}'); return
    m = json.loads(mf.read_text())
    print(f'snapshot {m["built"]}, season {m["season"]}, {sum(v["mb"] for v in m["folders"].values()):.0f} MB')
    for k, v in m['folders'].items(): print(f'  {k:60s} {v["files"]:6d} files {v["mb"]:8.1f} MB')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], allow_abbrev=False)
    ap.add_argument('action', choices=['push', 'pull', 'status'])
    ap.add_argument('--repo', default=REPO)
    ap.add_argument('--clone', type=Path, default=CLONE)
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    if not shutil.which('git'): sys.exit('git is needed')
    {'push': push, 'pull': pull, 'status': status}[a.action](a)


if __name__ == '__main__':
    main()
