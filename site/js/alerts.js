// AI alerts: replays a recorded evaluation run step by step (request, tool call, tool result, alert, checks).
// Everything shown is the saved original; the animation only paces how it appears.

const CHECKS = [
  ["faithful", "Numbers match the data"],
  ["readable", "Reading level"],
  ["format", "Four-part format"],
  ["required", "Required content"],
  ["units", "PM2.5 has units"],
  ["plain_zero", "No “0.0”"],
  ["flags", "Names the county's flags"],
  ["no_banned", "No causal claims or medical advice"],
];

const calm = matchMedia("(prefers-reduced-motion: reduce)");
const wait = (ms) => new Promise((r) => setTimeout(r, calm.matches ? 0 : ms));

function step(list, who, body, cls = "") {
  const li = document.createElement("li");
  const label = document.createElement("div");
  label.className = "who";
  label.textContent = who;
  const content = document.createElement(cls ? "div" : "pre");
  if (cls) content.className = cls;
  content.textContent = body;
  li.append(label, content);
  list.append(li);
  requestAnimationFrame(() => li.classList.add("show"));
  return content;
}

async function typeOut(node, text, run) {
  if (calm.matches) { node.textContent = text; return; }
  const words = text.split(/(\s+)/);
  node.textContent = "";
  for (let i = 0; i < words.length; i += 2) {
    if (run.cancelled) return;
    node.textContent += words[i] + (words[i + 1] ?? "");
    await wait(18);
  }
}

export function setupAlerts(alerts) {
  const section = document.querySelector("#alerts");
  const countySel = document.querySelector("#alert-county");
  const audienceSel = document.querySelector("#alert-audience");
  const steps = document.querySelector("#replay-steps");
  const checks = document.querySelector("#replay-checks");
  document.querySelectorAll("[data-needs=alerts]").forEach((n) => { n.hidden = false; });

  const passed = alerts.filter((a) => a.passed).length;
  document.querySelector("#alert-rate").textContent =
    `In the evaluation, ${passed} of ${alerts.length} alerts passed every check.`;
  const byCounty = new Map();
  for (const a of alerts) byCounty.set(a.GEOID, a.county);
  for (const [id, name] of [...byCounty].sort((a, b) => a[1].localeCompare(b[1]))) countySel.add(new Option(name, id));
  for (const aud of [...new Set(alerts.map((a) => a.audience))]) audienceSel.add(new Option(aud, aud));

  let run = { cancelled: true };
  async function replay() {
    run.cancelled = true;
    run = { cancelled: false };
    const me = run;
    const a = alerts.find((x) => x.GEOID === countySel.value && x.audience === audienceSel.value);
    steps.replaceChildren();
    checks.replaceChildren();
    if (!a) return;
    step(steps, "Request", `Write the alert for county ${a.GEOID}, for ${a.audience}.`);
    for (const call of a.tool_calls ?? []) {
      await wait(700);
      if (me.cancelled) return;
      step(steps, "The agent calls a tool", `get_profile(fips="${call.input}")`);
      await wait(700);
      if (me.cancelled) return;
      step(steps, "Tool result", JSON.stringify(JSON.parse(call.output), null, 2));
    }
    await wait(800);
    if (me.cancelled) return;
    await typeOut(step(steps, "The agent writes the alert", "", "alert-text"), a.alert, me);
    for (const [key, name] of CHECKS) {
      await wait(250);
      if (me.cancelled) return;
      const li = document.createElement("li");
      li.textContent = key === "readable" ? `${name}: grade ${a.grade}` : name;
      if (!a[key]) li.classList.add("fail");
      checks.append(li);
      requestAnimationFrame(() => li.classList.add("show"));
    }
  }

  document.querySelector("#alert-replay").addEventListener("click", replay);
  countySel.addEventListener("change", replay);
  audienceSel.addEventListener("change", replay);
  // Start the first replay when the section scrolls into view.
  new IntersectionObserver((entries, obs) => {
    if (entries[0].isIntersecting) { replay(); obs.disconnect(); }
  }, { threshold: 0.3 }).observe(section);
}
