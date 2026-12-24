#!/bin/zsh
# The Tuesday run on Marco's Mac (started by launchd, see scripts/launchd/): download the new matches, update
# everything, run the checks and push the private data, so the scheduled Claude session can summarise it and,
# after Marco's OK, publish the website. Safe to run by hand too:  zsh scripts/weekly_mac.sh
# Nothing here pushes code or the website. While it runs, `launchctl kickstart` does nothing: wait for "finished".
set -u
cd "$(dirname "$0")/.."
source .venv/bin/activate
mkdir -p outputs/updates outputs/checks
STAMP=$(date +%Y-%m-%d)
LOG="outputs/updates/weekly_${STAMP}.log"
exec > >(tee -a "$LOG") 2>&1

typeset -A RC
step() { echo "\n== $1 ($(date +%H:%M:%S))"; }

write_status() {
  python - "$STAMP" "$LOG" ${(kv)RC} <<'EOF'
import json, sys
stamp, log, *kv = sys.argv[1:]
rc = {kv[i]: int(kv[i + 1]) for i in range(0, len(kv), 2)}
json.dump(dict(date=stamp, log=log, steps=rc, ok=all(v == 0 for v in rc.values())),
          open('outputs/updates/weekly_status.json', 'w'), indent=1)
print('\nstatus:', rc)
EOF
}

step "download events";  python scripts/download_events.py;                RC[download]=$?
step "calendars";        python scoresway_app/scoresway_fixtures.py --all; RC[fixtures]=$?
step "weekly update";    python scripts/weekly_update.py;                  RC[update]=$?
step "checks";           python scripts/check.py --report outputs/checks/latest.md; RC[checks]=$?

# The status travels with the data, so it is written before the upload (one upload, about 8 minutes). The upload's own
# result is added afterwards, for this Mac: in the cloud, seeing today's status at all means the upload worked.
write_status
step "private data";     python scripts/data_sync.py push;                 RC[data]=$?
write_status
echo "finished ($(date +%H:%M:%S))"
