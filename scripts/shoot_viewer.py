"""Manual screenshots of the built viewer page (not run in CI).

    uv run zensical build          # after scripts/viewer_data.sh
    uv run python scripts/shoot_viewer.py OUT_DIR [--site site] [--only r7-5]

Serves a temporary copy of the built site and shoots the acceptance set
from #91 round 7 at 1600x900 in light mode. r7-8 and r7-9 need a table with
more than 20 unexempt rows and with partial ordinals, which the bus estate
lacks: a small synthetic viewer-data.json is generated here and served from
a second temporary copy (never written under docs/).

r7-4: the bus has one metadata Statement (MART_DIM_DAY_TYPE, on step 1
of an identity copy hop); the drawer shows that stored code.
"""

import argparse
import functools
import http.server
import json
import shutil
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

BUS_DAILY_Q = "MART.FACT_JOURNEY.DELAY_MINS,STG.TRIPS,MART_DIM_LINE"
OBS = "ODS.JOURNEY.OBSERVED_ARR_TS"
AGENCY = "STG.ROUTES.AGENCY_ID"
SYN_Q = "SYN.REPORT.LTV_ROLLUP_AMT"
SYN_SRC = "SYN.CUSTOMER"


def synthetic_data(bus: dict) -> dict:
    """The bus data plus one wide table feeding one report column.

    SYN.CUSTOMER has 40 columns, of which 15 carry ordinals (document order
    1..15) and 25 do not, so the card collapses to "+N more" and shows the
    "position unknown" divider once expanded.
    """
    data = json.loads(json.dumps(bus))
    names = [f"FEE_COMPONENT_{i:02d}" for i in range(1, 41)]
    job = "job:SYN_LTV_ROLLUP"
    for node in (
        {"id": f"ds:{SYN_SRC}", "kind": "dataset", "name": SYN_SRC},
        {"id": "ds:SYN.REPORT", "kind": "dataset", "name": "SYN.REPORT"},
        {"id": job, "kind": "job", "name": "SYN_LTV_ROLLUP"},
    ):
        data["nodes"].append(node)
    data["edges"] += [[f"ds:{SYN_SRC}", job], [job, "ds:SYN.REPORT"]]
    data["columns"][f"ds:{SYN_SRC}"] = {
        n: {
            "evidence": [],
            "flags": [],
            "inputs": [],
            "ordinal": i + 1 if i < 15 else None,
            "type": "NUM",
        }
        for i, n in enumerate(names)
    }
    logic = "sum(" + " + ".join(f"a.{n}" for n in names) + ")"
    data["columns"]["ds:SYN.REPORT"] = {
        "LTV_ROLLUP_AMT": {
            "evidence": ["parsed_sql"],
            "flags": [],
            "ordinal": 1,
            "type": "NUM",
            "inputs": [
                {
                    "ds": f"ds:{SYN_SRC}",
                    "field": n,
                    "job": job,
                    "subtype": None,
                    "statement_id": None,
                    "no_statement_reason": "log_origin",
                    "hop_statements": [],
                    "path": [{"step": "Roll up", "logic": logic}],
                }
                for n in names
            ],
        }
    }
    return data


def serve(root: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=str(root))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}"


def H(**kw) -> str:
    return "#" + "&".join(f"{k}={v}" for k, v in kw.items())


def open_hop(page, job):
    """Click the first row of a job on the canvas, or else its name."""
    row = page.locator(f'.lin-jobrow[aria-label^="Hop {job}:"]')
    name = page.locator(f'.lin-job[aria-label^="Job {job}."]')
    (row if row.count() else name).first.click()
    page.wait_for_selector("#lin-drawer:not([hidden])")


def scroll_drawer(page, text):
    page.evaluate(
        """t => { const e = [...document.querySelectorAll(
          '#lin-drawer .lin-step, #lin-drawer h3')]
          .find(x => x.textContent.includes(t));
          if (e) e.scrollIntoView({block: 'start'}); }""",
        text,
    )


def fullscreen(page):
    page.click("#lin-fs")
    page.wait_for_selector("#lin-app.lin-fs")


def shots(page, base, synth):
    def to(site, hash_):
        page.goto(f"{site}/viewer/{hash_}")
        page.reload()
        page.wait_for_selector("body[data-ready]")
        page.wait_for_timeout(700)

    def overview():
        to(base, H(q=BUS_DAILY_Q, depth=1))
        fullscreen(page)
        page.wait_for_timeout(500)

    def trace():
        to(base, H(q=f"{OBS},{AGENCY}", dir="up", depth=3))
        fullscreen(page)
        page.wait_for_timeout(500)

    def alias():
        to(base, H(q=OBS, dir="up", depth=3))
        open_hop(page, "ODS_JOURNEY")
        page.wait_for_timeout(500)
        scroll_drawer(page, "Aliases in this Statement")

    def metadata():
        to(base, H(q="MART.DIM_DAY_TYPE.DAY_TYPE", dir="up", depth=3))
        open_hop(page, "MART_DIM_DAY_TYPE")
        page.wait_for_timeout(500)
        scroll_drawer(page, "Statement")

    def autocomplete():
        to(base, H(q="MART.FACT_JOURNEY.DELAY_MINS"))
        page.click("#lin-q")
        page.keyboard.type("STOP")
        page.wait_for_timeout(400)

    def drawer_fs():
        trace()
        open_hop(page, "ODS_JOURNEY")
        page.wait_for_timeout(700)

    def table_fs():
        trace()
        page.click("#lin-table-btn")
        page.wait_for_timeout(500)

    def many():
        to(synth, H(q=SYN_Q, dir="up", depth=1))

    def divider():
        to(synth, H(q=SYN_Q, dir="up", depth=1, open=SYN_SRC))
        page.click("#lin-svg", position={"x": 700, "y": 60})
        # centre the divider with the arrow keys (80 px per press)
        for axis, keys in (
            ("x", ("ArrowRight", "ArrowLeft")),
            ("y", ("ArrowDown", "ArrowUp")),
        ):

            def off():
                b = page.locator(".lin-divrow").first.bounding_box()
                s = page.locator("#lin-svg").bounding_box()
                return (
                    b[axis]
                    + b["width" if axis == "x" else "height"] / 2
                    - s[axis]
                    - s["width" if axis == "x" else "height"] / 2
                )

            before = off()
            page.keyboard.press(keys[0])
            toward = keys[0] if abs(off()) < abs(before) else keys[1]
            for _ in range(30):
                if abs(off()) < 80:
                    break
                page.keyboard.press(toward)

    return [
        ("r7-1-overview-multi-token", overview),
        ("r7-2-column-trace-depth3-hops-chips-gaps-flags", trace),
        ("r7-3-hop-detail-alias-line", alias),
        ("r7-4-metadata-statement-dim-day-type", metadata),
        ("r7-5-autocomplete", autocomplete),
        ("r7-6-fullscreen-drawer-open", drawer_fs),
        ("r7-7-fullscreen-table-toggle", table_fs),
        ("r7-8-many-columns-safety-net-synthetic", many),
        ("r7-9-position-unknown-divider-synthetic", divider),
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--site", type=Path, default=Path("site"))
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    data_file = args.site / "viewer" / "data" / "viewer-data.json"
    if not data_file.exists():
        raise SystemExit(f"{data_file} missing: run scripts/viewer_data.sh")
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copytree(args.site, root / "bus")
        shutil.copytree(args.site, root / "synth")
        (root / "synth" / "viewer" / "data" / "viewer-data.json").write_text(
            json.dumps(synthetic_data(json.loads(data_file.read_text())))
        )
        server, origin = serve(root)
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1600, "height": 900})
            page.on("pageerror", lambda e: print("PAGEERROR", e))
            page.on(
                "console",
                lambda m: print("CONSOLE", m.text) if m.type == "error" else 0,
            )
            for name, act in shots(page, f"{origin}/bus", f"{origin}/synth"):
                if args.only in name:
                    act()
                    page.wait_for_timeout(300)
                    page.screenshot(path=str(args.out / f"{name}.png"))
                    print("shot", name)
            browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
