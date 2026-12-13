# Lineage viewer

Pizza estate lineage from the emitted OpenLineage JSON. Search for a job or a
`libref.table`, then explore its neighbourhood. The page makes no request
outside this site. [Download the events](data/openlineage.json).

<div id="lin-viewer" class="lin-viewer">
  <div class="lin-controls">
    <label>Search
      <input id="lin-search" type="search" list="lin-search-list"
             autocomplete="off" placeholder="job or LIBREF.TABLE">
    </label>
    <datalist id="lin-search-list"></datalist>
    <label>Depth
      <select id="lin-depth"></select>
    </label>
    <fieldset>
      <legend>Direction</legend>
      <label><input type="radio" name="lin-dir" value="up"> Upstream</label>
      <label><input type="radio" name="lin-dir" value="both"> Both</label>
      <label><input type="radio" name="lin-dir" value="down"> Downstream</label>
    </fieldset>
  </div>
  <p id="lin-status" role="status" aria-live="polite"></p>
  <div class="lin-main">
    <div class="lin-canvas"><svg id="lin-graph" role="group"
         aria-label="Lineage graph. The table below lists the same assets."></svg></div>
    <aside id="lin-pane" class="lin-pane" aria-label="Fields and flags">
      <h2 id="lin-pane-title"></h2>
      <h3 id="lin-flags-h">Flags</h3>
      <ul id="lin-pane-flags" class="lin-flaglist"></ul>
      <h3 id="lin-fields-h">Fields</h3>
      <label>Filter fields
        <input id="lin-field-filter" type="search" autocomplete="off">
      </label>
      <ul id="lin-fields" class="lin-fieldlist"></ul>
      <p class="lin-hint">Hover a field to highlight its path, tick it to pin
        it, Escape clears pins.</p>
    </aside>
  </div>
  <h2 id="lin-paths-h">Selected field paths</h2>
  <div id="lin-paths"></div>
  <h2>Table view</h2>
  <p><button id="lin-csv" type="button">Download CSV</button></p>
  <table id="lin-table" class="lin-table">
    <caption>Upstream and downstream assets of the focus node</caption>
    <thead><tr><th>Direction</th><th>Depth</th><th>Kind</th><th>Name</th></tr></thead>
    <tbody></tbody>
  </table>
</div>

<script src="dagre.min.js"></script>
<script src="viewer-core.js"></script>
<script src="viewer.js"></script>
