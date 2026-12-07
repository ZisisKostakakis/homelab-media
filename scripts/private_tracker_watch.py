#!/usr/bin/env python3
"""Watch private-tracker torrents and account health, alert via ntfy on Hit-and-Run risk.

Private trackers (HELLENIC-HD: docs/trackers/hellenic-hd-rules.md) issue a Hit and Run
when a torrent is removed after >10% downloaded without 3 days of seeding from 100%,
or when the client is offline for 5+ days before that. The stack's cleanup
automation (Cleanuparr, Radarr/Sonarr) is configured to keep private torrents for
14 days, and this watcher is the safety net that says so when something didn't.

Alerts (each sent at most once per RENOTIFY_HOURS while the condition lasts):
  * A private torrent vanished from qBittorrent:
      - mid-download past the 10% grace         -> high  (counts as HnR)
      - complete, seeded < 3 days               -> high  (counts as HnR)
      - complete, seeded 3 days .. MIN_SEED_DAYS -> default (rule met, target not)
  * A private torrent is stopped/errored for > STOPPED_ALERT_HOURS before it has
    seeded 3 days (Plex playback briefly pauses everything, hence the delay).
  * qBittorrent unreachable, or not `connected` (firewalled / disconnected),
    for > CONNECT_ALERT_HOURS.
  * Tracker account (UNIT3D API): hit_and_runs > 0, ratio below MIN_RATIO_ALERT,
    or API failing for > CONNECT_ALERT_HOURS (token revoked, site down).

Stdlib only, so cron can run it with the system python3.

Usage:
  python3 scripts/private_tracker_watch.py              # check and notify
  python3 scripts/private_tracker_watch.py --dry-run    # print alerts, send nothing, keep state
  python3 scripts/private_tracker_watch.py --notify-always  # also send an all-clear summary
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

REPO_DIR = Path(__file__).resolve().parent.parent
DAY = 86400
HOUR = 3600
# The tracker's edge returns 403 to urllib's default "Python-urllib/x.y" agent.
USER_AGENT = "private-tracker-watch/1.0"

STOPPED_STATES = {"stoppedUP", "pausedUP", "stoppedDL", "pausedDL", "error", "missingFiles"}


def env_get(key: str, default: str = "") -> str:
    """Real env wins, then .env (literal KEY=VALUE, never sourced), then default."""
    if os.environ.get(key):
        return os.environ[key]
    env_file = REPO_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith(f"{key}="):
                return line.split("=", 1)[1].strip().strip("'\"")
    return default


def load_config() -> dict:
    return {
        "qbit_url": env_get("QBITTORRENT_URL", "http://localhost:8080").rstrip("/"),
        "ntfy_url": env_get("NTFY_URL", "https://ntfy.sh").rstrip("/"),
        "ntfy_topic": env_get("PRIVATE_TRACKER_NTFY_TOPIC") or env_get("MAINTENANCE_NTFY_TOPIC"),
        "state_file": Path(
            env_get(
                "PRIVATE_TRACKER_WATCH_STATE",
                "/var/lib/homelab-media-configs/private-tracker-watch/state.json",
            )
        ),
        "min_seed_days": float(env_get("PRIVATE_MIN_SEED_DAYS", "14")),
        "hnr_seed_days": 3.0,
        "hnr_grace": 0.10,
        "stopped_alert_hours": float(env_get("PRIVATE_STOPPED_ALERT_HOURS", "6")),
        "connect_alert_hours": float(env_get("PRIVATE_CONNECT_ALERT_HOURS", "12")),
        "min_ratio_alert": float(env_get("PRIVATE_MIN_RATIO_ALERT", "1.0")),
        "renotify_hours": 24.0,
        # UNIT3D trackers with an account API. Add more here as they're joined.
        "trackers": [
            {
                "name": "HELLENIC-HD",
                "host": "hellenic-hd.cc",
                "api": "https://hellenic-hd.cc/api",
                "key": env_get("HELLENIC_HD_API_KEY"),
            }
        ],
    }


# --------------------------------------------------------------------------- I/O


def http_json(url: str, headers: dict | None = None, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def fetch_qbit(cfg: dict) -> tuple[list[dict] | None, dict | None]:
    try:
        torrents = http_json(f"{cfg['qbit_url']}/api/v2/torrents/info")
        transfer = http_json(f"{cfg['qbit_url']}/api/v2/transfer/info")
        return torrents, transfer
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f"qBittorrent unreachable: {e}")
        return None, None


def fetch_tracker_user(tracker: dict) -> dict | None:
    if not tracker["key"]:
        return None
    try:
        return http_json(
            f"{tracker['api']}/user",
            {"Authorization": f"Bearer {tracker['key']}", "Accept": "application/json"},
        )
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f"{tracker['name']} API failed: {e}")
        return {"_error": str(e)}


def notify(cfg: dict, title: str, priority: str, tags: str, message: str) -> None:
    if not cfg["ntfy_topic"]:
        return
    req = urllib.request.Request(
        f"{cfg['ntfy_url']}/{cfg['ntfy_topic']}",
        data=message.encode(),
        headers={"Title": title, "Priority": priority, "Tags": tags},
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=20).read()
    except (urllib.error.URLError, OSError) as e:
        print(f"ntfy failed: {e}")


# ------------------------------------------------------------------------- logic


def is_private(t: dict, hosts: set[str]) -> bool:
    if t.get("private"):
        return True
    return urlparse(t.get("tracker") or "").hostname in hosts


def _since(state: dict, key: str, active: bool, now: float) -> float | None:
    """Track when a condition started; returns its start time or None if inactive."""
    if not active:
        state.pop(key, None)
        return None
    state.setdefault(key, now)
    return state[key]


def _parse_ratio(raw) -> float | None:
    try:
        return float(str(raw).replace(",", ""))
    except ValueError:
        return None


def evaluate(
    prev: dict,
    torrents: list[dict] | None,
    transfer: dict | None,
    users: dict[str, dict | None],
    now: float,
    cfg: dict,
) -> tuple[dict, list[dict]]:
    """Pure: given the previous state and current observations, return (state, alerts).

    An alert is {key, title, priority, tags, message}. Dedupe happens in `due_alerts`.
    """
    state = {
        "tracked": dict(prev.get("tracked", {})),
        "since": dict(prev.get("since", {})),
        "alerted": dict(prev.get("alerted", {})),
    }
    since = state["since"]
    alerts: list[dict] = []
    min_seed = cfg["min_seed_days"]
    hnr_days = cfg["hnr_seed_days"]
    hosts = {t["host"] for t in cfg["trackers"]}

    # --- qBittorrent reachability / connectability --------------------------
    start = _since(since, "qbit_unreachable", torrents is None, now)
    if start is not None and now - start > cfg["connect_alert_hours"] * HOUR:
        alerts.append(
            {
                "key": "qbit_unreachable",
                "title": "Private trackers: qBittorrent unreachable",
                "priority": "high",
                "tags": "warning",
                "message": f"qBittorrent API has been unreachable for "
                f"{(now - start) / HOUR:.0f}h. Private torrents are not seeding; 5+ days "
                f"offline before {hnr_days:.0f} days of seeding = Hit and Run.",
            }
        )
    if torrents is None:
        return state, alerts

    status = (transfer or {}).get("connection_status", "unknown")
    start = _since(since, "not_connected", status != "connected", now)
    if start is not None and now - start > cfg["connect_alert_hours"] * HOUR:
        alerts.append(
            {
                "key": "not_connected",
                "title": f"Private trackers: qBittorrent {status}",
                "priority": "default",
                "tags": "warning",
                "message": f"qBittorrent has reported '{status}' for "
                f"{(now - start) / HOUR:.0f}h (not 'connected'). Peers can't reach us, so "
                "ratio builds slowly. Check gluetun port forwarding.",
            }
        )

    # --- per-torrent ---------------------------------------------------------
    current = {t["hash"]: t for t in torrents if is_private(t, hosts)}
    for h, rec in list(state["tracked"].items()):
        if h in current:
            continue
        del state["tracked"][h]
        size = rec.get("size") or 1
        seeded_days = rec.get("seeding_time", 0) / DAY
        name = rec.get("name", h)
        if rec.get("progress", 0) < 1:
            if rec.get("downloaded", 0) / size >= cfg["hnr_grace"]:
                alerts.append(
                    {
                        "key": f"removed:{h}",
                        "title": "Private torrent removed mid-download (HnR)",
                        "priority": "high",
                        "tags": "rotating_light",
                        "message": f"{name}\nRemoved at {rec.get('progress', 0):.0%} after "
                        f"downloading past the 10% grace. The tracker counts this as a "
                        f"Hit and Run unless it is re-added and seeded {hnr_days:.0f} days.",
                    }
                )
        elif seeded_days < hnr_days:
            alerts.append(
                {
                    "key": f"removed:{h}",
                    "title": "Private torrent removed before 3 days (HnR)",
                    "priority": "high",
                    "tags": "rotating_light",
                    "message": f"{name}\nRemoved after only {seeded_days:.1f} days of seeding. "
                    f"Re-add the .torrent and seed {hnr_days:.0f} days to clear the "
                    "Hit and Run.",
                }
            )
        elif seeded_days < min_seed:
            alerts.append(
                {
                    "key": f"removed:{h}",
                    "title": "Private torrent removed early",
                    "priority": "default",
                    "tags": "warning",
                    "message": f"{name}\nRemoved after {seeded_days:.1f} days of seeding. "
                    f"The tracker's 3-day rule is met, but the {min_seed:.0f}-day target "
                    "isn't. Check what removed it (Cleanuparr / Radarr / Sonarr).",
                }
            )

    for h, t in current.items():
        state["tracked"][h] = {
            "name": t.get("name"),
            "category": t.get("category"),
            "size": t.get("size") or t.get("total_size") or 0,
            "downloaded": t.get("downloaded", 0),
            "progress": t.get("progress", 0),
            "seeding_time": t.get("seeding_time", 0),
            "state": t.get("state"),
        }
        under_rule = t.get("seeding_time", 0) < hnr_days * DAY
        past_grace = t.get("progress", 0) >= cfg["hnr_grace"]
        stuck = t.get("state") in STOPPED_STATES and under_rule and past_grace
        start = _since(since, f"stopped:{h}", stuck, now)
        if start is not None and now - start > cfg["stopped_alert_hours"] * HOUR:
            alerts.append(
                {
                    "key": f"stopped:{h}",
                    "title": "Private torrent not seeding",
                    "priority": "high",
                    "tags": "warning",
                    "message": f"{t.get('name')}\nState '{t.get('state')}' for "
                    f"{(now - start) / HOUR:.0f}h at {t.get('progress', 0):.0%}, seeded "
                    f"{t.get('seeding_time', 0) / DAY:.1f} of {hnr_days:.0f} required days. "
                    "Start it again in qBittorrent.",
                }
            )
    # Forget stopped-timers for torrents no longer present
    for key in [k for k in since if k.startswith("stopped:") and k[8:] not in current]:
        del since[key]

    # --- tracker accounts ----------------------------------------------------
    for tr in cfg["trackers"]:
        user = users.get(tr["name"])
        if user is None:
            continue
        name = tr["name"]
        start = _since(since, f"api_error:{name}", "_error" in user, now)
        if start is not None:
            if now - start > cfg["connect_alert_hours"] * HOUR:
                alerts.append(
                    {
                        "key": f"api_error:{name}",
                        "title": f"{name}: API failing",
                        "priority": "default",
                        "tags": "warning",
                        "message": f"The {name} API has failed for {(now - start) / HOUR:.0f}h "
                        f"({user['_error']}). Token revoked, account disabled, or site down.",
                    }
                )
            continue
        hnr = int(user.get("hit_and_runs") or 0)
        if hnr > 0:
            alerts.append(
                {
                    "key": f"hnr:{name}:{hnr}",
                    "title": f"{name}: {hnr} Hit and Run warning(s)",
                    "priority": "urgent",
                    "tags": "rotating_light",
                    "message": f"{name} reports {hnr} active Hit and Run warning(s). "
                    "10 disables downloading. Seed the affected torrent(s) 3 days to clear.",
                }
            )
        ratio = _parse_ratio(user.get("ratio"))
        if ratio is not None and ratio < cfg["min_ratio_alert"]:
            alerts.append(
                {
                    "key": f"ratio:{name}",
                    "title": f"{name}: ratio {ratio:.2f}",
                    "priority": "high",
                    "tags": "chart_with_downwards_trend",
                    "message": f"{name} ratio is {ratio:.2f} (downloads stop below 0.4). "
                    f"Uploaded {user.get('uploaded')}, downloaded {user.get('downloaded')}. "
                    "Grab freeleech and keep seeding.",
                }
            )

    return state, alerts


def due_alerts(state: dict, alerts: list[dict], now: float, renotify_hours: float) -> list[dict]:
    """Drop alerts already sent within the renotify window; record the ones that go out.

    Keys no longer alerting are forgotten, so a condition that clears and returns
    alerts again immediately.
    """
    sent = state["alerted"]
    active = {a["key"] for a in alerts}
    for key in [k for k in sent if k not in active]:
        del sent[key]
    due = []
    for a in alerts:
        last = sent.get(a["key"])
        if last is None or now - last >= renotify_hours * HOUR:
            sent[a["key"]] = now
            due.append(a)
    return due


def load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return {}


def save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True))
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="print alerts; don't notify or save")
    ap.add_argument("--notify-always", action="store_true", help="send an all-clear summary too")
    args = ap.parse_args(argv)

    cfg = load_config()
    now = time.time()
    print(f"=== private tracker watch: {time.strftime('%Y-%m-%d %H:%M:%S %Z')} ===")

    torrents, transfer = fetch_qbit(cfg)
    users = {t["name"]: fetch_tracker_user(t) for t in cfg["trackers"]}
    prev = load_state(cfg["state_file"])
    state, alerts = evaluate(prev, torrents, transfer, users, now, cfg)
    due = due_alerts(state, alerts, now, cfg["renotify_hours"])

    n_private = len(state["tracked"])
    print(f"  private torrents: {n_private} | qBit: {(transfer or {}).get('connection_status')}")
    for name, u in users.items():
        if u and "_error" not in u:
            print(f"  {name}: ratio {u.get('ratio')} | HnR {u.get('hit_and_runs')} | "
                  f"seeding {u.get('seeding')} | buffer {u.get('buffer')}")
    for a in alerts:
        print(f"  ALERT [{a['priority']}] {a['title']}{'' if a in due else ' (already sent)'}")

    if args.dry_run:
        return 1 if alerts else 0

    for a in due:
        notify(cfg, a["title"], a["priority"], a["tags"], a["message"])
    if not alerts and args.notify_always:
        notify(cfg, "Private trackers: all clear", "low", "white_check_mark",
               f"{n_private} private torrent(s) tracked, no Hit and Run risk.")
    save_state(cfg["state_file"], state)
    return 1 if alerts else 0


if __name__ == "__main__":
    sys.exit(main())
