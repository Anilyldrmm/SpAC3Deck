from __future__ import annotations

import asyncio
import time
import hashlib
import json
import re
import secrets
import logging
import urllib.request
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

logger = logging.getLogger(__name__)

from . import __version__ as APP_VERSION
from . import autostart
from . import backups as backups_module
from .config import DeckConfig, load_config, save_config
from .discord_bridge import DiscordBridge, load_or_create_bridge_token
from .paths import web_root as get_web_root
from . import os_bridge, remote_input, screen
from .files import safe_name, unique_path
from .qr import generate_deck_url, generate_qr_png
from .security import AttemptLimiter, build_allowed_origins, origin_allowed
from .sources import find_local_steam_image, list_monitors, list_start_menu_apps, list_steam_games
from .state import generate_pin, compute_diff
from .actions.context import ActionContext
from .actions.registry import dispatch
from .actions import wiz as wiz_actions
from .ws import ConnectionManager

DEFAULT_PORT = 8765
CLIPBOARD_MAX = 100_000

AUTH_OK = "ok"
AUTH_BAD_ORIGIN = "bad_origin"
AUTH_RATE_LIMITED = "rate_limited"
AUTH_BAD_PIN = "bad_pin"


_STRIP_ACTIONS = {"voicemeeter_mute", "voicemeeter_gain", "voicemeeter_route"}
_BUS_ACTIONS = {"voicemeeter_bus_mute", "voicemeeter_bus_gain"}


def compute_strip_indices(config: DeckConfig) -> list[int]:
    """Config'deki voicemeeter butonlarindan poll edilecek strip listesini cikarir."""
    strip_indices = set()
    for page in config.pages:
        for button in page.buttons:
            if button.action in _STRIP_ACTIONS:
                strip_indices.add(button.params.get("strip_index", 0))
    return sorted(strip_indices)


def compute_bus_indices(config: DeckConfig) -> list[int]:
    """Config'deki voicemeeter bus butonlarindan poll edilecek bus listesini cikarir."""
    bus_indices = set()
    for page in config.pages:
        for button in page.buttons:
            if button.action in _BUS_ACTIONS:
                bus_indices.add(button.params.get("bus_index", 0))
    return sorted(bus_indices)


def compute_route_pairs(config: DeckConfig) -> list[tuple[int, str]]:
    """Config'deki yonlendirme butonlarindan poll edilecek (strip, bus) ciftlerini cikarir."""
    pairs = set()
    for page in config.pages:
        for button in page.buttons:
            if button.action == "voicemeeter_route" and button.params.get("bus"):
                pairs.add((button.params.get("strip_index", 0), button.params["bus"]))
    return sorted(pairs)


def _download(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.read()


def _store_header_url(appid: str) -> str | None:
    url = f"https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic"
    entry = json.loads(_download(url)).get(appid) or {}
    if not entry.get("success"):
        return None
    return (entry.get("data") or {}).get("header_image")


_STEAM_CDN = "https://cdn.cloudflare.steamstatic.com/steam/apps"
# once kutuphanedeki dikey kapak, yoksa magaza header'i
_STEAM_CDN_IMAGES = ("library_600x900.jpg", "header.jpg")


def _image_media_type(content: bytes) -> str:
    return "image/png" if content.startswith(b"\x89PNG") else "image/jpeg"


def _read_local_steam_icon(appid: str) -> bytes | None:
    """Kullanicinin ozel kapagi ya da Steam'in yerel kutuphane onbellegindeki
    dikey kapak (ag gerekmez, yeni oyunlarin hash'li dosyalari dahil)."""
    local = find_local_steam_image(appid)
    if local is None:
        return None
    try:
        return local.read_bytes()
    except OSError as exc:
        logger.warning("steam yerel gorsel okunamadi (%s): %s", appid, exc)
        return None


def _download_steam_icon(appid: str) -> bytes | None:
    """Yerelde yoksa: CDN'deki kutuphane kapagi, header, en son Store API'nin
    verdigi header_image (yeni oyunlarda hash'li adres). Hicbiri yoksa None."""
    for name in _STEAM_CDN_IMAGES:
        try:
            return _download(f"{_STEAM_CDN}/{appid}/{name}")
        except OSError as exc:
            logger.info("steam cdn gorseli yok (%s/%s): %s", appid, name, exc)

    try:
        header_url = _store_header_url(appid)
        if header_url:
            return _download(header_url)
    except (OSError, ValueError) as exc:
        logger.warning("steam store gorseli alinamadi (%s): %s", appid, exc)
    return None


def create_app(
    config_path: Path,
    pin: str | None = None,
    lan_ip: str | None = None,
    port: int = DEFAULT_PORT,
    deck_host: str | None = None,
) -> FastAPI:
    app = FastAPI()
    app.state.config_path = config_path
    app.state.pin = pin or generate_pin()
    app.state.lan_ip = lan_ip
    # QR'a yazilan sabit ad (`<pc-adi>.local`); DHCP IP'si degisse de gecerli kalir
    app.state.deck_host = deck_host
    app.state.port = port
    app.state.rate_limiter = AttemptLimiter()
    app.state.allowed_origins = build_allowed_origins(
        ["localhost", "127.0.0.1", lan_ip, deck_host], port
    )
    app.state.discord_bridge = DiscordBridge()
    app.state.clipboard = os_bridge  # clipboard_seq/get_clipboard_text/set_clipboard_text; testlerde sahte
    app.state.clipboard_last = ""
    # Gelen: telefondan yuklenenler, Giden: PC'den telefona sunulacaklar
    # Indirilenler klasorune dokunmaz: dosyalar MacroDeck veri klasorunde, pencereden yonetilir
    app.state.files_dir = config_path.parent / "files"
    app.state.screen_grab = screen.grab_jpeg  # testlerde sahte
    app.state.monitors = screen.monitors
    app.state.cursor_pos = screen._cursor_pos  # testlerde sahte
    app.state.input_handler = remote_input.handle  # testlerde sahte ile degistirilir
    app.state.bridge_token = load_or_create_bridge_token(
        config_path.parent / "bridge_token.txt"
    )
    app.state.activate_callback = None  # main.py doldurur (AppLifecycle.open_configurator)

    @app.middleware("http")
    async def _no_cache_static(request: Request, call_next):
        # iOS PWA (Ana Ekrana Ekle) HTML/CSS/JS'i asiri agresif cache'liyor -
        # ETag/Last-Modified'a ragmen guncelleme sonrasi eski surumde takili
        # kalabiliyor. /deck ve /configure her istekte revalidate etsin diye
        # no-cache zorlaniyor (ikon/ses gibi /api/icon,/api/sound cache'leri
        # bundan etkilenmez, onlar ayri, kendi Cache-Control header'ini kullanir).
        response = await call_next(request)
        path = request.url.path
        if path.startswith("/deck") or path.startswith("/configure"):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    def _pin_matches(token: str | None) -> bool:
        if token is None:
            return False
        # compare_digest ASCII disi str ile TypeError atar; bytes ile karsilastir
        return secrets.compare_digest(token.encode("utf-8"), app.state.pin.encode("utf-8"))

    def _authorize(client_ip: str, origin: str | None, token: str | None) -> str:
        """REST ve WS icin ortak: origin allowlist -> rate limit -> PIN."""
        if not origin_allowed(origin, app.state.allowed_origins):
            logger.warning("origin reddedildi: %s (%s)", origin, client_ip)
            return AUTH_BAD_ORIGIN

        limiter: AttemptLimiter = app.state.rate_limiter
        if limiter.is_locked(client_ip):
            logger.warning("rate limit: %s kilitli", client_ip)
            return AUTH_RATE_LIMITED

        if not _pin_matches(token):
            locked = limiter.record_failure(client_ip)
            logger.warning("hatali pin: %s%s", client_ip, " (kilitlendi)" if locked else "")
            return AUTH_BAD_PIN

        limiter.reset(client_ip)
        return AUTH_OK

    def _require_auth(request: Request, token: str | None) -> None:
        client_ip = request.client.host if request.client else "unknown"
        result = _authorize(client_ip, request.headers.get("origin"), token)
        if result == AUTH_RATE_LIMITED:
            retry_after = app.state.rate_limiter.retry_after(client_ip)
            raise HTTPException(
                status_code=429,
                detail="too many failed attempts",
                headers={"Retry-After": str(retry_after or 1)},
            )
        if result == AUTH_BAD_ORIGIN:
            raise HTTPException(status_code=403, detail="origin not allowed")
        if result != AUTH_OK:
            raise HTTPException(status_code=403, detail="invalid pin")

    @app.get("/api/config")
    def get_config(request: Request, token: str | None = None):
        _require_auth(request, token)
        return load_config(app.state.config_path).model_dump()

    @app.put("/api/config")
    async def put_config(request: Request, payload: dict, token: str | None = None):
        _require_auth(request, token)
        try:
            config = DeckConfig.model_validate(payload)
        except ValidationError as exc:
            raise HTTPException(
                status_code=422,
                detail=exc.errors(include_url=False, include_context=False),
            )
        backups_module.create_backup(app.state.config_path)
        save_config(config, app.state.config_path)
        # yeni config'deki strip/bus'lar restart beklemeden poll edilsin
        app.state.voicemeeter_strip_indices = compute_strip_indices(config)
        app.state.voicemeeter_bus_indices = compute_bus_indices(config)
        app.state.voicemeeter_route_pairs = compute_route_pairs(config)
        # media_keys.enabled degisikligi restart beklemeden hook'lara yansisin
        listener = getattr(app.state, "media_key_listener", None)
        if listener is not None:
            listener.stop()
            listener.start()
        await app.state.manager.broadcast({"type": "reload"})
        return {"status": "ok"}

    @app.get("/api/backups")
    def get_backups(request: Request, token: str | None = None):
        _require_auth(request, token)
        return backups_module.list_backups(app.state.config_path)

    @app.post("/api/backups/{filename}/restore")
    async def restore_backup_endpoint(filename: str, request: Request, token: str | None = None):
        _require_auth(request, token)
        if not backups_module.restore_backup(app.state.config_path, filename):
            raise HTTPException(status_code=404, detail="backup not found")
        config = load_config(app.state.config_path)
        app.state.voicemeeter_strip_indices = compute_strip_indices(config)
        app.state.voicemeeter_bus_indices = compute_bus_indices(config)
        app.state.voicemeeter_route_pairs = compute_route_pairs(config)
        await app.state.manager.broadcast({"type": "reload"})
        return {"status": "ok"}

    @app.get("/api/qr")
    def get_qr(request: Request, token: str | None = None):
        _require_auth(request, token)
        host = app.state.deck_host or app.state.lan_ip or request.url.hostname or "127.0.0.1"
        png = generate_qr_png(generate_deck_url(host, app.state.port, app.state.pin))
        return Response(
            content=png,
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/version")
    def get_version(request: Request, token: str | None = None):
        _require_auth(request, token)
        return {"version": APP_VERSION, "host": app.state.deck_host}

    @app.get("/api/settings/autostart")
    def get_autostart(request: Request, token: str | None = None):
        _require_auth(request, token)
        supported = autostart.is_supported()
        return {"supported": supported, "enabled": autostart.is_enabled() if supported else False}

    @app.post("/api/settings/autostart")
    def set_autostart(request: Request, payload: dict, token: str | None = None):
        _require_auth(request, token)
        if not autostart.is_supported():
            raise HTTPException(status_code=400, detail="sadece paketlenmis exe'de kullanilabilir")
        autostart.set_enabled(bool(payload.get("enabled")))
        return {"enabled": autostart.is_enabled()}

    @app.get("/api/bridge-token")
    def get_bridge_token(request: Request, token: str | None = None):
        _require_auth(request, token)
        return {"bridge_token": app.state.bridge_token, "bridge_connected": app.state.discord_bridge.connected}

    @app.post("/api/activate")
    def activate(request: Request, token: str | None = None):
        """Ikinci bir process (kisayol/exe tekrar calistirilinca) bu process'e
        'zaten calisiyorsun, pencereni on plana getir' der - Discord tarzi tek
        instance davranisi. main.py'de set edilir (activate_callback)."""
        _require_auth(request, token)
        callback = getattr(app.state, "activate_callback", None)
        if callback is not None:
            callback()
        return {"ok": True}

    @app.get("/api/sources/voicemeeter-strips")
    def get_voicemeeter_strips(request: Request, token: str | None = None):
        _require_auth(request, token)
        client = app.state.voicemeeter_client
        if client is None:
            return []
        return client.list_strips()

    @app.get("/api/sources/voicemeeter-buses")
    def get_voicemeeter_buses(request: Request, token: str | None = None):
        _require_auth(request, token)
        client = app.state.voicemeeter_client
        if client is None:
            return []
        return client.list_buses()

    @app.post("/api/osd/placement")
    def set_osd_placement(request: Request, payload: dict, token: str | None = None):
        """Ses gostergesini surukle-birak ile konumlandirma modunu ac/kapat.

        Kapatilirken donen {x, y} configurator tarafindan config'e yazilir;
        OSD kendisi config dosyasina yazmaz."""
        _require_auth(request, token)
        osd = app.state.volume_osd
        if osd is None or not osd.is_running():
            # tkinter kurulamamis ya da OSD thread'i olmus olabilir; 200 donup
            # configurator'un olmayan bir karti konumlandirdigini sanmasindansa
            # anlamli hata don
            raise HTTPException(status_code=503, detail="ses gostergesi kullanilamiyor")
        active = bool(payload.get("active"))
        if active and not load_config(app.state.config_path).media_keys.osd_enabled:
            raise HTTPException(status_code=409, detail="ses gostergesi kapali")
        x, y = osd.set_placement(active)
        return {"active": active, "x": x, "y": y}

    @app.get("/api/sources/monitors")
    def get_monitors(request: Request, token: str | None = None):
        _require_auth(request, token)
        return list_monitors()

    @app.get("/api/sources/apps")
    def get_start_menu_apps(request: Request, token: str | None = None):
        _require_auth(request, token)
        return list_start_menu_apps()

    @app.get("/api/sources/steam-games")
    def get_steam_games(request: Request, token: str | None = None):
        _require_auth(request, token)
        return list_steam_games()

    @app.get("/api/sources/wiz-bulbs")
    def get_wiz_bulbs(request: Request, token: str | None = None):
        _require_auth(request, token)
        return [{"name": b["name"], "room": b.get("room"), "ip": b["ip"]} for b in wiz_actions.bulbs()]

    @app.get("/api/icon/steam/{appid}")
    def get_steam_icon(appid: str, request: Request, token: str | None = None):
        _require_auth(request, token)
        if not appid.isdigit():
            raise HTTPException(status_code=400, detail="invalid appid")

        content = _read_local_steam_icon(appid)
        if content is None:
            # yalnizca agdan inenler onbelleklenir; yerel dosya her istekte
            # okunur ki Steam'de kapak degisince buton da degissin. Ad "lib":
            # eski surumun steam_<appid>.jpg'si magaza header'iydi.
            cache_dir = app.state.config_path.parent / "icon_cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            icon_path = cache_dir / f"steam_lib_{appid}"
            if not icon_path.exists():
                downloaded = _download_steam_icon(appid)
                if downloaded is None:
                    raise HTTPException(status_code=502, detail="icon indirilemedi")
                icon_path.write_bytes(downloaded)
            content = icon_path.read_bytes()

        return Response(
            content=content,
            media_type=_image_media_type(content),
            headers={"Cache-Control": "public, max-age=86400"},
        )

    _UPLOAD_EXTENSIONS = {
        "image/png": "png",
        "image/jpeg": "jpg",
        "image/webp": "webp",
        "image/gif": "gif",
    }
    _MAX_UPLOAD_BYTES = 12 * 1024 * 1024  # gif'ler png/jpg'den buyuk olabilir

    @app.post("/api/icon/upload")
    async def upload_icon(request: Request, file: UploadFile, token: str | None = None):
        _require_auth(request, token)
        extension = _UPLOAD_EXTENSIONS.get(file.content_type)
        if extension is None:
            raise HTTPException(status_code=415, detail="desteklenmeyen dosya turu")

        content = await file.read(_MAX_UPLOAD_BYTES + 1)
        if len(content) > _MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="dosya cok buyuk (max 12MB)")

        custom_dir = app.state.config_path.parent / "icon_cache" / "custom"
        custom_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{hashlib.sha256(content).hexdigest()[:16]}.{extension}"
        (custom_dir / filename).write_bytes(content)

        return {"icon": f"/api/icon/custom/{filename}"}

    @app.get("/api/icon/custom/{filename}")
    def get_custom_icon(filename: str, request: Request, token: str | None = None):
        _require_auth(request, token)
        custom_dir = app.state.config_path.parent / "icon_cache" / "custom"
        icon_path = (custom_dir / filename).resolve()
        if custom_dir.resolve() not in icon_path.parents or not icon_path.is_file():
            raise HTTPException(status_code=404, detail="not found")

        media_type = "image/" + (filename.rsplit(".", 1)[-1] if "." in filename else "png")
        return Response(
            content=icon_path.read_bytes(),
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=604800"},
        )

    _MAX_FILE_BYTES = 2 * 1024**3

    async def _save_stream(request: Request, folder: Path, name: str) -> dict:
        # ham govde (multipart degil): boyut, govde okunmadan ONCE kontrol edilir
        declared = request.headers.get("content-length")
        if declared is not None and declared.isdigit() and int(declared) > _MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail="dosya cok buyuk (max 2GB)")
        inbox = folder
        inbox.mkdir(parents=True, exist_ok=True)
        dest = unique_path(inbox, safe_name(name))
        size = 0
        try:
            with dest.open("wb") as out:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > _MAX_FILE_BYTES:
                        raise HTTPException(status_code=413, detail="dosya cok buyuk (max 2GB)")
                    out.write(chunk)
        except BaseException:
            dest.unlink(missing_ok=True)  # yarim kalan dosya birakma
            raise
        return {"file": dest.name, "size": size, "dir": str(inbox)}

    @app.post("/api/files/upload")
    async def upload_file(request: Request, name: str = "dosya", token: str | None = None):
        _require_auth(request, token)
        return await _save_stream(request, app.state.files_dir / "Gelen", name)

    @app.post("/api/outbox/upload")
    async def upload_outbox(request: Request, name: str = "dosya", token: str | None = None):
        # PC penceresine surukle-birak: telefonda "PC'den al" listesinde gorunur
        _require_auth(request, token)
        return await _save_stream(request, app.state.files_dir / "Giden", name)

    def _folder_file(folder: Path, name: str) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        base = folder.resolve()
        path = (base / name).resolve()
        if path.parent != base or not path.is_file():
            raise HTTPException(status_code=404, detail="not found")
        return path

    @app.get("/api/inbox")
    def list_inbox(request: Request, token: str | None = None):
        _require_auth(request, token)
        inbox = app.state.files_dir / "Gelen"
        inbox.mkdir(parents=True, exist_ok=True)
        files = sorted((p for p in inbox.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
        return {"files": [{"name": p.name, "size": p.stat().st_size} for p in files[:200]]}

    @app.get("/api/inbox/{name}")
    def download_inbox(name: str, request: Request, token: str | None = None):
        _require_auth(request, token)
        path = _folder_file(app.state.files_dir / "Gelen", name)
        return FileResponse(path, filename=path.name)

    @app.delete("/api/inbox/{name}")
    def delete_inbox(name: str, request: Request, token: str | None = None):
        _require_auth(request, token)
        _folder_file(app.state.files_dir / "Gelen", name).unlink()
        return {"ok": True}

    @app.delete("/api/outbox/{name}")
    def delete_outbox(name: str, request: Request, token: str | None = None):
        _require_auth(request, token)
        _folder_file(app.state.files_dir / "Giden", name).unlink()
        return {"ok": True}

    def _outbox() -> Path:
        outbox = app.state.files_dir / "Giden"
        outbox.mkdir(parents=True, exist_ok=True)
        return outbox

    @app.get("/api/files")
    def list_files(request: Request, token: str | None = None):
        _require_auth(request, token)
        outbox = _outbox()
        files = sorted((p for p in outbox.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
        return {"dir": str(outbox), "files": [{"name": p.name, "size": p.stat().st_size} for p in files[:200]]}

    @app.get("/api/files/{name}")
    def download_file(name: str, request: Request, token: str | None = None):
        _require_auth(request, token)
        outbox = _outbox().resolve()
        path = (outbox / name).resolve()
        if path.parent != outbox or not path.is_file():
            raise HTTPException(status_code=404, detail="not found")
        return FileResponse(path, filename=path.name)

    _SOUND_EXTENSIONS = {"audio/wav": "wav", "audio/x-wav": "wav", "audio/wave": "wav"}
    _MAX_SOUND_BYTES = 10 * 1024 * 1024

    @app.post("/api/sound/upload")
    async def upload_sound(request: Request, file: UploadFile, token: str | None = None):
        _require_auth(request, token)
        extension = _SOUND_EXTENSIONS.get(file.content_type)
        if extension is None:
            raise HTTPException(status_code=415, detail="sadece WAV destekleniyor")

        content = await file.read(_MAX_SOUND_BYTES + 1)
        if len(content) > _MAX_SOUND_BYTES:
            raise HTTPException(status_code=413, detail="dosya cok buyuk (max 10MB)")

        sounds_dir = app.state.config_path.parent / "sounds"
        sounds_dir.mkdir(parents=True, exist_ok=True)
        original_stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(file.filename or "ses").stem)[:40] or "ses"
        filename = f"{hashlib.sha256(content).hexdigest()[:12]}_{original_stem}.{extension}"
        (sounds_dir / filename).write_bytes(content)

        return {"file": filename, "label": file.filename or filename}

    @app.get("/api/sources/sounds")
    def get_sounds(request: Request, token: str | None = None):
        _require_auth(request, token)
        sounds_dir = app.state.config_path.parent / "sounds"
        if not sounds_dir.is_dir():
            return []
        return [{"file": p.name, "label": p.name} for p in sorted(sounds_dir.glob("*.wav"))]

    app.state.manager = ConnectionManager()
    app.state.action_context = ActionContext(
        send_hotkey=lambda keys: None,
        hold_key=lambda keys: None,
        release_key=lambda keys: None,
        launch_uri=lambda uri: None,
        voicemeeter=None,
        screenshare=None,
    )

    def _find_button(config: DeckConfig, page_name: str, button_id: str):
        for page in config.pages:
            if page.name == page_name:
                for button in page.buttons:
                    if button.id == button_id:
                        return button
        return None

    app.state.last_voicemeeter_state = {}
    # BetterDiscord bridge'inden gelen son durum (yayin/yayin sesi/kamera) -
    # sonradan baglanan telefonlara da gonderilebilsin diye saklanir
    app.state.last_discord_state = {}
    app.state.voicemeeter_client = None  # configure_runtime doldurur
    app.state.voicemeeter_backend = None
    app.state.voicemeeter_kind = "banana"  # configure_runtime doldurur
    app.state.voicemeeter_strip_indices: list[int] = []
    app.state.voicemeeter_bus_indices: list[int] = []
    app.state.voicemeeter_route_pairs: list[tuple[int, str]] = []
    app.state.volume_osd = None  # configure_runtime doldurur (main.py verirse)

    RECONNECT_INTERVAL = 5.0
    _last_reconnect_attempt = 0.0

    def _try_connect_voicemeeter(app):
        backend, client = _connect_voicemeeter(app.state.voicemeeter_kind)
        if client is None:
            return
        app.state.voicemeeter_backend = backend
        app.state.voicemeeter_client = client
        app.state.action_context.voicemeeter = client
        logger.info("voicemeeter'a sonradan baglanildi")

    async def _poll_voicemeeter():
        nonlocal _last_reconnect_attempt
        loop = asyncio.get_running_loop()
        while True:
            await asyncio.sleep(0.5)
            client = app.state.voicemeeter_client
            # Voicemeeter baslangicta kapaliysa client hep None kalirdi; burada
            # periyodik olarak yeniden baglanmayi dene (kullanici Voicemeeter'i
            # MacroDeck'ten sonra actiginda strip/bus listesi bos kalmasin diye).
            if client is None:
                now = loop.time()
                if now - _last_reconnect_attempt >= RECONNECT_INTERVAL:
                    _last_reconnect_attempt = now
                    _try_connect_voicemeeter(app)
                continue
            # bagli telefon yokken COM cagrilarini atla (bos yere CPU/COM overhead)
            if not app.state.manager.active:
                continue
            new_state = {}
            for strip_index in app.state.voicemeeter_strip_indices:
                new_state[f"strip{strip_index}_mute"] = client.get_mute_state(strip_index)
                new_state[f"strip{strip_index}_gain"] = client.get_gain_state(strip_index)
            for bus_index in app.state.voicemeeter_bus_indices:
                new_state[f"bus{bus_index}_mute"] = client.get_bus_mute_state(bus_index)
                new_state[f"bus{bus_index}_gain"] = client.get_bus_gain_state(bus_index)
            for strip_index, bus in app.state.voicemeeter_route_pairs:
                new_state[f"strip{strip_index}_route_{bus}"] = client.get_route_state(strip_index, bus)
            diff = compute_diff(app.state.last_voicemeeter_state, new_state)
            if diff:
                app.state.last_voicemeeter_state.update(diff)
                await app.state.manager.broadcast({"type": "state", "data": diff})

    async def _poll_clipboard():
        clip = app.state.clipboard
        last_seq = None
        while True:
            await asyncio.sleep(0.15)
            if not app.state.manager.active:
                continue
            seq = clip.clipboard_seq()
            if seq == last_seq:
                continue
            text = clip.get_clipboard_text()
            if text is None:  # pano mesgul, sonraki turda tekrar dene
                continue
            last_seq = seq
            if text and text != app.state.clipboard_last:
                app.state.clipboard_last = text
                await app.state.manager.broadcast({"type": "clipboard", "text": text[:CLIPBOARD_MAX]})

    @app.on_event("startup")
    async def _start_poller():
        asyncio.create_task(_poll_voicemeeter())
        asyncio.create_task(_poll_clipboard())

    async def _admit(websocket: WebSocket, token: str) -> bool:
        client_ip = websocket.client.host if websocket.client else "unknown"
        result = _authorize(client_ip, websocket.headers.get("origin"), token)
        if result == AUTH_RATE_LIMITED:
            await websocket.close(code=4429)
            return False
        if result != AUTH_OK:
            await websocket.close(code=4403)
            return False
        return True

    @app.get("/api/monitors")
    def pc_monitors(request: Request, token: str | None = None):
        _require_auth(request, token)
        return {"monitors": [
            {"index": i, "width": r[2] - r[0], "height": r[3] - r[1], "primary": i == 0}
            for i, r in enumerate(app.state.monitors())
        ]}

    @app.websocket("/ws/screen")
    async def screen_endpoint(
        websocket: WebSocket, token: str, monitor: int = 0, width: int = screen.DEFAULT_WIDTH, follow: int = 0
    ):
        if not await _admit(websocket, token):
            return
        await websocket.accept()
        screen.stream_open()
        last_info: tuple | None = None
        last_sent = 0.0
        try:
            while True:
                rects = app.state.monitors()
                x, y = app.state.cursor_pos()
                if follow:  # imlec baska monitore gecince yayin da oraya gecer
                    under = screen.monitor_at(rects, x, y)
                    if under is not None:
                        monitor = under
                frame = await asyncio.to_thread(app.state.screen_grab, monitor, width)
                await websocket.send_bytes(frame)
                # imlec konumu (yayinlanan monitore gore 0..1; disindaysa aralik disi) + hangi monitor
                idx = monitor if 0 <= monitor < len(rects) else 0
                left, top, right, bottom = rects[idx]
                info = (idx, round((x - left) / max(right - left, 1), 3), round((y - top) / max(bottom - top, 1), 3))
                now = time.monotonic()
                if info != last_info and (info[0] != (last_info or (None,))[0] or now - last_sent >= 0.03):
                    await websocket.send_json({"monitor": info[0], "cx": info[1], "cy": info[2]})
                    last_info, last_sent = info, now
                await asyncio.sleep(0)  # hiz yakalamadan gelir (dxgi 60 fps)
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            screen.stream_close()

    @app.websocket("/ws")
    async def ws_endpoint(websocket: WebSocket, token: str):
        client_ip = websocket.client.host if websocket.client else "unknown"
        if not await _admit(websocket, token):
            return

        await app.state.manager.connect(websocket)
        # state sadece degisince yayinlaniyor; yeni baglanan telefon mevcut
        # toggle durumlarini (mute, yayin, yayin sesi, kamera) hemen gormeli
        snapshot = {**app.state.last_voicemeeter_state, **app.state.last_discord_state}
        if snapshot:
            await websocket.send_json({"type": "state", "data": snapshot})
        try:
            current = app.state.clipboard.get_clipboard_text()
            if current:
                app.state.clipboard_last = current
                await websocket.send_json({"type": "clipboard", "text": current[:CLIPBOARD_MAX]})
        except Exception as e:
            logger.debug(f"clipboard snapshot failed: {e}")
        try:
            while True:
                msg = await websocket.receive_json()

                if isinstance(msg, dict) and msg.get("type") == "clipboard":
                    text = msg.get("text")
                    if isinstance(text, str) and text:
                        text = text[:CLIPBOARD_MAX]
                        app.state.clipboard_last = text  # poller geri yankilamasin
                        try:
                            app.state.clipboard.set_clipboard_text(text)
                        except Exception as e:
                            logger.error(f"clipboard write failed: {e}")
                    continue

                if isinstance(msg, dict) and msg.get("type") == "input":
                    try:
                        app.state.input_handler(msg)
                    except Exception as e:
                        logger.debug(f"Bad input message from {client_ip}: {e}")
                    continue

                # Validate message shape
                if not isinstance(msg, dict) or "page" not in msg or "button_id" not in msg:
                    logger.debug(f"Malformed message from {client_ip}: {msg}")
                    continue

                try:
                    config = load_config(app.state.config_path)
                    button = _find_button(config, msg["page"], msg["button_id"])
                    if button is None:
                        continue
                    params = dict(button.params)
                    if "value" in msg:
                        params["value"] = msg["value"]
                    dispatch(button.action, params, app.state.action_context, msg.get("event", "press"))
                except Exception as e:
                    logger.error(f"Error dispatching action: {e}")
                    continue
        except WebSocketDisconnect:
            pass
        finally:
            app.state.manager.disconnect(websocket)
            # surukle sirasinda baglanti kopsa fare tusu basili kalmasin
            try:
                app.state.input_handler({"type": "input", "kind": "button", "button": "left", "down": False})
            except Exception as e:
                logger.debug(f"release on disconnect failed: {e}")

    @app.websocket("/ws/discord-bridge")
    async def discord_bridge_endpoint(websocket: WebSocket, token: str):
        client_host = websocket.client.host if websocket.client else None
        if client_host not in ("127.0.0.1", "::1", "localhost"):
            await websocket.close(code=4403)
            return
        if not secrets.compare_digest(token.encode("utf-8"), app.state.bridge_token.encode("utf-8")):
            await websocket.close(code=4403)
            return

        await websocket.accept()
        app.state.discord_bridge.connect(websocket)
        logger.info("discord bridge (BetterDiscord plugin) baglandi")
        try:
            while True:
                raw = await websocket.receive_text()
                try:
                    message = json.loads(raw)
                except ValueError:
                    continue
                if message.get("type") == "state":
                    data = {k: v for k, v in message.items() if k != "type"}
                    logger.info("discord bridge state: %s", data)
                    app.state.last_discord_state.update(data)
                    await app.state.manager.broadcast({"type": "state", "data": data})
        except WebSocketDisconnect:
            pass
        finally:
            app.state.discord_bridge.disconnect(websocket)
            logger.info("discord bridge baglantisi kesildi")
            # Discord kapandi/plugin durdu: telefonda eski "acik" durumu kalmasin
            if app.state.last_discord_state:
                reset = {key: False for key in app.state.last_discord_state}
                app.state.last_discord_state = {}
                await app.state.manager.broadcast({"type": "state", "data": reset})

    web_root = get_web_root()
    app.mount("/deck", StaticFiles(directory=web_root / "deck", html=True), name="deck")
    app.mount("/configure", StaticFiles(directory=web_root / "configure", html=True), name="configure")

    return app


def _connect_voicemeeter(kind: str):
    """Voicemeeter'a baglanmayi dener; kurulu/acik degilse (None, None) doner."""
    from .voicemeeter_backend import RealVoicemeeterBackend
    from .voicemeeter_client import VoicemeeterClient

    try:
        backend = RealVoicemeeterBackend(kind=kind)
        return backend, VoicemeeterClient(backend)
    except Exception as exc:
        logger.warning(
            "voicemeeter baglanamadi, voicemeeter butonlari devre disi: %s", exc
        )
        return None, None


def configure_runtime(
    app,
    voicemeeter_kind: str = "banana",
    media_key_keyboard_module=None,
    osd=None,
) -> None:
    """Gercek OS entegrasyonlarini app.state'e baglar.

    `osd` (ekran ustu ses gostergesi) main.py tarafindan verilir; testler ve
    headless kullanim icin None birakilabilir - o zaman gosterge hic kurulmaz."""
    from . import os_bridge
    from .discord_screenshare import DiscordScreenShareController
    from .media_key_listener import MediaKeyListener

    # Voicemeeter kurulu/acik olmayabilir; bu durumda diger entegrasyonlar calismaya devam etmeli
    backend, voicemeeter_client = _connect_voicemeeter(voicemeeter_kind)

    screenshare = DiscordScreenShareController(app.state.discord_bridge)

    app.state.action_context = ActionContext(
        send_hotkey=os_bridge.send_hotkey,
        hold_key=os_bridge.hold_key,
        release_key=os_bridge.release_key,
        launch_uri=os_bridge.launch_uri,
        voicemeeter=voicemeeter_client,
        screenshare=screenshare,
        play_sound=os_bridge.play_sound,
        open_url=os_bridge.open_url,
    )
    app.state.voicemeeter_client = voicemeeter_client
    app.state.voicemeeter_backend = backend
    app.state.voicemeeter_kind = voicemeeter_kind

    current_config = load_config(app.state.config_path)
    app.state.voicemeeter_strip_indices = compute_strip_indices(current_config)
    app.state.voicemeeter_bus_indices = compute_bus_indices(current_config)
    app.state.voicemeeter_route_pairs = compute_route_pairs(current_config)

    app.state.volume_osd = osd

    listener_kwargs = {}
    if media_key_keyboard_module is not None:
        listener_kwargs["keyboard_module"] = media_key_keyboard_module
    media_key_listener = MediaKeyListener(
        get_client=lambda: app.state.voicemeeter_client,
        get_config=lambda: load_config(app.state.config_path),
        osd=osd,
        **listener_kwargs,
    )
    media_key_listener.start()
    app.state.media_key_listener = media_key_listener
