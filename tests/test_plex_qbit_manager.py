import importlib.util
from pathlib import Path
from unittest import mock

# The script name has hyphens (Tautulli calls it by path), so load it by file.
_PATH = Path(__file__).resolve().parent.parent / "scripts" / "plex-qbit-manager.py"
_spec = importlib.util.spec_from_file_location("plex_qbit_manager", _PATH)
pqm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pqm)


def _video(key, state, address):
    return (
        f'<Video sessionKey="{key}"><Player state="{state}" address="{address}"/></Video>'
    )


def _xml(*videos):
    return f"<MediaContainer>{''.join(videos)}</MediaContainer>"


def test_lan_stream_does_not_count():
    assert pqm.remote_playing(_xml(_video("1", "playing", "192.168.0.50"))) == 0


def test_remote_and_tailscale_streams_count():
    xml = _xml(_video("1", "playing", "81.2.3.4"), _video("2", "buffering", "100.82.1.2"))
    assert pqm.remote_playing(xml) == 2


def test_paused_remote_stream_does_not_count():
    assert pqm.remote_playing(_xml(_video("1", "paused", "81.2.3.4"))) == 0


def test_stopping_session_is_ignored():
    xml = _xml(_video("1", "playing", "81.2.3.4"), _video("2", "playing", "81.2.3.5"))
    assert pqm.remote_playing(xml, ignore_key="1") == 1


def test_unknown_address_counts_as_remote():
    assert pqm.remote_playing(_xml(_video("1", "playing", ""))) == 1


def test_no_sessions():
    assert pqm.remote_playing("<MediaContainer size=\"0\"/>") == 0


def _session(mode):
    s = mock.Mock()
    s.get.return_value = mock.Mock(text=mode)
    return s


def test_alt_limits_toggled_when_state_differs():
    s = _session("0")
    assert pqm.set_alt_limits(s, True) is True
    assert s.post.call_args.args[0].endswith("/transfer/toggleSpeedLimitsMode")


def test_alt_limits_left_alone_when_already_set():
    s = _session("1")
    assert pqm.set_alt_limits(s, True) is False
    s.post.assert_not_called()
