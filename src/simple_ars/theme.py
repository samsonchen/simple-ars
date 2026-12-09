"""Presenter theme: the optional `theme:` block of a question file (colors, font style, logo).

Parses and checks the block, and turns the three colors into the CSS tokens app.css and
audience.css already use. Color choices only ever give warnings; errors are for form only.
"""

from __future__ import annotations

import colorsys
import re
from dataclasses import dataclass
from pathlib import Path

THEME_KEYS = {"accent", "background", "text", "font", "logo"}
COLOR_KEYS = ("accent", "background", "text")
FONTS: dict[str, str | None] = {
    "sans": None,  # today's stacks in app.css / audience.css
    "serif": '"Iowan Old Style", "Palatino Linotype", Georgia, "Songti TC", "Noto Serif TC", PMingLiU, serif',
    "rounded": 'ui-rounded, "SF Pro Rounded", "Arial Rounded MT Bold", "Yuanti TC", "PingFang TC", '
               '"Noto Sans TC", sans-serif',
}
LOGO_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".svg")
LOGO_MAX_BYTES = 1_048_576
LOGO_WARN_BYTES = 204_800

DEFAULT_ACCENT = "#2c5ea8"
DEFAULT_BACKGROUND = "#f7f6f3"
DARK_TEXT = "#111111"
LIGHT_TEXT = "#f7f6f3"
WHITE = "#ffffff"
CORRECT_GREEN = "#2f7d60"
ERROR_RED = "#b04e2c"
DARK_BACKGROUND_LUMINANCE = 0.2

# Mix ratios from background toward text, fitted to today's default palette (app.css :root).
MIX = {
    "raised": 0.04, "track": 0.08, "hairline": 0.11, "strong": 0.24,
    "body": 0.85, "secondary": 0.67, "muted": 0.605, "faint": 0.40,
}
CARD_ON_DARK = 0.08    # dark background: cards are the background moved this far toward the text
PHONE_RAISED = 0.07    # phone --raised: card tinted this far toward the accent (today #eef3fb)
# Accent lighter/darker shades in HLS (lightness shift, saturation factor), fitted to today's blues.
ACCENT_LIGHT = (0.083, 0.86)   # --blue-300
ACCENT_DARK = (-0.10, 1.05)    # --blue-600

HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


@dataclass(frozen=True)
class Theme:
    accent: str | None      # normalized "#rrggbb" lowercase, None = default
    background: str | None
    text: str | None
    font: str = "sans"
    logo: Path | None = None  # absolute when the file's folder is known

    @property
    def has_colors(self) -> bool:
        return any((self.accent, self.background, self.text))


# --- color math -----------------------------------------------------------------------------

def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def _mix(a: str, b: str, t: float) -> str:
    """Linear RGB mix: t=0 gives a, t=1 gives b."""
    (r1, g1, b1), (r2, g2, b2) = _rgb(a), _rgb(b)
    return _hex((r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t))


def _shade(color: str, dl: float, sat: float) -> str:
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in _rgb(color)))
    r, g, b = colorsys.hls_to_rgb(h, min(1.0, max(0.0, l + dl)), min(1.0, s * sat))
    return _hex((r * 255, g * 255, b * 255))


def luminance(color: str) -> float:
    """WCAG relative luminance."""
    def lin(c: int) -> float:
        v = c / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in _rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio, 1.0 to 21.0."""
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _card(background: str, text: str) -> str:
    """White cards on a light background; on a dark one, the background moved toward the text."""
    return WHITE if luminance(text) < luminance(background) else _mix(background, text, CARD_ON_DARK)


def _better(on: str, *choices: str) -> str:
    return max(choices, key=lambda c: contrast(c, on))


def _looks_like(a: str, b: str) -> bool:
    """Hue within 30 degrees and HSL lightness within 0.15 (grays never match a hue)."""
    ha, la, sa = colorsys.rgb_to_hls(*(c / 255 for c in _rgb(a)))
    hb, lb, _ = colorsys.rgb_to_hls(*(c / 255 for c in _rgb(b)))
    dh = abs(ha - hb) * 360
    return sa >= 0.15 and min(dh, 360 - dh) <= 30 and abs(la - lb) <= 0.15


def _normalize(value: str) -> str:
    value = value.lower()
    if len(value) == 4:
        value = "#" + "".join(ch * 2 for ch in value[1:])
    return value


# --- effective colors -----------------------------------------------------------------------

def _colors(theme: Theme) -> tuple[str, str, str, str]:
    """(accent, background, text, on_accent) with defaults filled in."""
    accent = theme.accent or DEFAULT_ACCENT
    background = theme.background or DEFAULT_BACKGROUND
    text = theme.text or _better(background, DARK_TEXT, LIGHT_TEXT)
    return accent, background, text, _better(accent, WHITE, DARK_TEXT)


# --- parse and check ------------------------------------------------------------------------

def parse_theme(raw: object, base_dir: Path | None, has_quiz: bool) -> tuple[Theme | None, list[str], list[str]]:
    """Returns (theme, errors, warnings). An absent or empty block gives (None, [], [])."""
    if raw is None or raw == {}:
        return None, [], []
    if not isinstance(raw, dict):
        return None, ["theme: must be a mapping with accent, background, text, font or logo"], []

    errors: list[str] = []
    warnings: list[str] = []
    for key in raw:
        if key not in THEME_KEYS:
            warnings.append(f"theme: unknown key '{key}' ignored")

    colors: dict[str, str | None] = {}
    for key in COLOR_KEYS:
        colors[key] = None
        if key in raw:
            value = raw[key]
            if isinstance(value, str) and HEX_RE.match(value.strip()):
                colors[key] = _normalize(value.strip())
            else:
                errors.append(f'theme: {key} must be a quoted hex color like "{DEFAULT_ACCENT}"'
                              + (f" (got {value!r})" if value is not None else ""))

    font = "sans"
    if "font" in raw:
        value = raw["font"]
        if isinstance(value, str) and value in FONTS:
            font = value
        else:
            errors.append(f"theme: font must be one of {', '.join(FONTS)} (got {value!r})")

    logo: Path | None = None
    if "logo" in raw:
        logo, logo_errors, logo_warnings = _check_logo(raw["logo"], base_dir)
        errors += logo_errors
        warnings += logo_warnings

    if errors:
        return None, errors, warnings
    if not any(k in raw for k in THEME_KEYS):
        return None, [], warnings
    theme = Theme(accent=colors["accent"], background=colors["background"], text=colors["text"],
                  font=font, logo=logo)
    if theme.has_colors:
        warnings += _color_warnings(theme, has_quiz)
    return theme, [], warnings


def _check_logo(value: object, base_dir: Path | None) -> tuple[Path | None, list[str], list[str]]:
    if not isinstance(value, str) or not value.strip():
        return None, ["theme: logo must be a file path, e.g. logo: logos/club.png"], []
    path = Path(value.strip()).expanduser()
    if path.suffix.lower() not in LOGO_EXTENSIONS:
        return None, [f"theme: logo must be a {', '.join(LOGO_EXTENSIONS)} file (got {value!r})"], []
    if base_dir is None:
        return path, [], []
    if not path.is_absolute():
        path = Path(base_dir) / path
    try:
        path = path.resolve()
        if not path.exists():
            return None, [f"theme: logo file not found: {path}"], []
        if not path.is_file():
            return None, [f"theme: logo is not a file: {path}"], []
        size = path.stat().st_size
    except OSError as e:
        return None, [f"theme: cannot read logo {path}: {e.strerror or e}"], []
    if size > LOGO_MAX_BYTES:
        return None, [f"theme: logo is {round(size / 1024)} KB; at most 1 MB"], []
    warnings = []
    if size > LOGO_WARN_BYTES:
        warnings.append(f"theme: logo is {round(size / 1024)} KB; phones download it once, "
                        "smaller loads faster (aim for under 200 KB)")
    return path, [], warnings


def _color_warnings(theme: Theme, has_quiz: bool) -> list[str]:
    accent, background, text, on_accent = _colors(theme)
    warnings = []
    r = contrast(text, background)
    if r < 4.5:
        warnings.append(f"theme: text on background is {r:.1f}:1, hard to read (aim for 4.5:1)")
    r = contrast(accent, background)
    if r < 3.0:
        warnings.append(f"theme: accent on background is {r:.1f}:1, bars and buttons fade (aim for 3:1)")
    r = contrast(on_accent, accent)
    if r < 4.5:
        warnings.append(f"theme: button text on accent is {r:.1f}:1, hard to read (aim for 4.5:1)")
    if has_quiz and _looks_like(accent, CORRECT_GREEN):
        warnings.append("theme: accent looks like the correct-answer green; correct answers won't stand out")
    if has_quiz and _looks_like(accent, ERROR_RED):
        warnings.append('theme: accent looks like the error red; it may read as "wrong"')
    if luminance(background) < DARK_BACKGROUND_LUMINANCE:
        warnings.append("theme: dark backgrounds are not fully supported; some parts stay light")
    return warnings


# --- CSS ------------------------------------------------------------------------------------

def theme_css(theme: Theme) -> str:
    """One :root block redefining presenter and phone tokens; only the groups the theme sets.
    "" when the theme sets no color and the font is sans."""
    accent, background, text, on_accent = _colors(theme)
    tokens: list[tuple[str, str]] = []

    if theme.background or theme.text:
        card = _card(background, text)
        m = {k: _mix(background, text, t) for k, t in MIX.items()}
        tokens += [
            ("--surface-slide", background), ("--surface-card", card), ("--surface-card-raised", m["raised"]),
            ("--surface-chip", card), ("--surface-track", m["track"]),
            ("--border-hairline", m["hairline"]), ("--border-strong", m["strong"]),
            ("--text-primary", text), ("--text-body", m["body"]), ("--text-secondary", m["secondary"]),
            ("--text-muted", m["muted"]), ("--text-faint", m["faint"]),
            ("--bg", background), ("--card", card), ("--line", m["hairline"]), ("--strong", m["strong"]),
            ("--text", text), ("--body", m["body"]), ("--sec", m["secondary"]), ("--muted", m["muted"]),
        ]
    if theme.accent:
        light, dark = _shade(accent, *ACCENT_LIGHT), _shade(accent, *ACCENT_DARK)
        tokens += [
            ("--blue-300", light), ("--blue-400", accent), ("--blue-600", dark),
            ("--blue", accent), ("--blue-hi", light), ("--blue-lo", dark), ("--on-accent", on_accent),
        ]
    if theme.has_colors:
        tokens.append(("--raised", _mix(_card(background, text), accent, PHONE_RAISED)))
    stack = FONTS.get(theme.font)
    if stack:
        tokens += [("--font-sans", stack), ("--font", stack)]

    if not tokens:
        return ""
    return ":root{" + ";".join(f"{k}:{v}" for k, v in tokens) + "}\n"
