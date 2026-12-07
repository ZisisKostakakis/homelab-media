#!/bin/bash
# Cron Job: private-tracker Hit and Run watchdog (hourly)
#
# Runs scripts/private_tracker_watch.py, which alerts via ntfy when a private
# torrent is removed or stopped before its seeding obligation, when qBittorrent
# is unreachable or not connectable, or when a tracker account reports Hit and
# Runs / low ratio. See that script's docstring for the exact rules, and
# docs/trackers/hellenic-hd-rules.md for why.
#
# Silent when everything is fine. Topic: PRIVATE_TRACKER_NTFY_TOPIC, falling back
# to MAINTENANCE_NTFY_TOPIC.
#
# Modes:
#   (default)        Check now and notify if needed.
#   --install        Self-register this job's hourly cron entry, then exit.
#                    Re-running is safe: keyed on CRON_TAG, never duplicates.
#   --dry-run        Print what would alert; send nothing.
#   --notify-always  Also send an all-clear ping (proves the ntfy path works).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"

# --- CONFIGURABLE (cron self-registration) ---
CRON_SCHEDULE="17 * * * *"       # Hourly, off the top of the hour
CRON_TIMEZONE="Europe/London"
LOG_FILE="/var/log/homelab/private-tracker-watch.log"
# ---------------------------------------------

CRON_TAG="# homelab:private-tracker-watch"

if [ "${1:-}" = "--install" ]; then
    mkdir -p "$(dirname "$LOG_FILE")"
    entry="${CRON_SCHEDULE} cd ${REPO_DIR} && bash scripts/cron-jobs/$(basename "$0") >> ${LOG_FILE} 2>&1 ${CRON_TAG}"

    existing=$(crontab -l 2>/dev/null || true)
    updated=$(printf '%s\n' "$existing" | grep -vF "$CRON_TAG" || true)
    if ! printf '%s\n' "$updated" | grep -q "^CRON_TZ="; then
        updated=$(printf 'CRON_TZ=%s\n%s\n' "$CRON_TIMEZONE" "$updated")
    fi
    printf '%s\n%s\n' "$updated" "$entry" | grep -v '^$' | crontab -

    echo "✓ Installed cron entry:"
    echo "  ${entry}"
    exit 0
fi

# Exit code 1 from the watcher means "alerts raised", not a crash: don't let it
# look like a failed job in the log.
python3 "${REPO_DIR}/scripts/private_tracker_watch.py" "$@" || rc=$?
rc=${rc:-0}
[ "$rc" -le 1 ] || exit "$rc"
exit 0
