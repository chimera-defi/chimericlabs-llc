/* Where the groups stand and how the lines run. Pure geometry, the same result on every load.
   A group is a label box on top of a round cloud. Lines are single gentle curves, never more than
   GENTLE times the straight distance; one that would run through a label goes round it instead (route).
   Groups are moved about (simulated annealing) until none touch, the curves they need run clear and
   cross little, and the clouds are as large as that allows. */
window.MapLayout = createMapLayout();
function createMapLayout() {
  "use strict";
  const GENTLE = 1.18, N = 72, ROUND = 1.15, GAP = 5;   // ROUND: a cloud's reach over its radius. GAP: from there to its label
  // What a place costs: a line that runs into something, groups that touch, a crossing, a line's length; larger dots pay back.
  const CLEAR = 4, APART = 6, KNOT = 40, PULL = 0.08, GROW = 120, HEAT = 80;

  // ---- curves: a chord pushed sideways at one and two thirds, by a share of its length ----
  function shape(a, b, n) {
    let u = new Float32Array(n + 1), v = new Float32Array(n + 1), length = 0;
    for (let i = 0; i <= n; i++) {
      const t = i / n, s = 1 - t, p = 3 * s * s * t, q = 3 * s * t * t;
      u[i] = p / 3 + q * 2 / 3 + t * t * t; v[i] = p * a + q * b;
      if (i) length += Math.hypot(u[i] - u[i - 1], v[i] - v[i - 1]);
    }
    return { a: a, b: b, u: u, v: v, n: n, length: length, side: 0.76 * Math.max(Math.abs(a), Math.abs(b)) };
  }
  function shapes(offsets) {
    const out = [];
    offsets.forEach((a) => { offsets.forEach((b) => { const s = shape(a, b, N); if (s.length <= GENTLE) out.push(s); }); });
    return out;
  }
  const T24 = new Float32Array(25); for (let t24 = 0; t24 <= 24; t24++) T24[t24] = t24 / 24;
  const FEW = [[0, 0], [0.14, 0.14], [-0.14, -0.14], [0.28, 0.28], [-0.28, -0.28], [0.22, -0.22], [-0.22, 0.22]].map((p) => { return shape(p[0], p[1], 24); });
  const MANY = shapes([-0.42, -0.35, -0.28, -0.21, -0.14, -0.07, 0, 0.07, 0.14, 0.21, 0.28, 0.35, 0.42]);

  // How much of a curve lies on a label (worst) or a cloud (worse toward the middle).
  // A block is {x0,y0,x1,y1} and, for a group, also {x,y,r}.
  function hit(s, x0, y0, x1, y1, o, gap, labelOnly) {
    let dx = x1 - x0, dy = y1 - y0, L = Math.hypot(dx, dy), far = s.side * L + gap, r = labelOnly || !o.r ? 0 : o.r * ROUND + gap, bad = 0, ox = o.x, oy = o.y;
    const left = o.x0 - gap, right = o.x1 + gap, top = o.y0 - gap, foot = o.y1 + gap, low = r ? Math.max(foot, oy + r) : foot;
    if (Math.max(x0, x1) + far < (r ? Math.min(left, ox - r) : left) || Math.min(x0, x1) - far > (r ? Math.max(right, ox + r) : right) || Math.max(y0, y1) + far < top || Math.min(y0, y1) - far > low) return 0;
    let n = s.n, v = s.v, from = 1, to = n - 1, step = n < N && L < 400 ? 2 : 1, rr = r * r;
    if (o.reach) {                                 // only the stretch beside a group
      const mid = ((ox - x0) * dx + (oy - y0) * dy) / (L * L) * n, half = (o.reach + gap) / L * n;
      from = Math.max(1, Math.floor(mid - half)); to = Math.min(to, Math.ceil(mid + half));
    }
    for (let i = from; i <= to; i += step) {
      const u = i / n, x = x0 + u * dx - v[i] * dy, y = y0 + u * dy + v[i] * dx;
      if (y < top || y > low) continue;
      if (x > left && x < right && y < foot) bad += 8;
      else if (r) { const ex = x - ox, ey = y - oy, d = ex * ex + ey * ey; if (d < rr) bad += 1 + 2 * (1 - Math.sqrt(d) / r); }
    }
    return bad * step * L / n / 16;
  }

  // hit() for every FEW shape at once: the line's length and step are shared.
  function hitAll(x0, y0, x1, y1, L, o, gap, labelOnly, out, base, stride, add) {
    const dx = x1 - x0, dy = y1 - y0, r = labelOnly || !o.r ? 0 : o.r * ROUND + gap, ox = o.x, oy = o.y;
    const left = o.x0 - gap, right = o.x1 + gap, top = o.y0 - gap, foot = o.y1 + gap, low = r ? Math.max(foot, oy + r) : foot, n = 24;
    let from = 1, to = n - 1, step = L < 400 ? 2 : 1, rr = r * r, mid, half;
    if (o.reach) {
      mid = ((ox - x0) * dx + (oy - y0) * dy) / (L * L) * n; half = (o.reach + gap) / L * n;
      from = Math.max(1, Math.floor(mid - half)); to = Math.min(to, Math.ceil(mid + half));
    }
    const maxx = Math.max(x0, x1), minx = Math.min(x0, x1), maxy = Math.max(y0, y1), miny = Math.min(y0, y1);
    for (let k = 0; k < FEW.length; k++) {
      let s = FEW[k], far = s.side * L + gap, bad = 0, v = s.v;
      if (!(maxx + far < (r ? Math.min(left, ox - r) : left) || minx - far > (r ? Math.max(right, ox + r) : right) || maxy + far < top || miny - far > low)) {
        if (!r) {
          for (let i = from; i <= to; i += step) {
            const u = T24[i], x = x0 + u * dx - v[i] * dy, y = y0 + u * dy + v[i] * dx;
            if (y >= top && y <= low && x > left && x < right && y < foot) bad += 8;
          }
        } else for (let i = from; i <= to; i += step) {
          const u = T24[i], x = x0 + u * dx - v[i] * dy, y = y0 + u * dy + v[i] * dx;
          if (y < top || y > low) continue;
          if (x > left && x < right && y < foot) bad += 8;
          else { const ex = x - ox, ey = y - oy, d = ex * ex + ey * ey; if (d < rr) bad += 1 + 2 * (1 - Math.sqrt(d) / r); }
        }
      }
      const val = bad * step * L / n / 16, idx = base + k * stride;
      if (add) out[idx] += val; else out[idx] = val;
    }
  }
  // A line should come down onto its label or channel, not slide in from the side.
  function flat(s, dx, dy) {
    const x = dx / 3 + s.b * dy, y = dy / 3 - s.b * dx;
    return 8 * Math.max(0, 0.6 - y / Math.hypot(x, y));
  }

  // ---- places ----
  function rng(seed) {
    return function () {
      seed = (seed + 0x6D2B79F5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  // A group's label sits on top of its cloud; (x, y) is the middle of the cloud.
  function stand(g, x, y) {
    g.x = x; g.y = y; g.x0 = x - g.lw / 2; g.x1 = x + g.lw / 2; g.y1 = y - g.r * ROUND - GAP; g.y0 = g.y1 - g.lh;
  }
  function labelOverlap(a, b, pad) {
    const ox = Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0) + pad, oy = Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0) + pad / 2;
    return ox > 0 && oy > 0 ? Math.min(ox, oy) : 0;
  }
  // Scaled and period-specific clouds can bring previously separate labels together.
  // Keep the cloud anchors fixed and try the nearest free edges of occupied boxes.
  function separateLabels(groups, box, blocks) {
    const taken = blocks.filter(b => b.solid);
    for (const g of groups) {
      const xs = [g.x0], ys = [g.y0];
      for (const b of taken) {
        xs.push(b.x0 - g.lw - 4, b.x1 + 4);
        ys.push(b.y0 - g.lh - 3, b.y1 + 3);
      }
      let best = Infinity, spot;
      for (const x of xs) {
        const x0 = Math.max(box.x0, Math.min(x, box.x1 - g.lw));
        for (const y of ys) {
          const y0 = Math.max(box.y0, Math.min(y, box.y1 - g.lh));
          const distance = (x0 - g.x0) ** 2 + (y0 - g.y0) ** 2;
          if (distance >= best) continue;
          const rect = { x0, y0, x1: x0 + g.lw, y1: y0 + g.lh };
          if (taken.some(b => labelOverlap(rect, b, 2))) continue;
          best = distance;
          spot = rect;
        }
      }
      if (spot) Object.assign(g, spot);
      g.labelX = (g.x0 + g.x1) / 2;
      taken.push(g);
    }
  }
  // How far a group reaches into a fixed box that groups must keep off.
  function bump(g, b, pad) {
    return 2 * (labelOverlap(g, b, pad) + Math.max(0, g.r * ROUND + pad / 2 - away(g.x, g.y, b)));
  }
  // How far two groups reach into each other: clouds, labels, and each cloud into the other's label.
  function push(a, b, pad) {
    let ra = a.r * ROUND, rb = b.r * ROUND, n = Math.max(0, ra + rb + pad - Math.hypot(a.x - b.x, a.y - b.y));
    n += labelOverlap(a, b, pad);
    return n + Math.max(0, rb + pad / 2 - away(b.x, b.y, a)) + Math.max(0, ra + pad / 2 - away(a.x, a.y, b));
  }

  // groups [{lw,lh,n}], lines [{g: index, down, x, y, w, need, seen}], blocks: fixed boxes that lines miss,
  // and groups too where solid; opts {seed, pad, turns, area, radius(n, area)}. A line with need < 1 only
  // pulls; the others also want a clear run and no crossings (seen: how much a crossing of it matters).
  // The clouds start at opts.area per dot and grow as far as there is room.
  // From nothing, a try ends with the cost of the shown lines as drawn (tangle), on a map of opts.size.
  // From places that are about right (opts.from), only the last quarter of the cooling is left to do.
  // A generator, so the work can be done in slices; returns {cost, crowd, area, at: [[x,y]]}.
  function* place(groups, lines, blocks, box, opts) {
    let G = groups.length, K = FEW.length, rand = rng(opts.seed), pad = opts.pad, turns = opts.turns, area = opts.area;
    const solid = blocks.filter((b) => { return b.solid; }), held = groups.map(() => { return []; }), main = lines.filter((l) => { return l.need >= 1; });
    function clamp(g, x, y) {
      const half = Math.max(g.lw / 2, g.r * 1.2);
      stand(g, Math.max(box.x0 + half, Math.min(box.x1 - half, x)), Math.max(box.y0 + g.lh + g.r * ROUND + GAP, Math.min(box.y1 - g.r * ROUND, y)));
    }
    function size(g) { g.r = opts.radius(g.n, area); g.reach = Math.hypot(g.lw / 2, g.r * ROUND + g.lh + GAP); }
    function set(l) {
      const g = groups[l.g];
      if (l.down) { l.x0 = g.x; l.y0 = g.y; l.x1 = l.x; l.y1 = l.y; } else { l.x0 = l.x; l.y0 = l.y; l.x1 = g.x; l.y1 = g.y0 - 1; }
      l.L = Math.hypot(l.x1 - l.x0, l.y1 - l.y0);
    }
    // Per line: what each curve runs into, group by group (at) and in all (sum); next, more and then hold a try.
    lines.forEach((l) => { held[l.g].push(l); });
    main.forEach((l) => { l.at = new Float32Array(K * G); l.next = new Float32Array(K * G); l.sum = new Float32Array(K); l.more = new Float32Array(K); });
    function column(l, o) {                        // into next; true if it changes anything
      let g = groups[o], own = o === l.g, dx = l.x1 - l.x0, dy = l.y1 - l.y0, u = Math.max(0, Math.min(1, ((g.x - l.x0) * dx + (g.y - l.y0) * dy) / (l.L * l.L))), any = false;
      const close = Math.hypot(g.x - l.x0 - u * dx, g.y - l.y0 - u * dy) < 0.22 * l.L + g.reach + l.w && !(own && !l.down);
      if (close) hitAll(l.x0, l.y0, l.x1, l.y1, l.L, g, l.w / 2 + 3, own, l.next, o, G, false);
      for (let k = 0; k < FEW.length; k++) { const i = k * G + o, v = close ? l.next[i] : (l.next[i] = 0); any = any || v !== l.at[i]; }
      return any;
    }
    function price(l) { return l.need * ((l.need < 1 ? 0 : CLEAR * Math.min.apply(null, l.more)) + l.L * PULL); }
    function whole(l) {                            // a line whose own group moved
      set(l);
      if (l.need >= 1) {
        let far = 0.22 * l.L + l.w, x0 = Math.min(l.x0, l.x1) - far, x1 = Math.max(l.x0, l.x1) + far, y0 = Math.min(l.y0, l.y1) - far, y1 = Math.max(l.y0, l.y1) + far, k, o;
        for (k = 0; k < K; k++) l.more[k] = (FEW[k].length - 1) * 6 + flat(FEW[k], l.x1 - l.x0, l.y1 - l.y0) * (l.down ? 0.5 : 1);
        for (o = 0; o < G; o++) { column(l, o); for (k = 0; k < K; k++) l.more[k] += l.next[k * G + o]; }
        blocks.forEach((b) => { if (b.to !== l.to && b.x0 < x1 && b.x1 > x0 && b.y0 < y1 && b.y1 > y0) hitAll(l.x0, l.y0, l.x1, l.y1, l.L, b, l.w / 2 + 1, false, l.more, 0, 1, true); });
      }
      return (l.then = price(l));
    }
    function hold(l) { l.now = l.then; if (l.need >= 1) { const t = l.at; l.at = l.next; l.next = t; l.sum.set(l.more); } }
    function knots(list) {                         // crossings of these lines with all others; a pair inside the list counts once
      let n = 0;
      list.forEach((a, i) => {
        if (a.need >= 1) main.forEach((b) => { const j = list.indexOf(b); if ((j < 0 || j > i) && crosses(a, b)) n += Math.min(a.seen, b.seen); });
      });
      return n * KNOT;
    }
    function walls(g) { let n = 0; for (let k = 0; k < solid.length; k++) n += bump(g, solid[k], pad); return n; }
    function crowd(i, but) { let n = walls(groups[i]); for (let k = 0; k < G; k++) if (k !== i && k !== but) n += push(groups[i], groups[k], pad); return n; }
    function all() {                               // everything from the start: {cost, crowd}
      let c = 0, t = 0;
      lines.forEach((l) => { t += whole(l); });
      groups.forEach((g, i) => { c += (crowd(i) + walls(g)) / 2; });
      return { cost: t + knots(main) + c * APART - GROW * Math.sqrt(area), crowd: c };
    }
    function keep() { if (!best || cost < best.cost) best = { cost: cost, crowd: packed, area: area, at: groups.map((g) => { return [g.x, g.y]; }) }; }

    groups.forEach((g, i) => { const p = opts.from ? opts.from[i] : [box.x0 + rand() * (box.x1 - box.x0), box.y0 + rand() * (box.y1 - box.y0)]; size(g); clamp(g, p[0], p[1]); });
    let got = all(), cost = got.cost, packed = got.crowd, best = null, i, j, was;
    lines.forEach(hold); keep();
    for (let turn = opts.from ? Math.round(0.75 * turns) : 0; turn < turns; turn++) {
      const heat = HEAT * Math.pow(0.004, turn / turns), reach = 0.03 + 0.4 * Math.sqrt(1 - turn / turns), most = cost - heat * Math.log(rand() + 1e-9);
      if (turn % 32 === 31) yield;
      if (turn % 64 === 63) {                      // all clouds a little larger or smaller
        const old = area; was = groups.map((g) => { return [g.x, g.y]; });
        area *= 1 + (rand() - 0.4) * 0.14; groups.forEach((g) => { size(g); clamp(g, g.x, g.y); }); got = all();
        if (got.cost < most) { cost = got.cost; packed = got.crowd; lines.forEach(hold); keep(); }
        else { area = old; groups.forEach((g, i) => { size(g); stand(g, was[i][0], was[i][1]); }); lines.forEach(set); }
        continue;
      }
      i = Math.floor(rand() * G); j = rand() < 0.25 ? Math.floor(rand() * G) : -1;
      if (j === i) continue;
      let a = groups[i], b = groups[j], mine = b ? held[i].concat(held[j]) : held[i], tight = packed - crowd(i) - (b ? crowd(j, i) : 0), total = cost - packed * APART - knots(mine);
      mine.forEach((l) => { total -= l.now; });
      was = [a.x, a.y];
      if (b) { was.push(b.x, b.y); clamp(b, a.x, a.y); clamp(a, was[2], was[3]); }
      else clamp(a, a.x + (rand() - 0.5) * (box.x1 - box.x0) * reach, a.y + (rand() - 0.5) * (box.y1 - box.y0) * reach);
      tight += crowd(i) + (b ? crowd(j, i) : 0); mine.forEach(set); total += tight * APART + knots(mine);
      const changed = [], fits = total - main.reduce((n, l) => { return n + (mine.indexOf(l) < 0 ? l.now : 0); }, 0) < most;
      if (fits) {                                  // else too crowded or knotted already, whatever its lines cost
        mine.forEach((l) => { total += whole(l); });
        main.forEach((l) => {                // the other lines: only where a moved group was or is in the way
          if (mine.indexOf(l) >= 0) return;
          const ci = column(l, i), cj = b && column(l, j);
          if (!ci && !cj) return;
          for (let k = 0; k < K; k++) l.more[k] = l.sum[k] + (ci ? l.next[k * G + i] - l.at[k * G + i] : 0) + (cj ? l.next[k * G + j] - l.at[k * G + j] : 0);
          l.then = price(l); total += l.then - l.now; changed.push(l);
        });
      }
      if (fits && total < most) {
        cost = total; packed = tight; mine.forEach(hold);
        changed.forEach((l) => { l.now = l.then; l.sum.set(l.more); for (let k = 0; k < K; k++) { l.at[k * G + i] = l.next[k * G + i]; if (b) l.at[k * G + j] = l.next[k * G + j]; } });
        keep();
      } else { stand(a, was[0], was[1]); if (b) stand(b, was[2], was[3]); mine.forEach(set); }
    }
    area = best.area; groups.forEach((g, i) => { size(g); stand(g, best.at[i][0], best.at[i][1]); }); main.forEach(set);
    if (!opts.from || opts.score) best.cost += yield* tangle(main.filter((l) => { return l.seen === 1; }).sort((a, b) => { return b.w - a.w; }), groups, blocks, opts.size);
    return best;
  }
  // Do two lines cross, taken as straight? Lines that share an end do not.
  function crosses(a, b) {
    return a.g !== b.g && a.to !== b.to && (a.down || b.down) && meet(a.x0, a.y0, a.x1, a.y1, b.x0, b.y0, b.x1, b.y1);
  }
  function meet(x0, y0, x1, y1, x2, y2, x3, y3) {
    const ax = x1 - x0, ay = y1 - y0, bx = x3 - x2, by = y3 - y2;
    return (ax * (y2 - y0) - ay * (x2 - x0)) * (ax * (y3 - y0) - ay * (x3 - x0)) < 0 && (bx * (y0 - y2) - by * (x0 - x2)) * (bx * (y1 - y2) - by * (x1 - x2)) < 0;
  }
  // What a guess from straight lines misses: how often the drawn lines cross, how far they run over
  // clouds that are not their own, and how long the worst way round is.
  function* tangle(lines, groups, blocks, size) {
    let done = [], bad = 0, worst = 1.15;
    for (let i = 0; i < lines.length; i++) {
      const l = lines[i], g = groups[l.g], p = l.p = lay(l, groups, blocks, [g], done, size).p;
      let length = 0, over = 0;
      for (let k = 2; k <= N; k += 2) {
        const x = p[k][0], y = p[k][1], x0 = p[k - 2][0], y0 = p[k - 2][1], step = Math.hypot(x - x0, y - y0);
        length += step;
        groups.forEach((o) => { if (o !== g && Math.hypot(x - o.x, y - o.y) < o.r * ROUND) over += step; });
        if (Math.hypot(x - g.x, y - g.y) > g.r) done.forEach((o) => { for (let m = 2; m <= N; m += 2) if (meet(x0, y0, x, y, o.p[m - 2][0], o.p[m - 2][1], o.p[m][0], o.p[m][1])) bad += KNOT; });
      }
      bad += 1.2 * over; worst = Math.max(worst, length / l.L); done.push(l);
      yield;
    }
    return bad + 150 * (worst - 1.15);
  }

  // ---- one line: the clearest gentle curve, kept apart from lines already drawn ----
  // l {x0,y0,x1,y1,w}; own = the groups it belongs to (only their labels are missed). size {w,h} is the map's.
  // Returns {d, p, cut}: the path, N + 1 points along it, and how much of a label it had to cross.
  function lay(l, groups, blocks, own, drawn, size, roundClouds) {
    const gap = l.w / 2 + 5, L = Math.hypot(l.x1 - l.x0, l.y1 - l.y0), list = MANY.map((s) => {
      let hits = 0, cut = 0;                       // clouds, and what a line may never cross
      groups.forEach((o) => {
        if (own.indexOf(o) < 0) hits += hit(s, l.x0, l.y0, l.x1, l.y1, o, gap);
        cut += hit(s, l.x0, l.y0, l.x1, l.y1, o, l.down || own.indexOf(o) < 0 ? gap : l.w / 2 + 1, true);
      });
      blocks.forEach((o) => { if (!o.to || o.to !== l.to) cut += hit(s, l.x0, l.y0, l.x1, l.y1, o, gap); });
      return { s: s, cut: cut, bad: hits * 20 + cut * 200 + (s.length - 1) * 5 + Math.abs(s.a - s.b) * 0.2 + flat(s, l.x1 - l.x0, l.y1 - l.y0) * (l.down ? 0.5 : 1) };
    }).sort((a, b) => { return a.bad - b.bad; }).slice(0, 14);
    list.forEach((c) => {
      c.p = points(c.s, l);
      drawn.forEach((o) => {                 // running beside another line, away from an end they share
        for (let i = 4; i < N; i += 2) {
          const x = c.p[i][0], y = c.p[i][1], near = 7 + (l.w + o.w) / 2;
          if ((l.x0 === o.x0 && l.y0 === o.y0 && i < N * 0.28) || (l.x1 === o.x1 && l.y1 === o.y1 && i > N * 0.78)) continue;
          for (let k = 0; k <= N; k += 2) if (Math.abs(o.p[k][0] - x) < near && Math.abs(o.p[k][1] - y) < near) { c.bad += 0.24 * L / N / 8; break; }
        }
      });
    });
    const c = list.reduce((a, b) => { return b.bad < a.bad ? b : a; }), dx = l.x1 - l.x0, dy = l.y1 - l.y0;
    const was = roundClouds ? overlap(c.p, groups, own) : 0, alt = was > 0 && route(l, groups, blocks, own, size, true);
    if (alt && !alt.cut && overlap(alt.p, groups, own) <= was / 2 && long(alt.p) <= 1.2 * L) return alt;
    const round = c.cut > 0 && route(l, groups, blocks, own, size);
    if (round) return round;
    const f = function (u, v) { return (l.x0 + u * dx - v * dy).toFixed(1) + " " + (l.y0 + u * dy + v * dx).toFixed(1); };
    return { d: "M" + f(0, 0) + "C" + f(1 / 3, c.s.a) + " " + f(2 / 3, c.s.b) + " " + f(1, 0), p: c.p, cut: c.cut, over: was };
  }
  function points(s, l) {
    const out = [], dx = l.x1 - l.x0, dy = l.y1 - l.y0;
    for (let i = 0; i <= N; i++) out.push([l.x0 + s.u[i] * dx - s.v[i] * dy, l.y0 + s.u[i] * dy + s.v[i] * dx]);
    return out;
  }

  // ---- the way round: cheapest path on a grid past every label, then pulled tight like a string ----
  function route(l, groups, blocks, own, size, clear) {
    const walls = groups.map((g) => { return { x0: g.x0, y0: g.y0, x1: g.x1, y1: g.y1, own: own.indexOf(g) >= 0 }; })
      .concat(blocks.filter((b) => { return !b.to || b.to !== l.to; }));
    let clouds = groups.filter((g) => { return own.indexOf(g) < 0; }), least = l.w / 2 + 2, best = null, raw;
    // The widest berth that still leaves a way through, and as much smoothing as it can take.
    // When that way is a long one, a tighter berth that is much shorter wins.
    [[14, 6], [14, 1], [9, 6], [9, 1], [5, 2], [5, 0], [2, 0]].some((t) => {
      const gap = l.w / 2 + t[0];
      if (!raw || t[0] !== raw.berth) { raw = search(l, walls, clouds, gap, size, clear) || []; raw.berth = t[0]; }
      if (!raw.length || raw.done || (best && !best.cut && long(raw) > best.far)) return false;
      const p = pull(raw, walls, gap, l, 260 - t[1], clear ? clouds : null), far = long(p);
      const cut = p.reduce((n, q, i) => {      // at each point after the start, and halfway to the next
        const o = p[i + 1] || q, x = (q[0] + o[0]) / 2, y = (q[1] + o[1]) / 2;
        return n + (i && walls.some((b) => {
          return away(q[0], q[1], b) < Math.min(least, berth(q[0], q[1], b, least, l)) || away(x, y, b) < Math.min(least, berth(x, y, b, least, l));
        }) ? 1 : 0);
      }, 0);
      const over = clear ? overlap(p, clouds, []) : 0;
      raw.done = !cut;
      if (!best || cut < best.cut || (cut === best.cut && (clear ? over < best.over || (over === best.over && far < 0.85 * best.far) : far < 0.85 * best.far))) best = { cut: cut, p: p, far: far, over: over };
      return !best.cut && (!clear || best.over === 0) && best.far < 1.2 * Math.hypot(l.x1 - l.x0, l.y1 - l.y0);
    });
    if (!best) return null;
    let p = best.p, at = function (x, y) { return x.toFixed(1) + " " + y.toFixed(1); }, d = "M" + at(p[0][0], p[0][1]);
    for (let i = 1; i < p.length - 1; i++) d += "Q" + at(p[i][0], p[i][1]) + " " + at((p[i][0] + p[i + 1][0]) / 2, (p[i][1] + p[i + 1][1]) / 2);
    return { d: d + "L" + at(l.x1, l.y1), p: p, cut: best.cut, over: clear ? best.over : overlap(p, clouds, []) };
  }
  function long(p) { return p.reduce((n, q, i) => { return i ? n + Math.hypot(q[0] - p[i - 1][0], q[1] - p[i - 1][1]) : 0; }, 0); }
  // How much of a path lies inside clouds other than its own.
  function overlap(p, groups, own) {
    let bad = 0;
    for (let i = 1; i < p.length; i++) {
      const x0 = p[i - 1][0], y0 = p[i - 1][1], x1 = p[i][0], y1 = p[i][1], len = Math.hypot(x1 - x0, y1 - y0), steps = Math.max(1, Math.ceil(len / 4));
      for (let j = 0; j < steps; j++) {
        const u = (j + 0.5) / steps, x = x0 + (x1 - x0) * u, y = y0 + (y1 - y0) * u;
        for (let k = 0; k < groups.length; k++) {
          const o = groups[k];
          if (own.indexOf(o) >= 0) continue;
          if (Math.hypot(x - o.x, y - o.y) < o.r * ROUND) { bad += len / steps; break; }
        }
      }
    }
    return bad;
  }
  // Distance from a point to a box, 0 inside.
  function away(x, y, b) { return Math.hypot(Math.max(b.x0 - x, 0, x - b.x1), Math.max(b.y0 - y, 0, y - b.y1)); }
  // The berth a box gets: none at the map's edge, and at the line's own label less toward the line's ends.
  function berth(x, y, b, gap, l) {
    if (b.x1 - b.x0 > 1e3) return 1;
    return b.own ? Math.min(gap, 0.7 * Math.min(Math.hypot(x - l.x0, y - l.y0), Math.hypot(x - l.x1, y - l.y1))) : gap;
  }

  function search(l, walls, clouds, gap, size, clear) {
    const cell = 7, cols = Math.ceil(size.w / cell) + 1, rows = Math.ceil(size.h / cell) + 1, count = cols * rows;
    const price = new Float32Array(count).fill(1), cost = new Float32Array(count).fill(Infinity), from = new Int32Array(count).fill(-1);
    const id = function (x, y) { return Math.round(y / cell) * cols + Math.round(x / cell); }, start = id(l.x0, l.y0), goal = id(l.x1, l.y1);
    function over(x0, y0, x1, y1, f) {             // each cell of the grid inside a box
      for (let r = Math.max(0, Math.floor(y0 / cell)); r <= Math.min(rows - 1, Math.ceil(y1 / cell)); r++)
        for (let c = Math.max(0, Math.floor(x0 / cell)); c <= Math.min(cols - 1, Math.ceil(x1 / cell)); c++) f(r * cols + c, c * cell, r * cell);
    }
    clouds.forEach((g) => {
      const R = g.r * ROUND;
      over(g.x - R, g.y - R, g.x + R, g.y + R, (i, x, y) => { const far = Math.hypot(x - g.x, y - g.y) / R; if (far < 1) price[i] += clear ? 80 : 2.5 - far; });
    });
    walls.forEach((b) => {
      over(b.x0 - gap, b.y0 - gap, b.x1 + gap, b.y1 + gap, (i, x, y) => { const far = away(x, y, b); if (!far || far < berth(x, y, b, gap, l)) price[i] = Infinity; });
    });
    price[start] = price[goal] = 1;
    const hf = [], hn = [];
    function push(n, f) {
      let k = hf.length;
      hf.push(f); hn.push(n);
      while (k) {
        const up = (k - 1) >> 1;
        if (hf[up] <= f) break;
        hf[k] = hf[up]; hn[k] = hn[up];
        k = up;
      }
      hf[k] = f; hn[k] = n;
    }
    function pop() {
      let top = hn[0], ef = hf.pop(), en = hn.pop(), k = 0, len = hf.length;
      if (len) for (;;) {
        let c = 2 * k + 1;
        if (c + 1 < len && hf[c + 1] < hf[c]) c++;
        if (c >= len || hf[c] >= ef) { hf[k] = ef; hn[k] = en; break; }
        hf[k] = hf[c]; hn[k] = hn[c]; k = c;
      }
      return top;
    }
    const left = function (n) { return Math.hypot(n % cols - goal % cols, Math.floor(n / cols) - Math.floor(goal / cols)); }, done = new Uint8Array(count);
    cost[start] = 0; push(start, left(start));
    let n;
    while (hf.length) {
      n = pop();
      if (n === goal) break;
      if (done[n]) continue;
      done[n] = 1;
      for (let dy = -1; dy < 2; dy++) for (let dx = -1; dx < 2; dx++) {
        const c = n % cols + dx, r = Math.floor(n / cols) + dy, m = r * cols + c;
        if (c < 0 || r < 0 || c >= cols || r >= rows || done[m]) continue;
        const next = cost[n] + price[m] * Math.hypot(dx, dy);
        if (next < cost[m]) { cost[m] = next; from[m] = n; push(m, next + left(m)); }
      }
    }
    if (from[goal] < 0) return null;
    const path = [[l.x1, l.y1]];
    for (n = from[goal]; n !== start && n >= 0; n = from[n]) path.push([n % cols * cell, Math.floor(n / cols) * cell]);
    return path.concat([[l.x0, l.y0]]).reverse();
  }

  function pull(path, walls, gap, l, loose, clouds) {
    let total = long(path), p = [], k = 1, gone = 0, i, turn;
    for (i = 0; i <= N; i++) {                 // evenly spaced points
      const want = total * i / N;
      let step;
      while (k < path.length - 1 && gone + (step = Math.hypot(path[k][0] - path[k - 1][0], path[k][1] - path[k - 1][1])) < want) { gone += step; k++; }
      step = Math.hypot(path[k][0] - path[k - 1][0], path[k][1] - path[k - 1][1]) || 1;
      const u = Math.min(1, (want - gone) / step);
      p.push([path[k - 1][0] + (path[k][0] - path[k - 1][0]) * u, path[k - 1][1] + (path[k][1] - path[k - 1][1]) * u]);
    }
    const near = walls.filter((b) => { return p.some((q) => { return away(q[0], q[1], b) < gap + 60; }); });
    for (turn = 0; turn < 260; turn++) for (i = 1; i < N; i++) {
      let q = p[i], x = q[0] += 0.9 * ((p[i - 1][0] + p[i + 1][0]) / 2 - q[0]), y = q[1] += 0.9 * ((p[i - 1][1] + p[i + 1][1]) / 2 - q[1]);
      if (turn < loose) for (let j = 0, b; (b = near[j]); j++) if (x > b.x0 - gap && x < b.x1 + gap && y > b.y0 - gap && y < b.y1 + gap) {
        shove(q, b, berth(x, y, b, gap, l)); x = q[0]; y = q[1];
      }
      if (clouds) for (let c = 0; c < clouds.length; c++) {
        let o = clouds[c], ox = x - o.x, oy = y - o.y, d = Math.hypot(ox, oy), rr = o.r * ROUND + 1;
        if (d < rr) { if (!d) { ox = 1; oy = 0; d = 1; } q[0] = x = o.x + ox / d * rr; q[1] = y = o.y + oy / d * rr; }
      }
    }
    return p;
  }
  function shove(q, b, gap) {                      // out of a box, by the nearest way
    const x = Math.max(b.x0, Math.min(b.x1, q[0])), y = Math.max(b.y0, Math.min(b.y1, q[1])), far = Math.hypot(q[0] - x, q[1] - y);
    if (far >= gap) return;
    if (far) { q[0] = x + (q[0] - x) / far * gap; q[1] = y + (q[1] - y) / far * gap; return; }
    const sides = [q[0] - b.x0, b.x1 - q[0], q[1] - b.y0, b.y1 - q[1]], k = sides.indexOf(Math.min.apply(null, sides));
    if (k < 2) q[0] = k ? b.x1 + gap : b.x0 - gap; else q[1] = k > 2 ? b.y1 + gap : b.y0 - gap;
  }

  return { rng: rng, stand: stand, separateLabels: separateLabels, place: place, lay: lay, ROUND: ROUND };
}
