(() => {
  "use strict";
  const panel = document.getElementById("catalystResearch");
  if (!panel) return;
  const target = panel.dataset.target;
  const status = panel.querySelector(".researchStatus");
  const meta = panel.querySelector(".researchMeta");
  const grid = panel.querySelector(".researchGrid");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(target || "")) return;
  const originalGrid = document.querySelector(".wrap > .grid");
  const members = new Set(Array.from(originalGrid ? originalGrid.querySelectorAll(".ticker") : []).map(el => el.textContent.trim().replace(/^\$/, "")));
  const fmt = new Intl.DateTimeFormat("sv-SE", {timeZone:"America/New_York", year:"numeric",month:"2-digit", day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"});
  const formatET = d => fmt.format(d).replace(",", "");
  const make = (tag, cls, txt) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (txt !== undefined) el.textContent = txt;
    return el;
  };
  const pending = message => { status.textContent = "Pending"; meta.textContent = message; grid.replaceChildren(); };
  fetch("./research/catalyst/" + encodeURIComponent(target) + ".json", {cache:"no-store"})
    .then(async response => {
      if (response.status === 404) return null;
      if (!response.ok) throw new Error("Unable to read");
      return response.json();
    })
    .then(record => {
      if (!record) { pending("Target " + target + " · Awaiting the first nightly catalyst report."); return; }
      if (record.version !== "v003_catalyst_2x2_v001" || record.target_date !== target || record.as_of !== panel.dataset.asOf || !Array.isArray(record.picks) || record.picks.length !== 4) throw new Error("Record mismatch");
      const created = new Date(record.created_utc);
      if (!Number.isFinite(+created) || !/Z$|[+-]\d{2}:\d{2}$/.test(record.created_utc) || +created > Date.now() || formatET(created) >= target + " 09:30:00") throw new Error("Invalid freeze time");
      if (new Set(record.picks.map(p => p.symbol)).size !== 4 || record.picks.some(p => !members.has(p.symbol) || typeof p.reason !== "string" || !p.reason.trim())) throw new Error("Invalid frozen list");
      const lanes = [];
      for (const [side, label, cls] of [["loser", "Predicted losers", "down"], ["winner", "Predicted winners", "up"]]) {
        const rows = record.picks.filter(p => p.side === side).sort((a,b) => a.rank-b.rank);
        if (rows.length !== 2 || rows[0].rank !== 1 || rows[1].rank !== 2) throw new Error("Invalid side ranks");
        const lane = make("div", "researchLane " + cls);
        lane.append(make("h3", "", label));
        rows.forEach(p => {
          const item = make("div", "researchPick");
          item.append(make("b", "", "#" + p.rank + "  " + p.symbol), make("small", "", p.reason));
          if (Array.isArray(p.sources)) {
            const links = make("small", "");
            p.sources.slice(0, 3).forEach((url, i) => {
              try { const u = new URL(url); if (u.protocol !== "https:") return;
                const a = make("a", "", "Source " + (i + 1)); a.href = u.href; a.target = "_blank"; a.rel = "noopener noreferrer";
                if (links.childNodes.length) links.append(" · "); links.append(a);
              } catch {}
            });
            if (links.childNodes.length) item.append(links);
          }
          lane.append(item);
        });
        lanes.push(lane);
      }
      grid.replaceChildren(...lanes);
      status.textContent = "Frozen";
      meta.textContent = "Target " + target + " · Frozen " + formatET(created) + " ET · From the original 15";
    })
    .catch(() => pending("Target " + target + " · No valid, matching published catalyst record yet."));
})();

/* Independent Noise Area observation panel; survives generated index refreshes. */
(() => {
  "use strict";
  const anchor = document.getElementById("catalystResearch");
  if (!anchor || document.getElementById("noiseForward")) return;
  const make = (tag, cls, txt) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt !== undefined) e.textContent = String(txt);
    return e;
  };
  const p = make("section","research"); p.id="noiseForward";
  const head=make("div","researchHead"), status=make("span","researchStatus","Preflight passed");
  head.append(make("h2","","QQQ / SQQQ · Noise Area"),status);
  const meta=make("div","researchMeta","Scheduled first session: 2026-12-29 · 9:25 AM ET · IEX · local paper simulation");
  const lanes=make("div","researchGrid"), cards={};
  for (const [symbol,cls,rule,annual] of [["QQQ","up","Bullish breakout + VWAP","+2.51%"],["SQQQ","down","Bearish breakout + VWAP","+3.51%"]]) {
    const lane=make("div","researchLane "+cls);
    lane.append(make("h3","",symbol+" lane"),make("div","researchPick",rule));
    const current=make("div","researchPick","Awaiting first observation");
    const hist=make("small","", "Historical annualized return at 2 bps/side: "+annual);
    hist.style.color="var(--muted)";
    lane.append(current,hist);lanes.append(lane);cards[symbol]=current;
  }
  const stats=make("div","track"), values={};
  for(const [key,label] of [["sessions","Finalized sessions"],["trades","Closed trades"],["win","Profitable trades"],["return","Realized return"]]){
    const cell=make("div",""); const val=make("b","","Pending"); cell.append(make("span","",label),val);stats.append(cell);values[key]=val;
  }
  const wrap=make("div","historyWrap"), table=make("table","history"), tbody=make("tbody","");
  const thead=make("thead",""), tr=make("tr","");
  ["Session","Status","Signals","Missed","QQQ trades","SQQQ trades","Net return"].forEach(s=>tr.append(make("th","",s)));
  thead.append(tr);table.append(thead,tbody);wrap.append(table);
  const note=make("div","researchNote","Historical combined annualized return: +6.11% at 2 bps/side, −2.83% at 5 bps/side (2,208 sessions). Forward results use observed bid/ask, not actual orders or guaranteed fills. Historical returns are not forward results.");
  const replayNote=make("div","researchNote","Dec 29 retrospective replay (78/78 IEX bars, 12/12 evaluations): all CASH, 0 qualifying QQQ or SQQQ entries. The scheduled run failed at startup; this reconstruction is not a forward result and is excluded from the forward track record.");
  p.append(head,meta,lanes,stats,wrap,replayNote,note);anchor.after(p);
  const pct=n=>Number.isFinite(n)?(n>0?"+":"")+n.toFixed(2)+"%":"Pending";
  fetch("./research/noise-forward.json",{cache:"no-store"}).then(r=>{if(!r.ok) throw Error("No snapshot");return r.json();}).then(d=>{
    if(d.version!=="noise_forward_dashboard_v001" || d.feed!=="iex" || !Array.isArray(d.sessions) || !d.lanes) throw Error("Invalid snapshot");
    if(!d.sessions.length){status.textContent="Awaiting first observation";return;}
    const nowET = new Intl.DateTimeFormat("sv-SE", {timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(new Date()).replace(",","");
    const unfinished = s => s.status === "RUNNING" && nowET >= s.date + " 16:10";
    const statusLabel = s => unfinished(s) ? "INCOMPLETE / NOT FINALIZED" : s.status.replaceAll("_"," ");
    const last = d.sessions[d.sessions.length-1];
    status.textContent="Paper observations · "+statusLabel(last);
    if(unfinished(last)) status.style.color="var(--bad)";
    meta.textContent="Data through "+d.sessions[d.sessions.length-1].date+" · Published "+d.published_utc+" · IEX · no real orders";
    values.sessions.textContent=d.sessions.filter(s=>s.status==="COMPLETE" || s.status==="COMPLETE_WITH_MISSES").length;values.trades.textContent=d.trades;values.win.textContent=pct(d.win_pct);values.return.textContent=d.sessions.some(s=>s.return_pct!==null) || d.trades>0 ? pct(d.realized_return_pct) : "Pending";
    if(unfinished(last)) meta.textContent+=" · Session not finalized; no valid daily result yet.";
    for(const sym of ["QQQ","SQQQ"]){const l=d.lanes[sym];cards[sym].textContent=l.trades+" closed · "+pct(l.win_pct)+" profitable · "+pct(l.mean_trade_pct)+" mean trade · "+(Number.isFinite(l.mean_spread_bps)?l.mean_spread_bps.toFixed(2)+" bps mean round-trip spread":"spread pending");}
    tbody.replaceChildren();
    d.sessions.slice().reverse().forEach(s=>{const row=make("tr","");[s.date,statusLabel(s),s.signals,s.missed,s.qqq_trades,s.sqqq_trades,pct(s.return_pct)].forEach(v=>row.append(make("td","",v)));tbody.append(row);});
  }).catch(()=>{meta.textContent+=" · No published forward results yet.";});
})();

/* Frozen selective-entry challenger: independent paper ledger. */
(() => {
  "use strict";
  const anchor=document.getElementById("noiseForward");
  if (!anchor||document.getElementById("noiseChallenger")) return;
  const make=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!==undefined)e.textContent=String(txt);return e;};
  const p=make("section","research");p.id="noiseChallenger";
  const head=make("div","researchHead"),status=make("span","researchStatus","Awaiting local preflight");
  head.append(make("h2","","QQQ / SQQQ · WF Edge + Regime"),status);
  const meta=make("div","researchMeta","Frozen selective-entry challenger · December model trained on dates before 2026-12-01 · IEX · separate simulated account");
  const lanes=make("div","researchGrid"),cards={};
  for(const [sym,cls,desc] of [["QQQ","up","Bullish NOISE100 episode + predicted net > 0 + trend efficiency"],["SQQQ","down","Bearish NOISE100 episode + predicted net > 0 + trend efficiency"]]){
    const c=make("div","researchLane "+cls),v=make("div","researchPick","Awaiting observation");
    c.append(make("h3","",sym+" lane"),make("div","researchPick",desc),v);lanes.append(c);cards[sym]=v;
  }
  const stats=make("div","track"),values={};
  for(const [key,label] of [["sessions","Finalized sessions"],["trades","Closed trades"],["win","Profitable trades"],["return","Realized return"]]){
    const cell=make("div",""),v=make("b","","Pending");cell.append(make("span","",label),v);stats.append(cell);values[key]=v;
  }
  const wrap=make("div","historyWrap"),table=make("table","history"),thead=make("thead",""),tbody=make("tbody",""),tr=make("tr","");
  ["Session","Status","Signals","Missed","Candidates","Approved","QQQ","SQQQ","Net return"].forEach(x=>tr.append(make("th","",x)));
  thead.append(tr);table.append(thead,tbody);wrap.append(table);
  const detail=make("div","researchNote","Historical (2022+): +0.49% annualized at 5 bps/side, −6.92% maximum drawdown; 2025+ +0.87%. Reused historical data; improvement not statistically established. Frozen model for the prospective pilot, no real orders.");
  const observed=make("div","researchNote","");
  p.append(head,meta,lanes,stats,wrap,observed,detail);anchor.after(p);
  const pct=n=>Number.isFinite(n)?(n>0?"+":"")+n.toFixed(2)+"%":"Pending";
  fetch("./research/noise-challenger.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("Awaiting data");return r.json();}).then(d=>{
    if(d.version!=="noise_challenger_dashboard_v001"||d.feed!=="iex"||!Array.isArray(d.sessions)||!d.lanes)throw Error("Invalid data");
    if(!d.sessions.length)return;
    const nowET=new Intl.DateTimeFormat("sv-SE",{timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(new Date()).replace(",","");
    const stale=s=>s.status==="RUNNING"&&nowET>=s.date+" 16:10";
    const label=s=>stale(s)?"INCOMPLETE / NOT FINALIZED":s.status.replaceAll("_"," ");
    const last=d.sessions[d.sessions.length-1];
    status.textContent="Paper observations · "+label(last);if(stale(last))status.style.color="var(--bad)";
    meta.textContent="Through "+last.date+" · Published "+d.published_utc+" · Frozen cutoff "+d.model_cutoff+" · IEX";
    values.sessions.textContent=d.sessions.filter(s=>s.status==="COMPLETE"||s.status==="COMPLETE_WITH_MISSES").length;
    values.trades.textContent=d.trades;values.win.textContent=pct(d.win_pct);
    values.return.textContent=d.sessions.some(s=>s.return_pct!==null)||d.trades>0?pct(d.realized_return_pct):"Pending";
    observed.textContent="Recorded session-equity drawdown: "+(d.sessions.some(s=>s.return_pct!==null)||d.trades>0?pct(d.session_end_drawdown_pct):"Pending")+" · Quote-based simulation only; no real fills.";
    for(const sym of ["QQQ","SQQQ"]){const l=d.lanes[sym];cards[sym].textContent=l.trades+" closed · "+pct(l.win_pct)+" profitable · "+pct(l.mean_trade_pct)+" mean trade · "+(Number.isFinite(l.mean_spread_bps)?l.mean_spread_bps.toFixed(2)+" bps mean round-trip spread":"spread pending");}
    tbody.replaceChildren();
    d.sessions.slice().reverse().forEach(s=>{const row=make("tr","");[s.date,label(s),s.signals,s.missed,s.candidates,s.approved,s.qqq_trades,s.sqqq_trades,pct(s.return_pct)].forEach(x=>row.append(make("td","",x)));tbody.append(row);});
  }).catch(()=>{meta.textContent+=" · No published forward observations yet.";});
})();

/* Frozen Winner Rider: independent quote-reconciled shadow lanes. */
(() => {
  "use strict";
  const anchor=document.getElementById("noiseChallenger")||document.getElementById("noiseForward")||document.getElementById("catalystResearch");
  if(!anchor||document.getElementById("winnerForward"))return;
  const make=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!==undefined)e.textContent=String(txt);return e;};
  const p=make("section","research");p.id="winnerForward";
  const head=make("div","researchHead"),status=make("span","researchStatus","Awaiting first session");
  head.append(make("h2","","BearPath 15 · Winner Rider"),status);
  const meta=make("div","researchMeta","Live IEX decisions · delayed SIP quote reconciliation after close · no broker orders");
  const grid=make("div","researchGrid"),cards={};
  const lanes=["RELATIVE_LOOSE","RELATIVE_LIMIT_ONLY"];
  const names={"RELATIVE_LOOSE":"Relative + execution guard","RELATIVE_LIMIT_ONLY":"Relative + limit only"};
  for(const lane of lanes){
    const c=make("div","researchLane up"),v=make("div","researchPick","Awaiting data");
    c.append(make("h3","",names[lane]),make("div","researchPick",lane==="RELATIVE_LOOSE"?"Fresh IEX quote, spread, deviation and displayed size gates":"1% entry price cap; comparison lane"),v);
    grid.append(c);cards[lane]=v;
  }
  const wrap=make("div","historyWrap"),table=make("table","history"),thead=make("thead",""),tbody=make("tbody",""),tr=make("tr","");
  ["Session","Lane","Status","Polls","Signals","Intents","Rejected","Trades","Net P&L"].forEach(x=>tr.append(make("th","",x)));
  thead.append(tr);table.append(thead,tbody);wrap.append(table);
  p.append(head,meta,grid,wrap,make("div","researchNote","Independent $1,500 reference accounts · fixed $500 positions, max two concurrent per lane · 25 bps/side extra above quoted spread · incomplete sessions excluded from P&L. Quote proxy, not actual broker fills."));anchor.after(p);
  const pct=n=>Number.isFinite(n)?(n>0?"+":"")+n.toFixed(2)+"%":"Pending";
  const usd=n=>Number.isFinite(n)?(n<0?"−":"+")+"$"+Math.abs(n).toFixed(2):"Pending";
  fetch("./research/winner-forward.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("Awaiting data");return r.json();}).then(d=>{
    if(d.version!=="RELATIVE_LOOSE_LIMIT_ONLY_FORWARD_V001"||!Array.isArray(d.sessions)||!d.lanes)throw Error("Invalid data");
    if(!d.sessions.length)return;
    const last=d.sessions[d.sessions.length-1];
    status.textContent=lanes.every(l=>last.lanes[l].status==="COMPLETE")?"Last session reconciled":"Incomplete / missing capture";
    if(!lanes.every(l=>last.lanes[l].status==="COMPLETE"))status.style.color="var(--bad)";
    meta.textContent+=" · Through "+last.date+" · Published "+d.published_utc;
    for(const lane of lanes){const v=d.lanes[lane];cards[lane].textContent=v.finalized+" finalized · "+v.trades+" closed · "+pct(v.win_pct)+" profitable · "+usd(v.net_dollars)+" net · "+pct(v.return_pct)+" return · "+pct(v.max_closing_dd_pct)+" closing drawdown";}
    d.sessions.slice().reverse().forEach(s=>lanes.forEach(l=>{const v=s.lanes[l],r=make("tr","");[s.date,names[l],v.status.replaceAll("_"," "),s.observed_marks+"/"+s.expected_marks,v.signals,v.intents,v.rejected,v.trades,usd(v.net_dollars)].forEach(x=>r.append(make("td","",x)));tbody.append(r);}));
  }).catch(()=>{meta.textContent+=" · No published forward results yet.";});
})();
