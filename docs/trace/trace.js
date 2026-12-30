(() => {
  "use strict";
  const rows = window.TRACE?.rows;
  if (!Array.isArray(rows)) return;
  const $ = id => document.getElementById(id);
  const labels = {
    learned:"Adaptive score", pack:"Planned picks", fixed:"Tuned fixed lead",
    rule:"Planned fixed lead", pulse:"730 ms lead", newest:"Newest pair",
    static:"Static score", expiry:"Fixed lead + expiry", constant:"Rate held at 5"
  };
  const methods = Object.keys(labels);
  const modes = ["spike","wave","spikevar","wavevar"];
  const profiles = {both:"Both",spike:"Spike",wave:"Wave"};
  const notes = {both:"Spike + Wave",spike:"80–320 per s",wave:"60–290 per s"};
  const repo = "https://github.com/tuanminhpham/ledger-payment-bench/tree/main/trace-test/tables/";
  const records = new Map();
  // Validate every display row before showing any results.
  for (const r of rows) {
    const key = r.seed + "/" + r.mode;
    if (!Number.isInteger(r.seed) || r.seed < 9300 || r.seed > 9331 ||
        r.arm !== (r.seed % 2 ? "C" : "A") || !modes.includes(r.mode) ||
        !Number.isInteger(r.events) || r.events < 0 || r.events > (r.mode.startsWith("spike") ? 1800 : 1700) ||
        records.has(key) || !r.hits || !r.timeline ||
        !Number.isInteger(r.matched) || !Number.isInteger(r.eligible) ||
        r.matched < 0 || r.matched > 100 || r.matched > r.eligible || r.eligible > r.events ||
        methods.some(k => typeof r.timeline[k] !== "string" ||
          !/^[01]{100}$/.test(r.timeline[k]) || r.hits[k] > r.matched ||
          r.timeline[k].split("1").length - 1 !== r.hits[k])) return;
    records.set(key, r);
  }
  if (records.size !== 128) return;
  const seeds = Array.from({length:32}, (_,i) => i+9300);
  // Two-sided 95% Student critical values indexed by degrees of freedom.
  const t95 = [null,12.70620473617,4.30265272975,3.18244630528,2.7764451052,
    2.57058183564,2.44691185114,2.36462425159,2.3060041352,2.2621571628,
    2.22813885199,2.20098516009,2.17881282967,2.16036865646,2.14478668792,
    2.13144954556,2.11990529922,2.10981557783,2.10092204024,2.09302405441,
    2.08596344727,2.07961384473,2.0738730679,2.06865761042,2.06389856163,
    2.05953855275,2.05552943864,2.05183051648,2.0484071418,2.04522964213,
    2.0422724563,2.0395134464];
  const el = (tag, cls, value) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (value != null) n.textContent = value;
    return n;
  };
  const text = (id,val) => { $(id).textContent = val; };
  const number = n => n.toLocaleString("en-US");
  const pct = n => n == null ? "—" : n.toFixed(2) + "%";
  const sign = n => n == null ? "—" : Math.abs(n) < 1e-10 ? "0.00" :
    (n < 0 ? "−" : "+") + Math.abs(n).toFixed(Math.abs(n) < .005 ? 4 : 2);
  const sum = a => a.reduce((s,v) => s+v,0);
  const mean = a => a.length ? sum(a)/a.length : null;
  const extent = a => Math.max(1, Math.ceil(Math.max(...a.map(Math.abs))*1.07));
  const tint = x => x == null || Math.abs(x) < 1e-10 ? "tie" : x > 0 ? "win" : "loss";
  let profile = "both", budget = "steady", order = "seed", job = 9300;

  function measure(mode, arm, left, right, speed = budget) {
    const fields = (mode === "both" ? ["spike","wave"] : [mode]).map(s => s + (speed === "shift" ? "var" : ""));
    const jobs = seeds.filter(seed => arm === "both" || records.get(seed+"/spike").arm === arm).map(seed => {
      const runs = fields.map(k => records.get(seed+"/"+k));
      const recall = k => runs.every(r => r.events) ? mean(runs.map(r => 100*r.hits[k]/r.events)) : null;
      const a = recall(left), b = recall(right);
      return {seed,runs,a,b,d:a == null ? null : a-b};
    });
    const valid = jobs.filter(j => j.d != null), n = valid.length;
    const values = valid.map(j => j.d), d = mean(values);
    const margin = n < 2 ? null : t95[n-1]*Math.sqrt(sum(values.map(v => (v-d)**2))/(n*(n-1)));
    const bounds = margin == null ? null : [d-margin,d+margin];
    const wins = values.filter(v => tint(v) === "win").length;
    const losses = values.filter(v => tint(v) === "loss").length;
    const runs = jobs.flatMap(j => j.runs);
    return {jobs,n,d,bounds,wins,losses,ties:n-wins-losses,count:runs.length,
      cases:sum(runs.map(r => r.events)),a:mean(valid.map(j => j.a)),b:mean(valid.map(j => j.b)),
      totals:k => sum(runs.map(r => r.hits[k]))};
  }

  function bar(name, count, value, color) {
    const block = el("div","comparison"), head = el("div","row");
    head.append(el("strong","",labels[name]),el("span","",number(count)+" caught"));
    const metric = el("div","metric"), rail = el("div","rail"), fill = el("i",color);
    rail.setAttribute("aria-hidden","true");
    fill.style.width = (value || 0)+"%";
    rail.append(fill);
    metric.append(rail,el("b","",pct(value)));
    block.append(head,metric);
    return block;
  }

  function drawInterval(v) {
    const axis = $("axis");
    axis.replaceChildren();
    if (!v.bounds) {
      text("range","No interval available");
      return;
    }
    const [lo,hi] = v.bounds, limit = extent(v.bounds);
    text("range","95% interval "+sign(lo)+" to "+sign(hi)+" pp");
    const line = el("div","line "+tint(v.d)), band = el("i"), point = el("b"), scale = el("div","scale");
    const x = n => 50 + 50*n/limit;
    band.style.left = x(lo)+"%";
    band.style.width = x(hi)-x(lo)+"%";
    point.style.left = x(v.d)+"%";
    line.append(band,point);
    for (const s of ["−"+limit,"0","+"+limit]) scale.append(el("span","",s));
    axis.append(line,scale);
  }

  function drawSummary(v, left, right) {
    const primary = left === "learned" && right === "fixed" && budget === "steady" &&
      profile === "both" && $("arm").value === "both";
    $("reset").hidden = primary;
    const test = left === "learned" && profile === "both" && $("arm").value === "both" &&
      tests.find(t => t.speed === budget && t.right === right);
    text("scope",primary ? "Primary comparison" : test ? "Secondary comparison" : "Descriptive view");
    text("population",v.count+" runs · "+number(v.cases)+" target cases · "+number(v.count*100)+" slots per rule");
    $("bars").replaceChildren(bar(left,v.totals(left),v.a,"blue"),bar(right,v.totals(right),v.b,"teal"));
    text("method-label",labels[left]+" minus");
    text("reference",labels[right]);
    text("gain",sign(v.d));
    $("gain").className = tint(v.d);
    $("unit").hidden = v.d == null;
    drawInterval(v);
    text("wins",v.wins+" wins · "+v.losses+" losses · "+v.ties+" ties across "+v.n+" jobs");
    text("interpret",test ? (test.pass ? "Improvement established" : test.negative ? "Adaptive score caught fewer cases on average" : "Improvement not established")+
      " · "+(primary ? "p " : "Holm p ")+pLabel(test.p)+". " +
      (right === "constant" ? "This comparison isolates the rate adjustment." : "See all six tests below.") :
      right === "constant" && left === "learned" && budget === "steady" ? "At five slots per second these policies are identical by design." :
      !v.bounds ? "Too few complete jobs to assess uncertainty." :
      v.bounds[0] <= 0 && v.bounds[1] >= 0 ? "The interval includes zero. The direction of the difference is uncertain." :
      "The interval favors "+labels[v.d > 0 ? left : right]+" in this view. This interval is unadjusted.");
    text("missing",v.n === v.jobs.length ? "" :
      "Averages omit "+(v.jobs.length-v.n)+" jobs with no target cases in at least one selected run. ");
    for (const k in profiles) {
      const b = $("view-"+k), d = measure(k,$("arm").value,left,right).d;
      b.setAttribute("aria-pressed",String(k === profile));
      b.replaceChildren(el("strong","",profiles[k]),el("b",tint(d),sign(d)),el("span","",notes[k]));
    }
  }

  function drawCeiling(v,left) {
    const runs = v.jobs.filter(j => j.d != null).flatMap(j => j.runs);
    $("ceiling").hidden = !runs.length;
    if (!runs.length) return;
    const shares = [
      ["matched","Matched with hindsight",r => r.matched],
      ["busy","Competing for a slot",r => r.eligible-r.matched],
      ["late","No slot in time",r => r.events-r.eligible]
    ];
    $("capacity").replaceChildren();
    $("breakdown").replaceChildren();
    for (const [color,title,count] of shares) {
      const value = mean(runs.map(r => 100*count(r)/r.events));
      const section = el("i",color), key = el("div");
      section.style.width = value+"%";
      key.append(el("i",color),el("span","",title),el("b","",pct(value)));
      $("capacity").append(section);
      $("breakdown").append(key);
    }
    const ceiling = mean(runs.map(r => 100*r.matched/r.events));
    text("potential",labels[left]+" caught "+pct(v.a)+" on average. With perfect foresight and the same slots, at most "+
      pct(ceiling)+" could be caught. Both estimates weight the selected runs equally.");
  }

  function stream(r,left,right) {
    const variable = r.mode.endsWith("var"), mode = variable ? r.mode.slice(0,-3) : r.mode;
    const panel = el("div","stream"), title = el("div","row");
    title.append(el("strong","",profiles[mode]+" · "+r.events+" cases"),el("span","","100 slots"));
    const plan = el("div","schedule-row"), slots = el("div","regimes");
    const rates = variable ? (Math.floor((r.seed-9300)/4)%2 ? [8,2,8,2] : [2,8,2,8]) : [5,5,5,5];
    slots.style.gridTemplateColumns = rates.map(n => n+"fr").join(" ");
    for (const n of rates) slots.append(el("span",n === 8 ? "eight" : "",n+"/s"));
    plan.append(el("span","","Slots per second"),slots,el("span","","Cases caught"));
    panel.append(title,plan);
    for (const k of [left,right]) {
      const track = el("div","track"), strip = el("div","slots"), hits = [];
      [...r.timeline[k]].forEach((v,i) => {
        const cell = el("i",v === "1" ? "hit" : "");
        cell.title = labels[k]+" · Slot "+(i+1)+(v === "1" ? " · Case caught" : " · No hit");
        strip.append(cell);
        if (v === "1") hits.push(i+1);
      });
      strip.setAttribute("role","img");
      strip.setAttribute("aria-label",hits.length ? "Cases caught at slots "+hits.join(", ") : "No cases caught");
      track.append(el("span","",labels[k]),strip,el("b","",r.hits[k]+" of "+r.events));
      panel.append(track);
    }
    return panel;
  }

  function showJob(j,left,right) {
    job = j.seed;
    const setting = j.runs[0].arm === "A" ? "A · 5.0 s · 1,000 operations" : "C · 4.5 s · 900 operations";
    text("job","Job "+job+" · "+(j.d == null ? "No estimate" : sign(j.d)+" pp"));
    text("job-note","Ledger "+setting+" · "+(budget === "steady" ? "Steady" : "Variable")+" trace budget");
    $("source").href = repo+job;
    $("streams").replaceChildren(...j.runs.map(r => stream(r,left,right)));
    for (const b of $("jobs").children) {
      const selected = Number(b.dataset.job) === job;
      b.setAttribute("aria-pressed",String(selected));
      b.tabIndex = selected ? 0 : -1;
    }
  }

  function drawJobs(v,left,right) {
    const list = [...v.jobs], limit = extent(list.map(j => j.d));
    if (order === "effect") list.sort((a,b) => (b.d ?? -Infinity)-(a.d ?? -Infinity) || a.seed-b.seed);
    text("legend-method",labels[left]+" ahead");
    text("legend-other",labels[right]+" ahead");
    text("job-summary","Select a bar for the recorded slots. The scale runs from −"+limit+" to +"+limit+
      " pp. Labels show the final two digits of each job ID.");
    $("jobs").className = list.length === 16 ? "half" : "";
    const cells = list.map(j => {
      const b = el("button",tint(j.d)), stick = el("span","stick");
      b.type = "button";
      b.dataset.job = j.seed;
      b.title = "Job "+j.seed+" · "+(j.d == null ? "No estimate" : sign(j.d)+" pp");
      b.setAttribute("aria-label",b.title);
      if (j.d == null) stick.append(el("span","missing","×"));
      else {
        const rect = el("i");
        if (tint(j.d) === "tie") {
          rect.style.height = "2px";
          rect.style.top = "calc(50% - 1px)";
        } else {
          rect.style[j.d > 0 ? "bottom" : "top"] = "50%";
          rect.style.height = 50*Math.abs(j.d)/limit+"%";
        }
        stick.append(rect);
      }
      b.append(stick,el("span","",String(j.seed).slice(-2)));
      b.addEventListener("click",() => showJob(j,left,right));
      return b;
    });
    $("jobs").replaceChildren(...cells);
    showJob(list.find(j => j.seed === job) || list[0],left,right);
  }

  const pLabel = p => p == null ? "unavailable" : p < .0001 ? "< 0.0001" : "= "+p.toFixed(4);
  function pairedP(v) {
    if (!v.bounds) return null;
    const df = v.n-1;
    const se = (v.bounds[1]-v.bounds[0])/(2*t95[df]);
    if (se === 0) return Math.abs(v.d) < 1e-10 ? 1 : 0;
    // With t = sqrt(df) tan(x), the two-sided tail is the ratio of
    // two integrals of cos(x)^(df-1). Simpson integration on a bounded arc.
    const area = start => {
      const n = 2048, dx = (Math.PI/2-start)/n;
      const f = x => Math.cos(x)**(df-1);
      let total = f(start)+f(Math.PI/2);
      for (let i=1; i<n; i++) total += (i%2 ? 4 : 2)*f(start+i*dx);
      return total*dx/3;
    };
    return Math.min(1,area(Math.atan(Math.abs(v.d)/se/Math.sqrt(df)))/area(0));
  }

  function fixedTests() {
    const complete = rows.every(r => r.events > 0);
    const contrasts = [
      ["steady","fixed"],["steady","expiry"],["steady","static"],
      ["shift","fixed"],["shift","expiry"],["shift","constant"]
    ].map(([speed,right]) => {
      const v = measure("both","both","learned",right,speed);
      return {speed,right,v,p:v.n === 32 ? pairedP(v) : null};
    });
    const family = contrasts.slice(1).sort((a,b) => (a.p ?? 1)-(b.p ?? 1));
    let prior = 0;
    family.forEach((t,i) => {
      if (t.p == null) return;
      prior = Math.min(1,Math.max(prior,t.p*(family.length-i)));
      t.p = prior;
    });
    const heading = el("div","test-row head");
    for (const s of ["Budget","Compare with","Difference [95% interval]","p value","Evidence of gain"]) heading.append(el("span","",s));
    $("contrasts").append(heading);
    contrasts.forEach((t,i) => {
      const {v,right,speed,p} = t;
      const profilesOK = ["spike","wave"].every(k => measure(k,"both","learned",right,speed).d > 0);
      t.pass = !!(complete && v.d > 0 && p != null && p < .05 &&
        (i || (v.bounds && v.bounds[0] > 0 && profilesOK)));
      t.negative = complete && v.d < 0 && p != null && p < .05;
      const row = el("div","test-row"+(i ? "" : " main-test"));
      const button = el("button","",labels[right]);
      button.type = "button";
      const regime = speed === "steady" ? "Steady" : "Variable";
      button.setAttribute("aria-label","Inspect "+regime.toLowerCase()+" service against "+labels[right]);
      button.addEventListener("click",() => {
        profile = "both";
        $("arm").value = "both";
        $("method").value = "learned";
        setOther(right);
        setBudget(speed);
        render();
        $("other").focus({preventScroll:true});
        $("results").scrollIntoView({block:"start"});
      });
      const gain = el("span","test-gain");
      gain.append(el("b",tint(v.d),sign(v.d)),el("span","",v.bounds ? " ["+sign(v.bounds[0])+", "+sign(v.bounds[1])+"]" : " [unavailable]"));
      row.append(el("span","regime",regime+(i ? "" : " · Primary")),button,gain,
        el("span","p-value",pLabel(p).replace(/^= /,"")),el("span","status"+(t.pass ? " ok" : t.negative ? " negative" : ""),t.pass ? "Established" : t.negative ? "Lower recall" : "Inconclusive"));
      $("contrasts").append(row);
    });
    text("adaptation",!complete ? "Some jobs contain no target cases in a run. The planned success criteria require all denominators to be positive." :
      (contrasts[3].pass ? "The full policy improved on the tuned fixed lead under variable service. " :
        contrasts[3].negative ? "The tuned fixed lead had higher recall under variable service. " :
        "The test did not establish a gain over the tuned fixed lead under variable service. ")+
      (contrasts[5].pass ? "Changing the timing weight with the service rate also helped." :
        contrasts[5].negative ? "Using the weight for five slots per second throughout gave higher recall than changing the weight." :
        "The comparison with Rate held at 5 did not establish an extra gain from changing the timing weight."));
    return contrasts;
  }

  function render() {
    const left = $("method").value, right = $("other").value;
    const v = measure(profile,$("arm").value,left,right);
    drawSummary(v,left,right);
    drawCeiling(v,left);
    drawJobs(v,left,right);
  }
  function setBudget(value) {
    budget = value;
    for (const b of document.querySelectorAll("[data-budget]")) b.setAttribute("aria-pressed",String(b.dataset.budget === budget));
  }
  function setOther(value) {
    const keys = ["fixed","expiry","constant","static","rule","pulse","newest","learned","pack"].filter(k => k !== $("method").value);
    $("other").replaceChildren(...keys.map(k => new Option(labels[k],k)));
    $("other").value = keys.includes(value) ? value : "fixed";
  }
  $("jobs").addEventListener("keydown",ev => {
    const list = [...$("jobs").children], i = list.indexOf(ev.target);
    if (i < 0) return;
    const n = getComputedStyle($("jobs")).gridTemplateColumns.split(" ").length;
    const j = {ArrowUp:i-n,ArrowDown:i+n,ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:list.length-1}[ev.key];
    if (j == null) return;
    ev.preventDefault();
    const item = list[Math.min(list.length-1,Math.max(0,j))];
    item.click();
    item.focus();
  });
  for (const k in profiles) {
    const b = el("button");
    b.type = "button";
    b.id = "view-"+k;
    b.addEventListener("click",() => { profile = k; render(); });
    $("profiles").append(b);
  }
  for (const b of document.querySelectorAll("[data-budget]")) b.addEventListener("click",() => { setBudget(b.dataset.budget); render(); });
  for (const b of document.querySelectorAll("[data-sort]")) b.addEventListener("click",() => {
    order = b.dataset.sort;
    for (const item of document.querySelectorAll("[data-sort]")) item.setAttribute("aria-pressed",String(item === b));
    render();
  });
  for (const id of ["other","arm"]) $(id).addEventListener("change",render);
  $("method").addEventListener("change",() => { setOther($("other").value); render(); });
  $("reset").addEventListener("click",() => {
    profile = "both";
    $("arm").value = "both";
    $("method").value = "learned";
    setOther("fixed");
    setBudget("steady");
    render();
    $("method").focus({preventScroll:true});
    $("results").scrollIntoView({block:"start"});
  });
  const tests = fixedTests();
  text("slot-note","Each column is one service slot. Colored marks indicate cases caught. Gray marks indicate no hit. The columns follow slot order, so a faster service period occupies more space.");
  text("budget-note","Each run starts with ten seconds of warm-up. The worker gets 100 slots in four blocks. Steady service allows five starts per second. Variable service alternates between two and eight, with either rate first. Each block lasts about five seconds. Actual spacing includes the time needed to choose a pair and sample the queues.");
  text("policy-note","Adaptive score combines a model trained on earlier traffic with a timing rule. It discounts pairs past their projected ledger close and reduces the weight of timing at two slots per second. Rate held at 5 retains the discount and always scores as if it had five slots per second. Static score omits both adjustments. Tuned fixed lead targets 680 ms before the projected ledger close in A and 760 ms in C. Fixed lead + expiry discounts stale pairs. The 730 ms rule uses one setting throughout. Newest pair picks the latest dispatch.");
  $("policy-note").after(el("p","","Planned picks and Planned fixed lead use the adaptive and fixed scores respectively. Both reserve time for high-ranking pairs that fit in the next second, then start with the earliest expiry. Each slot brings a fresh decision."));
  text("design-note","The primary comparison uses Adaptive score against Tuned fixed lead under steady service across both traffic patterns and both ledger targets. An improvement in the primary test requires a positive lower 95% bound, p below 0.05 and positive average changes in both patterns. Each secondary test requires a positive difference and an adjusted p below 0.05. Spike shuffles 320, 220, 160, 120 and 80 payments per second in each five-second block. Wave rotates a sequence of 60, 140, 290, 240 and 120.");
  setOther("fixed");
  render();
  $("error").hidden = true;
  $("results").hidden = false;
})();
