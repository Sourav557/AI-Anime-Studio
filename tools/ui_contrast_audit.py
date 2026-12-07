"""WCAG contrast evidence for the UI palette."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui.theme.tokens import TOKENS


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[index:index + 2], 16) for index in (0, 2, 4))


def _luminance(value: str) -> float:
    channels = []
    for channel in _rgb(value):
        ratio = channel / 255
        channels.append(ratio / 12.92 if ratio <= 0.03928
                        else ((ratio + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(first: str, second: str) -> float:
    a = _luminance(first)
    b = _luminance(second)
    high, low = max(a, b), min(a, b)
    return round((high + 0.05) / (low + 0.05), 2)


def main() -> int:
    report = {}
    for theme in ("dark", "light"):
        tokens = TOKENS[theme]
        pairs = {
            "primary_on_panel": (tokens["text"], tokens["panel"]),
            "secondary_on_panel": (tokens["muted"], tokens["panel"]),
            "accent_on_panel": (tokens["accent_text"], tokens["panel"]),
            "primary_on_background": (tokens["text"], tokens["background"]),
            "muted_on_background": (tokens["muted"], tokens["background"]),
        }
        report[theme] = {
            name: {"ratio": contrast(fg, bg), "fg": fg, "bg": bg,
                   "body_aa": contrast(fg, bg) >= 4.5,
                   "ui_aa": contrast(fg, bg) >= 3.0}
            for name, (fg, bg) in pairs.items()
        }
    os.makedirs("acceptance", exist_ok=True)
    with open("acceptance/ui_contrast.json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
