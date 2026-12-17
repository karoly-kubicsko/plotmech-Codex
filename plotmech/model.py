"""Portable workbook format shared by the Qt and SwiftUI applications."""
import json
import math
import re
from pathlib import Path

# CSS named colours, with the original plot2-cont2 palette taking precedence.
_PALETTE = {
    "aliceblue": "f0f8ff",
    "antiquewhite": "faebd7",
    "aqua": "00ffff",
    "aquamarine": "7fffd4",
    "azure": "f0ffff",
    "b": "000000",
    "beige": "cdc0b7",
    "bisque": "ffe4c4",
    "bl": "007399",
    "black": "000000",
    "blanchedalmond": "ffebcd",
    "blue": "0000ff",
    "blueviolet": "8a2be2",
    "brown": "a52a2a",
    "burlywood": "deb887",
    "cadetblue": "5f9ea0",
    "chartreuse": "7fff00",
    "chocolate": "d2691e",
    "coral": "f57782",
    "cornflowerblue": "6495ed",
    "cornsilk": "fff8dc",
    "crimson": "dc143c",
    "crimson_red": "cf3239",
    "cyan": "00ffff",
    "dark_blue": "1b538d",
    "dark_pink": "b32e59",
    "darkblue": "00008b",
    "darkcyan": "008b8b",
    "darkgoldenrod": "b8860b",
    "darkgray": "a9a9a9",
    "darkgreen": "006400",
    "darkgrey": "a9a9a9",
    "darkkhaki": "bdb76b",
    "darkmagenta": "8b008b",
    "darkolivegreen": "556b2f",
    "darkorange": "ff8c00",
    "darkorchid": "9932cc",
    "darkred": "8b0000",
    "darksalmon": "e9967a",
    "darkseagreen": "8fbc8f",
    "darkslateblue": "483d8b",
    "darkslategray": "2f4f4f",
    "darkslategrey": "2f4f4f",
    "darkturquoise": "00ced1",
    "darkviolet": "9400d3",
    "deep_purple": "7f012e",
    "deeppink": "ff1493",
    "deepskyblue": "00bfff",
    "dimgray": "696969",
    "dimgrey": "696969",
    "dodgerblue": "1e90ff",
    "firebrick": "b22222",
    "floralwhite": "fffaf0",
    "forestgreen": "228b22",
    "fuchsia": "ff00ff",
    "gainsboro": "dcdcdc",
    "ghostwhite": "f8f8ff",
    "gold": "ffd700",
    "goldenrod": "daa520",
    "gray": "808080",
    "gray1": "bdbdbd",
    "gray2": "969696",
    "gray3": "737373",
    "gray4": "525252",
    "gray5": "252525",
    "green": "009933",
    "greenyellow": "adff2f",
    "grey": "808080",
    "honeydew": "f0fff0",
    "hotpink": "ff69b4",
    "indianred": "cd5c5c",
    "indigo": "4b0082",
    "ivory": "fffff0",
    "khaki": "f0e68c",
    "lavender": "e6e6fa",
    "lavenderblush": "fff0f5",
    "lawngreen": "7cfc00",
    "lemonchiffon": "fffacd",
    "light_cyan": "0f8ccf",
    "light_purple": "f985af",
    "lightblue": "add8e6",
    "lightcoral": "f08080",
    "lightcyan": "e0ffff",
    "lightgoldenrodyellow": "fafad2",
    "lightgray": "d3d3d3",
    "lightgreen": "90ee90",
    "lightgrey": "d3d3d3",
    "lightpink": "ffb6c1",
    "lightsalmon": "ffa07a",
    "lightseagreen": "20b2aa",
    "lightskyblue": "87cefa",
    "lightslategray": "778899",
    "lightslategrey": "778899",
    "lightsteelblue": "b0c4de",
    "lightyellow": "ffffe0",
    "lime": "aece69",
    "limegreen": "32cd32",
    "linen": "faf0e6",
    "magenta": "ff00ff",
    "maroon": "800000",
    "mediumaquamarine": "66cdaa",
    "mediumblue": "0000cd",
    "mediumorchid": "ba55d3",
    "mediumpurple": "9370db",
    "mediumseagreen": "3cb371",
    "mediumslateblue": "7b68ee",
    "mediumspringgreen": "00fa9a",
    "mediumturquoise": "48d1cc",
    "mediumvioletred": "c71585",
    "midnightblue": "191970",
    "mintcream": "f5fffa",
    "mistyrose": "ffe4e1",
    "moccasin": "ffe4b5",
    "muted_gray": "999088",
    "navajowhite": "ffdead",
    "navy": "000080",
    "nblue": "193198",
    "oldlace": "fdf5e6",
    "olive": "808000",
    "olive_green": "77983d",
    "olivedrab": "6b8e23",
    "orange": "ffa500",
    "orangered": "ff4500",
    "orchid": "da70d6",
    "palegoldenrod": "eee8aa",
    "palegreen": "98fb98",
    "paleturquoise": "afeeee",
    "palevioletred": "db7093",
    "papayawhip": "ffefd5",
    "peachpuff": "ffdab9",
    "peru": "cd853f",
    "pink": "ffc0cb",
    "plum": "dda0dd",
    "powderblue": "b0e0e6",
    "purple": "800080",
    "rebeccapurple": "663399",
    "red": "cc0000",
    "rose_pink": "e86390",
    "rosybrown": "bc8f8f",
    "royalblue": "4169e1",
    "saddlebrown": "8b4513",
    "salmon": "fa8072",
    "sandybrown": "f4a460",
    "seagreen": "2e8b57",
    "seashell": "fff5ee",
    "sienna": "a0522d",
    "silver": "c0c0c0",
    "sky_blue": "8dd4e6",
    "skyblue": "87ceeb",
    "slateblue": "6a5acd",
    "slategray": "708090",
    "slategrey": "708090",
    "snow": "fffafa",
    "springgreen": "00ff7f",
    "steelblue": "4682b4",
    "tan": "d2b48c",
    "teal": "008080",
    "thistle": "d8bfd8",
    "tomato": "ff6347",
    "turquoise": "40e0d0",
    "violet": "ee82ee",
    "wheat": "f5deb3",
    "white": "ffffff",
    "whitesmoke": "f5f5f5",
    "yellow": "ffbf00",
    "yellowgreen": "9acd32",
}
COLORS = {name: tuple(bytes.fromhex(value)) for name, value in _PALETTE.items()}
_DEFAULTS = ("red", "green", "light_cyan", "dark_pink", "Nblue", "olive_green", "yellow", "deep_purple")
SETTINGS = dict(width=0, height=19, font=11, line=3, decimals=1,
                ymin=None, ymax=None, labels=True, values=True)


def parse_color(text: str) -> tuple[int, int, int]:
    name = text.strip().casefold()
    if name in COLORS:
        return COLORS[name]
    if re.fullmatch(r"#[a-f0-9]{6}", name):
        return tuple(bytes.fromhex(name[1:]))
    if name.startswith("rgb(") and name.endswith(")"):
        name = name[4:-1].strip()
    if re.fullmatch(r"[0-9]{1,3}(?:\s*,\s*[0-9]{1,3}){2}", name):
        color = tuple(int(v) for v in name.split(","))
        if max(color) <= 255:
            return color
    raise ValueError(f"Unknown colour {text!r}. Use a name, #RRGGBB or R,G,B (0–255).")


def default_color(index):
    return _DEFAULTS[index % len(_DEFAULTS)]


def column_name(index):
    result = ""
    while index >= 0:
        index, letter = divmod(index, 26)
        result = chr(65 + letter) + result
        index -= 1
    return result


def auto_label(level, count):
    if level == 0:
        return "RC"
    if level == count - 1:
        return "PC"
    return f"TS{(level + 1) // 2}" if level % 2 else f"I{level // 2}"


def new_sheet(name="Sheet 1"):
    return {"name": name, "cells": [["red", "Path 0"], ["", "0.0"]] +
            [["", ""] for _ in range(18)], "mode": "generated",
            "source": "", "settings": SETTINGS.copy()}


def validate_settings(settings):
    if not isinstance(settings, dict):
        raise ValueError("Invalid plot settings.")
    for key in ("labels", "values"):
        if not isinstance(settings.get(key, True), bool):
            raise ValueError(f"Expected a toggle for {key}.")
    for key, low, high in (("width", 5, 200), ("height", 5, 100),
                           ("font", 6, 24), ("line", 0.1, 12),
                           ("decimals", 0, 6), ("ymin", -math.inf, math.inf),
                           ("ymax", -math.inf, math.inf)):
        value = settings.get(key, SETTINGS[key])
        if key in ("ymin", "ymax") and value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"Expected a number for {key}.")
        if key == "width" and value == 0:
            continue
        if not low <= value <= high or (key == "decimals" and type(value) is not int):
            raise ValueError(f"Invalid {key}. Use a value from {low} to {high}.")


def validate_sheet(sheet):
    if not isinstance(sheet, dict) or not isinstance(sheet.get("name"), str) or not sheet["name"].strip():
        raise ValueError("Each sheet needs a name.")
    cells = sheet.get("cells")
    if (not isinstance(cells, list) or len(cells) < 2 or not isinstance(cells[0], list)
            or not cells[0] or len(cells[0]) % 2 or any(
                not isinstance(row, list) or len(row) != len(cells[0])
                or any(not isinstance(value, str) for value in row) for row in cells)):
        raise ValueError("Each row needs a label and energy column for every path.")
    if sheet.get("mode") not in ("generated", "linked", "manual") or not isinstance(sheet.get("source"), str):
        raise ValueError("Invalid LaTeX mode or source.")
    validate_settings(sheet.get("settings", {}))


def read_book(path):
    book = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(book, dict) or book.get("version") != 1:
        raise ValueError("Expected a PlotMech version 1 workbook.")
    sheets = book.get("sheets")
    if not isinstance(sheets, list) or not sheets:
        raise ValueError("This workbook has no worksheets.")
    for sheet in sheets:
        validate_sheet(sheet)
        sheet["settings"] = {**SETTINGS, **sheet.get("settings", {})}
    return sheets
