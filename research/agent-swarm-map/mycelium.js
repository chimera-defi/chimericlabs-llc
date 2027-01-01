/* The fleet as mycelium: a section of the article, mounted by sections.js when it comes near.
   Reads window.REPLAY and window.FLOW; team colours are the replay's.

   Hook for a script (a film, a test), present once the section is mounted (scroll to #mycelium or open
   the address with #mycelium, then wait for window.myceliumView):
     myceliumView.setDate("2026-12-15")   a UTC day, or a day index; stops playing
     myceliumView.play() / .pause()       from the current day; from the last day it starts over
     myceliumView.focusTeam("Benchmarks") that team's threads and names only; null clears
     myceliumView.setFade(1 | 3 | 7)      days for a quiet thread to fade by half
     myceliumView.teams()                 the names focusTeam takes
     myceliumView.state() / .layout()     what is on screen now */
(function (root) {
  'use strict';
  var SPENT = 0.05;
  function decayFactor(dt, halfLife) { return Math.pow(0.5, dt / halfLife); }
  function threadWeight(events, day, halfLife) {
    var w = 0, i;
    for (i = 0; i < events.length; i++) {
      if (events[i][0] <= day) w += events[i][1] * decayFactor(day - events[i][0], halfLife);
    }
    return w;
  }
  // the width of a thread carrying w messages' worth of weight: the area, not the length, follows w
  function thickness(w) { return w > 0 ? Math.min(11, 0.5 + 0.46 * Math.sqrt(w)) : 0; }
  // one record a pair, from its first message on; keepSpent also returns the pairs that have faded out
  function threadsAt(links, day, halfLife, keepSpent) {
    var map = new Map(), i, l, a, b, k, p;
    for (i = 0; i < links.length; i++) {
      l = links[i];
      if (l[0] > day) continue;
      a = Math.min(l[1], l[2]); b = Math.max(l[1], l[2]); k = a + ':' + b;
      p = map.get(k);
      if (!p) { p = { a: a, b: b, first: l[0], events: [] }; map.set(k, p); }
      p.events.push([l[0], l[3]]);
      if (l[0] < p.first) p.first = l[0];
    }
    var out = [];
    map.forEach(function (v) {
      v.w = threadWeight(v.events, day, halfLife);
      if (keepSpent || v.w >= SPENT) out.push(v);
    });
    return out;
  }

  function partialPath(pts, frac) {
    if (!pts || pts.length < 2) return pts || [];
    frac = Math.max(0, Math.min(1, frac));
    if (frac >= 1) return pts;
    var total = 0, i, dx, dy;
    for (i = 1; i < pts.length; i++) {
      dx = pts[i][0] - pts[i - 1][0]; dy = pts[i][1] - pts[i - 1][1];
      total += Math.hypot(dx, dy);
    }
    if (total <= 0) return [pts[0]];
    var need = total * frac, out = [pts[0].slice()], run = 0;
    for (i = 1; i < pts.length; i++) {
      dx = pts[i][0] - pts[i - 1][0]; dy = pts[i][1] - pts[i - 1][1];
      var seg = Math.hypot(dx, dy);
      if (run + seg >= need) {
        var t = seg > 0 ? (need - run) / seg : 0;
        out.push([pts[i - 1][0] + dx * t, pts[i - 1][1] + dy * t]);
        break;
      }
      out.push(pts[i].slice());
      run += seg;
    }
    return out;
  }

  function hashSeed(a, b) {
    var h = ((a + 1) * 73856093) ^ ((b + 1) * 19349663);
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    return (h ^ (h >>> 16)) >>> 0;
  }
  function rand01(seed, k) {
    var x = Math.sin(seed * 0.0001 + k * 12.9898) * 43758.5453;
    return x - Math.floor(x);
  }

  function chaikin(pts) {
    if (!pts || pts.length < 3) return pts ? pts.slice() : [];
    var out = [pts[0]], i;
    for (i = 0; i < pts.length - 1; i++) {
      out.push([pts[i][0] * 0.75 + pts[i + 1][0] * 0.25, pts[i][1] * 0.75 + pts[i + 1][1] * 0.25],
        [pts[i][0] * 0.25 + pts[i + 1][0] * 0.75, pts[i][1] * 0.25 + pts[i + 1][1] * 0.75]);
    }
    out.push(pts[pts.length - 1]);
    return out;
  }

  function arcLength(pts) {
    var total = 0, i;
    for (i = 1; i < pts.length; i++) total += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    return total;
  }

  // the same line as points about `step` apart, both ends kept
  function resample(pts, step) {
    var len = [0], i, idx = 1;
    for (i = 1; i < pts.length; i++) len[i] = len[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    var total = len[pts.length - 1], n = Math.max(2, Math.min(240, Math.ceil(total / step)));
    var out = [pts[0].slice()];
    for (i = 1; i < n; i++) {
      var need = total * i / n;
      while (idx < pts.length - 1 && len[idx] < need) idx++;
      var seg = len[idx] - len[idx - 1], t = seg > 0 ? (need - len[idx - 1]) / seg : 0;
      out.push([pts[idx - 1][0] + (pts[idx][0] - pts[idx - 1][0]) * t, pts[idx - 1][1] + (pts[idx][1] - pts[idx - 1][1]) * t]);
    }
    out.push(pts[pts.length - 1].slice());
    return out;
  }

  function pushOut(q, circles, pad, except, also) {
    for (var i = 0; i < circles.length; i++) {
      if (i === except || i === also) continue;
      var c = circles[i], dx = q[0] - c.x, dy = q[1] - c.y, min = c.r + pad, d2 = dx * dx + dy * dy;
      if (d2 >= min * min) continue;
      var d = Math.sqrt(d2);
      if (d < 1e-3) { dx = 1; dy = 0; d = 1; }
      q[0] = c.x + dx / d * min; q[1] = c.y + dy / d * min;
    }
  }

  // One network for every team pair. Each pair takes the cheapest way over a jittered mesh of the
  // gaps between the clouds, where a stretch already in use costs less than half, so pairs heading
  // the same way share a trunk. The union is then relaxed into smooth curves and cut at its forks.
  // circles: {x, y, r} a team; pairs: {a, b, m} circle indices and messages; o: {w, h, step}.
  // Returns {chains: [{pts, pairs, ends, hubs}], routes: [a list of [chain, reversed] a pair]}.
  function buildNet(circles, pairs, o) {
    var step = o.step, rows = step * 0.87;
    var X = [], Y = [], own = [], mult = [], adj = [], edges = [];
    function node(x, y, owner, cost) { X.push(x); Y.push(y); own.push(owner); mult.push(cost); adj.push([]); return X.length - 1; }
    function link(u, v) {
      var e = { u: u, v: v, len: Math.hypot(X[u] - X[v], Y[u] - Y[v]), flow: 0, pairs: [] };
      adj[u].push([v, edges.length]); adj[v].push([u, edges.length]); edges.push(e);
    }
    // dear inside a cloud (only when there is no other way), dearer near its edge than in mid-gap
    function costAt(x, y) {
      var clear = Infinity, i;
      for (i = 0; i < circles.length; i++) clear = Math.min(clear, Math.hypot(x - circles[i].x, y - circles[i].y) - circles[i].r);
      if (clear < 0) return 30;
      return 1 + 1.3 * Math.max(0, 1 - clear / (step * 1.3));
    }
    var nx = Math.ceil(o.w / step) + 1, ny = Math.ceil(o.h / rows) + 1, ix, iy;
    for (iy = 0; iy < ny; iy++) {
      for (ix = 0; ix < nx; ix++) {
        var k = iy * nx + ix;
        var x = ix * step + (iy & 1 ? step / 2 : 0) + (rand01(k + 11, 1) - 0.5) * step * 0.3;
        var y = iy * rows + (rand01(k + 11, 2) - 0.5) * step * 0.3;
        x = Math.max(3, Math.min(o.w - 3, x)); y = Math.max(3, Math.min(o.h - 3, y));
        node(x, y, -1, costAt(x, y));
        if (ix) link(k - 1, k);
        if (iy) {
          var up = k - nx, other = iy & 1 ? up + 1 : up - 1;
          link(up, k);
          if (iy & 1 ? ix < nx - 1 : ix > 0) link(other, k);
        }
      }
    }
    // a disc is left by a few ports only, so its threads start as a few thick ones
    var hub = circles.map(function () { return -1; });
    function hubOf(ci) {
      if (hub[ci] >= 0) return hub[ci];
      var c = circles[ci], h = hub[ci] = node(c.x, c.y, ci, 1), p, s;
      // ports look toward the teams it talks to most, so a thread sets off the way it is going
      var angles = [];
      function port(ang, apart) {
        if (angles.every(function (a) { return Math.cos(a - ang) < Math.cos(apart); })) angles.push(ang);
      }
      order.forEach(function (i) {
        var other = pairs[i].a === ci ? pairs[i].b : pairs[i].b === ci ? pairs[i].a : -1;
        if (other >= 0 && angles.length < 7) port(Math.atan2(circles[other].y - c.y, circles[other].x - c.x), 0.7);
      });
      for (p = 0; p < 6; p++) port(p * Math.PI / 3 + ci * 1.7, 0.65);
      for (p = 0; p < angles.length; p++) {
        var ang = angles[p], reach = c.r + 3;
        var px = c.x + Math.cos(ang) * reach, py = c.y + Math.sin(ang) * reach;
        if (px < 3 || py < 3 || px > o.w - 3 || py > o.h - 3) continue;
        var parts = Math.max(1, Math.round(reach / step)), prev = h;
        for (s = 1; s <= parts; s++) {
          var q = node(c.x + (px - c.x) * s / parts, c.y + (py - c.y) * s / parts, s < parts ? ci : -1, 1);
          link(prev, q); prev = q;
        }
        mult[prev] = costAt(px, py);
        var row = Math.round(py / rows), col = Math.round(px / step), dy, dx;
        for (dy = -2; dy <= 2; dy++) {
          for (dx = -2; dx <= 2; dx++) {
            var gx = col + dx, gy = row + dy;
            if (gx < 0 || gy < 0 || gx >= nx || gy >= ny) continue;
            var m = gy * nx + gx;
            if (Math.hypot(X[m] - px, Y[m] - py) <= step * 1.3) link(prev, m);
          }
        }
      }
      return h;
    }

    var order = pairs.map(function (_p, i) { return i; }).sort(function (a, b) { return (pairs[b].m - pairs[a].m) || (a - b); });
    order.forEach(function (i) { hubOf(pairs[i].a); hubOf(pairs[i].b); });
    var isHub = new Uint8Array(X.length);
    hub.forEach(function (h) { if (h >= 0) isHub[h] = 1; });
    var best = new Float64Array(X.length), from = new Int32Array(X.length), via = new Int32Array(X.length);
    var heapF = [], heapN = [];
    function push(f, n) {
      var i = heapF.length, up;
      while (i && heapF[up = (i - 1) >> 1] > f) { heapF[i] = heapF[up]; heapN[i] = heapN[up]; i = up; }
      heapF[i] = f; heapN[i] = n;
    }
    function pop() {
      var top = heapN[0], f = heapF.pop(), n = heapN.pop(), len = heapF.length, i = 0, c;
      if (len) {
        while ((c = 2 * i + 1) < len) {
          if (c + 1 < len && heapF[c + 1] < heapF[c]) c++;
          if (heapF[c] >= f) break;
          heapF[i] = heapF[c]; heapN[i] = heapN[c]; i = c;
        }
        heapF[i] = f; heapN[i] = n;
      }
      return top;
    }
    var DISCOUNT = o.discount || 0.36;          // nearer 1, fewer detours to join a trunk
    var paths = pairs.map(function () { return null; });
    order.forEach(function (i) {
      var s = hub[pairs[i].a], t = hub[pairs[i].b], u, j;
      if (s === t) return;
      best.fill(Infinity); heapF.length = 0; heapN.length = 0;
      best[s] = 0; push(0, s);
      var done = new Uint8Array(X.length);
      while (heapN.length) {
        u = pop();
        if (done[u]) continue;
        done[u] = 1;
        if (u === t) break;
        if (isHub[u] && u !== s) continue;                       // nothing passes through a third disc
        for (j = 0; j < adj[u].length; j++) {
          var v = adj[u][j][0], e = edges[adj[u][j][1]];
          var d = best[u] + e.len * (mult[u] + mult[v]) / 2 * (e.flow ? DISCOUNT : 1);
          if (d < best[v]) {
            best[v] = d; from[v] = u; via[v] = adj[u][j][1];
            push(d + Math.hypot(X[v] - X[t], Y[v] - Y[t]) * DISCOUNT, v);
          }
        }
      }
      if (!done[t]) return;
      var path = [t];
      for (u = t; u !== s; u = from[u]) { edges[via[u]].flow += pairs[i].m || 1; edges[via[u]].pairs.push(i); path.push(from[u]); }
      paths[i] = path.reverse();
    });

    // relax the union into curves: a fork moves toward its heaviest branches, clouds stay clear
    var near = new Map();
    edges.forEach(function (e) {
      if (!e.flow) return;
      var w = Math.sqrt(e.flow);
      if (!near.has(e.u)) near.set(e.u, []);
      if (!near.has(e.v)) near.set(e.v, []);
      near.get(e.u).push([e.v, w, e]); near.get(e.v).push([e.u, w, e]);
    });
    for (var it = 0; it < 60; it++) {
      near.forEach(function (list, u) {
        if (isHub[u]) return;
        var sx = 0, sy = 0, sw = 0, j;
        for (j = 0; j < list.length; j++) { sx += X[list[j][0]] * list[j][1]; sy += Y[list[j][0]] * list[j][1]; sw += list[j][1]; }
        var q = [(X[u] + sx / sw) / 2, (Y[u] + sy / sw) / 2];
        pushOut(q, circles, 3, own[u], -1);
        X[u] = q[0]; Y[u] = q[1];
      });
    }

    var chains = [], chainOf = new Map();
    function walk(start, first) {
      var nodes = [start], step2 = first;
      for (;;) {
        var v = step2[0];
        chainOf.set(step2[2], chains.length);
        nodes.push(v);
        var list = near.get(v);
        if (isHub[v] || list.length !== 2) break;
        step2 = list[0][2] === step2[2] ? list[1] : list[0];
        if (chainOf.has(step2[2])) break;
      }
      var a = nodes[0], b = nodes[nodes.length - 1], inner = nodes.length > 2;
      var ha = isHub[a] ? own[a] : -1, hb = isHub[b] ? own[b] : -1;
      chains.push({ pts: resample(chaikin(chaikin(nodes.map(function (n) { return [X[n], Y[n]]; }))), 4),
        pairs: first[2].pairs, flow: first[2].flow, ends: [a, b], hubs: [ha, hb],
        // the clouds this stretch may be inside: those of the discs it starts or ends at
        within: [ha >= 0 ? ha : inner ? own[nodes[1]] : -1, hb >= 0 ? hb : inner ? own[nodes[nodes.length - 2]] : -1] });
    }
    near.forEach(function (list, u) {
      if (!isHub[u] && list.length === 2) return;
      list.forEach(function (next) { if (!chainOf.has(next[2])) walk(u, next); });
    });
    near.forEach(function (list, u) { list.forEach(function (next) { if (!chainOf.has(next[2])) walk(u, next); }); });

    mergeForks(chains, X, Y, step);
    curve(chains, circles, pairs);

    var routes = paths.map(function (path) {
      if (!path) return null;
      var out = [], i, last = -1;
      for (i = 1; i < path.length; i++) {
        var e = near.get(path[i - 1]).filter(function (n) { return n[0] === path[i]; })[0][2];
        var c = chainOf.get(e);
        if (c === last) continue;
        out.push([c, chains[c].ends[0] !== path[i - 1]]);
        last = c;
      }
      return out;
    });
    return { chains: chains, routes: routes };
  }

  // Two forks a few pixels apart are one fork: without this the stretch between them draws as a kink.
  function mergeForks(chains, X, Y, step) {
    var group = new Map();
    function members(n) { if (!group.has(n)) group.set(n, [n]); return group.get(n); }
    chains.map(function (c) { return { c: c, len: arcLength(c.pts) }; })
      .filter(function (s) { return s.c.hubs[0] < 0 && s.c.hubs[1] < 0 && s.len < step * 3; })
      .sort(function (a, b) { return a.len - b.len; })
      .forEach(function (s) {
        var one = members(s.c.ends[0]), two = members(s.c.ends[1]);
        if (one === two) return;
        var all = one.concat(two);
        if (all.some(function (i) { return all.some(function (j) { return Math.hypot(X[i] - X[j], Y[i] - Y[j]) > step * 3.6; }); })) return;
        all.forEach(function (n) { group.set(n, all); });
      });
    var spot = new Map();
    group.forEach(function (all, n) {
      var x = 0, y = 0;
      all.forEach(function (i) { x += X[i]; y += Y[i]; });
      spot.set(n, { id: all[0], x: x / all.length, y: y / all.length });
    });
    chains.forEach(function (c) {
      var a = spot.get(c.ends[0]), b = spot.get(c.ends[1]), n = c.pts.length;
      if (!a && !b) return;
      var p = c.pts[0], q = c.pts[n - 1];
      var da = a ? [a.x - p[0], a.y - p[1]] : [0, 0], db = b ? [b.x - q[0], b.y - q[1]] : [0, 0];
      c.ends = [a ? a.id : c.ends[0], b ? b.id : c.ends[1]];
      if (c.ends[0] === c.ends[1] && arcLength(c.pts) < step * 4) { c.pts = [[a.x, a.y], [a.x, a.y]]; return; }
      c.pts = c.pts.map(function (r, i) {
        var t = i / (n - 1);
        return [r[0] + da[0] * (1 - t) + db[0] * t, r[1] + da[1] * (1 - t) + db[1] * t];
      });
    });
  }

  // the point of a chain `far` along from one end, and the way it is heading there
  function alongFrom(pts, end, far) {
    var n = pts.length, run = 0, i = 1, p, q;
    for (;;) {
      p = pts[end ? n - 1 - i : i]; q = pts[end ? n - i : i - 1];
      run += Math.hypot(p[0] - q[0], p[1] - q[1]);
      if (run >= far || i === n - 1) break;
      i++;
    }
    return { i: i, p: p, dir: unit(p[0] - q[0], p[1] - q[1]) };
  }
  function unit(x, y) { var L = Math.hypot(x, y) || 1; return [x / L, y / L]; }

  // Make the drawn stretches flow: iron out the mesh's corners, then at each fork turn every branch so
  // it leaves along the line of the two heaviest, peeling off it as a hypha does. A slight sway last.
  function curve(chains, circles, pairs) {
    function iron(c, passes) {
      var pts = c.pts, it, i;
      for (it = 0; it < passes; it++) {
        for (i = 1; i < pts.length - 1; i++) {
          var q = [(pts[i - 1][0] + pts[i][0] * 2 + pts[i + 1][0]) / 4, (pts[i - 1][1] + pts[i][1] * 2 + pts[i + 1][1]) / 4];
          pushOut(q, circles, 2, c.within[0], c.within[1]);
          pts[i] = q;
        }
      }
    }
    var forks = new Map();
    chains.forEach(function (c) {
      // on coarse points first: a wiggle of a few mesh cells irons out, the way round a cloud stays
      if (c.pts.length > 2) { c.pts = resample(c.pts, 11); iron(c, 60); c.pts = resample(chaikin(chaikin(c.pts)), 4); }
      [0, 1].forEach(function (end) {
        if (c.hubs[end] >= 0 || c.pts.length < 3) return;
        if (!forks.has(c.ends[end])) forks.set(c.ends[end], []);
        forks.get(c.ends[end]).push([c, end]);
      });
    });
    forks.forEach(function (list) {
      if (list.length < 3) return;
      list.sort(function (a, b) { return b[0].flow - a[0].flow; });
      var d = list.map(function (l) { return alongFrom(l[0].pts, l[1], 18); });
      var P = list[0][0].pts[list[0][1] ? list[0][0].pts.length - 1 : 0];
      function out(k) { return unit(d[k].p[0] - P[0], d[k].p[1] - P[1]); }
      // the straight way through a fork is the one most messages take, not always the two thickest
      var through = list.map(function (x) {
        var mine = new Set(x[0].pairs);
        return list.map(function (y) {
          return x === y ? 0 : y[0].pairs.reduce(function (sum, i) { return sum + (mine.has(i) ? pairs[i].m || 1 : 0); }, 0);
        });
      });
      var a = 0, b = 1;
      through.forEach(function (row, i) { row.forEach(function (m, j) { if (j > i && m > through[a][b]) { a = i; b = j; } }); });
      var one = out(a), two = out(b), axis = unit(one[0] - two[0], one[1] - two[1]);
      list.forEach(function (l, k) {
        var c = l[0], end = l[1], n = c.pts.length, own = out(k);
        var lean = (through[k][b] - through[k][a]) / (through[k][a] + through[k][b] || 1);
        var sign = k === a ? 1 : k === b ? -1 : own[0] * axis[0] + own[1] * axis[1] + lean >= 0 ? 1 : -1;
        var whole = 0, i;
        for (i = 1; i < n; i++) whole += Math.hypot(c.pts[i][0] - c.pts[i - 1][0], c.pts[i][1] - c.pts[i - 1][1]);
        var join = alongFrom(c.pts, end, Math.min(42, whole * 0.5));
        var lead = Math.hypot(join.p[0] - P[0], join.p[1] - P[1]) * 0.4;
        var c1 = [P[0] + axis[0] * sign * lead, P[1] + axis[1] * sign * lead];
        var c2 = [join.p[0] - join.dir[0] * lead, join.p[1] - join.dir[1] * lead];
        for (i = 0; i <= join.i; i++) {
          var t = i / join.i, s = 1 - t;
          var q = [s * s * s * P[0] + 3 * s * s * t * c1[0] + 3 * s * t * t * c2[0] + t * t * t * join.p[0],
            s * s * s * P[1] + 3 * s * s * t * c1[1] + 3 * s * t * t * c2[1] + t * t * t * join.p[1]];
          if (i && i < join.i) pushOut(q, circles, 2, c.within[0], c.within[1]);
          c.pts[end ? n - 1 - i : i] = q;
        }
      });
    });
    chains.forEach(function (c, ci) {
      iron(c, 6);
      var pts = c.pts, total = arcLength(pts), phase = rand01(ci + 5, 3) * 6.2832, amp = total < 40 ? 0 : Math.min(5, total * 0.04);
      c.pts = pts.map(function (p, i) {
        if (!i || i === pts.length - 1) return p;
        var prev = pts[i - 1], next = pts[i + 1], way = unit(next[0] - prev[0], next[1] - prev[1]);
        var t = i / (pts.length - 1), off = amp * Math.sin(Math.PI * t) * Math.sin(t * total / 24 + phase) * Math.min(1, 3 * t, 3 - 3 * t);
        var q = [p[0] - way[1] * off, p[1] + way[0] * off];
        pushOut(q, circles, 1.5, c.within[0], c.within[1]);
        return q;
      });
    });
  }

  // the points of one pair's way, end to end
  function routePoints(net, pair) {
    var route = net.routes[pair], out = [];
    if (!route) return out;
    route.forEach(function (leg, i) {
      var pts = net.chains[leg[0]].pts;
      if (leg[1]) pts = pts.slice().reverse();
      for (var j = i ? 1 : 0; j < pts.length; j++) out.push(pts[j]);
    });
    return out;
  }

  // messages the picked team has exchanged with other teams, from the first day up to the shown one
  function focusStats(links, teamOf, team, day) {
    if (team === undefined || team === null || team < 0) return { team: team, linkedTeams: 0, messages: 0 };
    var seen = {}, count = 0, messages = 0, i, l, ta, tb;
    for (i = 0; i < links.length; i++) {
      l = links[i];
      if (l[0] > day) continue;
      ta = teamOf[l[1]]; tb = teamOf[l[2]];
      if (ta !== team && tb !== team) continue;
      var other = ta === team ? tb : ta;
      if (other === undefined || other < 0 || other === team) continue;
      messages += l[3];
      if (!seen[other]) { seen[other] = 1; count++; }
    }
    return { team: team, linkedTeams: count, messages: messages };
  }

  // silences of `gap` days between two groups up to day `last`: how many there were, and how many ended in a message
  function quietSpells(links, last, gap) {
    var pairs = {}, back = 0, spells = 0;
    links.forEach(function (l) {
      if (l[0] > last || l[1] === l[2]) return;
      var key = Math.min(l[1], l[2]) + ',' + Math.max(l[1], l[2]);
      (pairs[key] || (pairs[key] = [])).push(l[0]);
    });
    Object.keys(pairs).forEach(function (key) {
      var d = pairs[key].sort(function (a, b) { return a - b; });
      for (var i = 1; i < d.length; i++) if (d[i] - d[i - 1] - 1 >= gap) { back++; spells++; }
      if (last - d[d.length - 1] >= gap) spells++;
    });
    return { back: back, spells: spells };
  }

  function rectHitsCircle(box, c) {
    var x = box[0], y = box[1], w = box[2], h = box[3];
    var nx = Math.max(x - w / 2, Math.min(c[0], x + w / 2));
    var ny = Math.max(y - h / 2, Math.min(c[1], y + h / 2));
    var r = c[2] + 3;
    return Math.hypot(c[0] - nx, c[1] - ny) < r;
  }

  function rectHitsRect(a, b, pad) {
    return Math.abs(a[0] - b[0]) < (a[2] + b[2]) / 2 + pad &&
      Math.abs(a[1] - b[1]) < (a[3] + b[3]) / 2 + pad;
  }

  // May this name sit here? Its near edge stays within one label height of its own disc (inside its own
  // cloud when it has no disc), and it covers no other name, no other disc and no other team's cloud.
  function clearSpot(q, lb, boxes, discs, clouds, overOwn) {
    var i, c, k, own = lb.r || 0, x = q[0], y = q[1], w = q[2], h = q[3];
    var gap = Math.hypot(lb.x - Math.max(x - w / 2, Math.min(lb.x, x + w / 2)), lb.y - Math.max(y - h / 2, Math.min(lb.y, y + h / 2)));
    if (gap > (own ? own + h : lb.cr || h)) return false;
    if (!overOwn && own && rectHitsCircle(q, [lb.x, lb.y, own])) return false;
    for (i = 0; i < boxes.length; i++) if (rectHitsRect(q, boxes[i], 2)) return false;
    for (i = 0; i < discs.length; i++) if (discs[i][3] !== lb.team && rectHitsCircle(q, discs[i])) return false;
    for (i = 0; i < clouds.length; i++) {
      c = clouds[i];
      if (c.team === lb.team) continue;
      for (k = -1; k <= 1; k++) if (Math.hypot(x + k * w / 4 - c.x, y - c.y) < c.r) return false;
    }
    return true;
  }

  // max names at rest; a name with no clear spot by its own team is left out, unless it is forced (the picked team).
  // A spot beside the disc is taken before one over it, and in each case one clear of `soft` (the thick
  // threads) before one on them.
  function placeLabels(items, discs, W, H, fs, measure, max, clouds, soft) {
    var boxes = [], placed = [];
    soft = soft || [];
    function onThread(q) { return soft.some(function (s) { return rectHitsRect(q, s, 0); }); }
    items = items.slice().sort(function (a, b) { return (!!b.force - !!a.force) || (b.weight - a.weight) || (a.name < b.name ? -1 : a.name > b.name ? 1 : 0); });
    items.forEach(function (lb) {
      if (!lb.force && max !== undefined && placed.length >= max) return;
      var tw = Math.max(16, measure(lb.name) + 10), th = fs + 6;
      var far = Math.max(lb.r || 0, lb.cr || 0) + th + tw / 2;
      var best = null, pass, over, avoid, dist, count, k, ang, q;
      for (pass = 0; pass < 4 && !best; pass++) {
        over = pass >> 1; avoid = !(pass & 1);
        if (avoid && !soft.length) continue;
        for (dist = 0; dist <= far && !best; dist += 4) {
          count = dist === 0 ? 1 : Math.max(16, Math.ceil(2 * Math.PI * dist / 8));
          for (k = 0; k < count && !best; k++) {
            ang = -Math.PI / 2 + k * 2 * Math.PI / count;
            q = [lb.x + Math.cos(ang) * dist, lb.y + Math.sin(ang) * dist, tw, th];
            if (q[0] < tw / 2 + 3 || q[0] > W - tw / 2 - 3 || q[1] < th / 2 + 3 || q[1] > H - th / 2 - 3) continue;
            if (clearSpot(q, lb, boxes, discs, clouds || [], over) && !(avoid && onThread(q))) best = q;
          }
        }
      }
      if (!best) {
        if (!lb.force) return;
        best = [Math.max(tw / 2 + 3, Math.min(W - tw / 2 - 3, lb.x)), Math.max(th / 2 + 3, Math.min(H - th / 2 - 3, lb.y)), tw, th];
      }
      boxes.push(best);
      placed.push({ name: lb.name, x: best[0], y: best[1], w: best[2], h: best[3], t: lb.t,
        team: lb.team, ax: lb.x, ay: lb.y });
    });
    return placed;
  }

  var api = { SPENT: SPENT, decayFactor: decayFactor, threadWeight: threadWeight, thickness: thickness,
    threadsAt: threadsAt, buildNet: buildNet, routePoints: routePoints, partialPath: partialPath, placeLabels: placeLabels,
    focusStats: focusStats, quietSpells: quietSpells, hashSeed: hashSeed };
  root.Mycelium = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;

  if (typeof document === 'undefined') return;

  var MARKUP =
    '<div class="rp-bar">' +
    '<button class="fl-btn" id="myc-play" type="button">Play</button>' +
    '<input id="myc-day" type="range" min="0" step="1" aria-label="Day">' +
    '<output id="myc-when" for="myc-day" aria-live="off"></output></div>' +
    '<div class="my-fade"><span id="myc-fade">A quiet thread fades by half every</span>' +
    '<div class="seg" role="group" aria-labelledby="myc-fade">' +
    '<button data-half="1" type="button" aria-pressed="false">1 day</button>' +
    '<button data-half="3" type="button" aria-pressed="true">3 days</button>' +
    '<button data-half="7" type="button" aria-pressed="false">7 days</button></div></div>' +
    '<div class="my-stage"><canvas id="myc-canvas" tabindex="0" role="application" aria-roledescription="team network" aria-label="Teams as discs, joined by threads where their groups exchanged messages. Tap or use the arrow keys to pick a team."></canvas>' +
    '<div id="myc-focus" class="my-focus" role="status" aria-live="polite" hidden></div></div>';

  root.mountMycelium = function (mount) {
    var D = root.REPLAY, F = root.FLOW;
    if (!D || !F) { mount.textContent = 'The data file did not load. Reload the page to try again.'; return; }
    if (mount.firstChild) return;
    mount.insertAdjacentHTML('beforeend', MARKUP);
    var $ = function (id) { return document.getElementById('myc-' + id); };
    var canvas = $('canvas'), ctx = canvas.getContext('2d'), stage = canvas.parentNode;
    var panel = $('focus');
    var days = D.days, N = days.length, HALF = 3, at = N - 1, viewAt = at, playing = false, frame = 0, stepAt = 0, stepFrom = at;
    var note = document.getElementById('myc-quiet');
    var q = quietSpells(D.links, N - 1, 3);
    var said = { quietBack: q.back.toLocaleString('en-US'), quietSpells: q.spells.toLocaleString('en-US'), quietDays: N, quietTo: root.DAY.day(days[N - 1]) };
    Object.keys(said).forEach(function (k) { note.querySelector('[data-f="' + k + '"]').textContent = said[k]; });
    note.hidden = false;
    var dusk = matchMedia('(prefers-color-scheme: dark)');
    var calm = matchMedia('(prefers-reduced-motion: reduce)');
    var css = function (name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); };
    // play starts at the first day with a thread, not in the empty weeks before it
    var firstDay = D.links.reduce(function (a, l) { return Math.min(a, l[0]); }, N - 1);

    var groups = [];
    D.groups.forEach(function (g) { for (var i = 0; i < (g.c || 1); i++) groups.push(g); });
    var E = groups.length;
    var born = new Int16Array(E), size = new Int32Array(E);
    var linked = new Uint8Array(E);
    for (var gi = 0; gi < E; gi++) {
      var g = groups[gi]; born[gi] = g.b; size[gi] = g.n;
    }
    D.links.forEach(function (l) { linked[l[1]] = 1; linked[l[2]] = 1; });

    var T = root.replayTeams(D);                   // the replay's folding and colour order
    var teamOf = T.of, order = T.order;
    var hues = {};                                  // emptied by each draw, so a theme change is picked up
    function colour(t) {
      var i = order.indexOf(t), v = i < 0 ? '--ink-2' : '--replay-team-' + (i % T.HUES);
      return hues[v] || (hues[v] = css(v));
    }
    function ringed(t) { return order.indexOf(t) >= T.HUES; }
    function displayName(t) { return T.names[t] || ''; }

    var teamView = F.views.filter(function (v) { return v.key === 'team'; })[0];
    var teamIndex = {};
    D.teams.forEach(function (name, i) { teamIndex[name] = i; });
    var allIdx = 0;
    (F.periods || []).forEach(function (p, i) { if (p.key === 'all') allIdx = i; });
    // one disc and one cloud a team, as the replay folds them
    var nodes = [], nodeByTeam = {};
    teamView.nodes.forEach(function (n) {
      var ti = teamIndex[n.label], team = T.research[ti] ? T.one : ti;
      var node = nodeByTeam[team];
      if (!node) { node = nodeByTeam[team] = { team: team, you: 0, agents: 0, count: 0, firstBorn: Infinity, foodR: 0, cloudR: 0, ax: 0, ay: 0 }; nodes.push(node); }
      node.you += n.you && n.you.length > allIdx ? (n.you[allIdx] || 0) : 0;
      node.agents += n.agents ? n.agents[allIdx] || 0 : 0;
    });
    teamOf.forEach(function (t, k) {
      var node = nodeByTeam[t];
      if (node) { node.count++; if (born[k] < node.firstBorn) node.firstBorn = born[k]; }
    });
    nodes.forEach(function (n) { n.foodR = n.you > 0 ? 5 + Math.sqrt(n.you) * 0.75 : 0; });
    var S = 1.6, PAD = 8;
    var GX = new Float32Array(E), GY = new Float32Array(E);
    var bx0 = 0, by0 = 0, bx1 = 1, by1 = 1;

    function layout(aspect) {
      nodes.forEach(function (n) { n.cloudR = Math.max(n.foodR + PAD, Math.sqrt(n.count) * S + PAD); });
      // busiest team first, each next one at the free spot nearest the middle and the teams it talks to;
      // GAP stays free between two clouds, and the threads run there
      var packed = nodes.slice().sort(function (a, b) { return (b.traffic - a.traffic) || (b.cloudR - a.cloudR) || (a.team - b.team); });
      var placed = [], GAP = 22;
      var rx = Math.sqrt(aspect), ry = 1 / Math.sqrt(aspect);
      packed.forEach(function (c) {
        var best = null, bestScore = Infinity, stop = Infinity;
        for (var far = 0; far <= stop; far += 6) {
          for (var k = 0; k < 64; k++) {
            var a = k * 2.399963, x = Math.cos(a) * far * rx, y = Math.sin(a) * far * ry;
            if (!placed.every(function (q) { return Math.hypot(q.ax - x, q.ay - y) >= q.cloudR + c.cloudR + GAP; })) continue;
            var pull = 0, weight = 0;
            placed.forEach(function (q) {
              var w = Math.sqrt(c.talks[q.team] || 0);
              pull += w * Math.hypot(q.ax - x, q.ay - y); weight += w;
            });
            var score = Math.hypot(x / rx, y / ry) + (weight ? 0.8 * pull / weight : 0);
            if (score < bestScore) { bestScore = score; best = [x, y]; if (stop === Infinity) stop = far + 150; }
          }
        }
        c.ax = best[0]; c.ay = best[1]; placed.push(c);
      });
      var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      nodes.forEach(function (c) {
        x0 = Math.min(x0, c.ax - c.cloudR); x1 = Math.max(x1, c.ax + c.cloudR);
        y0 = Math.min(y0, c.ay - c.cloudR); y1 = Math.max(y1, c.ay + c.cloudR);
      });
      var aw = Math.max(1e-6, x1 - x0), ah = Math.max(1e-6, y1 - y0), cur = aw / ah;
      var cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
      if (cur < aspect) {
        var fx = aspect / cur;
        nodes.forEach(function (c) { c.ax = cx + (c.ax - cx) * fx; });
      } else if (cur > aspect) {
        var fy = cur / aspect;
        nodes.forEach(function (c) { c.ay = cy + (c.ay - cy) * fy; });
      }
      var seen = {};
      for (gi = 0; gi < E; gi++) {
        var t = teamOf[gi], nd = nodeByTeam[t];
        if (!nd) { GX[gi] = 0; GY[gi] = 0; continue; }
        var idx = seen[t] || 0; seen[t] = idx + 1;
        var rr = S * Math.sqrt(idx + 0.5), th = idx * 2.399963 + (t + 1) * 1.7;
        GX[gi] = nd.ax + rr * Math.cos(th); GY[gi] = nd.ay + rr * Math.sin(th);
      }
      bx0 = Infinity; by0 = Infinity; bx1 = -Infinity; by1 = -Infinity;
      nodes.forEach(function (c) {
        bx0 = Math.min(bx0, c.ax - c.cloudR); bx1 = Math.max(bx1, c.ax + c.cloudR);
        by0 = Math.min(by0, c.ay - c.cloudR); by1 = Math.max(by1, c.ay + c.cloudR);
      });
    }

    // all-time messages between teams: which pairs need a way, and who should sit beside whom
    var teamPairs = [], pairByKey = {};
    function pairKey(a, b) { return a < b ? a + ':' + b : b + ':' + a; }
    nodes.forEach(function (n) { n.talks = {}; n.traffic = 0; });
    D.links.forEach(function (l) {
      var a = teamOf[l[1]], b = teamOf[l[2]], na = nodeByTeam[a], nb = nodeByTeam[b];
      if (!na || !nb || a === b) return;
      var key = pairKey(a, b), p = pairByKey[key];
      if (p === undefined) { p = pairByKey[key] = teamPairs.length; teamPairs.push({ a: nodes.indexOf(na), b: nodes.indexOf(nb), ta: a, tb: b, m: 0 }); }
      teamPairs[p].m += l[3];
      na.talks[b] = (na.talks[b] || 0) + l[3]; nb.talks[a] = (nb.talks[a] || 0) + l[3];
      na.traffic += l[3]; nb.traffic += l[3];
    });

    var W = 0, H = 0, DPR = 1, K = 1, KX = 1, KY = 1, OX = 0, OY = 0;
    var net = null, nets = {}, routeMs = 0, hyphae = [], labelCache = { key: '', placed: [] };
    var lbState = { labels: [], discs: [], clouds: [] };
    var laid = false, laidAspect = 0;
    var focusTeams = [], screenClouds = [];
    var hoverTeam = -1, pinnedTeam = -1;

    function fit() {
      var br = { width: stage.clientWidth, height: stage.clientHeight };   // layout sizes: a tilted box would lie
      if (!br.width) return;                    // the section is shut: the observer calls again when it opens
      W = Math.max(1, Math.round(br.width)); H = Math.max(1, Math.round(br.height));
      DPR = Math.min(2, root.devicePixelRatio || 1);
      canvas.width = Math.round(W * DPR); canvas.height = Math.round(H * DPR);
      var aspect = W / H;
      if (!laid || Math.abs(aspect - laidAspect) / laidAspect > 0.02) {
        layout(aspect); laid = true; laidAspect = aspect;
      }
      var pad = W < 600 ? 10 : 22;
      var aw = Math.max(1e-6, bx1 - bx0), ah = Math.max(1e-6, by1 - by0);
      K = Math.min((W - 2 * pad) / aw, (H - 2 * pad) / ah);
      KX = K; KY = K;
      OX = (W - aw * K) / 2 - bx0 * K;
      OY = (H - ah * K) / 2 - by0 * K;
      net = null; nets = {}; hyphae = [];       // routed at the next draw, then kept until the size changes
      focusTeams = nodes.map(function (c) {
        return { team: c.team, name: displayName(c.team), x: sx(c.ax), y: sy(c.ay), r: c.cloudR * K + 8 };
      });
      labelCache.key = '';
    }
    function sx(x) { return x * KX + OX; }
    function sy(y) { return y * KY + OY; }

    // one network for all teams, and one for each picked team: its own pairs only, so no detours to share
    function network(focus) {
      if (nets[focus]) return (net = nets[focus]);
      var t0 = root.performance.now();
      var circles = nodes.map(function (c) { return { x: sx(c.ax), y: sy(c.ay), r: c.cloudR * K }; });
      var ids = [];
      teamPairs.forEach(function (p, i) { if (focus < 0 || p.ta === focus || p.tb === focus) ids.push(i); });
      net = nets[focus] = buildNet(circles, ids.map(function (i) { return teamPairs[i]; }),
        { w: W, h: H, step: Math.max(6, Math.min(12, W / 95)), discount: focus < 0 ? 0.36 : 0.6 });
      var routes = [];
      net.routes.forEach(function (r, j) { routes[ids[j]] = r; });
      net.routes = routes;
      // a stretch keeps one colour on every day: the team with the most on it over the whole period
      net.heaviest = 0;
      net.chains.forEach(function (c) {
        var tally = {}, best = 0;
        c.pairs = c.pairs.map(function (j) { return ids[j]; });
        c.mass = 0;
        c.pairs.forEach(function (i) {
          var p = teamPairs[i];
          c.mass += p.m;
          tally[p.ta] = (tally[p.ta] || 0) + p.m; tally[p.tb] = (tally[p.tb] || 0) + p.m;
        });
        if (focus >= 0) c.lead = focus;
        else for (var team in tally) if (tally[team] > best) { best = tally[team]; c.lead = +team; }
        net.heaviest = Math.max(net.heaviest, c.mass);
      });
      net.normals = net.chains.map(function (c) {
        var pts = c.pts, n = pts.length, nx = new Float32Array(n), ny = new Float32Array(n), along = new Float32Array(n), i;
        for (i = 0; i < n; i++) {
          var a = pts[i ? i - 1 : 0], b = pts[i < n - 1 ? i + 1 : n - 1], dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy) || 1;
          nx[i] = -dy / L; ny[i] = dx / L;
          if (i) along[i] = along[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
        }
        return { nx: nx, ny: ny, along: along };
      });
      routeMs = root.performance.now() - t0;
      return net;
    }

    // one filled ribbon, round at both ends; a thinner branch flares toward the width of its fork
    function ribbon(into, pts, nx, ny, along, mid, w0, w1) {
      var n = pts.length, total = along[n - 1], reach = total / 2 || 1, i, hw = new Float32Array(n);
      for (i = 0; i < n; i++) {
        var u = Math.max(0, 1 - along[i] / reach), v = Math.max(0, 1 - (total - along[i]) / reach);
        hw[i] = (mid + (w0 - mid) * u + (w1 - mid) * v) / 2;
      }
      into.moveTo(pts[0][0] + nx[0] * hw[0], pts[0][1] + ny[0] * hw[0]);
      for (i = 1; i < n; i++) into.lineTo(pts[i][0] + nx[i] * hw[i], pts[i][1] + ny[i] * hw[i]);
      for (i = n - 1; i >= 0; i--) into.lineTo(pts[i][0] - nx[i] * hw[i], pts[i][1] - ny[i] * hw[i]);
      into.closePath();
      into.moveTo(pts[0][0] + hw[0], pts[0][1]); into.arc(pts[0][0], pts[0][1], hw[0], 0, 6.2832, true);
      into.moveTo(pts[n - 1][0] + hw[n - 1], pts[n - 1][1]); into.arc(pts[n - 1][0], pts[n - 1][1], hw[n - 1], 0, 6.2832, true);
    }
    // a hypha: a curve from a to b by way of c, filled, w0 wide at the root and w1 at the tip
    function taper(into, a, c, b, w0, w1) {
      var N = 8, i, left = [], right = [];
      for (i = 0; i <= N; i++) {
        var t = i / N, s = 1 - t, x = s * s * a[0] + 2 * s * t * c[0] + t * t * b[0], y = s * s * a[1] + 2 * s * t * c[1] + t * t * b[1];
        var d = unit(s * (c[0] - a[0]) + t * (b[0] - c[0]), s * (c[1] - a[1]) + t * (b[1] - c[1])), h = (w0 + (w1 - w0) * t) / 2;
        left.push([x - d[1] * h, y + d[0] * h]); right.push([x + d[1] * h, y - d[0] * h]);
      }
      polyline(into, left.concat(right.reverse()));
      into.closePath();
    }
    // Short hairs off a thread: fine roots where it enters a disc's cloud, and a few along the way.
    // They carry no data; the same stretch grows the same hairs every day.
    function hairs(into, c, along, wide, seed) {
      var pts = c.pts, n = pts.length, total = along[n - 1], small = W < 600, i, j, next = 14;
      var w0 = Math.max(1, Math.min(2.6, wide * 0.45));
      function free(q) {
        return q[0] > 2 && q[1] > 2 && q[0] < W - 2 && q[1] < H - 2 && screenClouds.every(function (k, ci) {
          return c.within.indexOf(ci) >= 0 || Math.hypot(q[0] - k.x, q[1] - k.y) > k.r + 1;
        });
      }
      // one hair, and for most of the longer ones a finer one forking off its middle
      function grow(p, ang, len, bend, root) {
        var tip = [p[0] + Math.cos(ang) * len, p[1] + Math.sin(ang) * len];
        var ctl = [p[0] + Math.cos(ang + bend) * len * 0.55, p[1] + Math.sin(ang + bend) * len * 0.55];
        if (!free(tip) || !free(ctl)) return;
        taper(into, p, ctl, tip, root || w0, 0.35);
        if (!root && len > (small ? 10 : 15)) {
          var mid = [(p[0] + 2 * ctl[0] + tip[0]) / 4, (p[1] + 2 * ctl[1] + tip[1]) / 4];
          grow(mid, ang - bend * 1.5, len * 0.5, bend * 0.6, Math.max(0.8, w0 * 0.55));
        }
      }
      for (i = 1, j = 0; i < n - 1 && next < total - 14; i++) {
        if (along[i] < next) continue;
        var s = hashSeed(seed, j++), way = Math.atan2(pts[i + 1][1] - pts[i - 1][1], pts[i + 1][0] - pts[i - 1][0]);
        var side = j % 2 ? 1 : -1, back = rand01(s, 1) < 0.3 ? Math.PI : 0;
        grow(pts[i], way + back + side * (0.55 + 0.5 * rand01(s, 2)), (small ? 7 : 11) + (small ? 11 : 19) * rand01(s, 3), -side * 0.7);
        next = along[i] + (small ? 26 : 21) * (0.6 + 0.8 * rand01(s, 4));
      }
      [0, 1].forEach(function (end) {
        var hub = c.hubs[end];
        if (hub < 0) return;
        var cloud = screenClouds[hub], k, q = null;
        for (k = 0; k < n; k++) {
          var p = pts[end ? n - 1 - k : k];
          if (Math.hypot(p[0] - cloud.x, p[1] - cloud.y) >= cloud.r * 0.9) { q = p; break; }
        }
        if (!q) return;
        var inward = Math.atan2(cloud.y - q[1], cloud.x - q[0]);
        [-1.5, -0.8, 0.8, 1.5].forEach(function (turn, h) {
          var s = hashSeed(seed + end * 7, h + 31);
          grow(q, inward + turn + (rand01(s, 1) - 0.5) * 0.4, Math.min(cloud.r * 0.8, (small ? 10 : 15) + (small ? 10 : 20) * rand01(s, 2)), -turn * 0.45);
        });
      });
    }
    function polyline(into, pts) {
      into.moveTo(pts[0][0], pts[0][1]);
      for (var i = 1; i < pts.length; i++) into.lineTo(pts[i][0], pts[i][1]);
    }

    // a colour part of the way from the page to the thread's own: opaque, so overlaps do not pile up
    // (the team colours are oklch, so one pixel is painted to read each as red, green and blue)
    var blends = {}, rgbs = {}, pixel = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
    function rgbOf(col) {
      if (rgbs[col]) return rgbs[col];
      pixel.fillStyle = col; pixel.fillRect(0, 0, 1, 1);
      return (rgbs[col] = pixel.getImageData(0, 0, 1, 1).data);
    }
    function blend(bg, col, s) {
      var key = bg + col + s, hit = blends[key];
      if (hit) return hit;
      var a = rgbOf(bg), b = rgbOf(col);
      var mix = [0, 1, 2].map(function (i) { return Math.round(a[i] * (1 - s) + b[i] * s); });
      return (blends[key] = 'rgb(' + mix.join(',') + ')');
    }
    var LEVELS = 14;
    // paths by shade then colour, faint ones painted first so the strong lie on top
    function Shades() {
      var map = new Map();
      return {
        path: function (col, s, line) {
          var level = Math.max(1, Math.round(s * LEVELS)), id = level + '|' + col + '|' + (line || 0);
          var got = map.get(id);
          if (!got) { got = { level: level, col: col, line: line || 0, path: new Path2D() }; map.set(id, got); }
          return got.path;
        },
        paint: function (bg) {
          Array.from(map.values()).sort(function (a, b) { return a.level - b.level; }).forEach(function (g) {
            var col = blend(bg, g.col, g.level / LEVELS);
            if (g.line) { ctx.strokeStyle = col; ctx.lineWidth = g.line; ctx.stroke(g.path); }
            else { ctx.fillStyle = col; ctx.fill(g.path); }
          });
        }
      };
    }

    // the fine ends: from a team's disc a few stems, each forking to its groups that are talking
    function hyphaOf(id) {
      var got = hyphae[id];
      if (got !== undefined) return got;
      var n = nodeByTeam[teamOf[id]];
      if (!n) return (hyphae[id] = null);
      var cx = sx(n.ax), cy = sy(n.ay), x = sx(GX[id]), y = sy(GY[id]);
      var d = Math.hypot(x - cx, y - cy), r0 = n.foodR ? discRadius(n) : 0;
      if (d < r0 + 5) return (hyphae[id] = null);
      var SECTORS = 7, ang = Math.atan2(y - cy, x - cx), sector = Math.floor((ang + Math.PI) / (2 * Math.PI) * SECTORS) % SECTORS;
      var mid = (sector + 0.5) / SECTORS * 2 * Math.PI - Math.PI, seed = hashSeed(n.team, sector);
      var reach = r0 + Math.max(4, (n.cloudR * K - r0) * (0.3 + 0.2 * rand01(seed, 1)));
      reach = Math.min(reach, d * 0.85);
      var fork = [cx + Math.cos(mid) * reach, cy + Math.sin(mid) * reach];
      var bend = mid + (rand01(seed, 2) - 0.5) * 0.9;
      var stem = [[cx + Math.cos(mid) * r0 * 0.8, cy + Math.sin(mid) * r0 * 0.8],
        [cx + Math.cos(bend) * (r0 + reach) / 2, cy + Math.sin(bend) * (r0 + reach) / 2], fork];
      var lean = reach + (d - reach) * 0.6;
      return (hyphae[id] = { key: n.team * SECTORS + sector, stem: stem,
        ctl: [cx + Math.cos(mid + (ang - mid) * 0.3) * lean, cy + Math.sin(mid + (ang - mid) * 0.3) * lean], tip: [x, y] });
    }

    function discRadius(n) { return Math.max(4, n.foodR * K); }
    function haloRadius(n) { var r = discRadius(n); return r + Math.max(3, Math.min(6, r * 0.3)); }

    function labelItems() {
      return nodes.filter(function (n) { return n.you > 0 || n.firstBorn <= at; }).map(function (n) {
        return { t: n.team, team: n.team, name: displayName(n.team), x: sx(n.ax), y: sy(n.ay),
          r: n.foodR ? haloRadius(n) : 0, cr: n.cloudR * K, weight: n.you + n.agents * 0.05 };
      });
    }

    function currentFocus() { return pinnedTeam >= 0 ? pinnedTeam : hoverTeam; }

    var dotLayer = document.createElement('canvas'), dotsDrawn = '';
    // one path a colour; an arriving group grows in with p
    function dots(c, which, p, groupR, focus) {
      var paths = new Map(), fresh = p < 1;
      for (var id = 0; id < E; id++) {
        if (!which(id)) continue;
        var t = teamOf[id], shown = focus < 0 || t === focus;
        var key = t + (shown ? '' : '-');
        var batch = paths.get(key);
        if (!batch) { batch = { col: colour(t), a: (fresh ? Math.max(0.03, 0.5 * p) : 0.42) * (shown ? 1 : 0.12), path: new Path2D() }; paths.set(key, batch); }
        var x = sx(GX[id]), y = sy(GY[id]);
        var r = groupR * (fresh ? 0.45 + 0.55 * p : 1);
        batch.path.moveTo(x + r, y); batch.path.arc(x, y, r, 0, 6.2832);
      }
      paths.forEach(function (b) { c.globalAlpha = b.a; c.fillStyle = b.col; c.fill(b.path); });
    }

    // the teams the picked team's threads go to, as of the last draw
    var reached = {};
    function drawThreads(focus, progress, bg, groupR) {
      var web = network(focus), moving = playing && !calm.matches && viewAt < at;
      var now = threadsAt(D.links, viewAt, HALF, focus >= 0);       // a picked team keeps its faded threads
      var next = moving ? threadsAt(D.links, at, HALF) : null;
      // weight a team pair and a group, sliding from one day's to the next while playing
      var pairW = new Float64Array(teamPairs.length), had = new Uint8Array(teamPairs.length), fresh = new Float64Array(teamPairs.length);
      var faded = new Uint8Array(teamPairs.length), groupW = new Map();
      reached = {};
      function add(p, share, isNext) {
        var a = teamOf[p.a], b = teamOf[p.b];
        if (born[p.a] > at || born[p.b] > at) return;
        if (focus >= 0 && a !== focus && b !== focus) return;
        if (focus >= 0) reached[a === focus ? b : a] = 1;
        var i = a === b ? undefined : pairByKey[pairKey(a, b)];
        if (p.w < SPENT) { if (i !== undefined) faded[i] = 1; return; }
        var w = p.w * share;
        groupW.set(p.a, (groupW.get(p.a) || 0) + w);
        groupW.set(p.b, (groupW.get(p.b) || 0) + w);
        if (i === undefined) return;
        if (isNext) fresh[i] += p.w;
        else had[i] = 1;
        pairW[i] += w;
      }
      now.forEach(function (p) { add(p, next ? 1 - progress : 1, false); });
      if (next) next.forEach(function (p) { add(p, progress, true); });

      var narrow = W < 600 ? 0.6 : Math.max(0.75, Math.min(1.15, W / 1150));
      var chains = web.chains, n = chains.length, load = new Float64Array(n), wide = new Float32Array(n), dead = new Uint8Array(n);
      var fork = new Map(), c, j, peak = 0;
      for (c = 0; c < n; c++) {
        var ids = chains[c].pairs;
        for (j = 0; j < ids.length; j++) {
          var i = ids[j];
          if (faded[i]) dead[c] = 1;
          if (!had[i] || !pairW[i]) continue;                       // a new pair grows on its own below
          load[c] += pairW[i];
        }
        if (load[c] > peak) peak = load[c];
      }
      var full = Math.max(12, peak * 0.3);
      var floor = parseInt(bg.slice(1, 3), 16) < 128 ? 0.22 : 0.3;   // the weakest thread still shows
      function strength(w) { return Math.min(1, floor + (1 - floor) * Math.pow(w / full, 0.6)) * Math.min(1, w / (SPENT * 3)); }
      function widthOf(w) {
        var px = thickness(w) * narrow;
        return focus >= 0 ? Math.max(2.8 * narrow, px * 1.2) : Math.max(0.5, px);
      }
      for (c = 0; c < n; c++) {
        if (!load[c]) continue;
        wide[c] = widthOf(load[c]);
        chains[c].ends.forEach(function (e) { fork.set(e, Math.max(fork.get(e) || 0, wide[c])); });
      }
      function endWidth(c, k) {
        if (chains[c].hubs[k] >= 0) return wide[c] * 1.35;
        return (wide[c] + Math.min(fork.get(chains[c].ends[k]), wide[c] * 2.4)) / 2;
      }

      // the fine ends inside the clouds, under the trunks
      var fine = Shades(), stems = new Map(), tips = Shades(), shown = {};
      Array.from(groupW).sort(function (a, b) { return (b[1] - a[1]) || (a[0] - b[0]); }).forEach(function (kv) {
        var id = kv[0], team = teamOf[id];
        if (born[id] > at) return;
        shown[team] = (shown[team] || 0) + 1;
        if (shown[team] > (W < 600 ? 9 : 16)) return;
        var h = hyphaOf(id);
        if (!h) return;
        var w = kv[1], s = Math.max(0.3, Math.min(1, 0.2 + 0.8 * Math.sqrt(w / (full / 3))));
        if (focus >= 0) s = team === focus ? Math.max(0.6, s) : Math.max(0.45, s * 0.8);
        var col = colour(team);
        taper(fine.path(col, s), h.stem[2], h.ctl, h.tip, 1.8 * narrow, 0.4);
        var st = stems.get(h.key);
        if (!st) stems.set(h.key, { h: h, w: w, s: s, col: col });
        else { st.w += w; st.s = Math.max(st.s, s); }
        var tip = tips.path(col, s);
        tip.moveTo(h.tip[0] + groupR * 1.5, h.tip[1]); tip.arc(h.tip[0], h.tip[1], groupR * 1.5, 0, 6.2832);
      });
      stems.forEach(function (st) {
        var thick = Math.max(1.8, Math.min(3.4, 0.8 + thickness(st.w) * 0.4)) * narrow;
        taper(fine.path(st.col, st.s), st.h.stem[0], st.h.stem[1], st.h.stem[2], thick, 1.6 * narrow);
      });
      ctx.globalAlpha = 1;
      fine.paint(bg); tips.paint(bg);

      // faded threads of the picked team: thin and dashed, under its live ones
      if (focus >= 0) {
        var gone = new Path2D(), col = colour(focus);
        for (c = 0; c < n; c++) if (!load[c] && dead[c]) polyline(gone, chains[c].pts);
        ctx.setLineDash([4, 3]); ctx.strokeStyle = blend(bg, col, 0.7); ctx.lineWidth = 1.1; ctx.stroke(gone); ctx.setLineDash([]);
      }

      var trunks = Shades(), bare = {};
      for (c = 0; c < n; c++) {
        if (load[c] || dead[c] && focus >= 0) chains[c].hubs.forEach(function (h) { if (h >= 0 && !nodes[h].foodR) bare[h] = 1; });
        // two forks merged into one leave a stretch with no length, which would draw as a knob
        if (!load[c] || web.normals[c].along[chains[c].pts.length - 1] < 1) continue;
        var s = strength(load[c]);
        if (focus >= 0) s = Math.max(0.8, s);
        var nm = web.normals[c];
        ribbon(trunks.path(colour(chains[c].lead), s), chains[c].pts, nm.nx, nm.ny, nm.along, wide[c], endWidth(c, 0), endWidth(c, 1));
        hairs(trunks.path(colour(chains[c].lead), s), chains[c], nm.along, wide[c], c);
      }
      // a pair on its first day creeps out from its younger team
      for (var q = 0; q < teamPairs.length; q++) {
        if (had[q] || !fresh[q]) continue;
        var pair = teamPairs[q], pts = routePoints(web, q);
        if (pts.length < 2) continue;
        if (nodes[pair.b].firstBorn > nodes[pair.a].firstBorn) pts.reverse();
        pts = partialPath(pts, Math.max(0.02, progress));
        var px = widthOf(fresh[q]) / 2;
        var into = trunks.path(colour(focus >= 0 ? focus : pair.ta), focus >= 0 ? 1 : Math.max(0.3, strength(fresh[q])), px * 2);
        polyline(into, pts);
      }
      trunks.paint(bg);
      // a team with no disc still ends its threads on something
      Object.keys(bare).forEach(function (h) {
        ctx.fillStyle = colour(nodes[h].team);
        ctx.beginPath(); ctx.arc(screenClouds[h].x, screenClouds[h].y, 3, 0, 6.2832); ctx.fill();
      });
    }

    function draw() {
      if (!W) return;
      hues = {};
      var text = css('--ink'), bg = css('--surface');
      var focus = currentFocus();
      var dark = parseInt(bg.slice(1, 3), 16) < 128;
      ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);

      screenClouds = nodes.map(function (c) {
        return { x: sx(c.ax), y: sy(c.ay), r: c.cloudR * K, team: c.team,
          name: displayName(c.team), ax: c.ax, ay: c.ay, cloudR: c.cloudR };
      });

      ctx.lineJoin = 'round'; ctx.lineCap = 'round';
      screenClouds.forEach(function (c, ci) {
        if (!nodes[ci].you && nodes[ci].firstBorn > at) return;          // no ring round a cloud still empty
        var isResearch = c.team === T.one;
        ctx.strokeStyle = colour(c.team);
        ctx.lineWidth = isResearch ? 1.6 : 1;
        ctx.setLineDash(isResearch ? [5, 4] : []);
        ctx.globalAlpha = focus >= 0 && c.team !== focus ? 0.05 : (isResearch ? (dark ? 0.34 : 0.28) : (dark ? 0.14 : 0.1));
        ctx.beginPath(); ctx.arc(c.x, c.y, Math.max(2, c.r), 0, 6.2832); ctx.stroke();
      });
      ctx.setLineDash([]);

      var progress = 1;
      if (playing && !calm.matches && at > stepFrom) progress = Math.max(0, Math.min(1, (viewAt - stepFrom) / (at - stepFrom)));
      else if (playing && calm.matches) progress = 1;

      var growing = playing && !calm.matches && viewAt < at;
      var groupR = Math.max(0.45, 0.95 * K);
      var settled = growing ? at - 1 : at;               // groups born after this are still arriving
      var dotsKey = [W, H, DPR, K, settled, focus, bg].join(':');
      if (dotsKey !== dotsDrawn) {
        dotsDrawn = dotsKey;
        dotLayer.width = canvas.width; dotLayer.height = canvas.height;
        var dc = dotLayer.getContext('2d');
        dc.setTransform(DPR, 0, 0, DPR, 0, 0);
        dots(dc, function (i) { return born[i] <= settled; }, 1, groupR, focus);
      }
      ctx.globalAlpha = 1;
      ctx.drawImage(dotLayer, 0, 0, W, H);
      if (growing) dots(ctx, function (i) { return born[i] === at; }, progress, groupR, focus);

      drawThreads(focus, progress, bg, groupR);
      var reach = reached;

      for (var i = 0; i < E; i++) {
        if (born[i] !== at) continue;
        var tx = sx(GX[i]), ty = sy(GY[i]), tr = Math.max(2, 1.6 * K + 1);
        var ta = (playing && !calm.matches && viewAt < at ? Math.max(0.05, progress) : 1);
        if (focus >= 0 && teamOf[i] !== focus) ta *= 0.12;
        ctx.globalAlpha = 0.95 * ta; ctx.fillStyle = colour(teamOf[i]);
        ctx.beginPath(); ctx.arc(tx, ty, tr * (playing && !calm.matches && viewAt < at ? 0.45 + 0.55 * progress : 1), 0, 6.2832); ctx.fill();
        ctx.globalAlpha = 0.8 * ta; ctx.strokeStyle = bg; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.arc(tx, ty, tr + 1.6, 0, 6.2832); ctx.stroke();
      }

      var discs = [];
      nodes.forEach(function (n) {
        if (!n.foodR) return;
        var x = sx(n.ax), y = sy(n.ay), r = discRadius(n), halo = haloRadius(n);
        var col = colour(n.team);
        var picked = focus >= 0 && n.team === focus, dim = focus >= 0 && !picked && !reach[n.team];
        discs.push([x, y, halo, n.team]);
        ctx.globalAlpha = dim ? 0.5 : 1; ctx.fillStyle = bg;
        ctx.beginPath(); ctx.arc(x, y, halo, 0, 6.2832); ctx.fill();
        ctx.globalAlpha = dim ? 0.18 : focus >= 0 && !picked ? 0.75 : 1; ctx.fillStyle = col;
        ctx.beginPath(); ctx.arc(x, y, r, 0, 6.2832); ctx.fill();
        ctx.globalAlpha = dim ? 0.18 : 0.9; ctx.strokeStyle = text; ctx.lineWidth = picked ? 2.5 : 1.25; ctx.stroke();
        if (ringed(n.team)) { ctx.strokeStyle = col; ctx.lineWidth = 1.25; ctx.beginPath(); ctx.arc(x, y, r + 2.5, 0, 6.2832); ctx.stroke(); }
      });

      var fs = W < 600 ? 11 : 12;
      ctx.font = '600 ' + fs + 'px ' + css('--f-body');
      var key = W + ':' + H + ':' + at + ':' + focus + ':' + HALF + ':' + ctx.font;
      if (labelCache.key !== key) {
        var measure = function (s) { return ctx.measureText(s).width; };
        var items = labelItems(), most = W < 520 ? 8 : undefined;
        if (focus >= 0) {
          // the picked team and the teams its threads reach, and no others
          items = items.filter(function (it) { return it.team === focus || reach[it.team]; });
          items.forEach(function (it) { it.force = it.team === focus; });
        }
        labelCache.key = key;
        // names keep off the thick threads where they can; judged on the whole period, so they hold still on Play
        var thick = [];
        net.chains.forEach(function (c) {
          if (c.mass < net.heaviest * 0.12) return;
          for (var j = 0; j < c.pts.length; j += 2) thick.push([c.pts[j][0], c.pts[j][1], 5, 5]);
        });
        labelCache.placed = placeLabels(items, discs, W, H, fs, measure, most, screenClouds, thick);
      }
      lbState = { labels: labelCache.placed, discs: discs, clouds: screenClouds, focus: focus };
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      labelCache.placed.forEach(function (lb) {
        ctx.globalAlpha = 0.9; ctx.fillStyle = bg;
        ctx.fillRect(lb.x - lb.w / 2, lb.y - lb.h / 2, lb.w, lb.h);
        ctx.globalAlpha = 1; ctx.fillStyle = text;
        ctx.fillText(lb.name, lb.x, lb.y + 0.5);
      });
      ctx.globalAlpha = 1;
      updatePanel(focus);
    }

    function fmt(n) { return Math.round(n).toLocaleString('en-US'); }
    function updatePanel(focus) {
      if (!panel) return;
      if (focus === undefined || focus === null || focus < 0) { panel.hidden = true; panel.textContent = ''; return; }
      var st = focusStats(D.links, teamOf, focus, viewAt);
      var nt = st.linkedTeams, nm = st.messages;
      panel.textContent = displayName(focus) + ', to ' + root.DAY.day(days[Math.floor(viewAt)]) + ': ' +
        (nm ? fmt(nm) + ' message' + (nm === 1 ? '' : 's') + ' with ' + fmt(nt) + ' other team' + (nt === 1 ? '' : 's') : 'no messages with other teams yet');
      panel.hidden = false;
    }

    function hitTeam(x, y) {
      var best = null, bestD = Infinity, i, c;
      for (i = 0; i < focusTeams.length; i++) {
        c = focusTeams[i];
        var d = Math.hypot(x - c.x, y - c.y);
        if (d <= c.r && d < bestD) { best = c; bestD = d; }
      }
      return best;
    }
    function pointerPos(e) {
      return [e.offsetX, e.offsetY];            // the canvas's own pixels, tilted or not
    }
    function redrawIfFocusChanged(prev) { if (prev !== currentFocus()) draw(); }

    canvas.addEventListener('pointermove', function (e) {
      if (e.pointerType && e.pointerType !== 'mouse') return;
      var pos = pointerPos(e), hit = hitTeam(pos[0], pos[1]);
      var nt = hit ? hit.team : -1, prev = currentFocus();
      hoverTeam = nt;
      redrawIfFocusChanged(prev);
    });
    canvas.addEventListener('pointerleave', function () {
      var prev = currentFocus();
      hoverTeam = -1;
      redrawIfFocusChanged(prev);
    });
    canvas.addEventListener('click', function (e) {
      var pos = pointerPos(e), hit = hitTeam(pos[0], pos[1]), prev = currentFocus();
      var team = hit ? hit.team : -1;
      if (team >= 0 && team === pinnedTeam) pinnedTeam = -1;
      else pinnedTeam = team;
      hoverTeam = -1;
      if (prev !== currentFocus()) draw();
    });
    canvas.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        if (!focusTeams.length) return;
        e.preventDefault();
        var idx = focusTeams.findIndex(function (c) { return c.team === pinnedTeam; });
        var step = e.key === 'ArrowRight' ? 1 : -1;
        idx = idx < 0 ? (step > 0 ? 0 : focusTeams.length - 1) : (idx + step + focusTeams.length) % focusTeams.length;
        pinnedTeam = focusTeams[idx].team;
        hoverTeam = -1;
        draw();
      }
    });
    root.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape') return;
      var prev = currentFocus();
      pinnedTeam = -1; hoverTeam = -1;
      if (prev !== currentFocus()) draw();
    });

    function whenLabel() {
      $('when').textContent = root.DAY.day(days[at]);
      $('day').setAttribute('aria-valuetext', $('when').textContent);
    }
    function seek(d, keep) {
      at = Math.max(0, Math.min(N - 1, d));
      viewAt = at;
      stepFrom = at;
      if (!keep) stop();
      $('day').value = at;
      whenLabel();
      draw();
    }
    function stop() { playing = false; $('play').textContent = 'Play'; $('play').setAttribute('aria-pressed', 'false'); }
    function wake() { if (!frame) frame = requestAnimationFrame(tick); }
    function tick(now) {
      frame = 0;
      if (!playing) return;
      if (!calm.matches) {
        var dur = 420;
        var t = Math.max(0, Math.min(1, (now - stepAt) / dur));
        if (t >= 1) {
          viewAt = at;
          if (at >= N - 1) { stop(); draw(); return; }
          stepFrom = at; at += 1; viewAt = stepFrom;
          $('day').value = at; whenLabel(); draw();
          stepAt = now;
        } else {
          var ease = t * t * (3 - 2 * t);
          viewAt = stepFrom + (at - stepFrom) * ease;
          draw();
        }
      } else if (now - stepAt >= 600) {
        stepAt = now;
        if (at >= N - 1) { stop(); return; }
        seek(at + 1, true);
      }
      if (playing) wake();
    }

    function play() {
      if (playing) return;
      if (at >= N - 1) { at = firstDay; viewAt = at; }
      stepFrom = at;
      if (!calm.matches && at < N - 1) { at += 1; viewAt = stepFrom; }
      $('day').value = at; whenLabel();
      playing = true; $('play').textContent = 'Pause'; $('play').setAttribute('aria-pressed', 'true');
      stepAt = performance.now(); draw(); wake();
    }
    function pause() { if (playing) seek(at); }
    function setFade(h) {
      if ([1, 3, 7].indexOf(h) < 0) return;
      HALF = h;
      Array.prototype.forEach.call(mount.querySelectorAll('[data-half]'), function (x) {
        x.setAttribute('aria-pressed', +x.dataset.half === HALF ? 'true' : 'false');
      });
      draw();
    }
    $('day').max = N - 1;
    $('day').addEventListener('input', function () { seek(+this.value); });
    $('play').addEventListener('click', function () { if (playing) stop(); else play(); });
    Array.prototype.forEach.call(mount.querySelectorAll('[data-half]'), function (b) {
      b.addEventListener('click', function () { setFade(+b.dataset.half); });
    });
    var refit = function () {
      var box = { width: stage.clientWidth, height: stage.clientHeight };
      if (box.width === W && box.height === H) return;   // the first call: already drawn
      fit(); draw();
    };
    if (root.ResizeObserver) new ResizeObserver(refit).observe(stage);
    else root.addEventListener('resize', refit);
    dusk.addEventListener('change', function () { draw(); });
    if (document.fonts && document.fonts.status !== 'loaded') document.fonts.ready.then(function () { labelCache.key = ''; draw(); });
    if (root.IntersectionObserver) new IntersectionObserver(function (e) {
      if (!e[e.length - 1].isIntersecting) stop();
    }).observe(stage);

    fit();
    seek(at);
    root.myceliumView = {
      setDate: function (d) { var i = typeof d === 'number' ? d : days.indexOf(d); if (i < 0) return false; seek(i); return true; },
      play: play, pause: pause, setFade: setFade,
      focusTeam: function (name) {
        var hit = name === null || name === undefined ? null : focusTeams.filter(function (c) { return c.name.toLowerCase() === String(name).toLowerCase(); })[0];
        if (hit === undefined) return false;
        pinnedTeam = hit ? hit.team : -1; hoverTeam = -1; draw(); return true;
      },
      teams: function () { return focusTeams.map(function (c) { return c.name; }); },
      state: function () { return { at: at, date: days[at], view: viewAt, fade: HALF, W: W, H: H, K: K, kx: KX, ky: KY, playing: playing,
        focus: currentFocus(), selected: pinnedTeam, routeMs: routeMs }; },
      layout: function () { return { labels: lbState.labels, discs: lbState.discs, clouds: lbState.clouds, focus: lbState.focus,
        chains: net ? net.chains : [] }; }
    };
  };
})(typeof window !== 'undefined' ? window : this);
