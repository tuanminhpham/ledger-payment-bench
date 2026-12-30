"use strict";

(() => {
  const data = window.RATE_TEST;
  const arms = [
    { id: "A", seconds: "5.0", cap: 1000, capacity: "200" },
    { id: "B", seconds: "4.5", cap: 1000, capacity: "222.2" },
    { id: "C", seconds: "4.5", cap: 900, capacity: "200" }
  ];
  const comparisons = [
    { left: "C", right: "A", name: "Equal nominal rate" },
    { left: "B", right: "A", name: "Same batch limit" },
    { left: "B", right: "C", name: "Same interval" }
  ];
  const metrics = {
    split: {
      label: "Pairs in different ledgers",
      text: "A pair splits when its payments enter different ledgers. The denominator includes pairs in the same ledger.",
      unit: "pairs", outcome: "split risk"
    },
    hit: {
      label: "On time from actual send",
      text: "A successful payment counts if the observer received its ledger within five seconds of actual dispatch.",
      unit: "payments", outcome: "on-time share"
    },
    planned_hit: {
      label: "On time from planned send",
      text: "The five-second clock starts at the scheduled send time, including any delay at the sender.",
      unit: "payments", outcome: "on-time share"
    }
  };
  const seeds = [2400, 2401, 2402, 2403];
  const choices = ["all", ...seeds];
  const byRun = new Map();
  const key = (arm, seed) => arm + "-" + seed;

  // Leave the other measurements usable if this data file is absent or incomplete.
  if (!Array.isArray(data) || data.length !== seeds.length * arms.length) return;
  for (const run of data) {
    if (!run || run.n !== 5700 || !seeds.includes(run.seed) ||
        !arms.some(a => a.id === run.arm) ||
        !["split", "hit", "planned_hit", "burst_later", "shuffle_later"].every(k =>
          Number.isInteger(run[k]) && run[k] >= 0 && run[k] <= run.n) ||
        run.split > run.n / 2 || run.split !== run.burst_later + run.shuffle_later) return;
    byRun.set(key(run.arm, run.seed), run);
  }
  if (byRun.size !== data.length) return;

  function summarize(field, arm, seed) {
    const runs = seed === "all" ? seeds : [seed];
    const sum = k => runs.reduce((n, s) => n + byRun.get(key(arm, s))[k], 0);
    const denominator = sum("n") / (field === "split" ? 2 : 1);
    const numerator = sum(field);
    return { numerator, denominator, percent: 100 * numerator / denominator };
  }

  function compareArms(field, seed, { left, right }) {
    const difference = s => summarize(field, left, s).percent - summarize(field, right, s).percent;
    if (seed !== "all") return { value: difference(seed) };
    // Each independent schedule contributes one paired difference.
    const changes = seeds.map(difference);
    const value = changes.reduce((a, b) => a + b, 0) / changes.length;
    const ss = changes.reduce((a, b) => a + (b - value) ** 2, 0);
    const halfWidth = 3.182446305284263 * Math.sqrt(ss / (seeds.length * (seeds.length - 1)));
    return { value, ci: [value - halfWidth, value + halfWidth] };
  }

  const selector = el("cap-schedule");
  const controls = [...document.querySelectorAll("#capacity-view [data-metric]")];
  selector.replaceChildren(new Option("All schedules", "all"),
    ...seeds.map(s => new Option("Schedule " + s, String(s))));
  const ciText = ci => "95% t interval " + signed(ci[0]) + " to " + signed(ci[1]) + " pp";
  let metric = "split";

  function display() {
    const seed = selector.value === "all" ? "all" : Number(selector.value);
    const mode = metrics[metric];
    for (const button of controls) {
      button.setAttribute("aria-pressed", String(metric === button.dataset.metric));
    }
    el("cap-measure").textContent = mode.label;
    el("cap-explanation").textContent = mode.text;
    el("cap-bars").innerHTML = arms.map(({ id, seconds, cap, capacity }) => {
      const { numerator, denominator, percent } = summarize(metric, id, seed);
      return '<div class="cap-arm cap-' + id + '"><div class="cap-label"><span><b>' + id +
        '</b>' + seconds + ' s · ' + count(cap) + ' ops/ledger</span><strong>' +
        percent.toFixed(2) + '%</strong></div><div class="rail" aria-hidden="true"><div style="width:' +
        percent + '%"></div></div><div class="cap-base"><span>' + capacity +
        ' ops/s</span><span>' + count(numerator) + ' of ' + count(denominator) + ' ' +
        mode.unit + '</span></div></div>';
    }).join("");

    const changes = comparisons.map(c => compareArms(metric, seed, c));
    const { value, ci } = changes[0];
    el("cap-effect").textContent = signed(value);
    el("cap-interpretation").textContent = "Compared with A, C had " +
      (value > 0 ? "a higher " : value < 0 ? "a lower " : "the same ") + mode.outcome + ".";
    el("cap-interval").textContent = ci ? ciText(ci) : "Schedule " + seed + " · single estimate";
    el("cap-others").innerHTML = comparisons.slice(1).map(({ left, right, name }, i) => {
      const change = changes[i + 1];
      return '<div><div class="pairlabel"><span>' + left + ' − ' + right + ' · ' +
        name + '</span><strong>' + signed(change.value) + ' pp</strong></div>' +
        (change.ci ? '<small>' + ciText(change.ci) + '</small>' : '') + '</div>';
    }).join("");

    el("cap-details").textContent = mode.label + ". Each row compares the same planned workload across three configurations.";
    el("cap-caption").textContent = mode.label + ", differences by schedule in percentage points";
    el("cap-rows").innerHTML = choices.map(s => {
      const cells = comparisons.map(c => '<td>' + signed(compareArms(metric, s, c).value) + '</td>');
      return '<tr' + (seed === s ? ' class="chosen"' : '') + '><th scope="row">' +
        (s === "all" ? "All" : s) + '</th>' + cells.join("") + '</tr>';
    }).join("");
  }

  function download() {
    const lines = ["schedule,metric,unit,left_arm,right_arm,left_count,left_total,left_pct,right_count,right_total,right_pct,change_pp,lower95_pp,upper95_pp"];
    for (const seed of choices) {
      for (const [field, mode] of Object.entries(metrics)) {
        for (const c of comparisons) {
          const { value, ci } = compareArms(field, seed, c);
          const counts = [c.left, c.right].flatMap(id => {
            const m = summarize(field, id, seed);
            return [m.numerator, m.denominator, m.percent.toFixed(6)];
          });
          lines.push([seed, field, mode.unit, c.left, c.right, ...counts,
            value.toFixed(6), ...(ci ? ci.map(v => v.toFixed(6)) : ["", ""])].join(","));
        }
      }
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([lines.join("\r\n") + "\r\n"], { type: "text/csv;charset=utf-8" }));
    link.download = "ledger-capacity-comparisons.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  selector.addEventListener("change", display);
  controls.forEach(button => button.addEventListener("click", () => {
    metric = button.dataset.metric;
    display();
  }));
  el("cap-csv").addEventListener("click", download);
  display();
  el("payment-count").textContent = count(243000 + data.reduce((n, r) => n + r.n, 0));
  el("capacity-tab").hidden = false;
})();
