"""Deterministic art direction derived from the active curatorial plan."""

import colorsys
import hashlib


def create_exhibition_themes(spec):
    """Return one visual profile per room, seeded by this exhibition's narrative."""
    exhibition_key = "\n".join(
        (
            spec["title"],
            spec["thesis"],
            spec["source"]["plan_sha256"],
        )
    )
    return {
        room["id"]: _room_theme(exhibition_key, room, index)
        for index, room in enumerate(spec["rooms"])
    }


def _room_theme(exhibition_key, room, index):
    atmosphere = room["atmosphere"]
    digest = hashlib.sha256(
        (
            f"{exhibition_key}\n{room['title']}\n{atmosphere['mood']}\n"
            f"{atmosphere['light_temperature']}\n{atmosphere['ambient_brightness']}"
        ).encode()
    ).digest()
    seed = int.from_bytes(digest[:8], "big")
    temperature = atmosphere["light_temperature"]
    mood = atmosphere["mood"]
    hue = _base_hue(temperature, mood, digest[8] / 255)
    saturation, value = {
        "open_daylight": (0.11, 0.70),
        "neutral": (0.16, 0.48),
        "subdued": (0.32, 0.25),
        "dramatic": (0.42, 0.19),
    }[mood]
    brightness = atmosphere["ambient_brightness"]
    value = min(0.78, max(0.16, value * (0.78 + brightness * 0.34)))
    form = {
        "open_daylight": "radial",
        "subdued": "wave",
        "neutral": "radial" if seed % 2 == 0 else "wave",
        "dramatic": "wave" if seed % 3 == 0 else "radial",
    }[mood]
    glow_hue = {"warm": 0.055, "neutral": hue, "cool": 0.61}[temperature]
    return {
        "seed": seed,
        "form": form,
        "element_count": 6 + seed % 3,
        "phase": (digest[9] / 255) * 6.283185307179586,
        "wall_color": (*colorsys.hsv_to_rgb(hue, saturation, value), 1),
        "panel_color": (
            *colorsys.hsv_to_rgb(hue, min(saturation + 0.14, 0.58), value * 0.48),
            1,
        ),
        "metal_color": (
            *colorsys.hsv_to_rgb((hue - 0.035) % 1, 0.72, 0.34 + 0.04 * (index % 2)),
            1,
        ),
        "glow_color": (*colorsys.hsv_to_rgb(glow_hue, 0.82, 0.86), 1),
        "glow_strength": 0.62 + 0.34 * brightness,
    }


def _base_hue(temperature, mood, variation):
    if temperature == "warm":
        return 0.055 + variation * 0.035
    if temperature == "cool":
        return 0.56 + variation * 0.09
    if mood == "open_daylight":
        return 0.075 + variation * 0.055
    return variation
