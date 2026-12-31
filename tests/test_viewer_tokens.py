"""Recompute the viewer token contrast ratios from the CSS itself."""

import re
from pathlib import Path

import pytest

CSS = Path(__file__).parents[1] / "docs/stylesheets/lineage-viewer.css"
SURFACES = ("canvas", "node-fill")
NON_COLOUR = {"hairline", "canvas", "node-fill"}
EVIDENCE = (
    "metadata-query",
    "metadata-macro",
    "parsed-sql",
    "log-confirmed",
    "person-confirmed",
)


def _luminance(hex_colour: str) -> float:
    rgb = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [
        c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        for c in rgb
    ]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _ratio(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _schemes() -> dict[str, dict[str, tuple[str, list[float]]]]:
    text = CSS.read_text()
    out = {}
    for name, marker in (
        ("dark", '[data-md-color-scheme="slate"] {'),
        ("light", '[data-md-color-scheme="default"] {'),
    ):
        body = text.split(marker, 1)[1].split("}", 1)[0]
        tokens = {}
        for m in re.finditer(
            r"--lin-([\w-]+): (#[0-9a-f]{6});(?: /\* ([\d. /]+) \*/)?", body
        ):
            stated = [float(x) for x in (m[3] or "").split("/") if x.strip()]
            tokens[m[1]] = (m[2], stated)
        out[name] = tokens
    return out


SCHEMES = _schemes()
CASES = [
    (scheme, tok)
    for scheme, toks in SCHEMES.items()
    for tok in toks
    if tok not in NON_COLOUR and not tok.startswith("fill-")
]


@pytest.mark.parametrize(("scheme", "token"), CASES)
def test_token_meets_thresholds_and_states_its_ratio(scheme, token):
    tokens = SCHEMES[scheme]
    colour, stated = tokens[token]
    actual = [_ratio(colour, tokens[s][0]) for s in SURFACES]
    threshold = 4.5 if token.startswith("text") else 3.0
    assert all(r >= threshold for r in actual)
    assert [round(r, 1) for r in actual] == stated


FILLS = [
    (scheme, tok)
    for scheme, toks in SCHEMES.items()
    for tok in toks
    if tok.startswith("fill-")
]


@pytest.mark.parametrize(("scheme", "token"), FILLS)
def test_fill_carries_readable_text_and_states_its_ratio(scheme, token):
    block = (
        CSS.read_text()
        .split(
            '[data-md-color-scheme="slate"] {'
            if scheme == "dark"
            else '[data-md-color-scheme="default"] {',
            1,
        )[1]
        .split("}", 1)[0]
    )
    stated = float(
        re.search(
            rf"--lin-{token}: #[0-9a-f]{{6}}; /\* ([\d.]+) text on it", block
        )[1]
    )
    tokens = SCHEMES[scheme]
    ratio = _ratio(tokens[token][0], tokens["text"][0])
    assert ratio >= 4.5
    assert round(ratio, 1) == stated


@pytest.mark.parametrize("scheme", SCHEMES)
def test_evidence_colours_are_distinct(scheme):
    colours = [SCHEMES[scheme][f"ev-{e}"][0] for e in EVIDENCE]
    assert len(set(colours)) == len(EVIDENCE)


def test_dash_patterns_are_distinct_and_no_remote_assets():
    text = CSS.read_text()
    dashes = [
        re.search(rf"--lin-dash-{e}: ([^;]+);", text)[1] for e in EVIDENCE
    ]
    assert len(set(dashes)) == len(EVIDENCE)
    assert "url(" not in text and "http" not in text


def test_every_stated_ratio_belongs_to_a_checked_token():
    text = CSS.read_text()
    stated = re.findall(r"--lin-([\w-]+): #[0-9a-f]{6}; /\* [\d.]", text)
    checked = {t for _, t in CASES} | {t for _, t in FILLS}
    assert stated and set(stated) <= checked
    # every hex token is either checked or a plain surface/hairline
    hexed = re.findall(r"--lin-([\w-]+): #", text)
    assert set(hexed) - checked <= NON_COLOUR
