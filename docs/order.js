"use strict";

(() => {
  const { pairs, traces } = window.PILOT;
  const sample = el("schedule"), trace = el("trace-seed");
  const schedules = traces.map(t => t.seed);
  const studies = [
    ["periodic", "Periodic", "Original order", r => r.periodic],
    ["original", "Irregular", "Original order", r => !r.periodic && !r.reverse],
    ["reversed", "Irregular", "Reversed order", r => !r.periodic && r.reverse],
    ["balanced", "Irregular", "Both orders", r => !r.periodic]
  ];
  const selected = { name: "balanced" };
  const seedOptions = () => schedules.map(s => new Option("Schedule " + s, s));
  sample.replaceChildren(new Option("All schedules", "all"), ...seedOptions());
  trace.replaceChildren(...seedOptions());

  function totals(matches, target) {
    const runs = matches.filter(r => r.ms === target);
    const sum = key => runs.reduce((acc, r) => acc + r[key], 0);
    const n = sum("n"), late = sum("burst_later"), early = sum("shuffle_later");
    const ties = sum("ties");
    if (!n || late + early + ties !== n) throw Error("Inconsistent paired data");
    return { n, late, early, ties, gap: 100 * (late - early) / n };
  }

  function contrast(rows, seed) {
    const matches = rows.filter(r => seed === "all" || seed === r.seed);
    const base = totals(matches, 5000), fast = totals(matches, 4500);
    if (base.n !== fast.n) throw Error("Unmatched targets");
    return { base, fast, shift: fast.gap - base.gap };
  }

  // Intervals use the four schedule means. Payments can share a ledger.
  const results = studies.map(([id, pattern, order, filter]) => {
    const rows = pairs.filter(filter);
    const bySeed = Object.fromEntries(["all", ...schedules].map(s => [s, contrast(rows, s)]));
    const mean = bySeed.all.shift;
    const ss = schedules.reduce((acc, s) => acc + (bySeed[s].shift - mean) ** 2, 0);
    if (schedules.length !== 4) throw Error("Expected four matched schedules");
    const halfWidth = 3.182446305284263 * Math.sqrt(ss / 12);
    bySeed.all.ci = [mean - halfWidth, mean + halfWidth];
    return { id, pattern, order, bySeed };
  });

  function inspect() {
    const { pattern, order, bySeed } = results.find(r => r.id === selected.name);
    const { base, fast, shift, ci } = bySeed[sample.value];
    el("order-label").textContent = pattern + " · " + order;
    el("shift").textContent = signed(shift);
    el("uncertainty").textContent = ci ? "95% t interval from " + signed(ci[0]) + " to " + signed(ci[1]) + " pp" :
      "Schedule " + sample.value + " · single estimate";
    el("counts").innerHTML = [["late", "Bursty later"], ["early", "Shuffled later"],
      ["ties", "Same ledger"], ["gap", "Gap (pp)"]].map(([key, label]) => {
      const format = key === "gap" ? signed : count;
      return '<tr><th scope="row">' + label + '</th><td>' + format(base[key]) +
        '</td><td>' + format(fast[key]) + '</td></tr>';
    }).join("");
    el("pair-total").textContent = count(base.n) + " payment pairs per target";
    for (const row of el("order-chart").children)
      row.setAttribute("aria-pressed", String(row.dataset.study === selected.name));
  }

  function plot() {
    const seed = sample.value;
    const extent = seed === "all" ? 4 : Math.max(2, ...results.map(r => Math.ceil(Math.abs(r.bySeed[seed].shift))));
    const pos = n => 50 + 50 * n / extent;
    el("interval-legend").hidden = seed !== "all";
    el("order-chart").replaceChildren(...results.map(study => {
      const { shift, ci } = study.bySeed[seed];
      const button = document.createElement("button");
      button.type = "button";
      button.className = "estimate";
      button.dataset.study = study.id;
      const interval = ci ? '<i style="left:' + pos(ci[0]) + '%;width:' +
        (pos(ci[1])-pos(ci[0])) + '%"></i>' : "";
      button.innerHTML = '<span>' + study.pattern + '<small>' + study.order +
        '</small></span><span class="range" aria-hidden="true">' + interval +
        '<b style="left:' + pos(shift) + '%"></b></span><strong>' + signed(shift) + ' pp</strong>';
      button.addEventListener("click", () => { selected.name = study.id; inspect(); });
      return button;
    }));
    el("axis").innerHTML = '<span>−' + extent + '</span><span>0</span><span>+' + extent + ' pp</span>';
    el("order-rows").innerHTML = ["all", ...schedules].map(s =>
      '<tr' + (s === seed ? ' class="chosen"' : '') + '><th scope="row">' +
      (s === "all" ? "All" : s) + '</th>' +
      results.map(r => '<td>' + signed(r.bySeed[s].shift) + '</td>').join("") + '</tr>').join("");
    inspect();
  }

  function showTrace() {
    const data = traces.find(t => t.seed === trace.value);
    const first = pairs.find(r => !r.periodic && !r.reverse && r.seed === data.seed).first;
    el("trace-note").textContent = "In schedule " + data.seed + ", the " +
      (first === "burst" ? "bursty" : "shuffled") +
      " path sent first in each original pair. Reversing the order kept these delays in place.";
    const strips = [["Bursty", data.burst_ms], ["Shuffled", data.shuffle_ms]];
    el("traces").innerHTML = strips.map(([label, bins]) => {
      const marks = bins.map((v, i) => v === 120 ? '<rect x="' + i + '" width="1" height="1"/>' : "").join("");
      return '<div><b>' + label + '</b><svg role="img" aria-label="' + label +
        ' path, 90 of 450 bins at 120 milliseconds" viewBox="0 0 450 1" preserveAspectRatio="none">' +
        marks + '</svg></div>';
    }).join("") + '<div><b></b><span><span>0 s</span><span>15 s</span><span>30 s</span><span>45 s</span></span></div>';
  }

  function download() {
    const lines = ["schedule,comparison,target_ms,pairs,bursty_later,shuffled_later,same_ledger,gap_pp,shift_pp,lower95_pp,upper95_pp"];
    for (const seed of ["all", ...schedules]) {
      for (const r of results) {
        const { base, fast, shift, ci } = r.bySeed[seed];
        for (const [ms, k] of [[5000, base], [4500, fast]]) {
          lines.push([seed, r.id, ms, k.n, k.late, k.early, k.ties, k.gap.toFixed(6),
            shift.toFixed(6), ...(ci ? ci.map(v => v.toFixed(6)) : ["", ""])].join(","));
        }
      }
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([lines.join("\r\n") + "\r\n"], {type: "text/csv;charset=utf-8"}));
    a.download = "ledger-inclusion-by-order.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  function view() {
    // Keep the active measurement when following an in-page link such as #method.
    const destinations = new Map([["", "timing"], ["#deadlines", "timing"],
      ["#order", "order"], ["#capacity", "capacity"], ["#ingress", "ingress"], ["#transfer", "transfer"], ["#alerts", "transfer"]]);
    if (!destinations.has(location.hash)) return;
    const requested = destinations.get(location.hash);
    const current = el(requested + "-tab").hidden ? "timing" : requested;
    for (const id of ["timing", "order", "capacity", "ingress", "transfer"]) {
      el(id + "-view").hidden = id !== current;
      const tab = el(id + "-tab");
      if (id === current) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
    }
    el("method-source").href = "https://github.com/tuanminhpham/ledger-payment-bench/tree/main/" +
      ({ capacity: "rate-test", ingress: "ingress-test", transfer: "transfer-test" }[current] || "crossover");
    if (current === "timing") render();
  }
  sample.addEventListener("change", () => {
    plot();
    if (sample.value !== "all") { trace.value = sample.value; showTrace(); }
  });
  trace.addEventListener("change", showTrace);
  el("order-csv").addEventListener("click", download);
  window.addEventListener("hashchange", view);
  plot();
  showTrace();
  view();
})();
