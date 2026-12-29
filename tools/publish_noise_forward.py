"""Publish sanitized, aggregate Noise Area paper observations to BearPath dashboard.
No brokerage calls. Never sends raw quotes, credentials, financial account information, or local paths.
"""
import argparse
import json
import math
import os
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = "https://github.com/azender1/bot-dashboard.git"
REL = Path("research/noise-forward.json")
SYMBOLS = ("QQQ", "SQQQ")

def avg(values):
    return sum(values) / len(values) if values else None

def snapshot(db):
    with sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True, timeout=15) as conn:
        conn.execute("BEGIN")
        states = [json.loads(r[0]) for r in conn.execute("SELECT body FROM state ORDER BY day")]
        rows = [(day,k,json.loads(b)) for day,k,b in conn.execute("SELECT day,kind,body FROM events ORDER BY id")]
    if not states:
        return None
    if any(s["feed"]!="iex" or s["version"]!="NOISE14_VWAP_FORWARD_V001" for s in states):
        raise ValueError("Unexpected feed or strategy version")
    first = states[0]["initial_equity"]
    last = states[-1]["equity"]
    sessions = []
    all_trades = []
    for s in states:
        es = [(k,e) for day,k,e in rows if day==s["day"]]
        trades = [e for k,e in es if k=="EXIT"]
        all_trades.extend(trades)
        sessions.append(dict(date=s["day"], status=s["status"],
            signals=sum(k=="SIGNAL" for k,_ in es),
            missed=sum(k in ("MISSED_SIGNAL","BLOCKED_SIGNAL","MISSED_ENTRY") for k,_ in es),
            qqq_trades=sum(e["symbol"]=="QQQ" for e in trades),
            sqqq_trades=sum(e["symbol"]=="SQQQ" for e in trades),
            return_pct=100*(s["equity"]/s["initial_equity"]-1) if s["status"] in ("COMPLETE","COMPLETE_WITH_MISSES") else None))
    lanes = {}
    for sym in SYMBOLS:
        trades = [e for e in all_trades if e["symbol"]==sym]
        lanes[sym] = dict(trades=len(trades),
            win_pct=100*sum(e["pnl"]>0 for e in trades)/len(trades) if trades else None,
            mean_trade_pct=avg([e["return_pct"] for e in trades]),
            mean_spread_bps=avg([e["spread_roundtrip_bps"] for e in trades]))
    return dict(version="noise_forward_dashboard_v001", feed="iex",
        published_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        sessions=sessions, trades=len(all_trades),
        win_pct=100*sum(e["pnl"]>0 for e in all_trades)/len(all_trades) if all_trades else None,
        realized_return_pct=100*(last/first-1), lanes=lanes)

def git(root,*args):
    return subprocess.run(["git","-C",str(root),*args],check=True,text=True,capture_output=True).stdout.strip()

def publish(db,root):
    if not db.is_file():
        print("No paper observations yet; nothing published.")
        return
    d=snapshot(db)
    if d is None:
        print("No paper observations yet; nothing published.")
        return
    if not root.exists():
        subprocess.run(["git","clone","--branch","main","--single-branch",REPO,str(root)],check=True)
    if git(root,"remote","get-url","origin")!=REPO or git(root,"branch","--show-current")!="main":
        raise RuntimeError("Unexpected dashboard clone; refusing to publish")
    if git(root,"status","--porcelain"):
        raise RuntimeError("Publisher clone is not clean; inspect before retrying")
    git(root,"pull","--rebase","origin","main")
    path=root/REL
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.is_file():
        prior=json.loads(path.read_text(encoding="utf-8"))
        if prior.get("sessions",[]) and prior["sessions"][-1]["date"]>d["sessions"][-1]["date"]:
            raise RuntimeError("Remote snapshot is newer; refusing to overwrite")
        old_sessions=prior.get("sessions",[])
        if set(x["date"] for x in old_sessions)-set(x["date"] for x in d["sessions"]):
            raise RuntimeError("Local ledger lacks previously published dates; refusing to overwrite")
        if {k:v for k,v in prior.items() if k!="published_utc"}=={k:v for k,v in d.items() if k!="published_utc"}:
            print("No changed paper observations.")
            return
    path.write_text(json.dumps(d,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    git(root,"add","--",str(REL))
    git(root,"commit","-m","Publish Noise Area paper observations")
    for attempt in range(3):
        try:
            git(root,"push","origin","HEAD:main")
            print("Published aggregate paper observations:",d["sessions"][-1]["date"])
            return
        except subprocess.CalledProcessError:
            if attempt==2:raise
            time.sleep(3)
            git(root,"pull","--rebase","origin","main")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--project",type=Path,default=Path(r"C:\trading\bearpath_lab_v0_1"))
    p.add_argument("--preview",action="store_true")
    a=p.parse_args()
    home=a.project/"noise_forward"
    db=home/"state_iex"/"forward.sqlite"
    if a.preview:
        print(json.dumps(snapshot(db) if db.is_file() else None,indent=2,allow_nan=False))
    else:
        publish(db,home/"dashboard_publish_clone")
if __name__=="__main__":
    main()
