/* Lineage viewer page: loads data/viewer-data.json from this site, lays out
   the focus neighbourhood with dagre and draws it as SVG. */
(function () {
  var core = window.LineageCore;
  var NS = document.getElementById("lin-graph").namespaceURI;
  var HEIGHT = 34, GAP_X = 60, GAP_Y = 18;
  var data, byId = {}, state, hover = null, view = null;
  var $ = function (id) { return document.getElementById(id); };

  function el(tag, attrs, parent) {
    var node = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    if (parent) parent.appendChild(node);
    return node;
  }

  function setState(next, replace) {
    state = next;
    var hash = core.formatHash(state);
    if (replace) history.replaceState(null, "", hash);
    else location.hash = hash;
    render();
  }

  function render() {
    $("lin-depth").value = String(state.depth);
    document.querySelectorAll("input[name=lin-dir]").forEach(function (r) {
      r.checked = r.value === state.dir;
    });
    $("lin-search").value = state.focus ? byId[state.focus].name : "";
    view = core.select(data, state);
    $("lin-status").textContent = "Showing " + view.shown + " of " +
      view.total + " assets around " + byId[state.focus].name + ".";
    drawGraph(view);
    drawTable();
    drawPane();
    paint();
  }

  var SEV_LABEL = { info: "info", warning: "warning", error: "error" };

  function sevGlyph(sev, parent) {
    var path = { info: "M0 -6 a6 6 0 1 0 .01 0z",
      warning: "M0 -7 L7 6 H-7 z",
      error: "M-2.5 -6 H2.5 L6 -2.5 V2.5 L2.5 6 H-2.5 L-6 2.5 V-2.5 z" }[sev];
    el("path", { d: path, class: "lin-flag lin-flag-" + sev }, parent);
    if (sev === "info") {
      var i = el("text", { class: "lin-flag-i", y: 3.5, "text-anchor": "middle" }, parent);
      i.textContent = "i";
    }
  }

  function drawBadges(grp, id, width) {
    var counts = core.flagCounts(data, id), x = width - 24;
    ["error", "warning", "info"].forEach(function (sev) {
      if (!counts[sev]) return;
      var b = el("g", { class: "lin-badge", transform: "translate(" + x + " 0)" }, grp);
      var t0 = el("title", {}, b);
      t0.textContent = counts[sev] + " " + SEV_LABEL[sev] + " flag" + (counts[sev] > 1 ? "s" : "");
      sevGlyph(sev, b);
      var n = el("text", { class: "lin-badge-n", x: 9, y: 4 }, b);
      n.textContent = counts[sev];
      x -= 30;
    });
  }

  function activeKeys() {
    return hover ? [hover] : state.cols;
  }

  /* Restyle the drawn edges for the pinned or hovered fields. */
  function paint() {
    var keys = activeKeys(), sel = {};
    keys.forEach(function (k) {
      var e = core.pathEdges(core.trace(data, k));
      Object.keys(e).forEach(function (ek) { sel[ek] = e[ek]; });
    });
    var any = keys.length > 0;
    document.querySelectorAll("#lin-graph .lin-edge").forEach(function (p) {
      var kind = sel[p.getAttribute("data-key")];
      p.classList.toggle("lin-edge-sel", !!kind);
      p.classList.toggle("lin-edge-dim", any && !kind);
      var ev = kind ? kind.replace(/_/g, "-") : "";
      p.style.stroke = kind ? "var(--lin-ev-" + ev + ")" : "";
      p.style.strokeDasharray = kind ? "var(--lin-dash-" + ev + ")" : "";
    });
    document.querySelectorAll("#lin-fields li").forEach(function (li) {
      li.classList.toggle("lin-pinned", state.cols.indexOf(li.getAttribute("data-key")) >= 0);
    });
  }

  function togglePin(key) {
    var cols = state.cols.slice(), i = cols.indexOf(key);
    if (i >= 0) cols.splice(i, 1); else cols.push(key);
    hover = null;
    setState({ focus: state.focus, depth: state.depth, dir: state.dir, cols: cols });
  }

  function text(tag, str, parent, cls) {
    var n = document.createElement(tag);
    n.textContent = str;
    if (cls) n.className = cls;
    if (parent) parent.appendChild(n);
    return n;
  }

  function flagItem(f, parent, where) {
    var li = text("li", "", parent, "lin-flagrow");
    var sv = el("svg", { viewBox: "-8 -8 16 16", width: 14, height: 14, "aria-hidden": "true" });
    sevGlyph(f.severity, sv);
    li.appendChild(sv);
    text("span", " " + f.severity + ": " + (f.reason || "flag") +
      (where ? " (" + where + ")" : ""), li);
    text("code", " " + f.id, li, "lin-flagid");
  }

  function drawPane() {
    var node = byId[state.focus];
    $("lin-pane-title").textContent = (node.kind === "job" ? "Job " : "Dataset ") + node.name;
    var flagList = $("lin-pane-flags");
    flagList.replaceChildren();
    core.flagsOf(data, node.flag_ids).forEach(function (f) { flagItem(f, flagList); });
    var cols = (data.columns || {})[node.id] || {};
    Object.keys(cols).sort().forEach(function (name) {
      core.flagsOf(data, cols[name].flags).forEach(function (f) { flagItem(f, flagList, name); });
    });
    $("lin-flags-h").hidden = !flagList.children.length;

    var filter = $("lin-field-filter");
    filter.hidden = node.kind !== "dataset";
    filter.parentNode.hidden = filter.hidden;
    var list = $("lin-fields");
    list.replaceChildren();
    var rows = node.kind === "dataset" ? core.fieldRows(data, node.id, filter.value) : [];
    $("lin-fields-h").hidden = node.kind !== "dataset";
    rows.forEach(function (r) {
      var li = text("li", "", list, "lin-field");
      li.setAttribute("data-key", r.key);
      var lab = document.createElement("label");
      var cb = document.createElement("input");
      cb.type = "checkbox";
      cb.checked = state.cols.indexOf(r.key) >= 0;
      cb.disabled = !r.traced;
      cb.addEventListener("change", function () { togglePin(r.key); });
      lab.appendChild(cb);
      text("span", " " + r.name, lab);
      li.appendChild(lab);
      if (r.evidence) text("span", " " + r.evidence.replace(/_/g, " "), li, "lin-ev lin-ev-" + r.evidence.replace(/_/g, "-"));
      r.flags.forEach(function (f) {
        var sv = el("svg", { viewBox: "-8 -8 16 16", width: 12, height: 12, role: "img", "aria-label": f.severity + " flag" });
        sevGlyph(f.severity, sv);
        li.appendChild(sv);
      });
      if (r.traced) {
        li.addEventListener("mouseenter", function () { hover = r.key; paint(); });
        li.addEventListener("mouseleave", function () { hover = null; paint(); });
      }
    });
    if (node.kind === "dataset" && !rows.length) text("li", "No matching fields.", list);

    drawPaths();
  }

  function drawPaths() {
    var box = $("lin-paths");
    box.replaceChildren();
    $("lin-paths-h").hidden = !state.cols.length;
    state.cols.forEach(function (key) {
      var k = core.splitKey(key);
      var sec = text("section", "", box, "lin-path");
      text("h4", core.nameOf(data, k.ds) + "." + k.field, sec);
      var tbl = text("table", "", sec, "lin-table");
      var head = tbl.createTHead().insertRow();
      ["From", "To", "Job", "Step path and logic", "Evidence", "Flags"].forEach(function (h) {
        text("th", h, head);
      });
      var body = tbl.createTBody();
      core.trace(data, key).forEach(function (h) {
        var tr = body.insertRow();
        tr.insertCell().textContent = core.nameOf(data, h.from.ds) + "." + h.from.field;
        tr.insertCell().textContent = core.nameOf(data, h.to.ds) + "." + h.to.field;
        tr.insertCell().textContent = core.nameOf(data, h.job);
        tr.insertCell().textContent = h.path.map(function (p) {
          return p.step + ": " + p.logic;
        }).join("  ->  ");
        tr.insertCell().textContent = h.evidence.join(", ").replace(/_/g, " ");
        tr.insertCell().textContent = h.flags.map(function (f) {
          return f.severity + " " + (f.reason || f.id);
        }).join("; ");
      });
      if (!body.rows.length) {
        body.insertRow().insertCell().textContent = "No column lineage recorded.";
      }
    });
  }

  function drawGraph(view) {
    var svg = $("lin-graph");
    svg.replaceChildren();
    var defs = el("defs", {}, svg);
    var marker = el("marker", { id: "lin-arrow", viewBox: "0 0 10 10",
      refX: "9", refY: "5", markerWidth: "7", markerHeight: "7",
      orient: "auto-start-reverse" }, defs);
    el("path", { d: "M0 0 L10 5 L0 10 z", fill: "var(--lin-text-muted)" }, marker);

    var g = new dagre.graphlib.Graph();
    g.setGraph({ rankdir: "LR", nodesep: GAP_Y, ranksep: GAP_X, marginx: 12, marginy: 12 });
    g.setDefaultEdgeLabel(function () { return {}; });
    view.nodes.forEach(function (n) {
      g.setNode(n.id, { width: Math.max(90, n.name.length * 7.4 + 28), height: HEIGHT });
    });
    view.edges.forEach(function (e) { g.setEdge(e[0], e[1]); });
    dagre.layout(g);
    var size = g.graph();
    svg.setAttribute("viewBox", "0 0 " + size.width + " " + size.height);
    svg.setAttribute("width", size.width);
    svg.setAttribute("height", size.height);

    view.edges.forEach(function (e) {
      var a = g.node(e[0]), b = g.node(e[1]);
      var x1 = a.x + a.width / 2, x2 = b.x - b.width / 2, mx = (x1 + x2) / 2;
      el("path", { class: "lin-edge", "data-key": e[0] + "|" + e[1], "marker-end": "url(#lin-arrow)",
        d: "M" + x1 + " " + a.y + " H" + mx + " V" + b.y + " H" + x2 }, svg);
    });

    var order = [];
    view.nodes.forEach(function (n) {
      var p = g.node(n.id);
      var cls = "lin-node lin-" + n.kind + (n.side === "focus" ? " lin-is-focus" : "");
      var label = (n.kind === "job" ? "Job " : "Dataset ") + n.name +
        (n.side === "focus" ? ", focus" : ", " + (n.side === "up" ? "upstream" : "downstream") +
        " " + n.depth) + (view.more[n.id] ? ", " + view.more[n.id] + " more" : "") + flagLabel(n.id);
      var grp = el("g", { class: cls, tabindex: "0", role: "button",
        "aria-label": label, "data-id": n.id,
        transform: "translate(" + (p.x - p.width / 2) + " " + (p.y - p.height / 2) + ")" }, svg);
      el("rect", { width: p.width, height: p.height,
        rx: n.kind === "job" ? "4.8" : "0" }, grp);
      var t = el("text", { x: p.width / 2, y: p.height / 2 + 4, "text-anchor": "middle" }, grp);
      t.textContent = n.name;
      if (view.more[n.id]) {
        var m = el("text", { class: "lin-more", x: p.width / 2, y: p.height + 12,
          "text-anchor": "middle" }, grp);
        m.textContent = "+" + view.more[n.id] + " more";
      }
      drawBadges(grp, n.id, p.width);
      grp.addEventListener("click", function () { focusNode(n.id); });
      order.push({ id: n.id, x: p.x, y: p.y, grp: grp });
    });
    wireKeys(view, order);
  }

  function flagLabel(id) {
    var c = core.flagCounts(data, id);
    var parts = ["error", "warning", "info"].filter(function (k) { return c[k]; })
      .map(function (k) { return c[k] + " " + k; });
    return parts.length ? ", flags: " + parts.join(", ") : "";
  }

  function wireKeys(view, order) {
    var pos = {};
    order.forEach(function (o) { pos[o.id] = o; });
    order.forEach(function (o) {
      o.grp.addEventListener("keydown", function (ev) {
        var next = null;
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          focusNode(o.id);
        } else if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") {
          var right = ev.key === "ArrowRight";
          var e = view.edges.filter(function (e) { return e[right ? 0 : 1] === o.id; })[0];
          if (e) next = pos[e[right ? 1 : 0]];
        } else if (ev.key === "ArrowUp" || ev.key === "ArrowDown") {
          var down = ev.key === "ArrowDown";
          var same = order.filter(function (p) {
            return p.x === o.x && (down ? p.y > o.y : p.y < o.y);
          }).sort(function (a, b) { return Math.abs(a.y - o.y) - Math.abs(b.y - o.y); });
          next = same[0];
        }
        if (next) { ev.preventDefault(); next.grp.focus(); }
      });
    });
  }

  function focusNode(id) {
    setState({ focus: id, depth: state.depth, dir: state.dir, cols: state.cols });
  }

  function drawTable() {
    var body = $("lin-table").tBodies[0];
    body.replaceChildren();
    core.rows(data, state).forEach(function (r) {
      var tr = body.insertRow();
      [r.direction, r.depth, r.kind, r.name].forEach(function (v) {
        tr.insertCell().textContent = v;
      });
    });
  }

  function init() {
    var depth = $("lin-depth");
    for (var d = 0; d <= core.MAX_DEPTH; d++) depth.add(new Option(String(d), String(d)));
    var list = $("lin-search-list");
    data.search.forEach(function (s) {
      var opt = document.createElement("option");
      opt.value = s.name;
      opt.label = s.kind;
      list.appendChild(opt);
    });
    var byName = {};
    data.search.forEach(function (s) { byName[s.name] = s.id; });

    $("lin-search").addEventListener("change", function (ev) {
      if (byName[ev.target.value]) focusNode(byName[ev.target.value]);
    });
    depth.addEventListener("change", function () {
      setState({ focus: state.focus, depth: parseInt(depth.value, 10), dir: state.dir, cols: state.cols });
    });
    document.querySelectorAll("input[name=lin-dir]").forEach(function (r) {
      r.addEventListener("change", function () {
        setState({ focus: state.focus, depth: state.depth, dir: r.value, cols: state.cols });
      });
    });
    $("lin-field-filter").addEventListener("input", drawPane);
    $("lin-csv").addEventListener("click", function () {
      var blob = new Blob([core.toCsv(core.rows(data, state))], { type: "text/csv" });
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "lineage-" + byId[state.focus].name + ".csv";
      a.click();
      URL.revokeObjectURL(a.href);
    });
    document.addEventListener("keydown", function (ev) {
      var tag = ev.target.tagName;
      if (ev.key === "Escape" && state.cols.length) {
        setState({ focus: state.focus, depth: state.depth, dir: state.dir, cols: [] });
      }
      if (ev.key === "/" && tag !== "INPUT" && tag !== "SELECT") {
        ev.preventDefault();
        $("lin-search").focus();
      }
    });
    window.addEventListener("hashchange", function () {
      var next = core.parseHash(location.hash);
      if (next.focus && byId[next.focus]) {
        next.cols = core.knownCols(data, next.cols);
        state = next;
        render();
      }
    });

    var start = core.parseHash(location.hash);
    if (!start.focus || !byId[start.focus]) start.focus = data.default_focus;
    start.cols = core.knownCols(data, start.cols);
    state = start;
    render();
  }

  fetch("data/viewer-data.json").then(function (r) {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  }).then(function (json) {
    data = json;
    data.nodes.forEach(function (n) { byId[n.id] = n; });
    init();
  }).catch(function () {
    $("lin-status").textContent = "Lineage data is not available on this build.";
  });
})();
