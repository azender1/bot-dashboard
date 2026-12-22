"""Read-only research display for the existing BearPath dashboard.

Reads pinned forecasts, locally reconciled outcome grades, and delayed Alpaca
snapshots. No trading, prediction generation, retraining or file writes.
"""
import argparse
import csv
import hashlib
import html
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
Q_VERSION = "bearpath_2x2_forward_v001"
C_VERSION = "v003_catalyst_2x2_v001"
PRIMARY = "V02_DIRECT2"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def esc(value):
    return html.escape(str(value), quote=True)


def field(value):
    return "n/a" if value is None else f"${float(value):,.2f}"


def pct(value):
    return "n/a" if value is None else f"{float(value):+.2f}%"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def manifest(root, target):
    f = root / "data" / "predictions" / target / "prediction_manifest.json"
    m = read(f)
    require(m["target_date"] == target, "manifest target mismatch")
    require(len(m["top"]) == 15 and len({x["symbol"] for x in m["top"]}) == 15,
            "original list must contain 15 distinct symbols")
    return f, m


def validate_common(record, target, as_of, picks, now):
    require(record["target_date"] == target and record["as_of"] == as_of, "target mismatch")
    stamp = datetime.fromisoformat(record["created_utc"].replace("Z", "+00:00"))
    require(stamp.tzinfo is not None and stamp <= now and
            stamp.astimezone(ET) < datetime.combine(datetime.strptime(target, "%Y-%m-%d").date(),
                                                    time(9, 30), ET),
            "invalid pre-open timestamp")
    require(len(picks) == 4 and len({x["symbol"] for x in picks}) == 4, "invalid picks")
    for side in ("loser", "winner"):
        require(sorted(x["rank"] for x in picks if x["side"] == side) == [1, 2],
                "invalid side ranks")
    return stamp.astimezone(ET)


def records(root, web, target, now, kind):
    mp, m = manifest(root, target)
    if kind == "quant":
        base = root / "data" / "research" / Q_VERSION
        f = base / "predictions" / f"{target}.json"
        if not f.exists():
            return None
        r = read(f)
        require(r["version"] == Q_VERSION and r["primary"] == PRIMARY, "invalid quantitative version")
        picks = r["predictions"][PRIMARY]
        stamp = validate_common(r, target, m["as_of"], picks, now)
        up = mp.parent / "eligible_universe.csv"
        require(r["manifest_sha256"].lower() == sha(mp) and r["universe_sha256"].lower() == sha(up),
                "quantitative frozen inputs changed")
        require(r["model_sha256"].lower() == sha(base / "model.json"), "model hash mismatch")
        require(r["script_sha256"].lower() == sha(root / "scripts" / "bearpath_2x2_forward.py"),
                "runner hash mismatch")
        with up.open(newline="", encoding="utf-8-sig") as cf:
            refs = {row["symbol"]: float(row["signal_close"]) for row in csv.DictReader(cf)}
        require(all(p["symbol"] in refs and refs[p["symbol"]] > 0 for p in picks), "missing frozen prices")
        note = f"Primary {PRIMARY} · {r['signal_status']} · {r['scoreable_n']}/{r['eligible_n']} scoreable"
    else:
        f = web / "research" / "catalyst" / f"{target}.json"
        if not f.exists():
            return None
        r = read(f)
        require(r["version"] == C_VERSION, "invalid catalyst version")
        picks = r["picks"]
        stamp = validate_common(r, target, m["as_of"], picks, now)
        refs = {row["symbol"]: float(row["close"]) for row in m["top"]}
        require(all(p["symbol"] in refs and refs[p["symbol"]] > 0 and
                    isinstance(p["reason"], str) and p["reason"].strip() for p in picks),
                "catalyst picks must come from original 15")
        note = "Original Downside 15 only · within-list research challenger"
    return {"kind": kind, "path": f, "record": r, "target": target, "as_of": m["as_of"],
            "picks": picks, "refs": refs, "stamp": stamp, "note": note, "manifest": mp}


def result_for(root, record):
    if not record:
        return None
    target = record["target"]
    official_path = record["manifest"].parent / "grade.json"
    if not official_path.exists():
        return None
    official = read(official_path)
    require(official["target_date"] == target, "official target mismatch")
    if record["kind"] == "quant":
        grade_path = root / "data" / "research" / Q_VERSION / "grades" / f"{target}.json"
        if not grade_path.exists():
            return None
        grade = read(grade_path)
        require(grade["target_date"] == target and grade["outcome_status"] == "CACHE_RECONCILED"
                and grade["prediction_sha256"] == sha(record["path"])
                and grade["model_sha256"] == record["record"]["model_sha256"]
                and grade["grade_source_sha256"] == sha(official_path), "quantitative grade mismatch")
        rows = [x for x in grade["rows"] if x["method"] == PRIMARY]
        require(len(rows) == 4 and
                {(x["symbol"], x["side"], x["prediction_rank"]) for x in rows} ==
                {(p["symbol"], p["side"], p["rank"]) for p in record["picks"]}, "grade picks mismatch")
        results = {}
        for x in rows:
            ret = x["actual_return_pct"]
            if not x["graded"] or ret is None:
                continue
            sym = x["symbol"]
            results[sym] = {"return": ret, "price": record["refs"][sym] * (1 + ret / 100),
                            "rank": x["actual_rank"], "rank_kind": "Universe " + x["side"],
                            "direction": bool(x["direction_correct"]), "hit2": bool(x["hit2"]),
                            "side": x["side"]}
        return {"rows": results, "scope": "CACHE_RECONCILED", "losers": grade["actual_losers"],
                "winners": grade["actual_winners"]}
    official_rows = official["picks"]
    original = {x["symbol"] for x in read(record["manifest"])["top"]}
    require(len(official_rows) == 15 and {x["symbol"] for x in official_rows} == original,
            "incomplete original official grade")
    ordered = sorted(official_rows, key=lambda x: (float(x["target_return_pct"]), x["symbol"]))
    gainers = sorted(official_rows, key=lambda x: (-float(x["target_return_pct"]), x["symbol"]))
    maps = {"loser": {x["symbol"]: i + 1 for i, x in enumerate(ordered)},
            "winner": {x["symbol"]: i + 1 for i, x in enumerate(gainers)}}
    rows = {x["symbol"]: x for x in official_rows}
    results = {}
    for p in record["picks"]:
        sym, side = p["symbol"], p["side"]
        x = rows[sym]
        ret = x["target_return_pct"]
        correct = ret < 0 if side == "loser" else ret > 0
        rank = maps[side][sym]
        results[sym] = {"return": ret, "price": x["target_close"], "rank": rank,
                        "rank_kind": "Within 15 " + side, "market_loser_rank": x["market_loser_rank"],
                        "direction": correct, "hit2": correct and rank <= 2, "side": side}
    tail = lambda a: " | ".join(f"{x['symbol']} {pct(x['target_return_pct'])}" for x in a[:2])
    return {"rows": results, "scope": "OFFICIAL V003 GRADE",
            "losers": tail(ordered), "winners": tail(gainers)}


def live_quotes(symbols, target, now):
    if not symbols or now.astimezone(ET).date().isoformat() != target:
        return {}, None
    if now.astimezone(ET).time() < time(9, 30):
        return {}, None
    key = os.environ.get("APCA_API_KEY_ID")
    secret = os.environ.get("APCA_API_SECRET_KEY") or os.environ.get("APCA_API_SECRET")
    if not key or not secret:
        return {}, "Delayed quotes unavailable"
    url = "https://data.alpaca.markets/v2/stocks/snapshots?" + urllib.parse.urlencode(
        {"symbols": ",".join(sorted(symbols)), "feed": "delayed_sip"})
    req = urllib.request.Request(url, headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            raw = json.load(response)
        prices = {}
        for sym in symbols:
            trade = raw.get(sym, {}).get("latestTrade", {})
            if not trade or not trade.get("t") or trade.get("p") is None:
                continue
            try:
                stamp = datetime.fromisoformat(trade["t"].replace("Z", "+00:00")).astimezone(ET)
                if stamp.date().isoformat() == target and stamp <= now:
                    prices[sym] = (float(trade["p"]), stamp.strftime("%H:%M:%S ET"))
            except (ValueError, TypeError):
                continue
        return prices, None
    except Exception:
        # Never publish API credentials or exception response bodies.
        return {}, "Delayed quotes unavailable"


def card(record, p, quote, graded):
    sym, side = p["symbol"], p["side"]
    frozen = record["refs"][sym]
    latest, move, stamp, detail = None, None, None, ""
    if graded:
        latest, move = graded["price"], graded["return"]
        detail = f" · {graded['rank_kind']} #{graded['rank']}"
        if graded.get("market_loser_rank") is not None:
            detail += f" · Universe loser #{graded['market_loser_rank']}"
    elif quote:
        latest, stamp = quote
        move = (latest / frozen - 1) * 100
        detail = f" · Delayed {stamp}"
    status, cls = "PENDING", "flat"
    if move is not None:
        ok = move < 0 if side == "loser" else move > 0
        status, cls = ("FLAT", "flat") if move == 0 else (("HIT", "hit") if ok else ("MISS", "miss"))
    body = f'<div class="pick {cls}"><div class="pickTop"><div><span class="rank">#{p["rank"]}</span> <b class="ticker">{esc(sym)}</b></div><span class="verdict {cls}">{status}</span></div>'
    body += f'<div class="priceRow"><div><span>Frozen</span><b>{field(frozen)}</b></div><div><span>{"Final" if graded else "Latest"}</span><b>{field(latest)}</b></div><div><span>Move</span><b class="{cls}Text">{pct(move)}</b></div></div>'
    if record["kind"] == "quant":
        reason = f'Model score {float(p["score"]):.7f}'
    else:
        reason = p["reason"]
    body += f'<div class="why">{esc(reason + detail)}</div>'
    if record["kind"] == "catalyst":
        links = []
        for i, url in enumerate(p.get("sources", [])[:3]):
            if isinstance(url, str) and urllib.parse.urlparse(url).scheme == "https":
                links.append(f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">Source {i+1}</a>')
        if links:
            body += '<div class="why">' + " · ".join(links) + "</div>"
    return body + "</div>"


def render_panel(kind, record, result, quotes, error, target, as_of):
    title = "Quantitative 2&times;2" if kind == "quant" else "Catalyst 2&times;2"
    if not record:
        # Keep the existing client-side Catalyst loader as a fallback for new records
        # posted between publisher cycles.
        identity = f' id="catalystResearch" data-target="{esc(target)}" data-as-of="{esc(as_of)}"' if kind == "cat" else ""
        return f'<section class="research"{identity}><div class="researchHead"><h2>{title}</h2><span class="researchStatus">Pending</span></div><div class="researchMeta">Target {esc(target)} · Awaiting a valid frozen prediction.</div><div class="researchGrid"></div><div class="researchNote">Research only.</div></section>'
    rows = result["rows"] if result else {}
    status = result["scope"] if result else ("LIVE / DELAYED" if quotes else "FROZEN")
    body = f'<section class="research"><div class="researchHead"><h2>{title}</h2><span class="researchStatus">{esc(status)}</span></div>'
    body += f'<div class="researchMeta">Target {esc(target)} · Frozen {record["stamp"].strftime("%Y-%m-%d %H:%M:%S ET")} · {esc(record["note"])}</div>'
    if error and not result:
        body += f'<div class="notice">{esc(error)}</div>'
    body += '<div class="researchGrid">'
    for side, label, cls in [("loser", "Predicted losers", "down"), ("winner", "Predicted winners", "up")]:
        body += f'<div class="researchLane {cls}"><h3>{label}</h3>'
        for p in sorted((x for x in record["picks"] if x["side"] == side), key=lambda x: x["rank"]):
            # An available EOD grade takes precedence. Missing research grades are pending, not live.
            body += card(record, p, None if result else quotes.get(p["symbol"]), rows.get(p["symbol"]))
        body += '</div>'
    body += '</div>'
    if result:
        body += f'<div class="researchNote">Actual losers: {esc(result["losers"])} · Actual gainers: {esc(result["winners"])}</div>'
    return body + '<div class="researchNote">Green = correct predicted direction; red = incorrect. Delayed quotes are provisional; no trade signals.</div></section>'


def history(root, web, now, kind):
    base = root / "data" / "research" / Q_VERSION / "predictions" if kind == "quant" else web / "research" / "catalyst"
    items = []
    for f in sorted(base.glob("????-??-??.json"), reverse=True):
        target = f.stem
        if target > now.astimezone(ET).date().isoformat():
            continue
        try:
            r = records(root, web, target, now, kind)
            if r:
                # Preserve frozen historical sessions even when grade validation fails.
                try:
                    g = result_for(root, r)
                except Exception:
                    g = None
                items.append((r, g))
        except Exception:
            # Do not turn invalid records into scored misses.
            continue
    return items


def history_html(kind, items):
    title = "Quantitative 2&times;2" if kind == "quant" else "Catalyst 2&times;2"
    scope = "Universe" if kind == "quant" else "Within 15"
    graded, direction, lh, wh, lg, wg = 0, 0, 0, 0, 0, 0
    table = []
    for r, result in items:
        rows = result["rows"] if result else {}
        correct = sum(x["direction"] for x in rows.values())
        left = sum(x["hit2"] for x in rows.values() if x["side"] == "loser")
        right = sum(x["hit2"] for x in rows.values() if x["side"] == "winner")
        graded += len(rows); direction += correct; lh += left; wh += right
        lg += sum(x["side"] == "loser" for x in rows.values())
        wg += sum(x["side"] == "winner" for x in rows.values())
        details = {}
        for side in ("loser", "winner"):
            values = []
            for p in sorted((x for x in r["picks"] if x["side"] == side), key=lambda x:x["rank"]):
                g = rows.get(p["symbol"])
                values.append(f'{esc(p["symbol"])} {field(r["refs"][p["symbol"]])} → {field(g["price"])} {pct(g["return"])} (#{g["rank"]})' if g else f'{esc(p["symbol"])} {field(r["refs"][p["symbol"]])} pending')
            details[side] = " · ".join(values)
        summary = f"{correct}/{len(rows)}" if rows else "Pending"
        tails = esc(f"L: {result['losers']} / W: {result['winners']}") if result else "Pending"
        table.append(f'<tr><td>{esc(r["target"])}</td><td>{details["loser"]}</td><td>{details["winner"]}</td><td>{summary}</td><td>{left if rows else "—"}</td><td>{right if rows else "—"}</td><td>{tails}</td></tr>')
    return f'<section class="research"><div class="researchHead"><h2>{title} track record</h2><span class="researchStatus">{scope}</span></div><div class="track"><div><span>Frozen sessions</span><b>{len(items)}</b></div><div><span>Direction / graded</span><b>{direction}/{graded}</b></div><div><span>Exact Top-2 losers</span><b>{lh}/{lg}</b></div><div><span>Exact Top-2 winners</span><b>{wh}/{wg}</b></div></div><div class="historyWrap"><table class="history"><thead><tr><th>Session</th><th>Predicted losers (actual rank)</th><th>Predicted winners (actual rank)</th><th>Direction</th><th>Top-2 L</th><th>Top-2 W</th><th>Actual extremes</th></tr></thead><tbody>{"".join(table)}</tbody></table></div><div class="researchNote">Pending records are not misses. Exact hits require correct direction and rank within the relevant Top-2. Quantitative ranks use reconciled full-universe grades; Catalyst ranks use the original 15 only.</div></section>'


def render(root, web, target, now=None, quote_loader=live_quotes):
    now = now or datetime.now(timezone.utc)
    _, m = manifest(root, target)
    current = {}
    grades = {}
    for kind in ("quant", "cat"):
        try:
            current[kind] = records(root, web, target, now, kind)
        except Exception:
            current[kind] = None
        try:
            grades[kind] = result_for(root, current[kind])
        except Exception:
            grades[kind] = None
    symbols = set()
    is_graded = (root / "data" / "predictions" / target / "grade.json").exists()
    if not is_graded:
        symbols = {p["symbol"] for kind in current if current[kind] and not grades[kind] for p in current[kind]["picks"]}
    quotes, note = quote_loader(symbols, target, now)
    output = []
    for kind in ("quant", "cat"):
        output.append(render_panel(kind, current[kind], grades[kind], quotes, note, target, m["as_of"]))
    for kind in ("quant", "cat"):
        output.append(history_html(kind, history(root, web, now, kind)))
    return "\n".join(output)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--web-root", required=True, type=Path)
    ap.add_argument("--target", required=True)
    a = ap.parse_args()
    # Windows PowerShell native output can decode only ASCII reliably; retain
    # Unicode as HTML entities.
    print(render(a.root, a.web_root, a.target).encode("ascii", "xmlcharrefreplace").decode("ascii"))


if __name__ == "__main__":
    main()
