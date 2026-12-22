import importlib.util
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
s=importlib.util.spec_from_file_location("research_live",Path(__file__).with_name("research-live.py"))
m=importlib.util.module_from_spec(s); s.loader.exec_module(m)

def put(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v))
    return p

with tempfile.TemporaryDirectory() as td:
    root=Path(td)/"root"; web=Path(td)/"web"
    symbols=[f"S{i:02d}" for i in range(1,16)]
    base=root/"data"/"research"/m.Q_VERSION
    runner=root/"scripts"/"bearpath_2x2_forward.py"
    runner.parent.mkdir(parents=True); runner.write_text("frozen runner")
    model=put(base/"model.json",{"unchanged":True})
    for target,asof in [("2026-12-21","2026-12-18"),("2026-12-22","2026-12-21")]:
        path=root/"data"/"predictions"/target
        mp=put(path/"prediction_manifest.json",{"target_date":target,"as_of":asof,
            "top":[{"symbol":t,"close":10} for t in symbols]})
        up=path/"eligible_universe.csv"
        up.write_text("symbol,signal_close\n"+"\n".join(f"{t},10" for t in symbols+["EXTRA"]))
        qp=[{"side":"loser","rank":1,"symbol":"S01","score":.1},{"side":"loser","rank":2,"symbol":"EXTRA","score":.2},
            {"side":"winner","rank":1,"symbol":"S02","score":.1},{"side":"winner","rank":2,"symbol":"S03","score":.2}]
        cp=[{"side":"loser","rank":1,"symbol":"S01","reason":"verified <event>","sources":["https://example.org"]},
            {"side":"loser","rank":2,"symbol":"S04","reason":"test"},
            {"side":"winner","rank":1,"symbol":"S05","reason":"test"},{"side":"winner","rank":2,"symbol":"S06","reason":"test"}]
        qf=put(base/"predictions"/f"{target}.json",{"version":m.Q_VERSION,"primary":m.PRIMARY,
            "as_of":asof,"target_date":target,"created_utc":asof+"T22:30:00Z","manifest_sha256":m.sha(mp),
            "universe_sha256":m.sha(up),"model_sha256":m.sha(model),"script_sha256":m.sha(runner),
            "signal_status":"SIGNAL_MATCHED","scoreable_n":16,"eligible_n":16,"predictions":{m.PRIMARY:qp}})
        cf=put(web/"research"/"catalyst"/f"{target}.json",{"version":m.C_VERSION,"as_of":asof,
            "target_date":target,"created_utc":asof+"T22:30:00Z","picks":cp})
        if target=="2026-12-21":
            ret={t:i-8 for i,t in enumerate(symbols)}
            grade=put(path/"grade.json",{"target_date":target,"picks":[
                {"symbol":t,"target_return_pct":r,"target_close":10*(1+r/100),"market_loser_rank":i+1}
                for i,(t,r) in enumerate(ret.items())]})
            qr=[{"method":m.PRIMARY,"side":p["side"],"prediction_rank":p["rank"],"symbol":p["symbol"],
                "actual_return_pct":-10 if p["side"]=="loser" else 5,"actual_rank":1 if p["rank"]==1 else 3,
                "graded":1,"direction_correct":1,"hit2":int(p["rank"]==1)} for p in qp]
            put(base/"grades"/f"{target}.json",{"target_date":target,"model_sha256":m.sha(model),
                "prediction_sha256":m.sha(qf),"grade_source_sha256":m.sha(grade),"outcome_status":"CACHE_RECONCILED",
                "actual_losers":"S01","actual_winners":"S15","rows":qr})
    seen=[]
    def quote_loader(s,t,n):
        seen.append(s)
        return {x:(9,"10:30:00 ET") for x in s},None
    out=m.render(root,web,"2026-12-22",datetime(2026,12,22,16,tzinfo=timezone.utc),quote_loader)
    assert seen[0]==set(["S01","EXTRA","S02","S03","S04","S05","S06"])
    assert 'EXTRA' in out and 'verified &lt;event&gt;' in out and "LIVE / DELAYED" in out
    assert "Quantitative 2&times;2 track record" in out and "Catalyst 2&times;2 track record" in out
    assert "<b>4/4</b>" in out and "<b>2/4</b>" in out
    assert "Universe loser" not in out.split("track record")[0]
    # Premarket, no live quote, frozen cards remain.
    pre=m.render(root,web,"2026-12-22",datetime(2026,12,22,2,tzinfo=timezone.utc),lambda *a: ({},None))
    assert 'FROZEN' in pre and 'PENDING' in pre
    # A mutated prediction must not pass the checksum provenance gate.
    q=base/"predictions"/"2026-12-21.json"
    val=json.loads(q.read_text()); val["predictions"][m.PRIMARY][0]["score"]=.9; q.write_text(json.dumps(val))
    r=m.records(root,web,"2026-12-21",datetime(2026,12,22,16,tzinfo=timezone.utc),"quant")
    try:
        m.result_for(root,r)
    except ValueError:
        pass
    else:
        raise AssertionError("mutated prediction accepted")
print("PASS: union of research symbols, delayed cards, both historical scorecards, premarket frozen state, official hash validation")
