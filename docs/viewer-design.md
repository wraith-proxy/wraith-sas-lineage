# Lineage viewer

The [lineage viewer](viewer/) is one standalone page, `docs/viewer/index.html`,
that MkDocs copies byte for byte. It draws full lineage for any column from
`viewer/data/viewer-data.json`, with no request off the site: every path is
relative, the layout library (ELK.js 0.12.2, EPL-2.0 notice beside it) is
vendored, and the header links back to the docs (`../`) and the site home.
Page logic splits into `viewer-core.js` (pure functions, no DOM, tested under
node) and `viewer.js` (DOM, ELK, events).

## Running it locally

```bash
scripts/viewer_data.sh   # writes docs/viewer/data/viewer-data.json
uv run zensical serve    # the page is at /viewer/
```

The script runs the same steps as `.gitea/workflows/pages.yml` on the bus
fixture. `docs/viewer/data/` is gitignored.

## Search

The box takes one or many names of four kinds: flow, job, table
(`LIB.TABLE`) and column (`LIB.TABLE.COLUMN`, or a bare column name that
matches every table having it). Committed tokens show as removable chips.

- Matching is case-insensitive and ranked: exact, prefix, word-boundary
  prefix (`.` and `_` split words, so `DELAY` finds `AVG_DELAY_MINS`), then
  "contains" for queries of three or more characters. Lists group by kind and
  show at most 12 per kind with "+N more".
- Enter commits only an exact or prefix hit. A pasted list (comma, newline or
  space) commits its exact matches; every other entry stays as a visible "not
  found" token. A hash token that matches nothing is named in the status line,
  never dropped.
- All tokens draw one union graph. A card shows the rows on any searched
  column's path; a table, job or flow token adds cards but no rows. Each
  searched root has a bold outline and a text badge; a flow token outlines the
  cards of its jobs' datasets.
- Direction (Upstream, Both, Downstream) and Depth (1 to 5, All) are one global
  value each, defaulting to Both and 3. Depth counts dataset-to-dataset hops.
  A big union keeps the "Showing N of M" cap.

## Canvas

A **dataset card** has a header (schema, table name, column count, and a
severity-count flag badge) and **column rows** for only the columns on a
searched or pinned path: name left, type right, one port per row.

- **Row order** is the metadata ordinal when known. Columns without one come
  last, in code-unit order, under a "position unknown" divider; a table with no
  ordinals sorts in code-unit order. A column keeps its place across searches.
  A table that gains metadata later reorders once, when its ordinals arrive.
- **Safety net**: above 20 unexempt rows a card collapses them into one "+N
  more" row naming the hidden columns; edges to hidden rows meet on that row's
  port. Clicking it expands the card in place with a filter box (`open=`).
  Searched rows, pinned rows, the selected hop's rows and the rows on the
  hovered column's path never hide.
- **Boundary handles**: a card at the edge of the drawn graph shows "+N
  upstream" or "+N downstream"; a click adds exactly one hop on that side, on
  top of Depth. They are keyboard-focusable buttons with accessible names.

Column edges run row to row, and each hop is drawn by kind:

- A **plain copy** (every step an identity copy, judged per step) is a **job
  chip** on the edge; clicking it opens the drawer.
- **Non-copy logic** is a **hop node** headlining the first non-copy step, with
  a link to that step's own Statement and "+N more" when other non-copy steps
  follow.
- A hop with **no Statement** keeps its chip or node and adds a **gap mark**,
  dashed so shape and not only colour tells it apart; a non-copy hop shows a
  reason badge. The reason is in plain words in the drawer, the tooltip and the
  table view, and never uses flag severity colours.
- A table pair loaded by several jobs gets one chip listing them ("JOB_A +1"),
  opening the job list in the drawer.
- Hovering a row highlights its full path. **Pin path** (`pin=1`) dims
  everything off the chosen column's path; there is one dim class.

## Drawer, full screen and table view

The **drawer** is the side pane, one component in and out of full screen. It
holds the title, the flags (severity, reason, id, and the hop as
`SOURCE.COL → TARGET.COL (job)`), the column picker, the selected hop's
Statement detail and the field paths (stacked per-path blocks, grouped per hop
on fan-in).

Statement detail shows the Statement text with the step's logic line
highlighted when a search finds a unique match; the metadata location when
that is all there is; the resolved expression (flagged when it cannot be
resolved to one table); and **alias lines** that keep the token as written then
the table's real sources, never an arrow:
`g = work.X · table sources: ODS.TRIP, STG.VEHICLE_PINGS`.

One item shows at a time, and a new selection replaces it. Every selection is a
hash change, so Back is the browser Back. Closing the drawer clears the
selection. **Full screen** uses the Fullscreen API on the page root; the
drawer sits on the right and the canvas refits around it.

Out of full screen the **table view** sits below the canvas with a CSV
download. In full screen a toolbar **Table** toggle (`view=table`) swaps canvas
and table. It lists every job-level link, parallel jobs included, with a
Statement column and the no-Statement reason.

## Interaction

- Pan by dragging; zoom with the wheel or the +/− buttons about the cursor
  (clamped); arrow keys pan 80 px unless a button or input has focus; Fit
  refits. The viewport is not in the hash.
- The **minimap** appears only when the graph cannot be read at reading zoom
  (fit scale below about 0.77) and has a dismiss button.
- Every change is a full ELK relayout, with no animation. A search, Depth or
  Direction change refits (one column token centres it at reading zoom). A local
  change (card expand, handle, hop selection) keeps the zoom, holds the clicked
  element still, then pans just enough to show the changed card.
- Disconnected components are laid out separately and packed, so a union
  graph leaves no large empty areas.

## Hash state

`#q=<tokens,comma>&dir=up|down&depth=1..5|all&x=up:LIB.T,down:LIB.U&open=LIB.T&pin=1&sel=<column>&hop=<hop id>&job=<job>&view=table`

Defaults are omitted (`dir` both, `depth` 3). `viewer-core.js` alone parses
and writes the hash (`parseHash`, `formatHash`), and the round trip is exact.
`x=` clears when the tokens, Depth or Direction change; `sel`, `hop` and `job`
are mutually exclusive. Viewport, minimap dismissal and full screen are not in
the hash. Old links keep working: `focus=X` becomes token `X`, and
`focus=X&col=C` becomes token `X.C`.

## Checks

- `tests/test_viewer/test_core_js.py` runs the core under node; under `CI` a
  missing node is a failure, not a skip.
- `tests/test_viewer/test_built_page.py` checks the Zensical build: same-site
  resources only, vendored ELK opening no connection, data fetched as
  `data/viewer-data.json`, the nav entry, and the copy byte-identical.
- `tests/test_viewer/test_browser.py` (`@pytest.mark.browser`) is one
  Playwright smoke test on the built page with bus data: cards and edges
  render, the table view toggles, a hash survives a reload. It runs locally
  only: it skips without chromium and always skips under `CI`. Run `uv run playwright install
  chromium` once, then `uv run pytest -m browser`. It takes about 6 s (this
  includes the Zensical build and the bus data) plus a one-off browser download
  of roughly half a minute where the cache is cold.
- `scripts/shoot_viewer.py OUT_DIR` takes the acceptance screenshots by hand;
  it is not part of CI.

## Design tokens

`stylesheets/lineage-viewer.css` is the one token source: ink surfaces,
ecto-teal signal, system fonts only, no remote assets. The page links it and
sets `data-md-color-scheme="default"` on `<html>`; the dark scheme follows
Material's `slate`. Each swatch shows its token, its value, and its WCAG ratio
against the canvas and the node fill, measured by
`tests/test_viewer_tokens.py`. Names truncate with an ellipsis only past the
card width, with the full name in the tooltip and accessible name.

## Swatches

<div class="lin-swatches">
<div class="lin-scheme" data-md-color-scheme="slate"><h4>Dark</h4>
<span class="lin-chip" style="color:var(--lin-text)">text 14.6 / 13.5</span>
<span class="lin-chip" style="color:var(--lin-text-muted)">text-muted 9.0 / 8.4</span>
<span class="lin-chip" style="color:var(--lin-job);border-radius:var(--lin-job-radius);border-color:var(--lin-job)">job 12.9 / 12.0, rounded</span>
<span class="lin-chip" style="color:var(--lin-dataset);border-radius:0;border-color:var(--lin-dataset)">dataset 11.5 / 10.6, sharp</span>
<span class="lin-chip" style="color:var(--lin-work);border-radius:0;border-style:dashed;border-color:var(--lin-work)">work 9.0 / 8.4, dashed</span>
<span class="lin-chip" style="color:var(--lin-focus);outline:var(--lin-focus-width) solid var(--lin-focus)">focus 15.3 / 14.2</span>
<span class="lin-chip" style="color:var(--lin-ev-metadata-query)">metadata_query 12.9 / 12.0<svg><line x1="0" x2="100%" y1="4" y2="4" stroke="currentColor"/></svg></span>
<span class="lin-chip" style="color:var(--lin-ev-metadata-macro)">metadata_macro 10.5 / 9.8<svg><line x1="0" x2="100%" y1="4" y2="4" stroke="currentColor" stroke-dasharray="10 4"/></svg></span>
<span class="lin-chip" style="color:var(--lin-ev-parsed-sql)">parsed_sql 9.4 / 8.7<svg><line x1="0" x2="100%" y1="4" y2="4" stroke="currentColor" stroke-dasharray="1.5 4"/></svg></span>
<span class="lin-chip" style="color:var(--lin-ev-log-confirmed)">log_confirmed 13.3 / 12.3<svg><line x1="0" x2="100%" y1="4" y2="4" stroke="currentColor" stroke-dasharray="10 3 2 3"/></svg></span>
<span class="lin-chip" style="color:var(--lin-flag-info)">&#9432; info 11.5 / 10.6</span>
<span class="lin-chip" style="color:var(--lin-flag-warning)">&#9650; warning 11.7 / 10.8</span>
<span class="lin-chip" style="color:var(--lin-flag-error)">&#11043; error 10.1 / 9.3</span>
</div>
<div class="lin-scheme" data-md-color-scheme="default"><h4>Light</h4>
<span class="lin-chip" style="color:var(--lin-text)">text 15.6 / 16.5</span>
<span class="lin-chip" style="color:var(--lin-text-muted)">text-muted 7.6 / 8.0</span>
<span class="lin-chip" style="color:var(--lin-job);border-radius:var(--lin-job-radius);border-color:var(--lin-job)">job 5.2 / 5.5, rounded</span>
<span class="lin-chip" style="color:var(--lin-dataset);border-radius:0;border-color:var(--lin-dataset)">dataset 7.2 / 7.6, sharp</span>
<span class="lin-chip" style="color:var(--lin-work);border-radius:0;border-style:dashed;border-color:var(--lin-work)">work 7.6 / 8.0, dashed</span>
<span class="lin-chip" style="color:var(--lin-focus);outline:var(--lin-focus-width) solid var(--lin-focus)">focus 7.0 / 7.4</span>
<span class="lin-chip" style="color:var(--lin-ev-metadata-query)">metadata_query 5.2 / 5.5<svg><line x1="0" x2="100%" y1="4" y2="4" stroke="currentColor"/></svg></span>
<span class="lin-chip" style="color:var(--lin-ev-metadata-macro)">metadata_macro 7.5 / 7.9<svg><line x1="0" x2="100%" y1="4" y2="4" stroke="currentColor" stroke-dasharray="10 4"/></svg></span>
<span class="lin-chip" style="color:var(--lin-ev-parsed-sql)">parsed_sql 6.7 / 7.1<svg><line x1="0" x2="100%" y1="4" y2="4" stroke="currentColor" stroke-dasharray="1.5 4"/></svg></span>
<span class="lin-chip" style="color:var(--lin-ev-log-confirmed)">log_confirmed 6.8 / 7.1<svg><line x1="0" x2="100%" y1="4" y2="4" stroke="currentColor" stroke-dasharray="10 3 2 3"/></svg></span>
<span class="lin-chip" style="color:var(--lin-flag-info)">&#9432; info 7.2 / 7.6</span>
<span class="lin-chip" style="color:var(--lin-flag-warning)">&#9650; warning 6.9 / 7.3</span>
<span class="lin-chip" style="color:var(--lin-flag-error)">&#11043; error 6.1 / 6.5</span>
</div>
</div>

Thresholds: every text token is 4.5:1 or better and every graphic token 3:1
or better on both surfaces; all tokens above clear 5:1. The hairline is
decorative and never carries meaning.
