#!/bin/bash
# Stack Management Helper Script
# Manage individual stacks (services, torrent, plex) separately

set -e

STACK=$1
ACTION=$2
SERVICE=$3

# Optional: set NO_COLOR=1 or pass --no-color to suppress colored output
NO_COLOR="${NO_COLOR:-0}"
if [ "${1:-}" = "--no-color" ]; then
    NO_COLOR=1
    shift
    STACK=$1
    ACTION=$2
    SERVICE=$3
fi

log_info()  { [ "$NO_COLOR" = "1" ] && echo "[INFO]  $*" || echo -e "\033[0;32m[INFO]\033[0m  $*"; }
log_warn()  { [ "$NO_COLOR" = "1" ] && echo "[WARN]  $*" || echo -e "\033[1;33m[WARN]\033[0m  $*"; }
log_error() { [ "$NO_COLOR" = "1" ] && echo "[ERROR] $*" || echo -e "\033[0;31m[ERROR]\033[0m $*"; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Pre-flight: verify docker daemon is reachable before attempting any operation
preflight_checks() {
    if ! docker info > /dev/null 2>&1; then
        log_error "Docker daemon is not running or not accessible"
        echo "  Start Docker: sudo systemctl start docker"
        exit 1
    fi

    local env_file="${SCRIPT_DIR}/.env"
    if [ ! -f "$env_file" ]; then
        log_warn ".env file not found at $env_file"
        echo "  Copy .env.example to .env and fill in your credentials"
    fi
}

show_usage() {
    echo "Usage: $0 <stack> <action> [service]"
    echo ""
    echo "Stacks:"
    echo "  services  - User-facing services (Seerr, Maintainerr, etc.)"
    echo "  torrent   - VPN and download automation (Gluetun, qBit, *arr, Lidarr)"
    echo "  plex      - Media server (Plex, SuggestArr)"
    echo "  music     - Music stack (Navidrome, AudioMuse)"
    echo "  books     - Books stack (CWA, Audiobookshelf, LazyLibrarian)"
    echo "  logging   - Centralized logs (Loki, Promtail, Grafana, Alertmanager)"
    echo "  all       - All stacks"
    echo ""
    echo "Actions:"
    echo "  start     - Start the stack/service"
    echo "  stop      - Stop the stack/service"
    echo "  restart   - Restart the stack/service (recreates containers, picks up .env changes)"
    echo "  down      - Stop and remove containers"
    echo "  pull      - Pull latest images"
    echo "  update    - Pull images and recreate containers"
    echo "  logs      - Show logs (last 50 lines)"
    echo "  status    - Show container status"
    echo "  health    - Show running homelab container health summary"
    echo "  summary   - Show expected/running/stopped counts (uses scripts/healthcheck.sh)"
    echo ""
    echo "Service (optional):"
    echo "  Specify a service name to manage individual services within a stack"
    echo "  If omitted, the entire stack will be managed"
    echo ""
    echo "Examples:"
    echo "  $0 services restart              # Restart entire services stack"
    echo "  $0 torrent logs qbittorrent      # View logs for just qBittorrent"
    echo "  $0 torrent restart sonarr        # Restart only Sonarr"
    echo "  $0 all update                    # Update all stacks"
}

# Run a docker compose command with one automatic retry on transient failure
run_with_retry() {
    if "$@"; then
        return 0
    fi
    log_warn "Command failed (attempt 1), retrying in 5s..."
    sleep 5
    if "$@"; then
        return 0
    fi
    log_error "Command failed after 2 attempts: $*"
    return 1
}

TORRENT_GLUETUN_DEPENDENTS="qbittorrent sonarr radarr prowlarr bazarr flaresolverr lidarr unpackerr recyclarr"

# For the torrent stack, restart gluetun first and wait for it to be healthy
# before recreating dependents, to avoid a race condition where dependents
# lose their network namespace and fail to come back up.
torrent_safe_recreate() {
    local compose_file=$1
    local project_name=$2
    local pull=$3  # "true" to pull images first

    if [ "$pull" = "true" ]; then
        echo "Building local images..."
        docker compose -p "$project_name" -f "$compose_file" build
        echo "Pulling latest images..."
        # A single unpullable image (deleted tag, registry hiccup) must not abort
        # the whole update: containers would never be recreated. Warn and carry on
        # with whatever images are already present locally.
        if ! run_with_retry docker compose -p "$project_name" -f "$compose_file" pull --ignore-buildable; then
            log_warn "Some images could not be pulled; continuing with local images."
        fi
    fi

    echo "Recreating gluetun..."
    docker compose -p "$project_name" -f "$compose_file" up -d --force-recreate gluetun

    echo "Waiting for gluetun to be healthy..."
    local elapsed=0
    local timeout=120
    while [ $elapsed -lt $timeout ]; do
        local health
        health=$(docker inspect gluetun --format '{{.State.Health.Status}}' 2>/dev/null || echo "unknown")
        if [ "$health" = "healthy" ]; then
            echo "Gluetun is healthy. Recreating dependents..."
            # Naming a service in `up` force-enables its profile, so drop profile-gated
            # (opt-in) dependents unless their container already exists.
            local deps="" active d
            active=" $(docker compose -p "$project_name" -f "$compose_file" config --services | tr '\n' ' ') "
            for d in $TORRENT_GLUETUN_DEPENDENTS; do
                case "$active" in *" $d "*) deps="$deps $d"; continue ;; esac
                [ -n "$(docker ps -aq --filter "name=^${d}\$")" ] && deps="$deps $d"
            done
            # Remove stale containers (including hash-named ones) for each dependent service
            for svc in $deps; do
                docker ps -a --format "{{.ID}}" --filter "label=com.docker.compose.project=$project_name" --filter "label=com.docker.compose.service=$svc" | xargs -r docker rm -f 2>/dev/null || true
            done
            docker compose -p "$project_name" -f "$compose_file" up -d $deps
            # Services outside gluetun's namespace (e.g. cleanuparr) are not in
            # the dependents list; without this they were never recreated and
            # silently stayed on their original image forever.
            local others="" s
            for s in $(docker compose -p "$project_name" -f "$compose_file" config --services); do
                case " gluetun $TORRENT_GLUETUN_DEPENDENTS " in
                    *" $s "*) ;;
                    *) others="$others $s" ;;
                esac
            done
            if [ -n "$others" ]; then
                echo "Recreating non-VPN services: $(echo $others)"
                docker compose -p "$project_name" -f "$compose_file" up -d --force-recreate $others
            fi
            return 0
        fi
        sleep 5
        elapsed=$((elapsed + 5))
    done

    echo "Error: gluetun did not become healthy within ${timeout}s"
    return 1
}

manage_stack() {
    local stack=$1
    local action=$2
    local service=$3
    local compose_file="${SCRIPT_DIR}/docker-compose-${stack}.yml"
    local project_name="homelab-${stack}"

    if [ ! -f "$compose_file" ]; then
        echo "Error: $compose_file not found"
        return 1
    fi

    if [ -n "$service" ]; then
        echo "=== Managing $service in $project_name ==="
    else
        echo "=== Managing $project_name ==="
    fi

    # Whole-stack start/restart/update with every service profile-gated (opt-in):
    # compose errors with "no service selected", so skip cleanly instead.
    case $action in start|restart|update)
        if [ -z "$service" ] && [ -z "$(docker compose -p "$project_name" -f "$compose_file" config --services)" ]; then
            echo "No active services in $project_name (all opt-in via profiles); skipping."
            return 0
        fi ;;
    esac

    case $action in
        start)
            run_with_retry docker compose -p "$project_name" -f "$compose_file" up -d $service
            ;;
        stop)
            docker compose -p "$project_name" -f "$compose_file" stop $service
            ;;
        restart)
            if [ "$stack" = "torrent" ] && [ -z "$service" ]; then
                torrent_safe_recreate "$compose_file" "$project_name" "false"
            else
                run_with_retry docker compose -p "$project_name" -f "$compose_file" up -d --force-recreate $service
            fi
            ;;
        down)
            if [ -n "$service" ]; then
                docker compose -p "$project_name" -f "$compose_file" rm -s -f $service
            else
                docker compose -p "$project_name" -f "$compose_file" down
            fi
            ;;
        pull)
            run_with_retry docker compose -p "$project_name" -f "$compose_file" pull $service
            ;;
        update)
            if [ "$stack" = "torrent" ] && [ -z "$service" ]; then
                torrent_safe_recreate "$compose_file" "$project_name" "true"
            else
                if ! run_with_retry docker compose -p "$project_name" -f "$compose_file" pull $service; then
                    log_warn "Some images could not be pulled; continuing with local images."
                fi
                run_with_retry docker compose -p "$project_name" -f "$compose_file" up -d --force-recreate $service
            fi
            ;;
        logs)
            if [ -n "$service" ]; then
                docker compose -p "$project_name" -f "$compose_file" logs --tail=50 $service
            else
                docker compose -p "$project_name" -f "$compose_file" logs --tail=50
            fi
            ;;
        status)
            docker compose -p "$project_name" -f "$compose_file" ps $service
            ;;
        health)
            echo "=== Container health for $project_name ==="
            # Filter by compose label: every service sets container_name:, so
            # names never carry the "<project>-" prefix.
            if [ -n "$(docker ps -q --filter "label=com.docker.compose.project=${project_name}")" ]; then
                docker ps --filter "label=com.docker.compose.project=${project_name}" --format "table {{.Names}}\t{{.Status}}"
            else
                echo "(no ${project_name} containers running)"
            fi
            ;;
        summary)
            # Per-stack expected/running/stopped counts. Reads the compose file's
            # top-level service keys (same parser as scripts/healthcheck.sh): honors
            # container_name: overrides and skips profiles:-gated (opt-in) services.
            local expected running stopped svc cname
            local services running_names
            services=$(awk '
                /^services:/ { in_services=1; next }
                in_services && /^[a-zA-Z]/ { in_services=0 }
                in_services && /^  [a-zA-Z0-9_-]+:/ {
                    if (cur_svc != "" && !cur_has_profile) print cur_svc "\t" (cur_cname != "" ? cur_cname : cur_svc)
                    cur_svc = $0; gsub(/^  |:.*$/, "", cur_svc)
                    cur_cname = ""; cur_has_profile = 0
                    next
                }
                in_services && cur_svc != "" && /^    container_name:/ {
                    cur_cname = $0; gsub(/^    container_name: */, "", cur_cname)
                    next
                }
                in_services && cur_svc != "" && /^    profiles:/ { cur_has_profile = 1; next }
                END { if (cur_svc != "" && !cur_has_profile) print cur_svc "\t" (cur_cname != "" ? cur_cname : cur_svc) }
            ' "$compose_file")
            running_names=$(docker ps --format '{{.Names}}' | sort -u)
            expected=0; running=0; stopped=0
            while IFS=$'\t' read -r svc cname; do
                [ -z "$svc" ] && continue
                expected=$((expected + 1))
                if echo "$running_names" | grep -qx "$cname"; then
                    running=$((running + 1))
                else
                    stopped=$((stopped + 1))
                fi
            done <<< "$services"
            printf '  %-20s expected=%d  running=%d  stopped=%d\n' "$project_name" "$expected" "$running" "$stopped"
            ;;
        *)
            echo "Error: Unknown action '$action'"
            show_usage
            return 1
            ;;
    esac
}

# Main logic
if [ -z "$STACK" ] || [ -z "$ACTION" ]; then
    show_usage
    exit 1
fi

preflight_checks

if [ "$STACK" = "all" ]; then
    if [ -n "$SERVICE" ]; then
        echo "Error: Cannot specify a service when using 'all' stacks"
        show_usage
        exit 1
    fi
    for s in services torrent plex music books logging; do
        manage_stack "$s" "$ACTION" "$SERVICE" || echo "Warning: $s stack returned an error"
        echo ""
    done
else
    case $STACK in
        services|torrent|plex|music|books|logging)
            manage_stack "$STACK" "$ACTION" "$SERVICE"
            ;;
        *)
            echo "Error: Unknown stack '$STACK'"
            show_usage
            exit 1
            ;;
    esac
fi
