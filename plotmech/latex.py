"""Convert one worksheet into an editable, standalone pgfplots document."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import math
from pathlib import Path
import re

from .model import SETTINGS, auto_label, column_name, parse_color, validate_settings

_PT_PER_CM = 72.27 / 2.54
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_ESCAPE = {
    **{ch: "\\" + ch for ch in "#$%&_{}"},
    "\\": r"\textbackslash{}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    "<": r"\textless{}", ">": r"\textgreater{}", "−": "-", "‡": r"$\ddagger$",
    "†": r"$\dagger$", "→": r"$\rightarrow$", "⇌": r"$\rightleftharpoons$",
    "↔": r"$\leftrightarrow$", "←": r"$\leftarrow$", "±": r"$\pm$",
    "⁺": "$^{+}$", "⁻": "$^{-}$", "·": r"$\cdot$",
    **{ch: f"$_{{{i}}}$" for i, ch in enumerate("₀₁₂₃₄₅₆₇₈₉")},
    **{ch: f"$^{{{i}}}$" for i, ch in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹")},
    **{ch: "$\\" + name + "$" for ch, name in zip(
        "αβγδεζηθικλμνξοπρστυφχψωΔΓΛΞΠΣΦΨΩ",
        "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi "
        "mathrm{o} pi rho sigma tau upsilon phi chi psi omega Delta Gamma Lambda Xi Pi Sigma Phi Psi Omega".split())},
}


@dataclass
class _Path:
    index: int
    rgb: tuple[int, int, int]
    energies: list[float]
    labels: list[str]

    @property
    def colour(self):
        return f"path{self.index}"


def _paths(cells):
    paths = []
    for col in range(0, len(cells[0]), 2):
        pairs = [(row[col].strip(), row[col + 1].strip()) for row in cells[1:]]
        while pairs and not any(pairs[-1]):
            pairs.pop()
        if not pairs:
            continue
        try:
            rgb = parse_color(cells[0][col])
        except ValueError as exc:
            raise ValueError(f"{column_name(col)}1: {exc}") from exc
        energies, labels = [], []
        for i, (label, text) in enumerate(pairs):
            where = f"{column_name(col + 1)}{i + 2}"
            if not text:
                raise ValueError(f"{where}: Missing energy. Fill gaps or remove the unused label.")
            text = text.replace("−", "-")
            if not _NUMBER.fullmatch(text) or not math.isfinite(float(text)):
                raise ValueError(f"{where}: Enter a finite energy in kcal/mol.")
            energy = float(text)
            if i == 0 and energy != 0:
                raise ValueError(f"{where}: The reference energy must be 0.0 kcal/mol.")
            energies.append(energy or 0.0)
            label = " ".join(label.split()) or auto_label(i, len(pairs))
            labels.append("".join(_ESCAPE.get(ch, ch) for ch in label))
        paths.append(_Path(col // 2, rgb, energies, labels))
    if not paths:
        raise ValueError("B2: Enter a starting energy of 0.0 kcal/mol.")
    return paths


def _number(value):
    """Use plain decimal coordinates for typical energies, omitting trailing zeros."""
    return str(value).removesuffix(".0")


def _display(value, decimals):
    exact = Decimal(str(value))
    rounded = exact.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    return f"{rounded if rounded else abs(rounded):.{decimals}f}"


def _limits(paths, settings, height_pt):
    bottom = min(min(path.energies) for path in paths)
    top = max(max(path.energies) for path in paths)
    low, high = settings["ymin"], settings["ymax"]
    if (low is not None and low > bottom) or (high is not None and high < top):
        raise ValueError(f"The y-axis must include all energies ({bottom:g} to {top:g} kcal/mol).")
    # Leave space for annotations. Pick a round tick interval about every 6 em.
    span = top - bottom
    pad = max(0.065, min(0.15, settings["font"] * 1.5 / height_pt)) * span if span else 2
    low = bottom - pad if low is None else low
    high = top + pad if high is None else high
    if high <= low:
        raise ValueError("The maximum y-axis value must exceed the minimum.")
    if not math.isfinite(high - low) or not 1e-12 <= high - low <= 1e12:
        raise ValueError("The energy range is outside the supported plotting precision.")
    target = (high - low) / max(2, min(12, height_pt / settings["font"] / 6))
    base = 10 ** math.floor(math.log10(target))
    step = next(m * base for m in (1, 2, 5, 10) if m * base >= target)
    unit = step / 5
    if settings["ymin"] is None:
        low = math.floor(low / unit) * unit
    if settings["ymax"] is None:
        high = math.ceil(high / unit) * unit
    return low, high, step


def _offsets(positions, font, line):
    """Find free annotation centres in points, preserving vertical energy order."""
    clearance = font * 0.66 + line / 2
    spacing = font * 1.32
    forbidden = [(y - clearance, y + clearance) for y, _ in positions]
    places = []
    for y, above in positions:
        below, over = y - clearance, y + clearance
        for start, end in sorted(forbidden):
            if start < over < end:
                over = end
        for start, end in sorted(forbidden, reverse=True):
            if start < below < end:
                below = start
        # Prefer the usual side of this state unless the other side is clearer.
        centre = over if over - y < y - below + (spacing if above else -spacing) else below
        places.append(centre)
        forbidden.append((centre - spacing, centre + spacing))
    return [centre - y for centre, (y, _) in zip(sorted(places), positions)]


def _labels(level, active, settings):
    if level == 0:
        # The common reference has one shared plateau and a group of labels.
        if settings["labels"]:
            names = [rf"\State{{{p.labels[0]}}}{{{p.index}}}" for p in active]
            for i in range(0, len(names), 3):
                yield 0.0, False, r"\enspace ".join(names[i:i + 3])
        elif settings["values"]:
            yield 0.0, False, rf"\Energy{{{_display(0.0, settings['decimals'])}}}"
        return
    for p in active:
        energy = p.energies[level]
        parts = []
        if settings["labels"]:
            parts.append(rf"\State{{{p.labels[level]}}}{{{p.index}}}")
        if settings["values"]:
            parts.append(rf"\Energy{{{_display(energy, settings['decimals'])}}}")
        if parts:
            yield energy, p.labels[level].upper().startswith("TS"), r"\hspace{0.32em}".join(parts)


def _label_width(level, active, centre, scale, half_pitch, settings):
    """Keep the text clear of dashed links that cross its vertical extent."""
    width = half_pitch * (1.80 if level == 0 else 1.25)
    padding = settings["line"] * 2 / 3 + 2
    for path in active:
        energies = path.energies
        y = energies[level] * scale
        for neighbour in (level - 1, level + 1):
            if not 0 <= neighbour < len(energies):
                continue
            dy = energies[neighbour] * scale - y
            distance = abs(centre - y) - 0.60 * settings["font"]
            if dy * (centre - y) > 0 and distance < abs(dy):
                gap = max(0, distance) * half_pitch / abs(dy)
                width = min(width, half_pitch + 2 * gap - padding)
    return max(half_pitch / 2, width)


def _panel(paths, settings, start, stop, width, height, limits):
    low, high, step = limits
    count = stop - start
    half_pitch = width * _PT_PER_CM / (2 * count)
    scale = height * _PT_PER_CM / (high - low)
    yield f"% Worksheet rows {start + 2} to {stop + 1}"
    yield r"\begin{tikzpicture}"
    yield r"\begin{axis}[profile,"
    yield f"  width={width:.4f}cm, height={height:.4f}cm,"
    yield f"  xmin=-0.5, xmax={2 * count - 0.5},"
    yield f"  ymin={_number(low)}, ymax={_number(high)}, ytick distance={_number(step)}]"
    # Divide a coincident link among paths so the last colour cannot hide the rest.
    for i in range(start + 1, stop):
        x = 2 * (i - start)
        links = {}
        for path in paths:
            if i < len(path.energies):
                pair = path.energies[i - 1], path.energies[i]
                links.setdefault(pair, []).append(path.colour)
        for (first, last), names in links.items():
            n = len(names)
            for j, name in enumerate(names):
                a, b = x - 1 + j / n, x - 1 + (j + 1) / n
                y1 = first if not j else first + (last - first) * (j / n)
                y2 = last if j + 1 == n else first + (last - first) * ((j + 1) / n)
                yield rf"\Connector{{{name}}}{{{_number(a)}}}{{{_number(y1)}}}{{{_number(b)}}}{{{_number(y2)}}}"
    for i in range(start, stop):
        x = 2 * (i - start)
        active = sorted((p for p in paths if i < len(p.energies)), key=lambda p: p.energies[i])
        if i == 0:
            yield r"\Level{black}{0}{0}{1}{0}"
        else:
            # Divide tied plateaus horizontally, never displacing the energies.
            colours = {}
            for p in active:
                colours.setdefault(p.energies[i], []).append(p.colour)
            for energy, names in colours.items():
                y = _number(energy)
                for j, name in enumerate(names):
                    a, b = x + j / len(names), x + (j + 1) / len(names)
                    yield rf"\Level{{{name}}}{{{_number(a)}}}{{{y}}}{{{_number(b)}}}{{{y}}}"
        labels = list(_labels(i, active, settings))
        positions = [((energy - low) * scale, above) for energy, above, _ in labels]
        offsets = _offsets(positions, settings["font"], settings["line"])
        for (energy, _, label), offset in zip(labels, offsets):
            max_width = _label_width(i, active, energy * scale + offset, scale, half_pitch, settings)
            yield (rf"\Annotation{{{x + 0.5}}}{{{_number(energy)}}}"
                   rf"{{{offset:.3f}}}{{{max_width:.3f}}}{{{label}}}")
    yield r"\end{axis}"
    yield r"\end{tikzpicture}"


def _data(paths, settings):
    font, line = settings["font"], settings["line"]
    for p in paths:
        rgb = ",".join(map(str, p.rgb))
        yield rf"\definecolor{{{p.colour}}}{{RGB}}{{{rgb}}}"
    yield rf"\def\ProfileFont{{\fontsize{{{font}}}{{{font * 1.2:.3f}}}\selectfont}}"
    yield rf"\def\AxisFont{{\fontsize{{{font * 1.55:.3f}}}{{{font * 1.8:.3f}}}\selectfont}}"
    yield rf"\def\LevelWidth{{{line}pt}}"
    yield rf"\def\LinkWidth{{{line * 2 / 3:.3f}pt}}"

    # pgfplots normally reserves 45 pt for labels in its width/height options.
    margin = 45 / _PT_PER_CM
    height = settings["height"] - margin
    limits = _limits(paths, settings, height * _PT_PER_CM)
    n = max(len(p.energies) for p in paths)
    pitch = font * 8.2 / _PT_PER_CM
    # Keep TeX dimensions small and text legible. Repeat one boundary level.
    width = settings["width"]
    capacity = max(2, int((width - margin) / (pitch * 0.7))) if width else int(160 / pitch)
    pages = math.ceil(max(n - 1, 1) / (capacity - 1))
    stride = math.ceil(max(n - 1, 1) / pages)
    for start in range(0, max(n - 1, 1), stride):
        stop = min(start + stride + 1, n)
        axis_width = width - margin if width else max(3, stop - start) * pitch
        yield from _panel(paths, settings, start, stop, axis_width, height, limits)


def generate(sheet: dict) -> str:
    """Return UTF-8 LaTeX with one replaceable data region and no external files."""
    settings = {**SETTINGS, **sheet.get("settings", {})}
    validate_settings(settings)
    paths = _paths(sheet["cells"])
    template = Path(__file__).with_name("template.tex").read_text(encoding="utf-8")
    marker = "% BEGIN PLOTMECH DATA"
    return template.replace(marker, marker + "\n" + "\n".join(_data(paths, settings)))
