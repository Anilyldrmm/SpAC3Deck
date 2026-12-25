from __future__ import annotations

import base64
import hashlib
import hmac
import json
import socket
import time

from ..paths import app_data_dir
from .registry import register

_PORT = 38899


def _load() -> tuple[bytes, list[dict]]:
    """Reads wiz.json from the app data dir:
    {"signing_key": "<32 hex>", "bulbs": [{"name": ..., "room": ..., "ip": ...}]}.

    The key comes from the WiZ app's "local integration" export (udp_signing_key).
    shortcut: bulbs are stored by IP, if the router hands out a new IP, fix wiz.json or reserve the IP in DHCP.
    """
    cfg = json.loads((app_data_dir() / "wiz.json").read_text(encoding="utf-8"))
    return bytes.fromhex(cfg["signing_key"]), list(cfg["bulbs"])


def bulbs() -> list[dict]:
    """Configured bulbs, or [] when WiZ is not set up (the tray/configurator then hide WiZ)."""
    try:
        return _load()[1]
    except (OSError, KeyError, ValueError):
        return []


def sign(key: bytes, method: str, params: dict) -> dict:
    """WiZ firmware 1.38+ rejects unsigned writes: params gets sigTs, then the
    hmac is a base64 HMAC-SHA256 of the compact params JSON."""
    p = dict(params, sigTs=int(time.time()))
    digest = hmac.new(key, json.dumps(p, separators=(",", ":")).encode(), hashlib.sha256).digest()
    return {"method": method, "env": "pro", "params": p, "hmac": base64.b64encode(digest).decode()}


def _send(ip: str, msg: dict) -> dict:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(1.5)
        s.sendto(json.dumps(msg, separators=(",", ":")).encode(), (ip, _PORT))
        return json.loads(s.recvfrom(4096)[0])


def _targets(ips: list[str] | None) -> tuple[bytes, list[str]]:
    key, all_bulbs = _load()
    known = [b["ip"] for b in all_bulbs]
    return key, [ip for ip in known if not ips or ip in ips]


def _set(key: bytes, ips: list[str], params: dict) -> None:
    errors = []
    for ip in ips:
        try:
            reply = _send(ip, sign(key, "setPilot", params))
            if "error" in reply:
                errors.append(f"{ip}: {reply['error']}")
        except OSError as exc:  # one unreachable bulb must not block the others
            errors.append(f"{ip}: {exc}")
    if errors:
        raise RuntimeError("wiz: " + "; ".join(errors))


def _any_on(ips: list[str]) -> bool:
    for ip in ips:
        try:
            if _send(ip, {"method": "getPilot", "params": {}})["result"]["state"]:
                return True
        except (OSError, KeyError, ValueError):
            continue
    return False


def toggle(ips: list[str] | None = None) -> None:
    """If any target bulb is on, turn all targets off; otherwise turn them on. None = all bulbs."""
    key, targets = _targets(ips)
    _set(key, targets, {"state": not _any_on(targets)})


def set_brightness(dimming: int, ips: list[str] | None = None) -> None:
    key, targets = _targets(ips)
    _set(key, targets, {"state": True, "dimming": max(10, min(100, int(dimming)))})  # WiZ accepts 10-100


def step_brightness(delta: int, ips: list[str] | None = None) -> None:
    """Relative dimming change (keyboard knob): reads the first reachable bulb's current dimming."""
    key, targets = _targets(ips)
    current = 100
    for ip in targets:
        try:
            current = int(_send(ip, {"method": "getPilot", "params": {}})["result"]["dimming"])
            break
        except (OSError, KeyError, ValueError):
            continue
    set_brightness(current + delta, targets)


@register("wiz_toggle")
def handle_wiz_toggle(params: dict, context, event: str):
    if event != "press":
        return
    toggle(params.get("bulbs") or None)


@register("wiz_brightness")
def handle_wiz_brightness(params: dict, context, event: str):
    if event != "press":
        return
    set_brightness(params.get("dimming") or 100, params.get("bulbs") or None)
