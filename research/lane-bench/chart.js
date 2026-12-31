// Bubble chart and verdict table for the lane bench, drawn from data.json at run time.
// No library: plain SVG, flat fills from the Field Lab tokens, and a dashed Pareto line.

const NS = "http://www.w3.org/2000/svg";
const KIND_LABEL = { plan: "Plan", free: "Free", "pay as you go": "Pay as you go", "trial credit": "Trial credit" };
const KIND_COLOUR = { plan: "var(--chart-1)", free: "var(--chart-3)", "pay as you go": "var(--chart-2)", "trial credit": "var(--chart-4)" };
const METRIC = {
  good_jobs_per_running_hour: { axis: "good jobs per running hour", speed: "good jobs per running hour" },
  write_tps: { axis: "writing tokens per second", speed: "writing tokens per second" },
  tokens_per_s: { axis: "whole-reply tokens per second", speed: "whole-reply tokens per second" }
};

const host = document.getElementById("lane-chart");
const speedHost = document.getElementById("speed-chart");
const legend = document.getElementById("chart-legend");
const speedLegend = document.getElementById("speed-legend");
const names = document.getElementById("chart-names");
const tbody = document.getElementById("verdict-body");
const settingsBody = document.getElementById("settings-body");
const notes = document.getElementById("method-notes");
const buttons = [...document.querySelectorAll("[data-metric]")];
const signal = new AbortController().signal;

let data = null;
let metric = "good_jobs_per_running_hour";
let lastWidth = 0;

const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
const fmt = (value, digits = 1) => value === null || value === undefined
  ? ""
  : Number(value).toLocaleString("en-US", { maximumFractionDigits: digits });
// Three significant digits, so 0.068 and 187.81 cents both read well everywhere on the page.
const costText = (value) => value === null ? "not recorded" : value === 0 ? "free"
  : `${value.toLocaleString("en-US", { maximumSignificantDigits: 3 })}¢`;
// A plan whose readings do not cover the window has only a lowest possible cost.
const atLeast = (row, value) => row.cost_basis === "floor" && value ? `at least ${costText(value)}` : costText(value);
const goodCostText = (row) => atLeast(row, row.cents_per_good_job);
const landedCostText = (row) => row.build_lands ? atLeast(row, row.cents_per_landed_build) : "none landed";
const typeText = (row) => `${KIND_LABEL[row.kind] ?? row.kind}${row.cost_basis === "even" ? ", if it lasts the month" : ""}`;
const listed = (rows) => new Intl.ListFormat("en", { type: "conjunction" }).format(rows.map((row) => row.provider)).replace(/, and /, " and ");
// Known costs first, then plans with only a lowest possible cost, then providers with none.
const costRank = (row) => row.cents_per_landed_build === null ? 2 : row.cost_basis === "floor" ? 1 : 0;
const byLandedCost = (a, b) => costRank(a) - costRank(b) || (a.cents_per_landed_build ?? Infinity) - (b.cents_per_landed_build ?? Infinity) || 0;

const SVG_STYLE = new Set(["fill", "stroke", "font-family"]);
const svgEl = (tag, attrs, parent) => {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (SVG_STYLE.has(key)) node.style.setProperty(key, value);
    else node.setAttribute(key, value);
  }
  if (parent) parent.append(node);
  return node;
};

const measureCtx = document.createElement("canvas").getContext("2d");
const textWidth = (text, size) => {
  if (!measureCtx) return text.length * size * 0.56;
  measureCtx.font = `500 ${size}px "Hanken Grotesk", "Helvetica Neue", Arial, sans-serif`;
  return measureCtx.measureText(text).width;
};

// A nice top and step for four to six horizontal grid lines.
const niceScale = (rawTop, ticks = 5) => {
  const rough = rawTop / ticks;
  const magnitude = 10 ** Math.floor(Math.log10(rough));
  const norm = rough / magnitude;
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * magnitude;
  return { top: Math.ceil(rawTop / step) * step, step };
};

const boxOf = (candidate, width, size) => {
  const left = candidate.anchor === "start" ? candidate.x
    : candidate.anchor === "end" ? candidate.x - width : candidate.x - width / 2;
  return { left, right: left + width, top: candidate.y - size + 1, bottom: candidate.y + 3 };
};
const hit = (a, b, pad = 2) =>
  !(a.right + pad <= b.left || b.right + pad <= a.left || a.bottom + pad <= b.top || b.bottom + pad <= a.top);

// Whether the segment from a to b passes through the box.
const crosses = (box, a, b, pad = 3) => {
  let from = 0, to = 1;
  for (const [start, delta, low, high] of [
    [a.cx, b.cx - a.cx, box.left - pad, box.right + pad],
    [a.cy, b.cy - a.cy, box.top - pad, box.bottom + pad]
  ]) {
    if (!delta) {
      if (start < low || start > high) return false;
      continue;
    }
    const [near, far] = [(low - start) / delta, (high - start) / delta].sort((x, y) => x - y);
    from = Math.max(from, near);
    to = Math.min(to, far);
  }
  return from <= to;
};

const drawLegend = () => {
  legend.replaceChildren();
  for (const kind of ["plan", "pay as you go", "trial credit", "free"]) {
    const item = document.createElement("span");
    const swatch = document.createElement("i");
    swatch.style.background = KIND_COLOUR[kind];
    swatch.setAttribute("aria-hidden", "true");
    item.append(swatch, document.createTextNode(KIND_LABEL[kind]));
    legend.append(item);
  }
};

const drawChart = (d) => {
  const width = Math.max(280, Math.round(host.clientWidth || 320));
  const height = Math.round(clamp(width * 0.66, 300, 460));
  const L = 46, R = 16, T = 30, B = 54;
  const plotW = width - L - R;
  const plotH = height - T - B;
  const valueOf = (row) => row[metric] ?? null;

  const rows = d.rows.filter((row) => row.cents_per_good_job !== null);
  const shown = rows.filter((row) => valueOf(row) !== null);
  const freeRows = shown.filter((row) => row.cents_per_good_job === 0)
    .sort((a, b) => valueOf(b) - valueOf(a));
  const paidRows = shown.filter((row) => row.cents_per_good_job > 0);

  const { top: yTop, step } = niceScale(Math.max(...shown.map(valueOf)) * 1.06);
  const yFor = (value) => T + plotH * (1 - value / yTop);

  const costs = paidRows.map((row) => row.cents_per_good_job);
  const logLo = Math.log10(Math.min(...costs) * 0.8);
  const logHi = Math.log10(Math.max(...costs) * 1.25);
  const maxJobs = Math.max(...shown.map((row) => row.good_jobs));
  const rmax = clamp(plotW * 0.055, 8, 24);
  const radius = (jobs) => Math.max(3.5, rmax * Math.sqrt(jobs / maxJobs));

  const free = freeRows.map((row) => ({ row, rad: radius(row.good_jobs) }));
  const gap = 5;
  const freeNeed = free.reduce((sum, item) => sum + 2 * item.rad, 0) + gap * (free.length + 1);
  const freeW = free.length ? Math.min(plotW * 0.34, Math.max(56, freeNeed)) : 0;
  const paidL = L + freeW;
  const paidW = width - R - paidL;

  let cursor = L + gap;
  const freePlaced = free.map((item) => {
    const cx = cursor + item.rad;
    cursor = cx + item.rad + gap;
    return { ...item, cx, cy: yFor(valueOf(item.row)) };
  });
  const paidPlaced = paidRows.map((row) => ({
    row,
    rad: radius(row.good_jobs),
    cx: paidL + ((Math.log10(row.cents_per_good_job) - logLo) / (logHi - logLo)) * paidW,
    cy: yFor(valueOf(row))
  }));
  const placed = [...freePlaced, ...paidPlaced];
  const geometry = new Map(placed.map((item) => [item.row.provider, item]));

  host.replaceChildren();
  const svg = svgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    width,
    height,
    role: "img",
    "aria-label": `Bubble chart of ${shown.length} providers. Horizontal axis: cents per good job, log scale, cheapest left, with free providers in a strip at the far left. Vertical axis: ${METRIC[metric].axis}. Bubble area is good jobs. The dashed line marks providers with a known cost that nothing beats on cost and this speed. A dashed outline means the real cost is higher.`
  }, host);
  svg.style.width = `${width}px`;

  if (freeW) svgEl("rect", { x: L, y: T, width: freeW, height: plotH, fill: "var(--surface-2)", "fill-opacity": ".55" }, svg);
  for (let value = 0; value <= yTop + step / 2; value += step) {
    const y = yFor(value);
    svgEl("line", { x1: L, x2: width - R, y1: y, y2: y, stroke: "var(--hairline)", "stroke-width": "1" }, svg);
    svgEl("text", {
      x: L - 8, y: y + 4, "text-anchor": "end", fill: "var(--ink-2)",
      "font-size": "12", "font-family": "var(--f-mono)"
    }, svg).textContent = fmt(value, 0);
  }

  if (freeW) {
    svgEl("line", { x1: paidL, x2: paidL, y1: T, y2: T + plotH, stroke: "var(--ink-2)", "stroke-width": "1", "stroke-dasharray": "3 3" }, svg);
    svgEl("text", {
      x: L + freeW / 2, y: height - 30, "text-anchor": "middle", fill: "var(--ink-2)",
      "font-size": "12", "font-family": "var(--f-mono)"
    }, svg).textContent = "free";
  }

  for (const tick of [0.1, 1, 10]) {
    if (Math.log10(tick) < logLo || Math.log10(tick) > logHi) continue;
    const x = paidL + ((Math.log10(tick) - logLo) / (logHi - logLo)) * paidW;
    svgEl("line", { x1: x, x2: x, y1: T, y2: T + plotH, stroke: "var(--hairline)", "stroke-width": "1", "stroke-dasharray": "2 4" }, svg);
    svgEl("text", {
      x, y: T + plotH + 18, "text-anchor": "middle", fill: "var(--ink-2)",
      "font-size": "12", "font-family": "var(--f-mono)"
    }, svg).textContent = String(tick);
  }

  svgEl("text", {
    x: L, y: 16, "text-anchor": "start", fill: "var(--ink-2)",
    "font-size": "12", "font-family": "var(--f-mono)"
  }, svg).textContent = METRIC[metric].axis;
  svgEl("text", {
    x: paidL + paidW / 2, y: height - 6, "text-anchor": "middle", fill: "var(--ink-2)",
    "font-size": "12", "font-family": "var(--f-mono)"
  }, svg).textContent = "cents per good job (log scale)";

  // A floor is not a known cost, so those plans neither join the line nor beat anyone on it.
  const costed = shown.filter((row) => row.cost_basis !== "floor");
  const frontier = costed.filter((point) => !costed.some((other) =>
    other !== point
    && other.cents_per_good_job <= point.cents_per_good_job
    && valueOf(other) >= valueOf(point)
    && (other.cents_per_good_job < point.cents_per_good_job || valueOf(other) > valueOf(point))
  )).map((row) => geometry.get(row.provider))
    .sort((a, b) => a.row.cents_per_good_job - b.row.cents_per_good_job || a.cx - b.cx);
  if (frontier.length > 1) {
    svgEl("polyline", {
      points: frontier.map((item) => `${item.cx},${item.cy}`).join(" "),
      fill: "none", stroke: "var(--ink)", "stroke-width": "2", "stroke-dasharray": "5 4",
      "stroke-linejoin": "round", "stroke-linecap": "round"
    }, svg);
  }

  const tipFor = (row) => [
    `${row.provider} · ${typeText(row)}`,
    `Good jobs: ${fmt(row.good_jobs, 0)} of ${fmt(row.jobs, 0)} (${fmt(row.success_pct, 0)}%)`,
    `Builds landed: ${fmt(row.build_lands, 0)} of ${fmt(row.build_briefs, 0)}${row.land_pct === null ? "" : ` (${fmt(row.land_pct, 0)}%)`}`,
    `Cost per good job: ${goodCostText(row)}`,
    `Cost per landed build: ${landedCostText(row)}`,
    `Good jobs per running hour: ${fmt(row.good_jobs_per_running_hour)}`,
    `Writing tok/s: ${speedText(row.write_tps, row.speed_route) || "not measured"}`,
    `Whole-reply tok/s: ${speedText(row.tokens_per_s, row.speed_route) || "not measured"}`
  ].join("\n");

  for (const item of placed) {
    const colour = KIND_COLOUR[item.row.kind] ?? "var(--chart-2)";
    const onFrontier = frontier.some((point) => point.row.provider === item.row.provider);
    const circle = svgEl("circle", {
      cx: item.cx, cy: item.cy, r: item.rad, fill: colour, "fill-opacity": ".55",
      stroke: onFrontier ? "var(--ink)" : colour, "stroke-width": onFrontier ? "2" : "1.5",
      tabindex: "0", role: "img", "aria-label": tipFor(item.row).replace(/\n/g, ". "),
      "data-tip": tipFor(item.row)
    }, svg);
    if (item.row.cost_basis === "floor") circle.setAttribute("stroke-dasharray", "3 3");
    circle.style.cursor = "pointer";
  }

  const labelSize = width < 420 ? 12 : 13;
  const labelBoxes = [];
  const unplaced = [];
  for (const item of [...placed].sort((a, b) => b.rad - a.rad)) {
    const text = item.row.provider;
    const textW = textWidth(text, labelSize) + 2;
    const candidates = [
      { x: item.cx + item.rad + 5, y: item.cy + 4, anchor: "start" },
      { x: item.cx - item.rad - 5, y: item.cy + 4, anchor: "end" },
      { x: item.cx, y: item.cy + item.rad + 15, anchor: "middle" },
      { x: item.cx, y: item.cy - item.rad - 7, anchor: "middle" },
      { x: item.cx + item.rad * 0.6, y: item.cy + item.rad + 15, anchor: "start" },
      { x: item.cx - item.rad * 0.6, y: item.cy + item.rad + 15, anchor: "end" },
      { x: item.cx + item.rad * 0.6, y: item.cy - item.rad - 7, anchor: "start" },
      { x: item.cx - item.rad * 0.6, y: item.cy - item.rad - 7, anchor: "end" },
      { x: item.cx + item.rad + 5, y: item.cy - item.rad - 7, anchor: "start" },
      { x: item.cx - item.rad - 5, y: item.cy - item.rad - 7, anchor: "end" }
    ];
    let chosen = null;
    for (const candidate of candidates) {
      const box = boxOf(candidate, textW, labelSize);
      if (box.left < L + 2 || box.right > width - R - 2 || box.top < T + 2 || box.bottom > T + plotH - 2) continue;
      if (labelBoxes.some((placedBox) => hit(box, placedBox))) continue;
      if (frontier.some((point, i) => i && crosses(box, frontier[i - 1], point))) continue;
      if (placed.some((other) => other !== item && hit(box, {
        left: other.cx - other.rad - 2, right: other.cx + other.rad + 2,
        top: other.cy - other.rad - 2, bottom: other.cy + other.rad + 2
      }))) continue;
      chosen = { candidate, box };
      break;
    }
    if (!chosen) {
      unplaced.push(item);
      continue;
    }
    labelBoxes.push(chosen.box);
    const label = svgEl("text", {
      x: chosen.candidate.x, y: chosen.candidate.y, "text-anchor": chosen.candidate.anchor,
      fill: "var(--ink)", "font-size": labelSize, "font-weight": "500",
      "font-family": "var(--f-body)"
    }, svg);
    label.style.paintOrder = "stroke";
    label.style.stroke = "var(--bg)";
    label.style.strokeWidth = "3px";
    label.style.strokeLinejoin = "round";
    label.textContent = text;
  }

  names.replaceChildren();
  if (unplaced.length) {
    const heading = document.createElement("p");
    heading.textContent = "Also on the chart:";
    const list = document.createElement("ul");
    for (const item of unplaced) {
      const line = document.createElement("li");
      const swatch = document.createElement("i");
      swatch.style.background = KIND_COLOUR[item.row.kind] ?? "var(--chart-2)";
      swatch.setAttribute("aria-hidden", "true");
      line.append(swatch, document.createTextNode(item.row.provider));
      list.append(line);
    }
    names.append(heading, list);
  }

  drawLegend();
  lastWidth = width;
};

const dayCount = (d) => Math.round((new Date(d.end) - new Date(d.start)) / 864e5);

// The answer comes from the data, because data.json is rebuilt daily and the pick can change.
const drawAnswer = (d) => {
  // Several providers when the gap between them is within chance: then no single one is named.
  const lowest = d.rows.filter((row) => row.about_lowest).sort(byLandedCost);
  if (!lowest.length) return;
  const kept = d.rows.filter((row) => row.verdict === "Keep");
  const strong = (text) => Object.assign(document.createElement("strong"), { textContent: text });
  const make = (tag, ...parts) => {
    const node = document.createElement(tag);
    node.append(...parts);
    return node;
  };
  const plansOn = (basis) => d.rows.filter((row) => row.cost_basis === basis);
  const range = (key) => {
    const [low, high] = [Math.min, Math.max].map((pick) => costText(pick(...lowest.map((row) => row[key]))));
    return low === high ? low : `${low} to ${high}`;
  };
  const even = lowest.filter((row) => row.cost_basis === "even");
  const answer = make("p", "Among paid providers we keep and could price, ", strong(listed(lowest)), " had the cheapest landed builds. ",
    lowest.length > 1 ? "They are about equal: the gaps are too small to rank them. " : "",
    "A landed build, one we merged, cost ", strong(range("cents_per_landed_build")), ".",
    even.length ? ` For ${listed(even)}, that assumes the plan lasts the month.` : "");
  const terms = make("p", "A good job left usable work, and cost ", strong(range("cents_per_good_job")),
    `. A provider is a service that ran our jobs. Data: ${d.window}.`);
  answer.className = "art-lede";
  document.getElementById("answer").replaceChildren(answer, terms);

  const picks = [], more = [];
  const metered = plansOn("used"), partly = plansOn("floor");
  const plans = [];
  if (metered.length) plans.push(`${listed(metered)} ${metered.length > 1 ? "pay" : "pays"} for allowance used, not ${dayCount(d)} days of a month.`);
  if (partly.length) plans.push(`${listed(partly)} ${partly.length > 1 ? "show" : "shows"} only "at least" costs.`);
  if (plans.length) picks.push(["Plans: ", `A plan is a flat price. ${plans.join(" ")}`]);
  for (const row of partly) more.push([`${row.provider}: `, `our readings miss part of the window. Its cost is ${landedCostText(row)} a landed build.`]);
  const fastest = kept.reduce((best, row) => row.good_jobs_per_running_hour > best.good_jobs_per_running_hour ? row : best);
  picks.push(["Speed: ", `${lowest.map((row) => `${row.provider} did ${fmt(row.good_jobs_per_running_hour)} good jobs per running hour.`).join(" ")}${lowest.includes(fastest)
    ? "" : ` ${fastest.provider} did the most we keep: ${fmt(fastest.good_jobs_per_running_hour)}.${fastest.cents_per_good_job === null ? "" : ` Each good job cost ${goodCostText(fastest)}.`}`}`]);
  const free = kept.filter((row) => row.kind === "free");
  if (free.length) picks.push(["Free: ", `${free.length > 2 ? "several free providers" : listed(free)} cleared our bar. At least 20% of builds landed.`]);
  for (const row of free) more.push([`${row.provider}: `, `free, and ${fmt(row.land_pct, 0)}% of its builds landed.`]);
  const items = (list) => list.map(([label, text]) => make("li", strong(label), text));
  document.getElementById("picks").replaceChildren(...items(picks));
  document.getElementById("picks-more").replaceChildren(...items(more));

  const example = lowest[0];
  document.getElementById("example").textContent = `${example.provider} shows ${fmt(example.success_pct, 0)}% success. That is ${fmt(example.good_jobs, 0)} of ${fmt(example.jobs, 0)} jobs. Yet ${fmt(example.land_pct, 0)}% of its builds landed. That is ${fmt(example.build_lands, 0)} of ${fmt(example.build_briefs, 0)}.`;
};

const drawTable = (d) => {
  tbody.replaceChildren();
  const columns = [
    { label: "Type", value: typeText },
    { label: "Cost per good job", value: goodCostText, num: true },
    { label: "Cost per landed build", value: landedCostText, num: true },
    { label: "Good jobs per running hour", value: (row) => fmt(row.good_jobs_per_running_hour), num: true },
    { label: "Good jobs", value: (row) => `${fmt(row.good_jobs, 0)} of ${fmt(row.jobs, 0)}`, num: true },
    { label: "Success", value: (row) => `${fmt(row.success_pct, 0)}%`, num: true },
    { label: "Builds landed", value: (row) => `${fmt(row.build_lands, 0)} of ${fmt(row.build_briefs, 0)}`, num: true },
    { label: "Landed %", value: (row) => row.land_pct === null ? "" : `${fmt(row.land_pct, 0)}%`, num: true },
    { label: "Writing tok/s", value: (row) => speedText(row.write_tps, row.speed_route), num: true },
    { label: "Whole-reply tok/s", value: (row) => speedText(row.tokens_per_s, row.speed_route), num: true }
  ];
  const group = (label) => {
    const tr = document.createElement("tr");
    tr.className = "group-row";
    const th = document.createElement("th");
    th.colSpan = columns.length + 2;
    th.scope = "colgroup";
    th.textContent = label;
    tr.append(th);
    tbody.append(tr);
  };
  const row = (item) => {
    const tr = document.createElement("tr");
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = item.provider;
    tr.append(th);
    for (const column of columns) {
      const td = document.createElement("td");
      td.dataset.label = column.label;
      if (column.num) td.className = "num";
      td.textContent = column.value(item);
      tr.append(td);
    }
    const verdict = document.createElement("td");
    verdict.dataset.label = "Verdict";
    verdict.className = "verdict";
    const strong = document.createElement("strong");
    strong.textContent = item.verdict;
    verdict.append(strong);
    if (item.about_lowest) {
      const badge = document.createElement("span");
      badge.className = "best";
      badge.textContent = d.rows.filter((entry) => entry.about_lowest).length > 1 ? "About equal lowest" : "Lowest cost";
      verdict.append(" ", badge);
    }
    tr.append(verdict);
    tbody.append(tr);
  };
  group("Paid providers");
  for (const item of d.rows.filter((entry) => entry.kind !== "free").sort(byLandedCost)) row(item);
  group("Free providers");
  for (const item of d.rows.filter((entry) => entry.kind === "free").sort(byLandedCost)) row(item);
};

const settingsText = (entries) => !entries || !entries.length ? "not recorded"
  : entries.map((entry) => `${entry.name} (${entry.jobs})`).join(", ");
const SETTING_COLUMNS = [["Models", "models"], ["Thinking effort", "efforts"], ["Speed", "speeds"]];

const drawSettings = (d) => {
  settingsBody.replaceChildren();
  for (const item of d.rows) {
    const tr = document.createElement("tr");
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = item.provider;
    tr.append(th);
    for (const [label, key] of SETTING_COLUMNS) {
      const td = document.createElement("td");
      td.dataset.label = label;
      td.textContent = settingsText(item[key]);
      tr.append(td);
    }
    settingsBody.append(tr);
  }
};

const SPEED_COLOURS = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)"];
const speedNum = (value) => Number(value).toLocaleString("en-US", { maximumFractionDigits: 0 });
const speedText = (value, route) => value === null || value === undefined ? "" : `${speedNum(value)} (${route})`;

const drawSpeed = (d) => {
  speedHost.replaceChildren();
  // writing speed is the bar; a route without enough timed replies sorts last and shows only its whole-reply number
  const rows = (d.speeds || []).slice().sort(
    (a, b) => (b.write_tps ?? 0) - (a.write_tps ?? 0) || b.median_tps - a.median_tps || a.provider.localeCompare(b.provider) || a.tier.localeCompare(b.tier));
  if (!rows.length) {
    speedHost.textContent = "Route speeds are not available right now.";
    return;
  }
  const colourOf = new Map();
  for (const row of rows) {
    if (!colourOf.has(row.provider)) colourOf.set(row.provider, SPEED_COLOURS[colourOf.size % SPEED_COLOURS.length]);
  }
  const top = Math.max(...rows.map((row) => row.write_p90 ?? 0)) * 1.06 || 1;
  const pct = (value) => `${Math.min(100, (value / top) * 100)}%`;
  const fastest = rows[0].write_tps ? rows[0] : null;
  for (const row of rows) {
    // Ultra Fast has its own hue; the provider slot is still taken so other rows keep their colour.
    const colour = row.tier === "ultra fast" ? "var(--tier-ultra)" : colourOf.get(row.provider);
    const wrap = document.createElement("div");
    wrap.className = "speed-row";
    const label = document.createElement("div");
    label.className = "speed-label";
    label.append(`${row.provider} `);
    const tier = document.createElement("span");
    tier.className = "speed-tier";
    tier.textContent = `· ${row.tier}`;
    label.append(tier);
    if (row === fastest) {
      const mark = document.createElement("span");
      mark.className = "speed-fastest";
      mark.textContent = "Fastest";
      label.append(mark);
    }
    wrap.append(label);
    const track = document.createElement("div");
    track.className = "speed-track";
    if (row.write_tps) {
      const bar = document.createElement("div");
      bar.className = "speed-bar";
      bar.style.width = pct(row.write_tps);
      bar.style.background = colour;
      track.append(bar);
      if (row.write_p90 > row.write_tps) {
        const ext = document.createElement("div");
        ext.className = "speed-ext";
        ext.style.left = pct(row.write_tps);
        ext.style.width = pct(row.write_p90 - row.write_tps);
        ext.style.background = colour;
        track.append(ext);
      }
    }
    wrap.append(track);
    const nums = document.createElement("div");
    nums.className = "speed-nums";
    const writing = document.createElement("div");
    writing.textContent = row.write_tps ? `writing ${speedNum(row.write_tps)} – ${speedNum(row.write_p90)}` : "writing not measured";
    const whole = document.createElement("div");
    whole.className = "speed-whole";
    whole.textContent = `whole reply ${speedNum(row.median_tps)}`;
    nums.append(writing, whole);
    wrap.append(nums);
    speedHost.append(wrap);
  }
  speedLegend.replaceChildren();
  if (rows.some((row) => row.tier === "ultra fast")) {
    const item = document.createElement("span");
    const swatch = document.createElement("i");
    swatch.style.background = "var(--tier-ultra)";
    swatch.setAttribute("aria-hidden", "true");
    item.append(swatch, "Ultra Fast route");
    speedLegend.append(item);
  }
  speedHost.setAttribute("role", "group");
  speedHost.setAttribute("aria-label", `${rows.length} routes, sorted by median writing tokens per second, fastest first.`);
};

const drawNotes = (d) => {
  notes.replaceChildren();
  for (const note of d.notes) {
    const li = document.createElement("li");
    li.textContent = note;
    notes.append(li);
  }
  for (const node of document.querySelectorAll("[data-count]")) node.textContent = d.rows.length;
  for (const node of document.querySelectorAll("[data-date]")) {
    const day = new Date(d.end);
    if (Number.isNaN(day.valueOf())) continue;
    node.dateTime = day.toISOString().slice(0, 10);
    node.textContent = day.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  }
};

const setMetric = (next) => {
  metric = next;
  for (const button of buttons) button.setAttribute("aria-pressed", String(button.dataset.metric === metric));
  if (data) drawChart(data);
};

const tip = document.createElement("div");
tip.id = "chart-tip";
tip.setAttribute("role", "tooltip");
document.body.append(tip);

const showTip = (target, event) => {
  tip.textContent = target.getAttribute("data-tip");
  tip.style.display = "block";
  const rect = target.getBoundingClientRect();
  let x = (event?.clientX ?? rect.left + rect.width / 2) + 14;
  let y = (event?.clientY ?? rect.top) + 14;
  if (x + tip.offsetWidth > innerWidth - 8) x = innerWidth - tip.offsetWidth - 8;
  if (y + tip.offsetHeight > innerHeight - 8) y = (event?.clientY ?? rect.top) - tip.offsetHeight - 12;
  tip.style.left = `${Math.max(8, x)}px`;
  tip.style.top = `${Math.max(8, y)}px`;
};
const hideTip = () => { tip.style.display = "none"; };
const targetOf = (event) => event.target.closest?.("[data-tip]");

document.addEventListener("pointermove", (event) => {
  const target = targetOf(event);
  target ? showTip(target, event) : hideTip();
}, { signal });
document.addEventListener("pointerdown", (event) => { if (!targetOf(event)) hideTip(); }, { signal });
document.addEventListener("focusin", (event) => {
  const target = targetOf(event);
  if (target) showTip(target);
}, { signal });
document.addEventListener("focusout", (event) => { if (targetOf(event)) hideTip(); }, { signal });
document.addEventListener("keydown", (event) => { if (event.key === "Escape") hideTip(); }, { signal });

// A contents link to a closed section should open it.
const openTarget = () => {
  const target = location.hash && document.getElementById(location.hash.slice(1));
  if (target?.tagName === "DETAILS") target.open = true;
};
window.addEventListener("hashchange", openTarget, { signal });
openTarget();

for (const button of buttons) {
  button.addEventListener("click", () => setMetric(button.dataset.metric), { signal });
}

const observer = new ResizeObserver(() => {
  if (!data) return;
  const width = Math.round(host.clientWidth);
  if (Math.abs(width - lastWidth) < 1) return;
  drawChart(data);
});
observer.observe(host);

fetch(new URL("data.json", import.meta.url))
  .then((response) => {
    if (!response.ok) throw new Error(`data.json ${response.status}`);
    return response.json();
  })
  .then((loaded) => {
    data = loaded;
    drawAnswer(data);
    drawChart(data);
    drawSpeed(data);
    drawTable(data);
    drawSettings(data);
    drawNotes(data);
  })
  .catch((error) => {
    host.textContent = `The chart data could not be loaded (${error.message}).`;
    names.replaceChildren();
    legend.replaceChildren();
  });
