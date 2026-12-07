from pathlib import Path

import private_tracker_watch as w
import pytest

DAY, HOUR = w.DAY, w.HOUR
NOW = 1_800_000_000.0


@pytest.fixture
def cfg(tmp_path):
    return {
        "min_seed_days": 14.0,
        "hnr_seed_days": 3.0,
        "hnr_grace": 0.10,
        "stopped_alert_hours": 6.0,
        "connect_alert_hours": 12.0,
        "min_ratio_alert": 1.0,
        "renotify_hours": 24.0,
        "state_file": Path(tmp_path / "state.json"),
        "trackers": [{"name": "HHD", "host": "hellenic-hd.cc", "api": "x", "key": "k"}],
    }


def torrent(h="aa", *, private=True, progress=1.0, seeding_days=0.0, state="uploading",
            size=100, downloaded=None, tracker="https://hellenic-hd.cc/announce/x"):
    return {
        "hash": h, "name": f"T-{h}", "category": "radarr", "private": private,
        "tracker": tracker, "progress": progress, "seeding_time": seeding_days * DAY,
        "state": state, "size": size,
        "downloaded": size * progress if downloaded is None else downloaded,
    }


CONNECTED = {"connection_status": "connected"}
OK_USER = {"HHD": {"ratio": "100", "hit_and_runs": 0}}


def run(cfg, prev, torrents, *, transfer=CONNECTED, users=OK_USER, now=NOW):
    return w.evaluate(prev, torrents, transfer, users, now, cfg)


def keys(alerts):
    return [a["key"] for a in alerts]


def test_healthy_private_torrent_is_tracked_silently(cfg):
    state, alerts = run(cfg, {}, [torrent(seeding_days=1)])
    assert alerts == []
    assert "aa" in state["tracked"]


def test_public_torrents_are_ignored(cfg):
    pub = torrent("bb", private=False, tracker="udp://tracker.opentrackr.org:1337")
    state, _ = run(cfg, {}, [pub])
    assert state["tracked"] == {}


def test_tracker_host_marks_private_even_without_flag(cfg):
    state, _ = run(cfg, {}, [torrent(private=False)])
    assert "aa" in state["tracked"]


@pytest.mark.parametrize(
    "seeded,expected",
    [(1.0, "high"), (5.0, "default"), (15.0, None)],
)
def test_removed_complete_torrent_by_seed_time(cfg, seeded, expected):
    prev, _ = run(cfg, {}, [torrent(seeding_days=seeded)])
    _, alerts = run(cfg, prev, [])
    if expected is None:
        assert alerts == []
    else:
        assert keys(alerts) == ["removed:aa"]
        assert alerts[0]["priority"] == expected


def test_removed_mid_download_past_grace_is_hnr(cfg):
    prev, _ = run(cfg, {}, [torrent(progress=0.4, state="downloading")])
    _, alerts = run(cfg, prev, [])
    assert keys(alerts) == ["removed:aa"]
    assert "mid-download" in alerts[0]["title"]


def test_removed_under_grace_is_fine(cfg):
    prev, _ = run(cfg, {}, [torrent(progress=0.05, state="downloading")])
    _, alerts = run(cfg, prev, [])
    assert alerts == []


def test_stopped_torrent_alerts_only_after_delay(cfg):
    stopped = [torrent(seeding_days=1, state="stoppedUP")]
    state, alerts = run(cfg, {}, stopped)
    assert alerts == []  # Plex pause etc: give it time
    _, alerts = run(cfg, state, stopped, now=NOW + 7 * HOUR)
    assert keys(alerts) == ["stopped:aa"]


def test_stopped_after_rule_met_is_fine(cfg):
    stopped = [torrent(seeding_days=14, state="stoppedUP")]  # qBit's seed limit hit
    state, _ = run(cfg, {}, stopped)
    _, alerts = run(cfg, state, stopped, now=NOW + 7 * HOUR)
    assert alerts == []


def test_stopped_timer_resets_when_resumed(cfg):
    state, _ = run(cfg, {}, [torrent(seeding_days=1, state="stoppedUP")])
    state, _ = run(cfg, state, [torrent(seeding_days=1)], now=NOW + 3 * HOUR)
    state, _ = run(cfg, state, [torrent(seeding_days=1, state="stoppedUP")], now=NOW + 4 * HOUR)
    _, alerts = run(cfg, state, [torrent(seeding_days=1, state="stoppedUP")], now=NOW + 8 * HOUR)
    assert alerts == []


def test_qbit_unreachable_alerts_after_threshold_and_keeps_tracking(cfg):
    prev, _ = run(cfg, {}, [torrent(seeding_days=1)])
    state, alerts = run(cfg, prev, None)
    assert alerts == [] and "aa" in state["tracked"]  # outage != removal
    _, alerts = run(cfg, state, None, now=NOW + 13 * HOUR)
    assert keys(alerts) == ["qbit_unreachable"]


def test_firewalled_alerts_after_threshold(cfg):
    fw = {"connection_status": "firewalled"}
    state, alerts = run(cfg, {}, [], transfer=fw)
    assert alerts == []
    _, alerts = run(cfg, state, [], transfer=fw, now=NOW + 13 * HOUR)
    assert keys(alerts) == ["not_connected"]


def test_tracker_hnr_and_low_ratio(cfg):
    users = {"HHD": {"ratio": "0.55", "hit_and_runs": 2}}
    _, alerts = run(cfg, {}, [], users=users)
    assert sorted(keys(alerts)) == ["hnr:HHD:2", "ratio:HHD"]


def test_tracker_api_error_alerts_after_threshold(cfg):
    users = {"HHD": {"_error": "HTTP 401"}}
    state, alerts = run(cfg, {}, [], users=users)
    assert alerts == []
    _, alerts = run(cfg, state, [], users=users, now=NOW + 13 * HOUR)
    assert keys(alerts) == ["api_error:HHD"]


def test_due_alerts_dedupes_and_renotifies(cfg):
    state = {"alerted": {}}
    a = [{"key": "x"}]
    assert w.due_alerts(state, a, NOW, 24) == a
    assert w.due_alerts(state, a, NOW + HOUR, 24) == []
    assert w.due_alerts(state, a, NOW + 25 * HOUR, 24) == a
    w.due_alerts(state, [], NOW + 26 * HOUR, 24)  # condition cleared
    assert w.due_alerts(state, a, NOW + 27 * HOUR, 24) == a  # returns -> alert again


def test_state_round_trip(cfg):
    state, _ = run(cfg, {}, [torrent()])
    w.save_state(cfg["state_file"], state)
    assert w.load_state(cfg["state_file"])["tracked"]["aa"]["name"] == "T-aa"
