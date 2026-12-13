# Viewer design language

Tokens live in `stylesheets/lineage-viewer.css`: ink surfaces, ecto-teal
signal, system fonts only, no remote assets. Dark is the default; the light
scheme follows Material's `data-md-color-scheme` attribute (`default`).
Each swatch shows its token, its value, and its WCAG ratio against the canvas
and the node fill, measured by `tests/test_viewer_tokens.py`.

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

## Shapes

| Element | Shape | Token cue |
|---|---|---|
| Job | rounded rectangle, 0.3 rem radius, gear glyph | `--lin-job` |
| Dataset | sharp rectangle, table glyph | `--lin-dataset` |
| WORK table | sharp rectangle, dashed stroke (`5 3`), smaller | `--lin-work` |
| Rollup | stacked rectangle with count badge | n/a |
| Flag info | circle containing "i" | `--lin-flag-info` |
| Flag warning | triangle | `--lin-flag-warning` |
| Flag error | octagon | `--lin-flag-error` |

A flag badge shows one shape per severity with a count, top right of its node.

## Edge styles

Edges are orthogonal elbows with an arrowhead, 1.5 px, 2.5 px when selected.
Line style, not colour, tells the evidence kinds apart.

| Evidence | Line | Dash token |
|---|---|---|
| `metadata_query` | solid | `--lin-dash-metadata-query` |
| `metadata_macro` | long dash | `--lin-dash-metadata-macro` |
| `parsed_sql` | dotted | `--lin-dash-parsed-sql` |
| `log_confirmed` | dash-dot | `--lin-dash-log-confirmed` |

Apply the dash token as `stroke-dasharray`. A rollup edge is thicker and
labelled with its count. Column edges draw only for selected columns.

## Interaction rules

- Click focuses a node and sets it as the URL hash root; double-click or "+"
  expands one hop.
- Depth stepper 0 to 5 (default 2) and an upstream / both / downstream toggle,
  both written to the hash.
- Hover on a column highlights its path; click pins it.
- Off-path nodes fade to `--lin-dim-opacity` instead of hiding.
- Focus ring is `--lin-focus`, `--lin-focus-width` thick, on every focusable
  node. Keyboard: arrows move between adjacent nodes, Enter focuses, Escape
  clears pins, "/" focuses search.
- A table view mirrors the graph and is the screen-reader path.
- Above about 150 visible nodes, show "Showing N of M" and collapse to
  rollups.
- Motion is off under `prefers-reduced-motion`. Text: titles 13 px, names
  12 px mono, flag ids 10 px uppercase mono; never rendered below 10 px.
