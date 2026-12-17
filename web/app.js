"use strict";

// Standard WoW class colors, keyed by the Warcraft Logs class slug.
const CLASS_COLORS = {
  DeathKnight: "#C41E3A", DemonHunter: "#A330C9", Druid: "#FF7C0A", Evoker: "#33937F",
  Hunter: "#AAD372", Mage: "#3FC7EB", Monk: "#00FF98", Paladin: "#F48CBA", Priest: "#FFFFFF",
  Rogue: "#FFF468", Shaman: "#0070DD", Warlock: "#8788EE", Warrior: "#C69B6D",
};
// Specs of one class share a color, so the line style tells them apart.
const DASHES = [[], [6, 4], [2, 3], [10, 3, 2, 3]];
const DIFFICULTIES = { 5: "Mythic", 4: "Heroic", 3: "Normal" };
const VIEWS = { ranking: "Ranking", trend: "p75 trend", popularity: "Popularity" };
const NUMERIC = ["zone", "difficulty", "encounter"];

const state = { zone: null, difficulty: null, encounter: 0, metric: "dps", date: null, view: "ranking" };
const cache = {};
let index, chart;

const $ = (sel) => document.querySelector(sel);
const form = $("#controls");
const words = (slug) => slug.replace(/([a-z])([A-Z])/g, "$1 $2");
const specName = (s) => `${words(s.spec)} ${words(s.class)}`;
const fmt = (n) => n.toLocaleString("en-US");

async function getJSON(path) {
  if (!cache[path]) {
    cache[path] = fetch(path).then((r) => {
      if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
      return r.json();
    });
  }
  return cache[path];
}

function readURL() {
  const q = new URLSearchParams(location.search);
  for (const k of Object.keys(state)) {
    if (q.has(k)) state[k] = NUMERIC.includes(k) ? Number(q.get(k)) : q.get(k);
  }
}

function writeURL() {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(state)) if (v !== null) q.set(k, v);
  history.replaceState(null, "", `?${q}`);
}

function setOptions(select, pairs) {
  select.replaceChildren(...pairs.map(([value, label]) => new Option(label, value)));
}

// Keeps the state valid for the zone's data, so a stale or hand-edited URL still lands on something.
function settle(zone, trends) {
  const has = (field, v) => trends.series.some((s) => s[field] === v);
  // Only a missing or bogus difficulty is replaced; an empty one stays chosen and shows the empty-state message.
  if (!(state.difficulty in DIFFICULTIES)) {
    state.difficulty = [5, 4, 3].find((d) => has("difficulty", d)) ?? 5;
  }
  if (state.encounter !== 0 && !(state.encounter in trends.encounters)) state.encounter = 0;
  if (!["dps", "hps"].includes(state.metric)) state.metric = "dps";
  if (!zone.dates.includes(state.date)) state.date = zone.dates[zone.dates.length - 1];
  if (!(state.view in VIEWS)) state.view = "ranking";
}

async function load() {
  const zone = index.zones.find((z) => z.id === state.zone) ?? index.zones[0];
  state.zone = zone.id;
  const trends = await getJSON(`data/zone-${zone.id}/trends.json`);
  settle(zone, trends);
  $("#zone-name").textContent = zone.name;
  setOptions(form.zone, index.zones.map((z) => [z.id, z.name]));
  $("#zone-field").hidden = index.zones.length < 2;
  setOptions(form.encounter, [[0, "All bosses"], ...Object.entries(trends.encounters)]);
  setOptions(form.date, [...zone.dates].reverse().map((d) => [d, d]));
  for (const k of ["zone", "difficulty", "encounter", "metric", "date"]) form[k].value = state[k];
  await render(trends);
}

async function render(trends) {
  writeURL();
  for (const b of document.querySelectorAll("nav button")) b.setAttribute("aria-pressed", b.dataset.view === state.view);
  const boss = state.encounter ? trends.encounters[state.encounter] : "All bosses";
  const what = { ranking: `p75 ${state.metric} on ${state.date}`, trend: `p75 ${state.metric} by day`, popularity: `Ranked ${state.metric} parses by day` }[state.view];
  $("#title").textContent = `${what}, ${DIFFICULTIES[state.difficulty]}, ${boss}`;
  $("#date-field").hidden = state.view !== "ranking";
  const ranking = state.view === "ranking";
  $("#ranking").hidden = !ranking;
  $("#chart-wrap").hidden = ranking;
  const shown = ranking ? await renderRanking() : renderChart(trends, state.view === "trend" ? 1 : 2);
  $("#status").textContent = shown ? "" : "No parses for this selection.";
}

async function renderRanking() {
  const day = await getJSON(`data/zone-${state.zone}/${state.date}.json`);
  const rows = day.rows
    .map((r) => Object.fromEntries(day.columns.map((c, i) => [c, r[i]])))
    .filter((r) => r.difficulty === state.difficulty && r.encounter === state.encounter && r.metric === state.metric)
    .sort((a, b) => b.p75 - a.p75);
  const top = rows.length ? rows[0].p75 : 1;
  $("#ranking tbody").replaceChildren(...rows.map((r, i) => {
    const color = CLASS_COLORS[r.class] ?? "#999";
    const tr = document.createElement("tr");
    tr.innerHTML = `<td class="rank num"></td><td class="spec"></td>
      <td class="bar"><div class="track"><div class="fill"></div><span class="value"></span></div></td><td class="num"></td>`;
    tr.querySelector(".rank").textContent = i + 1;
    const spec = tr.querySelector(".spec");
    spec.textContent = specName(r);
    spec.style.color = color;
    if (r.truncated) {
      const cap = document.createElement("span");
      cap.className = "cap";
      cap.textContent = "cap";
      cap.title = "Hit the 20-page API cap: top 2000 parses only";
      spec.append(cap);
    }
    const fill = tr.querySelector(".fill");
    fill.style.width = `${(85 * r.p75) / top}%`;
    fill.style.background = color;
    tr.querySelector(".value").textContent = fmt(r.p75);
    tr.lastElementChild.textContent = fmt(r.parses);
    return tr;
  }));
  $("#truncated-note").hidden = !rows.some((r) => r.truncated);
  return rows.length > 0;
}

function renderChart(trends, valueIndex) {
  $("#truncated-note").hidden = true;
  const picked = trends.series.filter((s) => s.difficulty === state.difficulty && s.encounter === state.encounter && s.metric === state.metric);
  const dashIndex = {};
  const datasets = picked.map((s) => {
    const byDate = Object.fromEntries(s.points.map((p) => [p[0], p[valueIndex]]));
    const color = CLASS_COLORS[s.class] ?? "#999";
    dashIndex[s.class] = (dashIndex[s.class] ?? -1) + 1;
    return {
      label: specName(s),
      data: trends.dates.map((d) => byDate[d] ?? null),
      borderColor: color,
      backgroundColor: color,
      borderDash: DASHES[dashIndex[s.class] % DASHES.length],
      borderWidth: 2,
      pointRadius: 3,
      spanGaps: false,
      latest: s.points[s.points.length - 1][valueIndex],
    };
  }).sort((a, b) => b.latest - a.latest);
  if (chart) chart.destroy();
  chart = new Chart($("#chart"), {
    type: "line",
    data: { labels: trends.dates, datasets },
    options: {
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      scales: { y: { beginAtZero: valueIndex === 2, ticks: { callback: (v) => fmt(v) } } },
      plugins: {
        legend: { position: "bottom", labels: { boxWidth: 18, boxHeight: 2, font: { size: 11 } } },
        tooltip: { itemSort: (a, b) => b.parsed.y - a.parsed.y, callbacks: { label: (c) => `${c.dataset.label}: ${fmt(c.parsed.y)}` } },
      },
    },
  });
  return datasets.length > 0;
}

async function main() {
  Chart.defaults.color = "#c9ccd1";
  Chart.defaults.borderColor = "#2a3038";
  readURL();
  index = await getJSON("data/index.json");
  if (!index.zones.length) {
    $("#status").textContent = "No data yet.";
    return;
  }
  form.addEventListener("change", async (e) => {
    const k = e.target.name;
    state[k] = NUMERIC.includes(k) ? Number(e.target.value) : e.target.value;
    await load();
  });
  for (const b of document.querySelectorAll("nav button")) {
    b.addEventListener("click", async () => {
      state.view = b.dataset.view;
      await load();
    });
  }
  await load();
}

main().catch((err) => {
  $("#status").textContent = `Could not load data: ${err.message}`;
  throw err;
});
