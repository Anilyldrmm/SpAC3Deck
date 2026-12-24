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


def _load() -> tuple[bytes, list[str]]:
    """Reads wiz.json from the app data dir: {"signing_key": "<32 hex>", "bulbs": ["ip", ...]}.

    The key comes from the WiZ app's "local integration" export (udp_signing_key).
    """
    cfg = json.loads((app_data_dir() / "wiz.json").read_text(encoding="utf-8"))
    return bytes.fromhex(cfg["signing_key"]), list(cfg["bulbs"])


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


def _set_all(params: dict) -> None:
    key, bulbs = _load()
    errors = []
    for ip in bulbs:
        try:
            reply = _send(ip, sign(key, "setPilot", params))
            if "error" in reply:
                errors.append(f"{ip}: {reply['error']}")
        except OSError as exc:  # one unreachable bulb must not block the others
            errors.append(f"{ip}: {exc}")
    if errors:
        raise RuntimeError("wiz: " + "; ".join(errors))


def _any_on(bulbs: list[str]) -> bool:
    for ip in bulbs:
        try:
            return bool(_send(ip, {"method": "getPilot", "params": {}})["result"]["state"])
        except (OSError, KeyError, ValueError):
            continue
    return False


@register("wiz_toggle")
def handle_wiz_toggle(params: dict, context, event: str):
    if event != "press":
        return
    _, bulbs = _load()
    _set_all({"state": not _any_on(bulbs)})


@register("wiz_brightness")
def handle_wiz_brightness(params: dict, context, event: str):
    if event != "press":
        return
    dimming = max(10, min(100, int(params.get("dimming") or 100)))  # WiZ accepts 10-100
    _set_all({"state": True, "dimming": dimming})
