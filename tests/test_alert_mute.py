"""Unit tests for the post-dismiss 5-minute inbound-alert mute in cig_alert.ui.

The tests avoid constructing a live Tk root: they exercise the pure mute
helpers (`_arm_mute` / `_muted`) on a lightweight fake object, and drive
`App._on_alert`'s gate with a stubbed `_muted` and a patched `AlertOverlay`.
"""

import time
from unittest import mock

import pytest

import cig_alert.ui as ui
from cig_alert.views.app_view import AppView as _AppView
from cig_alert.views.text import _bare_text


def _make_app_with_helpers():
    """Return an object exposing the real `_arm_mute` and `_muted` methods."""
    class FakeApp:
        def __init__(self):
            self._mute_until: float = 0.0
        _arm_mute = ui.App._arm_mute
        _muted = ui.App._muted
    return FakeApp()


def test_not_muted_immediately_after_construction():
    app = _make_app_with_helpers()
    assert app._mute_until == 0.0
    assert app._muted() is False


def test_arm_mute_arms_the_mute_for_300_seconds():
    app = _make_app_with_helpers()
    app._arm_mute()
    assert app._muted() is True
    # And it stays armed well short of the 5-minute window.
    assert time.monotonic() < app._mute_until


def test_mute_expires_when_deadline_is_in_the_past():
    app = _make_app_with_helpers()
    app._mute_until = time.monotonic() - 1.0
    assert app._muted() is False


def test_default_window_is_300_seconds():
    app = _make_app_with_helpers()
    before = time.monotonic()
    app._arm_mute()
    window = app._mute_until - before
    assert 299.0 < window <= 300.5  # allow tiny scheduling slack


def test_acknowledge_arms_the_mute():
    # Construct a fake App carrying _acknowledge with the real helpers and the
    # minimal network/log plumbing it touches.
    app = type("FakeApp", (object,), {
        "_overlays": {},
        "network": mock.Mock(),
        "log": mock.Mock(),
        "_arm_mute": ui.App._arm_mute,
        "_muted": ui.App._muted,
        "_acknowledge": ui.App._acknowledge,
        "_refresh_log": lambda self: None,
    })()
    overlay = mock.Mock(alert_id="a1", sender_ip="10.0.0.5")
    app._acknowledge(overlay)
    assert app._muted() is True
    # An ack must still go out to the sender while muted.
    app.network.send_ack.assert_called_once_with("10.0.0.5", "a1")


def _make_gate_app():
    app = type("GateApp", (object,), {
        "_overlays": {},
        "log": mock.Mock(),
        "_mute_until": 0.0,
        "_muted": mock.Mock(return_value=False),
        "_acknowledge": lambda self, overlay: None,
        "_on_alert": ui.App._on_alert,
        "_refresh_log": lambda self: None,
        "root": mock.Mock(),
    })()
    return app


def test_on_alert_skips_overlay_while_muted():
    app = _make_gate_app()
    app._muted.return_value = True
    with mock.patch.object(ui, "AlertOverlay") as overlay_cls:
        app._on_alert(_alert_payload("a-new", "10.0.0.9"))
    overlay_cls.assert_not_called()
    assert app._overlays == {}


def test_on_alert_creates_overlay_when_not_muted():
    app = _make_gate_app()
    with mock.patch.object(ui, "AlertOverlay") as overlay_cls:
        app._on_alert(_alert_payload("a-new", "10.0.0.9", message=ui.PRESETS[0]))
    overlay_cls.assert_called_once()
    assert "a-new" in app._overlays


def test_gate_does_not_drop_an_already_visible_overlay_while_muted():
    # The dedup guard runs before the mute gate, so an id that is already on
    # screen returns invisibly and is never misclassified as muted.
    app = _make_gate_app()
    app._overlays["a1"] = object()
    with mock.patch.object(ui, "AlertOverlay") as overlay_cls:
        app._on_alert(_alert_payload("a1", "10.0.0.9"))
    overlay_cls.assert_not_called()  # dedup path, not mute path


def _alert_payload(alert_id, sender_ip, message="hello"):
    return {
        "id": alert_id,
        "sender_name": "host1",
        "sender_ip": sender_ip,
        "message": message,
        "timestamp": time.time(),
    }


# ------------------------------------------------------------ preset gate

PRESET = ui.PRESETS


@pytest.mark.parametrize("msg", list(PRESET))
def test_preset_messages_raise_the_overlay(msg):
    app = _make_gate_app()
    with mock.patch.object(ui, "AlertOverlay") as overlay_cls:
        app._on_alert(_alert_payload("a-preset", "10.0.0.9", message=msg))
    overlay_cls.assert_called_once()
    assert "a-preset" in app._overlays


@pytest.mark.parametrize("msg", [
    "",
    " نسخم",
    "power-off ",
    "Power-off",
    "poweroff",
    "molavi.",
    "arbitrary UDP text",
])
def test_non_preset_messages_do_not_raise_the_overlay(msg):
    app = _make_gate_app()
    with mock.patch.object(ui, "AlertOverlay") as overlay_cls:
        app._on_alert(_alert_payload("a-non", "10.0.0.9", message=msg))
    overlay_cls.assert_not_called()
    assert app._overlays == {}


def test_non_preset_message_is_still_logged():
    app = _make_gate_app()
    with mock.patch.object(ui, "AlertOverlay") as overlay_cls:
        app._on_alert(_alert_payload("a-non", "10.0.0.9", message="hey"))
    overlay_cls.assert_not_called()
    app.log.add.assert_called_once()


def test_none_message_is_gated_out_and_logged():
    app = _make_gate_app()
    with mock.patch.object(ui, "AlertOverlay") as overlay_cls:
        app._on_alert(_alert_payload("a-none", "10.0.0.9", message=None))
    overlay_cls.assert_not_called()
    assert app._overlays == {}
    app.log.add.assert_called_once()


# ------------------------------------------------------------ display-text

def test_display_text_wraps_with_ltr_markers():
    wrapped = ui._display_text("نسخم")
    assert wrapped == "‪نسخم‬"
    # Stripping the markers recovers the bare preset value.
    assert wrapped.lstrip("‪").rstrip("‬") == ui.PRESETS[0]


@pytest.mark.parametrize("msg", list(ui.PRESETS))
def test_display_text_wraps_every_preset_without_error(msg):
    wrapped = ui._display_text(msg)
    assert wrapped.startswith("‪")
    assert wrapped.endswith("‬")


def test_presets_stay_bare_without_markers():
    assert all("‪" not in p and "‬" not in p for p in ui.PRESETS)


# ------------------------------------------------------ bare-text inverse

def test_bare_text_roundtrips_every_preset():
    assert all(_bare_text(ui._display_text(p)) == p for p in ui.PRESETS)


def test_bare_text_of_empty_wrapped_string_is_empty():
    assert _bare_text(ui._display_text("")) == ""


def test_bare_text_is_idempotent_on_already_wrapped_input():
    wrapped = ui._display_text(ui.PRESETS[0])
    assert _bare_text(_bare_text(wrapped)) == ui.PRESETS[0]


def test_bare_text_leaves_unwrapped_bare_string_unchanged():
    assert _bare_text(ui.PRESETS[0]) == ui.PRESETS[0]
    assert _bare_text("") == ""
    assert _bare_text("plain") == "plain"
    # A dangling-leading marker with no trailing one is not "wrapped": must not
    # mangle the value into dropping a real leading char.
    assert _bare_text("‪" + ui.PRESETS[0]) == "‪" + ui.PRESETS[0]


def test_sent_message_stays_bare_on_the_wire():
    # Drive the real view round-trip without a Tk root: a fake entry that
    # actually stores what is inserted. set_peer_message must embed the LTR
    # markers for display, and current_message must return them stripped so
    # the controller's "if not msg" gate and the network send see bare bytes.
    class FakeEntry:
        def __init__(self):
            self.buf = ""
        def configure(self, *, state=None, **_):
            return self
        def delete(self, a, b):
            self.buf = ""
        def insert(self, index, text):
            self.buf = text
        def get(self, *args):
            return self.buf

    app = type("FullApp", (object,), {
        "current_message": _AppView.current_message,
        "set_peer_message": _AppView.set_peer_message,
    })()
    app.entry = FakeEntry()

    app.set_peer_message(ui.PRESETS[0])
    # Display copy in the entry is LTR-wrapped...
    assert app.entry.buf.startswith("‪") and app.entry.buf.endswith("‬")
    # ...but the sent bytes are bare.
    msg = app.current_message()
    assert msg == ui.PRESETS[0]
    assert "‪" not in msg and "‬" not in msg
