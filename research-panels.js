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
