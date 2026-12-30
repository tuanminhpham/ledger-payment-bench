(() => {
  "use strict";
  const data = window.BURST_DATA;
  if (!data) return;
  const $ = id => document.getElementById(id);
  const names = {
    burst: "Learned peak", pace: "Earlier trees", pulse: "Fixed lead", timing: "Fixed window",
    recent: "Last receipt", phase: "Ledger phase", grid: "Phase × load",
    boost: "Tree cutoff", rule: "Retuned cutoff", slope: "Balance cutoff",
    logit: "Logistic model", clock: "Every tenth pair", pacegrid: "Learned phase × load",
    pacephase: "Learned phase"
  };
  const notes = {
    pace: "Earlier trees learned when to spend a credit from historical outcomes",
    pulse: "The fixed lead is 700 ms before the projected close",
    timing: "The fixed window always opens 80 ms before the learned peak",
    recent: "Only the latest receipt sets the next reference time",
    phase: "Lookup by ledger phase",
    grid: "Lookup by phase and estimated load",
    boost: "Fixed threshold on earlier tree scores",
    rule: "Recalibrated tree threshold",
    slope: "The cutoff falls as credits accumulate",
    logit: "Linear logistic risk score",
    clock: "Spend every tenth pair",
    pacegrid: "The earlier policy uses a phase and load table",
    pacephase: "The earlier policy uses a phase table"
  };
  const profiles = {
    flash: ["Flash", "80 / 280 per s"],
    train: ["Train", "110 / 260 per s"],
    level: ["Level", "Steady 140/s"]
  };
  const order = ["pace", "pulse", "timing", "recent", "phase", "grid", "boost", "rule", "slope"];
  const ref = data.groups.bursts.before.comparisons;
  const repo = "https://github.com/tuanminhpham/ledger-payment-bench/tree/main/burst-test/tables/";
  const num = n => n.toLocaleString("en-US");
  const eps = 1e-12;
  const pct = n => n == null ? "—" : n.toFixed(2) + "%";
  const sign = n => n == null ? "—" : Math.abs(n) < .005 ? "0.00" :
    (n < 0 ? "−" : "+") + Math.abs(n).toFixed(2);
  const pval = n => n == null ? "—" : n < .0001 ? "<0.0001" : n.toFixed(4);
  const ci = c => c.ci ? sign(c.ci[0]) + " to " + sign(c.ci[1]) : "unavailable";
  const text = (id, value) => { $(id).textContent = value; };
  const el = (tag, cls = "", value = null) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (value != null) node.textContent = value;
    return node;
  };
  const swatch = value => value == null ? "absent" : value < -eps ? "loss" : value > eps ? "win" : "tie";
  const extent = values => Math.max(1, Math.ceil(Math.max(...values.map(Math.abs))*1.05));
  let lead = "before", sort = "seed", job = null;

  function interval(c, limit) {
    const line = el("div", "line " + swatch(c.mean));
    line.setAttribute("aria-hidden", "true");
    const x = n => 50 + n*50/limit;
    if (c.ci) {
      const band = el("i");
      band.style.left = x(c.ci[0]) + "%";
      band.style.width = x(c.ci[1]) - x(c.ci[0]) + "%";
      line.append(band);
    }
    if (c.mean != null) {
      const dot = el("b");
      dot.style.left = x(c.mean) + "%";
      line.append(dot);
    }
    return line;
  }

  function scale(limit) {
    const labels = el("div", "scale");
    for (const s of ["−" + limit, "0", "+" + limit]) labels.append(el("span", "", s));
    return labels;
  }

  function bar(view, k) {
    const row = el("div", "comparison");
    const title = el("div", "row");
    title.append(el("strong", "", names[k]), el("span", "", num(view.hits[k]) + " caught"));
    const plot = el("div", "metric");
    const rail = el("div", "rail");
    const fill = el("i", k === "burst" ? "blue" : "teal");
    fill.style.width = (view.rates[k] || 0) + "%";
    rail.setAttribute("aria-hidden", "true");
    rail.append(fill);
    plot.append(rail, el("b", "", pct(view.rates[k])));
    row.append(title, plot);
    return row;
  }

  function drawSummary(key, g, other) {
    const view = g[lead], c = view.comparisons[other];
    const fixed = lead === "before" && key === "bursts";
    const primary = fixed && other === "pace";
    const secondary = fixed && Object.hasOwn(data.secondary, other);
    text("scope", primary ? "Primary test" : secondary ? "Secondary test" : "Descriptive view");
    text("population", g.runs + " runs · " + num(g.pairs) + " pairs · " +
         num(g.events) + " cases · " + num(g.pairs/10) + " alerts per policy");
    $("bars").replaceChildren(bar(view, "burst"), bar(view, other));
    text("reference", names[other]);
    text("gain", sign(c.mean));
    $("gain").className = swatch(c.mean);
    $("unit").hidden = c.mean == null;
    text("range", "95% interval " + ci(c));
    const limit = extent(c.ci || [c.mean || 0]);
    $("axis").replaceChildren(interval(c, limit), scale(limit));
    text("wins", c.wins + " wins · " + c.losses + " losses · " + c.ties + " ties across " + g.valid.length + " jobs");
    const inference = primary ? (data.passed ? "Primary test passed." : "Primary test did not pass.") :
      secondary ? (!data.passed ? "Primary test did not pass. Secondary results are descriptive." :
      data.secondary[other] ? "Improvement after Holm adjustment." : "No improvement established after Holm adjustment.") :
      !c.ci ? "No interval can be estimated." : c.ci[0] <= 0 && c.ci[1] >= 0 ?
      "This interval includes zero." : "This view is outside the fixed tests.";
    const extra = primary ? (data.secondary.pulse ?
      "The gain also held against a fixed 700 ms lead." :
      "These tests do not establish a gain over a fixed 700 ms lead.") : notes[other] + ".";
    text("interpret", inference + " " + extra);
    text("missing", g.valid.length === g.seeds.length ? "" :
      "Recall uses " + g.valid.length + " of " + g.seeds.length + " jobs with cases in every selected run. ");
    for (const [mode, [label, rates]] of Object.entries(profiles)) {
      const d = data.groups[mode][lead].comparisons[other].mean;
      const b = $("show-" + mode);
      b.setAttribute("aria-pressed", String(key === mode));
      b.replaceChildren(el("strong", "", label), el("b", swatch(d), sign(d)), el("span", "", rates));
    }
    text("profiles-note", "Each profile uses both ledger settings. Select one for details.");
  }

  function showJob(g, other) {
    const record = data.jobs[job];
    const delta = g[lead].comparisons[other].byJob[job];
    text("job-title", "Job " + job + " · " + (delta == null ? "No estimate" : sign(delta) + " pp"));
    text("job-note", "Ledger " + (record.arm === "A" ? "A · 5.0 s · 1,000 operations" : "C · 4.5 s · 900 operations") +
      " · " + (lead === "before" ? "before receipt" : "at least 250 ms early"));
    $("source").href = repo + job;
    $("streams").replaceChildren();
    for (const mode of g.modes) {
      const r = record.streams[mode];
      const row = el("div", "stream");
      const title = el("div", "stream-title");
      title.append(el("strong", "", profiles[mode][0]), el("span", "", r.alerts + " alerts each"));
      const spark = el("div", "spark");
      spark.setAttribute("role", "img");
      spark.setAttribute("aria-label", "Planned payments in seconds 1–30: " + r.rates.join(", "));
      r.rates.forEach((n,i) => {
        const col = el("i", i < 10 ? "warm" : "");
        col.style.height = (100*n/280) + "%";
        col.title = "Second " + (i+1) + " · " + n + " payments";
        spark.append(col);
      });
      const scores = el("div", "job-count");
      for (const method of ["burst", other]) {
        const line = el("div", "row");
        const hits = r[lead][method];
        line.append(el("span", "", names[method]), el("b", "", hits + " / " + r.events + " caught"));
        scores.append(line);
      }
      row.append(title, spark, scores);
      $("streams").append(row);
    }
    for (const btn of $("jobs").children) {
      const active = Number(btn.dataset.job) === job;
      btn.setAttribute("aria-pressed", String(active));
      btn.tabIndex = active ? 0 : -1;
    }
  }

  function drawJobs(g, other) {
    const c = g[lead].comparisons[other];
    const seeds = [...g.seeds];
    if (sort === "effect") {
      seeds.sort((a,b) => (c.byJob[b] ?? -Infinity) - (c.byJob[a] ?? -Infinity) || a-b);
    }
    const max = extent(Object.values(c.byJob));
    if (!seeds.includes(job)) job = seeds[0];
    text("job-summary", "Each bar shows Learned peak minus " + names[other] +
      " in one job. The scale runs from −" + max + " to +" + max + " pp. Labels show the last two digits of each job ID. Select a bar to inspect the counts.");
    text("other-legend", names[other] + " ahead");
    $("jobs").className = seeds.length === 18 ? "half" : "";
    const buttons = seeds.map(seed => {
      const d = c.byJob[seed];
      const b = el("button", swatch(d));
      b.type = "button";
      b.dataset.job = seed;
      b.title = "Job " + seed + " · " + (d == null ? "no estimate" : sign(d) + " pp");
      b.setAttribute("aria-label", b.title);
      const cell = el("span", "stick");
      if (d != null) {
        const stem = el("i");
        if (Math.abs(d) <= eps) {
          stem.style.top = "calc(50% - 1px)";
          stem.style.height = "2px";
        } else {
          stem.style[d < 0 ? "top" : "bottom"] = "50%";
          stem.style.height = Math.abs(d)*50/max + "%";
        }
        cell.append(stem);
      } else {
        cell.append(el("span", "no-data", "×"));
      }
      b.append(cell, el("span", "", String(seed).slice(-2)));
      b.addEventListener("click", () => { job = seed; showJob(g, other); });
      return b;
    });
    $("jobs").replaceChildren(...buttons);
    showJob(g, other);
  }

  $("jobs").addEventListener("keydown", event => {
    const list = Array.from($("jobs").children);
    const i = list.indexOf(event.target);
    if (i < 0) return;
    const columns = getComputedStyle($("jobs")).gridTemplateColumns.split(" ").length;
    const to = {ArrowUp: i-columns, ArrowDown: i+columns, ArrowLeft: i-1, ArrowRight: i+1,
                Home: 0, End: list.length-1}[event.key];
    if (to == null) return;
    event.preventDefault();
    const next = list[Math.min(list.length-1, Math.max(0, to))];
    next.click();
    next.focus();
  });

  function render() {
    const key = $("group").value, other = $("other").value;
    const g = data.groups[key];
    drawSummary(key, g, other);
    drawJobs(g, other);
  }

  function selectLead(value) {
    lead = value;
    for (const b of document.querySelectorAll("[data-lead]")) b.setAttribute("aria-pressed", String(lead === b.dataset.lead));
  }

  function fixedTests() {
    const p = ref.pace, n = Object.values(data.secondary).filter(Boolean).length;
    text("primary", data.passed ? "Passed against Earlier trees" : "Improvement not established");
    text("primary-detail", "Flash " + sign(data.groups.flash.before.comparisons.pace.mean) +
      " pp · Train " + sign(data.groups.train.before.comparisons.pace.mean) + " pp.");
    text("secondary", data.passed ? n + " of 8 improvements established" : "Primary condition unmet");
    text("secondary-detail", [ ["pulse","fixed lead"], ["timing","fixed window"] ].map(([k,label]) =>
      (data.secondary[k] ? "Improvement over " : "No established gain over ") + label + ".").join(" "));
    text("sensitivity", p.min_leave_one_out == null ? "Too few complete jobs for a leave-one-out check." :
      "For the primary comparison, the exact two-sided sign test gives " +
      (p.sign_p < .0001 ? "p < 0.0001" : "p = " + pval(p.sign_p)) +
      " after removing ties. Leaving out one job at a time gives means from " +
      sign(p.min_leave_one_out) + " to " + sign(p.max_leave_one_out) + " pp.");
    const limit = extent(order.flatMap(k => ref[k].ci || [ref[k].mean || 0]));
    const labels = el("div", "forest-row forest-head");
    labels.append(el("span", "", "Compare with"), scale(limit), el("span", "", "Effect [95% CI]"),
                  el("span", "", "p value"), el("span", "", "Result"));
    $("forest").append(labels);
    for (const k of order) {
      const c = ref[k], first = k === "pace", pass = first ? data.passed : data.secondary[k];
      const row = el("div", "forest-row" + (first ? " primary-row" : ""));
      const btn = el("button", "", names[k]);
      btn.type = "button";
      btn.setAttribute("aria-label", "Explore comparison with " + names[k]);
      btn.addEventListener("click", () => {
        $("group").value = "bursts";
        $("other").value = k;
        selectLead("before");
        render();
        $("other").focus({preventScroll:true});
        $("results").scrollIntoView({block:"start"});
      });
      const gain = el("div", "effect");
      gain.append(el("b", swatch(c.mean), sign(c.mean)), el("span", "", c.ci ?
        " [" + sign(c.ci[0]) + ", " + sign(c.ci[1]) + "]" : " [no interval]"));
      const status = pass ? "Passed" : first ? "Not passed" : !data.passed ? "Descriptive" : "Inconclusive";
      const p = el("span", "probability", pval(first ? c.t_p : c.holm_p));
      row.append(btn, interval(c, limit), gain, p, el("span", "status" + (pass ? " ok" : ""), status));
      $("forest").append(row);
    }
  }

  for (const [k, name] of Object.entries(names)) {
    if (k !== "burst") $("other").append(new Option(name, k));
  }
  for (const mode of Object.keys(profiles)) {
    const b = el("button");
    b.id = "show-" + mode;
    b.type = "button";
    b.addEventListener("click", () => { $("group").value = mode; render(); });
    $("profiles").append(b);
  }
  $("group").addEventListener("change", render);
  $("other").addEventListener("change", render);
  for (const b of document.querySelectorAll("[data-lead]")) b.addEventListener("click", () => {
    selectLead(b.dataset.lead);
    render();
  });
  const sorters = document.querySelectorAll("[data-sort]");
  for (const b of sorters) b.addEventListener("click", () => {
    sort = b.dataset.sort;
    for (const s of sorters) s.setAttribute("aria-pressed", String(s === b));
    render();
  });
  fixedTests();
  render();
  $("error").hidden = true;
  $("results").hidden = false;
})();
