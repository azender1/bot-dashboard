(function(){
  "use strict";
  const API="https://countapi.mileshilliard.com/api/v1";
  const NS="bearpath_demand_v1";
  const ALLOWED=new Set(["x_pick","x_result","st_pick","st_result","direct","other","test"]);

  function cleanSource(v){
    const s=String(v||"").toLowerCase().trim();
    return ALLOWED.has(s)?s:"other";
  }
  function qsSource(){
    try{
      const p=new URLSearchParams(location.search);
      return p.has("src")?cleanSource(p.get("src")):null;
    }catch(e){return null;}
  }
  function source(){
    const q=qsSource();
    if(q){ try{localStorage.setItem("bp_last_source",q);}catch(e){} return q; }
    try{return cleanSource(localStorage.getItem("bp_last_source")||"direct");}catch(e){return "direct";}
  }
  function hit(name){
    const key=NS+"_"+String(name).replace(/[^a-z0-9_\-]/gi,"_").toLowerCase();
    return fetch(API+"/hit/"+encodeURIComponent(key),{cache:"no-store",keepalive:true}).then(r=>r.ok?r.json():null).catch(()=>null);
  }
  function get(name){
    const key=NS+"_"+String(name).replace(/[^a-z0-9_\-]/gi,"_").toLowerCase();
    return fetch(API+"/get/"+encodeURIComponent(key),{cache:"no-store"}).then(r=>r.ok?r.json():null).then(j=>j&&j.value!=null?Number(j.value):0).catch(()=>0);
  }
  function once(localKey,counter){
    try{
      if(localStorage.getItem(localKey)) return Promise.resolve(false);
      localStorage.setItem(localKey,"1");
    }catch(e){}
    return hit(counter).then(()=>true);
  }
  function todayET(){
    try{return new Intl.DateTimeFormat("en-CA",{timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());}
    catch(e){return new Date().toISOString().slice(0,10);}
  }
  function recordVisit(page){
    const src=source();
    if(src==="test") return src;
    hit("pageviews_"+page);
    once("bp_seen_page_"+page,"unique_"+page);
    once("bp_seen_source_"+src,"source_unique_"+src);

    const d=todayET();
    try{
      const first=localStorage.getItem("bp_first_visit_date");
      const last=localStorage.getItem("bp_last_visit_date");
      if(!first){
        localStorage.setItem("bp_first_visit_date",d);
        localStorage.setItem("bp_last_visit_date",d);
        hit("new_browsers");
      } else if(last!==d){
        localStorage.setItem("bp_last_visit_date",d);
        hit("return_visit_days");
        if(!localStorage.getItem("bp_ever_returned")){
          localStorage.setItem("bp_ever_returned","1");
          hit("returning_browsers");
        }
      }
    }catch(e){}
    return src;
  }
  function event(name){
    const src=source();
    if(src==="test") return;
    hit(name);
    hit(name+"_"+src);
  }
  window.BearPathDemand={hit,get,once,source,recordVisit,event,cleanSource};
})();