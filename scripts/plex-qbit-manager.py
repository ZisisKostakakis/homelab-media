#!/usr/bin/env python3
"""
Tautulli notification script: throttle qBittorrent while remote Plex streams play.

Remote streams share the home upload link with seeding, so while any remote
stream is playing, qBittorrent's alternative speed limits are switched on
(set the caps in qBittorrent: Options > Speed > Alternative Rate Limits).
LAN streams don't touch the upload link and are ignored.

Stateless: every event asks Plex which sessions are playing right now, so a
missed or duplicated event can't leave torrents stuck throttled.

Usage (called by Tautulli on play/stop/pause/resume):
  plex-qbit-manager.py --action pause|resume [--session-key {session_key}]
--action is kept for the existing Tautulli wiring; --session-key lets a
stop/pause event ignore its own session if Plex still lists it as playing.
"""

import argparse
import configparser
import ipaddress
import logging
import os
import sys
import xml.etree.ElementTree as ET

import requests

QBITTORRENT_URL = os.getenv("QBITTORRENT_URL", "http://localhost:8080")
QBITTORRENT_USERNAME = os.getenv("QBITTORRENT_USERNAME", "admin")
QBITTORRENT_PASSWORD = os.getenv("QBITTORRENT_PASSWORD", "")
TAUTULLI_CONFIG = os.getenv("TAUTULLI_CONFIG", "/config/config.ini")
# Tailscale peers count as remote on purpose: they ride the same upload link.
LAN_CIDRS = [
    ipaddress.ip_network(c.strip())
    for c in os.getenv("LAN_CIDRS", "192.168.0.0/24,127.0.0.0/8").split(",")
]
LOG_FILE = os.getenv("PLEX_QBIT_LOG", "/config/logs/plex-qbit-manager.log")

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler(sys.stdout)],
    )


def is_lan(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False  # unknown address: assume remote, throttling is the safe side
    return any(ip in net for net in LAN_CIDRS)


def remote_playing(sessions_xml: str, ignore_key: str | None = None) -> int:
    """Count sessions that are playing/buffering from outside the LAN."""
    count = 0
    for item in ET.fromstring(sessions_xml):
        player = item.find("Player")
        if player is None or item.get("sessionKey") == ignore_key:
            continue
        if player.get("state") in ("playing", "buffering") and not is_lan(
            player.get("address", "")
        ):
            count += 1
    return count


def plex_sessions() -> str:
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(TAUTULLI_CONFIG)
    url = os.getenv("PLEX_URL") or cfg.get("PMS", "pms_url")
    token = os.getenv("PLEX_TOKEN") or cfg.get("PMS", "pms_token")
    r = requests.get(f"{url}/status/sessions", headers={"X-Plex-Token": token}, timeout=10)
    r.raise_for_status()
    return r.text


def qbit_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"Referer": QBITTORRENT_URL})
    resp = session.post(
        f"{QBITTORRENT_URL}/api/v2/auth/login",
        data={"username": QBITTORRENT_USERNAME, "password": QBITTORRENT_PASSWORD},
        timeout=10,
    )
    # qBittorrent 4.x returns 200 with body "Ok."; 5.x returns 204 No Content.
    # Bad credentials return 401/403 or body "Fails."
    if resp.status_code not in (200, 204) or resp.text.strip() == "Fails.":
        raise RuntimeError(f"qBittorrent login failed: {resp.status_code} {resp.text}")
    return session


def set_alt_limits(session: requests.Session, on: bool) -> bool:
    """Switch alternative speed limits on/off. Returns True if it changed."""
    base = f"{QBITTORRENT_URL}/api/v2/transfer"
    r = session.get(f"{base}/speedLimitsMode", timeout=10)
    r.raise_for_status()
    if (r.text.strip() == "1") == on:
        return False
    session.post(f"{base}/toggleSpeedLimitsMode", timeout=10).raise_for_status()
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--action", choices=["pause", "resume"], required=True)
    parser.add_argument("--session-key")
    args = parser.parse_args()
    setup_logging()

    try:
        ignore = args.session_key if args.action == "resume" else None
        remote = remote_playing(plex_sessions(), ignore)
        changed = set_alt_limits(qbit_session(), remote > 0)
        state = "on" if remote else "off"
        logger.info(
            f"{args.action}: {remote} remote stream(s), alt speed limits {state}"
            + ("" if changed else " (unchanged)")
        )
    except Exception as e:
        logger.error(f"Failed to update qBittorrent limits on {args.action}: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
