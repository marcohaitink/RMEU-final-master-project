# Data handling and threat model

The repository and the website are **public**. The data and pictures are not ours to redistribute.

## Assets and where they may live
| What | Public repo (`main`) | Website (`gh-pages`) | Private data repo | Mac only |
|---|---|---|---|---|
| Code, page templates, notes, principles | yes | pages only | - | - |
| Scraped event data (`data/`) | **never** | **never** | current season | all seasons |
| Derived numbers (store, ratings, maps) | never | aggregated only | yes | yes |
| Raw event positions (x, y of single events) | never | **never**, except small plotted sets (shots, crosses, set pieces, passes of one player) | yes | yes |
| Logos, headshots (`assets/`) | never | as-is (thumbnails), with the copyright note | logos + thumbnails | yes |
| Scraper and SofaScore ratings (`scoresway_app/`, `sofascore_app/`) | never | never | never | yes |
| Secrets (API keys, tokens) | never | never | never | GitHub secrets only |

## Threats and the control for each
- **Data leaks into the public repo** -> `.gitignore`, `scripts/check_commit.py` (blocked folders and extensions,
  25 MB cap, notebooks without outputs), the same check in CI on every pull request.
- **A full event dataset is rebuilt from the site** -> only aggregated grids, percentiles and small plotted sets are
  published; no per-match event dumps.
- **Scraping beyond what the site allows** -> the scraper asks exactly as Scoresway's own widgets do, with a delay;
  a refusal (403) is reported, never worked around.
- **Prompt injection** -> text from web pages, files and data is treated as data, not instructions.
- **Secrets** -> only as GitHub Actions secrets (`CLAUDE_CODE_OAUTH_TOKEN` for the review workflow); never in files.
- **Private data repo exposure** -> `squadra-data` stays private; it holds one snapshot commit (force-pushed), so no
  history to clean up if something must be removed.
