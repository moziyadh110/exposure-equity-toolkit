// Page setup: load the JSON exported by `run.py site`, draw every chart and map, and run the scroll animations.

import { groupedBars, curveChart, prepareCurves, drawCurves, tableView } from "./charts.js";
import { drawMap, countyCard } from "./map.js";
import { setupAlerts } from "./alerts.js";

const $ = (sel) => document.querySelector(sel);
const css = (name) => `var(${name})`;
const calm = matchMedia("(prefers-reduced-motion: reduce)");
document.documentElement.classList.add("js"); // turns on the scroll reveal (see site.css)
const signed = (v) => (Math.abs(v) < 0.005 ? "0.00" : `${v > 0 ? "+" : "−"}${Math.abs(v).toFixed(2)}`);

const fmt = {
  millions: (v) => `${(v / 1e6).toFixed(1)}M`,
  thousands: (v) => `${Math.round(v / 1e3)}k`,
  times: (v) => `${v.toFixed(1)}×`,
  int: (v) => Math.round(v).toLocaleString(),
  pct: (v) => `${Math.round(v * 100)}%`,
  pct1: (v) => `${(v * 100).toFixed(1)}%`,
  num1: (v) => v.toFixed(1),
  num2: (v) => v.toFixed(2),
  signed: (v) => signed(v),
};

async function load(name) {
  const res = await fetch(`json/${name}.json`);
  if (!res.ok) throw new Error(`${name}.json: ${res.status}`);
  return res.json();
}

function countyTable(data) {
  const map = new Map();
  for (const row of data.rows) {
    const c = Object.fromEntries(data.fields.map((f, i) => [f, row[i]]));
    map.set(c.GEOID, c);
  }
  return map;
}

// Numbers count up once their block scrolls into view.
function countUp(node, target, format) {
  if (calm.matches) { node.textContent = format(target); return; }
  const start = performance.now();
  const tick = (now) => {
    const t = Math.min(1, (now - start) / 1600);
    node.textContent = format(target * (1 - (1 - t) ** 3));
    if (t < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

function tile(container, big, caption) {
  const div = document.createElement("div");
  div.className = "tile reveal";
  const b = document.createElement("b");
  b.textContent = big;
  const span = document.createElement("span");
  span.textContent = caption;
  div.append(b, span);
  container.append(div);
}

function heroAndStats(story, counties) {
  const values = { ...story.headline, ...story.regional_equity, counties_with_any: [...counties.values()].filter((c) => c.unhealthy_smoke_days > 0).length };
  for (const node of document.querySelectorAll("[data-count]")) {
    node.dataset.target = values[node.dataset.count];
  }
  for (const node of document.querySelectorAll("[data-stat]")) {
    const key = node.dataset.stat;
    if (key === "gapfill_range") {
      const shares = story.gapfill.map((g) => g.share_estimated);
      node.textContent = `${Math.round(Math.min(...shares) * 100)}–${Math.round(Math.max(...shares) * 100)}%`;
    } else {
      node.textContent = fmt[node.dataset.format](values[key]);
    }
  }
  const years = Object.entries(story.by_year);
  groupedBars($("#chart-years"), {
    groups: years.map(([y]) => y),
    series: [{ name: "Unhealthy smoke days per county", color: css("--series-2"), values: years.map(([, v]) => v) }],
    fmt: fmt.num1, height: 200,
  });
  // Past years in the baseline color, the study year in the 2023 color.
  const bars = $("#chart-years").querySelectorAll(".bar");
  bars[bars.length - 1].setAttribute("fill", css("--series-1"));
}

function mapSection(shapes, counties) {
  const card = $("#county-card");
  const main = drawMap($("#map-main"), shapes, counties, select);
  function select(id) {
    main.select(id);
    countyCard(card, counties.get(id));
  }
  main.setMode("now", $("#legend-main"));
  for (const btn of document.querySelectorAll(".toggle button")) {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".toggle button").forEach((b) => b.setAttribute("aria-pressed", b === btn));
      main.setMode(btn.dataset.mode, $("#legend-main"));
    });
  }

  // County search: suggest at most 8 "Name, ST" labels as the visitor types, never the whole list of 3,000+.
  const byLabel = new Map([...counties.values()].map((c) => [c.county.toLowerCase(), c.GEOID]));
  const names = [...counties.values()].map((c) => c.county).sort((a, b) => a.localeCompare(b));
  const list = $("#county-list");
  $("#county-search").addEventListener("input", (e) => {
    const q = e.target.value.trim().toLowerCase();
    const starts = q.length < 2 ? [] : names.filter((n) => n.toLowerCase().startsWith(q));
    const contains = q.length < 2 ? [] : names.filter((n) => !n.toLowerCase().startsWith(q) && n.toLowerCase().includes(q));
    list.replaceChildren(...[...starts, ...contains].slice(0, 8).map((n) => new Option(n)));
  });
  $(".search").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = $("#county-search").value.trim().toLowerCase();
    const id = byLabel.get(q) ?? [...byLabel].find(([name]) => name.startsWith(q))?.[1];
    $(".hint").textContent = id ? "" : "No county found. Try a name like \"Cook County, IL\".";
    if (!id) return;
    select(id);
    $("#map").scrollIntoView({ behavior: calm.matches ? "auto" : "smooth" });
  });

  const top = [...counties.values()].sort((a, b) => b.unhealthy_smoke_days - a.unhealthy_smoke_days).slice(0, 25);
  tableView($("#table-top"), ["County", "2023", "2018–2022 avg", "Adults with asthma"],
    top.map((c) => [c.county, c.unhealthy_smoke_days, c.unhealthy_smoke_days_baseline_average, c.adults_with_asthma.toLocaleString()]), "Show table");
  $("#table-top").querySelector("details").open = true;

  const flags = drawMap($("#map-flags"), shapes, counties, null);
  flags.setMode("flags", $("#legend-flags"));
  return [main, flags];
}

function charts(story) {
  const [b0, b1] = story.meta.baseline;
  const base = `${b0}–${b1}`;
  const levels = ["none", "light", "medium", "heavy"];
  groupedBars($("#chart-plume"), {
    groups: ["None", "Light", "Medium", "Heavy"],
    series: [
      { name: String(story.meta.year), color: css("--series-1"), values: levels.map((l) => story.plume[l].now) },
      { name: base, color: css("--series-2"), values: levels.map((l) => story.plume[l].base) },
    ],
    fmt: fmt.pct1, axisFmt: fmt.pct,
  });

  const q = story.quintiles;
  const qLabels = q.map((r, i) => (i === 0 ? "Q1\nleast vulnerable" : i === q.length - 1 ? `Q${i + 1}\nmost vulnerable` : `Q${i + 1}`));
  groupedBars($("#chart-quintiles"), {
    groups: qLabels,
    series: [
      { name: String(story.meta.year), color: css("--series-1"), values: q.map((r) => r["2023"]), lo: q.map((r) => r["2023_lo"]), hi: q.map((r) => r["2023_hi"]) },
      { name: base, color: css("--series-2"), values: q.map((r) => r.baseline), lo: q.map((r) => r.baseline_lo), hi: q.map((r) => r.baseline_hi) },
    ],
    fmt: fmt.num2, axisFmt: fmt.num1, height: 330,
  });
  tableView($("#chart-quintiles"), ["SVI fifth", "Counties", String(story.meta.year), base],
    q.map((r) => [r.quintile, r.counties, `${fmt.num2(r["2023"])} (${fmt.num2(r["2023_lo"])}–${fmt.num2(r["2023_hi"])})`,
      `${fmt.num2(r.baseline)} (${fmt.num2(r.baseline_lo)}–${fmt.num2(r.baseline_hi)})`]));

  const h = story.headline;
  const curve = curveChart($("#chart-curve"), {
    x: story.curves.x,
    series: [
      { name: `${story.meta.year} (C = ${signed(h.concentration_index_2023)})`, color: css("--series-1"), values: story.curves.smoke_pm_days },
      { name: `${base} (C = ${signed(h.concentration_index_baseline)})`, color: css("--series-2"), values: story.curves.smoke_pm_days_base },
    ],
    xLabel: "Adults with asthma, least → most vulnerable county",
    yLabel: "Share of asthma smoke-days",
  });
  prepareCurves(curve);

  const methods = ["nearest", "idw", "xgboost"];
  const names = ["Nearest\nmonitor", "Distance-\nweighted", "XGBoost"];
  const pick = (cv, key) => methods.map((m) => story.heldout.find((r) => r.cv === cv && r.method === m)[key]);
  for (const [id, key, f, af] of [["#chart-rmse", "rmse", fmt.num2, fmt.num1], ["#chart-recall", "recall", fmt.pct, fmt.pct]]) {
    groupedBars($(id), {
      groups: names,
      series: [
        { name: "Random split (optimistic)", color: css("--series-1"), values: pick("random", key) },
        { name: "Held out by region (honest)", color: css("--series-2"), values: pick("spatial", key) },
      ],
      fmt: f, axisFmt: af, height: 260,
    });
  }
  groupedBars($("#chart-conformal"), {
    groups: story.conformal.map((r) => (r.year === "all" ? "All\nyears" : String(r.year))),
    series: [
      { name: "All days", color: css("--series-1"), values: story.conformal.map((r) => r.coverage) },
      { name: "Unhealthy days", color: css("--series-2"), values: story.conformal.map((r) => r.coverage_unhealthy_days) },
    ],
    fmt: fmt.pct, height: 240,
  });

  const regions = story.regions.filter((r) => r.region !== "US");
  for (const r of regions) tile($("#regions"), fmt.times(r.ratio), `${r.region}: asthma smoke-days in ${story.meta.year} vs the ${base} average`);
  const flagRow = (flag) => story.flags.find((f) => f.region === "US" && f.flag === flag);
  const tb = flagRow("triple_burden"), ne = flagRow("newly_exposed");
  tile($("#flag-stats"), `${tb.counties} counties`, `triple burden · ${fmt.thousands(tb.asthma_adults)} adults with asthma`);
  tile($("#flag-stats"), `${ne.counties} counties`, `newly exposed · ${fmt.millions(ne.asthma_adults)} adults with asthma`);
}

function animations(maps) {
  const reveal = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      e.target.classList.add("in");
      drawCurves(e.target);
      const b = e.target.querySelector?.("[data-count]") ? e.target.querySelectorAll("[data-count]") : [];
      for (const node of b) countUp(node, Number(node.dataset.target), fmt[node.dataset.format]);
      for (const m of maps) if (e.target.contains(m.svg)) m.reveal();
      reveal.unobserve(e.target);
    }
  }, { threshold: 0.15 });
  document.querySelectorAll(".reveal, .pipeline").forEach((n) => reveal.observe(n));
  document.querySelectorAll(".pipeline li").forEach((li, i) => li.style.setProperty("--i", i));

  // Reading progress bar and the active section in the nav.
  const bar = document.querySelector(".progress");
  const onScroll = () => {
    const max = document.documentElement.scrollHeight - innerHeight;
    bar.style.setProperty("--progress", max > 0 ? scrollY / max : 0);
  };
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();
  const links = new Map([...document.querySelectorAll(".nav nav a")].map((a) => [a.getAttribute("href").slice(1), a]));
  document.querySelectorAll("main > section[id]").forEach((s) => {
    new IntersectionObserver(([e]) => {
      if (e.isIntersecting) links.forEach((a, id) => a.classList.toggle("active", id === s.id));
    }, { rootMargin: "-45% 0px -50% 0px" }).observe(s);
  });
}

function themeToggle() {
  $(".theme").addEventListener("click", () => {
    const dark = document.documentElement.dataset.theme
      ? document.documentElement.dataset.theme === "dark"
      : matchMedia("(prefers-color-scheme: dark)").matches;
    document.documentElement.dataset.theme = dark ? "light" : "dark";
    localStorage.setItem("theme", document.documentElement.dataset.theme);
  });
  // A change in the system setting wins over an earlier click, so the page always follows the device.
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    delete document.documentElement.dataset.theme;
    localStorage.removeItem("theme");
  });
}

async function main() {
  themeToggle();
  const [shapes, countyData, story, alerts] = await Promise.all([
    load("map"), load("counties"), load("story"), load("alerts"),
  ]);
  const counties = countyTable(countyData);
  heroAndStats(story, counties);
  const maps = mapSection(shapes, counties);
  charts(story);
  if (alerts.length) setupAlerts(alerts);
  animations(maps);
}

main().catch((err) => {
  console.error(err);
  document.querySelector(".lede").insertAdjacentText("afterend", " (Data failed to load; please refresh.)");
});
