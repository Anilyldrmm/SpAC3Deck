import base64
import hashlib
import hmac
import json

from macrodeck.actions import wiz
from macrodeck.actions.registry import dispatch

KEY = bytes.fromhex("00112233445566778899aabbccddeeff")


def _verify(msg):
    body = json.dumps(msg["params"], separators=(",", ":")).encode()
    expected = base64.b64encode(hmac.new(KEY, body, hashlib.sha256).digest()).decode()
    return msg["env"] == "pro" and "sigTs" in msg["params"] and msg["hmac"] == expected


def _fake(monkeypatch, states):
    sent = []

    def send(ip, msg):
        if msg["method"] == "getPilot":
            return {"result": {"state": states[ip]}}
        assert _verify(msg), "unsigned or badly signed write"
        sent.append((ip, {k: v for k, v in msg["params"].items() if k != "sigTs"}))
        return {"result": {"success": True}}

    monkeypatch.setattr(wiz, "_load", lambda: (KEY, [{"name": ip, "ip": ip} for ip in states]))
    monkeypatch.setattr(wiz, "_send", send)
    return sent


def test_toggle_turns_all_off_when_any_on(monkeypatch):
    sent = _fake(monkeypatch, {"a": False, "b": True})
    dispatch("wiz_toggle", {}, None, "press")
    assert sent == [("a", {"state": False}), ("b", {"state": False})]


def test_toggle_only_touches_selected_bulb(monkeypatch):
    sent = _fake(monkeypatch, {"a": True, "b": False})
    dispatch("wiz_toggle", {"bulbs": ["b"]}, None, "press")
    assert sent == [("b", {"state": True})]


def test_brightness_is_clamped_and_signed(monkeypatch):
    sent = _fake(monkeypatch, {"a": False})
    dispatch("wiz_brightness", {"dimming": 500}, None, "press")
    assert sent == [("a", {"state": True, "dimming": 100})]
