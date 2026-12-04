# /// script
# requires-python = ">=3.10"
# dependencies = ["fonttools==4.69.1", "brotli==1.2.1"]
# ///
"""Build the web fonts: fonts/web/*.woff2 and fonts/web/fonts.css.

fonts/ keeps the full fonts, for design tools, the logo outlines and the PDF.
Web pages get smaller files:

  * Alegreya and Newsreader are split by character range into a Latin file,
    which covers English and the other Western and Central European languages,
    and a file with the rest of the font. Each @font-face rule carries its
    file's unicode-range, so a browser downloads the second file only for a
    page that uses one of its characters.
  * Newsreader's optical-size axis is fixed at 16, the middle of the 14 to
    18 px at which body text and captions are set, and its weight axis is
    narrowed to 300 to 700. The axes are most of its size.
  * Quattrocento is copied unchanged. Its licence reserves the name for
    unmodified files, and a Latin subset would save 5 KB.

Pinned tool versions and unchanged timestamps make the output reproducible,
so CI regenerates it and fails on any difference.

Usage:
    uv run tools/build_fonts.py
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "fonts"
OUT = SOURCE / "web"

# Google Fonts' "latin" range, with Latin Extended-A for Central European text.
LATIN = set(subset.parse_unicodes(
    "U+0000-00FF,U+0100-017F,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,"
    "U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,"
    "U+2212,U+2215,U+FEFF,U+FFFD"
))

# The font stack for each typographic role, written to fonts.css.
STACKS = {
    "heading": ('"Quattrocento", Georgia, "Times New Roman", serif', "The wordmark and headings."),
    "label": ('"Alegreya", "Palatino Linotype", Georgia, serif', "Labels, eyebrows and the descriptor, set in small caps."),
    "body": ('"Newsreader", Georgia, "Times New Roman", serif', "Body text and italic captions."),
    "mono": ('"IBM Plex Mono", ui-monospace, "SF Mono", Menlo, Consolas, monospace', "Code and file names; not bundled."),
}


@dataclass
class Face:
    family: str
    style: str
    weight: str
    source: str
    name: str
    axes: dict = field(default_factory=dict)
    split: bool = True


FACES = [
    Face("Quattrocento", "normal", "400", "Quattrocento-Regular.woff2", "Quattrocento-Regular", split=False),
    Face("Quattrocento", "normal", "700", "Quattrocento-Bold.woff2", "Quattrocento-Bold", split=False),
    Face("Alegreya", "normal", "400 900", "Alegreya-Variable.woff2", "Alegreya"),
    Face("Newsreader", "normal", "300 700", "Newsreader-Variable.woff2", "Newsreader",
         axes={"opsz": 16, "wght": (300, 700)}),
    Face("Newsreader", "italic", "300 700", "Newsreader-Italic.woff2", "Newsreader-Italic",
         axes={"opsz": 16, "wght": (300, 700)}),
]


def load(face: Face) -> TTFont:
    font = TTFont(SOURCE / face.source, lazy=False, recalcTimestamp=False)
    return instancer.instantiateVariableFont(font, face.axes) if face.axes else font


def write_subset(face: Face, unicodes: set[int], filename: str) -> None:
    options = subset.Options()
    options.layout_features = ["*"]  # keep small caps, ligatures and kerning
    options.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]  # names, copyright and licence
    options.flavor = "woff2"
    font = load(face)
    subsetter = subset.Subsetter(options)
    subsetter.populate(unicodes=unicodes)
    subsetter.subset(font)
    font.save(OUT / filename)


def unicode_range(codepoints: set[int]) -> str:
    """CSS unicode-range for a set of code points, as merged ranges."""
    ranges, ordered = [], sorted(codepoints)
    start = previous = ordered[0]
    for point in ordered[1:]:
        if point != previous + 1:
            ranges.append((start, previous))
            start = point
        previous = point
    ranges.append((start, previous))
    return ", ".join(f"U+{a:04X}" if a == b else f"U+{a:04X}-{b:04X}" for a, b in ranges)


def font_face(face: Face, filename: str, codepoints: set[int] | None) -> str:
    lines = [
        "@font-face {",
        f'  font-family: "{face.family}";',
        f"  font-style: {face.style};",
        f"  font-weight: {face.weight};",
        "  font-display: swap;",
        f'  src: url("./{filename}") format("woff2");',
    ]
    if codepoints is not None:
        lines.append(f"  unicode-range: {unicode_range(codepoints)};")
    return "\n".join(lines + ["}"])


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    rules = []
    for face in FACES:
        if not face.split:
            filename = f"{face.name}.woff2"
            shutil.copyfile(SOURCE / face.source, OUT / filename)
            rules.append(font_face(face, filename, None))
            continue
        covered = set(load(face).getBestCmap())
        for part, unicodes in (("latin", covered & LATIN), ("rest", covered - LATIN)):
            if not unicodes:
                continue
            filename = f"{face.name}-{part}.woff2"
            write_subset(face, unicodes, filename)
            rules.append(font_face(face, filename, unicodes))

    stacks = "\n".join(
        f"  /* {note} */\n  --astra-brand-font-{role}: {stack};" for role, (stack, note) in STACKS.items()
    )
    css = (
        "/* Generated by tools/build_fonts.py from the fonts in fonts/. Do not edit.\n"
        " *\n"
        " * The ASTRA typefaces for web pages, under the SIL Open Font License 1.1\n"
        " * (fonts/OFL-*.txt), and a font stack for each typographic role. A browser\n"
        " * downloads a file only when the page uses one of its characters. */\n\n"
        + "\n\n".join(rules)
        + f"\n\n:root {{\n{stacks}\n}}\n"
    )
    (OUT / "fonts.css").write_text(css)
    for path in sorted(OUT.iterdir()):
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
