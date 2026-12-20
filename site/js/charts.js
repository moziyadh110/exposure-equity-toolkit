// Small SVG chart helpers: grouped bars (with optional error bars), line charts, one shared tooltip and a table view
// behind every chart. No chart library: each chart is a few dozen lines that a reader can follow.

const NS = "http://www.w3.org/2000/svg";
const tip = document.querySelector(".tooltip");

export function el(tag, attrs = {}, parent = null) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

function label(parent, x, y, str, attrs = {}) {
  const t = el("text", { x, y, ...attrs }, parent);
  t.textContent = str;
  return t;
}

// Tooltip: value first and strong, label second. Text goes in with textContent, never innerHTML.
export function showTip(evt, value, caption) {
  const b = document.createElement("b");
  b.textContent = value;
  const s = document.createElement("span");
  s.textContent = caption;
  tip.replaceChildren(b, s);
  tip.hidden = false;
  const box = tip.getBoundingClientRect();
  const x = evt.clientX ?? box.left;
  const y = evt.clientY ?? box.top;
  tip.style.left = `${x + 16 + box.width > innerWidth ? x - box.width - 16 : x + 16}px`;
  tip.style.top = `${y + 16 + box.height > innerHeight ? y - box.height - 16 : y + 16}px`;
}

export function hideTip() {
  tip.hidden = true;
}

// Keyboard users get the same tooltip on focus, anchored to the mark.
function focusTip(node, value, caption) {
  node.setAttribute("tabindex", "0");
  node.addEventListener("pointermove", (e) => showTip(e, value, caption));
  node.addEventListener("pointerleave", hideTip);
  node.addEventListener("focus", () => {
    const r = node.getBoundingClientRect();
    showTip({ clientX: r.right, clientY: r.top }, value, caption);
  });
  node.addEventListener("blur", hideTip);
}

function niceStep(raw) {
  const p = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 2.5, 5, 10].map((m) => m * p).find((s) => s >= raw);
}

function yAxis(svg, max, y, left, right, fmt) {
  const step = niceStep(max / 4);
  for (let v = 0; v <= max + 1e-9; v += step) {
    el("line", { x1: left, x2: right, y1: y(v), y2: y(v), class: v === 0 ? "baseline" : "grid" }, svg);
    label(svg, left - 8, y(v) + 4, fmt(v), { "text-anchor": "end" });
  }
  return step;
}

export function legend(container, items, kind = "box") {
  const div = document.createElement("div");
  div.className = "legend-inline";
  for (const { name, color } of items) {
    const span = document.createElement("span");
    const key = document.createElement("i");
    key.className = kind === "line" ? "line" : "";
    key.style.background = color;
    span.append(key, document.createTextNode(name));
    div.append(span);
  }
  container.append(div);
}

export function tableView(container, headers, rows, title = "Table view") {
  const details = document.createElement("details");
  details.className = "table-view";
  const summary = document.createElement("summary");
  summary.textContent = title;
  const table = document.createElement("table");
  const head = table.createTHead().insertRow();
  headers.forEach((h, i) => {
    const th = document.createElement("th");
    th.textContent = h;
    if (i > 0) th.className = "num";
    head.append(th);
  });
  const body = table.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    row.forEach((v, i) => {
      const td = tr.insertCell();
      td.textContent = v;
      if (i > 0) td.className = "num";
    });
  }
  details.append(summary, table);
  container.append(details);
}

const flat = (g) => g.replace("-\n", "-").replace("\n", " ");
// Grouped bars. series: [{name, color, values, lo?, hi?}]; groups: category labels ("\n" for a second line).
export function groupedBars(container, { groups, series, fmt, axisFmt = fmt, height = 300, labels = true }) {
  const W = Math.max(320, Math.min(720, container.clientWidth || 640)), H = height, m = { t: 24, r: 8, b: groups.some((g) => g.includes("\n")) ? 52 : 34, l: 48 };
  const top = Math.max(...series.flatMap((s) => s.hi ?? s.values));
  const max = niceStep(top / 4) * Math.ceil(top / niceStep(top / 4));
  const y = (v) => m.t + (H - m.t - m.b) * (1 - v / max);
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, class: "viz", role: "img" });
  yAxis(svg, max, y, m.l, W - m.r, axisFmt);
  const band = (W - m.l - m.r) / groups.length;
  const barW = (band * 0.72) / series.length;
  groups.forEach((g, i) => {
    series.forEach((s, j) => {
      const v = s.values[i];
      const x = m.l + i * band + band * 0.14 + j * barW;
      const bar = el("rect", { x: x + 1, y: y(v), width: barW - 2, height: y(0) - y(v), rx: 4, class: "bar",
                               fill: s.color, style: `transition-delay:${i * 90 + j * 45}ms` }, svg);
      focusTip(bar, fmt(v), `${s.name} · ${flat(g)}`);
      let labelY = y(v) - 6;
      if (s.lo) {
        const cx = x + barW / 2;
        el("line", { x1: cx, x2: cx, y1: y(s.lo[i]), y2: y(s.hi[i]), class: "err" }, svg);
        for (const end of [s.lo[i], s.hi[i]]) el("line", { x1: cx - 3, x2: cx + 3, y1: y(end), y2: y(end), class: "err" }, svg);
        labelY = y(s.hi[i]) - 6;
      }
      if (labels) label(svg, x + barW / 2, labelY, fmt(v), { "text-anchor": "middle", class: "value" });
    });
    g.split("\n").forEach((line, k) => {
      label(svg, m.l + i * band + band / 2, H - m.b + 20 + k * 15, line, { "text-anchor": "middle" });
    });
  });
  svg.setAttribute("aria-label", series.map((s) => `${s.name}: ${groups.map((g, i) => `${flat(g)} ${fmt(s.values[i])}`).join(", ")}`).join(". "));
  container.append(svg);
  if (series.length > 1) legend(container, series);
  return svg;
}

// Lines over x in [0, 1] (concentration curves), with an equal-share diagonal and a snapping crosshair.
export function curveChart(container, { x, series, xLabel, yLabel }) {
  const W = Math.max(320, Math.min(560, container.clientWidth || 560)), H = Math.round(W * 0.9), m = { t: 12, r: 16, b: 52, l: 56 };
  const sx = (v) => m.l + v * (W - m.l - m.r);
  const sy = (v) => m.t + (1 - v) * (H - m.t - m.b);
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, class: "viz", role: "img" });
  for (const v of [0, 0.25, 0.5, 0.75, 1]) {
    el("line", { x1: sx(0), x2: sx(1), y1: sy(v), y2: sy(v), class: v === 0 ? "baseline" : "grid" }, svg);
    label(svg, m.l - 8, sy(v) + 4, `${v * 100}%`, { "text-anchor": "end" });
    label(svg, sx(v), H - m.b + 18, `${v * 100}%`, { "text-anchor": "middle" });
  }
  label(svg, sx(0.5), H - 8, xLabel, { "text-anchor": "middle" });
  label(svg, 14, sy(0.5), yLabel, { "text-anchor": "middle", transform: `rotate(-90 14 ${sy(0.5)})` });
  el("line", { x1: sx(0), y1: sy(0), x2: sx(1), y2: sy(1), class: "diag" }, svg);
  for (const s of series) {
    const d = x.map((v, i) => `${i ? "L" : "M"}${sx(v).toFixed(1)},${sy(s.values[i]).toFixed(1)}`).join("");
    el("path", { d, class: "curve", stroke: s.color }, svg);
  }
  const hair = el("line", { y1: sy(0), y2: sy(1), class: "baseline", opacity: 0 }, svg);
  const hit = el("rect", { x: sx(0), y: sy(1), width: sx(1) - sx(0), height: sy(0) - sy(1), fill: "transparent" }, svg);
  hit.addEventListener("pointermove", (e) => {
    const box = svg.getBoundingClientRect();
    const frac = Math.min(1, Math.max(0, ((e.clientX - box.left) * (W / box.width) - m.l) / (W - m.l - m.r)));
    const i = Math.round(frac * (x.length - 1));
    hair.setAttribute("x1", sx(x[i]));
    hair.setAttribute("x2", sx(x[i]));
    hair.setAttribute("opacity", 1);
    const parts = series.map((s) => `${s.name}: ${Math.round(s.values[i] * 100)}%`).join(" · ");
    showTip(e, `${Math.round(x[i] * 100)}% of adults with asthma`, parts);
  });
  hit.addEventListener("pointerleave", () => { hair.setAttribute("opacity", 0); hideTip(); });
  svg.setAttribute("aria-label", series.map((s) => `${s.name}: the least vulnerable half had ${Math.round(s.values[50] * 100)}% of asthma smoke-days`).join(". "));
  container.append(svg);
  legend(container, [...series, { name: "Equal share", color: "var(--axis)" }], "line");
  return svg;
}

// Draw-on animation for curves: hide each line behind a dash, then slide the dash away once visible.
export function prepareCurves(svg) {
  for (const p of svg.querySelectorAll(".curve")) {
    const len = p.getTotalLength();
    p.style.strokeDasharray = len;
    p.style.strokeDashoffset = len;
  }
}

export function drawCurves(root) {
  for (const p of root.querySelectorAll(".curve")) p.style.strokeDashoffset = 0;
}
