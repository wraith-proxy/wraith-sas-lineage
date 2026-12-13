/* Pure functions behind the lineage viewer: URL state, neighbourhood
   selection, table rows and CSV. No DOM; tested under node. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.LineageCore = factory();
})(typeof self !== "undefined" ? self : this, function () {
  var MAX_DEPTH = 5;
  var DEFAULT_DEPTH = 2;
  var DIRS = ["up", "both", "down"];

  function parseHash(hash) {
    var params = new URLSearchParams(String(hash || "").replace(/^#/, ""));
    var depth = parseInt(params.get("depth"), 10);
    if (isNaN(depth)) depth = DEFAULT_DEPTH;
    var dir = params.get("dir");
    return {
      focus: params.get("focus") || null,
      depth: Math.max(0, Math.min(MAX_DEPTH, depth)),
      dir: DIRS.indexOf(dir) >= 0 ? dir : "both",
      cols: params.getAll("col"),
    };
  }

  function formatHash(state) {
    var params = new URLSearchParams();
    if (state.focus) params.set("focus", state.focus);
    params.set("depth", String(state.depth));
    params.set("dir", state.dir);
    (state.cols || []).forEach(function (c) { params.append("col", c); });
    return "#" + params.toString();
  }

  function reachOf(data, state) {
    var r = data.reach[state.focus] || { up: [], down: [] };
    return {
      up: state.dir === "down" ? [] : r.up,
      down: state.dir === "up" ? [] : r.down,
    };
  }

  function select(data, state) {
    var reach = reachOf(data, state);
    var byId = {};
    data.nodes.forEach(function (n) { byId[n.id] = n; });
    var nodes = [
      { id: state.focus, kind: byId[state.focus].kind,
        name: byId[state.focus].name, depth: 0, side: "focus" },
    ];
    ["up", "down"].forEach(function (side) {
      reach[side].forEach(function (pair) {
        if (pair[1] <= state.depth) {
          var n = byId[pair[0]];
          nodes.push({ id: n.id, kind: n.kind, name: n.name,
                       depth: pair[1], side: side });
        }
      });
    });
    var visible = {};
    nodes.forEach(function (n) { visible[n.id] = n; });
    var preds = {}, succs = {};
    data.edges.forEach(function (e) {
      (succs[e[0]] = succs[e[0]] || []).push(e[1]);
      (preds[e[1]] = preds[e[1]] || []).push(e[0]);
    });
    var more = {};
    nodes.forEach(function (n) {
      var hidden = [];
      if (n.side !== "down" && state.dir !== "down") {
        hidden = hidden.concat(preds[n.id] || []);
      }
      if (n.side !== "up" && state.dir !== "up") {
        hidden = hidden.concat(succs[n.id] || []);
      }
      var count = hidden.filter(function (id) { return !visible[id]; }).length;
      if (count) more[n.id] = count;
    });
    return {
      nodes: nodes,
      edges: data.edges.filter(function (e) {
        return visible[e[0]] && visible[e[1]];
      }),
      shown: nodes.length,
      total: 1 + reach.up.length + reach.down.length,
      more: more,
    };
  }

  function rows(data, state) {
    var view = select(data, state);
    var order = { up: 0, down: 1 };
    return view.nodes
      .filter(function (n) { return n.side !== "focus"; })
      .sort(function (a, b) {
        return order[a.side] - order[b.side] || a.depth - b.depth ||
          (a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
      })
      .map(function (n) {
        return {
          direction: n.side === "up" ? "upstream" : "downstream",
          depth: n.depth,
          kind: n.kind,
          name: n.name,
        };
      });
  }

  function csvField(value) {
    var s = String(value);
    return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }

  function toCsv(list) {
    var cols = ["direction", "depth", "kind", "name"];
    var lines = [cols.join(",")].concat(list.map(function (r) {
      return cols.map(function (c) { return csvField(r[c]); }).join(",");
    }));
    return lines.join("\r\n") + "\r\n";
  }

  /* A selected field is the string "<dataset node id>|<FIELD>". */
  function colKey(dsId, field) { return dsId + "|" + field; }

  function splitKey(key) {
    var i = key.lastIndexOf("|");
    return { ds: key.slice(0, i), field: key.slice(i + 1) };
  }

  /* A dataset a hop touches need not be a graph node: fall back to its id. */
  function nameOf(data, id) {
    var found = data.nodes.filter(function (n) { return n.id === id; })[0];
    return found ? found.name : id.replace(/^[a-z]+:/, "");
  }

  /* Drop selected fields whose dataset is not a node of this graph. */
  function knownCols(data, cols) {
    var ids = {};
    data.nodes.forEach(function (n) { ids[n.id] = true; });
    return cols.filter(function (key) {
      return key.indexOf("|") >= 0 && ids[splitKey(key).ds];
    });
  }

  var TRUST = ["metadata_query", "log_confirmed", "metadata_macro",
               "parsed_sql"];

  function primaryEvidence(list) {
    for (var i = 0; i < TRUST.length; i++) {
      if ((list || []).indexOf(TRUST[i]) >= 0) return TRUST[i];
    }
    return null;
  }

  function fieldOf(data, dsId, field) {
    return ((data.columns || {})[dsId] || {})[field] || null;
  }

  function flagsOf(data, ids) {
    return (ids || []).map(function (id) { return data.flags[id]; });
  }

  /* Every column edge feeding a field, back to the sources, in walk order. */
  function trace(data, key) {
    var hops = [], seen = {}, queue = [splitKey(key)];
    while (queue.length) {
      var to = queue.shift();
      var f = fieldOf(data, to.ds, to.field);
      if (!f || seen[colKey(to.ds, to.field)]) continue;
      seen[colKey(to.ds, to.field)] = true;
      f.inputs.forEach(function (inp) {
        hops.push({
          from: { ds: inp.ds, field: inp.field },
          to: to,
          job: inp.job,
          path: inp.path,
          subtype: inp.subtype,
          evidence: f.evidence,
          flags: flagsOf(data, f.flags),
        });
        queue.push({ ds: inp.ds, field: inp.field });
      });
    }
    return hops;
  }

  function fieldRows(data, dsId, query) {
    var q = String(query || "").toLowerCase();
    var cols = (data.columns || {})[dsId] || {};
    return Object.keys(cols).sort().filter(function (name) {
      return name.toLowerCase().indexOf(q) >= 0;
    }).map(function (name) {
      return { name: name, key: colKey(dsId, name),
               evidence: primaryEvidence(cols[name].evidence),
               flags: flagsOf(data, cols[name].flags),
               traced: cols[name].inputs.length > 0 };
    });
  }

  /* Graph edges ("a|b") carrying the selected fields, with evidence kind. */
  function pathEdges(hops) {
    var out = {};
    hops.forEach(function (h) {
      var ev = primaryEvidence(h.evidence);
      [[h.from.ds, h.job], [h.job, h.to.ds]].forEach(function (e) {
        var k = e[0] + "|" + e[1];
        if (!out[k] || TRUST.indexOf(ev) < TRUST.indexOf(out[k])) out[k] = ev;
      });
    });
    return out;
  }

  /* Flag count per severity on a node, including its fields' flags. */
  function flagCounts(data, nodeId) {
    var node = data.nodes.filter(function (n) { return n.id === nodeId; })[0];
    var ids = {};
    ((node && node.flag_ids) || []).forEach(function (id) { ids[id] = 1; });
    var cols = (data.columns || {})[nodeId] || {};
    Object.keys(cols).forEach(function (name) {
      cols[name].flags.forEach(function (id) { ids[id] = 1; });
    });
    var counts = { info: 0, warning: 0, error: 0 };
    Object.keys(ids).forEach(function (id) { counts[data.flags[id].severity]++; });
    return counts;
  }

  return { colKey: colKey, splitKey: splitKey, trace: trace,
           nameOf: nameOf, knownCols: knownCols,
           fieldRows: fieldRows, pathEdges: pathEdges,
           flagCounts: flagCounts, primaryEvidence: primaryEvidence,
           flagsOf: flagsOf, parseHash: parseHash, formatHash: formatHash, select: select,
           rows: rows, toCsv: toCsv, MAX_DEPTH: MAX_DEPTH };
});
