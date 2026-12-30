(() => {
  "use strict";
  const data = window.DIAG;
  const names = {plan:"AI planner", fixed:"Tuned clock", greedy:"Greedy AI",
    clockplan:"Clock planner", pending:"One ack first", oldest:"Oldest pair", newest:"Newest eligible"};
  const labels = {crest:"Crest",ramp:"Ramp"};
  const codes = ["Idle", "Other pair", "Admission", "Forwarding", "Wrong diagnosis", "False attribution", "Missed target"];
  const repo = "https://github.com/tuanminhpham/ledger-payment-bench/blob/main/diag-test/tables/";
  const methods = Object.keys(names);
  const positive = n => Number.isFinite(n) && n > 0;
  const count = n => Number.isSafeInteger(n) && n >= 0;
  const num = n => n.toLocaleString("en-US");
  const sum = (a,f) => a.reduce((x,v) => x + f(v),0);
  const avg = (a,f) => sum(a,f)/a.length;
  const shade = n => Math.abs(n) < 1e-9 ? "tie" : n > 0 ? "win" : "loss";
  const signed = n => Math.abs(n) < 1e-9 ? "0.00" : (n < 0 ? "−" : "+")+Math.abs(n).toFixed(Math.abs(n) < .005 ? 4 : 2);
  const pct = n => n.toFixed(2)+"%";
  const pLabel = p => p < .0001 ? "< 0.0001" : "= "+p.toFixed(4);
  const extent = values => Math.max(1,Math.ceil(1.07*Math.max(...values.map(Math.abs))));
  const $ = id => document.getElementById(id);
  const text = (id,s) => { $(id).textContent=s; };
  function el(tag,cls,value) {
    const x = document.createElement(tag);
    if (cls) x.className=cls;
    if (value != null) x.textContent=value;
    return x;
  }
  function button(label,active,listener) {
    const node = el("button","",label);
    node.type="button";
    node.setAttribute("aria-pressed",String(active));
    node.addEventListener("click",listener);
    return node;
  }
  function legendItem(cls,label) {
    const x=el("span");
    x.append(el("i",cls),document.createTextNode(label));
    return x;
  }
  function validExample(e) {
    return e && count(e.idx) && [0,1].includes(e.leg) && [1,2].includes(e.stage) &&
      [350,850,1600].includes(e.hold) && positive(e.tick) &&
      Array.isArray(e.legs) && e.legs.length === 2 && e.legs[0][0] === 0 &&
      e.legs.every((s,j) => Array.isArray(s) && s.length === 5 && s.every(Number.isFinite) &&
        0 <= s[0] && s[0] <= s[1] && s[1] <= s[2] && s[2] <= s[3] &&
        s[0] <= e.tick && e.tick < s[4] && (s[4]-s[0] > 5000) === (j === e.leg));
  }
  function validCost(s) {
    return s && count(s.correct) && Number.isFinite(s.ms) && s.ms >= 0 && count(s.used);
  }
  function validScore(s,r) {
    if (!validCost(s) || !count(s.wrong) || !count(s.false) ||
        s.correct+s.wrong > r.events || s.correct > r.matched ||
        !Number.isFinite(s.maxms) || s.maxms < 0 || s.maxms > s.ms ||
        typeof s.timeline !== "string" || !/^[0-6]{100}$/.test(s.timeline)) return false;
    const n = digit => s.timeline.split(digit).length-1;
    return n("2") <= r.admission && n("3") <= r.forwarding &&
      n("2")+n("3") === s.correct && n("4") === s.wrong && n("5") === s.false;
  }
  function valid() {
    if (!data || !positive(data.cpu) || !count(data.bytes) || !data.bytes ||
        !Array.isArray(data.methods) || data.methods.length !== methods.length ||
        !methods.every(m => data.methods.includes(m)) ||
        !Array.isArray(data.rows) || data.rows.length !== 64) return false;
    const keys = new Set();
    for (const r of data.rows) {
      if (!r || !count(r.seed) || r.seed < 9600 || r.seed > 9631 ||
          r.arm !== (r.seed % 2 ? "C" : "A") || !Object.hasOwn(labels,r.mode) ||
          r.variable !== (Math.floor(r.seed/4)%2 === Number(r.mode === "ramp")) ||
          keys.has(r.seed+"/"+r.mode) || !count(r.events) || !r.events ||
          !count(r.admission) || !count(r.forwarding) || r.admission+r.forwarding !== r.events ||
          !count(r.discordant) || r.discordant < r.events || !count(r.matched) ||
          r.matched > Math.min(r.events,100) || !r.results ||
          !validCost(r.screen) || r.screen.correct > r.events ||
          !methods.every(m => validScore(r.results[m],r)) ||
          (r.example != null && !validExample(r.example))) return false;
      keys.add(r.seed+"/"+r.mode);
    }
    return true;
  }
  if (!valid()) return;
  const rows = data.rows;
  const excess = rows.some(r => methods.some(m => {
    const s=r.results[m];
    return s.ms>data.cpu || s.maxms>10 || s.used>data.bytes;
  }));
  let order="seed", job=9600, mode="crest";
  const all={setting:"both",profile:"both",arm:"both"};
  const limits = {8:2.364624251593,16:2.131449545559,32:2.039513446396};
  function measure(left,right,{setting,profile,arm}) {
    const subset = rows.filter(r => (setting==="both" || r.variable === (setting==="variable")) &&
      (profile==="both" || r.mode===profile) && (arm==="both" || r.arm===arm));
    const groups = new Map();
    for (const r of subset) {
      if (!groups.has(r.seed)) groups.set(r.seed,[]);
      groups.get(r.seed).push(r);
    }
    const jobs = [...groups].sort((a,b) => a[0]-b[0]).map(([seed,runs]) => {
      runs.sort((a,b) => a.mode.localeCompare(b.mode));
      const fraction = m => avg(runs,r => 100*r.results[m].correct/r.events);
      const a=fraction(left), b=fraction(right);
      return {seed,runs,a,b,d:a-b};
    });
    const n=jobs.length, d=avg(jobs,j => j.d);
    const se=Math.sqrt(sum(jobs,j => (j.d-d)**2)/(n*(n-1))), margin=se*limits[n];
    const wins=jobs.filter(j => shade(j.d)==="win").length, losses=jobs.filter(j => shade(j.d)==="loss").length;
    return {jobs,subset,n,d,se,bounds:[d-margin,d+margin],a:avg(jobs,j=>j.a),b:avg(jobs,j=>j.b),
      wins,losses,ties:n-wins-losses,events:sum(subset,r=>r.events),
      total:(m,k)=>sum(subset,r=>r.results[m][k])};
  }
  // Student t survival from a bounded integral after t = sqrt(df) tan(theta).
  function pairedP(v) {
    if (!v.se) return Math.abs(v.d)<1e-12 ? 1 : 0;
    const df=v.n-1;
    function area(a) {
      const size=2048, step=(Math.PI/2-a)/size;
      const f = x => Math.cos(x)**(df-1);
      let total=f(a)+f(Math.PI/2);
      for (let i=1;i<size;i++) total+=(i%2 ? 4 : 2)*f(a+step*i);
      return total*step/3;
    }
    return Math.min(1,area(Math.atan(Math.abs(v.d)/v.se/Math.sqrt(df)))/area(0));
  }
  function axis(v) {
    const [low,high]=v.bounds, width=extent(v.bounds), x=n=>50+50*n/width;
    const line=el("div","line "+shade(v.d)), band=el("i"), point=el("b"), scale=el("div","scale");
    band.style.left=x(low)+"%";
    band.style.width=(x(high)-x(low))+"%";
    point.style.left=x(v.d)+"%";
    line.append(band,point);
    for (const label of ["−"+width,"0","+"+width]) scale.append(el("span","",label));
    $("axis").replaceChildren(line,scale);
    text("range","95% interval "+signed(low)+" to "+signed(high)+" pp");
  }
  function meter(m,value,fraction,color) {
    const row=el("div","metric"), rail=el("div","rail"), fill=el("i",color);
    fill.style.width=Math.min(100,100*fraction)+"%";
    rail.append(fill);
    row.append(el("strong","",names[m]),el("b","",value),rail);
    return row;
  }
  function overview(v,left,right) {
    const test=v.subset.length===64 && left==="plan" && tests.find(t=>t.right===right);
    const primary = test && right==="fixed";
    $("reset").hidden=!!primary;
    text("scope",primary ? "Primary comparison" : test ? "Secondary comparison" : "Descriptive view");
    text("population",v.subset.length+" runs · "+num(v.events)+" target pairs · "+num(v.subset.length*100)+" slots per strategy");
    $("bars").replaceChildren(meter(left,pct(v.a),v.a/100,"blue"),meter(right,pct(v.b),v.b/100,"teal"));
    const cells=["Pooled counts","Correct","Wrong","Missed"].map(s=>el("div","heading",s));
    for (const m of [left,right]) {
      const rightCount=v.total(m,"correct"), wrong=v.total(m,"wrong");
      cells.push(el("strong","",names[m]),...[rightCount,wrong,v.events-rightCount-wrong].map(n=>el("span","",num(n))));
    }
    $("totals").replaceChildren(...cells);
    text("false-note","Among pairs with one late payment and no injected hold, "+names[left]+" made "+
      num(v.total(left,"false"))+" false attributions and "+names[right]+" made "+num(v.total(right,"false"))+".");
    text("contrast-label",names[left]+" minus "+names[right]);
    text("gain",signed(v.d));
    $("gain").className=shade(v.d);
    axis(v);
    text("wins",v.wins+" wins · "+v.losses+" losses · "+v.ties+" ties across "+v.n+" jobs");
    const info = excess ? "A resource limit was exceeded." :
      test && !primary && test.p>=.05 ? "No clear difference after adjustment." :
      v.bounds[0] <= 0 && v.bounds[1] >= 0 ? "The interval includes zero." :
      "The interval favors "+names[v.d>0 ? left : right]+".";
    text("interpret",info+(test ? (primary ? " Paired p " : " Holm p ")+pLabel(test.p)+"." : " This interval is unadjusted."));
    text("definition","measures how often a trace identifies both the delayed payment and the correct stage before either receipt. A target pair is one where only the payment with an injected hold missed its five-second deadline. We average runs within jobs and weight jobs equally.");
  }
  function resources(v,left,right) {
    const both=[left,right], box=$("resources");
    box.replaceChildren();
    for (const [k,label,cap,unit] of [["ms","CPU time",data.cpu,"ms"],["used","Trace storage",data.bytes,"B"]]) {
      const section=el("div","res"), header=el("div","row");
      header.append(el("h3","",label),el("span","cap",num(cap)+" "+unit+" limit"));
      section.append(header);
      both.forEach((m,i)=>{
        const value=avg(v.subset,r=>r.results[m][k]);
        section.append(meter(m,(k==="ms" ? value.toFixed(2) : num(value))+" "+unit,value/cap,i?"teal":"blue"));
      });
      box.append(section);
    }
    text("cost-note","Bars show means per 20 s run. For each run and its slowest slot we take the median of three thread CPU readings, including feature preparation, selection and decoding. Each slot allows 10 ms and reserves 32 bytes for evidence. The limits exclude shared logging, model memory and Core.");
    const peaks=both.map(m=>{
      const max=k=>Math.max(...v.subset.map(r=>r.results[m][k])).toFixed(2);
      return names[m]+" reached "+max("ms")+" ms per run and "+max("maxms")+" ms per slot.";
    });
    text("cost-scope",excess?"Limit exceeded":"All seven met median limits");
    $("cost-scope").classList.toggle("alert",excess);
    $("cap-note").classList.toggle("alert",excess);
    text("cap-note","By peak median CPU time, "+peaks.join(" ")+(excess?
      " A policy exceeded a limit in the full test, so the estimates are descriptive only.":""));
    const recall=avg(v.jobs,j=>avg(j.runs,r=>100*r.screen.correct/r.events));
    const flags=v.subset.map(r=>r.screen);
    const bytes=new Set(v.subset.map(r=>r.mode==="crest"?1800:1600));
    text("flag-rate",pct(recall));
    text("flag-count",num(sum(flags,f=>f.correct))+" correct");
    text("flag-note","Mean CPU time was "+avg(flags,f=>f.ms).toFixed(2)+" ms per run. Flags occupied "+
      [...bytes].sort().map(num).join(" or ")+" of "+num(avg(flags,f=>f.used))+" reserved bytes."+
      (flags.some(f=>f.ms>data.cpu || f.used>data.bytes)?" This screen exceeded a resource limit.":""));

  }
  function rates(r) {
    return r.variable ? (r.seed<9616 ? [2,8,2,8] : [8,2,8,2]) : [5,5,5,5];
  }
  function stream(r,left,right) {
    const s=el("div","stream"), title=el("div","row");
    title.append(el("strong","",labels[r.mode]+" · "+r.events+" target pairs"),
      el("span","",r.admission+" admission · "+r.forwarding+" forwarding"));
    const schedule=el("div","phases"), blocks=el("div","blocks"), speeds=rates(r);
    blocks.style.gridTemplateColumns=speeds.map(n=>n+"fr").join(" ");
    speeds.forEach(rate=>blocks.append(el("i",rate===8?"fast":"",rate+"/s")));
    schedule.append(el("span"),blocks);
    s.append(title,schedule);
    for (const m of [left,right]) {
      const q=r.results[m], track=el("div","track"), marks=el("div","slots");
      const summary=codes.map((status,code)=>status+" "+(q.timeline.split(String(code)).length-1));
      marks.setAttribute("role","img");
      marks.setAttribute("aria-label",names[m]+" · "+summary.join(", "));
      [...q.timeline].forEach((digit,i)=>{
        const node=el("i","slot"+digit);
        node.title="Slot "+(i+1)+" · "+names[m]+" · "+codes[digit];
        marks.append(node);
      });
      track.append(el("span","",names[m]),marks,el("b","",q.correct+" correct"));
      s.append(track);
    }
    return s;
  }
  function pairPanel(r) {
    mode=r.mode;
    for (const node of $("pair-mode").children) node.setAttribute("aria-pressed",String(node.dataset.mode===mode));
    const p=r.example, stage=p.stage===1 ? "admission" : "forwarding";
    text("pair-heading",labels[r.mode]+" · Pair "+p.idx+" · The gateway added "+num(p.hold)+" ms at "+
      stage+" for payment "+(p.leg+1)+". The AI planner captured the trace "+p.tick.toFixed(1)+" ms after the first entry.");
    const chart=$("pair-chart"), legend=el("div","legend");
    legend.append(...[["slot2","Admission"],["slot3","Forwarding"],["wait","Submission to receipt"],
      ["capture","Trace"],["end","5 s deadline"],["done","Receipt"]].map(x=>legendItem(...x)));
    chart.replaceChildren(legend);
    const scale=Math.max(...p.legs.map(s=>s[4]))*1.025;
    function part(cls,from,to) {
      const mark=el("i",cls);
      mark.style.left=(from/scale*100)+"%";
      if (to!=null) mark.style.width=(to-from)/scale*100+"%";
      return mark;
    }
    p.legs.forEach(([a,b,c,ack,t],i)=>{
      const row=el("div","pair"), span=el("div","span");
      span.append(part("slot2",a,b),part("slot3",b,c),part("wait",c,t),part("end",a+5000),part("capture",p.tick),part("done",t));
      span.setAttribute("role","img");
      const details="Admission "+(b-a).toFixed(2)+" ms, forwarding "+(c-b).toFixed(2)+
        " ms, submission to receipt "+(t-c).toFixed(2)+" ms.";
      span.title=details;
      span.setAttribute("aria-label",details);
      const late=t-a>5000;
      row.append(el("b","","Payment "+(i+1)),span,
        el("strong",late?"late":"timely",((t-a)/1000).toFixed(3)+" s · "+(late?"Late":"On time")));
      chart.append(row);
    });
    text("pair-note","This completed record shows the first correct diagnosis by the AI planner in this run, regardless of the rules selected above. Each deadline starts at that payment’s entry. The injected hold identifies a source of delay. Other waits could still have made this payment late without it.");
  }
  function showJob(j,left,right) {
    job=j.seed;
    for (const b of $("jobs").children) {
      const active=Number(b.dataset.job)===job;
      b.setAttribute("aria-pressed",String(active));
      b.tabIndex=active?0:-1;
    }
    text("job","Job "+job+" · "+signed(j.d)+" pp");
    const s=j.runs[0].arm==="A" ? "A · 5.0 s · 1,000 operations" : "C · 4.5 s · 900 operations";
    text("job-note","Ledger "+s+" · "+j.runs.length+(j.runs.length===1?" run":" runs")+" · 100 slots per run");
    $("source").href=repo+job+"/measurements.json";
    const bound=j.runs.map(r=>labels[r.mode]+" "+r.matched+" of "+r.events).join(" · ");
    text("bound","With perfect hindsight, at most "+num(sum(j.runs,r=>r.matched))+
      " targets would fit the available slots ("+bound+"). Each pair and each slot can be used once.");
    const runs=j.runs.filter(r=>r.example);
    $("examples").hidden=!runs.length;
    if (runs.length) {
      const toggles=runs.map(r=>{
        const b=button(labels[r.mode],r.mode===mode,()=>pairPanel(r));
        b.dataset.mode=r.mode;
        return b;
      });
      $("pair-mode").replaceChildren(...toggles);
      $("pair-mode").hidden=runs.length===1;
      pairPanel(runs.find(r=>r.mode===mode)||runs[0]);
    }
    const shown=j.runs.map(r=>stream(r,left,right));
    const legend=el("div","legend slotlegend"), present=j.runs.map(r=>r.results[left].timeline+r.results[right].timeline).join("");
    codes.forEach((label,i)=>{
      if (present.includes(String(i))) legend.append(legendItem("slot"+i,label));
    });
    $("streams").replaceChildren(...shown,legend);
  }
  function jobList(v,left,right) {
    const jobs=v.jobs.slice(), limit=extent(jobs.map(j=>j.d));
    if (order==="effect") jobs.sort((a,b)=>b.d-a.d || a.seed-b.seed);
    text("job-summary","Choose a job to inspect its slots. Bars span −"+limit+" to +"+limit+" pp. Labels show the last two digits of each job ID.");
    text("legend-method",names[left]+" ahead");
    text("legend-other",names[right]+" ahead");
    $("jobs").className=jobs.length===16?"half":jobs.length===8?"quarter":"";
    const buttons=jobs.map(j=>{
      const btn=button(null,job===j.seed,()=>showJob(j,left,right));
      const stick=el("span","stick"), rect=el("i");
      btn.className=shade(j.d);
      btn.dataset.job=j.seed;
      btn.title="Job "+j.seed+" · "+signed(j.d)+" pp";
      btn.setAttribute("aria-label",btn.title);
      if (btn.className==="tie") {
        rect.style.height="2px";
        rect.style.top="calc(50% - 1px)";
      } else {
        rect.style[j.d>0?"bottom":"top"]="50%";
        rect.style.height=50*Math.abs(j.d)/limit+"%";
      }
      stick.append(rect);
      btn.append(stick,el("span","",String(j.seed).slice(-2)));
      return btn;
    });
    $("jobs").replaceChildren(...buttons);
    showJob(jobs.find(j=>j.seed===job)||jobs[0],left,right);
  }
  function planned() {
    const out=["fixed","greedy","clockplan","pending"].map(right=>{
      const v=measure("plan",right,all);
      return {right,v,p:pairedP(v)};
    });
    let prev=0;
    out.slice(1).sort((a,b)=>a.p-b.p).forEach((t,i)=>{
      prev=Math.min(1,Math.max(prev,t.p*(3-i)));
      t.p=prev;
    });
    const head=el("div","result-row head");
    for (const col of ["AI planner minus","Difference [95% interval]","p value","Comparison"]) head.append(el("span","",col));
    $("contrasts").append(head);
    out.forEach(({v,right,p},i)=>{
      const row=el("div","result-row"), label=el("button","",names[right]);
      label.type="button";
      label.addEventListener("click",()=>reset(right));
      label.setAttribute("aria-label","Compare AI planner with "+names[right]);
      const ci=el("span","result-ci");
      ci.append(el("b",shade(v.d),signed(v.d)),el("span",""," ["+v.bounds.map(signed).join(", ")+"]"));
      row.append(label,ci,el("span","result-p",pLabel(p).replace(/^= /,"")),
        el("span","verdict",i?"Secondary":"Primary"));
      $("contrasts").append(row);
    });
    text("test-note","Differences are in percentage points (pp). The primary p value comes from a two-sided paired t test. The three secondary p values use Holm correction. Each 95% interval is unadjusted.");
    return out;
  }
  function render() {
    const left=$("method").value, right=$("other").value;
    const state={setting:$("setting").value,profile:$("profile").value,arm:$("arm").value};
    const v=measure(left,right,state);
    overview(v,left,right);
    resources(v,left,right);
    jobList(v,left,right);
  }
  function options(preferred) {
    const choices=methods.filter(m=>m!==$("method").value);
    $("other").replaceChildren(...choices.map(k=>new Option(names[k],k)));
    $("other").value=choices.includes(preferred)?preferred:choices[0];
  }
  function reset(right) {
    for (const field in all) $(field).value=all[field];
    $("method").value="plan";
    options(right);
    render();
    $("other").focus({preventScroll:true});
    $("results").scrollIntoView({block:"start"});
  }
  $("jobs").addEventListener("keydown",ev=>{
    const buttons=[...$("jobs").children], i=buttons.indexOf(ev.target);
    if (i<0) return;
    const n=getComputedStyle($("jobs")).gridTemplateColumns.split(" ").length;
    const j={ArrowUp:i-n,ArrowDown:i+n,ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:buttons.length-1}[ev.key];
    if (j==null) return;
    ev.preventDefault();
    const b=buttons[Math.min(buttons.length-1,Math.max(0,j))];
    b.click();
    b.focus();
  });
  $("method").replaceChildren(...methods.map(k=>new Option(names[k],k)));
  options("fixed");
  for (const b of document.querySelectorAll("[data-sort]")) b.addEventListener("click",()=>{
    order=b.dataset.sort;
    for (const t of document.querySelectorAll("[data-sort]")) t.setAttribute("aria-pressed",String(t===b));
    render();
  });
  $("reset").addEventListener("click",()=>reset("fixed"));
  $("method").addEventListener("change",()=>{
    options($("other").value);
    render();
  });
  for (const id of ["setting","arm","other","profile"]) $(id).addEventListener("change",render);
  function paragraph(id,value) { $(id).append(el("p","",value)); }
  paragraph("stages","Both payments enter an admission stage and a forwarding stage before submission to Stellar Core. Each pair has a 50% chance of receiving no hold. In each remaining pair, a randomly chosen payment waits an extra 350, 850 or 1,600 ms in one of the two stages.");
  paragraph("stages","A target pair has just one late payment, and it is the one that received the extra hold. A payment counts as on time if the observer receives a successful ledger frame within five seconds of gateway entry. A diagnosis must identify the payment and the delayed stage before either receipt. A shared decoder chooses the longest observed gateway wait of at least 200 ms. A wrong diagnosis names the wrong payment or stage on a target. All other targets without a correct diagnosis count as missed.");
  paragraph("policies","The AI planner uses a learned score to assign competing pairs to the current slot and the next two. It takes the first choice, then plans again at the next slot. Greedy AI uses the same score and picks the highest immediately. The tuned clock ranks by timing and acknowledgements. Clock planner applies the same planning step to clock scores.");
  paragraph("policies","One ack first favors the oldest pair with exactly one gateway acknowledgement. Oldest pair and Newest eligible select by elapsed time. The candidate pool covers the last second. Each policy can trace a pair at most once. Stage labels and future receipts are withheld from the selection rules.");
  paragraph("readout","Each job has two runs. Crest shuffles blocks of 340, 240, 140, 100 and 80 payments/s. Ramp rotates 50, 100, 190, 300 and 160. One run has five trace slots/s. In the other, service alternates between two and eight slots/s. Each has a ten-second warm-up followed by 100 slots.");
  paragraph("readout","The difference is the first strategy’s diagnostic recall minus its comparator’s, in percentage points. A positive value favors the first strategy. Each 95% interval is a paired Student’s t interval across jobs. A positive primary finding also requires a gain under both traffic patterns and both service schedules. Filters change the selected jobs or streams and make the comparison descriptive. The hypothesis tests always use the complete data.");
  paragraph("readout","The hindsight bound matches targets to slots where the observed spans allow a correct early diagnosis. It uses future information unavailable to the strategies. A missed target in the slot view was traced too late or had too little evidence. The pooled missed count also includes targets never selected.");
  paragraph("limits","The gateway and receipt times come from synthetic payments on private Stellar Core networks. Four validators ran in two guest virtual machines with the observer and gateways on their parent VM. The machines shared a host within each job. The results do not establish performance across independent regions.");
  paragraph("limits","We replayed each decision at a recorded slot using only information available at the time. Capturing a deliberately injected delay tests whether tracing can locate it. Other delays may also have affected the same payment.");
  const tests=planned();
  render();
  $("error").hidden=true;
  $("results").hidden=false;
})();
