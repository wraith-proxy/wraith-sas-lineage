/* Lineage viewer v2: DOM, ELK layout and events. All pure logic lives in
   viewer-core.js; this file never joins keys into strings for state, and
   every selection is a hash change written by the core. */
(function () {
  "use strict";

  var C = window.LineageCore;
  var NS = document.getElementById("lin-svg").namespaceURI;
  var HEAD_H = 40, ROW_H = 22, DIV_H = 18, FILT_H = 34, FOOT_H = 26;
  var MIN_CARD_W = 270, MAX_CARD_W = 460, CHAR_W = 7.2;
  var JOB_H = 28, JOBROW_H = 36, GAP_H = 20, MIN_JOB_W = 200, MAX_JOB_W = 340;
  var BACK_DY = 9;
  var READ_ZOOM = 1, MINIMAP_BELOW = 0.77, MIN_K = 0.05, MAX_K = 3;
  var PAN_STEP = 80;

  function $(id) { return document.getElementById(id); }
  function el(tag, attrs, parent, text) {
    var e = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function h(tag, attrs, parent, text) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  function clip(s, n) {
    s = String(s);
    return s.length > n ? s.slice(0, Math.max(1, n - 1)) + "…" : s;
  }
  function fitChars(s, width) { return clip(s, Math.floor(width / CHAR_W)); }
  function short(id) { return String(id).slice(String(id).indexOf(":") + 1); }
  function words(s) { return String(s).split("_").join(" "); }
  function onActivate(node, fn) {
    node.addEventListener("click", function (ev) { ev.stopPropagation(); fn(ev); });
    node.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); ev.stopPropagation(); fn(ev); }
    });
  }

  var elk = new ELK();
  var data = null, state = C.parseHash(""), prevState = null, g = null;
  var view = { x: 0, y: 0, k: 1 }, bounds = { w: 1, h: 1 }, fitK = 1;
  var pending = {}, renderSeq = 0, hover = null, hoverTimer = null, leaveTimer = null;
  var filters = {}, reg = null, pos = {}, mmDismissed = false;

  /* ---------- state: the hash, only through the core ---------- */

  function go(patch, opts) {
    var next = C.update(state, patch);
    pending = opts || {};
    var hash = C.formatHash(next);
    if (hash === C.formatHash(state)) { render(); return; }
    location.hash = hash;
  }
  function hrefFor(patch) { return C.formatHash(C.update(state, patch)) || "#"; }
  function addToken(text) {
    var have = state.tokens.some(function (t) { return t.toUpperCase() === text.toUpperCase(); });
    go({ tokens: have ? state.tokens : state.tokens.concat([text]), trail: [], impact: null });
  }
  function closeDrawer() { go({ sel: null, hop: null, job: null }); }

  /* ---------- cards: geometry ---------- */

  function cardRows(c) {
    var f = (filters[c.ds] || "").toUpperCase();
    if (!c.expanded || !f) return c.rows;
    var hidden = [], rows = [];
    c.rows.forEach(function (r) {
      if (r.type === "row" && !r.exempt && r.col.toUpperCase().indexOf(f) < 0) hidden.push(r.col);
      else rows.push(r);
    });
    if (hidden.length) {
      rows = rows.filter(function (r) { return r.type !== "more"; });
      rows.push({ type: "more", count: hidden.length, cols: hidden, filtered: true,
                  label: hidden.length + " hidden by filter", title: hidden.join(", ") });
    }
    return rows;
  }

  function cardGeom(c) {
    var rows = cardRows(c), items = [], y = HEAD_H, width = MIN_CARD_W;
    var filterY = null;
    if (c.expanded) { filterY = y; y += FILT_H; }
    rows.forEach(function (r) {
      if (r.type === "divider") { items.push({ r: r, y: y, h: DIV_H }); y += DIV_H; return; }
      items.push({ r: r, y: y, h: ROW_H }); y += ROW_H;
      if (r.type === "row") {
        var f = data.columns[c.ds][r.col] || {};
        width = Math.max(width, (r.col.length + (f.type || "").length) * CHAR_W + 48);
      }
    });
    width = Math.min(MAX_CARD_W, Math.max(width, (c.table.length + String(c.columnCount).length + 9) * CHAR_W + 80));
    var footY = null;
    if (c.up || c.down) { footY = y + 4; y += FOOT_H + 4; }
    else if (items.length) y += 6;
    return { items: items, width: Math.ceil(width), height: y, filterY: filterY, footY: footY, rows: rows };
  }

  /* ---------- the ELK graph ---------- */

  function port(id, x, y, side) {
    return { id: id, x: x, y: y, width: 1, height: 1,
             layoutOptions: { "elk.port.side": side } };
  }

  /* One node per job: a pair of ports for the name line, and one per row. */
  function jobGeom(box) {
    var rows = [], y = JOB_H, width = Math.max(MIN_JOB_W, short(box.job).length * 8 + 24);
    box.rows.forEach(function (r) {
      var marks = r.gap ? r.gap.texts : [];
      var hgt = JOBROW_H + marks.length * GAP_H;
      rows.push({ r: r, y: y, h: hgt });
      y += hgt;
      width = Math.max(width, (r.name.length + rowNote(r).length) * CHAR_W + 30,
        rowText(r).length * 6.6 + 20);
      marks.forEach(function (m) { width = Math.max(width, m.length * 5.8 + 40); });
    });
    return { rows: rows, width: Math.ceil(Math.min(MAX_JOB_W, width)), height: y + (rows.length ? 6 : 0) };
  }
  function rowText(r) { return r.step ? r.step + ": " + r.logic : r.logic; }
  function rowNote(r) {
    return [r.more ? "+" + r.more + " more" : "",
            r.sources.length > 1 ? r.sources.length + " inputs" : ""].filter(Boolean).join(" · ");
  }

  function buildElk() {
    var children = [], edges = [], metas = {}, cards = {}, nodeMeta = {}, nseq = 0;
    var FIXED = { "elk.portConstraints": "FIXED_POS" };
    g.cards.forEach(function (c) {
      var id = "c" + (nseq++), geom = cardGeom(c), ports = [];
      var info = { id: id, card: c, geom: geom, ports: {}, elkPorts: ports, portY: {} };
      cards[c.ds] = info; nodeMeta[id] = { type: "card", info: info };
      function addPorts(tag, y) {
        info.portY[tag] = y;
        ports.push(port(id + "." + tag + ".W", 0, y, "WEST"));
        ports.push(port(id + "." + tag + ".E", geom.width, y, "EAST"));
      }
      addPorts("h", HEAD_H / 2);
      geom.items.forEach(function (it, i) {
        if (it.r.type === "row") { it.tag = "r" + i; addPorts(it.tag, it.y + ROW_H / 2); info.ports[it.r.col] = it.tag; }
        else if (it.r.type === "more") { it.tag = "m"; addPorts("m", it.y + ROW_H / 2); info.more = "m"; }
      });
      children.push({ id: id, width: geom.width, height: geom.height, layoutOptions: FIXED, ports: ports });
    });
    function portOf(key) {
      var info = cards[key.ds];
      return { ds: key.ds, tag: info.ports[key.col] || info.more || "h" };
    }
    function endpoint(key, side) {
      var info = cards[key.ds];
      return info ? info.id + "." + portOf(key).tag + "." + side : null;
    }
    var eseq = 0, byEnds = {};
    /* Hidden columns share a port, so lines with the same ends are one. */
    function addEdge(a, b, hops, meta) {
      if (!a || !b) return;
      var k = a + " " + b;
      if (!byEnds[k]) {
        var id = "e" + (eseq++); edges.push({ id: id, sources: [a], targets: [b] });
        byEnds[k] = metas[id] = Object.assign({ hops: [] }, meta);
      }
      byEnds[k].hops = byEnds[k].hops.concat(hops);
    }
    /* A line back into the job that writes the table starts and ends on
       ports of its own, so that ELK gives it a track of its own. */
    var backs = {};
    function backEnd(end) {
      if (!end) return null;
      var info = cards[end.ds], id = end.ds + " " + end.tag;
      if (!backs[id]) {
        var y = info.portY[end.tag] + BACK_DY;
        info.elkPorts.push(port(info.id + "." + end.tag + "b.E", info.geom.width, y, "EAST"));
        backs[id] = info.id + "." + end.tag + "b.E";
      }
      return backs[id];
    }
    g.boxes.forEach(function (box) {
      var id = "j" + (nseq++), geom = jobGeom(box), ports = [];
      var writes = {};
      box.writes.forEach(function (ds) { writes[ds] = true; });
      geom.rows.forEach(function (it) { writes[it.r.to.ds] = true; });
      var name = short(box.job);
      function addPorts(tag, y) {
        ports.push(port(id + "." + tag + ".W", 0, y, "WEST"));
        ports.push(port(id + "." + tag + ".E", geom.width, y, "EAST"));
      }
      addPorts("h", JOB_H / 2);
      children.push({ id: id, width: geom.width, height: geom.height, layoutOptions: FIXED, ports: ports });
      nodeMeta[id] = { type: "job", box: box, geom: geom };
      box.reads.forEach(function (ds) {
        if (!cards[ds]) return;
        var meta = { table: true, from: short(ds), to: name };
        if (!writes[ds]) return addEdge(cards[ds].id + ".h.E", id + ".h.W", [], meta);
        ports.push(port(id + ".hb.W", 0, JOB_H / 2 + BACK_DY, "WEST"));
        addEdge(backEnd({ ds: ds, tag: "h" }), id + ".hb.W", [], meta);
      });
      box.writes.forEach(function (ds) {
        if (cards[ds]) addEdge(id + ".h.E", cards[ds].id + ".h.W", [], { table: true, from: name, to: short(ds) });
      });
      geom.rows.forEach(function (it, i) {
        var tag = "r" + i, at = it.y + JOBROW_H / 2, own = false;
        var key = it.r.sources.length ? null : it.r.to;
        var ev = it.r.evidence ? it.r.evidence.split("_").join("-") : "";
        var row = name + ": " + C.colName(it.r.to);
        addPorts(tag, at);
        it.r.sources.forEach(function (src) {
          var meta = { ev: ev, from: C.colName(src.from), to: row };
          if (!writes[src.from.ds] || !cards[src.from.ds]) {
            return addEdge(endpoint(src.from, "E"), id + "." + tag + ".W", [src.hop], meta);
          }
          if (!own) ports.push(port(id + "." + tag + "b.W", 0, at + BACK_DY, "WEST"));
          own = true;
          addEdge(backEnd(portOf(src.from)), id + "." + tag + "b.W", [src.hop], meta);
        });
        addEdge(id + "." + tag + ".E", endpoint(it.r.to, "W"),
                it.r.sources.map(function (src) { return src.hop; }),
                { ev: ev, from: row, to: C.colName(it.r.to), key: key });
      });
    });
    return {
      graph: { id: "root", children: children, edges: edges, layoutOptions: {
        "elk.algorithm": "layered", "elk.direction": "RIGHT",
        "elk.edgeRouting": "ORTHOGONAL",
        "elk.separateConnectedComponents": "true",
        "elk.spacing.componentComponent": "50",
        "elk.layered.spacing.nodeNodeBetweenLayers": "70",
        "elk.spacing.nodeNode": "22",
        "elk.layered.spacing.edgeEdgeBetweenLayers": "8",
        "elk.layered.nodePlacement.strategy": "BRANDES_KOEPF",
      } },
      metas: metas, nodeMeta: nodeMeta, cards: cards,
    };
  }

  /* ---------- drawing ---------- */

  function pathD(sec) {
    var pts = [sec.startPoint].concat(sec.bendPoints || [], [sec.endPoint]);
    return "M" + pts.map(function (p) { return p.x + "," + p.y; }).join("L");
  }

  function sevShape(sev, cx, cy) {
    if (sev === "error") return ["polygon", { points: cx + "," + (cy - 7) + " " + (cx + 7) + "," + cy + " " + cx + "," + (cy + 7) + " " + (cx - 7) + "," + cy }];
    if (sev === "warning") return ["polygon", { points: cx + "," + (cy - 7) + " " + (cx + 8) + "," + (cy + 6) + " " + (cx - 8) + "," + (cy + 6) }];
    return ["circle", { cx: cx, cy: cy, r: 6.5 }];
  }

  function flagBadges(parent, c, width) {
    var x = width - 8, used = 0;
    ["error", "warning", "info"].forEach(function (sev) {
      var n = c.flagCounts[sev];
      if (!n) return;
      var w = 14 + String(n).length * 7 + 4; x -= w; used += w + 4;
      var label = n + " " + sev + " flag" + (n > 1 ? "s" : "");
      var b = el("g", { class: "lin-flagb lin-sev-" + sev, role: "img", "aria-label": label }, parent);
      el("title", {}, b, label + " on this table and its columns");
      var s = sevShape(sev, x + 7, 12);
      el(s[0], s[1], b);
      el("text", { x: x + 17, y: 16 }, b, String(n));
      x -= 4;
    });
    return used;
  }


  function drawCard(parent, info, n) {
    var c = info.card, geom = info.geom, w = geom.width;
    var isRoot = c.roots.length > 0;
    var cls = "lin-card" + (isRoot ? " lin-root" : "");
    var grp = el("g", { class: cls, transform: "translate(" + n.x + "," + n.y + ")",
      role: "group", tabindex: 0,
      "aria-label": (c.temporary ? "Temporary table " : "Table ") + c.name + ", " + c.columnCount + " columns" + (c.exported ? ", exported" : "") + (isRoot ? ", searched" : "") }, parent);
    el("title", {}, grp, c.name);
    pos["card:" + c.ds] = { x: n.x, y: n.y, w: w, h: geom.height };
    var rowKeys = [];
    el("rect", { class: "lin-body", width: w, height: geom.height, rx: 4 }, grp);
    el("rect", { class: "lin-head", x: 1, y: 1, width: w - 2, height: HEAD_H - 2, rx: 3 }, grp);
    el("text", { class: "lin-lib", x: 10, y: 15 }, grp,
      [c.schema, c.temporary && "temporary", c.exported && "exported"]
        .filter(Boolean).join(" · "));
    el("text", { class: "lin-title", x: 10, y: 32 }, grp, fitChars(c.table, w - 110));
    el("text", { class: "lin-count", x: w - 10, y: 32, "text-anchor": "end" }, grp, c.columnCount + " cols");
    var used = flagBadges(grp, c, w);
    if (isRoot) {
      var pw = 58, px = w - used - 8 - pw;
      var pill = el("g", {}, grp);
      el("title", {}, pill, "Searched: " + c.roots.map(function (r) { return r.text; }).join(", "));
      el("rect", { class: "lin-pill", x: px, y: 5, width: pw, height: 15, rx: 7.5 }, pill);
      el("text", { class: "lin-pilltxt", x: px + pw / 2, y: 16, "text-anchor": "middle" }, pill, "searched");
    }
    if (geom.filterY !== null) drawFilter(grp, c, w, geom.filterY);
    geom.items.forEach(function (it) {
      var r = it.r;
      if (r.type === "divider") {
        el("rect", { class: "lin-divrow", x: 1, y: it.y, width: w - 2, height: DIV_H }, grp);
        el("text", { class: "lin-divtxt", x: 12, y: it.y + 12.5 }, grp, r.label);
      } else if (r.type === "more") drawMore(grp, c, w, it);
      else {
        var f = data.columns[c.ds][r.col] || {}, key = { ds: c.ds, col: r.col };
        var isHit = g.tokens.some(function (t) {
          return t.kind === "column" && t.cols.some(function (k) { return C.sameKey(k, key); });
        });
        var full = c.name + "." + r.col + (f.type ? " (" + f.type + ")" : "");
        var row = el("g", { role: "button", tabindex: 0, class: "lin-rowg", "aria-label": full + ". Select" }, grp);
        el("title", {}, row, full);
        var selected = state.sel && C.sameKey(state.sel, key);
        el("rect", { class: "lin-row" + (isHit ? " lin-hit" : "") + (selected ? " lin-sel" : ""), x: 1, y: it.y, width: w - 2, height: ROW_H }, row);
        var typeW = (f.type || "").length * CHAR_W;
        el("text", { x: 12, y: it.y + 15 }, row, fitChars(r.col, w - 36 - typeW));
        if (f.type) el("text", { class: "lin-type", x: w - 10, y: it.y + 15, "text-anchor": "end" }, row, f.type);
        [0, w].forEach(function (x) { el("circle", { class: "lin-port", cx: x, cy: it.y + ROW_H / 2, r: 3 }, grp); });
        onActivate(row, function () { go({ sel: key }, { anchor: "card:" + c.ds, ax: row }); });
        row.addEventListener("pointerenter", function () { hoverStart(key); });
        row.addEventListener("pointerleave", hoverEnd);
        row.addEventListener("focus", function () { hoverStart(key); });
        row.addEventListener("blur", hoverEnd);
        reg.rows.push({ key: key, node: row.firstChild.nextSibling });
        rowKeys.push(key);
      }
    });
    if (geom.footY !== null) drawHandles(grp, c, w, geom.footY);
    reg.cards.push({ el: grp, keys: rowKeys });
    grp.addEventListener("click", function () {
      var first = geom.items.filter(function (i) { return i.r.type === "row"; })[0];
      if (first) go({ sel: { ds: c.ds, col: first.r.col } }, { anchor: "card:" + c.ds });
    });
  }

  function drawMore(grp, c, w, it) {
    var r = it.r;
    var label = r.filtered ? r.label : r.label + ": " + r.cols.join(", ");
    var g2 = el("g", r.filtered ? {} : { role: "button", tabindex: 0,
      "aria-label": "Show " + r.count + " more columns of " + c.name + ": " + r.cols.slice(0, 8).join(", ") }, grp);
    el("title", {}, g2, r.title);
    el("rect", { class: "lin-morerow", x: 1, y: it.y, width: w - 2, height: ROW_H }, g2);
    el("text", { class: "lin-morerow", x: 12, y: it.y + 15 }, g2, fitChars(label, w - 24));
    [0, w].forEach(function (x) { el("circle", { class: "lin-port", cx: x, cy: it.y + ROW_H / 2, r: 3 }, grp); });
    if (!r.filtered) {
      onActivate(g2, function () {
        go({ open: state.open.concat([c.ds]) }, { anchor: "card:" + c.ds, ax: g2, reveal: c.ds });
      });
    }
  }

  function drawFilter(grp, c, w, y) {
    var foreign = el("foreignObject", { x: 1, y: y, width: w - 2, height: FILT_H }, grp);
    var box = h("div", {}, foreign);
    var inp = h("input", { type: "search", placeholder: "Filter columns", "aria-label": "Filter columns of " + c.name }, box);
    inp.value = filters[c.ds] || "";
    inp.setAttribute("data-ds", c.ds);
    ["click", "pointerdown", "keydown"].forEach(function (t) { inp.addEventListener(t, function (e) { e.stopPropagation(); }); });
    var timer;
    inp.addEventListener("input", function () {
      filters[c.ds] = inp.value; clearTimeout(timer);
      timer = setTimeout(function () { pending = { anchor: "card:" + c.ds, refocus: c.ds }; render(); }, 150);
    });
    var b = h("button", { type: "button" }, box, "Collapse");
    b.addEventListener("pointerdown", function (e) { e.stopPropagation(); });
    b.addEventListener("click", function (e) {
      e.stopPropagation(); delete filters[c.ds];
      go({ open: state.open.filter(function (d) { return d !== c.ds; }) }, { anchor: "card:" + c.ds, reveal: c.ds });
    });
  }

  function drawHandles(grp, c, w, y) {
    [["up", c.up, 8], ["down", c.down, null]].forEach(function (sd) {
      var side = sd[0], n = sd[1];
      if (!n) return;
      var label = "+" + n + " " + (side === "up" ? "upstream" : "downstream");
      var bw = label.length * 7.4 + 18, x = side === "up" ? 8 : w - 8 - bw;
      var b = el("g", { class: "lin-handle", role: "button", tabindex: 0,
        "aria-label": "Show " + n + " more " + side + "stream of " + c.name }, grp);
      el("rect", { x: x, y: y, width: bw, height: FOOT_H - 4, rx: 4 }, b);
      el("text", { x: x + 8, y: y + 14 }, b, label);
      onActivate(b, function () {
        var have = state.x.some(function (e) { return e.side === side && e.ds === c.ds; });
        go({ x: have ? state.x : state.x.concat([{ side: side, ds: c.ds }]) }, { anchor: "card:" + c.ds, ax: b, reveal: c.ds });
      });
    });
  }


  function drawGap(parent, x, y, w, gap) {
    var grp = el("g", { class: "lin-gap" }, parent);
    el("rect", { x: x, y: y, width: w, height: 16, rx: 3 }, grp);
    el("path", { d: "M" + (x + 5) + "," + (y + 11) + "L" + (x + 11) + "," + (y + 5) }, grp);
    el("text", { x: x + 15, y: y + 11.5 }, grp, fitChars(gap.text, (w - 18) * 1.25));
    el("title", {}, grp, gap.text);
  }

  function drawJob(parent, nm, n) {
    var box = nm.box, w = nm.geom.width, name = short(box.job), all = [], bare = [];
    var head = el("g", { class: "lin-job" + (state.job === box.job ? " lin-sel" : ""),
      transform: "translate(" + n.x + "," + n.y + ")", role: "button", tabindex: 0,
      "aria-label": "Job " + name + ". Open details" }, parent);
    el("title", {}, head, name);
    el("rect", { class: "lin-jobbox", width: w, height: nm.geom.height, rx: 8 }, head);
    el("text", { class: "lin-jobname", x: w / 2, y: 18, "text-anchor": "middle" }, head, fitChars(name, w - 16));
    pos["job:" + box.job] = { x: n.x, y: n.y, w: w, h: nm.geom.height };
    onActivate(head, function () { go({ job: box.job }, { anchor: "job:" + box.job, ax: head }); });
    nm.geom.rows.forEach(function (it) {
      var hops = it.r.sources.map(function (s) { return s.hop; });
      all = all.concat(hops);
      if (!hops.length) bare.push(it.r.to);
      drawRow(parent, box, it, n, w, hops);
    });
    reg.hops.push({ el: head, hops: all, keys: bare });
  }

  function drawRow(parent, box, it, n, w, hops) {
    var r = it.r, job = short(box.job), note = rowNote(r);
    var stmt = r.statementId ? data.statements[r.statementId] : null;
    var sel = !!r.hop && hops.indexOf(state.hop) >= 0;
    var label = (r.hop ? "Hop " : "Job ") + job + ": " + r.name + ", " + rowText(r) +
      (r.more ? ", " + r.more + " more step" + (r.more > 1 ? "s" : "") : "") +
      (r.sources.length > 1 ? ", " + r.sources.length + " inputs" : "") +
      (r.gap ? ". " + r.gap.text : "") + ". Open details";
    var grp = el("g", { class: "lin-jobrow lin-" + r.kind + (sel ? " lin-sel" : ""),
      transform: "translate(" + n.x + "," + (n.y + it.y) + ")",
      role: "button", tabindex: 0, "aria-label": label }, parent);
    el("title", {}, grp, "job " + job + "\n" + r.name + "\n" + rowText(r) +
      (stmt ? "\nStatement: " + C.locationText(stmt, C.locate(stmt, r.logic)) : "") +
      (r.gap ? "\n" + r.gap.text : ""));
    el("rect", { x: 1, y: 0, width: w - 2, height: it.h - 1 }, grp);
    el("text", { class: "lin-t", x: 9, y: 15 }, grp, fitChars(r.name, w - 30 - note.length * 6));
    if (note) el("text", { class: "lin-n", x: w - 9, y: 15, "text-anchor": "end" }, grp, note);
    el("text", { class: "lin-s", x: 9, y: 29 }, grp, fitChars(rowText(r), (w - 18) * 1.1));
    (r.gap ? r.gap.texts : []).forEach(function (text, i) {
      drawGap(grp, 8, JOBROW_H + i * GAP_H, w - 16, { text: text });
    });
    hops.forEach(function (id) { pos["hop:" + id] = { x: n.x, y: n.y + it.y, w: w, h: it.h }; });
    var patch = r.hop ? { hop: r.hop } : { job: box.job };
    var anchor = r.hop ? "hop:" + r.hop : "job:" + box.job;
    onActivate(grp, function () { go(patch, { anchor: anchor, ax: grp }); });
    reg.hops.push({ el: grp, hops: hops, keys: hops.length ? [] : [r.to] });
  }

  /* ---------- dim: one class, derived from hover or the pinned path ---------- */

  function applyDim() {
    var key = hover || (state.pin && state.sel ? state.sel : null);
    var on = function (x) { x.el.classList.remove("lin-dim"); };
    var all = [].concat(reg.edges, reg.hops, reg.cards);
    if (!key) {
      all.forEach(on);
      reg.rows.forEach(function (r) { r.node.classList.remove("lin-dim"); });
      return;
    }
    var p = C.pathOf(g, key), hopSet = {}, keySet = {};
    function lit(k) { return !!(keySet[k.ds] && keySet[k.ds][k.col]); }
    p.hops.forEach(function (i) { hopSet[i] = 1; });
    p.keys.forEach(function (k) { (keySet[k.ds] = keySet[k.ds] || {})[k.col] = 1; });
    function toggle(x, lit) { x.el.classList.toggle("lin-dim", !lit); }
    /* A line or row with no hop is lit by the column it is for. */
    function onPath(x) {
      return x.hops.some(function (i) { return hopSet[i]; }) || (x.keys || []).some(lit);
    }
    reg.edges.forEach(function (x) { toggle(x, onPath(x)); });
    reg.hops.forEach(function (x) { toggle(x, onPath(x)); });
    reg.rows.forEach(function (r) { r.node.classList.toggle("lin-dim", !lit(r.key)); });
    reg.cards.forEach(function (cd) {
      toggle(cd, !cd.keys.length || cd.keys.some(lit));
    });
  }

  function signature(gr) {
    return gr.cards.map(function (c) {
      return c.ds + ":" + c.rows.map(function (r) { return r.type === "row" ? r.col : r.type; }).join(",");
    }).join("|");
  }
  function hoverStart(key) {
    clearTimeout(leaveTimer); clearTimeout(hoverTimer);
    if (!g) return;
    hover = key; applyDim();
    hoverTimer = setTimeout(function () {
      var g2 = C.graph(data, state, { hover: key });
      if (signature(g2) !== signature(g)) { pending = { anchor: "row", rowKey: key, keepHover: true }; render(); }
    }, 150);
  }
  function hoverEnd() {
    clearTimeout(hoverTimer);
    hover = null; if (reg) applyDim();
    leaveTimer = setTimeout(function () {
      if (g && signature(C.graph(data, state, {})) !== signature(g)) { pending = { anchor: "none" }; render(); }
    }, 500);
  }

  /* ---------- render ---------- */

  function stageRect() { return $("lin-svg").getBoundingClientRect(); }

  async function render() {
    if (!data) return;
    var seq = ++renderSeq, opts = pending; pending = {};
    var prev = prevState; state = C.parseHash(location.hash);
    var refit = !prev || prev.dir !== state.dir || prev.depth !== state.depth ||
      JSON.stringify(prev.tokens) !== JSON.stringify(state.tokens) ||
      (prev.view !== state.view) || opts.fit || !!prev.trail || !!prev.impact ||
      ($("lin-app").classList.contains("lin-fs") &&
       !!(prev.sel || prev.hop || prev.job) !== !!(state.sel || state.hop || state.job));
    if (!opts.keepHover) hover = null;
    var app = $("lin-app");
    app.classList.toggle("lin-trailing", !!(state.trail || state.impact));
    $("lin-trail").hidden = !state.trail;
    $("lin-impact").hidden = !state.impact;
    if (!state.impact) impactShown = null;
    if (state.trail || state.impact) {
      syncControls();
      if (state.trail) renderTrail();
      else { trailShown = null; renderImpact(); }
      prevState = state;
      document.body.setAttribute("data-ready", "1");
      return;
    }
    trailShown = null;
    var anchor = null;
    if (!refit && opts.anchor && opts.ax && opts.anchor !== "none") {
      var r = opts.ax.getBoundingClientRect(), sr = stageRect();
      anchor = { id: opts.anchor, sx: r.left - sr.left, sy: r.top - sr.top };
    }
    g = C.graph(data, state, { hover: hover });
    syncControls();
    app.classList.toggle("lin-view-table", state.view === "table");
    renderTable();
    renderDrawer();
    prevState = state;
    var vp = $("lin-vp"), empty = $("lin-empty");
    if (!g.cards.length) {
      vp.textContent = ""; reg = null; empty.hidden = false;
      empty.textContent = g.tokens.length || g.missing.length
        ? "Nothing to draw: no search token matched."
        : "Search for a flow, job, table or column to draw its lineage.";
      setStatus(); $("lin-minimap").hidden = true;
      document.body.setAttribute("data-ready", "1");
      return;
    }
    empty.hidden = true;
    var b = buildElk();
    var out = await elk.layout(b.graph);
    if (seq !== renderSeq) return;
    /* The redraw removes the focused button; its name finds the new one. */
    var held = vp.contains(document.activeElement) && document.activeElement.getAttribute("aria-label");
    vp.textContent = ""; pos = {};
    reg = { rows: [], edges: [], hops: [], cards: [] };
    var eg = el("g", {}, vp), ng = el("g", {}, vp);
    out.edges.forEach(function (e) {
      var m = b.metas[e.id], sec = e.sections && e.sections[0];
      if (!sec || !m) return;
      var p = el("path", { class: "lin-edge" + (m.table ? " lin-table-edge" : "") + (m.ev ? " lin-ev-" + m.ev : ""), d: pathD(sec),
        "data-from": m.from, "data-to": m.to }, eg);
      reg.edges.push({ el: p, hops: m.hops || [], keys: m.key ? [m.key] : [] });
    });
    out.children.forEach(function (n) {
      var nm = b.nodeMeta[n.id];
      if (nm.type === "card") drawCard(ng, nm.info, n);
      else drawJob(ng, nm, n);
    });
    pos["card"] = null;
    bounds = { w: out.width, h: out.height };
    setStatus();
    applyDim();
    placeView(refit, anchor, opts);
    if (held) {
      var again = Array.prototype.filter.call(vp.querySelectorAll("[tabindex]"),
        function (node) { return node.getAttribute("aria-label") === held; })[0];
      if (again) again.focus({ preventScroll: true });
    }
    document.body.setAttribute("data-ready", "1");
    if (opts.refocus) {
      var f = document.querySelector('input[data-ds="' + opts.refocus + '"]');
      if (f) { f.focus(); f.setSelectionRange(f.value.length, f.value.length); }
    }
  }

  function setStatus() {
    var st = $("lin-status"); st.textContent = "";
    var dirTxt = { both: "full lineage", up: "upstream", down: "downstream" }[state.dir];
    var parts = [];
    var found = g.tokens.length;
    parts.push(found + " search token" + (found === 1 ? "" : "s") + " · " + dirTxt + " · Depth " + (state.depth === "all" ? "All" : state.depth));
    if (g.cards.length) parts.push(g.capped ? "Showing " + g.shown + " of " + g.total + " tables" : g.shown + " tables");
    st.append(parts.join(" · "));
    if (g.status) { st.append(" · "); h("span", { class: "lin-nomatch" }, st, g.status); }
  }

  function syncControls() {
    Array.prototype.forEach.call(document.querySelectorAll("input[name=lin-dir]"), function (r) { r.checked = r.value === state.dir; });
    $("lin-depth").value = String(state.depth);
    $("lin-pin").setAttribute("aria-pressed", String(state.pin));
    $("lin-pin").disabled = !state.sel;
    $("lin-table-btn").setAttribute("aria-pressed", String(state.view === "table"));
    renderTokens();
  }

  function renderTokens() {
    var box = $("lin-tokens"); box.textContent = "";
    state.tokens.forEach(function (t) {
      var r = C.resolveToken(data, t), none = !r;
      var tok = h("span", { class: "lin-tok" + (none ? " lin-none" : "") }, box, t);
      h("small", {}, tok, none ? "not found" : r.kind);
      var x = h("button", { type: "button", "aria-label": "Remove " + t }, tok, "×");
      x.addEventListener("click", function () { go({ tokens: state.tokens.filter(function (v) { return v !== t; }) }); });
    });
  }

  /* ---------- pan and zoom ---------- */

  function apply() {
    $("lin-vp").setAttribute("transform", "translate(" + view.x + "," + view.y + ") scale(" + view.k + ")");
    drawMinimap();
  }
  function fit() {
    var r = stageRect(), pad = 30;
    if (!r.width || !r.height) return;
    var raw = Math.min((r.width - pad * 2) / (bounds.w + 20), (r.height - pad * 2) / (bounds.h + 20));
    fitK = raw;
    view.k = Math.max(MIN_K, Math.min(1.3, raw));
    view.x = (r.width - bounds.w * view.k) / 2;
    view.y = (r.height - bounds.h * view.k) / 2;
    apply();
  }
  function centreOn(key) {
    var info = null;
    g.cards.forEach(function (c) { if (c.ds === key.ds) info = c; });
    var p = pos["card:" + key.ds], r = stageRect();
    if (!p) return fit();
    var rows = cardGeom(info).items, y = p.y + HEAD_H;
    rows.forEach(function (i) { if (i.r.type === "row" && i.r.col === key.col) y = p.y + i.y + ROW_H / 2; });
    view.k = READ_ZOOM;
    view.x = r.width / 2 - (p.x + p.w / 2) * view.k;
    view.y = r.height / 2 - y * view.k;
    var raw = Math.min((r.width - 60) / (bounds.w + 20), (r.height - 60) / (bounds.h + 20));
    fitK = raw; apply();
  }
  function placeView(refit, anchor, opts) {
    var r = stageRect();
    if (refit || !anchor && !opts.anchor) {
      if (state.tokens.length === 1 && g.tokens.length === 1 && g.tokens[0].kind === "column" && g.tokens[0].cols.length === 1) centreOn(g.tokens[0].cols[0]);
      else fit();
      return;
    }
    fitK = Math.min((r.width - 60) / (bounds.w + 20), (r.height - 60) / (bounds.h + 20));
    if (anchor && pos[anchor.id]) {
      view.x = anchor.sx - pos[anchor.id].x * view.k;
      view.y = anchor.sy - pos[anchor.id].y * view.k;
    } else if (opts.anchor === "row" && opts.rowKey && pos["card:" + opts.rowKey.ds]) {
      apply(); return;
    }
    if (opts.reveal && pos["card:" + opts.reveal]) {
      var p = pos["card:" + opts.reveal], m = 16;
      var top = (p.y) * view.k + view.y, bot = (p.y + HEAD_H + 5 * ROW_H) * view.k + view.y;
      var left = p.x * view.k + view.x, right = (p.x + p.w) * view.k + view.x;
      if (top < m) view.y += m - top; else if (bot > r.height - m) view.y -= Math.min(bot - (r.height - m), top - m);
      if (left < m) view.x += m - left; else if (right > r.width - m) view.x -= Math.min(right - (r.width - m), left - m);
    }
    apply();
  }
  function zoomAt(f, cx, cy) {
    var k = Math.max(MIN_K, Math.min(MAX_K, view.k * f)), real = k / view.k;
    view.x = cx - (cx - view.x) * real; view.y = cy - (cy - view.y) * real; view.k = k; apply();
  }
  function zoomCentre(f) { var r = stageRect(); zoomAt(f, r.width / 2, r.height / 2); }

  function drawMinimap() {
    var box = $("lin-minimap");
    var show = !!g && g.cards.length > 0 && fitK < MINIMAP_BELOW && !mmDismissed;
    box.hidden = !show;
    if (!show) return;
    var mm = $("lin-mm"); mm.textContent = "";
    mm.setAttribute("viewBox", "0 0 " + bounds.w + " " + bounds.h);
    Object.keys(pos).forEach(function (k) {
      if (k.indexOf("card:") === 0 && pos[k]) el("rect", { class: "lin-mm-card", x: pos[k].x, y: pos[k].y, width: pos[k].w, height: pos[k].h }, mm);
    });
    var r = stageRect();
    el("rect", { class: "lin-mm-view", x: -view.x / view.k, y: -view.y / view.k, width: r.width / view.k, height: r.height / view.k,
      "vector-effect": "non-scaling-stroke" }, mm);
  }

  function setupPanZoom() {
    var svg = $("lin-svg"), drag = null, moved = false;
    svg.addEventListener("wheel", function (e) {
      e.preventDefault();
      var r = stageRect();
      zoomAt(e.deltaY < 0 ? 1.1 : 1 / 1.1, e.clientX - r.left, e.clientY - r.top);
    }, { passive: false });
    svg.addEventListener("pointerdown", function (e) {
      if (e.button !== 0) return;
      drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, id: e.pointerId }; moved = false;
    });
    svg.addEventListener("pointermove", function (e) {
      if (!drag) return;
      var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (!moved && Math.abs(dx) + Math.abs(dy) < 4) return;
      if (!moved) { moved = true; svg.setPointerCapture(drag.id); svg.classList.add("lin-dragging"); }
      view.x = drag.vx + dx; view.y = drag.vy + dy; apply();
    });
    function end() { drag = null; svg.classList.remove("lin-dragging"); }
    svg.addEventListener("pointerup", end);
    svg.addEventListener("pointercancel", end);
    svg.addEventListener("click", function (e) { if (moved) { e.stopPropagation(); e.preventDefault(); moved = false; } }, true);
    $("lin-fit").addEventListener("click", fit);
    $("lin-zin").addEventListener("click", function () { zoomCentre(1.25); });
    $("lin-zout").addEventListener("click", function () { zoomCentre(1 / 1.25); });
    $("lin-mm-x").addEventListener("click", function () { mmDismissed = true; $("lin-minimap").hidden = true; });
    $("lin-mm").addEventListener("click", function (e) {
      var r = $("lin-mm").getBoundingClientRect(), s = Math.min(r.width / bounds.w, r.height / bounds.h);
      var wx = (e.clientX - r.left) / s, wy = (e.clientY - r.top) / s, sr = stageRect();
      view.x = sr.width / 2 - wx * view.k; view.y = sr.height / 2 - wy * view.k; apply();
    });
    addEventListener("keydown", function (e) {
      if (e.altKey || e.ctrlKey || e.metaKey) return;
      if (state.trail || state.impact) { pageKey(e); return; }
      if (e.shiftKey) return;
      if (e.target.closest && e.target.closest("input,textarea,select,[role=combobox],[contenteditable],#lin-drawer,#lin-tablev")) return;
      var pan = { ArrowLeft: [PAN_STEP, 0], ArrowRight: [-PAN_STEP, 0], ArrowUp: [0, PAN_STEP], ArrowDown: [0, -PAN_STEP] }[e.key];
      if (pan) { e.preventDefault(); view.x += pan[0]; view.y += pan[1]; apply(); }
      else if (e.key === "Escape") closeDrawer();
      else if (e.key === "/") { e.preventDefault(); $("lin-q").focus(); }
    });
    addEventListener("resize", function () { if (g && g.cards.length) fit(); });
  }

  /* ---------- drawer ---------- */

  function sevIcon(sev, parent) {
    var s = el("svg", { class: "lin-sev lin-sev-" + sev, viewBox: "0 0 16 16", "aria-hidden": "true" }, null);
    var shp = sevShape(sev, 8, 8);
    el(shp[0], shp[1], s);
    parent.appendChild(s);
  }

  function flagList(dr, entries) {
    h("h3", {}, dr, "Flags (" + entries.length + ")");
    if (!entries.length) { h("p", { class: "lin-muted" }, dr, "No flags here."); return; }
    var rank = { error: 0, warning: 1, info: 2 };
    entries.slice().sort(function (a, b) { return rank[a.flag.severity] - rank[b.flag.severity]; }).slice(0, 40).forEach(function (e) {
      var d = h("div", { class: "lin-flag lin-sev-" + e.flag.severity }, dr);
      sevIcon(e.flag.severity, d);
      h("b", {}, d, e.flag.severity);
      d.append("  " + words(e.flag.reason) + "  ");
      h("span", { class: "lin-muted" }, d, e.flag.id);
      h("div", { class: "lin-where" }, d, e.where);
      if (e.flag.context) h("div", {}, d, e.flag.context);
    });
  }

  function columnFlags(key) {
    var out = [], node = {};
    data.nodes.forEach(function (n) { if (n.id === key.ds) node = n; });
    function add(id, where) { if (data.flags[id]) out.push({ flag: data.flags[id], where: where }); }
    (node.flag_ids || []).forEach(function (id) { add(id, "table " + short(key.ds)); });
    ((data.columns[key.ds] || {})[key.col] || { flags: [] }).flags.forEach(function (id) { add(id, "column " + C.colName(key)); });
    return out;
  }

  /* `first` is null when the lines cannot be numbered. */
  function codeBlock(parent, lines, first, hl) {
    var pre = h("pre", { class: "lin-code" }, parent);
    lines.forEach(function (ln) {
      var sp = h("span", { class: ln === null ? "" : hl.indexOf(ln[0]) >= 0 ? "lin-hl" : "" }, pre);
      if (ln === null) { h("i", {}, sp, ""); sp.append("…"); return; }
      h("i", {}, sp, first === null ? "" : String(first + ln[0])); sp.append(ln[1]);
    });
  }

  function chainBlock(dr, d) {
    if (!d.chain.length) return;
    h("div", { class: "lin-step" }, dr, "Statement chain");
    var ol = h("ol", { class: "lin-list" }, dr);
    d.chain.forEach(function (s) {
      var li = h("li", {}, ol);
      h("div", { class: "lin-step" }, li, s.where);
      h("pre", { class: "lin-code" }, li, s.text);
    });
  }

  function statementBlock(dr, d) {
    var stmt = d.statement, hs = d.step;
    h("div", { class: "lin-step" }, dr, "Step: " + hs.step);
    var box = h("div", { class: "lin-block" }, dr);
    h("code", {}, box, hs.logic);
    h("div", { class: "lin-step" }, dr, "Resolved expression");
    var rx = h("pre", { class: "lin-code" }, dr);
    h("span", { class: "lin-hl" }, rx, d.resolved.text);
    d.resolved.notes.forEach(function (n) { h("div", { class: "lin-kv" }, dr, "flagged: " + n.text); });
    h("div", { class: "lin-step" }, dr, "Aliases in this Statement");
    var ul = h("ul", { class: "lin-list" }, dr);
    d.aliases.forEach(function (a) { h("li", {}, ul, a.text); });
    if (d.multiWriter) h("div", { class: "lin-kv" }, dr, "flag: several jobs write this work table");
    var kv = h("div", { class: "lin-kv" }, dr); h("b", {}, kv, "column source"); kv.append(d.source);
    var loc = stmt.location, first = loc.kind === "log" ? null : loc.start_line || 1;
    h("div", { class: "lin-step" }, dr, d.location + (d.hit && first !== null ? " · highlighted line " + (first + d.hit.start) : ""));
    var L = stmt.text.split("\n"), keep = [], hl = [];
    if (d.hit) {
      for (var n = d.hit.start; n <= d.hit.end; n++) hl.push(n);
      var a = Math.max(0, d.hit.start - 2), b = Math.min(L.length - 1, d.hit.end + 2);
      if (a > 0) keep.push(null);
      for (var i = a; i <= b; i++) keep.push([i, L[i]]);
      if (b < L.length - 1) keep.push(null);
    } else L.slice(0, 14).forEach(function (l, i) { keep.push([i, l]); });
    codeBlock(dr, keep, first, hl);
    if (L.length > keep.length) {
      var det = h("details", {}, dr); h("summary", {}, det, "Full statement (" + L.length + " lines)");
      codeBlock(det, L.map(function (l, i) { return [i, l]; }), first, hl);
    }
  }

  function pathBlock(parent, p, job) {
    var b = h("div", { class: "lin-path" }, parent);
    h("div", {}, b, C.colName(p.from) + " → " + C.colName(p.to));
    h("div", { class: "lin-via" }, b, "job " + short(job));
    var logic = p.steps.filter(function (s) { return !C.isIdentityStep(s.logic, p.from, p.to); }).map(function (s) { return s.logic; });
    if (!p.merged) {
      h("div", { class: "lin-logic" }, b, clip(logic.join(" → ") || "copy", 200));
      return;
    }
    h("div", { class: "lin-step" }, b, "Steps on many paths, not one path in order");
    var ul = h("ul", { class: "lin-list lin-many" }, b);
    logic.forEach(function (l) { h("li", {}, ul, clip(l, 200)); });
  }

  function fieldPaths(dr, key, onlyJob) {
    var groups = C.fieldPaths(data, key).filter(function (gr) { return !onlyJob || gr.job === onlyJob; });
    h("h3", {}, dr, "Field paths (" + C.pathCount(groups) + ")");
    if (!groups.length) h("p", { class: "lin-muted" }, dr, "No traced inputs.");
    groups.forEach(function (gr) {
      var box = h("div", { class: "lin-path-group" }, dr);
      if (gr.fanIn) h("div", { class: "lin-step" }, box, "Job " + gr.jobName + ": " + gr.inputs + " inputs into " + C.colName(key));
      gr.paths.slice(0, 30).forEach(function (p) {
        pathBlock(box, { from: p.from, to: key, steps: p.steps, merged: p.merged }, gr.job);
      });
    });
  }

  function columnPicker(dr, ds) {
    h("h3", {}, dr, "Add a column to the search");
    var f = h("input", { type: "search", placeholder: "Filter columns", "aria-label": "Filter columns of " + short(ds) }, dr);
    var ul = h("ul", { class: "lin-list" }, dr);
    function fill() {
      ul.textContent = "";
      var rows = C.fieldRows(data, ds, f.value);
      rows.slice(0, 60).forEach(function (r) {
        var b = h("button", { type: "button" }, h("li", {}, ul), r.col);
        b.addEventListener("click", function () { addToken(short(ds) + "." + r.col); });
      });
      if (rows.length > 60) h("li", { class: "lin-muted" }, ul, "+" + (rows.length - 60) + " more, filter to narrow");
    }
    f.addEventListener("input", fill); fill();
  }

  function renderDrawer() {
    var dr = $("lin-drawer"), has = state.sel || state.hop || state.job;
    dr.hidden = !has; dr.textContent = "";
    if (!has) return;
    var x = h("button", { type: "button", class: "lin-close", "aria-label": "Close details" }, dr, "×");
    x.addEventListener("click", closeDrawer);
    if (state.sel) {
      var key = state.sel, f = (data.columns[key.ds] || {})[key.col] || {};
      h("h2", {}, dr, C.colName(key));
      h("p", { class: "lin-muted" }, dr, (C.stored(data, key).text || "type unknown") + (f.ordinal ? " · position " + f.ordinal : " · position unknown") +
        (f.evidence && f.evidence.length ? " · " + f.evidence.map(words).join(", ") : "") +
        (C.stored(data, key).evidence ? " · " + C.stored(data, key).evidence : ""));
      var bar = h("p", {}, dr);
      var add = h("button", { type: "button" }, bar, "Add to search");
      add.addEventListener("click", function () { addToken(C.colName(key)); });
      traceLink(bar, key);
      impactLink(bar, key);
      C.columnNotes(data, key).forEach(function (t) { h("p", {}, dr, t); });
      flagList(dr, columnFlags(key));
      columnPicker(dr, key.ds);
      fieldPaths(dr, key);
    } else if (state.hop) renderHopDrawer(dr);
    else renderJobDrawer(dr);
  }

  function renderHopDrawer(dr) {
    var hop = g.hops.filter(function (x) { return x.id === state.hop; })[0];
    if (!hop) { h("h2", {}, dr, state.hop); h("p", { class: "lin-muted" }, dr, "This hop is not in the drawn graph."); return; }
    var d = C.hopDetail(data, hop);
    h("h2", {}, dr, short(hop.job) + ": " + d.source + " → " + d.target);
    var walks = h("p", {}, dr);
    traceLink(walks, hop.to);
    impactLink(walks, hop.to);
    var inputs = g.hops.filter(function (x) { return x.job === hop.job && C.sameKey(x.to, hop.to); });
    if (inputs.length > 1) {
      h("h3", {}, dr, "Inputs of this column in this job (" + inputs.length + ")");
      var il = h("ul", { class: "lin-list" }, dr);
      inputs.forEach(function (other) {
        var b = h("button", { type: "button", "aria-pressed": String(other.id === hop.id) }, h("li", {}, il), C.colName(other.from));
        b.addEventListener("click", function () { go({ hop: other.id }); });
      });
    }
    var siblings = g.edges.filter(function (e) { return e.hops.indexOf(hop.id) >= 0; })[0];
    if (siblings && siblings.hops.length > 1) {
      h("h3", {}, dr, "Jobs on this link (" + siblings.hops.length + ")");
      var jl = h("ul", { class: "lin-list" }, dr);
      siblings.hops.forEach(function (id) {
        var other = g.hops.filter(function (x) { return x.id === id; })[0];
        var b = h("button", { type: "button", "aria-pressed": String(id === hop.id) }, h("li", {}, jl), short(other.job) + (other.gap ? " (no Statement)" : ""));
        b.addEventListener("click", function () { go({ hop: id }); });
      });
    }
    flagList(dr, d.flags);
    h("h3", {}, dr, "Statement");
    if (d.gap) h("div", { class: "lin-gapnote" }, dr, d.gap.text);
    if (d.statement) statementBlock(dr, d);
    chainBlock(dr, d);
    h("h3", {}, dr, hop.merged ? "Steps on many paths" : "Steps, source to target");
    if (hop.merged) h("p", { class: "lin-muted" }, dr, "A list of steps, not one path in order.");
    var ol = h(hop.merged ? "ul" : "ol", {}, dr);
    hop.steps.forEach(function (s) {
      var li = h("li", {}, ol);
      h("span", { class: "lin-step" }, li, s.step + "  ");
      h("code", {}, li, s.logic);
      var st = s.statementId && data.statements[s.statementId];
      if (st && s.index !== (hop.headline && hop.headline.index)) {
        h("div", { class: "lin-step" }, li, "Statement: " + C.locationText(st, C.locate(st, s.logic)));
      }
      if (!st && d.gap && s.noStatementReason) h("div", { class: "lin-step" }, li, C.gapText(s.noStatementReason));
    });
    hop.steps.forEach(function (s) {
      if (!s.statementId || !data.statements[s.statementId] || s.statementId === hop.statementId) return;
      var other = C.hopDetail(data, Object.assign({}, hop, { headline: s, statementId: s.statementId, gap: null }));
      var det = h("details", {}, dr);
      h("summary", {}, det, "Statement of step: " + s.step);
      statementBlock(det, other);
      chainBlock(det, other);
    });
    fieldPaths(dr, hop.to, hop.job);
  }

  function renderJobDrawer(dr) {
    var job = state.job, name = short(job);
    h("h2", {}, dr, name);
    var node = data.nodes.filter(function (n) { return n.id === job; })[0] || {};
    var flows = Object.keys(data.flows || {}).filter(function (f) { return data.flows[f].indexOf(job) >= 0; });
    h("p", { class: "lin-muted" }, dr, flows.length ? "Flow: " + flows.join(", ") : "No flow named.");
    flagList(dr, (node.flag_ids || []).filter(function (id) { return data.flags[id]; }).map(function (id) {
      return { flag: data.flags[id], where: "job " + name };
    }));
    var ins = data.edges.filter(function (e) { return e[1] === job; }).map(function (e) { return short(e[0]); });
    var outs = data.edges.filter(function (e) { return e[0] === job; }).map(function (e) { return short(e[1]); });
    h("h3", {}, dr, "Reads"); var ul = h("ul", { class: "lin-list" }, dr);
    ins.forEach(function (t) { h("li", {}, ul, t); });
    h("h3", {}, dr, "Writes"); ul = h("ul", { class: "lin-list" }, dr);
    outs.forEach(function (t) { h("li", {}, ul, t); });
    var links = C.linkRows(data, g).filter(function (r) { return r.job === name; });
    h("h3", {}, dr, "Links in the drawn graph (" + links.length + ")");
    ul = h("ul", { class: "lin-list" }, dr);
    links.slice(0, 40).forEach(function (r) { h("li", {}, ul, r.from + " → " + r.to + (r.kind === "none" && r.reason ? " (" + r.reason + ")" : "")); });
  }

  /* ---------- trail: one step back at a time ---------- */

  var trailSel = 0, trailShown = null;

  function traceLink(parent, key) {
    h("a", { class: "lin-trace", href: hrefFor({ trail: [C.colName(key)] }) }, parent, "Trace back");
  }

  function impactLink(parent, key) {
    h("a", { class: "lin-trace", href: hrefFor({ impact: C.colName(key) }) }, parent, "See impact");
  }

  /* Keys on the two pages that stand in place of the graph. */
  function pageKey(e) {
    if (e.target.closest && e.target.closest("input,textarea,select,[role=combobox],[contenteditable]")) return;
    if (e.key === "/") { e.preventDefault(); $("lin-q").focus(); }
    else if (e.key === "Escape") go({ trail: [], impact: null });
    else if (!state.trail) return;
    else if (e.key === "Backspace") {
      e.preventDefault();
      if (state.trail.length > 1) go({ trail: state.trail.slice(0, -1) });
    } else if (/^[1-9]$/.test(e.key)) {
      var b = document.querySelectorAll(".lin-trail-sources button")[e.key - 1];
      if (b) { b.click(); b.focus(); }
    }
  }

  function count(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }

  function gapNote(parent, gap) {
    var box = h("div", { class: "lin-gapnote" }, parent);
    h("b", {}, box, "Gap: " + words(gap.reason));
    if (gap.context) h("div", {}, box, gap.context);
    h("div", { class: "lin-where" }, box, gap.place + " · " + gap.id);
    if (gap.sourceTables.length) {
      h("div", {}, box, "Reads " + gap.sourceTables.map(short).join(", ") + " (columns not known)");
    }
    if (gap.endUnknown) h("div", {}, box, "It may also read tables that are not known.");
  }

  function renderTrail() {
    var box = $("lin-trail"), trail = state.trail;
    var name = trail[trail.length - 1];
    var moved = trailShown !== trail.join(",");
    if (moved) { trailShown = trail.join(","); trailSel = 0; }
    box.textContent = "";
    var crumbs = trail.map(function (n, i) {
      return { text: n, href: hrefFor({ trail: trail.slice(0, i + 1) }) };
    });
    var page = columnPage(box, {
      nav: "Trail", id: "lin-trail-h", name: name, title: name, crumbs: crumbs, action: "Trace back",
      pick: function (full) { return { trail: trail.slice(0, -1).concat(full) }; },
    });
    if (page.key) {
      impactLink(h("p", {}, box), page.key);
      trailSummary(box, C.trail(data, page.key));
      trailStepView(box, C.stepBack(data, page.key));
    }
    if (moved) showTop(box, page.head);
  }

  /* The head of a page about one column, named by `o.name` in the hash.
     `key` is false until the name is that of exactly one column. */
  function columnPage(box, o) {
    var nav = h("nav", { class: "lin-crumbs", "aria-label": o.nav }, box);
    var ol = h("ol", {}, nav);
    h("a", { href: hrefFor({ trail: [], impact: null }) }, h("li", {}, ol), "Back to graph");
    o.crumbs.forEach(function (crumb, i) {
      var li = h("li", {}, ol);
      if (i === o.crumbs.length - 1) h("span", { "aria-current": "page" }, li, crumb.text);
      else h("a", { href: crumb.href }, li, crumb.text);
    });
    var head = h("h2", { id: o.id, tabindex: "-1" }, box, o.title);
    var found = C.resolveToken(data, o.name);
    var cols = found && found.kind === "column" ? found.cols : [];
    var key = cols.length === 1 && cols[0];
    if (cols.length > 1) {
      var several = h("div", { class: "lin-trail-sum" }, box);
      h("p", {}, several, "Several columns are named " + o.name + ". Choose one:");
      var list = h("ul", {}, several);
      cols.forEach(function (c) {
        var full = C.colName(c);
        h("a", { href: hrefFor(o.pick(full)) }, h("li", {}, list), full);
      });
    } else if (!key) {
      h("p", { class: "lin-trail-sum" }, box, "No column named " + o.name + " in this lineage. Search for the column, then choose " + o.action + ".");
    } else {
      var stored = C.stored(data, key);
      if (stored.text) h("p", { class: "lin-muted" }, box, stored.text + (stored.evidence ? " · " + stored.evidence : ""));
    }
    return { head: head, key: key };
  }

  function showTop(box, head) {
    head.focus({ preventScroll: true });
    window.scrollTo(0, 0);
    box.scrollTop = 0;
  }

  /* ---------- impact: what a change to a column reaches ---------- */

  var impactShown = null;

  function renderImpact() {
    var box = $("lin-impact"), name = state.impact;
    var moved = impactShown !== name;
    impactShown = name;
    box.textContent = "";
    var page = columnPage(box, {
      nav: "Impact", id: "lin-impact-h", name: name, title: "Impact of a change to " + name,
      crumbs: [{ text: "Impact of " + name }], action: "See impact",
      pick: function (full) { return { impact: full }; },
    });
    if (page.key) impactView(box, C.impactReport(data, page.key));
    if (moved) showTop(box, page.head);
  }

  function impactView(box, report) {
    var bar = h("p", {}, box);
    var button = h("button", { type: "button" }, bar, "Copy as text");
    var said = h("span", { class: "lin-muted", role: "status" }, bar);
    traceLink(bar, report.column);
    button.addEventListener("click", function () { copyText(C.impactText(report), bar, said); });
    var sum = h("div", { class: "lin-trail-sum" }, box);
    h("p", {}, sum, report.summary);
    report.notes.forEach(function (note) { h("p", {}, sum, note); });
    report.sections.forEach(function (section) {
      h("h3", {}, box, section.title);
      section.groups.forEach(function (group) {
        h("h4", {}, box, group.title);
        var list = h("ul", { class: "lin-impact-list" }, box);
        group.rows.forEach(function (row) {
          var li = h("li", { class: (row.may ? "lin-may " : "") + (row.flagged ? "lin-flagged" : "") }, list);
          if (row.key) h("a", { href: hrefFor({ trail: [row.name] }) }, li, row.name);
          else h("span", {}, li, row.name);
          h("small", {}, li, row.detail);
        });
      });
    });
    if (report.gaps.length) {
      h("h3", {}, box, "Gaps passed: " + report.gaps.length);
      var gaps = h("ul", { class: "lin-impact-list" }, box);
      report.gaps.forEach(function (gap) { h("li", {}, gaps, gap); });
    }
  }

  /* A page served over plain HTTP has no clipboard: show the text, selected,
     for the reader to copy. */
  function copyText(text, bar, said) {
    function byHand() {
      var area = bar.parentNode.querySelector("textarea");
      if (!area) {
        area = h("textarea", { class: "lin-copy", readonly: "", rows: "12", "aria-label": "The list as text" });
        bar.parentNode.insertBefore(area, bar.nextSibling);
      }
      area.value = text;
      area.focus();
      area.select();
      said.textContent = " Press Ctrl+C to copy.";
    }
    if (!navigator.clipboard) return byHand();
    navigator.clipboard.writeText(text).then(function () { said.textContent = " Copied."; }, byHand);
  }

  /* A column with nothing stated says nothing. */
  function storedBeside(parent, key) {
    var stored = C.stored(data, key);
    if (stored.text) h("span", { class: "lin-muted", title: stored.evidence }, parent, "  " + stored.text);
  }

  function trailSummary(box, t) {
    var sum = h("div", { class: "lin-trail-sum" }, box);
    var isSource = t.sources.length === 1 && C.sameKey(t.sources[0], t.column);
    var p = h("p", {}, sum);
    h("b", {}, p, count(t.steps, "step") + " back");
    if (t.gaps.length) h("b", { class: "lin-gapcount" }, p, count(t.gaps.length, "Gap"));
    if (t.endUnknown) h("b", { class: "lin-gapcount" }, p, "the end of this trail is unknown");
    var dl = h("dl", {}, sum);
    function row(term, values) {
      h("dt", {}, dl, term);
      var dd = h("dd", {}, dl);
      values.forEach(function (value) { h("div", {}, dd, value); });
    }
    function columns(term, keys) {
      h("dt", {}, dl, term);
      var dd = h("dd", {}, dl);
      keys.forEach(function (key) {
        storedBeside(h("div", {}, dd, C.colName(key)), key);
      });
    }
    if (t.sources.length && !isSource) columns("Ultimate sources", t.sources);
    if (t.tables.length) row("Source tables past a Gap", t.tables.map(short));
    if (t.generated.length) columns("Made in the job", t.generated);
    if (t.confirmed.length) columns("Made in a job, confirmed by a person", t.confirmed);
    if (t.gaps.length) {
      row("Gaps", t.gaps.map(function (g) {
        return words(g.reason) + " at " + C.colName(g.at) + " (" + g.place + ")" + (g.context ? ": " + g.context : "");
      }));
    }
  }

  function trailStepView(box, s) {
    var cols = h("div", { class: "lin-trail-cols" }, box);
    var side = h("div", { class: "lin-trail-side" }, cols);
    var main = h("div", { class: "lin-trail-code" }, cols);
    h("h3", {}, side, "Comes from");
    s.gaps.forEach(function (g) { gapNote(side, g); });
    if (s.family) h("p", {}, side, "This is a column family: other names are not known.");
    if (s.source) h("p", {}, side, "This column is a source: the trail ends here.");
    if (s.generated) h("p", {}, side, "This value is made in the job.");
    if (s.confirmed) h("p", {}, side, "A person confirmed that a value here is made in the job.");
    var hops = s.source ? [] : s.hops;
    if (!hops.length) {
      if (!s.source && !s.generated && !s.gaps.length) h("p", {}, side, "Nothing is known behind this column: the end of this trail is unknown.");
      cols.classList.add("lin-trail-end");
      return;
    }
    trailSel = Math.min(trailSel, hops.length - 1);
    var list = h("ol", { class: "lin-trail-sources" }, side);
    var buttons = hops.map(function (hop, i) {
      var b = h("button", { type: "button" }, h("li", {}, list));
      h("span", { class: "lin-num", "aria-hidden": "true" }, b, String(i + 1));
      var t = h("span", {}, b);
      h("span", { class: "lin-colname" }, t, C.colName(hop.from));
      var meta = short(hop.job) + " · " + hop.kind;
      if (hop.flags.length) meta += " · " + count(hop.flags.length, "flag");
      h("small", {}, t, meta);
      var stored = C.stored(data, hop.from);
      if (stored.text) h("small", { title: stored.evidence }, t, stored.text);
      b.addEventListener("click", function () { trailSel = i; show(); });
      return b;
    });
    var next = h("p", { class: "lin-trail-next" }, side);
    function show() {
      var hop = hops[trailSel];
      buttons.forEach(function (b, i) { b.setAttribute("aria-pressed", String(i === trailSel)); });
      next.textContent = ""; main.textContent = "";
      var from = C.colName(hop.from);
      if (C.sameKey(hop.from, s.column)) h("span", { class: "lin-muted" }, next, "This column also feeds itself.");
      else h("a", { class: "lin-go", href: hrefFor({ trail: state.trail.concat(from) }) }, next, "Step back to " + from);
      hopCode(main, hop);
    }
    show();
  }

  /* Latest step first: the reader is walking backwards. A Statement that
     serves several steps is printed once, with all their lines marked. */
  function hopCode(main, hop) {
    var printed = [];
    hop.paths.forEach(function (path, p) {
      var of = hop.paths.length > 1 ? (p + 1) + " of " + hop.paths.length : "";
      if (hop.merged) h("h3", {}, main, "Steps on many paths, not one path in order" + (of && ", set " + of));
      else if (of) h("h3", {}, main, "Path " + of);
      var groups = [];
      path.slice().reverse().forEach(function (step) {
        var last = groups[groups.length - 1];
        if (last && step.statement && last[0].statement === step.statement) last.push(step);
        else groups.push([step]);
      });
      groups.forEach(function (steps) { statementView(main, steps, printed); });
    });
    // After the code: the code is what the reader came for.
    if (hop.flags.length) flagList(main, hop.flags);
  }

  function statementView(main, steps, printed) {
    var art = h("article", { class: "lin-stmt" }, main), stmt = steps[0].statement, hl = [];
    steps.forEach(function (st) {
      h("h3", {}, art, st.step);
      if (st.confirmed) h("div", { class: "lin-kv" }, art, "Confirmed by a person");
      var p = h("p", { class: "lin-expr" }, art, "Expression ");
      h("code", {}, p, st.expression ? st.expression.text : st.logic);
      if (st.expression) st.expression.notes.forEach(function (n) { h("div", { class: "lin-kv" }, art, "flagged: " + n.text); });
      if (st.hit) for (var n = st.hit.start; n <= st.hit.end; n++) hl.push(n);
    });
    if (!stmt) { h("div", { class: "lin-gapnote" }, art, steps[0].noStatement); return; }
    var first = stmt.location.kind === "log" ? null : stmt.location.start_line || 1;
    var place = steps.filter(function (s) { return s.hit; })[0] || steps[0];
    if (printed.indexOf(stmt) >= 0) {
      h("p", { class: "lin-muted" }, art, "In the Statement shown above: " + place.place);
      return;
    }
    printed.push(stmt);
    h("p", { class: "lin-place" }, art, place.place + (hl.length ? "" : " · no single line to mark"));
    codeBlock(art, stmt.text.split("\n").map(function (l, i) { return [i, l]; }), first, hl);
    if (steps[0].aliases.length) {
      var ul = h("ul", { class: "lin-list", "aria-label": "Query aliases" }, art);
      steps[0].aliases.forEach(function (a) { h("li", {}, ul, (a.macro ? "macro " : "alias ") + a.text); });
    }
  }

  /* ---------- table view ---------- */

  var TABLE_COLS = [["from", "From"], ["to", "To"], ["job", "Job"], ["kind", "Kind"], ["step", "Step"], ["statement", "Statement"], ["reason", "Gap or no-Statement reason"]];
  var tableRows = [];
  function renderTable() {
    tableRows = C.linkRows(data, g);
    var th = $("lin-table").tHead, tb = $("lin-table").tBodies[0];
    th.textContent = ""; tb.textContent = "";
    var tr = h("tr", {}, th);
    TABLE_COLS.forEach(function (c) { h("th", { scope: "col" }, tr, c[1]); });
    tableRows.forEach(function (r) {
      var row = h("tr", {}, tb);
      TABLE_COLS.forEach(function (c) { h("td", {}, row, r[c[0]]); });
    });
    $("lin-tablev").querySelector("h2").textContent = "Table view (" + tableRows.length + " links)";
  }

  /* ---------- search box ---------- */

  var sugg = null, activeIx = -1;
  function showSuggest() {
    var box = $("lin-sugg"), q = $("lin-q"), text = q.value.trim();
    box.textContent = ""; activeIx = -1; sugg = null;
    if (!text) { box.hidden = true; q.setAttribute("aria-expanded", "false"); return; }
    sugg = C.search(data, text);
    box.hidden = false; q.setAttribute("aria-expanded", "true");
    var flat = [];
    sugg.groups.forEach(function (gr) { gr.items.forEach(function (it) { flat.push(it); }); });
    sugg.flat = flat;
    if (!flat.length) { h("div", { class: "lin-more" }, box, "No match for “" + text + "”. Nothing is added until it matches."); return; }
    var n = 0;
    sugg.groups.forEach(function (gr) {
      h("div", { class: "lin-gh", role: "presentation" }, box, gr.label);
      gr.items.forEach(function (it) {
        var i = n++;
        var o = h("div", { class: "lin-opt", role: "option", id: "lin-opt-" + i, "aria-selected": "false" }, box);
        h("span", {}, o, it.text);
        h("small", {}, o, [gr.contains ? it.kind : "", it.sub].filter(Boolean).join(" · "));
        o.addEventListener("mousedown", function (e) { e.preventDefault(); commit(flat[i]); });
      });
      if (gr.more) h("div", { class: "lin-more" }, box, "+" + gr.more + " more, keep typing to narrow");
    });
  }
  function closeSuggest() { $("lin-sugg").hidden = true; $("lin-q").setAttribute("aria-expanded", "false"); sugg = null; }
  function commit(item) { $("lin-q").value = ""; closeSuggest(); addToken(item.text); }
  function moveActive(d) {
    if (!sugg || !sugg.flat.length) return;
    activeIx = (activeIx + d + sugg.flat.length) % sugg.flat.length;
    Array.prototype.forEach.call(document.querySelectorAll("#lin-sugg .lin-opt"), function (o, i) { o.setAttribute("aria-selected", String(i === activeIx)); });
    var o = $("lin-opt-" + activeIx); $("lin-q").setAttribute("aria-activedescendant", o.id); o.scrollIntoView({ block: "nearest" });
  }
  function setupSearch() {
    var q = $("lin-q");
    q.addEventListener("input", showSuggest);
    q.addEventListener("focus", showSuggest);
    q.addEventListener("blur", closeSuggest);
    q.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown") { e.preventDefault(); moveActive(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); moveActive(-1); }
      else if (e.key === "Escape") closeSuggest();
      else if (e.key === "Backspace" && !q.value && !state.trail && !state.impact && state.tokens.length) go({ tokens: state.tokens.slice(0, -1) });
      else if (e.key === "Enter" && q.value.trim()) {
        e.preventDefault();
        if (activeIx >= 0 && sugg) commit(sugg.flat[activeIx]);
        else { var top = C.enterCommit(data, q.value); if (top) commit(top); }
      }
    });
    q.addEventListener("paste", function (e) {
      var text = e.clipboardData.getData("text");
      if (text.trim().split(/[\s,]+/).filter(Boolean).length < 2) return;
      e.preventDefault(); q.value = ""; closeSuggest();
      var toks = state.tokens.slice();
      C.parsePaste(data, text).forEach(function (p) {
        var t = p.text;
        if (!toks.some(function (x) { return x.toUpperCase() === t.toUpperCase(); })) toks.push(t);
      });
      go({ tokens: toks, trail: [], impact: null });
    });
    Array.prototype.forEach.call(document.querySelectorAll("input[name=lin-dir]"), function (r) {
      r.addEventListener("change", function () { go({ dir: r.value }); });
    });
    $("lin-depth").addEventListener("change", function (e) {
      go({ depth: e.target.value === "all" ? "all" : parseInt(e.target.value, 10) });
    });
    $("lin-pin").addEventListener("click", function () { go({ pin: !state.pin }, { fit: false, anchor: "none" }); });
    $("lin-table-btn").addEventListener("click", function () { go({ view: state.view ? null : "table" }); });
    $("lin-csv").addEventListener("click", function () {
      var url = URL.createObjectURL(new Blob([C.toCsv(tableRows)], { type: "text/csv" }));
      var a = h("a", { href: url, download: "lineage-links.csv" }, document.body);
      a.click(); a.remove(); URL.revokeObjectURL(url);
    });
  }

  function setupFullscreen() {
    var app = $("lin-app"), btn = $("lin-fs");
    if (!document.fullscreenEnabled) { btn.hidden = true; return; }
    function sync() {
      var on = document.fullscreenElement === app;
      app.classList.toggle("lin-fs", on);
      btn.setAttribute("aria-pressed", String(on));
      if (g && g.cards.length) fit();
    }
    btn.addEventListener("click", function () {
      if (document.fullscreenElement) document.exitFullscreen();
      else app.requestFullscreen();
    });
    document.addEventListener("fullscreenchange", sync);
  }

  async function start() {
    setupPanZoom(); setupSearch(); setupFullscreen();
    try {
      var res = await fetch("data/viewer-data.json");
      if (!res.ok) throw new Error(res.status);
      data = await res.json();
    } catch (err) {
      $("lin-status").textContent = "Could not load data/viewer-data.json. Build it first (see the viewer design page).";
      return;
    }
    addEventListener("hashchange", function () { render(); });
    render();
  }
  start();
})();
