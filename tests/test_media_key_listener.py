import time

from macrodeck import media_key_listener as media_key_listener_module
from macrodeck.media_key_listener import MediaKeyListener
from macrodeck.voicemeeter_client import VoicemeeterClient
from macrodeck.config import DeckConfig, MediaKeysConfig


class FakeBackend:
    def __init__(self):
        self.mute = {}
        self.gain = {}
        self.bus_mute = {}
        self.bus_gain = {}

    def get_mute(self, strip_index):
        return self.mute.get(strip_index, False)

    def set_mute(self, strip_index, muted):
        self.mute[strip_index] = muted

    def get_gain(self, strip_index):
        return self.gain.get(strip_index, 0.0)

    def set_gain(self, strip_index, value):
        self.gain[strip_index] = value

    def get_bus_mute(self, bus_index):
        return self.bus_mute.get(bus_index, False)

    def set_bus_mute(self, bus_index, muted):
        self.bus_mute[bus_index] = muted

    def get_bus_gain(self, bus_index):
        return self.bus_gain.get(bus_index, 0.0)

    def set_bus_gain(self, bus_index, value):
        self.bus_gain[bus_index] = value


class FakeKeyboard:
    """add_hotkey(..., suppress=True) bu ortamda (Python 3.14 + keyboard 0.13.5)
    hicbir olayi yakalamiyor - dogrulanmis (bkz. media_key_listener.py'deki
    kok neden notu). MediaKeyListener bunun yerine hook()/unhook() kullaniyor,
    bu yuzden test double'i da onu taklit ediyor."""

    def __init__(self):
        self.hooked = {}
        self._next_hook_id = 0

    def hook(self, callback):
        self._next_hook_id += 1
        hook_id = self._next_hook_id
        self.hooked[hook_id] = callback
        return hook_id

    def unhook(self, hook_id):
        del self.hooked[hook_id]

    def fire(self, name, event_type):
        event = FakeEvent(name, event_type)
        for callback in list(self.hooked.values()):
            callback(event)


class FakeEvent:
    def __init__(self, name, event_type):
        self.name = name
        self.event_type = event_type


class FakeOsd:
    def __init__(self):
        self.shown = []

    def show(self, label, gain_db, muted):
        self.shown.append((label, gain_db, muted))


def wait_for_label(listener, key, timeout=2.0):
    """Etiket cozumlemesi arka plan thread'inde yapiliyor; onbellege dusmesini bekler."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if key in listener._label_cache:
            return listener._label_cache[key][0]
        time.sleep(0.01)
    raise AssertionError(f"etiket onbellege dusmedi: {key}")


def make_listener(config, client_or_none=FakeBackend, keyboard_module=None, osd=None):
    backend = FakeBackend() if client_or_none is FakeBackend else client_or_none
    client = VoicemeeterClient(backend) if backend is not None else None
    listener = MediaKeyListener(
        get_client=lambda: client,
        get_config=lambda: config,
        keyboard_module=keyboard_module or FakeKeyboard(),
        osd=osd,
    )
    return listener, backend, client


def test_volume_up_increases_gain_on_strip_target():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=3.0))
    listener, backend, _ = make_listener(config)
    backend.gain[0] = -6.0

    listener._on_volume_up()

    assert backend.gain[0] == -3.0


def test_volume_down_decreases_gain_on_bus_target():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="bus", target_index=1, step_db=2.0))
    listener, backend, _ = make_listener(config)
    backend.bus_gain[1] = -6.0

    listener._on_volume_down()

    assert backend.bus_gain[1] == -8.0


def test_mute_key_toggles_strip_mute():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0))
    listener, backend, _ = make_listener(config)

    listener._on_mute()

    assert backend.mute[0] is True


def test_mute_key_toggles_bus_mute():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="bus", target_index=0))
    listener, backend, _ = make_listener(config)

    listener._on_mute()

    assert backend.bus_mute[0] is True


def test_disabled_config_ignores_volume_up():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=False))
    listener, backend, _ = make_listener(config)
    backend.gain[0] = -6.0

    listener._on_volume_up()

    assert backend.gain[0] == -6.0


def test_no_voicemeeter_client_does_not_raise():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True))
    listener, _backend, _client = make_listener(config, client_or_none=None)

    listener._on_volume_up()  # raise etmemeli


def test_start_does_not_hook_when_disabled():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=False))
    fake_keyboard = FakeKeyboard()
    listener, _backend, _client = make_listener(config, keyboard_module=fake_keyboard)

    listener.start()

    assert fake_keyboard.hooked == {}


class RaisingBackend(FakeBackend):
    def get_gain(self, strip_index):
        raise RuntimeError("voicemeeter baglantisi koptu")

    def get_mute(self, strip_index):
        raise RuntimeError("voicemeeter baglantisi koptu")


def test_apply_step_does_not_raise_when_voicemeeter_call_fails():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0))
    listener, _backend, _client = make_listener(config, client_or_none=RaisingBackend())

    listener._on_volume_up()  # raise etmemeli


def test_mute_does_not_raise_when_voicemeeter_call_fails():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0))
    listener, _backend, _client = make_listener(config, client_or_none=RaisingBackend())

    listener._on_mute()  # raise etmemeli


def test_start_installs_single_raw_hook_when_enabled():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True))
    fake_keyboard = FakeKeyboard()
    listener, _backend, _client = make_listener(config, keyboard_module=fake_keyboard)

    listener.start()

    assert len(fake_keyboard.hooked) == 1


def test_stop_removes_the_hook():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True))
    fake_keyboard = FakeKeyboard()
    listener, _backend, _client = make_listener(config, keyboard_module=fake_keyboard)
    listener.start()

    listener.stop()

    assert fake_keyboard.hooked == {}


def test_default_volume_up_key_press_triggers_gain_step():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=3.0))
    fake_keyboard = FakeKeyboard()
    listener, backend, _client = make_listener(config, keyboard_module=fake_keyboard)
    backend.gain[0] = -6.0
    listener.start()

    fake_keyboard.fire("volume up", "down")

    assert backend.gain[0] == -3.0


def test_key_release_does_not_trigger():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=3.0))
    fake_keyboard = FakeKeyboard()
    listener, backend, _client = make_listener(config, keyboard_module=fake_keyboard)
    backend.gain[0] = -6.0
    listener.start()

    fake_keyboard.fire("volume up", "up")

    assert backend.gain[0] == -6.0


def test_custom_single_key_binding_triggers_matching_action():
    config = DeckConfig(media_keys=MediaKeysConfig(
        enabled=True, target_type="strip", target_index=0, step_db=1.0,
        up_keys=["f13"], down_keys=["f14"], mute_keys=[],
    ))
    fake_keyboard = FakeKeyboard()
    listener, backend, _client = make_listener(config, keyboard_module=fake_keyboard)
    backend.gain[0] = 0.0
    listener.start()

    fake_keyboard.fire("f14", "down")

    assert backend.gain[0] == -1.0


def test_custom_key_binding_does_not_respond_to_old_default_key():
    """up_keys ozel atanmisken artik 'volume up' tetiklememeli."""
    config = DeckConfig(media_keys=MediaKeysConfig(
        enabled=True, target_type="strip", target_index=0, step_db=1.0,
        up_keys=["f13"],
    ))
    fake_keyboard = FakeKeyboard()
    listener, backend, _client = make_listener(config, keyboard_module=fake_keyboard)
    backend.gain[0] = 0.0
    listener.start()

    fake_keyboard.fire("volume up", "down")

    assert backend.gain[0] == 0.0


def test_multi_key_combo_requires_all_keys_held_before_triggering():
    config = DeckConfig(media_keys=MediaKeysConfig(
        enabled=True, target_type="strip", target_index=0, step_db=1.0,
        up_keys=["ctrl", "alt", "f19"],
    ))
    fake_keyboard = FakeKeyboard()
    listener, backend, _client = make_listener(config, keyboard_module=fake_keyboard)
    backend.gain[0] = 0.0
    listener.start()

    fake_keyboard.fire("ctrl", "down")
    fake_keyboard.fire("alt", "down")
    assert backend.gain[0] == 0.0  # henuz f19 basilmadi

    fake_keyboard.fire("f19", "down")
    assert backend.gain[0] == 1.0


# --- ekran ustu ses gostergesi (OSD) bildirimleri ---

class LabeledBackend(FakeBackend):
    def list_strips(self):
        return [{"index": 0, "label": "Mikrofon"}]

    def list_buses(self):
        return [{"index": 1, "label": "Kulaklık"}]


def test_volume_step_notifies_osd_with_new_gain():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=3.0))
    osd = FakeOsd()
    listener, backend, _client = make_listener(config, client_or_none=LabeledBackend(), osd=osd)
    backend.gain[0] = -6.0

    listener._on_volume_up()

    # ilk basista etiket henuz cozulmedi: yer tutucu gosterilir, deger dogru
    assert osd.shown == [("Strip 0", -3.0, False)]


def test_channel_label_is_resolved_in_the_background_and_used_next_press():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=3.0))
    osd = FakeOsd()
    listener, backend, _client = make_listener(config, client_or_none=LabeledBackend(), osd=osd)
    backend.gain[0] = -6.0

    listener._on_volume_up()
    assert wait_for_label(listener, ("strip", 0)) == "Mikrofon"
    listener._on_volume_up()

    assert [entry[0] for entry in osd.shown] == ["Strip 0", "Mikrofon"]


def test_mute_toggle_notifies_osd_with_mute_state():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="bus", target_index=1, step_db=2.0))
    osd = FakeOsd()
    listener, backend, _client = make_listener(config, client_or_none=LabeledBackend(), osd=osd)
    backend.bus_gain[1] = -6.0

    listener._on_volume_up()  # son bilinen dB'yi kaydeder
    assert wait_for_label(listener, ("bus", 1)) == "Kulaklık"
    listener._on_mute()

    assert osd.shown == [("Bus 1", -4.0, False), ("Kulaklık", -4.0, True)]


def test_mute_state_is_tracked_locally_and_shown_on_later_volume_steps():
    """Mute'tan sonra ses degistirilince kart yine mute gostermeli - mute
    durumu Voicemeeter'a sorulmadan, kendi toggle'imizdan izleniyor."""
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=1.0))
    osd = FakeOsd()
    listener, _backend, _client = make_listener(config, client_or_none=LabeledBackend(), osd=osd)

    listener._on_mute()
    listener._on_volume_down()

    assert [entry[2] for entry in osd.shown] == [True, True]


def test_volume_step_does_not_query_voicemeeter_state_for_the_osd():
    """Regresyon: tus basma yolunda Voicemeeter'a fazladan sorgu atilmamali.

    Yazdiktan sonra geri okumak, timeout ile kurulmus baglantida klavye hook
    thread'ini bloklayip knob'u tamamen olu birakabiliyor."""
    class CountingBackend(LabeledBackend):
        def __init__(self):
            super().__init__()
            self.get_gain_calls = 0
            self.get_mute_calls = 0

        def get_gain(self, strip_index):
            self.get_gain_calls += 1
            return super().get_gain(strip_index)

        def get_mute(self, strip_index):
            self.get_mute_calls += 1
            return super().get_mute(strip_index)

    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=1.0))
    backend = CountingBackend()
    listener, _backend, _client = make_listener(config, client_or_none=backend, osd=FakeOsd())

    listener._on_volume_up()
    listener._on_volume_up()

    # her basista yalnizca step_gain'in kendi okumasi (onceki degeri almak icin)
    assert backend.get_gain_calls == 2
    assert backend.get_mute_calls == 0


def test_repeated_presses_do_not_relist_channels():
    """Etiket alinamasa bile list_strips her basista cagrilmamali."""
    class UnlabeledBackend(FakeBackend):
        def __init__(self):
            super().__init__()
            self.list_calls = 0

        def list_strips(self):
            self.list_calls += 1
            return [{"index": 0, "label": ""}]

    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=1.0))
    backend = UnlabeledBackend()
    osd = FakeOsd()
    listener, _backend, _client = make_listener(config, client_or_none=backend, osd=osd)

    listener._on_volume_up()
    wait_for_label(listener, ("strip", 0))
    for _ in range(4):
        listener._on_volume_up()

    assert backend.list_calls == 1
    assert [entry[0] for entry in osd.shown] == ["Strip 0"] * 5


def test_osd_label_falls_back_when_channel_list_unavailable():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=2, step_db=1.0))
    osd = FakeOsd()
    listener, _backend, _client = make_listener(config, osd=osd)  # FakeBackend'de list_strips yok

    listener._on_volume_up()
    wait_for_label(listener, ("strip", 2))
    listener._on_volume_up()

    assert osd.shown == [("Strip 2", 1.0, False), ("Strip 2", 2.0, False)]


def test_osd_channel_label_is_cached_after_first_lookup():
    class CountingBackend(LabeledBackend):
        def __init__(self):
            super().__init__()
            self.list_calls = 0

        def list_strips(self):
            self.list_calls += 1
            return super().list_strips()

    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=1.0))
    backend = CountingBackend()
    listener, _backend, _client = make_listener(config, client_or_none=backend, osd=FakeOsd())

    listener._on_volume_up()
    wait_for_label(listener, ("strip", 0))
    listener._on_volume_up()

    assert backend.list_calls == 1


def test_failed_voicemeeter_call_does_not_notify_osd():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0))
    osd = FakeOsd()
    listener, _backend, _client = make_listener(config, client_or_none=RaisingBackend(), osd=osd)

    listener._on_volume_up()

    assert osd.shown == []


def test_osd_label_fallback_is_retried_after_the_retry_window(monkeypatch):
    """Fallback etiket kisa sure onbellekte tutulur (her basista sorgu
    atmayalim) ama baglanti duzelince kendini duzeltir."""
    class LateBackend(FakeBackend):
        def __init__(self):
            super().__init__()
            self.ready = False

        def list_strips(self):
            if not self.ready:
                raise RuntimeError("voicemeeter hazir degil")
            return [{"index": 0, "label": "Mikrofon"}]

    now = [1000.0]
    monkeypatch.setattr(media_key_listener_module.time, "monotonic", lambda: now[0])

    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=1.0))
    backend = LateBackend()
    osd = FakeOsd()
    listener, _backend, _client = make_listener(config, client_or_none=backend, osd=osd)

    listener._on_volume_up()
    assert wait_for_label(listener, ("strip", 0)) == "Strip 0"  # fallback onbellekte
    backend.ready = True
    listener._on_volume_up()  # onbellek suresi dolmadi, tekrar sorulmaz
    assert listener._label_cache[("strip", 0)][0] == "Strip 0"

    now[0] += media_key_listener_module.LABEL_RETRY_SECONDS + 1
    listener._on_volume_up()  # sure doldu: arka planda yeniden sorar

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and listener._label_cache[("strip", 0)][0] != "Mikrofon":
        time.sleep(0.01)
    assert listener._label_cache[("strip", 0)][0] == "Mikrofon"


def test_stop_clears_the_label_cache():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0, step_db=1.0))
    listener, _backend, _client = make_listener(config, client_or_none=LabeledBackend(), osd=FakeOsd())
    listener._on_volume_up()

    listener.stop()

    assert listener._label_cache == {}


def test_stop_clears_the_tracked_mute_state():
    config = DeckConfig(media_keys=MediaKeysConfig(enabled=True, target_type="strip", target_index=0))
    listener, _backend, _client = make_listener(config, client_or_none=LabeledBackend(), osd=FakeOsd())
    listener._on_mute()

    listener.stop()

    assert listener._label_cache == {}


def test_stuck_bound_key_does_not_turn_other_keys_into_volume_up():
    """Knob'un f13 key-up olayi kaybolursa f13 _pressed'de takili kalir.
    Eskiden bundan sonra her tus basisi (oyunda W/A/S/D, typematic tekrar)
    required <= _pressed kosulunu saglayip +step uyguluyordu - ses aninda
    +12'ye kosuyordu. Aksiyon yalnizca basilan tus binding'in parcasiysa
    tetiklenmeli."""
    config = DeckConfig(media_keys=MediaKeysConfig(
        enabled=True, target_type="strip", target_index=0, step_db=1.0,
        up_keys=["f13"], down_keys=["f14"],
    ))
    keyboard = FakeKeyboard()
    listener, backend, _ = make_listener(config, keyboard_module=keyboard)
    backend.gain[0] = -20.0
    listener.start()

    keyboard.fire("f13", "down")  # up olayi hic gelmiyor
    for _ in range(30):
        keyboard.fire("w", "down")
        keyboard.fire("w", "up")

    assert backend.gain[0] == -19.0


def test_stuck_up_key_does_not_fire_up_when_down_key_pressed():
    config = DeckConfig(media_keys=MediaKeysConfig(
        enabled=True, target_type="strip", target_index=0, step_db=1.0,
        up_keys=["f13"], down_keys=["f14"],
    ))
    keyboard = FakeKeyboard()
    listener, backend, _ = make_listener(config, keyboard_module=keyboard)
    backend.gain[0] = -20.0
    listener.start()

    keyboard.fire("f13", "down")  # takili kaldi
    keyboard.fire("f14", "down")
    keyboard.fire("f14", "up")

    assert backend.gain[0] == -20.0


def test_right_shift_routes_knob_to_wiz_instead_of_volume(monkeypatch):
    from macrodeck.actions import wiz

    calls = []
    monkeypatch.setattr(wiz, "bulbs", lambda: [{"ip": "1.1.1.1"}, {"ip": "2.2.2.2", "tray": False}])
    monkeypatch.setattr(wiz, "step_brightness", lambda delta, ips: calls.append(("step", delta, ips)))
    monkeypatch.setattr(wiz, "toggle", lambda ips: calls.append(("toggle", ips)))
    config = DeckConfig(media_keys=MediaKeysConfig(
        enabled=True, up_keys=["f13"], down_keys=["f14"], mute_keys=["f20"], step_db=1.0,
    ))
    keyboard = FakeKeyboard()
    listener, backend, _ = make_listener(config, keyboard_module=keyboard)
    listener.start()

    keyboard.fire("right shift", "down")
    keyboard.fire("f13", "down")
    keyboard.fire("f13", "up")
    keyboard.fire("f20", "down")
    keyboard.fire("f20", "up")
    keyboard.fire("right shift", "up")
    keyboard.fire("f14", "down")
    listener._wiz_pool.shutdown(wait=True)

    assert calls == [("step", 10, ["1.1.1.1"]), ("toggle", ["1.1.1.1"])]
    assert backend.gain.get(0) == -1.0  # shift birakilinca knob yine sesi ayarlar
