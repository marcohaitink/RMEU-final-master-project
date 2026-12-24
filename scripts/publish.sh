#!/usr/bin/env bash
# Publish Squadra: commit the code to `main`, then rebuild the `gh-pages` branch from docs/ and force-push it.
#
#   scripts/publish.sh "message"        code -> a new branch + pull request (CI and Claude review run on it;
#                                       merge it on GitHub); the website is left alone
#   scripts/publish.sh --site-only      only republish the website (after the weekly update, once Marco says OK)
#   scripts/publish.sh --dry-run        build the website commit but do not push it
#   scripts/publish.sh --no-checks ...  skip python scripts/check.py (not recommended)
#
# Nothing is pushed to main directly: main changes only through merged pull requests.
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
SITE_ONLY=0; CHECKS=1; DRY=0; MSG=""
for a in "$@"; do
  case "$a" in --site-only) SITE_ONLY=1 ;; --no-checks) CHECKS=0 ;; --dry-run) DRY=1; SITE_ONLY=1 ;; *) MSG="$a" ;; esac
done
MSG="${MSG:-Update $(date +%Y-%m-%d)}"
REMOTE="$(git remote get-url origin)"

python3 docs/build_blog.py            # published posts only: drafts are left out
if [ "$CHECKS" = 1 ]; then
  python3 scripts/check.py --report outputs/checks/latest.md || { echo "Not published: checks failed (outputs/checks/latest.md)."; exit 1; }
fi

# ---- 1. code -> a branch and a pull request (never straight to main)
if [ "$SITE_ONLY" = 0 ]; then
  git rm -r -q --cached --ignore-unmatch docs/reports docs/mop/data docs/mop/img docs/mop/logos docs/mop/reports
  git add -A
  python3 scripts/check_commit.py || { git reset -q; exit 1; }
  if git diff --cached --quiet; then
    echo "code: nothing to commit."
  else
    SLUG="$(echo "$MSG" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-' | cut -c1-40 | sed 's/-$//')"
    BRANCH="update/$(date +%Y%m%d)-${SLUG:-changes}"
    git commit -q -m "$MSG"                       # stays on the current branch; only the push goes to $BRANCH
    git push -q origin "HEAD:refs/heads/$BRANCH"
    if command -v gh >/dev/null; then
      # title and body are given: --fill needs a local branch called $BRANCH, and there is none
      gh pr create --base main --head "$BRANCH" --title "$MSG" --body "$(git log --format='- %s' origin/main..HEAD | sort -u)

Checked with \`python scripts/check.py\` before pushing." || echo "Pull request not created: open it on GitHub from $BRANCH."
    else
      echo "Open the pull request: https://github.com/$(git remote get-url origin | sed -E 's#.*github.com[:/]##; s#\.git$##')/pull/new/$BRANCH"
    fi
    echo "code: pushed to $BRANCH - merge the pull request on GitHub once CI and the review pass,"
    echo "      then: git pull --rebase origin main   (drops the local commit once it is merged)"
  fi
  echo "website: not touched - after merging, run  scripts/publish.sh --site-only"
  exit 0
fi

# ---- 2. website -> gh-pages (a fresh one-commit branch)
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
python3 scripts/stage_site.py docs "$TMP"      # copies the site, refuses data files and files over 25 MB
SIZE=$(du -sh "$TMP" | cut -f1); N=$(find "$TMP" -type f | wc -l | tr -d ' ')
STAMP=$(grep -o "dataThrough: '[^']*'" docs/assets/js/site.js | cut -d"'" -f2)
(
  cd "$TMP"
  git init -q -b gh-pages
  git add -A
  NAME="$(git -C "$ROOT" config user.name || true)"; MAIL="$(git -C "$ROOT" config user.email || true)"
  git -c user.name="${NAME:-Squadra}" -c user.email="${MAIL:-squadra@users.noreply.github.com}" \
    commit -q -m "Squadra website - data to ${STAMP:-?} - $(date +%Y-%m-%d)"
  if [ "$DRY" = 1 ]; then exit 0; fi
  git push -q --force "$REMOTE" gh-pages:gh-pages
)
if [ "$DRY" = 1 ]; then echo "gh-pages: dry run, nothing pushed ($N files, $SIZE)."; exit 0; fi
echo "gh-pages: pushed ($N files, $SIZE). The website updates in a minute or two."
