"""Translate Smart Life device states and commands using the panel services."""

from __future__ import annotations

import re
import unicodedata

from fastapi import HTTPException

from .api import smart_home as home

_VACUUM_ACTIONS: dict[str, home.VacuumAction] = {
    "uruchom": "start",
    "wznow": "start",
    "wstrzymaj": "pause",
    "zatrzymaj": "stop",
    "odeslij": "return_to_base",
}
_VACUUM_LABELS = {
    "start": "rozpoczęcie lub wznowienie",
    "pause": "pauza",
    "stop": "zatrzymanie",
    "return_to_base": "powrót do bazy",
}
_STATE = {
    "on": "włączone",
    "off": "wyłączone",
    "docked": "w bazie",
    "cleaning": "sprząta",
    "idle": "w gotowości",
    "paused": "wstrzymane",
    "returning": "wraca do bazy",
    "error": "zgłasza błąd",
    "unavailable": "niedostępne",
    "unknown": "brak odczytu",
    "charging": "ładuje się",
}
_OPTION_LABELS = {
    "auto": "automatyczny",
    "sleep": "nocny",
    "manual": "ręczny",
    "vacuuming": "odkurzanie",
    "mopping": "mopowanie",
    "vacuuming & mopping": "odkurzanie i mopowanie",
    "vacuuming before mopping": "odkurzanie przed mopowaniem",
}
_METRICS = {
    "pm25": "PM2.5",
    "filter_life": "Żywotność filtra",
    "filter_used": "Użycie filtra",
    "filter_left": "Pozostały czas filtra",
}
_COLORS = {
    "czerwony": (255, 0, 0),
    "zielony": (0, 255, 0),
    "niebieski": (0, 0, 255),
    "bialy": (255, 255, 255),
    "zolty": (255, 255, 0),
    "fioletowy": (128, 0, 255),
    "pomaranczowy": (255, 128, 0),
}
_KEYS: dict[str, home.RemoteKey] = {
    "gora": "up",
    "dol": "down",
    "lewo": "left",
    "prawo": "right",
    "ok": "ok",
    "wstecz": "back",
    "home": "home",
}
_DEVICE_INFLECTIONS = {
    "zyrandol": "zyrandola",
    "ambilight": "ambilightu",
    "monitoring": "monitoringu",
    "swiatla": "swiatel",
}
_ONES = "zero jeden dwa trzy cztery piec szesc siedem osiem dziewiec".split()
_TEENS = (
    "dziesiec jedenascie dwanascie trzynascie czternascie pietnascie "
    "szesnascie siedemnascie osiemnascie dziewietnascie"
).split()
_TENS = {
    word: value
    for value, word in enumerate(
        "dwadziescia trzydziesci czterdziesci piecdziesiat szescdziesiat "
        "siedemdziesiat osiemdziesiat dziewiecdziesiat".split(),
        2,
    )
}
_HUNDREDS = {
    word: value
    for value, word in enumerate(
        "sto dwiescie trzysta czterysta piecset szescset siedemset osiemset dziewiecset".split(), 1
    )
}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold().replace("ł", "l"))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(re.sub(r"\s*[-–—](?!\s*\d)\s*", " ", text).split())


def matches_device(device: home.DeviceConfig, name: str) -> bool:
    panel_name = normalize(device.name)
    aliases = {normalize(alias) for alias in device.conversation_aliases}
    aliases.add(panel_name)
    if re.fullmatch(r"\w+ka", panel_name):
        aliases.update((panel_name[:-1] + "e", panel_name[:-1] + "i"))
    first, separator, rest = panel_name.partition(" ")
    if first.endswith("cz"):
        aliases.add(first + "a" + separator + rest)
    if first in _DEVICE_INFLECTIONS:
        aliases.add(_DEVICE_INFLECTIONS[first] + separator + rest)
    if device.television is not None:
        aliases.update(("telewizor", "telewizora", "telewizorze"))
    return name in aliases


def _option_label(option: str) -> str:
    return _OPTION_LABELS.get(normalize(option), option)


def _option(requested: str, options: list[str], *, translate: bool = False) -> str:
    matches = [
        option
        for option in dict.fromkeys(options)
        if requested == normalize(option)
        or (translate and requested == normalize(_option_label(option)))
    ]
    if len(matches) != 1:
        labels = [_option_label(option) if translate else option for option in options]
        raise HTTPException(422, detail={"options": labels})
    return matches[0]


def _light_readings(light: home.LightState) -> list[str]:
    readings = []
    if light.brightness_pct is not None:
        readings.append(f"jasność {light.brightness_pct}%")
    if light.rgb is not None:
        readings.append("RGB " + ", ".join(map(str, light.rgb)))
    if light.kelvin is not None:
        readings.append(f"temperatura barwowa {light.kelvin} K")
    if light.effect:
        readings.append(f"efekt {light.effect}")
    return readings


def _measurement(name: str, measurement: home.Measurement) -> str:
    state = _STATE.get(measurement.state, measurement.state)
    unit = measurement.unit if measurement.state not in {"unavailable", "unknown"} else None
    return f"{name}: {state}" + (f" {unit}" if unit else "")


def _capabilities(device: home.DeviceConfig, observed: home.DeviceState) -> list[str]:
    settings = []
    if device.power_control:
        power = observed.television.power if observed.television else None
        if power is None or power.can_turn_on:
            settings.append("włączenie")
        if power is None or power.can_turn_off:
            settings.append("wyłączenie")
    light = observed.light
    if light and device.power_control:
        if light.brightness_supported:
            settings.append("jasność 1–100%")
        if light.rgb_supported:
            settings.append("kolor RGB")
        if light.min_kelvin is not None and light.max_kelvin is not None:
            settings.append(f"temperatura barwowa {light.min_kelvin}–{light.max_kelvin} K")
        if light.effects:
            settings.append(f"efekty ({', '.join(light.effects)})")
    mode = observed.purifier or observed.vacuum_mode
    if mode and mode.options and (device.power_control or device.vacuum_control):
        settings.append(f"tryby ({', '.join(map(_option_label, mode.options))})")
    if observed.vacuum_actions:
        actions = [_VACUUM_LABELS[action] for action in observed.vacuum_actions]
        settings.append(f"czynności odkurzacza w aktualnym stanie ({', '.join(actions)})")
    if tv := observed.television:
        if tv.volume_step:
            settings.append("głośniej i ciszej")
        if tv.muted is not None:
            settings.append("wyciszenie dźwięku")
        if tv.apps:
            settings.append(f"aplikacje ({', '.join(tv.apps)})")
        if tv.remote:
            settings.append("przyciski pilota")
        if tv.music:
            settings.append("uruchomienie muzyki")
    return settings


async def describe_device(device: home.DeviceConfig, token: str, *, capabilities: bool) -> str:
    label = f"„{device.name}”"
    async with home.home_assistant_client(token) as client:
        observed = await home.read_device(client, device)
        info = (
            await home.read_device_info(client, device)
            if device.details and not capabilities
            else None
        )
    if capabilities:
        settings = _capabilities(device, observed)
        readable = [
            "stan urządzenia",
            *(entry.name for entry in device.details if entry.entity_id != device.vacuum_mode),
        ]
        if observed.light:
            readable.extend(("bieżące ustawienia światła",))
        if purifier := observed.purifier:
            readable.extend(("tryb", *(_METRICS[metric] for metric in purifier.measurements)))
        if observed.vacuum_mode:
            readable.append("tryb sprzątania")
        if observed.television and observed.television.muted is not None:
            readable.append("stan wyciszenia")
        return (
            f"{label}\nOdczyt: {', '.join(readable)}.\n"
            f"Sterowanie: {', '.join(settings) or 'brak dostępnych ustawień'}."
        )

    power = home.observed_power_state(observed)
    state = _STATE.get(power or observed.state, power or observed.state)
    parts = [f"Urządzenie {label}: {state}."]
    if power in {"on", "off"}:
        parts[0] = f"Urządzenie {label} jest {state}."
    if observed.light and (light_readings := _light_readings(observed.light)):
        parts.append("Oświetlenie: " + ", ".join(light_readings) + ".")
    if mode := observed.purifier or observed.vacuum_mode:
        if mode.mode:
            parts.append(f"Tryb: {_option_label(mode.mode)}.")
    if purifier := observed.purifier:
        parts.extend(
            _measurement(_METRICS[key], value) for key, value in purifier.measurements.items()
        )
    if observed.television and observed.television.muted is not None:
        parts.append(
            "Dźwięk jest wyciszony."
            if observed.television.muted
            else "Wyciszenie dźwięku jest wyłączone."
        )
    if info:
        parts.extend(
            _measurement(reading.name, reading)
            for reading in info.readings
            if reading.entity_id != device.vacuum_mode
        )
    return "\n".join(parts)


async def _apply_option(
    device: home.DeviceConfig, token: str, kind: str, value: str
) -> home.PowerResult:
    async with home.home_assistant_client(token) as client:
        observed = await home.read_device(client, device)
    if kind == "effect" and observed.light:
        option = _option(value, observed.light.effects)
        return await home.apply_light(
            device, token, home.EffectRequest(kind="effect", value=option)
        )
    if kind == "app" and observed.television:
        option = _option(value, observed.television.apps)
        return await home.apply_tv(device, token, home.AppCommand(action="app", option=option))
    if kind == "mode" and (mode := observed.purifier or observed.vacuum_mode):
        request = home.ModeRequest(mode=_option(value, mode.options, translate=True))
        setter = home.apply_purifier_mode if observed.purifier else home.apply_vacuum_mode
        return await setter(device, token, request)
    raise HTTPException(422, detail="operation_unsupported")


def _color(value: str) -> tuple[int, int, int]:
    if value in _COLORS:
        return _COLORS[value]
    if re.fullmatch(r"#[0-9a-f]{6}", value):
        return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)
    if match := re.fullmatch(r"(?:rgb )?(\d{1,3})[, ]+ *(\d{1,3})[, ]+ *(\d{1,3})", value):
        red, green, blue = match.groups()
        return int(red), int(green), int(blue)
    raise HTTPException(422, detail="invalid_color")


def _number(value: str) -> int:
    if value.isascii() and value.isdigit():
        return int(value)
    words = value.split()
    total = 0
    if words and words[0] == "tysiac":
        total, words = 1000, words[1:]
    elif (
        len(words) >= 2
        and words[0] in {*_ONES[1:], "dwie"}
        and words[1]
        in {
            "tysiac",
            "tysiace",
            "tysiecy",
        }
    ):
        total = 1000 * _ONES.index("dwa" if words[0] == "dwie" else words[0])
        words = words[2:]
    if words and words[0] in _HUNDREDS:
        total += 100 * _HUNDREDS[words.pop(0)]
    if words and words[0] in _TENS:
        total += 10 * _TENS[words.pop(0)]
    elif len(words) == 1 and words[0] in _TEENS:
        return total + 10 + _TEENS.index(words[0])
    if len(words) == 1 and words[0] in (_ONES[1:] if total else _ONES):
        return total + _ONES.index(words[0])
    if not words and total > 0:
        return total
    raise HTTPException(422, detail="invalid_number")


async def _apply(device: home.DeviceConfig, token: str, kind: str, value: str) -> home.PowerResult:
    if kind in {"effect", "app", "mode"}:
        return await _apply_option(device, token, kind, value)
    if kind == "brightness":
        setting = home.BrightnessRequest(kind="brightness", value=_number(value))
        return await home.apply_light(device, token, setting)
    if kind == "temperature":
        temperature = home.TemperatureRequest(kind="temperature", value=_number(value))
        return await home.apply_light(device, token, temperature)
    if kind == "color":
        return await home.apply_light(
            device, token, home.ColorRequest(kind="rgb", value=_color(value))
        )
    if kind == "vacuum":
        return await home.apply_vacuum(
            device, token, home.VacuumRequest(action=_VACUUM_ACTIONS[value])
        )
    if kind == "volume":
        action = "volume_up" if value == "poglosnij" else "volume_down"
        return await home.apply_tv(device, token, home.VolumeCommand(action=action))
    if kind == "mute":
        return await home.apply_tv(
            device, token, home.MuteCommand(action="mute", muted=value == "wycisz")
        )
    if kind == "remote":
        return await home.apply_tv(
            device, token, home.RemoteCommand(action="remote", key=_KEYS[value])
        )
    if kind == "music":
        return await home.apply_tv(device, token, home.MusicCommand(action="music"))
    if kind in {"on", "off"}:
        return await home.apply_power(device, token, "on" if kind == "on" else "off")
    raise HTTPException(422, detail="operation_unsupported")


async def change_device(device: home.DeviceConfig, token: str, kind: str, value: str) -> str:
    home.require_device_control()
    result = await _apply(device, token, kind, value)
    label = f"„{device.name}”"
    if result.confirmed:
        verb = {"on": "Włączono", "off": "Wyłączono"}.get(kind)
        if verb:
            return f"{verb} urządzenie {label}."
        readings = _light_readings(result.device.light) if result.device.light else []
        mode = result.device.purifier or result.device.vacuum_mode
        if kind == "mode" and mode and mode.mode:
            readings = [f"tryb {_option_label(mode.mode)}"]
        if kind == "vacuum":
            readings = [_STATE.get(result.device.state, result.device.state)]
        detail = f" — {', '.join(readings)}" if readings else ""
        return f"Potwierdzono ustawienie urządzenia {label}{detail}."
    if kind in {"app", "remote", "volume", "music"}:
        return f"Home Assistant przyjął polecenie dla urządzenia {label}."
    return f"Home Assistant przyjął polecenie, ale stan urządzenia {label} nie jest potwierdzony."
