/* Lineage viewer v2: DOM, ELK layout and events. All pure logic lives in
   viewer-core.js; this file never joins keys into strings for state, and
   every selection is a hash change written by the core. */
(function () {
  "use strict";

  var C = window.LineageCore;
  var NS = document.getElementById("lin-svg").namespaceURI;
  var HEAD_H = 40, ROW_H = 22, DIV_H = 18, FILT_H = 34, FOOT_H = 26;
  var MIN_CARD_W = 270, MAX_CARD_W = 460, CHAR_W = 7.2;
  var CHIP_H = 22, GAP_H = 20, HOP_W = 310, HOP_H = 76;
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
    go({ tokens: have ? state.tokens : state.tokens.concat([text]) });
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

  function chipWidth(label) { return Math.min(360, Math.ceil(label.length * 6.9 + 34)); }

  function buildElk() {
    var children = [], edges = [], metas = {}, cards = {}, nodeMeta = {}, nseq = 0;
    var FIXED = { "elk.portConstraints": "FIXED_POS" };
    g.cards.forEach(function (c) {
      var id = "c" + (nseq++), geom = cardGeom(c), ports = [];
      var info = { id: id, card: c, geom: geom, ports: {} };
      cards[c.ds] = info; nodeMeta[id] = { type: "card", info: info };
      function addPorts(tag, y) {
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
    function endpoint(key, side) {
      var info = cards[key.ds];
      if (!info) return null;
      var tag = info.ports[key.col] || info.more || "h";
      return info.id + "." + tag + "." + side;
    }
    var eseq = 0;
    function addEdge(a, b, meta) {
      if (!a || !b) return;
      var id = "e" + (eseq++); edges.push({ id: id, sources: [a], targets: [b] }); metas[id] = meta;
    }
    function evOf(key) {
      var f = ((data.columns || {})[key.ds] || {})[key.col];
      var p = f && C.primaryEvidence(f.evidence);
      return p ? p.split("_").join("-") : "";
    }
    function mid(kind, w, hgt, extra) {
      var id = "n" + (nseq++);
      children.push({ id: id, width: w, height: hgt, layoutOptions: FIXED,
        ports: [port(id + ".W", 0, CHIP_H / 2, "WEST"), port(id + ".E", w, CHIP_H / 2, "EAST")] });
      nodeMeta[id] = Object.assign({ type: kind, id: id, w: w, h: hgt }, extra);
      return id;
    }
    var hopById = {};
    g.hops.forEach(function (hp) { hopById[hp.id] = hp; });
    var hopNodes = {};
    g.edges.forEach(function (e) {
      var hs = e.hops.map(function (i) { return hopById[i]; });
      var copy = hs.filter(function (x) { return x.kind === "copy"; });
      var logic = hs.filter(function (x) { return x.kind === "logic"; });
      var ev = evOf(e.to);
      if (copy.length) {
        var jobs = copy.map(function (x) { return x.job; });
        var label = C.chipLabel(jobs), gap = copy.some(function (x) { return x.gap; });
        var nid = mid("chip", chipWidth(label), CHIP_H + (gap ? GAP_H : 0), {
          hops: copy.map(function (x) { return x.id; }), jobs: jobs, label: label,
          gap: gap ? copy.filter(function (x) { return x.gap; })[0].gap : null, from: e.from, to: e.to });
        var m = { hops: copy.map(function (x) { return x.id; }), ev: ev };
        addEdge(endpoint(e.from, "E"), nid + ".W", m);
        addEdge(nid + ".E", endpoint(e.to, "W"), m);
      }
      logic.forEach(function (hp) {
        var hn = hopNodes[hp.group];
        if (!hn) {
          var nid2 = mid("hop", HOP_W, HOP_H, { hop: hp, hops: [], to: hp.to, ev: ev });
          hn = hopNodes[hp.group] = nodeMeta[nid2];
          addEdge(nid2 + ".E", endpoint(hp.to, "W"), { hopNode: hn, ev: ev });
        }
        hn.hops.push(hp.id);
        addEdge(endpoint(hp.from, "E"), hn.id + ".W", { hops: [hp.id], ev: ev });
      });
    });
    Object.keys(metas).forEach(function (k) {
      if (metas[k].hopNode) metas[k].hops = metas[k].hopNode.hops;
    });
    g.tableLinks.forEach(function (p) {
      var label = p.chip;
      var nid = mid("tchip", chipWidth(label), CHIP_H, { jobs: p.jobs, label: label, from: p.from, to: p.to });
      var info1 = cards[p.from], info2 = cards[p.to];
      if (!info1 || !info2) return;
      addEdge(info1.id + ".h.E", nid + ".W", { hops: [], table: true });
      addEdge(nid + ".E", info2.id + ".h.W", { hops: [], table: true });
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
      "aria-label": "Table " + c.name + ", " + c.columnCount + " columns" + (isRoot ? ", searched" : "") }, parent);
    el("title", {}, grp, c.name);
    pos["card:" + c.ds] = { x: n.x, y: n.y, w: w, h: geom.height };
    var rowKeys = [];
    el("rect", { class: "lin-body", width: w, height: geom.height, rx: 4 }, grp);
    el("rect", { class: "lin-head", x: 1, y: 1, width: w - 2, height: HEAD_H - 2, rx: 3 }, grp);
    el("text", { class: "lin-lib", x: 10, y: 15 }, grp, c.schema);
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


  function drawChip(parent, nm, n) {
    var isTable = nm.type === "tchip", hopSel = state.hop && nm.hops && nm.hops.indexOf(state.hop) >= 0;
    var names = nm.jobs.map(short).join(", ");
    var many = nm.jobs.length > 1;
    var grp = el("g", { class: "lin-chipn" + (hopSel ? " lin-sel" : ""), transform: "translate(" + n.x + "," + n.y + ")",
      role: "button", tabindex: 0,
      "aria-label": (many ? nm.jobs.length + " jobs: " : "Job ") + names + (many ? ". Open the job list in the details" : ". Open details") +
        (nm.gap ? ". " + nm.gap.text : "") }, parent);
    el("title", {}, grp, names + (nm.gap ? "\n" + nm.gap.text : ""));
    el("rect", { x: 0, y: 0, width: nm.w, height: CHIP_H, rx: CHIP_H / 2 }, grp);
    el("text", { x: 11, y: 15 }, grp, fitChars(nm.label, nm.w - 22));
    if (nm.gap) drawGap(grp, nm.w / 2, CHIP_H + 10, nm.gap);
    pos["hop:" + (nm.hops ? nm.hops[0] : nm.id)] = { x: n.x, y: n.y, w: nm.w, h: nm.h };
    onActivate(grp, function () {
      if (isTable) go({ job: nm.jobs[0] }, { anchor: "hop:" + nm.id, ax: grp });
      else go({ hop: nm.hops[0] }, { anchor: "hop:" + nm.hops[0], ax: grp });
    });
    reg.hops.push({ el: grp, hops: nm.hops || [] });
  }

  function drawGap(parent, cx, cy, gap) {
    var w = 92, grp = el("g", { class: "lin-gap" }, parent);
    el("rect", { x: cx - w / 2, y: cy - 8, width: w, height: 16, rx: 3 }, grp);
    el("path", { d: "M" + (cx - w / 2 + 5) + "," + (cy + 3) + "L" + (cx - w / 2 + 11) + "," + (cy - 3) }, grp);
    el("text", { x: cx - w / 2 + 15, y: cy + 3.5 }, grp, "no Statement");
    el("title", {}, grp, gap.text);
  }

  function drawHop(parent, nm, n) {
    var hp = nm.hop, hs = hp.headline || { step: "", logic: "" };
    var sel = state.hop && nm.hops.indexOf(state.hop) >= 0;
    var label = "Hop " + short(hp.job) + ": " + hs.step + ", " + hs.logic + (hp.more ? ", " + hp.more + " more steps" : "") +
      (hp.gap ? ". " + hp.gap.text : "") + ". Open details";
    var grp = el("g", { class: "lin-hopn" + (sel ? " lin-sel" : ""), transform: "translate(" + n.x + "," + n.y + ")" }, parent);
    el("title", {}, grp, short(hp.job) + "\n" + hs.step + "\n" + hs.logic + (hp.gap ? "\n" + hp.gap.text : ""));
    el("rect", { class: "lin-box", width: HOP_W, height: HOP_H, rx: 6 }, grp);
    el("text", { class: "lin-t", x: 8, y: 15 }, grp, fitChars(hs.step, HOP_W - 90));
    var extra = [hp.more ? "+" + hp.more + " more" : "", hp.fanIn > 1 ? hp.fanIn + " inputs" : ""].filter(Boolean).join(" · ");
    if (extra) el("text", { class: "lin-n", x: HOP_W - 8, y: 15, "text-anchor": "end" }, grp, extra);
    el("text", { x: 8, y: 32 }, grp, fitChars(hs.logic, HOP_W - 16));
    el("text", { class: "lin-s", x: 8, y: 47 }, grp, fitChars("job " + short(hp.job), HOP_W - 16));
    var stmt = hp.statementId ? data.statements[hp.statementId] : null;
    if (stmt) {
      var a = el("a", { href: hrefFor({ hop: hp.id }), "aria-label": "Statement of step " + hs.step + ", opens details" }, grp);
      el("text", { class: "lin-s", x: 8, y: 66 }, a, fitChars("Statement: " + C.locationText(stmt, C.locate(stmt, hs.logic)), HOP_W - 16));
      a.addEventListener("click", function (e) { e.preventDefault(); e.stopPropagation(); go({ hop: hp.id }, { anchor: "hop:" + hp.id, ax: grp }); });
    } else if (hp.gap) {
      var bw = HOP_W - 16;
      var gg = el("g", { class: "lin-gap" }, grp);
      el("rect", { x: 8, y: 54, width: bw, height: 16, rx: 3 }, gg);
      el("text", { x: 14, y: 65.5 }, gg, fitChars(hp.gap.text, bw - 12));
      el("title", {}, gg, hp.gap.text);
    }
    pos["hop:" + hp.id] = { x: n.x, y: n.y, w: HOP_W, h: HOP_H };
    var btn = el("rect", { class: "lin-hopbtn", x: 0, y: 0, width: HOP_W, height: 52, rx: 6, role: "button", tabindex: 0, "aria-label": label }, grp);
    function select() { go({ hop: hp.id }, { anchor: "hop:" + hp.id, ax: grp }); }
    onActivate(btn, select);
    grp.addEventListener("click", select);
    reg.hops.push({ el: grp, hops: nm.hops });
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
    reg.edges.forEach(function (x) { toggle(x, x.hops.some(function (i) { return hopSet[i]; })); });
    reg.hops.forEach(function (x) { toggle(x, x.hops.some(function (i) { return hopSet[i]; })); });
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
      (prev.view !== state.view) || opts.fit ||
      ($("lin-app").classList.contains("lin-fs") &&
       !!(prev.sel || prev.hop || prev.job) !== !!(state.sel || state.hop || state.job));
    if (!opts.keepHover) hover = null;
    var anchor = null;
    if (!refit && opts.anchor && opts.ax && opts.anchor !== "none") {
      var r = opts.ax.getBoundingClientRect(), sr = stageRect();
      anchor = { id: opts.anchor, sx: r.left - sr.left, sy: r.top - sr.top };
    }
    g = C.graph(data, state, { hover: hover });
    syncControls();
    var app = $("lin-app");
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
    vp.textContent = ""; pos = {};
    reg = { rows: [], edges: [], hops: [], cards: [] };
    var eg = el("g", {}, vp), ng = el("g", {}, vp);
    out.edges.forEach(function (e) {
      var m = b.metas[e.id], sec = e.sections && e.sections[0];
      if (!sec || !m) return;
      var p = el("path", { class: "lin-edge" + (m.table ? " lin-table-edge" : "") + (m.ev ? " lin-ev-" + m.ev : ""), d: pathD(sec) }, eg);
      reg.edges.push({ el: p, hops: m.hops || [] });
    });
    out.children.forEach(function (n) {
      var nm = b.nodeMeta[n.id];
      if (nm.type === "card") drawCard(ng, nm.info, n);
      else if (nm.type === "hop") drawHop(ng, nm, n);
      else drawChip(ng, nm, n);
    });
    pos["card"] = null;
    bounds = { w: out.width, h: out.height };
    setStatus();
    applyDim();
    placeView(refit, anchor, opts);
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
      if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
      if (e.target.closest && e.target.closest("input,textarea,select,button,a,[role=button],[role=combobox],[contenteditable],#lin-drawer,#lin-tablev")) return;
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

  function codeBlock(parent, lines, first, hl) {
    var pre = h("pre", { class: "lin-code" }, parent);
    lines.forEach(function (ln) {
      var sp = h("span", { class: ln === null ? "" : hl.indexOf(ln[0]) >= 0 ? "lin-hl" : "" }, pre);
      if (ln === null) { h("i", {}, sp, ""); sp.append("…"); return; }
      h("i", {}, sp, String(first + ln[0])); sp.append(ln[1]);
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
    var loc = stmt.location, first = loc.start_line || 1;
    h("div", { class: "lin-step" }, dr, d.location + (d.hit ? " · highlighted line " + (first + d.hit.start) : ""));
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
    h("div", { class: "lin-logic" }, b, clip(logic.join(" → ") || "copy", 200));
  }

  function fieldPaths(dr, key, onlyJob) {
    var groups = C.fieldPaths(data, key).filter(function (gr) { return !onlyJob || gr.job === onlyJob; });
    h("h3", {}, dr, "Field paths (" + groups.reduce(function (n, gr) { return n + gr.paths.length; }, 0) + ")");
    if (!groups.length) h("p", { class: "lin-muted" }, dr, "No traced inputs.");
    groups.forEach(function (gr) {
      var box = h("div", { class: "lin-path-group" }, dr);
      if (gr.fanIn) h("div", { class: "lin-step" }, box, "Job " + gr.jobName + ": " + gr.paths.length + " inputs into " + C.colName(key));
      gr.paths.slice(0, 30).forEach(function (p) {
        pathBlock(box, { from: p.from, to: key, steps: p.steps }, gr.job);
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
      h("p", { class: "lin-muted" }, dr, (f.type || "type unknown") + (f.ordinal ? " · position " + f.ordinal : " · position unknown") +
        (f.evidence && f.evidence.length ? " · " + f.evidence.map(words).join(", ") : ""));
      var bar = h("p", {}, dr);
      var add = h("button", { type: "button" }, bar, "Add to search");
      add.addEventListener("click", function () { addToken(C.colName(key)); });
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
    h("h3", {}, dr, "Steps, source to target");
    var ol = h("ol", {}, dr);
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
    });
    fieldPaths(dr, hop.to, hop.job);
  }

  function renderJobDrawer(dr) {
    var job = state.job, name = short(job);
    h("h2", {}, dr, name);
    var parallel = {};
    g.tableLinks.concat(g.edges).forEach(function (l) {
      if (l.jobs.indexOf(job) >= 0) l.jobs.forEach(function (j) { parallel[j] = 1; });
    });
    var pj = Object.keys(parallel);
    if (pj.length > 1) {
      h("h3", {}, dr, "Jobs on this link (" + pj.length + ")");
      var pl = h("ul", { class: "lin-list" }, dr);
      pj.forEach(function (j) {
        var b = h("button", { type: "button", "aria-pressed": String(j === job) }, h("li", {}, pl), short(j));
        b.addEventListener("click", function () { go({ job: j }); });
      });
    }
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
    links.slice(0, 40).forEach(function (r) { h("li", {}, ul, r.from + " → " + r.to); });
  }

  /* ---------- table view ---------- */

  var TABLE_COLS = [["from", "From"], ["to", "To"], ["job", "Job"], ["kind", "Kind"], ["step", "Step"], ["statement", "Statement"], ["reason", "No-Statement reason"]];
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
      else if (e.key === "Backspace" && !q.value && state.tokens.length) go({ tokens: state.tokens.slice(0, -1) });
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
      go({ tokens: toks });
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
