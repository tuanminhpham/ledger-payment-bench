"use strict";

(() => {
  const data = window.INGRESS_TEST;
  const schedules = [3500, 3501, 3502, 3503];
  const choices = ["all", ...schedules];
  const arms = ["A", "C"];
  const conditions = ["contrast", "identical"];
  const labels = { contrast: "Contrasting delays", identical: "Identical delays" };
  const outcomes = {
    split: {
      label: "Payments in different ledgers",
      definition: "Count each pair whose payments entered different ledgers. All pairs contribute to the denominator.",
      unit: "pairs"
    },
    discordant: {
      label: "Exactly one payment on time",
      definition: "Count each pair where only one payment met the five-second deadline from its actual send. Both payments can enter the same ledger and still differ on this measure.",
      unit: "pairs"
    },
    hit: {
      label: "On time from actual send",
      definition: "Count successful payments observed within five seconds of actual dispatch. The denominator includes every attempt.",
      unit: "payments"
    },
    planned_hit: {
      label: "On time from planned send",
      definition: "Start the five-second clock at the scheduled send time to include delays at the sender. The denominator includes every attempt.",
      unit: "payments"
    }
  };

  // Only display a full set of matched configurations and delay conditions.
  const runs = new Map();
  const key = (seed, mode, arm) => [seed, mode, arm].join("-");
  if (!Array.isArray(data) || data.length !== schedules.length * arms.length * conditions.length) return;
  for (const run of data) {
    if (!run || !schedules.includes(run.seed) || !conditions.includes(run.mode) ||
        !arms.includes(run.arm) || run.n !== 5700) return;
    for (const field of Object.keys(outcomes)) {
      const max = outcomes[field].unit === "pairs" ? run.n / 2 : run.n;
      if (!Number.isInteger(run[field]) || run[field] < 0 || run[field] > max) return;
    }
    runs.set(key(run.seed, run.mode, run.arm), run);
  }
  if (runs.size !== data.length) return;

  function rateFor(seed, mode, arm, field) {
    const subset = (seed === "all" ? schedules : [seed]).map(s => runs.get(key(s, mode, arm)));
    const sum = k => subset.reduce((n, run) => n + run[k], 0);
    const numerator = sum(field);
    const denominator = sum("n") / (outcomes[field].unit === "pairs" ? 2 : 1);
    return { numerator, denominator, percent: 100 * numerator / denominator };
  }

  function summarize(values) {
    const mean = values.reduce((a, b) => a + b, 0) / values.length;
    if (values.length === 1) return { mean };
    const ss = values.reduce((total, value) => total + (value - mean) ** 2, 0);
    const halfWidth = 3.182446305284263 * Math.sqrt(ss / (values.length * (values.length - 1)));
    return { mean, ci: [mean - halfWidth, mean + halfWidth] };
  }

  function contrast(seed, field) {
    // Calculate the difference of the two changes within each schedule before
    // estimating uncertainty, preserving the pairing across all four runs.
    const subset = seed === "all" ? schedules : [seed];
    const bySchedule = subset.map(s => {
      const [different, same] = conditions.map(mode =>
        rateFor(s, mode, "C", field).percent - rateFor(s, mode, "A", field).percent);
      return [different, same, different - same];
    });
    return [0, 1, 2].map(i => summarize(bySchedule.map(row => row[i])));
  }

  const selector = el("ingress-schedule");
  const controls = [...document.querySelectorAll("[data-ingress-metric]")];
  selector.replaceChildren(new Option("All schedules", "all"),
    ...schedules.map(seed => new Option("Schedule " + seed, String(seed))));
  let selected = "split";
  const interval = ci => "95% t interval " + signed(ci[0]) + " to " + signed(ci[1]) + " pp";

  function display() {
    const seed = selector.value === "all" ? "all" : Number(selector.value);
    const outcome = outcomes[selected];
    for (const button of controls) {
      button.setAttribute("aria-pressed", String(selected === button.dataset.ingressMetric));
    }
    el("ingress-measure").textContent = outcome.label;
    el("ingress-definition").textContent = outcome.definition;
    el("ingress-bars").innerHTML = conditions.map(mode => {
      const bars = arms.map(arm => {
        const r = rateFor(seed, mode, arm, selected);
        return '<div class="ingress-arm cap-' + arm + '"><b>' + arm +
          '</b><div class="rail" aria-hidden="true"><div style="width:' + r.percent +
          '%"></div></div><strong>' + r.percent.toFixed(2) + '%</strong><small>' +
          count(r.numerator) + ' of ' + count(r.denominator) + ' ' + outcome.unit + '</small></div>';
      });
      return '<div class="ingress-group"><h4>' + labels[mode] + '</h4>' + bars.join("") + '</div>';
    }).join("");

    const changes = contrast(seed, selected);
    const { mean, ci } = changes[2];
    el("ingress-effect").textContent = signed(mean);
    el("ingress-reading").textContent = "For " + outcome.label.toLowerCase() + ", C − A was " +
      (mean > 0 ? "higher with contrasting delays." : mean < 0 ?
        "lower with contrasting delays." : "the same in both observed conditions.");
    el("ingress-interval").textContent = ci ? interval(ci) : "Schedule " + seed + " · single estimate";
    el("ingress-effects").innerHTML = conditions.map((mode, i) => {
      const estimate = changes[i];
      return '<div><div class="pairlabel"><span>' + labels[mode] + ' · C − A</span><strong>' +
        signed(estimate.mean) + ' pp</strong></div>' +
        (estimate.ci ? '<small>' + interval(estimate.ci) + '</small>' : '') + '</div>';
    }).join("");

    el("ingress-summary").textContent = outcome.label + ". All columns show percentage points (pp).";
    el("ingress-caption").textContent = outcome.label + ", changes within each delay condition and their difference";
    el("ingress-rows").innerHTML = choices.map(s => {
      const cells = contrast(s, selected).map(c => '<td>' + signed(c.mean) + '</td>');
      return '<tr' + (seed === s ? ' class="chosen"' : '') + '><th scope="row">' +
        (s === "all" ? "All" : s) + '</th>' + cells.join("") + '</tr>';
    }).join("");
  }

  function download() {
    const columns = ["schedule", "outcome", "unit"];
    for (const mode of conditions) {
      for (const arm of arms) {
        for (const k of ["count", "total", "pct"]) columns.push([mode, arm, k].join("_"));
      }
    }
    for (const name of ["contrast_C_minus_A", "identical_C_minus_A", "difference"]) {
      for (const k of ["pp", "lower95_pp", "upper95_pp"]) columns.push(name + "_" + k);
    }
    const lines = [columns.join(",")];
    for (const seed of choices) {
      for (const [field, outcome] of Object.entries(outcomes)) {
        const row = [seed, field, outcome.unit];
        for (const mode of conditions) {
          for (const arm of arms) {
            const r = rateFor(seed, mode, arm, field);
            row.push(r.numerator, r.denominator, r.percent.toFixed(6));
          }
        }
        for (const { mean, ci } of contrast(seed, field)) {
          row.push(mean.toFixed(6), ...(ci ? ci.map(n => n.toFixed(6)) : ["", ""]));
        }
        lines.push(row.join(","));
      }
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([lines.join("\r\n") + "\r\n"], { type: "text/csv;charset=utf-8" }));
    link.download = "ledger-entry-validators.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  selector.addEventListener("change", display);
  controls.forEach(button => button.addEventListener("click", () => {
    selected = button.dataset.ingressMetric;
    display();
  }));
  el("ingress-csv").addEventListener("click", download);
  display();
  const capacityCount = el("capacity-tab").hidden ? 0 : window.RATE_TEST.reduce((n, run) => n + run.n, 0);
  el("payment-count").textContent = count(243000 + capacityCount + data.reduce((n, run) => n + run.n, 0));
  el("ingress-tab").hidden = false;
  el("ingress-tab").parentElement.classList.add("with-ingress");
})();

(() => {
  const data = window.FORECAST_TEST;
  if (!data || el("ingress-tab").hidden) return;
  const kind = el("forecast-condition");
  const names = {constant: "Earlier runs", marginal: "Separate paths", time_bins: "Per second", paired: "Paired history"};
  const series = ["mean_absolute_errors_pp", "contrast", "identical"];
  const largest = Math.max(.01, ...series.flatMap(k => Object.values(data[k])));
  function redraw(){
    const values = data[kind.value];
    el("forecast-bars").replaceChildren(...Object.entries(names).map(([k,name]) => {
      const row = document.createElement("div");
      const label = document.createElement("span"), rail = document.createElement("div");
      const bar = document.createElement("i"), number = document.createElement("strong");
      label.textContent = name;
      number.textContent = values[k].toFixed(2) + " pp";
      bar.style.width = (100 * values[k] / largest) + "%";
      rail.append(bar);
      row.append(label,rail,number);
      return row;
    }));
  }
  el("forecast-summary").textContent = "The mean from earlier runs had the lowest error in both conditions. Across all 16 test runs, the error with paired history minus the per-second error was " +
    signed(data.paired_minus_bins_pp) + " pp. The descriptive 95% interval ran from " +
    signed(data.ci95_pp[0]) + " to " + signed(data.ci95_pp[1]) + " pp.";
  kind.addEventListener("change",redraw);
  redraw();
  el("forecast").hidden=false;
})();
