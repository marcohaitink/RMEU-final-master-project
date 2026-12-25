#!/usr/bin/env python3
"""Copy the website (docs/) into an empty folder, ready to become the gh-pages commit. Used by scripts/publish.sh
instead of rsync, which cloud sessions do not have.

    python3 scripts/stage_site.py docs /tmp/site

The footer's dates (SITE.updated, SITE.dataThrough in assets/js/site.js) are filled in from mop/data/index.json, in the
copy only: the site data travels to cloud sessions, a stamped site.js would not.

Left out: blog drafts, Python files, README files, caches. Exits 1, naming the files, when something that must not
go online is in the copy (data files, notebooks, files over 25 MB).
"""
import argparse
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

SKIP_NAMES = {'__pycache__', 'README.md', '.DS_Store'}
SKIP_DIRS = {'blog/drafts'}                                       # relative to the website folder
NEVER_ONLINE = {'.parquet', '.pkl', '.pickle', '.csv', '.ipynb'}
MAX_MB = 25


def stamp(site):
    """Write the date of the site data, and the home league's matchweek, into the copied assets/js/site.js."""
    js, index = site / 'assets' / 'js' / 'site.js', site / 'mop' / 'data' / 'index.json'
    if not (js.exists() and index.exists()):
        return
    idx = json.loads(index.read_text(encoding='utf-8'))
    d = datetime.datetime.fromisoformat(idx['built'])
    week = next(x['week'] for x in idx['leagues'] if x['key'] == idx['home']['league'])
    s = js.read_text(encoding='utf-8')
    for key, value in (('updated', f'{d.day} {d:%b %Y}'), ('dataThrough', f'Matchweek {week}')):
        s, n = re.subn(rf"\b{key}: '[^']*'", f"{key}: '{value}'", s)
        if n != 1:
            raise SystemExit(f'site.js: expected one "{key}: ..." line, found {n}')
    js.write_text(s, encoding='utf-8')


def stage(src, dst):
    """Copy src into dst (created if missing); returns the problems found in the copy."""
    src, dst = Path(src), Path(dst)

    def ignore(folder, names):
        rel = Path(folder).relative_to(src)
        return [n for n in names if n in SKIP_NAMES or n.endswith('.py') or (rel / n).as_posix() in SKIP_DIRS]

    shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)
    (dst / '.nojekyll').touch()                                   # serve files as they are (no Jekyll processing)
    stamp(dst)
    problems = []
    for f in sorted(p for p in dst.rglob('*') if p.is_file()):
        if f.suffix.lower() in NEVER_ONLINE:
            problems.append(f'{f.relative_to(dst)}: data file or notebook')
        elif f.stat().st_size > MAX_MB * 1e6:
            problems.append(f'{f.relative_to(dst)}: larger than {MAX_MB} MB')
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], allow_abbrev=False)
    ap.add_argument('src')
    ap.add_argument('dst')
    a = ap.parse_args()
    problems = stage(a.src, a.dst)
    if problems:
        print('Not published - these must not go online:')
        print('\n'.join(f'  - {p}' for p in problems))
        sys.exit(1)


if __name__ == '__main__':
    main()
