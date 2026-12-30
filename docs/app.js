"use strict";

const { startMs, stepMs, endMs, rows } = window.PILOT;
const el = id => document.getElementById(id);
const load = el("load"), trial = el("pair"), slider = el("deadline"), chart = el("chart");
const buttons = [...document.querySelectorAll("[data-path]")];
const colors = ["#214fd2", "#bd511d"];
const targets = [4500, 5000];
const intervals = (endMs - startMs) / stepMs;
const count = n => n.toLocaleString("en-US");
const seconds = ms => (ms / 1000).toFixed(2) + " s";
const signed = n => (n < -1e-9 ? "−" : n > 1e-9 ? "+" : "") + Math.abs(n).toFixed(2);
const rate = (row, i) => 100 * row.hits[i] / row.sent;
const margin = { left: 43, right: 14, top: 36, bottom: 37 };
let path = "both";
let groups, seeds;

function experiment() {
  const diagnostic = load.value === "diag";
  const followUp = ["balanced", "original", "reversed"].includes(load.value);
  groups = rows.filter(r => followUp ? r.cohort === load.value : diagnostic ? r.cohort === "diagnostic" :
    r.cohort === "main" && r.rate === Number(load.value));
  seeds = [...new Set(groups.map(r => r.seed))];
  const current = trial.value;
  trial.replaceChildren(...seeds.map(s => new Option(
    s === "all" ? "All " + (seeds.length - 1) + " schedules" : "Schedule " + s, s)));
  trial.value = seeds.includes(current) ? current : "all";
  render();
}

function compare(seed, pattern, index) {
  const pair = targets.map(ms => groups.find(r =>
    r.ms === ms && r.seed === seed && r.path === pattern));
  const [fast, base] = pair;
  if (fast.sent !== base.sent) throw Error("Mismatched attempt counts");
  const difference = fast.hits[index] - base.hits[index];
  return { pair, difference, gain: 100 * difference / fast.sent };
}

function draw(pair, index) {
  const w = chart.clientWidth, h = chart.clientHeight;
  if (!w || !h) return;
  const { left, right, top, bottom } = margin;
  const x = i => left + i * (w - left - right) / intervals;
  const y = pct => h - bottom - pct * (h - top - bottom) / 100;
  const time = seconds(+slider.value);
  const label = Math.max(left + 8, Math.min(w - 32, x(index)));
  const svg = el("lines");
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  let html = `<title id="charttitle">Share of payments on time by deadline</title>
    <desc id="chartdesc">At ${time}, ${rate(pair[0], index).toFixed(2)}% were on time for
    the 4.5 s target and ${rate(pair[1], index).toFixed(2)}% for the 5.0 s target.</desc>
    <g fill="#53657c" font-size="11.5">`;
  for (let pct = 0; pct <= 100; pct += 20) {
    html += `<path stroke="#dde5ef" d="M${left} ${y(pct)} H${w - right}"/>
      <text x="${left - 9}" y="${y(pct) + 4}" text-anchor="end">${pct}%</text>`;
  }
  for (let ms = startMs; ms <= endMs; ms += 1000) {
    const at = x((ms - startMs) / stepMs);
    html += `<text x="${at}" y="${h - 15}" text-anchor="middle">${ms / 1000}s</text>`;
  }
  const points = pair.map(r => r.hits.map((_, i) =>
    x(i).toFixed(2) + "," + y(rate(r, i)).toFixed(2)));
  html += `</g><polygon fill="#e7efff" points="${points[0].concat([...points[1]].reverse()).join(" ")}"/>`;
  for (const k of [1, 0]) {
    html += `<polyline points="${points[k].join(" ")}" fill="none" stroke="${colors[k]}"
      stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round" ${k ? 'stroke-dasharray="6 5"' : ""}/>`;
  }
  html += `<path d="M${x(index)} 25 V${y(0)}" stroke="#3b526e" stroke-width="1.4" stroke-dasharray="4 4"/>
    <rect x="${label - 31}" y="1" width="62" height="24" rx="6" fill="#152b47"/>
    <text x="${label}" y="17.5" text-anchor="middle" fill="white" font-size="12" font-weight="600">${time}</text>`;
  pair.forEach((r, k) => {
    html += `<circle cx="${x(index)}" cy="${y(rate(r, index))}" r="5.3" fill="${colors[k]}" stroke="white" stroke-width="2"/>`;
  });
  svg.innerHTML = html;
}

function breakdown(index) {
  return seeds.map(seed => {
    const both = compare(seed, "both", index);
    const burst = compare(seed, "burst", index);
    const shuffle = compare(seed, "shuffle", index);
    return { seed, both, burst, shuffle, gap: burst.gain - shuffle.gain };
  });
}

function table(index) {
  const results = breakdown(index);
  const scale = Math.max(0.01, ...results.map(r => Math.abs(r.gap)));
  const pooled = results.find(r => r.seed === "all");
  const trials = results.filter(r => r !== pooled);
  const gap = pooled.gap;
  const below = trials.filter(r => r.gap < -1e-9).length;
  const above = trials.filter(r => r.gap > 1e-9).length;
  const relation = Math.abs(gap) < 1e-9 ? "both paths had the same gain" :
    `the gain on the bursty path was ${Math.abs(gap).toFixed(2)} pp ${gap < 0 ? "lower" : "higher"} than on the shuffled path`;
  el("finding").textContent = `At ${seconds(+slider.value)}, ${relation} across all schedules. ` +
    (below + above === 0 ? "The paths tied in every schedule." :
      `The bursty path had a ${below >= above ? "lower" : "higher"} gain in ${Math.max(below, above)} of ${trials.length} schedules.`);
  el("caption").textContent = "Change in on-time payments by path at " + seconds(+slider.value) + ", in percentage points";
  el("pertrial").innerHTML = results.map(r => {
    const width = r.gap * 48 / scale;
    return `<tr class="${r.seed === trial.value ? "chosen" : ""}">
      <th scope="row">${r.seed === "all" ? "All schedules" : r.seed}</th>
      <td>${signed(r.burst.gain)}</td><td>${signed(r.shuffle.gain)}</td>
      <td>${signed(r.gap)}</td><td class="viz"><div class="mini"><i style="left:${50 + Math.min(0, width)}%;width:${Math.abs(width)}%;background:${width < 0 ? "#bf5b2b" : "#16786e"}"></i></div></td></tr>`;
  }).join("");
}

function render() {
  const time = seconds(+slider.value);
  const index = (+slider.value - startMs) / stepMs;
  const { pair, gain, difference } = compare(trial.value, path, index);
  buttons.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.path === path)));
  slider.style.setProperty("--pct", (index * 100 / intervals) + "%");
  slider.setAttribute("aria-valuetext", time);
  el("limit").textContent = time;
  el("compared").textContent = "Change at " + time;
  el("gain").textContent = signed(gain);
  el("gain").parentElement.classList.toggle("negative", gain < 0);
  el("meaning").textContent = difference === 0 ? "The same number of payments met the deadline at each target." :
    `${count(Math.abs(difference))} ${difference > 0 ? "more" : "fewer"} payment${Math.abs(difference) === 1 ? "" : "s"} met the deadline with the 4.5 s target.`;
  el("bars").innerHTML = pair.map((r, k) => {
    const pct = rate(r, index).toFixed(2) + "%";
    return `<div class="bar"><div class="pairlabel"><span>${(r.ms / 1000).toFixed(1)} s target</span><b style="color:${colors[k]}">${pct}</b></div>
      <div class="rail"><div style="width:${pct};background:${colors[k]}"></div></div>
      <small>${count(r.hits[index])} of ${count(r.sent)} on time</small></div>`;
  }).join("");
  el("sample").textContent = count(pair[0].sent) + " attempts per target · " +
    (trial.value === "all" ? (seeds.length - 1) + " schedules" : "Schedule " + trial.value);
  const [f, b] = pair;
  const note = { balanced: "Both send orders carry equal weight.", original: "The bursty path led only in schedule 1303.", reversed: "Each pair swaps its two send slots." };
  el("context").textContent = `${b.rate} payments/s · Median time changed from ${b.p50.toFixed(2)} to ${f.p50.toFixed(2)} s and the 95th percentile from ${b.p95.toFixed(2)} to ${f.p95.toFixed(2)} s.` +
    (f.cohort === "diagnostic" ? " This check uses schedules 1300 and 1301." : " " + (note[f.cohort] || ""));
  draw(pair, index);
  table(index);
}

function exportCsv() {
  const index = (+slider.value - startMs) / stepMs;
  const lines = ["cohort,payments_per_s,seed,path,deadline_ms,target_ms,attempts,on_time,on_time_pct,gain_pp,burst_minus_shuffled_pp"];
  for (const result of breakdown(index)) {
    for (const pattern of ["both", "burst", "shuffle"]) {
      const { pair, gain } = result[pattern];
      for (const r of pair) {
        lines.push([r.cohort, r.rate, r.seed, r.path, slider.value, r.ms, r.sent, r.hits[index],
          rate(r, index).toFixed(6), gain.toFixed(6), result.gap.toFixed(6)].join(","));
      }
    }
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([lines.join("\r\n") + "\r\n"], {type: "text/csv;charset=utf-8"}));
  link.download = `payments-${load.value}-${slider.value}ms.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function point(event) {
  const box = chart.getBoundingClientRect();
  const fraction = (event.clientX - box.left - margin.left) / (box.width - margin.left - margin.right);
  slider.value = startMs + stepMs * Math.round(intervals * Math.max(0, Math.min(1, fraction)));
  render();
}
chart.addEventListener("pointerdown", event => {
  if (event.button !== 0 || !event.isPrimary) return;
  chart.setPointerCapture(event.pointerId);
  point(event);
});
chart.addEventListener("pointermove", event => {
  if (chart.hasPointerCapture(event.pointerId)) point(event);
});
buttons.forEach(button => button.addEventListener("click", () => {
  path = button.dataset.path;
  render();
}));
load.addEventListener("change", experiment);
trial.addEventListener("change", render);
slider.addEventListener("input", render);
el("csv").addEventListener("click", exportCsv);
el("reset").addEventListener("click", () => {
  load.value = "balanced";
  trial.value = "all";
  slider.value = 5000;
  path = "both";
  experiment();
});
experiment();
new ResizeObserver(render).observe(chart);
