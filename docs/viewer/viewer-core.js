/* Pure functions behind the lineage viewer v2: search, union reach, card
   rows, hop classification, drawer helpers and hash state. No DOM; tested
   under node. Columns are structured keys {ds, col} (ds is the viewer-data
   dataset id, "ds:LIB.TABLE"), never joined strings. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.LineageCore = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var MAX_DEPTH = 5;
  var DEFAULT_DEPTH = 3;
  var DIRS = ["up", "both", "down"];
  var KIND_CAP = 12;
  var ROW_CAP = 20;
  var CARD_CAP = 60;
  var KINDS = [["flow", "Flows"], ["job", "Jobs"], ["table", "Tables"],
               ["column", "Columns"]];
  var MULTI_WRITER = "multi_writer_temp_column";
  var REASON = {
    log_origin: "No Statement: this hop was found only in the run log",
    macro_unresolved: "No Statement: produced inside a macro, not yet resolved",
    no_code: "No Statement: this step has no code",
  };

  /* ---------- small helpers ---------- */

  function cmp(a, b) { return a < b ? -1 : a > b ? 1 : 0; }
  function short(id) { return String(id).slice(String(id).indexOf(":") + 1); }
  function sameKey(a, b) { return !!a && !!b && a.ds === b.ds && a.col === b.col; }
  function upper(s) { return String(s).toUpperCase(); }
  function lastDot(s) { return String(s).lastIndexOf("."); }

  function colName(key) { return short(key.ds) + "." + key.col; }

  function splitColumn(text) {
    var i = lastDot(text);
    return i > 0 ? { ds: "ds:" + text.slice(0, i), col: text.slice(i + 1) } : null;
  }

  function isIdent(s) {
    if (!s) return false;
    for (var i = 0; i < s.length; i++) {
      var c = s.charCodeAt(i);
      var ok = (c >= 48 && c <= 57) || (c >= 65 && c <= 90) ||
               (c >= 97 && c <= 122) || c === 95 || c === 36;
      if (!ok) return false;
    }
    return true;
  }

  /* Insertion-ordered set of columns, keyed by dataset then column name. */
  function KeySet() { this.m = new Map(); }
  KeySet.prototype.add = function (ds, col, depth) {
    var cols = this.m.get(ds);
    if (!cols) this.m.set(ds, cols = new Map());
    if (cols.has(col)) return false;
    cols.set(col, depth || 0);
    return true;
  };
  KeySet.prototype.has = function (key) {
    var cols = this.m.get(key.ds);
    return !!cols && cols.has(key.col);
  };
  KeySet.prototype.depthOf = function (ds) {
    var cols = this.m.get(ds), best = Infinity;
    if (cols) cols.forEach(function (d) { if (d < best) best = d; });
    return best;
  };
  KeySet.prototype.colsOf = function (ds) {
    return this.m.has(ds) ? Array.from(this.m.get(ds).keys()) : [];
  };
  KeySet.prototype.list = function () {
    var out = [];
    this.m.forEach(function (cols, ds) {
      cols.forEach(function (d, col) { out.push({ ds: ds, col: col }); });
    });
    return out;
  };

  /* ---------- index over viewer data, built once per data object ---------- */

  var CACHE = typeof WeakMap === "function" ? new WeakMap() : null;

  function push(map, k, v) {
    if (!map.has(k)) map.set(k, []);
    map.get(k).push(v);
  }

  function pushObj(obj, k, v) { (obj[k] = obj[k] || []).push(v); }

  function indexOf(data) {
    var ix = CACHE.get(data);
    if (ix) return ix;
    ix = { flows: {}, jobs: {}, tables: {}, colFull: {}, colBare: {},
           cols: [], datasets: [], nodes: {}, succ: new Map(),
           pred: new Map(), downCols: new Map(), tableNames: {} };
    var seen = {};
    (data.nodes || []).forEach(function (n) {
      ix.nodes[n.id] = n;
      if (n.kind === "job") ix.jobs[upper(n.name)] = n.id;
      else { seen[n.id] = true; ix.datasets.push(n.id); }
    });
    Object.keys(data.columns || {}).forEach(function (ds) {
      if (!seen[ds]) { seen[ds] = true; ix.datasets.push(ds); }
    });
    ix.datasets.forEach(function (ds) { ix.tables[upper(short(ds))] = ds; });
    Object.keys(data.flows || {}).forEach(function (f) {
      ix.flows[upper(f)] = f;
    });
    (data.edges || []).forEach(function (e) {
      push(ix.succ, e[0], e[1]);
      push(ix.pred, e[1], e[0]);
    });
    Object.keys(data.columns || {}).forEach(function (ds) {
      Object.keys(data.columns[ds]).forEach(function (col) {
        var full = short(ds) + "." + col, key = { ds: ds, col: col };
        ix.cols.push({ ds: ds, col: col, full: full });
        ix.colFull[upper(full)] = key;
        pushObj(ix.colBare, upper(col), key);
        data.columns[ds][col].inputs.forEach(function (inp) {
          if (!ix.downCols.has(inp.ds)) ix.downCols.set(inp.ds, new Map());
          push(ix.downCols.get(inp.ds), inp.field, { to: key, input: inp });
        });
      });
    });
    Object.keys(data.statements || {}).forEach(function (id) {
      data.statements[id].query_aliases.forEach(function (a) {
        ix.tableNames[a.table_id] = a.table;
      });
    });
    CACHE.set(data, ix);
    return ix;
  }

  function jobsOfFlow(data, ix, flow) {
    return (data.flows[flow] || []).filter(function (id) { return ix.nodes[id]; });
  }

  /* ---------- search ---------- */

  /* 0 exact, 1 prefix, 2 word-boundary prefix, 3 contains, 9 no match. */
  function rankOf(q, names) {
    var best = 9;
    names.forEach(function (n) {
      var U = upper(n), r = 9;
      if (U === q) r = 0;
      else if (U.indexOf(q) === 0) r = 1;
      else {
        for (var i = U.indexOf(q, 1); i > 0; i = U.indexOf(q, i + 1)) {
          if (U[i - 1] === "." || U[i - 1] === "_") { r = 2; break; }
        }
        if (r === 9 && q.length >= 3 && U.indexOf(q) >= 0) r = 3;
      }
      if (r < best) best = r;
    });
    return best;
  }

  function search(data, query) {
    var q = upper(String(query || "").trim());
    if (!q) return { groups: [], top: null };
    var ix = indexOf(data), items = [];
    function add(kind, text, names, sub, bare) {
      var rank = rankOf(q, names);
      if (rank < 9) items.push({ kind: kind, text: text, label: text, rank: rank,
                                 sub: sub || null, bare: !!bare });
    }
    Object.keys(data.flows || {}).forEach(function (f) {
      add("flow", f, [f], jobsOfFlow(data, ix, f).length + " jobs");
    });
    (data.nodes || []).forEach(function (n) {
      if (n.kind === "job") add("job", n.name, [n.name]);
    });
    ix.datasets.forEach(function (ds) {
      var name = short(ds), cols = Object.keys((data.columns || {})[ds] || {});
      add("table", name, [name, name.slice(name.indexOf(".") + 1)],
          cols.length + " columns");
    });
    ix.cols.forEach(function (c) { add("column", c.full, [c.col, c.full]); });
    var bare = ix.colBare[q];
    if (bare && bare.length > 1) {
      items.push({ kind: "column", text: bare[0].col, label: bare[0].col,
                   rank: 0, sub: "in all " + bare.length + " tables", bare: true });
    }
    function order(a, b) {
      return a.rank - b.rank || (b.bare - a.bare) || cmp(a.label, b.label);
    }
    var groups = [], contains = [];
    KINDS.forEach(function (k) {
      var all = items.filter(function (i) { return i.kind === k[0]; }).sort(order);
      var main = all.filter(function (i) { return i.rank <= 2; });
      var sub = all.filter(function (i) { return i.rank === 3; });
      var room = KIND_CAP - Math.min(main.length, KIND_CAP);
      if (main.length) {
        groups.push({ kind: k[0], label: k[1], contains: false,
                      items: main.slice(0, KIND_CAP),
                      more: Math.max(0, main.length - KIND_CAP) });
      }
      if (sub.length) {
        contains.push({ kind: k[0], label: k[1], contains: true,
                        items: sub.slice(0, room),
                        more: sub.length - Math.min(sub.length, room) });
      }
    });
    groups = groups.concat(contains);
    var top = null;
    groups.forEach(function (g) {
      g.items.forEach(function (i) {
        if (i.rank <= 1 && (!top || i.rank < top.rank)) top = i;
      });
    });
    return { groups: groups, top: top };
  }

  /* What Enter commits: an exact or prefix hit, else nothing. */
  function enterCommit(data, query) {
    return search(data, query).top;
  }

  /* Exact match of a token text; null when nothing matches. */
  function resolveToken(data, text) {
    var q = String(text).trim();
    if (!q) return null;
    var hit = null;
    search(data, q).groups.forEach(function (g) {
      g.items.forEach(function (i) {
        if (i.rank === 0 && !hit) hit = i;
      });
    });
    return hit ? resolveExact(data, hit.text) : null;
  }

  function resolveExact(data, text) {
    var ix = indexOf(data), U = upper(String(text).trim());
    if (!U) return null;
    if (ix.flows[U]) {
      var f = ix.flows[U];
      return { text: f, kind: "flow", flow: f, jobs: jobsOfFlow(data, ix, f) };
    }
    if (ix.jobs[U]) {
      var j = ix.jobs[U];
      return { text: ix.nodes[j].name, kind: "job", jobs: [j] };
    }
    if (ix.tables[U]) {
      return { text: short(ix.tables[U]), kind: "table", ds: ix.tables[U] };
    }
    if (ix.colFull[U]) {
      var k = ix.colFull[U];
      return { text: colName(k), kind: "column", cols: [k], bare: false };
    }
    if (ix.colBare[U]) {
      return { text: ix.colBare[U][0].col, kind: "column",
               cols: ix.colBare[U].slice(), bare: true };
    }
    return null;
  }

  function resolveTokens(data, texts) {
    var tokens = [], missing = [];
    (texts || []).forEach(function (t) {
      var r = resolveToken(data, t);
      if (r) tokens.push(r); else missing.push(t);
    });
    return { tokens: tokens, missing: missing };
  }

  /* A pasted list: entries split on comma, newline or space. */
  function parsePaste(data, text) {
    var seen = {}, out = [];
    String(text || "").split(/[\s,]+/).forEach(function (raw) {
      if (!raw || seen[upper(raw)]) return;
      seen[upper(raw)] = true;
      var r = resolveToken(data, raw);
      out.push(r ? { text: r.text, found: true, token: r }
                 : { text: raw, found: false, token: null });
    });
    return out;
  }

  /* ---------- hash state ---------- */

  function defaults() {
    return { tokens: [], dir: "both", depth: DEFAULT_DEPTH, x: [], open: [],
             pin: false, sel: null, hop: null, job: null, view: null };
  }

  function normState(state) {
    var s = defaults();
    Object.keys(state || {}).forEach(function (k) { s[k] = state[k]; });
    return s;
  }

  function enc(s) { return encodeURIComponent(s); }
  function dec(s) {
    try { return decodeURIComponent(s); } catch (e) { return s; }
  }
  function list(v) { return v ? v.split(",").map(dec).filter(Boolean) : []; }

  function parseDepth(v) {
    if (v === "all") return "all";
    var n = parseInt(v, 10);
    return isNaN(n) ? DEFAULT_DEPTH : Math.max(1, Math.min(MAX_DEPTH, n));
  }

  function parseHash(hash) {
    var p = {}, colParams = [];
    String(hash || "").replace(/^#/, "").split("&").forEach(function (kv) {
      var i = kv.indexOf("=");
      if (i <= 0) return;
      if (kv.slice(0, i) === "col") colParams.push(dec(kv.slice(i + 1)));
      p[kv.slice(0, i)] = kv.slice(i + 1);
    });
    var s = defaults();
    s.tokens = list(p.q);
    if (!p.q && p.focus) {
      var focus = short(dec(p.focus));
      var cols = colParams.map(function (c) {
        var bar = c.indexOf("|");
        return bar >= 0 ? short(c.slice(0, bar)) + "." + c.slice(bar + 1)
                        : focus + "." + c;
      });
      s.tokens = cols.length ? cols : [focus];
    }
    if (DIRS.indexOf(p.dir) >= 0) s.dir = p.dir;
    s.depth = parseDepth(p.depth);
    list(p.x).forEach(function (e) {
      var i = e.indexOf(":"), side = e.slice(0, i);
      if (i > 0 && (side === "up" || side === "down")) {
        s.x.push({ side: side, ds: "ds:" + dec(e.slice(i + 1)) });
      }
    });
    s.open = list(p.open).map(function (n) { return "ds:" + n; });
    s.pin = p.pin === "1";
    s.view = p.view === "table" ? "table" : null;
    if (p.trail) s.trail = list(p.trail);
    else if (p.impact) s.impact = dec(p.impact);
    var sel = p.sel ? splitColumn(dec(p.sel)) : null;
    if (sel) s.sel = sel;
    else if (p.hop) s.hop = dec(p.hop);
    else if (p.job) s.job = "job:" + dec(p.job);
    return s;
  }

  function formatHash(state) {
    var s = normState(state), parts = [];
    function put(k, v) { parts.push(k + "=" + v); }
    if (s.tokens.length) put("q", s.tokens.map(enc).join(","));
    if (s.dir !== "both") put("dir", s.dir);
    if (s.depth !== DEFAULT_DEPTH) put("depth", String(s.depth));
    if (s.x.length) {
      put("x", s.x.map(function (e) {
        return e.side + ":" + enc(short(e.ds));
      }).join(","));
    }
    if (s.open.length) put("open", s.open.map(function (d) { return enc(short(d)); }).join(","));
    if (s.pin) put("pin", "1");
    if (s.sel) put("sel", enc(colName(s.sel)));
    else if (s.hop) put("hop", enc(s.hop));
    else if (s.job) put("job", enc(short(s.job)));
    if (s.view) put("view", s.view);
    if (s.trail && s.trail.length) put("trail", s.trail.map(enc).join(","));
    else if (s.impact) put("impact", enc(s.impact));
    return parts.length ? "#" + parts.join("&") : "";
  }

  /* A new state: x clears when tokens, Depth or Direction change; a new
     sel, hop or job replaces the other two. */
  function update(state, patch) {
    var s = normState(state), out = normState(state);
    Object.keys(patch).forEach(function (k) { out[k] = patch[k]; });
    if (JSON.stringify(out.tokens) !== JSON.stringify(s.tokens) ||
        out.depth !== s.depth || out.dir !== s.dir) {
      if (!("x" in patch)) out.x = [];
    }
    ["sel", "hop", "job"].forEach(function (k) {
      if (patch[k]) ["sel", "hop", "job"].forEach(function (o) {
        if (o !== k) out[o] = null;
      });
    });
    if (patch.impact) out.trail = [];
    else if (patch.trail && patch.trail.length) out.impact = null;
    return out;
  }

  /* ---------- hops ---------- */

  function hopId(from, to, job) {
    return colName(to) + "<" + colName(from) + "@" + short(job);
  }

  function parseHopId(id) {
    var at = String(id).lastIndexOf("@"), lt = String(id).indexOf("<");
    if (at < 0 || lt < 0) return null;
    var to = splitColumn(id.slice(0, lt)), from = splitColumn(id.slice(lt + 1, at));
    return to && from ? { from: from, to: to, job: "job:" + id.slice(at + 1) } : null;
  }

  /* A step is an identity copy when the Statement logic is empty or a bare
     (optionally qualified) reference to the hop's source or target column. */
  function isIdentityStep(logic, from, to) {
    var t = String(logic == null ? "" : logic).trim();
    if (!t) return true;
    var parts = t.split(".");
    if (!parts.every(isIdent) || parts.length > 2) return false;
    var name = upper(parts[parts.length - 1]);
    return name === upper(from.col) || name === upper(to.col);
  }

  function gapText(reason) {
    return reason ? (REASON[reason] ||
                     "No Statement: " + String(reason).split("_").join(" "))
                  : "No Statement";
  }

  function classifyInput(data, from, to, input) {
    var hs = input.hop_statements || [];
    var steps = (input.path || []).map(function (st, i) {
      var h = hs[i] || {};
      return {
        index: i, step: st.step, logic: st.logic, confirmed: !!st.confirmed,
        copy: isIdentityStep(st.logic, from, to),
        statementId: h.statement_id || null,
        noStatementReason: h.no_statement_reason || null,
        chain: st.statement_chain || [],
      };
    });
    var real = steps.filter(function (s) { return !s.copy; });
    var withStatement = steps.filter(function (s) { return s.statementId; });
    var terminal = withStatement.filter(function (s) {
      return s.statementId === input.statement_id;
    })[0];
    var kind = real.length ? "logic" : "copy";
    var headline = real[0] || terminal || withStatement[0] ||
                   steps[steps.length - 1] || null;
    var statementId = headline && headline.statementId;
    if (!statementId) {
      statementId = (terminal || withStatement[0] || {}).statementId ||
                    input.statement_id || null;
    }
    var gap = null;
    if (!statementId) {
      gap = { reason: (headline && headline.noStatementReason) ||
                      input.no_statement_reason || null };
      gap.text = gapText(gap.reason);
    }
    return { steps: steps, kind: kind, headline: headline,
             merged: !!input.paths_merged,
             more: Math.max(0, real.length - 1),
             statementId: statementId, gap: gap };
  }

  function buildHop(data, from, to, job, inputs) {
    var cls = inputs.map(function (i) { return classifyInput(data, from, to, i); });
    var pick = cls.filter(function (c) { return c.kind === "logic"; })[0] || cls[0];
    return {
      id: hopId(from, to, job), from: from, to: to, job: job,
      inputs: inputs, kind: cls.some(function (c) { return c.kind === "logic"; })
        ? "logic" : "copy",
      merged: pick.merged, steps: pick.steps, headline: pick.headline, more: pick.more,
      statementId: pick.statementId, gap: pick.gap,
    };
  }

  /* ---------- the union graph ---------- */

  function fieldInputs(data, ds, col) {
    var f = ((data.columns || {})[ds] || {})[col];
    return f ? f.inputs : [];
  }

  function pathIn(hops, key) {
    var keys = new KeySet(), ids = {}, out = [];
    function walk(forward) {
      var queue = [key], seen = new KeySet();
      seen.add(key.ds, key.col);
      while (queue.length) {
        var k = queue.shift();
        hops.forEach(function (h) {
          var here = forward ? h.from : h.to, next = forward ? h.to : h.from;
          if (!sameKey(here, k)) return;
          if (!ids[h.id]) { ids[h.id] = true; out.push(h.id); }
          if (seen.add(next.ds, next.col)) queue.push(next);
        });
      }
      return seen;
    }
    [walk(false), walk(true)].forEach(function (s) {
      s.list().forEach(function (k) { keys.add(k.ds, k.col); });
    });
    return { keys: keys.list(), hops: out };
  }

  function orderCols(data, ds, cols) {
    var f = (data.columns || {})[ds] || {};
    function ord(c) {
      var o = f[c] && f[c].ordinal;
      return typeof o === "number" ? o : null;
    }
    var known = cols.filter(function (c) { return ord(c) !== null; })
      .sort(function (a, b) { return ord(a) - ord(b) || cmp(a, b); });
    var unknown = cols.filter(function (c) { return ord(c) === null; }).sort(cmp);
    return { known: known, unknown: unknown, ordinal: ord };
  }

  /* Rows of one card in order, with the "position unknown" divider and the
     safety net: above ROW_CAP unexempt rows they collapse into one "+N more"
     entry that names the hidden columns. */
  function layoutRows(data, ds, cols, exempt, expanded) {
    var o = orderCols(data, ds, cols), rows = [];
    var all = o.known.concat(o.unknown);
    var unexempt = all.filter(function (c) { return !exempt(c); });
    var hide = !expanded && unexempt.length > ROW_CAP;
    var hidden = hide ? unexempt : [];
    var dividerDone = o.known.length === 0;
    all.forEach(function (c) {
      if (hidden.indexOf(c) >= 0) return;
      if (!dividerDone && o.ordinal(c) === null) {
        rows.push({ type: "divider", label: "position unknown" });
        dividerDone = true;
      }
      rows.push({ type: "row", ds: ds, col: c, ordinal: o.ordinal(c),
                  exempt: exempt(c) });
    });
    if (hidden.length) {
      rows.push({ type: "more", count: hidden.length, cols: hidden,
                  label: "+" + hidden.length + " more",
                  title: hidden.join(", ") });
    }
    return rows;
  }

  function flagCounts(data, ds) {
    var node = ((indexOf(data).nodes)[ds]) || {};
    var ids = {};
    (node.flag_ids || []).forEach(function (id) { ids[id] = 1; });
    var cols = (data.columns || {})[ds] || {};
    Object.keys(cols).forEach(function (c) {
      cols[c].flags.forEach(function (id) { ids[id] = 1; });
    });
    var counts = { info: 0, warning: 0, error: 0 };
    Object.keys(ids).forEach(function (id) {
      if (data.flags[id]) counts[data.flags[id].severity]++;
    });
    return counts;
  }

  /* Table-level breadth-first walk over datasets and jobs. A job one step
     from a dataset counts as the same table hop as the dataset beyond it. */
  function walkTables(ix, starts, up, down, max) {
    var seen = new Map(), queue = [];
    starts.forEach(function (id) { seen.set(id, 0); queue.push(id); });
    while (queue.length) {
      var id = queue.shift(), d = seen.get(id);
      if (Math.ceil((d + 1) / 2) > max) continue;
      var next = [];
      if (up) next = next.concat(ix.pred.get(id) || []);
      if (down) next = next.concat(ix.succ.get(id) || []);
      next.forEach(function (n) {
        if (!seen.has(n)) { seen.set(n, d + 1); queue.push(n); }
      });
    }
    return seen;
  }

  /* walkTables must not turn around: split by side so a downstream walk
     never climbs back up through a shared job. */
  function walkSide(ix, starts, side, max) {
    return walkTables(ix, starts, side === "up", side === "down", max);
  }

  function graph(data, state, opts) {
    opts = opts || {};
    var s = normState(state), ix = indexOf(data);
    var res = resolveTokens(data, s.tokens);
    var max = s.depth === "all" ? Infinity : s.depth;
    var wantUp = s.dir !== "down", wantDown = s.dir !== "up";
    var cap = opts.cap || CARD_CAP;

    var colRoots = [], tableStarts = [], badges = new Map();
    function badge(ds, tok) {
      if (!badges.has(ds)) badges.set(ds, []);
      badges.get(ds).push({ text: tok.text, kind: tok.kind });
    }
    res.tokens.forEach(function (t) {
      if (t.kind === "column") {
        t.cols.forEach(function (k) { colRoots.push(k); badge(k.ds, t); });
      } else if (t.kind === "table") {
        tableStarts.push(t.ds); badge(t.ds, t);
      } else {
        t.jobs.forEach(function (j) {
          tableStarts.push(j);
          (ix.pred.get(j) || []).concat(ix.succ.get(j) || [])
            .forEach(function (ds) { badge(ds, t); });
        });
      }
    });

    /* column paths: the union over every searched column */
    var keys = new KeySet(), inputs = new Set(), links = [];
    colRoots.forEach(function (k) { keys.add(k.ds, k.col, 0); });
    function link(from, to, input) {
      if (!inputs.has(input)) { inputs.add(input); links.push({ from: from, to: to, input: input }); }
    }
    function walkColumns(forward) {
      var visited = new KeySet(), queue = [];
      colRoots.forEach(function (k) { if (visited.add(k.ds, k.col)) queue.push([k, 0]); });
      while (queue.length) {
        var cur = queue.shift(), k = cur[0], d = cur[1];
        if (d >= max) continue;
        var steps = forward
          ? ((ix.downCols.get(k.ds) || new Map()).get(k.col) || []).map(function (c) {
              return { other: c.to, from: k, to: c.to, input: c.input };
            })
          : fieldInputs(data, k.ds, k.col).map(function (i) {
              var f = { ds: i.ds, col: i.field };
              return { other: f, from: f, to: k, input: i };
            });
        steps.forEach(function (st) {
          link(st.from, st.to, st.input);
          keys.add(st.other.ds, st.other.col, d + 1);
          if (visited.add(st.other.ds, st.other.col)) queue.push([st.other, d + 1]);
        });
      }
    }
    if (colRoots.length) {
      if (wantUp) walkColumns(false);
      if (wantDown) walkColumns(true);
    }

    /* table, job and flow tokens: cards only, no rows */
    var scope = new Map(), scopeJobs = new Set();
    function scopeAdd(id, d) {
      if (id.indexOf("ds:") === 0) {
        if (!scope.has(id) || scope.get(id) > d) scope.set(id, d);
      } else scopeJobs.add(id);
    }
    tableStarts.forEach(function (id) { if (id.indexOf("ds:") === 0) scopeAdd(id, 0); });
    if (tableStarts.length) {
      [wantUp && "up", wantDown && "down"].filter(Boolean).forEach(function (side) {
        walkSide(ix, tableStarts, side, max).forEach(function (d, id) {
          scopeAdd(id, Math.ceil(d / 2));
        });
      });
    }

    /* boundary handles: one more hop per side, on top of Depth */
    function stepColumns(ds, side, into) {
      var added = [];
      keys.colsOf(ds).forEach(function (c) {
        var k = { ds: ds, col: c }, d = keys.m.get(ds).get(c);
        var steps = side === "up"
          ? fieldInputs(data, ds, c).map(function (i) {
              return { other: { ds: i.ds, col: i.field }, from: { ds: i.ds, col: i.field }, to: k, input: i };
            })
          : ((ix.downCols.get(ds) || new Map()).get(c) || []).map(function (e) {
              return { other: e.to, from: k, to: e.to, input: e.input };
            });
        steps.forEach(function (st) { added.push([st, d + 1]); });
      });
      return added;
    }
    function stepTables(ds, side) {
      var out = [];
      ((side === "up" ? ix.pred : ix.succ).get(ds) || []).forEach(function (j) {
        ((side === "up" ? ix.pred : ix.succ).get(j) || []).forEach(function (n) {
          out.push({ job: j, ds: n });
        });
      });
      return out;
    }
    s.x.forEach(function (e) {
      if ((e.side === "up" && !wantUp) || (e.side === "down" && !wantDown)) return;
      stepColumns(e.ds, e.side).forEach(function (a) {
        link(a[0].from, a[0].to, a[0].input);
        keys.add(a[0].other.ds, a[0].other.col, a[1]);
      });
      if (scope.has(e.ds)) {
        stepTables(e.ds, e.side).forEach(function (n) {
          scopeJobs.add(n.job);
          if (!scope.has(n.ds)) scope.set(n.ds, scope.get(e.ds) + 1);
        });
      }
    });

    /* cards, capped nearest the roots first */
    var depthOf = new Map();
    keys.m.forEach(function (cols, ds) { depthOf.set(ds, keys.depthOf(ds)); });
    scope.forEach(function (d, ds) {
      if (!depthOf.has(ds) || depthOf.get(ds) > d) depthOf.set(ds, d);
    });
    var order = Array.from(depthOf.keys());
    var total = order.length;
    if (total > cap) {
      order = order.map(function (ds, i) { return { ds: ds, i: i }; })
        .sort(function (a, b) { return depthOf.get(a.ds) - depthOf.get(b.ds) || a.i - b.i; })
        .slice(0, cap).sort(function (a, b) { return a.i - b.i; })
        .map(function (o) { return o.ds; });
    }
    var shown = new Set(order);
    links = links.filter(function (l) { return shown.has(l.from.ds) && shown.has(l.to.ds); });

    /* hops: one per (from, to, job) */
    var groups = new Map(), hops = [];
    links.forEach(function (l) {
      var id = JSON.stringify([l.from.ds, l.from.col, l.to.ds, l.to.col, l.input.job]);
      if (!groups.has(id)) groups.set(id, { from: l.from, to: l.to, job: l.input.job, inputs: [] });
      groups.get(id).inputs.push(l.input);
    });
    groups.forEach(function (g) { hops.push(buildHop(data, g.from, g.to, g.job, g.inputs)); });
    hops.sort(function (a, b) { return cmp(a.id, b.id); });
    /* column edges, each with the jobs that make it */
    var edgeMap = new Map(), edges = [];
    hops.forEach(function (h) {
      var k = JSON.stringify([h.from.ds, h.from.col, h.to.ds, h.to.col]);
      if (!edgeMap.has(k)) {
        var e = { from: h.from, to: h.to, hops: [], jobs: [] };
        edgeMap.set(k, e); edges.push(e);
      }
      var e2 = edgeMap.get(k);
      e2.hops.push(h.id);
      if (e2.jobs.indexOf(h.job) < 0) e2.jobs.push(h.job);
    });
    /* table links among table-scope cards, where no column edge exists */
    var covered = new Set(links.map(function (l) { return JSON.stringify([l.from.ds, l.to.ds]); }));
    var pairs = new Map(), tableLinks = [];
    scopeJobs.forEach(function (j) {
      (ix.pred.get(j) || []).forEach(function (a) {
        (ix.succ.get(j) || []).forEach(function (b) {
          if (!scope.has(a) || !scope.has(b) || !shown.has(a) || !shown.has(b)) return;
          var k = JSON.stringify([a, b]);
          if (covered.has(k)) return;
          if (!pairs.has(k)) {
            var p = { from: a, to: b, jobs: [] };
            pairs.set(k, p); tableLinks.push(p);
          }
          pairs.get(k).jobs.push(j);
        });
      });
    });

    /* exemptions from the safety net */
    var exempt = new KeySet(), pinned = null, hover = null;
    colRoots.forEach(function (k) { exempt.add(k.ds, k.col); });
    if (s.sel) {
      exempt.add(s.sel.ds, s.sel.col);
      if (s.pin) pinned = pathIn(hops, s.sel);
    }
    if (pinned) pinned.keys.forEach(function (k) { exempt.add(k.ds, k.col); });
    if (opts.hover) {
      hover = pathIn(hops, opts.hover);
      hover.keys.forEach(function (k) { exempt.add(k.ds, k.col); });
    }
    var selHop = s.hop ? parseHopId(s.hop) : null;
    if (selHop) {
      exempt.add(selHop.to.ds, selHop.to.col);
      hops.forEach(function (h) {
        if (h.job === selHop.job && sameKey(h.to, selHop.to)) exempt.add(h.from.ds, h.from.col);
      });
    }

    /* cards */
    var finalKeys = new KeySet();
    order.forEach(function (ds) {
      keys.colsOf(ds).forEach(function (c) { finalKeys.add(ds, c, keys.m.get(ds).get(c)); });
    });
    function boundary(ds, side) {
      if ((side === "up" && !wantUp) || (side === "down" && !wantDown)) return 0;
      var fresh = new KeySet(), n = 0;
      stepColumns(ds, side).forEach(function (a) {
        var o = a[0].other;
        if (!finalKeys.has(o) && fresh.add(o.ds, o.col)) n++;
      });
      if (scope.has(ds)) {
        var seen = {};
        stepTables(ds, side).forEach(function (t) {
          if (!shown.has(t.ds) && !seen[t.ds]) { seen[t.ds] = true; n++; }
        });
      }
      return n;
    }
    var cards = order.map(function (ds) {
      var name = short(ds), dot = name.indexOf(".");
      var cols = finalKeys.colsOf(ds), expanded = s.open.indexOf(ds) >= 0;
      return {
        ds: ds, name: name,
        schema: dot > 0 ? name.slice(0, dot) : "",
        temporary: !!(ix.nodes[ds] || {}).temporary,
        exported: !!(ix.nodes[ds] || {}).exported,
        table: dot > 0 ? name.slice(dot + 1) : name,
        columnCount: Object.keys((data.columns || {})[ds] || {}).length,
        depth: depthOf.get(ds), roots: badges.get(ds) || [],
        expanded: expanded, flagCounts: flagCounts(data, ds),
        rows: layoutRows(data, ds, cols, function (c) {
          return exempt.has({ ds: ds, col: c });
        }, expanded),
        up: boundary(ds, "up"), down: boundary(ds, "down"),
      };
    });

    return {
      tokens: res.tokens, missing: res.missing, cards: cards, hops: hops,
      boxes: jobBoxes(data, ix, hops, cards, finalKeys, scope, shown,
                      scopeJobs, wantUp),
      edges: edges, tableLinks: tableLinks, pinned: pinned, hover: hover,
      shown: cards.length, total: total, capped: total > cards.length,
      status: res.missing.length ? "no match: " + res.missing.join(", ") : "",
    };
  }

  /* ---------- job boxes ---------- */

  var NO_SOURCE = "no source column", NOT_KNOWN = "source not known";

  /* Why the job's sources for a column are not all known: the Gaps on the
     column, or on its table when the column has neither Gap nor input. */
  function jobGaps(data, job, to) {
    var f = ((data.columns || {})[to.ds] || {})[to.col] || {};
    var ids = f.gaps || [];
    if (!ids.length && !(f.inputs || []).length) {
      ids = (indexOf(data).nodes[to.ds] || {}).gap_ids || [];
    }
    return ids.filter(function (id) { return data.gaps[id].job === job; })
      .map(function (id) {
        return "Gap: " + String(data.gaps[id].reason).split("_").join(" ");
      });
  }

  /* One mark's worth of text for each distinct reason. */
  function gapMark(texts) {
    var distinct = texts.filter(function (t, i) {
      return texts.indexOf(t) === i;
    });
    return distinct.length
      ? { text: distinct.join("; "), texts: distinct } : null;
  }

  /* The row of a column the job writes with no source column; null when the
     data does not say that this job writes it. */
  function bareRow(data, job, to, soleWriter) {
    var f = ((data.columns || {})[to.ds] || {})[to.col];
    if (!f || f.inputs.some(function (i) { return i.job === job; })) {
      return null;
    }
    var made = (f.made_in || []).indexOf(job) >= 0 ||
               (soleWriter && !!f.generated);
    var why = jobGaps(data, job, to);
    if (!made && !why.length && !soleWriter) return null;
    if (made || soleWriter) {
      (f.flags || []).forEach(function (id) {
        var flag = data.flags[id];
        if (flag && flag.severity === "error") {
          why.push("Flag: " + String(flag.reason).split("_").join(" "));
        }
      });
    }
    if (!made && !why.length) {
      why.push("Nothing is known behind this column");
    }
    var evidence = f.evidence && primaryEvidence(f.evidence);
    return {
      to: to, hop: null, kind: "none", sources: [], step: "",
      logic: why.length ? NOT_KNOWN : NO_SOURCE, more: 0,
      statementId: null, gap: gapMark(why), evidence: evidence || null,
    };
  }

  function rowOf(data, job, hops) {
    var first = hops.filter(function (h) { return h.kind === "logic"; })[0] ||
                hops[0];
    var steps = new Set();
    hops.forEach(function (h) {
      h.steps.forEach(function (st) {
        if (!st.copy) steps.add(JSON.stringify([st.step, st.logic]));
      });
    });
    var head = first.kind === "logic" ? first.headline : null;
    var why = hops.filter(function (h) { return h.gap; })
      .map(function (h) { return h.gap.text; })
      .concat(jobGaps(data, job, first.to));
    var field = ((data.columns || {})[first.to.ds] || {})[first.to.col];
    var evidence = field && primaryEvidence(field.evidence);
    return {
      to: first.to, hop: first.id, kind: first.kind,
      sources: hops.map(function (h) { return { from: h.from, hop: h.id }; }),
      step: head ? head.step : "", logic: head ? head.logic : "copy",
      more: Math.max(0, steps.size - 1),
      statementId: first.statementId, gap: gapMark(why),
      evidence: evidence || null,
    };
  }

  /* The tables of a job's name line: each end of a pair of shown tables
     that no row of the job already joins, and, where the job has no table
     on the other side, each table that no row reaches. Counted per table,
     so that the work follows the lines and not the pairs. */
  function nameLine(reads, writes, rows) {
    var joined = new Set(), from = new Map(), to = new Map();
    var readSet = new Set(reads), writeSet = new Set(writes);
    var rowReads = new Set(), rowWrites = new Set();
    function count(m, k) { m.set(k, (m.get(k) || 0) + 1); }
    rows.forEach(function (row) {
      var b = row.to.ds;
      rowWrites.add(b);
      row.sources.forEach(function (s) {
        var a = s.from.ds, k = JSON.stringify([a, b]);
        rowReads.add(a);
        if (joined.has(k) || !readSet.has(a) || !writeSet.has(b)) return;
        joined.add(k); count(from, a); count(to, b);
      });
    });
    function unjoined(tables, other, counts, inRows) {
      return tables.filter(function (t) {
        return other.length ? (counts.get(t) || 0) < other.length
                            : !inRows.has(t);
      });
    }
    return { reads: unjoined(reads, writes, from, rowReads),
             writes: unjoined(writes, reads, to, rowWrites) };
  }

  /* One box for each job that is drawn, with all that the drawing needs:
     the tables on its name line, and a row for each column it writes. */
  function jobBoxes(data, ix, hops, cards, keys, scope, shown, scopeJobs,
                    wantUp) {
    var written = new Map(), place = new Map();
    cards.forEach(function (c) {
      c.rows.forEach(function (r) {
        if (r.type === "row") {
          place.set(JSON.stringify([c.ds, r.col]), place.size);
        }
      });
    });
    hops.forEach(function (h) {
      if (!written.has(h.job)) written.set(h.job, new Map());
      var cols = written.get(h.job);
      var k = JSON.stringify([h.to.ds, h.to.col]);
      if (!cols.has(k)) cols.set(k, []);
      cols.get(k).push(h);
    });
    var jobs = new Set(scopeJobs);
    written.forEach(function (cols, job) { jobs.add(job); });
    /* rows with no hop; upstream of a column, so not for Direction down */
    var bare = new Map();
    cards.forEach(function (c) {
      var writers = ix.pred.get(c.ds) || [];
      keys.colsOf(c.ds).forEach(function (col) {
        writers.forEach(function (job) {
          if (!wantUp && !jobs.has(job)) return;
          var row = bareRow(data, job, { ds: c.ds, col: col },
                            writers.length === 1);
          if (!row) return;
          push(bare, job, row);
          jobs.add(job);
        });
      });
    });
    function inScope(ds) { return scope.has(ds) && shown.has(ds); }
    function at(row) {
      var i = place.get(JSON.stringify([row.to.ds, row.to.col]));
      return i === undefined ? place.size : i;
    }
    var boxes = [];
    Array.from(jobs).sort(cmp).forEach(function (job) {
      var rows = (bare.get(job) || []).slice();
      (written.get(job) || new Map()).forEach(function (into) {
        rows.push(rowOf(data, job, into));
      });
      rows.sort(function (a, b) {
        return at(a) - at(b) || cmp(colName(a.to), colName(b.to));
      });
      var tables = new Set(rows.map(function (r) { return r.to.ds; }));
      rows.forEach(function (r) {
        r.name = tables.size > 1 ? colName(r.to) : r.to.col;
      });
      var line = { reads: [], writes: [] };
      if (scopeJobs.has(job)) {
        line = nameLine((ix.pred.get(job) || []).filter(inScope),
                        (ix.succ.get(job) || []).filter(inScope), rows);
      }
      if (!rows.length && !line.reads.length && !line.writes.length) return;
      boxes.push({ job: job, reads: line.reads, writes: line.writes,
                   rows: rows });
    });
    return boxes;
  }

  /* The path (ancestors and descendants) of a column within a graph. */
  function pathOf(g, key) { return pathIn(g.hops, key); }

  /* ---------- drawer helpers ---------- */

  /* The libraries of sas_lineage/temporary.py. */
  function isWork(name) {
    return /^(work|spdswork)\./i.test(String(name));
  }

  function tableName(data, id) {
    var ix = indexOf(data);
    if (ix.tableNames[id]) return ix.tableNames[id];
    if (ix.nodes[id]) return ix.nodes[id].name;
    if (String(id).indexOf("ds:") === 0) return short(id);
    return String(id).indexOf("tbl_") === 0 ? "unknown table" : String(id);
  }

  function aliasLines(data, stmt) {
    var macros = (stmt.macro_values || []).map(function (m) {
      var name = "&" + m.name;
      return { alias: name, table: "", sources: [], macro: true,
        text: name + " = " + m.value };
    });
    return (stmt.query_aliases || []).map(function (a) {
      var text = a.alias + " = " + a.table;
      var sources = (a.resolves_to || []).map(function (id) { return tableName(data, id); });
      if (isWork(a.table)) {
        text += sources.length
          ? " · table sources: " + sources.join(", ")
          : " · not traced to a real table";
      }
      return { alias: a.alias, table: a.table, sources: sources, text: text };
    }).concat(macros);
  }

  /* Substitute each alias.column with a real table.column: the alias's own
     table when real, its single resolves_to entry, else the hop input's
     table; flagged whenever it is not that plain. */
  function resolveExpression(data, stmt, logic, inputDs) {
    var al = {}, notes = [];
    (stmt.query_aliases || []).forEach(function (a) { al[a.alias.toLowerCase()] = a; });
    var text = String(logic).replace(/\b(\w+)\.(\w+)/g, function (m, alias, col) {
      var a = al[alias.toLowerCase()];
      if (!a) return m;
      if (!isWork(a.table)) return a.table + "." + col;
      var r = a.resolves_to || [];
      if (r.length === 1) return tableName(data, r[0]) + "." + col;
      if (!r.length) {
        notes.push({ alias: alias, reason: "no_sources", text: "alias " + alias +
          " is not traced to a real table" });
        return a.table + "." + col;
      }
      notes.push({ alias: alias, reason: "several_sources", text: "alias " + alias +
        " reaches " + r.length + " tables" });
      return isWork(short(inputDs)) ? a.table + "." + col : short(inputDs) + "." + col;
    });
    return { text: text, flagged: notes.length > 0, notes: notes };
  }

  /* Lines (0-based, within the Statement) of the logic when it occurs
     exactly once ignoring whitespace; else null. */
  function locate(stmt, logic) {
    var t = stmt.text, norm = "", map = [];
    for (var i = 0; i < t.length; i++) {
      if (t[i].trim() !== "") { norm += t[i]; map.push(i); }
    }
    var needle = String(logic || "").split(/\s+/).join("");
    var a = needle ? norm.indexOf(needle) : -1;
    if (a < 0 || norm.indexOf(needle, a + 1) >= 0) return null;
    function line(ix) { return t.slice(0, ix).split("\n").length - 1; }
    return { start: line(map[a]), end: line(map[a + needle.length - 1]) };
  }

  function locationText(stmt, hit) {
    var loc = stmt.location, n = hit ? loc.start_line + hit.start : null;
    // Other log lines sit between a log Statement's lines: give the range.
    if (loc.kind === "log") {
      return "run log " + loc.path + ", lines " + loc.start_line + " to " +
             loc.end_line;
    }
    return loc.kind === "file"
      ? loc.path + (n ? ":" + n : "")
      : "metadata " + loc.metadata_object_id + (n ? ", line " + n : "");
  }

  /* Each SAS statement of a hop's Statement chain, and where it is. */
  function chainLines(chain) {
    return chain.map(function (s) {
      var loc = s.location, where;
      if (loc.kind === "log") where = locationText(s, null);
      else {
        where = (loc.path ? loc.path + ", " : "") +
          (loc.start_line === loc.end_line
            ? "line " + loc.start_line
            : "lines " + loc.start_line + "-" + loc.end_line);
      }
      return { where: where, text: s.text };
    });
  }

  function hopFlags(data, hop) {
    var out = [];
    function add(id, where) { if (data.flags[id]) out.push({ flag: data.flags[id], where: where }); }
    var jobNode = indexOf(data).nodes[hop.job] || {};
    var where = colName(hop.from) + " → " + colName(hop.to) +
                " (" + short(hop.job) + ")";
    (jobNode.flag_ids || []).forEach(function (id) { add(id, "job " + short(hop.job)); });
    var f = ((data.columns || {})[hop.to.ds] || {})[hop.to.col];
    ((f && f.flags) || []).forEach(function (id) { add(id, where); });
    return out;
  }

  /* Everything the drawer shows for one hop. */
  function hopDetail(data, hop) {
    var step = hop.headline;
    var stmt = hop.statementId ? data.statements[hop.statementId] : null;
    var detail = {
      hop: hop, step: step, statement: stmt, gap: hop.gap,
      source: colName(hop.from), target: colName(hop.to),
      flags: hopFlags(data, hop), hit: null, location: null,
      resolved: null, aliases: [], multiWriter: false,
      chain: chainLines((step && step.chain) || []),
    };
    if (stmt) {
      detail.hit = locate(stmt, step && step.logic);
      detail.location = locationText(stmt, detail.hit);
      detail.resolved = resolveExpression(data, stmt, step ? step.logic : "", hop.from.ds);
      detail.aliases = aliasLines(data, stmt);
      detail.multiWriter = detail.flags.some(function (f) {
        return f.flag.reason === MULTI_WRITER;
      });
    }
    return detail;
  }

  /* Field paths into a column, one group per hop (job) so fan-in reads as
     several paths under one hop. */
  function fieldPaths(data, key) {
    var groups = [], byJob = {};
    fieldInputs(data, key.ds, key.col).forEach(function (inp) {
      var from = { ds: inp.ds, col: inp.field };
      var g = byJob[inp.job];
      if (!g) {
        g = byJob[inp.job] = { job: inp.job, jobName: short(inp.job), to: key, paths: [] };
        groups.push(g);
      }
      g.paths.push({ from: from, hopId: hopId(from, key, inp.job),
                     merged: !!inp.paths_merged,
                     steps: (inp.path || []).slice() });
    });
    groups.forEach(function (g) {
      g.inputs = distinctSources(g.paths);
      g.fanIn = g.inputs > 1;
    });
    return groups;
  }

  function distinctSources(paths) {
    var seen = {};
    paths.forEach(function (p) { seen[JSON.stringify([p.from.ds, p.from.col])] = 1; });
    return Object.keys(seen).length;
  }

  /* How many field paths, as text: a source on many paths is not one. */
  function pathCount(groups) {
    var listed = 0, merged = 0;
    groups.forEach(function (g) {
      var many = g.paths.filter(function (p) { return p.merged; });
      listed += g.paths.length - many.length;
      merged += distinctSources(many);
    });
    if (!merged) return String(listed);
    return listed + ", and " + merged + " source" + (merged > 1 ? "s" : "") +
           " on many paths";
  }

  var TRUST = ["person_confirmed", "metadata_query", "log_confirmed", "columns_export", "metadata_macro", "parsed_sql"];

  function primaryEvidence(list) {
    for (var i = 0; i < TRUST.length; i++) {
      if ((list || []).indexOf(TRUST[i]) >= 0) return TRUST[i];
    }
    return null;
  }

  /* The drawer's column picker: a dataset's columns in card order. */
  function fieldRows(data, ds, query) {
    var q = String(query || "").toLowerCase();
    var f = (data.columns || {})[ds] || {};
    var o = orderCols(data, ds, Object.keys(f));
    return o.known.concat(o.unknown).filter(function (c) {
      return c.toLowerCase().indexOf(q) >= 0;
    }).map(function (c) {
      return { ds: ds, col: c, ordinal: o.ordinal(c),
               evidence: primaryEvidence(f[c].evidence),
               flags: f[c].flags.map(function (id) { return data.flags[id]; }),
               traced: f[c].inputs.length > 0 };
    });
  }

  /* ---------- the trail back from a column ---------- */

  /* A Gap as the reader sees it; `place` is the code or log line where it
     is known, else the job's step. */
  function gapView(data, id) {
    var g = data.gaps[id];
    var place = g.location
      ? locationText({ location: g.location }, { start: 0 })
      : short(g.job) + ", step " + g.step;
    return { id: id, job: g.job, step: g.step, table: g.table,
             column: g.column, reason: g.reason, context: g.context,
             macro: g.macro, place: place, sourceTables: g.source_tables,
             endUnknown: g.end_unknown };
  }

  /* What is behind one column, one job back: its inputs, the Gaps on it
     (its table's when it has neither), and whether it ends here. The same
     rules as sas_lineage/trace.py. */
  function behind(data, key) {
    var f = ((data.columns || {})[key.ds] || {})[key.col] || {};
    var inputs = f.inputs || [];
    var gaps = f.gaps || [];
    if (!gaps.length && !inputs.length) {
      gaps = (indexOf(data).nodes[key.ds] || {}).gap_ids || [];
    }
    var onlySelf = inputs.every(function (i) {
      return i.ds === key.ds && i.field === key.col;
    });
    var generated = !!f.generated;
    return { inputs: inputs, gaps: gaps, generated: generated,
             confirmed: !!f.confirmed_by_person, family: !!f.family,
             source: !generated && !gaps.length && onlySelf };
  }

  /* What the drawer says of a column whose source is not all shown. */
  function columnNotes(data, key) {
    var b = behind(data, key);
    var notes = b.gaps.map(function (id) {
      var g = data.gaps[id];
      return "Gap: " + String(g.reason).split("_").join(" ") +
             (g.context ? ", " + g.context : "");
    });
    if (b.family) notes.push("Column family: other names are not known");
    if (!notes.length && !b.inputs.length && b.generated) {
      notes.push("No source column: the job makes the value");
    }
    return notes;
  }

  /* The one walk, nearest first. A node is a column {ds, col} or a table
     {ds}; `next` adds what lies one hop on. */
  function walk(starts, next) {
    var seen = new KeySet(), queue = [];
    function add(node, d) {
      if (seen.add(node.ds, node.col || "", d)) queue.push(node);
    }
    starts.forEach(function (s) { add(s.node, s.distance); });
    for (var n = 0; n < queue.length; n++) {
      var node = queue[n];
      next(node, seen.m.get(node.ds).get(node.col || ""), add);
    }
    return { seen: seen, nodes: queue };
  }

  /* The two directions of the walk: what lies one hop on from a column
     (`column`) and from a table (`table`). */
  var UP = {
    column: function (data, key) {
      var b = behind(data, key);
      b.links = b.inputs.map(function (inp) {
        var from = { ds: inp.ds, col: inp.field };
        return { from: from, to: key, job: inp.job, next: from };
      });
      return b;
    },
    table: function (data, ds) {
      var ix = indexOf(data), tables = [], unknown = false;
      (ix.pred.get(ds) || []).forEach(function (job) {
        (ix.pred.get(job) || []).forEach(function (d) {
          if (d !== ds) tables.push(d);
        });
      });
      Object.keys(data.gaps || {}).forEach(function (id) {
        var g = data.gaps[id];
        if (g.table !== short(ds) || g.reason === "no_statement") return;
        tables = tables.concat(g.source_tables);
        if (g.end_unknown) unknown = true;
      });
      return { tables: tables, unknown: unknown };
    },
  };

  var DOWN = {
    column: function (data, key) {
      var fields = indexOf(data).downCols.get(key.ds);
      var next = (fields && fields.get(key.col)) || [];
      return { links: next.map(function (n) {
        return { from: key, to: n.to, job: n.input.job, next: n.to };
      }) };
    },
    table: function (data, ds) {
      var ix = indexOf(data), tables = [];
      (ix.succ.get(ds) || []).forEach(function (job) {
        (ix.succ.get(job) || []).forEach(function (d) {
          if (d !== ds) tables.push(d);
        });
      });
      return { tables: tables, gaps: gapReaders(data).get(ds) || [] };
    },
  };

  /* UP's Gaps turned round: by source table, the Gaps that read it, each
     with its table and the columns whose trail passes it. */
  function gapReaders(data) {
    var ix = indexOf(data);
    if (ix.gapReaders) return ix.gapReaders;
    var readers = ix.gapReaders = new Map(), byId = {};
    Object.keys(data.gaps || {}).forEach(function (id) {
      var g = data.gaps[id];
      if (g.reason === "no_statement") return;
      byId[id] = { id: id, table: "ds:" + g.table, columns: [] };
      g.source_tables.forEach(function (ds) { push(readers, ds, byId[id]); });
    });
    ix.cols.forEach(function (c) {
      var key = { ds: c.ds, col: c.col };
      behind(data, key).gaps.forEach(function (id) {
        if (byId[id]) byId[id].columns.push(key);
      });
    });
    return readers;
  }

  /* The columns one way of `key`, with one hop per (from, to, job). */
  function walkColumns(data, way, starts, visit) {
    var ids = {}, hops = [];
    var found = walk(starts, function (k, d, add) {
      var at = d + 1, b = way.column(data, k);
      b.links.forEach(function (link) {
        var id = hopId(link.from, link.to, link.job);
        if (!ids[id]) {
          ids[id] = true;
          hops.push({ id: id, from: link.from, to: link.to, job: link.job,
                      distance: at });
        }
        // A column that feeds itself is no step further on.
        add(link.next, at);
      });
      if (visit) visit(k, b, at);
    });
    return { seen: found.seen, keys: found.nodes, hops: hops };
  }

  function furthest(seen) {
    var far = 0;
    seen.m.forEach(function (cols) {
      cols.forEach(function (d) { far = Math.max(far, d); });
    });
    return far;
  }

  /* Past a Gap only the tables are known: walk the job graph back from
     them to the tables nothing writes. */
  function tablesBehind(data, starts) {
    var out = [], unknown = false;
    var found = walk(starts, function (node, d, add) {
      var b = UP.table(data, node.ds);
      if (b.unknown) unknown = true;
      b.tables.forEach(function (ds) { add({ ds: ds }, d + 1); });
      if (!b.tables.length) out.push(node.ds);
    });
    return { tables: out, unknown: unknown, steps: furthest(found.seen),
             passed: found.nodes.map(function (node) { return node.ds; }) };
  }

  /* The whole trail of a column: its ultimate sources (`sources`, and
     `tables` where a Gap leaves only the table), the columns made from
     nothing, one hop per (from, to, job), the Gaps, `steps` to the furthest
     end, and whether an end is unknown. */
  function trail(data, key) {
    var out = { column: key, sources: [], tables: [], generated: [],
                confirmed: [], hops: [], gaps: [], steps: 0, endUnknown: false };
    var gaps = {}, starts = [];
    var found = walkColumns(data, UP, [{ node: key, distance: 0 }],
                            function (k, b, at) {
      b.gaps.forEach(function (id) {
        var g = data.gaps[id];
        if (g.reason !== "no_statement") {
          g.source_tables.forEach(function (ds) {
            starts.push({ node: { ds: ds }, distance: at });
          });
          if (g.end_unknown || !g.source_tables.length) out.endUnknown = true;
        }
        if (gaps[id]) return;
        gaps[id] = true;
        var view = gapView(data, id);
        view.at = k;
        view.distance = at;
        out.gaps.push(view);
      });
      if (b.generated) out.generated.push(k);
      if (b.confirmed) out.confirmed.push(k);
      if (b.source) out.sources.push(k);
    });
    out.hops = found.hops;
    var past = tablesBehind(data, starts);
    out.tables = past.tables;
    out.passed = past.passed;
    out.steps = Math.max(furthest(found.seen), past.steps);
    out.endUnknown = out.endUnknown || past.unknown ||
      !(out.sources.length || out.tables.length || out.generated.length);
    return out;
  }

  /* What a change to a column reaches: the trail walk turned round. A column
     is reached for sure by column links. It `may` be reached when its trail
     passes a Gap, past which only tables are known. */
  function impact(data, key) {
    var sure = walkColumns(data, DOWN, [{ node: key, distance: 0 }]);
    var past = walk([{ node: { ds: key.ds }, distance: 0 }],
                    function (node, d, add) {
      var at = d + 1;
      if (node.col) {
        DOWN.column(data, node).links.forEach(function (l) { add(l.next, at); });
        return;
      }
      var b = DOWN.table(data, node.ds);
      b.tables.forEach(function (ds) { add({ ds: ds }, at); });
      b.gaps.forEach(function (gap) {
        add({ ds: gap.table }, at);
        gap.columns.forEach(function (column) { add(column, at); });
      });
    });
    var columns = [], affected = {};
    affected[colName(key)] = { distance: 0, may: false };
    function list(nodes, seen, may) {
      nodes.forEach(function (node) {
        if (!node.col || sameKey(node, key)) return;
        if (may && sure.seen.has(node)) return;
        var c = { key: node, may: may, jobs: [], flags: [],
                  distance: seen.m.get(node.ds).get(node.col) };
        affected[colName(node)] = c;
        columns.push(c);
      });
    }
    list(sure.keys, sure.seen, false);
    list(past.nodes, past.seen, true);

    var jobs = {}, tables = {}, feedsItself = past.seen.has(key);
    function reach(found, id, distance, may) {
      var item = found[id];
      if (!item) item = found[id] = { distance: distance, may: may, flags: [] };
      else if (may === item.may) item.distance = Math.min(item.distance, distance);
      else if (!may) { item.may = false; item.distance = distance; }
      return item;
    }
    function once(out, values) {
      values.forEach(function (v) { if (out.indexOf(v) < 0) out.push(v); });
      out.sort();
    }

    // The hops into each column from the column picked or from one reached.
    columns.forEach(function (c) {
      reach(tables, c.key.ds, c.distance, c.may);
      behind(data, c.key).inputs.forEach(function (inp) {
        var from = { ds: inp.ds, col: inp.field }, read = affected[colName(from)];
        if (!read) return;
        var flags = hopFlags(data, { from: from, to: c.key, job: inp.job })
          .map(function (f) { return f.flag.reason; });
        once(c.jobs, [inp.job]);
        once(c.flags, flags);
        // A job is as far as what it reads, not as what it writes.
        once(reach(jobs, inp.job, read.distance + 1, read.may).flags, flags);
      });
    });
    sure.hops.forEach(function (h) {
      if (sameKey(h.to, key)) feedsItself = true;
    });

    // The Gaps the walk passed.
    var gaps = [];
    past.nodes.forEach(function (node) {
      if (node.col) return;
      var at = past.seen.m.get(node.ds).get("") + 1;
      DOWN.table(data, node.ds).gaps.forEach(function (gap) {
        if (gaps.some(function (g) { return g.id === gap.id; })) return;
        var view = gapView(data, gap.id);
        gaps.push(view);
        reach(jobs, view.job, at, true);
        columns.forEach(function (c) {
          if (gap.columns.some(function (k) { return sameKey(k, c.key); })) {
            once(c.jobs, [view.job]);
          }
        });
        if (!isWork(short(gap.table))) reach(tables, gap.table, at, true);
      });
    });

    // Where no column of a table is known, the job graph is all there is.
    var ix = indexOf(data);
    var starts = [{ node: { ds: key.ds }, distance: 0 }];
    Object.keys(tables).forEach(function (ds) {
      starts.push({ node: { ds: ds }, distance: tables[ds].distance });
    });
    walk(starts, function (node, d, add) {
      (ix.succ.get(node.ds) || []).forEach(function (job) {
        (ix.succ.get(job) || []).forEach(function (ds) {
          if (ds === node.ds || Object.keys((data.columns || {})[ds] || {}).length) return;
          reach(jobs, job, d + 1, true);
          reach(tables, ds, d + 1, true);
          add({ ds: ds }, d + 1);
        });
      });
    });

    // A job that reads a table reached, with no known use of the column.
    var known = Object.assign({}, jobs), read = Object.assign({}, tables);
    if (!read[key.ds]) read[key.ds] = { distance: 0 };
    Object.keys(read).forEach(function (ds) {
      (ix.succ.get(ds) || []).forEach(function (job) {
        if (known[job]) return;
        var item = reach(jobs, job, read[ds].distance + 1, true);
        once(item.reads = item.reads || [], [ds]);
      });
    });

    function items(found, name) {
      return Object.keys(found).map(function (id) {
        var item = found[id];
        item[name] = id;
        return item;
      }).sort(function (a, b) {
        return a.distance - b.distance || cmp(a[name], b[name]);
      });
    }
    var flows = {};
    Object.keys(data.flows || {}).forEach(function (name) {
      jobsOfFlow(data, ix, name).forEach(function (job) {
        if (!jobs[job]) return;
        var flow = reach(flows, name, jobs[job].distance, jobs[job].may);
        once(flow.jobs = flow.jobs || [], [job]);
      });
    });
    columns.sort(function (a, b) {
      return a.distance - b.distance || cmp(colName(a.key), colName(b.key));
    });
    var unknown = Object.keys(data.gaps || {}).filter(function (id) {
      var g = data.gaps[id];
      return g.reason !== "no_statement" &&
             (g.end_unknown || !g.source_tables.length);
    }).length;
    return { column: key, columns: columns, tables: items(tables, "ds"),
             jobs: items(jobs, "job"), flows: items(flows, "name"),
             gaps: gaps, unknownReads: unknown, feedsItself: feedsItself };
  }

  function plural(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }

  /* The impact as the reader gets it, on the page and as copied text. */
  function impactReport(data, key) {
    var found = impact(data, key), far = 0, totals = [], sections = [];
    function words(reason) { return String(reason).split("_").join(" "); }
    function section(title, word, list, name, extra) {
      if (!list.length) return;
      totals.push(plural(list.length, word));
      var rows = list.map(function (item) {
        far = Math.max(far, item.distance);
        var detail = [plural(item.distance, "hop")];
        if (item.may) detail.push("may be reached");
        if (item.reads) {
          detail.push("reads " + item.reads.map(short).join(", ") +
                      ", use of the column not known");
        }
        var jobs = extra && item.jobs;
        if (jobs && jobs.length) {
          detail.push((jobs.length === 1 ? "job " : "jobs ") +
                      jobs.map(short).join(", "));
        }
        if (item.flags && item.flags.length) {
          detail.push("flagged: " + item.flags.map(words).join(", "));
        }
        return { name: name(item), detail: detail.join(", "), may: item.may,
                 direct: item.distance === 1, key: item.key || null,
                 flagged: !!(item.flags && item.flags.length) };
      });
      var groups = [["Direct", true], ["Indirect", false]].map(function (g) {
        return { title: g[0],
                 rows: rows.filter(function (r) { return r.direct === g[1]; }) };
      }).filter(function (g) { return g.rows.length; });
      var direct = rows.filter(function (r) { return r.direct; }).length;
      sections.push({ title: title + ": " + list.length + " (" + direct +
                      " direct, " + (list.length - direct) + " indirect)",
                      groups: groups });
    }
    section("Columns", "column", found.columns,
            function (c) { return colName(c.key); }, true);
    section("Tables", "table", found.tables,
            function (t) { return short(t.ds); }, false);
    section("Jobs", "job", found.jobs,
            function (j) { return short(j.job); }, false);
    section("Flows", "flow", found.flows,
            function (f) { return f.name; }, true);
    var notes = [];
    if (found.feedsItself) notes.push("This column also feeds itself.");
    if (found.unknownReads) {
      notes.push(plural(found.unknownReads, "Gap") + " in this lineage may " +
                 "read tables that are not known, so more may be reached.");
    }
    return {
      column: key,
      title: "What a change to " + colName(key) + " reaches",
      summary: totals.length
        ? totals.join(", ") + ". Furthest: " + plural(far, "hop") + "."
        : "Nothing is known to be made from this column.",
      notes: notes,
      sections: sections,
      gaps: found.gaps.map(function (g) {
        return words(g.reason) + ", " + g.place +
               (g.context ? ": " + g.context : "");
      }),
    };
  }

  /* Names come from the estate: a line break in one must not make a line. */
  function oneLine(s) { return String(s).replace(/[\u0000-\u001f\u2028\u2029]+/g, " "); }

  function impactText(report) {
    var lines = [report.title, report.summary].concat(report.notes);
    report.sections.forEach(function (s) {
      lines.push("", s.title);
      s.groups.forEach(function (g) {
        lines.push(g.title);
        g.rows.forEach(function (r) { lines.push("- " + r.name + ": " + r.detail); });
      });
    });
    if (report.gaps.length) {
      lines.push("", "Gaps passed: " + report.gaps.length);
      report.gaps.forEach(function (g) { lines.push("- " + g); });
    }
    return lines.map(oneLine).join("\n") + "\n";
  }

  /* One Statement-bearing step of a path into `from`'s hop. */
  function trailStep(data, part, hop, first) {
    var stmt = part.statementId ? data.statements[part.statementId] : null;
    var hit = stmt ? locate(stmt, part.logic) : null;
    // Past the first step the input is a temporary table the data does not
    // name, so an alias that cannot be resolved keeps its own table.
    var input = first ? hop.from.ds : "ds:WORK.";
    return {
      step: part.step, logic: part.logic, copy: part.copy, statement: stmt,
      confirmed: part.confirmed,
      noStatement: stmt ? null : gapText(part.noStatementReason),
      hit: hit, place: stmt ? locationText(stmt, hit) : null,
      expression: stmt
        ? resolveExpression(data, stmt, part.logic, input) : null,
      aliases: stmt ? aliasLines(data, stmt) : [],
    };
  }

  /* What SAS stores of a column, as written (`NUM 8 DATE9.`), and where the
     length and format come from. Both are empty when nothing is stated. */
  function stored(data, key) {
    var f = (data.columns[key.ds] || {})[key.col] || {};
    var from = {}, order = [];
    ["length", "format"].forEach(function (fact) {
      var source = f[fact + "_evidence"];
      if (!source) return;
      if (!from[source]) order.push(source);
      pushObj(from, source, fact);
    });
    return {
      text: [f.type, f.length, f.format].filter(Boolean).join(" "),
      evidence: order.map(function (source) {
        return from[source].join(" and ") + " from " + source.split("_").join(" ");
      }).join(", "),
    };
  }

  /* Everything one step back from a column shows: a hop per source column
     and job, each with its paths of steps (source side first). */
  function stepBack(data, key) {
    var b = behind(data, key), hops = [], byId = {};
    b.inputs.forEach(function (inp) {
      var from = { ds: inp.ds, col: inp.field };
      var id = hopId(from, key, inp.job);
      var hop = byId[id];
      if (!hop) {
        hop = byId[id] = { id: id, from: from, to: key, job: inp.job,
                           kind: "copy", merged: false, paths: [] };
        hop.flags = hopFlags(data, hop);
        hops.push(hop);
      }
      var cls = classifyInput(data, from, key, inp);
      if (cls.kind === "logic") hop.kind = "logic";
      if (cls.merged) hop.merged = true;
      hop.paths.push(cls.steps.map(function (part, i) {
        return trailStep(data, part, hop, i === 0);
      }));
    });
    return {
      column: key, hops: hops, source: b.source, generated: b.generated, family: b.family,
      confirmed: b.confirmed,
      gaps: b.gaps.map(function (id) { return gapView(data, id); }),
    };
  }

  /* ---------- table view ---------- */

  var CSV_COLS = ["from", "to", "job", "kind", "step", "statement", "reason"];

  function linkRows(data, g) {
    var rows = g.hops.map(function (h) {
      var stmt = h.statementId ? data.statements[h.statementId] : null;
      return {
        from: colName(h.from), to: colName(h.to), job: short(h.job),
        kind: h.kind, step: h.headline ? h.headline.step : "",
        statement: stmt ? locationText(stmt, null) : "",
        reason: h.gap ? h.gap.text : "",
      };
    });
    /* a column with no source column has no hop, and still a row */
    g.boxes.forEach(function (box) {
      box.rows.forEach(function (r) {
        if (r.sources.length) return;
        rows.push({
          from: r.logic, to: colName(r.to), job: short(box.job),
          kind: r.kind, step: "", statement: "",
          reason: r.gap ? r.gap.text : "",
        });
      });
    });
    g.tableLinks.forEach(function (p) {
      p.jobs.forEach(function (j) {
        rows.push({ from: short(p.from), to: short(p.to), job: short(j),
                    kind: "table", step: "", statement: "", reason: "" });
      });
    });
    return rows;
  }

  function csvField(value) {
    var s = String(value);
    return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  function toCsv(rows, cols) {
    cols = cols || CSV_COLS;
    var lines = [cols.join(",")].concat(rows.map(function (r) {
      return cols.map(function (c) { return csvField(r[c]); }).join(",");
    }));
    return lines.join("\r\n") + "\r\n";
  }

  return {
    MAX_DEPTH: MAX_DEPTH, DEFAULT_DEPTH: DEFAULT_DEPTH, ROW_CAP: ROW_CAP,
    search: search, enterCommit: enterCommit, resolveToken: resolveToken,
    resolveTokens: resolveTokens, parsePaste: parsePaste,
    parseHash: parseHash, formatHash: formatHash, update: update,
    graph: graph, pathOf: pathOf, sameKey: sameKey, colName: colName,
    hopId: hopId, parseHopId: parseHopId, classifyInput: classifyInput,
    isIdentityStep: isIdentityStep, gapText: gapText,
    hopDetail: hopDetail, hopFlags: hopFlags, resolveExpression: resolveExpression,
    aliasLines: aliasLines, locate: locate, locationText: locationText,
    fieldPaths: fieldPaths, pathCount: pathCount, fieldRows: fieldRows, flagCounts: flagCounts,
    primaryEvidence: primaryEvidence, trail: trail, impact: impact,
    impactReport: impactReport, impactText: impactText,
    stepBack: stepBack, stored: stored, linkRows: linkRows, toCsv: toCsv,
    columnNotes: columnNotes,
  };
});
