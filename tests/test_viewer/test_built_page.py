"""The built viewer page loads nothing from outside the docs site."""

import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]


class _Resources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in {"script", "img", "iframe", "source", "audio", "video"}:
            self.urls.append(a.get("src") or "")
        loads = {"stylesheet", "icon", "preload", "prefetch", "preconnect"}
        if tag == "link" and loads & set((a.get("rel") or "").split()):
            self.urls.append(a.get("href") or "")
        if tag == "form":
            self.urls.append(a.get("action") or "")
        self.urls.extend(re.findall(r"url\(([^)]*)\)", a.get("style") or ""))


@pytest.fixture(scope="module")
def site(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("site")
    subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "-q", "-d", str(out)],
        cwd=ROOT,
        check=True,
    )
    return out


def test_page_loads_only_same_site_resources(site):
    parser = _Resources()
    parser.feed((site / "viewer" / "index.html").read_text())
    assert parser.urls
    external = [u for u in parser.urls if re.match(r"(https?:)?//", u)]
    assert external == []


def test_viewer_code_and_styles_name_no_remote_host(site):
    for name in ("viewer.js", "viewer-core.js"):
        assert "http" not in (site / "viewer" / name).read_text()
    css = (site / "stylesheets" / "lineage-viewer.css").read_text()
    assert "http" not in css and "@import" not in css


def test_vendored_layout_library_opens_no_connection(site):
    lib = (site / "viewer" / "dagre.min.js").read_text()
    for api in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon"):
        assert api not in lib


def test_data_is_requested_relative_to_the_page():
    js = (ROOT / "docs" / "viewer" / "viewer.js").read_text()
    assert 'fetch("data/viewer-data.json")' in js
