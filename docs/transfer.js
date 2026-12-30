"use strict";

(() => {
  const data = window.TRANSFER_TEST;
  if (!data || !Array.isArray(data.runs) || !data.runs.length) return;
  const { runs, models, conditions } = data;
  const modes = ["steady", "surge"];
  const arms = ["A", "C"];
  const methods = ["mean", "phase", "grid", "logit", "boost"];
  const endpoints = {
    pair: "Will exactly one payment in the pair meet its five-second deadline?",
    payment: "Will a randomly selected payment in the pair miss its five-second deadline? We score the same probability against each payment."
  };
  const outcomes = {
    split: ["Split pairs", 2], discordant: ["One on time", 2], late: ["Both late", 2], hit: ["On-time payments", 1]
  };
  const host = seed => String(Math.floor(seed / 100));
  const unique = list => [...new Set(list)].sort((a, b) => a - b);
  const allGroups = unique(runs.map(r => host(r.seed)));
  const sample = group => unique(runs.filter(r => host(r.seed) === group).map(r => r.seed));
  const key = (s, m, a) => [s, m, a].join("/");
  const index = new Map(runs.map(r => [key(r.seed, r.mode, r.arm), r]));
  // Fail closed on missing comparisons or duplicate arms, including partial replays.
  const critical = { 4: 3.182446305284, 8: 2.364624251593 };
  if (!models || !conditions || index.size !== runs.length ||
      methods.some(k => !models[k]) || modes.some(m => !conditions[m])) return;
  for (const group of allGroups) {
    const seeds = sample(group);
    if (seeds.length !== ({46: 8, 51: 4, 52: 8})[group] ||
        seeds.some((seed, i) => seed !== Number(group) * 100 + i)) return;
    for (const seed of seeds) {
      for (const mode of modes) {
        for (const arm of arms) {
          const row = index.get(key(seed, mode, arm));
          if (!row || row.n !== (mode === "steady" ? 3000 : 5400) || row.scored !== row.n / 3) return;
          // Only one timely payment contributes one hit. Each two-timely pair contributes two.
          row.late = (row.n - row.hit - row.discordant) / 2;
          if (row.hit < row.discordant || !row.recall || methods.some(k => row.recall[k] !== null && (!Number.isFinite(row.recall[k]) ||
              row.recall[k] < 0 || row.recall[k] > 1))) return;
          if (methods.some(k => (row.recall[k] === null) !== (row.recall.mean === null))) return;
          for (const [field, [, scale]] of Object.entries(outcomes)) {
            if (!Number.isInteger(row[field]) || row[field] < 0 || row[field] * scale > row.n) return;
          }
          for (const field of Object.keys(endpoints)) {
            if (!row[field] || methods.some(k => !Number.isFinite(row[field][k]) ||
                row[field][k] < 0 || row[field][k] > 1)) return;
          }
        }
      }
    }
  }
  if (allGroups.reduce((n, g) => n + sample(g).length * 4, 0) !== runs.length) return;

  const group = el("transfer-group"), mode = el("transfer-mode"), schedule = el("transfer-schedule");
  const buttons = [...document.querySelectorAll("[data-transfer-metric]")];
  let endpoint = "pair";
  const total = a => a.reduce((s, v) => s + v, 0);
  const mean = a => total(a) / a.length;
  const pct = n => n.toFixed(2) + "%";
  const score = n => n.toFixed(5);
  const gap = x => (Math.abs(x) < .000005 ? "" : x < 0 ? "−" : "+") + score(Math.abs(x));
  const direction = diff => Math.abs(diff) < .000005 ? "tie" : diff > 0 ? "trees" : "baseline";
  const node = (tag, text) => {
    const x = document.createElement(tag);
    x.textContent = text;
    return x;
  };

  function bounds(values) {
    const n = values.length, center = mean(values);
    const se = Math.sqrt(total(values.map(x => (x - center) ** 2)) / (n * (n - 1)));
    return [center - critical[n] * se, center + critical[n] * se];
  }
  function interval(values, display) {
    return values.length < 2 ? "Single schedule" : bounds(values).map(display).join(" to ");
  }

  function perSchedule(seed) {
    const active = mode.value === "all" ? modes : [mode.value];
    const records = active.flatMap(m => arms.map(a => index.get(key(seed, m, a))));
    const scores = {};
    for (const k of methods) scores[k] = mean(records.map(r => r[endpoint][k]));
    return { seed, records, scores, diff: scores.grid - scores.boost };
  }

  function drawScores(selected) {
    const records = selected.flatMap(s => s.records);
    const scores = Object.fromEntries(methods.map(k => [k, mean(selected.map(s => s.scores[k]))]));
    const scale = Math.max(.00001, ...Object.values(scores));
    el("transfer-target").textContent = endpoints[endpoint];
    el("transfer-bars").replaceChildren(...methods.map(k => {
      const line = document.createElement("div");
      line.dataset.model = k;
      const rail = document.createElement("div"), bar = document.createElement("i");
      bar.style.width = (100 * scores[k] / scale) + "%";
      rail.append(bar);
      line.append(node("span", models[k]), rail, node("strong", score(scores[k])));
      return line;
    }));
    el("transfer-sample").textContent = count(total(records.map(r => r.scored))) + " scored pairs across " +
      records.length + " runs · Each run has equal weight.";
    const diff = mean(selected.map(s => s.diff));
    el("transfer-gap").textContent = gap(diff);
    el("transfer-gap").dataset.direction = direction(diff);
    el("transfer-verdict").textContent = {
      trees: "Boosted trees have the lower observed score.",
      baseline: "The phase × load baseline has the lower observed score.",
      tie: "The scores agree at the displayed precision."
    }[direction(diff)];
    el("transfer-interval").textContent = selected.length > 1 ?
      "95% t interval " + interval(selected.map(s => s.diff), gap) : "One schedule · no interval";
    const best = methods.filter(k => k !== "boost").sort((a, b) => scores[a] - scores[b])[0];
    el("transfer-best").textContent = models[best] + " · " + score(scores[best]);
    el("transfer-best-gap").textContent = "Baseline minus boosted trees " + gap(scores[best] - scores.boost);
  }

  function drawSchedules(series) {
    const wins = series.filter(r => r.diff > 0).length;
    const width = Math.max(.00001, ...series.map(s => Math.abs(s.diff)));
    el("transfer-by-seed").textContent = "Boosted trees scored lower than phase × load in " + wins +
      " of " + series.length + " schedules for " + (endpoint === "pair" ? "the pair outcome" : "individual misses") +
      " with " + (mode.value === "all" ? "both traffic patterns combined." : (mode.value === "steady" ? "steady traffic." : "surge traffic."));
    const strip = el("transfer-strip");
    strip.style.setProperty("--schedules", series.length);
    strip.replaceChildren(...series.map(({seed, diff}) => {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.seed = seed;
      button.setAttribute("aria-pressed", String(String(seed) === schedule.value));
      const line = document.createElement("span"), mark = document.createElement("i");
      line.setAttribute("aria-hidden", "true");
      mark.style.height = (Math.abs(diff) / width * 48) + "%";
      mark.style[diff < 0 ? "top" : "bottom"] = "50%";
      button.dataset.direction = direction(diff);
      line.append(mark);
      button.append(node("span", seed), line, node("strong", gap(diff)));
      button.addEventListener("click", () => {
        schedule.value = schedule.value === String(seed) ? "all" : String(seed);
        render();
        strip.querySelector('[data-seed="' + seed + '"]').focus({preventScroll: true});
      });
      return button;
    }));
    el("transfer-reset").disabled = schedule.value === "all";
  }

  function drawRates(selected) {
    const payments = total(selected.flatMap(s => s.records.map(r => r.n)));
    el("transfer-pairing").textContent = "All " + count(payments) + " observed payments in the selection count here, including warmup. A allows 1,000 operations every 5.0 seconds and C allows 900 every 4.5 seconds. Both have a nominal rate of 200 operations/s.";
    const tradeoff = [];
    el("transfer-rows").replaceChildren(...Object.entries(outcomes).map(([field, [label, scale]]) => {
      const tr = document.createElement("tr");
      const title = node("th", label);
      title.scope = "row";
      tr.append(title);
      const [a, c] = arms.map(arm => selected.map(s => mean(s.records.filter(r => r.arm === arm)
        .map(r => 100 * r[field] * scale / r.n))));
      const changes = c.map((v, i) => v - a[i]);
      for (let i = 0; i < selected.length; i++) {
        if (!tradeoff[i]) tradeoff[i] = {};
        tradeoff[i][field] = changes[i];
      }
      const ci = node("td", interval(changes, signed));
      ci.className = "transfer-ci";
      tr.append(node("td", pct(mean(a))), node("td", pct(mean(c))), node("td", signed(mean(changes))), ci);
      tr.dataset.rate = field;
      return tr;
    }));
    const tradeCount = tradeoff.filter(x => x.late < -1e-10 && x.discordant > 1e-10).length;
    el("transfer-tradeoff").textContent = selected.length === 1 ?
      (tradeCount ? "In this schedule the shorter target reduced the share with both payments late but increased the share with just one late." :
        "In this schedule we did not see both a lower share with both payments late and a higher share with just one late.") :
      "At the shorter target, the share of pairs with both payments late fell while the share with only one late rose in " +
      tradeCount + " of " + selected.length + " selected schedules.";
    el("transfer-uncertainty").textContent = "We measure splits across different ledgers and five-second deadlines from actual dispatch. The first three rows count pairs. The last counts individual payments. Each traffic pattern has equal weight per schedule. Changes are percentage points (pp), calculated before rounding.";
  }

  function drawCapture(selected) {
    const records = selected.map(s => s.records.filter(r => r.recall.mean !== null)).filter(a => a.length);
    el("transfer-capture").hidden = !records.length || (endpoint !== "pair" && group.value !== "52");
    if (el("transfer-capture").hidden) return;
    el("capture-bars").replaceChildren(...methods.map(k => {
      const value = mean(records.map(rows => mean(rows.map(r => r.recall[k]))));
      const line = document.createElement("div");
      line.dataset.model = k;
      const rail = document.createElement("div"), bar = document.createElement("i");
      bar.style.width = (100 * value) + "%";
      rail.append(bar);
      line.append(node("span", models[k]), rail, node("strong", pct(100 * value)));
      return line;
    }));
    const active = total(records.map(a => a.length)), n = total(selected.map(s => s.records.length));
    el("capture-note").textContent = "The scale runs from 0 to 100%. We allocated ties proportionally at the cutoff. This retrospective check uses the full ranking within each run and does not test a live policy. " +
      (active === n ? "All runs in the selection had at least one event." : (n - active) + " runs without events are excluded from recall.");
  }

  function render() {
    const series = sample(group.value).map(perSchedule);
    const selected = series.filter(s => schedule.value === "all" || String(s.seed) === schedule.value);
    buttons.forEach(button => button.setAttribute("aria-pressed", String(button.dataset.transferMetric === endpoint)));
    drawScores(selected);
    drawSchedules(series);
    drawRates(selected);
    drawCapture(selected);
  }

  // The primary decision always uses the complete test series, independent of the
  // selected schedule, workload or prediction outcome used in the explorer.
  const normal = Object.fromEntries(["transfer-title", "transfer-training", "transfer-rule",
    "transfer-criterion", "transfer-basis", "transfer-evidence-title", "transfer-schedules"]
    .map(id => [id, el(id).textContent]));
  const seriesNames = {46: "Local · 8 schedules", 51: "Transfer · 4 hosted jobs", 52: "Alert check · 8 hosted jobs"};

  function primaryCheck(alerts) {
    const seeds = sample(group.value);
    const evidence = el("transfer-evidence");
    const format = alerts ? x => signed(100 * x) : gap;
    el("transfer-rule-series").textContent = seriesNames[group.value];
    el("transfer-rule").textContent = alerts ? "Did boosted trees improve alert recall?" : normal["transfer-rule"];
    el("transfer-criterion").textContent = alerts ?
      "The decision uses all eight fresh jobs. Boosted trees must capture more events than each baseline under both traffic patterns. All four combined 95% intervals for the recall gain must also lie above zero." :
      normal["transfer-criterion"];
    el("transfer-basis").textContent = alerts ?
      "Each value is boosted recall minus baseline recall in percentage points. Each job contributes four equally weighted runs to the combined interval. Positive values favor boosted trees." :
      normal["transfer-basis"];
    el("transfer-evidence-title").textContent = alerts ? "Recall gains in percentage points" : normal["transfer-evidence-title"];
    el("transfer-comparisons").hidden = false;
    if (alerts) el("transfer-comparisons").open = true;
    // An event-free run has no recall. Give each eligible run equal weight
    // within a job, then each eligible job equal weight in the comparison.
    const missing = alerts && runs.filter(r => host(r.seed) === "52" && r.recall.mean === null).length;
    const eligible = (seed, active) => active.flatMap(m => arms.map(arm =>
      index.get(key(seed, m, arm)))).filter(r => !alerts || r.recall.mean !== null);
    if (alerts && (seeds.some(seed => !eligible(seed, modes).length) ||
        modes.some(m => !seeds.some(seed => eligible(seed, [m]).length)))) {
      evidence.replaceChildren();
      el("transfer-comparisons").hidden = true;
      el("transfer-decision").textContent = "Inconclusive. Recall was undefined in " + missing +
        " runs with no qualifying events. The complete comparison is unavailable.";
      return;
    }
    if (missing) el("transfer-basis").textContent = "Recall gains in percentage points compare boosted trees with each baseline. We excluded " +
      missing + " event-free runs from recall and averaged eligible runs equally within each job.";
    let wins = 0, aboveZero = 0;
    evidence.replaceChildren(...methods.filter(k => k !== "boost").map(k => {
      const gains = active => seeds.map(seed => eligible(seed, active)).filter(rows => rows.length)
        .map(rows => mean(rows.map(r => alerts ? r.recall.boost - r.recall[k] : r.pair[k] - r.pair.boost)));
      const separate = modes.map(m => mean(gains([m])));
      const joint = gains(modes);
      wins += separate.filter(x => x > 0).length;
      if (bounds(joint)[0] > 0) aboveZero++;
      const tr = document.createElement("tr"), title = node("th", models[k]);
      title.scope = "row";
      tr.append(title, ...separate.map(x => node("td", format(x))), node("td", interval(joint, format)));
      return tr;
    }));
    const pass = wins === 8 && aboveZero === 4;
    const answer = pass ? "Yes, in this series." : "No, in this series the evidence falls short.";
    el("transfer-decision").textContent = answer + " Boosted trees had " +
      (alerts ? "higher recall in " : "lower Brier scores in ") + wins +
      " of 8 workload comparisons. " + aboveZero + " of 4 combined intervals lay entirely above zero.";
  }

  function changeGroup() {
    const alerts = group.value === "52";
    const intro = el("transfer-alerts"), decision = el("transfer-decision-block"), capture = el("transfer-capture");
    el("transfer-title").textContent = alerts ? "Which pairs should enter the top 10% for review?" : normal["transfer-title"];
    el("transfer-training").textContent = alerts ?
      "We ranked pairs after each run and shared remaining places proportionally among ties at the cutoff. This is an offline ranking check. We did not deploy a live alert policy." :
      (data.training || normal["transfer-training"]);
    el("capture-title").textContent = alerts ? "Recall at the 10% cutoff" : "Can checking 10% of pairs find uneven outcomes?";
    el("transfer-schedules").textContent = alerts ? "How did Brier scores vary by schedule?" : normal["transfer-schedules"];
    el("transfer-alert-link").hidden = alerts || !allGroups.includes("52");
    intro.hidden = !alerts;
    el("transfer-brier-label").hidden = !alerts;
    if (alerts) intro.append(capture, decision);
    else {
      el("transfer-breakdown").before(decision);
      el("transfer-payments").before(capture);
    }
    primaryCheck(alerts);
    schedule.replaceChildren(new Option("All", "all"), ...sample(group.value).map(s => new Option(String(s), s)));
    render();
  }

  // All run scores are exported so that any selection can be reconstructed.
  function exportRuns() {
    const cols = ["seed", "mode", "arm", "n", "split", "discordant", "late", "hit", "scored"];
    const keys = [...Object.keys(endpoints), "recall"].flatMap(k => methods.map(m => [k, m]));
    const lines = [[...cols, ...keys.map(([k, m]) => k + "_" + m)].join(",")];
    for (const r of runs) lines.push([...cols.map(k => r[k]), ...keys.map(([k, m]) => r[k][m])].join(","));
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([lines.join("\r\n") + "\r\n"], { type: "text/csv;charset=utf-8" }));
    link.download = "ledger-model-transfer.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  el("transfer-host").hidden = allGroups.length < 2;
  group.replaceChildren(...allGroups.map(g => new Option(seriesNames[g], g)));
  mode.replaceChildren(new Option("All traffic", "all"), new Option("Steady · 100/s", "steady"),
    new Option("Surge · 120/240/s", "surge"));
  if (data.training) el("transfer-training").textContent = data.training;
  el("transfer-design").textContent = data.description ||
    "Each 30-second run used steady traffic at 100 payments/s or alternated between 120 and 240 payments/s in random order within two-second blocks. Two distinct validators received traffic through relays with 10, 55 and 180 ms delays. One path used contiguous bursts and the other shuffled the same bins. These delay levels were absent from training.";
  el("transfer-download-note").textContent = "The CSV includes all " + runs.length + " test runs and both outcomes." +
    (allGroups.length > 1 ? " Each series is shown separately. Their scores are never pooled." : "");
  group.addEventListener("change", () => {
    if (location.hash === "#transfer" || location.hash === "#alerts") {
      history.replaceState(null, "", group.value === "52" ? "#alerts" : "#transfer");
    }
    changeGroup();
  });
  function followHash() {
    if (location.hash === "#alerts" && allGroups.includes("52")) {
      group.value = "52";
      mode.value = "all";
      endpoint = "pair";
      changeGroup();
    } else if (location.hash === "#transfer" && group.value === "52") {
      group.value = allGroups[0];
      changeGroup();
    }
  }
  window.addEventListener("hashchange", followHash);
  mode.addEventListener("change", render);
  schedule.addEventListener("change", render);
  buttons.forEach(button => button.addEventListener("click", () => {
    endpoint = button.dataset.transferMetric;
    render();
  }));
  el("transfer-csv").addEventListener("click", exportRuns);
  el("transfer-reset").addEventListener("click", () => { schedule.value = "all"; render(); });
  changeGroup();
  followHash();
  const earlier = Number(el("payment-count").textContent.replace(/,/g, ""));
  el("payment-count").textContent = count(earlier + total(runs.map(r => r.n)));
  el("transfer-tab").hidden = false;
  el("transfer-tab").parentElement.classList.add("with-transfer");
})();
