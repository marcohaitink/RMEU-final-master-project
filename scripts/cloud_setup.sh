#!/usr/bin/env bash
# Set up a cloud session for Squadra: install the package, pull the private data into place, run the quick checks.
# Attach both repositories to the session first: marcohaitink/RMEU-final-master-project and marcohaitink/squadra-data.
#
#   bash scripts/cloud_setup.sh            # full setup
#   bash scripts/cloud_setup.sh --no-data  # code only (unit tests, page code)
set -euo pipefail
cd "$(dirname "$0")/.."
DATA=1; [ "${1:-}" = "--no-data" ] && DATA=0

echo "== python packages"
# cloud images usually have pandas, numpy, pytest and playwright already; package installs may be blocked by the
# account's network settings, so every step falls back instead of stopping (the scripts put the repo on sys.path)
pip_i() { python3 -m pip install -q "$@" 2>/dev/null || python3 -m pip install -q --break-system-packages "$@" 2>/dev/null; }
pip_i -e ".[dev]" || pip_i --no-deps --no-build-isolation -e . || echo "   (pip install not possible here: using the repo in place)"
python3 -c "import pandas, numpy" || { echo "pandas / numpy missing and cannot be installed: stop"; exit 1; }
python3 -m playwright install chromium >/dev/null 2>&1 || echo "   (chromium not installed: browser checks will be skipped)"

if [ "$DATA" = 1 ]; then
  echo "== private data"
  CLONE="${SQUADRA_DATA_DIR:-$(cd .. && pwd)/squadra-data}"
  export SQUADRA_DATA_DIR="$CLONE"
  python3 scripts/data_sync.py pull --clone "$CLONE"
fi

echo "== checks"
python3 scripts/check.py --only unit,data || true
echo "Ready. Full checks: python3 scripts/check.py"
