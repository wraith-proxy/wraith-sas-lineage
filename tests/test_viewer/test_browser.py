"""Smoke test: the built viewer page in a real browser, on bus data."""

import functools
import http.server
import os
import threading

import pytest

pytestmark = pytest.mark.browser

TOKEN = "ODS.JOURNEY.DISTANCE_KM"


def _expect():
    from playwright.sync_api import expect

    return expect


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None
    return sync_playwright


@pytest.fixture(scope="module")
def base_url(built_site):
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(built_site)
    )
    handler.log_message = lambda *a, **k: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    if os.environ.get("CI"):
        pytest.skip("the browser smoke test runs locally, not in CI")
    sync_playwright = _playwright()
    reason = "playwright is not installed"
    if sync_playwright is not None:
        with sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception as exc:  # no browser binary installed
                reason = f"chromium is not installed: {exc}".splitlines()[0]
            else:
                yield b
                b.close()
                return
    pytest.skip(reason)


@pytest.fixture
def page(browser, base_url):
    pg = browser.new_page(viewport={"width": 1600, "height": 900})
    errors, off_site = [], []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on(
        "console",
        lambda m: errors.append(m.text) if m.type == "error" else None,
    )
    pg.on(
        "request",
        lambda r: (
            None if r.url.startswith(base_url) else off_site.append(r.url)
        ),
    )
    yield pg
    assert errors == []
    assert off_site == []
    pg.close()


def _open(page, base_url, hash_):
    page.goto(f"{base_url}/viewer/{hash_}")
    page.wait_for_selector("body[data-ready]")


def test_a_column_token_draws_cards_and_edges(page, base_url):
    _open(page, base_url, f"#q={TOKEN}")
    assert page.locator(".lin-card").count() >= 2
    assert page.locator(".lin-edge").count() >= 1


def test_the_table_view_toggles_in_full_screen(page, base_url):
    _open(page, base_url, f"#q={TOKEN}")
    expect = _expect()
    toggle = page.locator("#lin-table-btn")
    page.click("#lin-fs")
    toggle.click()
    expect(toggle).to_have_attribute("aria-pressed", "true")
    assert "view=table" in page.evaluate("location.hash")
    assert page.locator("#lin-table tbody tr").count() >= 1
    toggle.click()
    expect(toggle).to_have_attribute("aria-pressed", "false")
    assert "view=table" not in page.evaluate("location.hash")


def test_a_hash_survives_a_reload(page, base_url):
    _open(page, base_url, f"#q={TOKEN}&dir=up&depth=2")
    cards = page.locator(".lin-card").count()
    page.locator(".lin-hopn").first.click()
    hash_ = page.evaluate("location.hash")
    assert "hop=" in hash_
    page.reload()
    page.wait_for_selector("body[data-ready]")
    assert page.evaluate("location.hash") == hash_
    assert page.locator(".lin-card").count() == cards
    assert page.locator("#lin-drawer").is_visible()


def test_a_pasted_list_becomes_named_tokens(page, base_url):
    _open(page, base_url, "#")
    page.evaluate(
        """() => {
            const dt = new DataTransfer();
            dt.setData("text", "ODS.JOURNEY.DISTANCE_KM, NOSUCH.NAME");
            document.getElementById("lin-q").dispatchEvent(
                new ClipboardEvent("paste",
                    { clipboardData: dt, bubbles: true, cancelable: true }));
        }"""
    )
    page.wait_for_function("location.hash.includes('NOSUCH')")
    hash_ = page.evaluate("location.hash")
    assert "object" not in hash_.lower()
    assert "ODS.JOURNEY.DISTANCE_KM" in hash_
    assert page.locator(".lin-tok.lin-none").count() == 1
