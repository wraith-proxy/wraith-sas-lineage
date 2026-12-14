"""The built viewer page loads nothing from outside the docs site."""

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[2]
SRC = ROOT / "docs" / "viewer"
REMOTE = re.compile(r"(https?:)?//")
ORIGIN_RELATIVE = ("/",)  # the site home link is navigation, not a load


class _Resources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.loads: list[str] = []
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in {"script", "img", "iframe", "source", "audio", "video"}:
            self.loads.append(a.get("src") or "")
        rel = set((a.get("rel") or "").split())
        loads = {"stylesheet", "icon", "preload", "prefetch", "preconnect"}
        if tag == "link" and loads & rel:
            self.loads.append(a.get("href") or "")
        if tag == "form":
            self.loads.append(a.get("action") or "")
        if tag == "a":
            self.links.append(a.get("href") or "")
        self.loads.extend(re.findall(r"url\(([^)]*)\)", a.get("style") or ""))


@pytest.fixture(scope="module")
def viewer() -> Path:
    built = ROOT / "site" / "viewer"
    return built if (built / "index.html").exists() else SRC


def _parsed(viewer: Path) -> _Resources:
    parser = _Resources()
    parser.feed((viewer / "index.html").read_text())
    return parser


def test_every_loaded_resource_is_relative_and_on_the_site(viewer):
    loads = _parsed(viewer).loads
    assert loads
    assert [u for u in loads if REMOTE.match(u) or u.startswith("/")] == []
    for url in loads:
        assert (viewer / url).resolve().exists(), url


def test_links_leave_only_for_the_docs_and_the_site_home(viewer):
    links = _parsed(viewer).links
    assert {"../", "/"} <= set(links)
    assert [u for u in links if REMOTE.match(u)] == []


def test_page_and_scripts_name_no_remote_host(viewer):
    for name in ("index.html", "viewer.js", "viewer-core.js"):
        text = (viewer / name).read_text()
        assert not re.search(r"https?://", text), name
    css = (viewer.parent / "stylesheets" / "lineage-viewer.css").read_text()
    assert "http" not in css and "@import" not in css


def test_data_is_fetched_relative_to_the_page(viewer):
    js = (viewer / "viewer.js").read_text()
    assert re.findall(r"fetch\(([^)]*)\)", js) == ['"data/viewer-data.json"']
    assert not re.search(r"XMLHttpRequest|WebSocket|sendBeacon", js)


def test_vendored_layout_library_opens_no_connection(viewer):
    lib = (viewer / "elk.bundled.js").read_text()
    for api in (
        r"\bfetch\b",
        "XMLHttpRequest",
        "WebSocket",
        "EventSource",
        "importScripts",
        "sendBeacon",
    ):
        assert not re.search(api, lib), api
    # ELK holds XML-namespace and licence URLs as plain strings; its only
    # Worker is built from a workerUrl the caller supplies, so the page
    # must construct ELK without one.
    assert "new ELK()" in (viewer / "viewer.js").read_text()
    assert "workerUrl" not in (viewer / "viewer.js").read_text()


def test_nav_links_the_viewer_page():
    class Loader(yaml.SafeLoader):
        pass

    Loader.add_multi_constructor("", lambda *_: None)  # !!python tags
    nav = yaml.load((ROOT / "mkdocs.yml").read_text(), Loader)["nav"]
    assert {"Lineage Viewer": "viewer/"} in nav


def test_mkdocs_copies_the_page_byte_for_byte(built_site):
    for name in ("index.html", "viewer.js", "viewer-core.js"):
        assert (built_site / "viewer" / name).read_bytes() == (
            SRC / name
        ).read_bytes()
    assert (built_site / "viewer" / "data" / "viewer-data.json").exists()
