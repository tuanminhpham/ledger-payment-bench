(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const data = window.LIVE_RESULTS;
  if (!data || !data.runs?.length) { $("error").hidden = false; return; }
  const names = {
    boost: "Boosted trees", grid: "Phase × load", phase: "Phase bins",
    logit: "Logistic regression", clock: "Every tenth pair",
    boost100: "Boosted trees · 100", grid100: "Phase × load · 100"
  };
  const num = n => n.toLocaleString("en-US");
  const fmt = (n, d = 2) => n == null ? "—" : n.toFixed(d);
  const pct = n => n == null ? "—" : fmt(n) + "%";
  const signed = n => n == null ? "—" : (n > .0049999 ? "+" : n < -.0049999 ? "−" : "") + fmt(Math.abs(n));
  const interval = c => c.ci ? "[" + c.ci.map(signed).join(", ") + "]" : "—";
  const pvalue = c => c.sign_p == null ? "—" : c.sign_p < .001 ? "<0.001" : fmt(c.sign_p, 3);
  const unit = n => n == null ? "—" : fmt(n, n < 1 ? 3 : 2) + " ms";
  const entries = obj => Object.entries(obj);
  const seeds = data.groups.all.seeds;
  let seed = seeds[0], limit = 10;
  const selection = () => $("group").value;
  const current = () => data.groups[selection()];
  const runs = () => data.runs.filter(r => ["all", r.mode, r.arm].includes(selection()));
  const pair = () => limit === 10 ? ["boost", "grid"] : ["boost100", "grid100"];
  const contrast = g => limit === 10 ? g.comparisons.grid : g.secondary_comparison;
  const row = (label, cells, active = false) =>
    '<tr' + (active ? ' class="active"' : '') + '><th scope="row">' + label + '</th>' +
      cells.map(v => "<td>" + v + "</td>").join("") + "</tr>";
  const track = (width, cls) => '<div class="rail"><i class="' + cls +
    '" style="width:' + width + '%"></i></div>';

  function drawChart(g) {
    const list = limit === 10 ? ["boost", "grid", "phase", "logit", "clock"] : pair();
    const c = contrast(g);
    $("tag").textContent = limit === 10 ? (selection() === "all" ? "Primary" : "Subgroup") : "Sensitivity";
    $("population").textContent = num(g.scored) + " eligible pairs · " + num(g.events) +
      " cases · " + num(g.scored / 10) + " reviews per rule";
    $("bars").innerHTML = list.map(k => {
      const r = g.methods[k].recall_pct;
      return '<div class="bar"><span>' + names[k].split(" ·")[0] + '</span>' +
        track(r ?? 0, k.startsWith("boost") ? "blue" : k.startsWith("grid") ? "teal" : "") +
        '<b>' + pct(r) + '</b></div>';
    }).join("");
    $("averages").textContent = "Recall is the share of cases caught. We average runs within schedules, then average schedules. " +
      num(g.valid_seeds.length) + " of " + num(g.seeds.length) +
      " schedules contribute to the mean. The scale runs from 0% to 100%.";
    $("gain").textContent = signed(c.mean);
    $("range").textContent = c.ci ? "95% interval " + interval(c) + " pp" : "Interval unavailable";
    if (c.ci) {
      const bound = Math.ceil(Math.max(1, Math.abs(c.ci[0]), Math.abs(c.ci[1])) * 1.1);
      const pos = n => 50 + n / bound * 50;
      $("axis").innerHTML = '<div class="line"><i style="left:' + pos(c.ci[0]) +
        '%;width:' + (pos(c.ci[1]) - pos(c.ci[0])) + '%"></i><b style="left:' + pos(c.mean) +
        '%"></b></div><div class="row"><span>−' + bound + ' pp</span><span>0</span><span>+' +
        bound + ' pp</span></div>';
    } else { $("axis").replaceChildren(); }
    $("wins").textContent = "Trees led on " + c.wins + " of " + c.seeds.length +
      " schedules. " + (c.ties ? "Ties " + c.ties + ". " : "") + "Two-sided sign test p " +
      (c.sign_p != null && c.sign_p >= .001 ? "= " : "") + pvalue(c) + ".";
    $("interpret").textContent = !c.ci ? "At least two complete schedules are needed." :
      c.ci[0] > 0 ? "The entire interval favors boosted trees." :
      c.ci[1] < 0 ? "The entire interval favors the phase × load table." :
      "The interval includes zero. These runs leave the direction of the difference uncertain.";
    $("rule-title").textContent = "Full experiment · " + (data.passed ? "criterion met." : "criterion unmet.");
    $("rule-body").textContent = "At equal review volume, the 10-credit test requires a positive lower bound against phase × load " +
      "across all runs, a positive mean difference in each workload and ledger setting, and cases in every run.";
    $("criterion").textContent = $("rule-title").textContent + " " + $("rule-body").textContent;
  }

  function drawBounds(g) {
    const diagnostic = data.limits?.[selection()];
    $("ceiling").hidden = !diagnostic || !g.valid_seeds.length;
    if ($("ceiling").hidden) return;
    const v = diagnostic.values;
    const observed = v["boost_cap" + limit + "_fit" + limit];
    const bound = v["upper" + limit];
    $("bounds").innerHTML = [
      ["Trees · live", observed, "blue"], ["Best possible · " + limit + " credits", bound, "teal"],
      ["Trees · retrospective", v.boost_retro, ""]
    ].map(([label, value, color]) => '<div class="bar"><span>' + label + '</span>' +
      track(value, color) + '<b>' + pct(value) + '</b></div>').join("");
    const phrase = limit === 10 ?
      "Retrospective tree recall exceeded the 10-credit ceiling in " + diagnostic.above.boost +
      " of " + runs().filter(r => r.events).length + " runs with cases." :
      "With 10 credits the ceiling was " + pct(v.upper10) + ".";
    $("headroom").textContent = "The gap between live tree recall and the best feasible schedule was " +
      fmt(Math.max(0, bound - observed)) + " pp. " + phrase;
    $("factorial").innerHTML = [[10,10],[100,10],[10,100],[100,100]].map(([cap, fit]) => {
      const key = "_cap" + cap + "_fit" + fit;
      return row(cap === fit ? "Live" : "Replay", [cap, fit, pct(v["boost" + key]), pct(v["grid" + key])],
        cap === limit && cap === fit);
    }).join("");
    $("decompose").textContent = "Holding the original tree cutoff fixed, raising the limit from 10 to " +
      "100 credits changed recall by " + signed(v.boost_cap100_fit10 - v.boost_cap10_fit10) +
      " pp. Recalibrating at 100 credits then changed it by " +
      signed(v.boost_cap100_fit100 - v.boost_cap100_fit10) + " pp.";
  }

  function drawAllocation(g) {
    $("allocation").innerHTML = pair().map(k => {
      const m = g.methods[k];
      return '<div class="alloc"><div class="row"><b>' + names[k].split(" ·")[0] +
        '</b><span>' + num(m.forced) + ' of ' + num(m.alerts) + ' forced · ' + pct(m.forced_pct) +
        '</span></div><div class="rail hatch"><i class="blue" style="width:' +
        (100 - m.forced_pct) + '%"></i></div></div>';
    }).join("");
    $("buffer-explain").textContent = "Moving from 10 to 100 credits and recalibrating the cutoffs changed " +
      "tree recall by " + signed(g.boost_capacity_change.mean) + " pp and table recall by " +
      signed(g.grid_capacity_change.mean) + " pp. Total reviews stayed fixed.";
    $("methods").innerHTML = entries(names).map(([k, name]) => {
      const m = g.methods[k];
      return row(name, [pct(m.recall_pct), pct(m.pooled_precision_pct), num(m.tp), num(m.forced),
        num(m.forced_expiry), num(m.forced_drain), num(m.forced_tp)], pair().includes(k));
    }).join("");
  }

  function showSchedule() {
    const selectionRows = runs().filter(r => r.seed === seed);
    const [boost, grid] = pair();
    $("run-label").textContent = "Schedule " + seed + " · " + limit + " credits";
    $("source").href = "https://github.com/tuanminhpham/ledger-payment-bench/tree/main/live-test/tables/" + seed;
    $("runs").innerHTML = selectionRows.map(r => row((r.mode === "steady" ? "Steady" : "Surge") + " · " + r.arm,
      [num(r.scored), num(r.events), num(r.methods[boost].alerts), pct(r.methods[boost].recall_pct),
        pct(r.methods[grid].recall_pct), pct(r.on_time_pct), pct(r.split_pct)])).join("");
    for (const b of $("points").querySelectorAll("button")) {
      b.setAttribute("aria-pressed", +b.dataset.seed === seed);
    }
  }

  function drawDifferences(g) {
    const c = contrast(g);
    const span = Math.max(1, ...c.deltas.map(Math.abs));
    $("points").innerHTML = seeds.map(s => {
      const n = c.deltas[c.seeds.indexOf(s)];
      const label = n == null ? "no estimate" : signed(n) + " pp";
      return '<button type="button" data-seed="' + s + '" aria-label="Schedule ' + s + ', ' + label +
        '"><strong>' + signed(n) + '</strong><span class="stick">' +
        (n == null || Math.abs(n) < 1.e-12 ? "" : '<i class="' + (n < 0 ? 'orange' : 'blue') +
        '" style="height:' + (Math.abs(n) * 42 / span) + '%;' + (n < 0 ? 'top' : 'bottom') + ':50%"></i>') +
        '</span><span>' + s + '</span></button>';
    }).join("");
    const rows = [
      ...["grid","phase","logit","clock"].map(k => ["Trees − " + names[k].toLowerCase(), g.comparisons[k]]),
      ["Trees − table · 100 credits", g.secondary_comparison],
      ["Trees · 100 − 10 credits", g.boost_capacity_change],
      ["Table · 100 − 10 credits", g.grid_capacity_change]
    ];
    $("contrasts").innerHTML = rows.map(([name, v]) => row(name, [signed(v.mean), interval(v),
      [v.wins, v.ties, v.losses].join(" / "), pvalue(v)], v === c)).join("");
    showSchedule();
  }

  function fixedSections() {
    const totals = data.totals, t = data.timing_ms;
    $("timing").textContent = num(totals.before_receipt) + " of " + num(totals.scored) +
      " decisions finished before either payment appeared at the observer. " +
      "The same clock measured send, decision and receipt times.";
    $("latency").innerHTML = [["All rules combined", t.compute], ["Dispatch to decision", t.dispatch_to_decision],
      ["Lead to first receipt", t.lead]].map(([title, v]) => row(title, [unit(v.p50), unit(v.p95), unit(v.p99)])).join("");
    const payments = data.payments;
    $("payment-note").textContent = "Across " + num(totals.attempts) +
      " payments, we compared C (4.5 s, 900 operations) with A (5.0 s, 1,000 operations). " +
      "Fewer pairs had both payments late while more had one late in " +
      (payments.steady.tradeoff_seeds.length + payments.surge.tradeoff_seeds.length) +
      " of " + 2 * seeds.length + " matched comparisons.";
    $("payments").innerHTML = [["On-time payments", "on_time_pct"], ["Split across ledgers", "split_pct"],
      ["One payment late", "discordant_pct"], ["Both payments late", "both_late_pct"],
      ["Both payments on time", "both_timely_pct"]].map(([name, key]) => row(name,
        ["steady", "surge"].map(mode => {
          const d = payments[mode].effects[key];
          return signed(d.mean) + " " + interval(d);
        }))).join("");
  }

  function exportCSV() {
    const csv = [["seed", "mode", "arm", "eligible_pairs", "events", "credits_max", "method",
      "reviews", "true_alerts", "recall_pct", "precision_pct", "forced_alerts",
      "true_forced", "before_receipt_all_rules", "dispatch_to_decision_p95_ms", "on_time_pct", "split_pct"]];
    for (const r of runs()) for (const [k, m] of entries(r.methods)) {
      if (k.endsWith("100") !== (limit === 100)) continue;
      csv.push([r.seed, r.mode, r.arm, r.scored, r.events, limit, k, m.alerts, m.tp, m.recall_pct,
        m.precision_pct, m.forced, m.forced_tp, r.before_receipt, r.time, r.on_time_pct, r.split_pct]);
    }
    const url = URL.createObjectURL(new Blob([csv.map(r => r.join(",")).join("\r\n") + "\r\n"], {type:"text/csv"}));
    const a = document.createElement("a");
    a.href = url;
    a.download = "payment-alerts-" + selection() + "-" + limit + ".csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }

  function update() {
    const g = current();
    drawChart(g);
    drawBounds(g);
    drawAllocation(g);
    drawDifferences(g);
    for (const b of document.querySelectorAll("[data-limit]")) {
      b.setAttribute("aria-pressed", +b.dataset.limit === limit);
    }
  }

  $("download").addEventListener("click", exportCSV);
  $("group").addEventListener("change", update);
  $("points").addEventListener("click", e => {
    const b = e.target.closest("[data-seed]");
    if (b) { seed = +b.dataset.seed; showSchedule(); }
  });
  for (const b of document.querySelectorAll("[data-limit]")) {
    b.addEventListener("click", () => { limit = +b.dataset.limit; update(); });
  }
  try { fixedSections(); update(); $("results").hidden = false; }
  catch (e) { $("error").hidden = false; throw e; }
})();
