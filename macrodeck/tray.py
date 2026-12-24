# macrodeck/tray.py
from __future__ import annotations

import logging
import threading

import pystray
from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)


def _make_icon_image():
    # uygulama logosu: yesil kare + 2x2 beyaz izgara (iOS/configurator ile ayni)
    image = Image.new("RGB", (64, 64), (60, 154, 68))
    draw = ImageDraw.Draw(image)
    for x in (16, 35):
        for y in (16, 35):
            draw.rounded_rectangle((x, y, x + 13, y + 13), radius=3, fill="white")
    return image


def _wiz_menu() -> pystray.Menu | None:
    """Isiklar alt menusu: wiz.json yoksa hic gosterilmez. Hata (ampul kapali/prizde degil)
    tray thread'ini dusurmesin diye loglanir."""
    from .actions import wiz

    bulbs = [b for b in wiz.bulbs() if b.get("tray", True)]  # wiz.json'da "tray": false olanlar menude yok
    if not bulbs:
        return None

    def run(fn, *args):
        def _call():
            try:
                fn(*args)
            except Exception as exc:  # noqa: BLE001
                logger.warning("wiz komutu basarisiz: %s", exc)
        return lambda: threading.Thread(target=_call, daemon=True).start()

    def bulb_menu(ips):
        return pystray.Menu(
            pystray.MenuItem("Aç / Kapat", run(wiz.toggle, ips)),
            *(pystray.MenuItem(f"Parlaklık %{d}", run(wiz.set_brightness, d, ips)) for d in (25, 50, 75, 100)),
        )

    if len(bulbs) == 1:  # tek ampul: ara menu yok, Isiklar > Ac/Kapat
        return bulb_menu([bulbs[0]["ip"]])
    items = [pystray.MenuItem("Tümü", bulb_menu([b["ip"] for b in bulbs]))]
    for b in bulbs:
        label = f"{b['name']} ({b['room']})" if b.get("room") else b["name"]
        items.append(pystray.MenuItem(label, bulb_menu([b["ip"]])))
    return pystray.Menu(*items)


def start_tray(on_open_configurator, on_quit, on_check_updates) -> pystray.Icon:
    """Tray icon'u kendi thread'inde baslatir ve icon nesnesini doner.

    `on_open_configurator` sadece pencere olusturmali; GUI dongusu (webview.start)
    main thread'de bir kez calisir. `on_quit(icon)` tum kapatma islerinden sorumlu.
    `on_check_updates()` manuel guncelleme kontrolunu tetikler.

    "Configurator Aç" `default=True` ile isaretli: pystray'in Windows backend'i
    tray ikonuna sol tiklandiginda (sag tikla acilan menu degil) varsayilan
    ogeyi calistirir - boylece ikona tiklamak da Configurator'u acar.
    """
    wiz_menu = _wiz_menu()
    icon = pystray.Icon(
        "macrodeck",
        _make_icon_image(),
        "MacroDeck",
        menu=pystray.Menu(
            pystray.MenuItem("Configurator Aç", lambda: on_open_configurator(), default=True),
            *([pystray.MenuItem("Işıklar", wiz_menu)] if wiz_menu else []),
            pystray.MenuItem("Güncellemeleri Kontrol Et", lambda: on_check_updates()),
            pystray.MenuItem("Çıkış", lambda: on_quit(icon)),
        ),
    )
    threading.Thread(target=icon.run, daemon=True).start()
    return icon
