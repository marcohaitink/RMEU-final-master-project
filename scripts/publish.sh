#!/usr/bin/env bash
# Publish Squadra: commit the code to `main`, then rebuild the `gh-pages` branch from docs/ and force-push it.
#
#   scripts/publish.sh                  commit message defaults to "Update <date>"
#   scripts/publish.sh "message"
#   scripts/publish.sh --site-only      skip the main commit, only republish the website
#
# Run scripts/weekly_update.py first: it rebuilds the reports and the site data (docs/mop, docs/reports).
#
# main      code, notes and the site's page files; the generated data, pictures and reports are not tracked
#           (see .gitignore), so the history does not grow by ~20 MB every week.
# gh-pages  the whole website (docs/ as it is now), one commit, rebuilt and force-pushed on every publish.
#           GitHub Pages serves this branch: Settings -> Pages -> Source: Deploy from a branch -> gh-pages / (root).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
SITE_ONLY=0; MSG=""
for a in "$@"; do [ "$a" = "--site-only" ] && SITE_ONLY=1 || MSG="$a"; done
MSG="${MSG:-Update $(date +%Y-%m-%d)}"
REMOTE="$(git remote get-url origin)"

python3 docs/build_blog.py            # published posts only: drafts are left out

# ---- 1. code -> main
if [ "$SITE_ONLY" = 0 ]; then
  git rm -r -q --cached --ignore-unmatch docs/reports docs/mop/data docs/mop/img docs/mop/logos docs/mop/reports
  git add -A
  python3 scripts/check_commit.py || { git reset -q; exit 1; }
  if git diff --cached --quiet; then
    echo "main: nothing to commit."
  else
    git commit -q -m "$MSG"
    git push -q origin HEAD:main
    echo "main: pushed."
  fi
fi

# ---- 2. website -> gh-pages (a fresh one-commit branch)
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
rsync -a --exclude 'blog/drafts/' --exclude '*.py' --exclude '__pycache__/' --exclude 'README.md' --exclude '.DS_Store' \
  docs/ "$TMP/"
touch "$TMP/.nojekyll"                 # serve files as they are (no Jekyll processing)
bad=$(cd "$TMP" && find . -type f \( -name '*.parquet' -o -name '*.pkl' -o -name '*.pickle' -o -name '*.csv' -o -name '*.ipynb' \) | head -5)
big=$(cd "$TMP" && find . -type f -size +25M | head -5)
if [ -n "$bad$big" ]; then
  echo "Not published - these must not go online:"; echo "$bad"; echo "$big"; exit 1
fi
SIZE=$(du -sh "$TMP" | cut -f1); N=$(find "$TMP" -type f | wc -l | tr -d ' ')
STAMP=$(grep -o "dataThrough: '[^']*'" docs/assets/js/site.js | cut -d"'" -f2)
(
  cd "$TMP"
  git init -q -b gh-pages
  git add -A
  git -c user.name="$(git -C "$ROOT" config user.name)" -c user.email="$(git -C "$ROOT" config user.email)" \
    commit -q -m "Squadra website - data to ${STAMP:-?} - $(date +%Y-%m-%d)"
  git push -q --force "$REMOTE" gh-pages:gh-pages
)
echo "gh-pages: pushed ($N files, $SIZE). The website updates in a minute or two."
