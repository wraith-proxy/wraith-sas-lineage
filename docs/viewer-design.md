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

A **job box** stands for one job, drawn once, whatever it reads and writes.
`viewer-core.js` lists the boxes (name-line tables, rows, sources, hop ids,
gaps) and `viewer.js` only draws that list.

- The **name line** is the job name, with one line in from each table the job
  reads and one line out to each table it writes, for a table, job or flow
  search. A job that reads no table, or writes none, is a box all the same.
- A job that **reads its own output** has a line each way. The line back has
  ports of its own on the card and on the box, so ELK gives it its own track.
- A **row** stands for one column the job writes among those shown. The lines
  from that column's sources end at the row, and one line leaves the row for
  the column, so lines of different columns never meet in the job. A table
  read or written only through rows has no line to the name; one that has no
  row for it keeps that line.
- A column with **no source column** has a row too: no line in, one line out.
  It says "no source column" only where the data says the job makes the value
  (`generated`, and `made_in` names the job when the table has several
  writers). With a Gap, an error flag, or nothing said, it says "source not
  known" and carries the gap mark. With several writers and none named, there
  is no row. Such a row opens the job in the drawer.
- A row says **copy** (every step an identity copy, judged per step) or
  headlines the first non-copy step. "+N more" counts the other non-copy
  steps of the column in that job, and "N inputs" its source columns. The
  Statement's place is in the tooltip. A row opens its hop in the drawer,
  where each other input of the same column and job is listed.
- A row with a hop that has **no Statement**, or a column with a Gap in that
  job, adds a **gap mark** for each distinct reason, dashed so shape and not
  only colour tells it apart. The reason is in plain words on the row and the
  tooltip (and, for a hop with no Statement, in the drawer and the table
  view), and never uses flag severity colours.
- Two jobs that load the same thing are two boxes.
- The job name opens the job in the drawer. Name and rows work from the
  keyboard.
- Hovering a column highlights its full path: its own rows and lines, not all
  that passes through the same job. **Pin path** (`pin=1`) dims everything off
  the chosen column's path; there is one dim class.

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
Statement column and the no-Statement reason. A column with no source column
has a line too, with "no source column" or "source not known" for its source
and its Gap as the reason. The drawer of such a column says the same, and the
drawer of any column lists its Gaps.

## Interaction

- Pan by dragging; zoom with the wheel or the +/− buttons about the cursor
  (clamped); arrow keys pan 80 px unless a field, the drawer or the table view has
  focus; Fit refits. The viewport is not in the hash.
- A job, job row or column row keeps the keyboard focus after it opens;
  arrows, Escape and "/" still work from it.
- The **minimap** appears only when the graph cannot be read at reading zoom
  (fit scale below about 0.77) and has a dismiss button.
- Every change is a full ELK relayout, with no animation. A search, Depth or
  Direction change refits (one column token centres it at reading zoom). A local
  change (card expand, handle, hop selection) keeps the zoom, holds the clicked
  element still, then pans just enough to show the changed card.
- Disconnected components are laid out separately and packed, so a union
  graph leaves no large empty areas.

## Trail view

One step at a time, from a column back to its source. `trail=` in the hash
puts this view in place of the graph, drawer and table; the header and search
stay. It opens from **Trace back** in the column or hop drawer, or from a
link. It is a page, not a side panel, because the code needs the width.

- **Head**: the column, how many steps go back, its ultimate sources (or the
  source tables past a Gap, or the columns made in a job), and each Gap with
  its reason and place. An end that is not known is said in words. No
  percentage is shown.
- **Comes from**: one button for each source column and job. The chosen one
  decides the code shown; **Step back to** walks to it. The choice is not in
  the hash.
- **Code**: the latest step first. Each step gives its expression and the
  Statement with its lines marked, the Query aliases below. A Statement that
  serves several steps is printed once. Flags come after the code.
- **Keys**: Tab reaches the breadcrumb, sources, Step back and code; `1` to
  `9` choose a source, Enter activates, Backspace goes one step toward the
  start, Escape returns to the graph, `/` goes to search. Arrow keys scroll.
  After each step the heading takes focus, with no focus box. Browser Back
  steps out too. Pasting a list leaves the trail for the graph.
- A link may give a bare column name. If several columns have it, the page
  lists them as links.
- Below 700 px the list sits above the code. Code lines and long names wrap,
  so the page never scrolls sideways.

## Impact view

What a change to one column reaches, ready for a change request: the trail
view's walk in the other direction, and a page like it. `impact=` in the hash
opens it, from **See impact** in the column or hop drawer, on the trail view,
or from a link.

- **The walk**: `viewer-core.js` has one walk with a direction. Up gives the
  trail, down gives the impact, so B is in A's impact exactly when A is on
  B's trail. There is no walk of this in Python.
- **Lists**: columns, tables, jobs and flows, each with its count and its
  distance in hops, **Direct** (one hop) apart from **Indirect**. Flows come
  from the metadata run or the flow inventory.
- **May be reached**: past a Gap only tables are known, so what lies beyond it
  is marked "may be reached" and has a dashed bar. The same goes for a table
  with no known column that the job graph puts downstream. The Gaps passed are
  listed with reason and place. A Gap that reads tables nobody knows is
  counted in a line at the top, because more may be reached.
- **Flags**: a column or job whose hop has a flag says which, in words.
- **Ends**: there is no hop limit (Depth does not apply), as on the trail. A
  circle ends where it meets a column already seen. The column picked is not
  in its own list; if it feeds itself the page says so.
- **Readers**: a job that reads a table reached, with no known use of the
  column, "may be reached" and says which table it reads.
- **Limits**: of a report (`proc print`, `data _null_`) the table it reads is
  known and not its columns, so it is always "may be reached".
- **Copy as text**: one button copies the whole list as plain text. A page
  with no clipboard (plain HTTP) shows the text, selected, to copy by hand.
- **Keys**: Tab reaches the breadcrumb, the button and each column (a link to
  its trail); Escape returns to the graph, `/` goes to search. The heading
  takes focus when the page opens.

`C.impact` works out the lists, `C.impactReport` words them and `C.impactText`
writes them as text, so the page and the copy say the same.

## Hash state

`#q=<tokens,comma>&dir=up|down&depth=1..5|all&x=up:LIB.T,down:LIB.U&open=LIB.T&pin=1&sel=<column>&hop=<hop id>&job=<job>&view=table&trail=<columns>&impact=<column>`

`trail=LIB.T.COL,...` is the way walked back from a column: the column picked
first, the one being read last. `C.trail` and `C.stepBack` work out what it
shows, by the rules of `sas_lineage/trace.py`.

`impact=LIB.T.COL` is the impact view's column. A hash holds `trail` or
`impact`, not both.

Defaults are omitted (`dir` both, `depth` 3). `viewer-core.js` alone parses
and writes the hash (`parseHash`, `formatHash`), and the round trip is exact.
`x=` clears when the tokens, Depth or Direction change; `sel`, `hop` and `job`
are mutually exclusive. Viewport, minimap dismissal and full screen are not in
the hash. Old links keep working: `focus=X` becomes token `X`, and
`focus=X&col=C` becomes token `X.C`.

## Checks

- `tests/test_viewer/test_core_js.py` runs the core under node; under `CI` a
  missing node is a failure, not a skip.
- `tests/test_viewer/test_impact.py` checks the way down against the way up
  on every column of the bus estate, and against the answer key.
- `tests/test_viewer/test_built_page.py` checks the Zensical build: same-site
  resources only, vendored ELK opening no connection, data fetched as
  `data/viewer-data.json`, the nav entry, and the copy byte-identical.
- `tests/test_viewer/test_browser.py` (`@pytest.mark.browser`) is one
  Playwright smoke test on the built page with bus data: cards and edges
  render, the table view toggles, a hash survives a reload, and the trail and
  impact views are used by keys. It runs locally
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
<span class="lin-chip" style="color:var(--lin-ev-columns-export)">columns_export 10.6 / 9.8<svg><line x1="0" x2="100%" y1="4" y2="4" stroke="currentColor" stroke-dasharray="14 3"/></svg></span>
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
<span class="lin-chip" style="color:var(--lin-ev-columns-export)">columns_export 6.3 / 6.7<svg><line x1="0" x2="100%" y1="4" y2="4" stroke="currentColor" stroke-dasharray="14 3"/></svg></span>
<span class="lin-chip" style="color:var(--lin-flag-info)">&#9432; info 7.2 / 7.6</span>
<span class="lin-chip" style="color:var(--lin-flag-warning)">&#9650; warning 6.9 / 7.3</span>
<span class="lin-chip" style="color:var(--lin-flag-error)">&#11043; error 6.1 / 6.5</span>
</div>
</div>

Thresholds: every text token is 4.5:1 or better and every graphic token 3:1
or better on both surfaces; all tokens above clear 5:1. The hairline is
decorative and never carries meaning.
