<!-- Desk research for the static OpenLineage viewer, 2026-12-12. Primary sources only
     (official docs, tool repos, package manifests). The datastackhub page was used
     only as a list of tools and is not cited for any UI claim. -->

# Lineage UIs agree on the skeleton, and a static viewer should copy the focus-and-expand pattern

Every surveyed tool shows lineage as a left-to-right graph around one focused asset, loads a few hops by default, and lets the reader expand outwards on demand. None renders a whole estate at once. The strongest ideas for a thousands-of-jobs static viewer are the ones that keep the on-screen node count small: a depth control kept in the URL, per-node collapse, a "showing N of M" warning, and a table view that lists the same upstream and downstream assets as rows. **Primary sources were reached for seven tools** (Marquez, OpenMetadata, DataHub, Microsoft Purview, Atlan, Amundsen, Spline). They were only partly reached for Apache Atlas and Egeria, and not reached for Collibra. Informatica, Alation, MANTA, OvalEdge, data.world, Ataccama, IBM and SAP were not attempted, and nothing is claimed about them.

## What was surveyed and how

The datastackhub list names 13 tools: Collibra, Informatica Enterprise Data Catalog, Alation, Microsoft Purview, Atlan, IBM Knowledge Catalog, MANTA, OvalEdge, data.world, Ataccama ONE, Apache Atlas, OpenMetadata and SAP Data Intelligence. It does not include Marquez, DataHub, Amundsen, Egeria or Spline, which the brief asked to prioritise as open source, so those were added. Claims below cite official docs or the tool's own repository. Where a doc page returned 404 or said nothing on a point, the gap is stated. Screenshots were not inspected, so colour and shape claims come from source code or doc prose only.

## Tool by tool

### Marquez (Apache-2.0, OpenLineage reference backend)

- **Layout and direction.** The web UI draws the graph with a bundled library, `web/libs/graph`, which "uses elkjs to generate layouts and renders them using a custom renderer". Its `useLayout` hook takes `direction: 'right'` by default, so the flow reads left to right, and the layout runs in a web worker ([graph README](https://github.com/MarquezProject/marquez/blob/main/web/libs/graph/README.md), [useLayout.ts](https://github.com/MarquezProject/marquez/blob/main/web/libs/graph/src/layout/useLayout.ts)). The library ships elbow and straight edge components, a zoom/pan SVG, and a mini-map ([tree](https://github.com/MarquezProject/marquez/tree/main/web/libs/graph/src/components)).
- **Node types.** Jobs and datasets are separate React components, `TableLineageJobNode` and `TableLineageDatasetNode`. The job node uses a Font Awesome icon titled "Job" and takes its colour from `runStateColor(job.latestRun.state)`. The dataset node colours a chip with `datasetFacetsStatus(dataset.facets)`, so facet health is surfaced on the node ([job node](https://github.com/MarquezProject/marquez/blob/main/web/src/routes/table-level/TableLineageJobNode.tsx), [dataset node](https://github.com/MarquezProject/marquez/blob/main/web/src/routes/table-level/TableLineageDatasetNode.tsx)). Run state does not apply to our run-less events, but the facet-status chip does.
- **Depth and large graphs.** The action bar has a numeric "Depth" field written to a `depth` URL parameter and a "Full Graph" switch ([ActionBar.tsx](https://github.com/MarquezProject/marquez/blob/main/web/src/routes/table-level/ActionBar.tsx)). Each dataset node has an Expand/Collapse button whose state lives in a `collapsedNodes` URL parameter ([dataset node](https://github.com/MarquezProject/marquez/blob/main/web/src/routes/table-level/TableLineageDatasetNode.tsx)). That makes a view linkable without a server.
- **Column level.** A separate `column-level` route has its own dataset and column node components, a depth field, and zoom controls ([tree](https://github.com/MarquezProject/marquez/tree/main/web/src/routes/column-level)).
- **Search.** A search bar at the top right looks up a job by name and offers a drop-down; selecting a job shows namespace, name, query and run history ([quickstart](https://marquezproject.ai/docs/quickstart)). The quickstart says nothing about layout or depth.
- **OpenLineage.** Native: the API has `OpenLineageResource` and `ColumnLineageResource` ([repo tree](https://github.com/MarquezProject/marquez/tree/main/api/src/main/java/marquez/api)).
- **Stack and licence.** TypeScript, React 19, MUI 5, d3 7, elkjs 0.8; `web/package.json` declares Apache-2.0 ([package.json](https://github.com/MarquezProject/marquez/blob/main/web/package.json)).

### OpenMetadata (Apache-2.0)

- **Layout.** The asset Lineage tab puts the source node on the left. A separate platform lineage map is "a zoomable hierarchical map that starts at an overview and drills down one level at a time", where each node is a group or an asset ([lineage docs](https://docs.open-metadata.org/latest/how-to-guides/data-lineage/explore)). The UI manifest lists `reactflow`, `@dagrejs/dagre` and `elkjs` ([package.json](https://github.com/open-metadata/OpenMetadata/blob/main/openmetadata-ui/src/main/resources/ui/package.json)).
- **Column level.** Clicking a table expands its columns. On the platform map at Field Level, "a line connects a column to the columns it feeds", and each table card has a column search and filter.
- **Depth.** A Lineage Config dialog sets Upstream Depth and Downstream Depth as hop counts; the settings reset the next time a graph opens.
- **Impact analysis.** A tab shows "a table that lists the same upstream and downstream assets as rows instead of nodes on a graph", switchable between asset and column level, with search and visible-column choice. Filters (service, domain, owner, tier) are inclusion-only; a time filter removes edges during traversal.
- **Large graphs.** Extra nodes beyond "Nodes Per Layer" are paginated. Hidden nodes show a "+N More" badge and a "Showing N of M assets" warning; long breadcrumb paths collapse. Rollup edges let one line stand for many asset-level links.
- **OpenLineage.** Not stated in the docs read. The OpenLineage ecosystem page lists Collate, OpenMetadata's commercial sibling, as a consumer ([ecosystem](https://openlineage.io/ecosystem)); the logo list was read from a truncated page, so treat it as indicative.

### DataHub (Apache-2.0)

- **Views.** Lineage appears under a Lineage tab, an Explorer visualization, an Impact Analysis tool and an entity-sidebar summary. The page gives no layout direction or hop limit ([DataHub lineage guide](https://docs.datahub.com/docs/features/feature-guides/lineage)). The web app depends on `reactflow` ([package.json](https://github.com/datahub-project/datahub/blob/master/datahub-web-react/package.json)).
- **Node types.** Tables, Looker views, dashboards, charts, data jobs and ML models. A data pipeline is drawn as a box that contains its tasks.
- **Column level.** Expand a table's columns and hover or click a column that has lineage. For busy graphs, a column's breadcrumb opens lineage for that one column.
- **Large graphs.** Pipeline tasks carry an expand button showing how many upstream or downstream dependencies exist; only one task's upstreams and one task's downstreams expand at a time. A time picker filters edges in the current view. Impact analysis is mentioned but not described.
- **OpenLineage.** Listed as a consumer on the OpenLineage ecosystem page ([ecosystem](https://openlineage.io/ecosystem)); not confirmed in DataHub's own docs here.

### Microsoft Purview, classic catalog (commercial, being retired)

- **Node shapes.** "Datasets are represented by rectangular boxes" and processes "by round-edged boxes" ([Purview lineage guide](https://learn.microsoft.com/en-us/purview/data-gov-classic-lineage-user-guide)). This is the clearest documented job-versus-dataset shape split.
- **Column level.** A left pane lists the dataset's columns with checkboxes; hovering a selected column highlights "all the column instances" along the path; a toggle switches between datasets with any selected column and datasets with all of them. A process node expands, and its columns panel switches between input and output datasets.
- **Depth and large graphs.** "The default view will only show five levels of lineage for the asset in focus"; the rest expands by selecting bubbles on the canvas, and a "More Lineage" toggle hides all bubbles. A filter picks nodes by name. Buttons offer full screen, zoom to fit, zoom, auto align, zoom preview, centre current asset and reset.
- **Other.** Lineage is stitched across systems. The page does not describe layout direction or impact analysis, and it names Airflow lineage but not OpenLineage. Microsoft says governance capabilities enter maintenance mode through 2027-11-12, so treat it as a reference, not a model to follow.

### Atlan (commercial)

- **Interaction.** The focus asset has a home icon; a "+" on its left reveals upstream and on its right downstream. Circular buttons are process nodes, hidden in column-level lineage unless "Show process nodes" is on ([Atlan lineage docs](https://docs.atlan.com/product/capabilities/lineage/how-tos/view-lineage)).
- **Column level.** A "view columns" menu shows 10 columns by default with show-more, search and sort; a column's Lineage tab sets depth up to "Max Depth".
- **Impact and large graphs.** "View impact" lists impacted assets and "Download impact" exports a report. Past 100 assets, Atlan prompts the reader to scroll and click "Show all" again. A Visibility slider fades assets off the selected path. "Find in canvas", a mini-map, fullscreen and a refocus icon aid navigation.

### Amundsen (Apache-2.0)

- Lineage is mostly a link-out. The `tableLineage` option is "intended to link to an external lineage provider", with an optional in-app Upstream/Downstream tab list that "requires backend support"; `columnLineage` has `inAppListEnabled`, `inAppPageEnabled` and a URL generator; `featureLineage` adds an upstream tab ([application_config.md](https://github.com/amundsen-io/amundsen/blob/main/frontend/docs/application_config.md)). The config page describes no graph. Listed as an OpenLineage consumer on the [ecosystem page](https://openlineage.io/ecosystem). A first fetch of the amundsen.io docs redirected to an unrelated domain and was not followed.

### Spline (Apache-2.0)

- The UI is an Angular single-page app that reads the Spline Consumer API from the browser ([spline-ui README](https://github.com/AbsaOSS/spline-ui)). Its manifest uses `@swimlane/ngx-graph` ([ui/package.json](https://github.com/AbsaOSS/spline-ui/blob/develop/ui/package.json)). Gallery images are labelled Execution, Datasource and Plan. Neither repository page mentions OpenLineage or describes layout, depth or flags, so nothing more is claimed.

### Apache Atlas, Egeria and Collibra (partly or not reached)

- **Atlas.** The UI pages on atlas.apache.org returned 404. The REST docs show lineage queried with `depth`, "number of hops", default 3 ([LineageREST](https://atlas.apache.org/api/v2/resource_LineageREST.html)). Column lineage is modelled as `ColumnLineageProcess` ([Hive hook 1.2.0](https://atlas.apache.org/1.2.0/Hook-Hive.html)). UI behaviour is **not verified**.
- **Egeria.** The UI guide pages returned 404. Search surfaced a lineage overview describing horizontal lineage views of design or operational lineage ([lineage overview](https://egeria-project.org/features/lineage-management/overview/)) and a docs change adding `maxHops` and `includeOnlyRelationships` graph options to the Lineage Explorer ([egeria-docs PR 1196](https://github.com/odpi/egeria-docs/pull/1196)). Those two were read as search summaries only, not full pages, so UI behaviour is **not verified**.
- **Collibra.** The one docs URL tried returned 404. **Not reached.**

## Synthesis

### Recurring patterns (nearly all)

1. **Focus plus neighbourhood.** One asset in the centre, a few hops each way (Purview 5, Atlas API 3, OpenMetadata and Marquez user-set), expand on demand (Atlan, Purview, DataHub, OpenMetadata).
2. **Left-to-right flow with layered layout.** Marquez and OpenMetadata use ELK and dagre, the standard layered engines; Atlan and Purview describe upstream on the left.
3. **Two node kinds.** Datasets and processes differ by shape (Purview), icon (Marquez) or button style (Atlan).
4. **Column drill-down is a mode, not the default.** Columns expand in place (OpenMetadata, DataHub, Atlan) or via a checkbox pane (Purview); hover highlights the column path.
5. **Tabular twin of the graph.** OpenMetadata and Atlan give an impact list or export beside the canvas.
6. **Navigation chrome.** Search, mini-map, zoom to fit, fullscreen, recentre (Purview, Atlan, Marquez).

### Ideas worth stealing

- **State in the URL** (Marquez `depth`, `collapsedNodes`): works with no server and makes views shareable from a static site.
- **"Showing N of M" plus "+N more"** (OpenMetadata): honest about truncation.
- **Facet status on the node** (Marquez dataset chip): maps directly to `wraith_dataset` flag ids.
- **Column checkbox pane with an any/all toggle** (Purview): suits wide SAS tables with many derived columns.
- **Visibility fade for off-path assets** (Atlan) instead of removing them.
- **Rollup edges** (OpenMetadata): one line for many asset-level links, for libref-level overview.
- **Download impact** (Atlan): a CSV from the same data.

### Anti-patterns

- Rendering the whole graph by default. Atlan has to prompt past 100 assets; OpenMetadata paginates per layer.
- Colour as the only carrier of state. No surveyed doc mentions a non-colour cue; our design should add one.
- Settings that reset on reload (OpenMetadata depth) when the URL could hold them.
- Run-state vocabulary on run-less data (Marquez job colour); we have no runs, so use flags and triggers.
- Server-dependent layout or live API reads (Marquez, Spline, Purview); not possible in a static site.

### Reuse versus build

| Component | Licence | Verdict |
|---|---|---|
| Marquez `web/libs/graph` | Apache-2.0 (package declares it) | Read for design only. It is React, MUI and worker-bound, so it is heavy for a static MkDocs page. |
| elkjs | EPL-2.0 OR GPL-3.0-or-later | Best layered layout, but needs a worker file and the licence needs a notice. |
| dagre | MIT | Small and synchronous; adequate for a few hundred nodes in a neighbourhood. |
| reactflow (xyflow) | MIT | Used by OpenMetadata and DataHub; needs React, so out of scope for a no-build page. |
| d3 | ISC | Marquez uses it; usable for zoom and pan only. |

Licences are from each project's GitHub licence field or manifest, not legal advice. **Recommendation: build** a small viewer with plain SVG and vendored dagre (MIT), since no surveyed UI component is built for a no-server, no-remote-asset page.

## Recommendations for the static viewer, ranked

1. **Focus-and-neighbourhood view, never the full graph.** Default depth 2 each way, expandable, with a "Showing N of M" notice and "+N more" badges. Justified by Purview (5-level default), OpenMetadata (paging, warnings), Atlan (100-asset prompt), Marquez.
2. **Encode view state in the URL hash.** Focus node, depth, collapsed nodes and selected columns, as Marquez does for `depth` and `collapsedNodes`. This fits a static site and gives shareable links for tickets.
3. **Job-versus-dataset shape and icon split, with flags on the node.** Rounded rectangle for jobs, sharp rectangle for datasets (Purview), a flag chip on the node (Marquez facet status). Surfaces `wraith_job` and `wraith_dataset` flags without opening a panel.
4. **A table twin: impact list plus CSV.** Rows of upstream and downstream assets with depth, evidence kind and flags (OpenMetadata Impact Analysis, Atlan "Download impact"). It scales to thousands of jobs better than any canvas and is accessible.
5. **Column drill-down as a side pane with hover highlight.** Checkbox list with name filter and an any/all toggle (Purview), column edges drawn only for selected columns (OpenMetadata, DataHub), evidence and logic in the edge description.
6. **Search first.** An index over `libref.table` and job names, with a drop-down (Marquez, Purview filter, Atlan "Find in canvas"). Precompute it at build time.
7. **Rollup edges at libref level** as the overview, drilling into tables (OpenMetadata platform map).
8. **Nav chrome:** zoom to fit, recentre, mini-map once above about 50 nodes, fullscreen (Purview, Atlan, Marquez).

## Design language draft

### Basis and surfaces

Brand source: the Ghost Stack stylesheet in the sibling `wraith-modelgen` repo (`docs/stylesheets/extra.css`): ink surfaces, ecto-teal signal `#5eead4`, system fonts only, no remote assets, contrast ratios in comments. The viewer inherits MkDocs Material variables where they exist and defines only the lineage-specific tokens below. Ratios are WCAG 2.x, computed for this note against the stated surface; the brand file's own figures (ecto 12.9:1, `#7dd3fc` 10.6:1 on code, `#a7b4c2` 9.0:1) agree with them.

| Surface | Dark (default) | Light |
|---|---|---|
| Canvas | `#0b1016` (brand ink) | `#f7f9fb` |
| Node fill | `#111922` (brand code bg) | `#ffffff` |
| Hairline | `#22303d` (decorative only, 1.4:1) | `#d5dde5` (decorative only, 1.3:1) |
| Body text | `#d9e2ec`, 14.6:1 | `#15202b`, 15.6:1 |
| Secondary text | `#a7b4c2`, 9.0:1 | `#44525f`, 7.6:1 |

### Colour tokens by role

All foreground ratios are against the canvas, with the node-fill ratio second. Colours reuse the brand's own code-highlight hues, which already carry ratios in both modes.

| Role | Dark | Ratio | Light | Ratio | Non-colour cue | Source |
|---|---|---|---|---|---|---|
| Job node stroke | `#5eead4` | 12.9 / 12.0 | `#0f766e` | 5.2 / 5.5 | rounded rectangle, gear glyph | brand ecto; Purview round-edged process |
| Dataset node stroke | `#7dd3fc` | 11.5 / 10.6 | `#075985` | 7.2 / 7.6 | sharp rectangle, table glyph | brand constant hue; Purview rectangles |
| Intermediate dataset | `#a7b4c2` | 9.0 / 8.4 | `#44525f` | 7.6 / 8.0 | dashed stroke, smaller | brand muted; temporary or work tables |
| Focus ring | `#a5f3fc` | 15.3 / 14.2 | `#0b5c7a` | 7.0 / 7.4 | 3 px stroke | brand accent |
| Edge, declared in metadata | `#5eead4` | 12.9 / 12.0 | `#0f766e` | 5.2 / 5.5 | solid line | brand ecto |
| Edge, parsed from code | `#c4a7ff` | 9.4 / 8.7 | `#6d28d9` | 6.7 / 7.1 | long-dash line | brand keyword hue |
| Edge, inferred | `#a7b4c2` | 9.0 / 8.4 | `#44525f` | 7.6 / 8.0 | dotted line | brand muted |
| Flag, info | `#7dd3fc` | 11.5 / 10.6 | `#075985` | 7.2 / 7.6 | "i" in a circle | brand constant hue |
| Flag, warning | `#fbbf77` | 11.7 / 10.8 | `#9a3412` | 6.9 / 7.3 | triangle | brand number hue |
| Flag, error | `#fca5a5` | 10.1 / 9.3 | `#b91c1c` | 6.1 / 6.5 | octagon | not in brand; added, same lightness band |

The three evidence kinds (declared, parsed, inferred) are placeholders: the real kinds come from the `wraith_dataset` per-field evidence once its vocabulary is fixed. Line style, not hue, must distinguish them, because no surveyed tool offers a colour-independent cue and a reader may be colour-blind. The error colour is the only token outside the brand file.

### Typography

System stacks only, as in the brand file (`system-ui` family for text, `ui-monospace` family for code). Node titles in the text stack at 13 px, weight 600. `libref.table` names, field names and step paths in the mono stack at 12 px. Flag ids in mono at 10 px uppercase, as the brand file already styles small mono labels. Minimum rendered size 11 px; zoom never scales text below it, since the canvas switches to a collapsed rollup first.

### Node and edge shapes

- Layered, left-to-right, upstream left (Marquez `direction: 'right'`, Purview, Atlan).
- **Job:** rounded rectangle, 0.3 rem radius (brand `--ghost-radius`), title plus a one-line trigger and flow summary from `wraith_job`.
- **Dataset:** sharp-cornered rectangle, title plus a field count; fields list when expanded (OpenMetadata, DataHub).
- **Rollup node:** stacked rectangle with a count badge (OpenMetadata "+N More").
- **Edges:** orthogonal elbow lines with an arrowhead, 1.5 px, 2.5 px when selected. Column edges are drawn only for selected columns (Purview, OpenMetadata). A rollup edge is drawn thicker and labelled with its count.
- **Flag badge:** top-right of the node, one badge per severity with a count, never a row of ids.

### Interaction rules

- Click a node to focus and set it as the URL hash root; double-click or "+" expands one hop (Atlan, Purview bubbles).
- A depth stepper (0 to 5, default 2) and an "upstream / both / downstream" toggle (OpenMetadata, Marquez). Both are written to the hash.
- Hover on a column highlights its path; click pins it (Purview, DataHub).
- A visibility toggle fades off-path nodes to 35% instead of hiding them (Atlan).
- A side panel shows `wraith_job` or `wraith_dataset` details: flags, evidence per field, step path and logic, in plain text with copy buttons.
- A table tab mirrors the graph with columns for depth, kind, evidence and flags, plus a CSV button (OpenMetadata, Atlan).
- Keyboard: arrow keys move between adjacent nodes, Enter focuses, Escape clears pins, "/" focuses search. Every node is a focusable element with an accessible name; the table twin is the screen-reader path.
- When the visible set exceeds about 150 nodes, show "Showing N of M" and collapse to rollups rather than rendering more (OpenMetadata, Atlan's 100-asset prompt).
- Pointer-only features always have a keyboard route; motion is off when `prefers-reduced-motion` is set.

### Light and dark

Dark is the default, following the brand file's ink theme. Light follows the brand's `#f7f9fb` scheme. The viewer reads Material's `data-md-color-scheme` attribute and switches token sets without a reload. Fills and strokes come only from the CSS variables above, so both modes are verified by the same table. No gradients, shadows or images; hairlines carry no meaning on their own.
