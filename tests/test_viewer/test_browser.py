"""Smoke test: the built viewer page in a real browser, on bus data."""

import functools
import http.server
import json
import os
import re
import threading
from itertools import pairwise
from pathlib import Path

import pytest

pytestmark = pytest.mark.browser

TOKEN = "ODS.JOURNEY.DISTANCE_KM"
BUS = Path(__file__).parents[1] / "fixtures" / "bus"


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


def _paste(page, text):
    page.evaluate(
        """(text) => {
            const dt = new DataTransfer();
            dt.setData("text", text);
            document.getElementById("lin-q").dispatchEvent(
                new ClipboardEvent("paste",
                    { clipboardData: dt, bubbles: true, cancelable: true }));
        }""",
        text,
    )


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
    page.locator(".lin-jobrow").first.click()
    hash_ = page.evaluate("location.hash")
    assert "hop=" in hash_
    page.reload()
    page.wait_for_selector("body[data-ready]")
    assert page.evaluate("location.hash") == hash_
    assert page.locator(".lin-card").count() == cards
    assert page.locator("#lin-drawer").is_visible()


def test_a_pasted_list_becomes_named_tokens(page, base_url):
    _open(page, base_url, "#")
    _paste(page, "ODS.JOURNEY.DISTANCE_KM, NOSUCH.NAME")
    page.wait_for_function("location.hash.includes('NOSUCH')")
    hash_ = page.evaluate("location.hash")
    assert "object" not in hash_.lower()
    assert "ODS.JOURNEY.DISTANCE_KM" in hash_
    assert page.locator(".lin-tok.lin-none").count() == 1


def _heading(page):
    return page.locator("#lin-trail h2")


def _enter(page, role, name):
    target = page.get_by_role(role, name=name)
    target.focus()
    page.keyboard.press("Enter")


def test_a_trail_link_steps_back_to_the_ultimate_source(page, base_url):
    expect = _expect()
    _open(page, base_url, "#trail=MART.SEARCH_NAME.SEARCH_CODE")
    expect(_heading(page)).to_have_text("MART.SEARCH_NAME.SEARCH_CODE")
    expect(_heading(page)).to_be_focused()
    summary = page.locator(".lin-trail-sum")
    expect(summary).to_contain_text("4 steps back")
    expect(summary).to_contain_text("TTSRC.ROUTES.ROUTE_SHORT_NAME")
    expect(page.locator("#lin-stage")).to_be_hidden()

    choices = page.locator(".lin-trail-sources button")
    expect(choices).to_have_count(4)
    line = page.get_by_role("button", name="ODS.LINE.LINE_NUMBER")
    page.keyboard.press("2")
    pressed = page.locator('.lin-trail-sources [aria-pressed="true"]')
    expect(pressed).to_contain_text("MART.DIM_OPERATOR.NOC_CODE")
    _enter(page, "button", "ODS.LINE.LINE_NUMBER")
    expect(line).to_have_attribute("aria-pressed", "true")
    expect(line).to_be_focused()
    expect(page.locator(".lin-trail-code")).to_contain_text(
        "MART_SEARCH_NAME.sas:390"
    )

    for column in (
        "ODS.LINE.LINE_NUMBER",
        "STG.ROUTES.LINE_NUMBER",
        "RAW.ROUTES.ROUTE_SHORT_NAME",
        "TTSRC.ROUTES.ROUTE_SHORT_NAME",
    ):
        _enter(page, "link", f"Step back to {column}")
        expect(_heading(page)).to_have_text(column)
        expect(_heading(page)).to_be_focused()
    expect(page.locator("#lin-trail")).to_contain_text("is a source")
    expect(page.get_by_role("link", name="Step back to")).to_have_count(0)

    page.keyboard.press("Backspace")
    expect(_heading(page)).to_have_text("RAW.ROUTES.ROUTE_SHORT_NAME")
    page.go_back()
    expect(_heading(page)).to_have_text("TTSRC.ROUTES.ROUTE_SHORT_NAME")
    page.keyboard.press("Escape")
    expect(page.locator("#lin-trail")).to_be_hidden()
    expect(page.locator("#lin-stage")).to_be_visible()
    assert "trail=" not in page.evaluate("location.hash")


def test_a_trail_opened_again_starts_afresh(page, base_url):
    expect = _expect()
    name = "MART.SEARCH_NAME.SEARCH_CODE"
    _open(page, base_url, f"#q={name}&sel={name}")
    trace = page.get_by_role("link", name="Trace back")
    pressed = page.locator('.lin-trail-sources [aria-pressed="true"]')
    trace.click()
    expect(_heading(page)).to_be_focused()
    first = pressed.inner_text()
    page.keyboard.press("2")
    expect(pressed).not_to_have_text(first, use_inner_text=True)
    page.keyboard.press("Escape")
    page.evaluate("window.scrollTo(0, 9999)")
    trace.click()
    expect(_heading(page)).to_be_focused()
    expect(pressed).to_have_text(first, use_inner_text=True)
    assert page.evaluate("window.scrollY") == 0


def test_a_list_pasted_on_a_trail_shows_the_graph(page, base_url):
    expect = _expect()
    _open(page, base_url, "#trail=MART.SEARCH_NAME.SEARCH_CODE")
    _paste(page, "ODS.JOURNEY.DISTANCE_KM, NOSUCH.NAME")
    expect(page.locator("#lin-trail")).to_be_hidden()
    expect(page.locator("#lin-stage")).to_be_visible()
    assert "NOSUCH" in page.evaluate("location.hash")


def test_backspace_on_a_trail_keeps_the_hidden_tokens(page, base_url):
    _open(page, base_url, f"#q={TOKEN}&trail=MART.SEARCH_NAME.SEARCH_CODE")
    before = page.evaluate("location.hash")
    page.locator("#lin-q").focus()
    page.keyboard.press("Backspace")
    assert page.evaluate("location.hash") == before


def test_a_bare_name_of_several_columns_lists_them(page, base_url):
    expect = _expect()
    _open(page, base_url, "#trail=LINE_NUMBER")
    trail = page.locator("#lin-trail")
    expect(trail).to_contain_text("Several columns are named LINE_NUMBER")
    expect(page.locator(".lin-trail-cols")).to_have_count(0)
    _enter(page, "link", "ODS.LINE.LINE_NUMBER")
    expect(_heading(page)).to_have_text("ODS.LINE.LINE_NUMBER")
    expect(page.locator(".lin-trail-cols")).to_be_visible()


def test_a_trail_shows_a_gap_with_its_reason(page, base_url):
    expect = _expect()
    _open(page, base_url, "#trail=MART.LINE_OPERATOR_KEYS.LINE_KEY")
    trail = page.locator("#lin-trail")
    expect(trail).to_contain_text("2 Gaps")
    expect(trail).to_contain_text("only metadata states this hop")
    expect(trail).to_contain_text("ODS.LINE")
    expect(trail).not_to_contain_text("%")


def test_a_trail_with_an_unknown_end_says_so(page, base_url):
    def unknown(route):
        response = route.fetch()
        data = response.json()
        for gap in data["gaps"].values():
            gap.update(reason="macro_not_found", end_unknown=True)
        route.fulfill(response=response, json=data)

    page.route("**/viewer-data.json", unknown)
    _open(page, base_url, "#trail=MART.LINE_OPERATOR_KEYS.LINE_KEY")
    expect = _expect()
    trail = page.locator("#lin-trail")
    expect(trail).to_contain_text("the end of this trail is unknown")
    expect(trail).not_to_contain_text("%")


def test_an_unknown_trail_column_is_named(page, base_url):
    expect = _expect()
    _open(page, base_url, "#trail=MART.NOPE.X")
    expect(page.locator("#lin-trail")).to_contain_text(
        "No column named MART.NOPE.X"
    )
    _enter(page, "link", "Back to graph")
    expect(page.locator("#lin-stage")).to_be_visible()


def test_the_column_drawer_leads_to_the_trail(page, base_url):
    _open(page, base_url, f"#q={TOKEN}&sel={TOKEN}")
    page.get_by_role("link", name="Trace back").click()
    _expect()(_heading(page)).to_have_text(TOKEN)


def test_a_trail_fits_a_narrow_window(page, base_url):
    page.set_viewport_size({"width": 600, "height": 900})
    _open(
        page,
        base_url,
        "#trail=MARTDB.LINE_BOARD_HISTORY.LINE_LABEL",
    )
    _expect()(page.locator(".lin-trail-code pre").first).to_be_visible()
    wide = "document.documentElement.scrollWidth"
    assert page.evaluate(wide) <= 600


def test_the_impact_of_a_column_is_read_and_copied_by_keys(page, base_url):
    expect = _expect()
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    _open(page, base_url, "#trail=ODS.STOP.ATCO_CODE")
    _enter(page, "link", "See impact")
    impact = page.locator("#lin-impact")
    heading = page.locator("#lin-impact h2")
    expect(heading).to_have_text("Impact of a change to ODS.STOP.ATCO_CODE")
    expect(heading).to_be_focused()
    expect(page.locator("#lin-stage")).to_be_hidden()
    expect(page.locator("#lin-trail")).to_be_hidden()
    expect(impact).to_contain_text("Flows: ")
    expect(impact).to_contain_text("may be reached")
    _enter(page, "button", "Copy as text")
    expect(impact).to_contain_text("Copied.")
    copied = page.evaluate("navigator.clipboard.readText()")
    assert copied.startswith("What a change to ODS.STOP.ATCO_CODE reaches\n")
    assert "- MART.STOP_AREAS.HOME_AREA: " in copied
    page.keyboard.press("Escape")
    expect(impact).to_be_hidden()
    assert "impact=" not in page.evaluate("location.hash")


def test_without_a_clipboard_the_text_is_shown_to_copy(page, base_url):
    expect = _expect()
    page.add_init_script(
        "Object.defineProperty(navigator, 'clipboard', {value: undefined})"
    )
    _open(page, base_url, "#impact=ODS.STOP.ATCO_CODE")
    _enter(page, "button", "Copy as text")
    area = page.get_by_role("textbox", name="The list as text")
    expect(area).to_be_focused()
    expect(area).to_have_value(re.compile("^What a change to ODS.STOP"))


def test_steps_on_many_paths_are_listed_not_chained(page, base_url):
    def merged(route):
        response = route.fetch()
        data = response.json()
        for columns in data["columns"].values():
            for field in columns.values():
                for inp in field["inputs"]:
                    inp["paths_merged"] = True
        route.fulfill(response=response, json=data)

    page.route("**/viewer-data.json", merged)
    expect = _expect()
    _open(page, base_url, f"#q={TOKEN}&sel={TOKEN}")
    drawer = page.locator("#lin-drawer")
    expect(drawer).to_contain_text("on many paths")
    expect(drawer).to_contain_text("Field paths (0, and")
    expect(drawer.locator(".lin-path ul.lin-many li").first).to_be_visible()
    expect(drawer.locator(".lin-path .lin-logic")).to_have_count(0)

    _open(page, base_url, "#trail=MART.SEARCH_NAME.SEARCH_CODE")
    trail = page.locator(".lin-trail-code")
    expect(trail).to_contain_text("Steps on many paths, not one path in order")
    expect(trail).not_to_contain_text("Path 1 of")


def _jobs(page):
    labels = page.locator(".lin-job").evaluate_all(
        "els => els.map(e => e.getAttribute('aria-label'))"
    )
    return [label.split(" ")[1].rstrip(".") for label in labels]


def test_each_job_is_drawn_once_with_and_without_columns(page, base_url):
    _open(page, base_url, "#q=FL_BUS_DAILY&depth=all")
    tables_only = _jobs(page)
    assert "MART_DIM_STOP" in tables_only
    assert len(tables_only) == len(set(tables_only))
    assert page.locator(".lin-jobrow").count() == 0
    _open(page, base_url, f"#q=FL_BUS_DAILY,{TOKEN}&depth=all")
    with_columns = _jobs(page)
    assert len(with_columns) == len(set(with_columns))
    assert page.locator(".lin-jobrow").count() > 0


def test_a_job_name_and_a_row_open_the_drawer_by_keys(page, base_url):
    expect = _expect()
    drawer = page.locator("#lin-drawer")
    _open(page, base_url, f"#q={TOKEN}")
    _enter(page, "button", "Job ODS_JOURNEY. Open details")
    expect(drawer.locator("h2")).to_have_text("ODS_JOURNEY")
    assert "job=" in page.evaluate("location.hash")
    start = "Hop ODS_JOURNEY: DISTANCE_KM,"
    row = page.locator(f'.lin-jobrow[aria-label^="{start}"]')
    expect(row).to_have_attribute("aria-label", re.compile(" 1 more step,"))
    row.focus()
    page.keyboard.press("Enter")
    expect(drawer.locator("h2")).to_contain_text("ODS.JOURNEY.DISTANCE_KM")
    # Each input of the row is a hop, and the drawer reaches every one.
    inputs = drawer.locator('h3:has-text("Inputs of this column") + ul button')
    seen = set()
    for i in range(inputs.count()):
        inputs.nth(i).click()
        seen.add(page.evaluate("location.hash"))
    assert len(seen) == inputs.count() > 1


@pytest.mark.parametrize(
    "selector",
    [
        '.lin-job[aria-label="Job ODS_JOURNEY. Open details"]',
        '.lin-jobrow[aria-label^="Hop ODS_JOURNEY: DISTANCE_KM,"]',
        f'.lin-rowg[aria-label^="{TOKEN}"]',
    ],
    ids=["job", "job row", "column row"],
)
def test_the_focus_stays_on_what_enter_opens(page, base_url, selector):
    expect = _expect()
    drawer = page.locator("#lin-drawer")
    _open(page, base_url, f"#q={TOKEN}")
    target = page.locator(selector)
    target.focus()
    drawn = target.element_handle()
    page.keyboard.press("Enter")
    expect(drawer).to_be_visible()
    page.wait_for_function("node => !node.isConnected", arg=drawn)
    expect(target).to_be_focused()
    page.keyboard.press("Escape")
    expect(drawer).to_be_hidden()


@pytest.mark.parametrize("by", ["click", "Enter", "Space"])
@pytest.mark.parametrize(
    "selector",
    [
        '.lin-job[aria-label="Job ODS_JOURNEY. Open details"]',
        '.lin-jobrow[aria-label^="Hop ODS_JOURNEY: DISTANCE_KM,"]',
        f'.lin-rowg[aria-label^="{TOKEN}"]',
    ],
    ids=["job", "job row", "column row"],
)
def test_the_arrows_still_pan_from_what_was_opened(
    page, base_url, selector, by
):
    expect = _expect()
    _open(page, base_url, f"#q={TOKEN}")
    target = page.locator(selector)
    drawn = target.element_handle()
    if by == "click":
        # The head of a job box; its middle is under a job row.
        target.click(position={"x": 20, "y": 10})
    else:
        target.focus()
        page.keyboard.press(by)
    page.wait_for_function("node => !node.isConnected", arg=drawn)
    expect(target).to_be_focused()
    if by == "click":
        expect(target).to_have_css("outline-style", "none")
    graph = page.locator("#lin-vp")
    before = graph.get_attribute("transform")
    page.keyboard.press("ArrowLeft")
    expect(graph).not_to_have_attribute("transform", before)


def _lines(page):
    """Each line as (from, to), split into the lit and the dim."""
    got = page.locator("path.lin-edge").evaluate_all(
        """els => els.map(e => [e.getAttribute('data-from'),
               e.getAttribute('data-to'), e.classList.contains('lin-dim')])"""
    )
    return (
        {(a, b) for a, b, dim in got if not dim},
        {(a, b) for a, b, dim in got if dim},
    )


def _path_lines(job, column):
    """The lines of one column through its job, from the bus answer key."""
    key = json.loads((BUS / "expected_lineage.json").read_text())["jobs"]
    row = f"{job}: {column}"
    return {(row, column)} | {
        (source, row)
        for spec in key[job]["columns"]
        if spec["to"] == column
        for source in spec["from"]
    }


TWO_COLUMNS = f"#q={TOKEN},ODS.JOURNEY.JOURNEY_ID&dir=up&depth=1"
ROW = ".lin-jobrow[aria-label*=': %s,']"


def _only_distance_is_lit(page):
    expect = _expect()
    dim = re.compile("lin-dim")
    expect(page.locator(ROW % "DISTANCE_KM").first).not_to_have_class(dim)
    expect(page.locator(ROW % "JOURNEY_ID").first).to_have_class(dim)
    lit, dimmed = _lines(page)
    assert lit == _path_lines("ODS_JOURNEY", TOKEN)
    assert _path_lines("ODS_JOURNEY", "ODS.JOURNEY.JOURNEY_ID") <= dimmed


def test_a_pinned_column_lights_its_own_row_and_lines_only(page, base_url):
    _open(page, base_url, f"{TWO_COLUMNS}&sel={TOKEN}&pin=1")
    _only_distance_is_lit(page)


def test_a_hovered_column_lights_its_own_row_and_lines_only(page, base_url):
    _open(page, base_url, TWO_COLUMNS)
    page.locator(f'.lin-rowg[aria-label^="{TOKEN}"]').first.hover()
    _only_distance_is_lit(page)
    page.mouse.move(0, 0)
    assert _lines(page)[1] == set()


def test_a_column_with_no_source_has_a_row_and_a_line_out(page, base_url):
    expect = _expect()
    column = "ODS.JOURNEY.LOAD_DTTM"
    _open(page, base_url, f"#q={column},{TOKEN}&depth=1")
    # MART_ADHOC_LOADS has a LOAD_DTTM row too
    row = page.locator(ROW % "LOAD_DTTM").and_(
        page.locator('[aria-label^="Job ODS_JOURNEY"]')
    )
    expect(row).to_contain_text("no source column")
    lit, _ = _lines(page)
    out = ("ODS_JOURNEY: " + column, column)
    assert out in lit
    assert not {a for a, b in lit if b == "ODS_JOURNEY: " + column}
    page.locator(f'.lin-rowg[aria-label^="{column}"]').hover()
    expect(row).not_to_have_class(re.compile("lin-dim"))
    # and on to MART_ADHOC_LOADS, which reads the column
    reader = "MART_ADHOC_LOADS: MART.TRIP_LOADS.LOAD_DTTM"
    # MART_JOURNEY_BOARD keeps a copy in a temporary table
    copy = "work.WHIJ2TAB.LOAD_DTTM"
    keeper = "MART_JOURNEY_BOARD: " + copy
    assert _lines(page)[0] == {
        out,
        (column, reader),
        (reader, "MART.TRIP_LOADS.LOAD_DTTM"),
        (column, keeper),
        (keeper, copy),
    }
    page.mouse.move(0, 0)
    row.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#lin-drawer h2")).to_have_text("ODS_JOURNEY")


def _segments(path):
    """The straight parts of a path, as (axis, at, low, high)."""
    values = [float(v) for v in re.findall(r"-?[\d.]+", path)]
    points = list(zip(values[::2], values[1::2]))
    out = []
    for (x1, y1), (x2, y2) in pairwise(points):
        if x1 == x2:
            out.append(("x", x1, *sorted((y1, y2))))
        else:
            out.append(("y", y1, *sorted((x1, x2))))
    return out


def test_the_line_back_into_a_job_runs_on_a_track_of_its_own(page, base_url):
    _open(page, base_url, "#q=FL_BUS_DAILY&depth=all")
    lines = page.locator("path.lin-edge").evaluate_all(
        """els => els.map(e => [e.getAttribute('data-from') + '>' +
               e.getAttribute('data-to'), e.getAttribute('d')])"""
    )
    name = "MART.DIM_STOP>MART_DIM_STOP"
    (back,) = [d for ends, d in lines if ends == name]
    shared = [
        ends
        for ends, d in lines
        if ends != name
        for axis, at, low, high in _segments(d)
        for axis_, at_, low_, high_ in _segments(back)
        if axis == axis_
        and abs(at - at_) < 2
        and min(high, high_) - max(low, low_) > 2
    ]
    assert shared == []
