(() => {
  "use strict";
  const data = window.PACING;
  if (!data) return;
  const $ = id => document.getElementById(id);
  const names = {
    pace: "Learned · trees", boost: "Original cutoff", rule: "Retuned cutoff",
    slope: "Balance cutoff", phase: "Ledger phase", grid: "Phase × load",
    pacegrid: "Learned · phase × load", pacephase: "Learned · phase",
    logit: "Logistic model", clock: "Every tenth pair"
  };
  const methods = Object.keys(names);
  const learned = {boost:"pace", grid:"pacegrid", phase:"pacephase"};
  const pct = x => x.toFixed(2) + "%";
  const count = n => n.toLocaleString("en-US");
  const signed = x => (Math.abs(x)<0.005 ? "0.00" : (x<0 ? "−" : "+") + Math.abs(x).toFixed(2));
  const text = (id, x) => { $(id).textContent = x; };
  let metric = "before";

  function bar(label, x, color) {
    const row = document.createElement("div");
    row.className = "bar";
    const name = document.createElement("span");
    name.textContent = label;
    const rail = document.createElement("span");
    rail.className = "rail";
    rail.setAttribute("aria-hidden","true");
    const fill = document.createElement("i");
    fill.className = color;
    fill.style.width = x + "%";
    rail.append(fill);
    const amount = document.createElement("b");
    amount.textContent = pct(x);
    row.append(name,rail,amount);
    return row;
  }

  function draw() {
    const g = data.groups[$("group").value];
    const view = g[metric];
    const z = g.cluster;
    $("cluster").replaceChildren(bar("Actual event order",z.observed,"blue"),
      bar("Shuffle within phase",z.phase,"teal"), bar("Shuffle across run",z.random,""));
    text("cluster-difference", "Shuffling within phase changes the ceiling by " +
      signed(z.change.mean) + " percentage points (paired 95% interval " +
      signed(z.change.ci[0]) + " to " + signed(z.change.ci[1]) + ").");
    const rates = view.rates;
    const ref = $("other").value;
    const c = view.comparisons[ref];
    const n = g.pairs / 10;
    const display = methods.slice(0,6);
    if (!display.includes(ref)) display.push(ref);
    text("population", g.runs + " runs · " + count(g.pairs) + " pairs · " + count(g.events) +
         " cases · " + count(n) + " alerts per rule");
    $("bars").replaceChildren(...display.map(k => bar(names[k], rates[k],
      k === "pace" ? "blue" : k === ref ? "teal" : "")));
    text("how", "Recall is the share of cases flagged " + (metric === "before" ?
      "before the first receipt." : "at least 250 ms before the first receipt.") +
      " Bars run from 0% to 100%. The first six rows cover the main comparison.");
    text("reference",names[ref]);
    text("gain",signed(c.mean));
    text("range","95% interval " + signed(c.ci[0]) + " to " + signed(c.ci[1]) + " pp");
    const limit = Math.max(1,Math.ceil(Math.max(...c.ci.map(Math.abs))*1.15));
    const x = v => 50 + 50*v/limit;
    $("axis").innerHTML = '<div class="line"><i></i><b></b></div><div class="row"><span>−' +
      limit + '</span><span>0</span><span>+' + limit + '</span></div>';
    const line = $("axis").querySelector("i").style;
    line.left = x(c.ci[0]) + "%";
    line.width = (x(c.ci[1])-x(c.ci[0])) + "%";
    $("axis").querySelector("b").style.left = x(c.mean) + "%";
    text("wins","Learned trees led in " + c.wins + " of " + data.n + " schedules.");
    text("interpret", c.ci[0] > 0 ? "The interval favors learned trees." :
      c.ci[1] < 0 ? "The interval favors the comparison rule." :
      "The interval includes zero. This comparison leaves the direction uncertain.");
    const score = $("model").value;
    const free = rates[score+"_free"], feasible = rates[score+"_feasible"];
    $("bounds").replaceChildren(bar("Free ranking", free,"muted"),
      bar("Ranking with credits",feasible,"muted"), bar("Live · original cutoff", rates[score],"teal"),
      bar("Live · learned policy", rates[learned[score]],"blue"),
      bar("Ceiling with outcomes",rates.ceiling,"hatch"));
    text("gap", "Enforcing the credit schedule changes hindsight recall by " +
      signed(feasible-free) + " percentage points. With live decisions, the learned policy changes recall by " +
      signed(rates[learned[score]]-rates[score]) + " points relative to the original cutoff.");
    $("policies").replaceChildren(...methods.map(k => {
      const row = document.createElement("tr");
      if (k==="pace" || k===ref) row.className="active";
      [names[k],pct(rates[k]),count(view.hits[k]),count(n),g.peaks[k]].forEach((v,i) => {
        const cell = document.createElement(i ? "td" : "th");
        if (!i) cell.scope="row";
        cell.textContent=v;
        row.append(cell);
      });
      return row;
    }));
  }
  methods.slice(1).forEach(k => $("other").add(new Option(names[k],k)));
  $("other").value="rule";
  ["group","other","model"].forEach(id => $(id).addEventListener("change",draw));
  const buttons = document.querySelectorAll("[data-lead]");
  buttons.forEach(b => b.addEventListener("click",() => {
    metric=b.dataset.lead;
    buttons.forEach(button => button.setAttribute("aria-pressed", String(button===b)));
    draw();
  }));
  text("verdict", data.passed ? "All five primary comparisons passed." : "The joint primary criterion was not met.");
  draw();
  $("results").hidden=false;
  $("error").hidden=true;
})();
