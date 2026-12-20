// County maps drawn from precomputed SVG paths (src/site/export.py). Colors come from CSS variables, so the
// light and dark themes each use their own checked palette without redrawing.

import { el, showTip, hideTip } from "./charts.js";

const days = (v) => `${v} unhealthy smoke day${v === 1 ? "" : "s"}`;

export const MODES = {
  now: {
    value: (c) => c.unhealthy_smoke_days,
    classify: (v) => (v === 0 ? 0 : v <= 2 ? 1 : v <= 5 ? 2 : v <= 10 ? 3 : v <= 20 ? 4 : 5),
    labels: ["0", "1–2", "3–5", "6–10", "11–20", "21+"],
    colors: ["--zero", "--seq-1", "--seq-2", "--seq-3", "--seq-4", "--seq-5"],
    tip: (c) => days(c.unhealthy_smoke_days) + " in 2023",
  },
  base: {
    value: (c) => c.unhealthy_smoke_days_baseline_average,
    classify: (v) => (v === 0 ? 0 : v <= 2 ? 1 : v <= 5 ? 2 : v <= 10 ? 3 : v <= 20 ? 4 : 5),
    labels: ["0", "up to 2", "2–5", "5–10", "10–20", "over 20"],
    colors: ["--zero", "--seq-1", "--seq-2", "--seq-3", "--seq-4", "--seq-5"],
    tip: (c) => `${c.unhealthy_smoke_days_baseline_average} a year, 2018–2022 average`,
  },
  change: {
    value: (c) => c.unhealthy_smoke_days - c.unhealthy_smoke_days_baseline_average,
    classify: (v) => (v <= -3 ? 0 : v <= -1 ? 1 : v < 1 ? 2 : v < 3 ? 3 : v < 10 ? 4 : 5),
    labels: ["3+ fewer", "1–3 fewer", "within 1", "1–3 more", "3–10 more", "10+ more"],
    colors: ["--less-2", "--less-1", "--zero", "--more-1", "--more-2", "--more-3"],
    tip: (c) => {
      const d = c.unhealthy_smoke_days - c.unhealthy_smoke_days_baseline_average;
      return `${d >= 0 ? "+" : ""}${d.toFixed(1)} days vs the 2018–2022 average`;
    },
  },
  flags: {
    value: (c) => (c.triple_burden ? 1 : 0) + (c.newly_exposed ? 2 : 0),
    classify: (v) => v,
    labels: ["Neither", "Triple burden", "Newly exposed", "Both"],
    colors: ["--zero", "--series-1", "--series-2", "--series-3"],
    tip: (c) => ["No flag", "Triple burden", "Newly exposed", "Triple burden and newly exposed"][MODES.flags.value(c)],
  },
};

export function drawMap(container, shapes, counties, onSelect) {
  const svg = el("svg", { viewBox: `0 0 ${shapes.width} ${shapes.height}`, role: "img" });
  const g = el("g", { class: "intro" }, svg);
  const paths = new Map();
  for (const [id, d] of Object.entries(shapes.counties)) {
    const p = el("path", { d, class: "county" }, g);
    p.dataset.id = id;
    // Fade counties in from west to east on first view, like smoke drifting across the map.
    const x = parseFloat(d.slice(1));
    p.style.transitionDelay = `${Math.round((x / shapes.width) * 1400)}ms`;
    paths.set(id, p);
  }
  const s = el("g", {}, svg);
  for (const d of Object.values(shapes.states)) el("path", { d, class: "state" }, s);
  container.append(svg);

  let mode = MODES.now;
  svg.addEventListener("pointermove", (e) => {
    const c = counties.get(e.target.dataset?.id);
    if (c) showTip(e, mode.tip(c), c.county);
  });
  svg.addEventListener("pointerleave", hideTip);
  svg.addEventListener("click", (e) => {
    const id = e.target.dataset?.id;
    if (id && onSelect) onSelect(id);
  });

  return {
    svg,
    reveal() {
      g.classList.remove("intro");
      // Once the intro has played, drop the delays so mode changes recolor every county together.
      setTimeout(() => paths.forEach((p) => (p.style.transitionDelay = "0ms")), 2200);
    },
    setMode(name, legendEl) {
      mode = MODES[name];
      const counts = mode.labels.map(() => 0);
      for (const [id, p] of paths) {
        const k = mode.classify(mode.value(counties.get(id)));
        counts[k] += 1;
        p.style.fill = `var(${mode.colors[k]})`;
      }
      svg.setAttribute("aria-label", `County map. ${mode.labels.map((l, k) => `${l}: ${counts[k]} counties`).join(", ")}`);
      if (legendEl) {
        legendEl.replaceChildren(...mode.labels.map((l, k) => {
          const span = document.createElement("span");
          const key = document.createElement("i");
          key.style.background = `var(${mode.colors[k]})`;
          span.append(key, document.createTextNode(`${l} (${counts[k].toLocaleString()})`));
          return span;
        }));
      }
    },
    select(id) {
      svg.querySelector(".selected")?.classList.remove("selected");
      const p = paths.get(id);
      if (!p) return;
      p.classList.add("selected");
      p.parentNode.appendChild(p); // bring the outline above its neighbours
    },
  };
}

export function countyCard(card, c) {
  const pct = (v) => `${v}%`;
  const rows = [
    ["2018–22 average", `${c.unhealthy_smoke_days_baseline_average} days`],
    ["More than", `${c.percent_of_us_counties_with_fewer_unhealthy_smoke_days}% of counties`],
    ["Medium/heavy plume", `${c.days_with_medium_or_heavy_smoke_plume} days`],
    ["Avg PM2.5", `${c.season_average_pm25} µg/m³${c.pm25_mostly_estimated_by_model ? "*" : ""}`],
    ["Adults with asthma", c.adults_with_asthma.toLocaleString()],
    ["Asthma / COPD", `${pct(c.percent_adults_with_asthma)} / ${pct(c.percent_adults_with_copd)}`],
    ["Age 65+", pct(c.percent_aged_65_plus)],
    ["SVI percentile", c.social_vulnerability_percentile],
  ];
  const h = document.createElement("h3");
  h.textContent = c.county;
  const big = document.createElement("p");
  big.className = "big";
  big.textContent = c.unhealthy_smoke_days;
  const sub = document.createElement("p");
  sub.className = "card-empty";
  sub.textContent = "unhealthy smoke days, May–September 2023";
  const dl = document.createElement("dl");
  for (const [k, v] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = k;
    const dd = document.createElement("dd");
    dd.textContent = v;
    dl.append(dt, dd);
  }
  const chips = document.createElement("div");
  chips.className = "chips";
  for (const [flag, name, color] of [["triple_burden", "Triple burden", "--series-1"], ["newly_exposed", "Newly exposed", "--series-2"]]) {
    if (!c[flag]) continue;
    const chip = document.createElement("span");
    chip.className = "chip";
    const dot = document.createElement("i");
    dot.style.background = `var(${color})`;
    chip.append(dot, document.createTextNode(name));
    chips.append(chip);
  }
  const note = document.createElement("p");
  note.className = "card-note";
  note.textContent = c.pm25_mostly_estimated_by_model ? "* No monitor most days: PM2.5 estimated by the model." : "";
  card.replaceChildren(h, big, sub, dl, chips, note);
  card.classList.remove("pop");
  void card.offsetWidth; // restart the pop animation
  card.classList.add("pop");
}
