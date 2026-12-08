"""Plain-Python orchestration. No agent framework.

privacy gate -> normalize merchants -> [per traveler, in parallel: link, rebuild trips,
detect + size] -> model picks for ambiguous links -> root causes -> savings ranges ->
clusters -> explanations -> evals -> export.

Usage: python -m xray.pipeline [--run default] [--version 1] [--offline] [--export]
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed, ThreadPoolExecutor
from datetime import date

from . import refdata as R
from .config import CLIENT, SIM, LLM as LCFG, LEAK_TYPES, ROOT_CAUSES, REALIZATION, VERSION_NOTES, WEAK_SPOT_REASONS, data_dir, ROOT
from .core import Ctx, process_shard, D, fnum
from .llm import LLM
from .normalize import normalize
from .privacy import Gate
from . import reason
from . import evals as E
from .site_data import split as split_site_data

STAGES = [
    ("privacy", "Privacy gate"),
    ("normalize", "Normalize merchants"),
    ("link", "Match records · rebuild trips · detect"),
    ("resolve", "Resolve unclear matches"),
    ("root_cause", "Root causes"),
    ("size", "Size dollars"),
    ("explain", "Explain + propose fixes"),
    ("evals", "Evals vs planted truth"),
]


class Events:
    def __init__(self, sink=None):
        self.t0 = time.time()
        self.items = []
        self.sink = sink

    def __call__(self, **ev):
        ev["t"] = round(time.time() - self.t0, 2)
        self.items.append(ev)
        if self.sink:
            self.sink(ev)


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ingest(raw, gate: Gate, version: int = 1):
    gate.load_directory(raw / "hr_directory.csv")
    tok = lambda x: gate.token("emp", x)
    cards = []
    for r in read_csv(raw / "card_transactions.csv"):
        cards.append({
            "id": r["TRANS_ID"], "emp": tok(r["EMPLOYEE_ID"]), "acct": gate.token("acct", r["ACCOUNT_NO"]),
            "charge": D(r["CHARGE_DATE"]), "post": D(r["POST_DATE"]), "usd": float(r["BILLED_AMOUNT"]),
            "local": float(r["LOCAL_AMOUNT"]), "cur": r["LOCAL_CURRENCY"], "SE_NAME": r["SE_NAME"],
            "se": r["SE_NAME"], "se_city": r["SE_CITY"], "SE_CITY": r["SE_CITY"], "country": r["SE_COUNTRY"],
            "MCC": r["MCC"], "CHAIN_CODE": r["CHAIN_CODE"], "TICKET_NUMBER": r["TICKET_NUMBER"],
            "ticket": r["TICKET_NUMBER"], "routing": r["ROUTING"], "carrier": r["CARRIER_CODE"],
            "cls": r["CLASS_OF_SERVICE"], "dep": D(r["DEPARTURE_DATE"]), "arr": D(r["ARRIVAL_DATE"]),
            "dpt": D(r["CHECKOUT_DATE"]), "nights": r["NIGHTS"], "rate": r["ROOM_RATE"], "folio": r["FOLIO_NUMBER"],
            # names (CARDMEMBER_NAME, PASSENGER_NAME, GUEST_NAME) and ACCOUNT_NO are dropped here
        })
    exps = []
    for r in read_csv(raw / "expense_entries.csv"):
        exps.append({
            "id": r["EntryID"], "report": r["ReportID"], "emp": tok(r["EmployeeID"]), "type": r["ExpenseTypeName"],
            "date": D(r["TransactionDate"]), "usd": fnum(r["PostedAmount"]), "vendor": r["VendorDescription"],
            "payment": r["PaymentTypeCode"], "card_id": r["CardTransactionID"], "city": r["LocationCity"],
            "start": D(r["StartDate"]), "end": D(r["EndDate"]), "comment": gate.scrub(r["Comment"]),
        })
    bks = []
    for r in read_csv(raw / "program_bookings.csv"):
        cin, cout = D(r["CHECK_IN"]), D(r["CHECK_OUT"])
        bks.append({
            "id": r["SEG_ID"], "pnr": r["PNR"], "emp": tok(r["EMPLOYEE_ID"]), "bdate": D(r["BOOKING_DATE"]),
            "source": r["BOOKING_SOURCE"], "type": r["SEGMENT_TYPE"], "ticket": r["TICKET_NUMBER"],
            "carrier": r["VALIDATING_CARRIER"], "origin": r["ORIGIN"], "dest": r["DESTINATION"],
            "dep": D(r["DEPART_DATE"]), "ret": D(r["RETURN_DATE"]), "cabin": r["CABIN"], "fare": fnum(r["FARE_USD"]),
            "llf": fnum(r["LOWEST_LOGICAL_FARE_USD"]), "chain": r["HOTEL_CHAIN"], "prop_id": r["PROPERTY_ID"],
            "prop_name": r["PROPERTY_NAME"], "city": r["CITY"], "cin": cin, "cout": cout,
            "nights": (cout - cin).days if cin and cout else 0, "rate_code": r["RATE_CODE"],
            "neg_flag": r["NEGOTIATED_FLAG"], "nightly": fnum(r["NIGHTLY_RATE"]), "cur": r["CURRENCY"],
        })
    invs = []
    name_methods = defaultdict(int)
    for r in read_csv(raw / "regional_agency_invoices.csv"):
        if r["STAFF_NO"]:
            emp, method = tok(r["STAFF_NO"]), "staff_no"
        else:
            # v1: narrow same-name collisions to employees in the agency's country
            emp, method = gate.resolve_name(r["TRAVELER"], R.REGIONAL_AGENCY_COUNTRY if version >= 1 else None)
        name_methods[method] += 1
        invs.append({"id": r["INVOICE_LINE_ID"], "inv_no": r["INVOICE_NO"], "date": D(r["INVOICE_DATE"]),
                     "emp": emp, "name_method": method, "service": r["SERVICE"], "desc": r["DESCRIPTION"],
                     "ticket": r["TICKET_NO"], "amount": float(r["AMOUNT"]), "cur": r["CURRENCY"],
                     "travel_date": D(r["TRAVEL_DATE"]), "city": r["CITY"]})
    hotel_program = read_csv(raw / "hotel_program.csv")
    return cards, exps, bks, invs, hotel_program, dict(name_methods)


def record_index(cards, exps, bks, invs):
    recs = {}
    for c in cards:
        recs[c["id"]] = {"id": c["id"], "source": "card", "date": c["charge"].isoformat(), "posted": c["post"].isoformat(),
                         "merchant": c["se"], "mcc": c["MCC"], "chain": c["CHAIN_CODE"], "city": c["se_city"],
                         "amount_usd": c["usd"], "amount_local": c["local"], "currency": c["cur"],
                         "ticket": c["ticket"], "route": c["routing"],
                         "dates": f"{c['arr']} to {c['dpt']}" if c["arr"] else "", "nights": c["nights"],
                         "kind": c["norm"]["kind"], "supplier": c["norm"]["canonical"], "norm_method": c["norm"]["method"]}
    for e in exps:
        recs[e["id"]] = {"id": e["id"], "source": "expense", "date": e["date"].isoformat() if e["date"] else "",
                         "type": e["type"], "amount_usd": e["usd"], "merchant": e["vendor"], "payment": e["payment"],
                         "card_txn": e["card_id"], "city": e["city"],
                         "dates": f"{e['start']} to {e['end']}" if e["start"] else "", "comment": e["comment"]}
    for b in bks:
        if b["type"] == "AIR":
            recs[b["id"]] = {"id": b["id"], "source": "booking", "type": "AIR", "pnr": b["pnr"],
                             "date": b["bdate"].isoformat(), "ticket": b["ticket"], "route": f"{b['origin']}-{b['dest']}-{b['origin']}",
                             "dates": f"{b['dep']} to {b['ret']}", "amount_usd": b["fare"], "cabin": b["cabin"],
                             "merchant": R.AIRLINES.get(b["carrier"], ("",))[0].title(), "channel": b["source"]}
        else:
            recs[b["id"]] = {"id": b["id"], "source": "booking", "type": "HOTEL", "pnr": b["pnr"],
                             "date": b["bdate"].isoformat(), "property": b["prop_name"], "chain": b["chain"],
                             "city": b["city"], "dates": f"{b['cin']} to {b['cout']}", "rate_code": b["rate_code"],
                             "negotiated": b["neg_flag"], "nightly": b["nightly"], "currency": b["cur"],
                             "merchant": b["prop_name"]}
    for i in invs:
        recs[i["id"]] = {"id": i["id"], "source": "invoice", "invoice": i["inv_no"], "date": i["date"].isoformat(),
                         "service": i["service"], "description": i["desc"], "amount_local": i["amount"],
                         "currency": i["cur"], "city": i["city"], "merchant": R.REGIONAL_AGENCY,
                         "name_match": i["name_method"]}
    return recs


def run(run_name="default", version=1, offline=False, sink=None, workers=8, shards=32, llm_cls=LLM):
    ev = Events(sink)
    T0 = time.time()
    d = data_dir(run_name)
    raw = d / "raw"
    ev(stage="run", status="start", msg=f"{CLIENT['name']} (synthetic) · pipeline v{version}",
       stages=[{"key": k, "label": l} for k, l in STAGES], workers=workers)

    # 1. privacy gate
    ev(stage="privacy", status="running", msg="hashing employee and card IDs; dropping names; scrubbing free text")
    gate = Gate(d)
    cards, exps, bks, invs, hotel_program, name_methods = ingest(raw, gate, version)
    ev(stage="privacy", status="done", done=1, total=1,
       msg=f"{len(cards):,} card lines · {len(exps):,} expense entries · {len(bks):,} program bookings · {len(invs):,} agency invoice lines")

    llm = llm_cls(gate, offline=offline)

    # 2. normalize merchants
    norm_stats = normalize(cards, llm, ev)

    # 3. per traveler: link, rebuild, detect (parallel)
    ctx = Ctx(hotel_program, read_csv(raw / "program_bookings.csv"), version)
    travelers = {p["emp"]: {"emp": p["emp"], "profile": p, "cards": [], "expenses": [], "bookings": [], "invoices": []}
                 for p in gate.directory}
    for c in cards:
        travelers[c["emp"]]["cards"].append(c)
    for e in exps:
        travelers[e["emp"]]["expenses"].append(e)
    for b in bks:
        travelers[b["emp"]]["bookings"].append(b)
    unresolved_inv = 0
    for i in invs:
        if i["emp"] in travelers:
            travelers[i["emp"]]["invoices"].append(i)
        else:
            unresolved_inv += 1
    tlist = list(travelers.values())
    shard_list = [tlist[i::shards] for i in range(shards)]
    ev(stage="link", status="running", done=0, total=len(tlist),
       msg=f"{len(tlist):,} travelers in {shards} shards on {workers} workers")
    results = {}
    done = 0
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(process_shard, (s, ctx)): i for i, s in enumerate(shard_list)}
        for f in as_completed(futs):
            i = futs[f]
            results[i] = f.result()
            done += results[i]["n"]
            ev(stage="link", status="running", done=done, total=len(tlist), worker=i % workers,
               msg=f"shard {i + 1}: {len(results[i]['leaks'])} leaks")
    merged = {"leaks": [], "spend": [], "trips": [], "links": [], "asks": []}
    for i in sorted(results):
        for k in merged:
            merged[k] += results[i][k]
    ev(stage="link", status="done", done=len(tlist), total=len(tlist),
       msg=f"{len(merged['links']):,} links · {len(merged['trips']):,} trips rebuilt · {len(merged['leaks']):,} candidate leaks")

    # 4. resolve ambiguous hotel links: model picks from candidates, then re-run those travelers
    asks = merged["asks"]
    recs = record_index(cards, exps, bks, invs)
    ev(stage="resolve", status="running", done=0, total=len(asks), msg=f"{len(asks)} unclear matches")
    answers = resolve_asks(asks, recs, llm)
    if answers:
        redo = defaultdict(dict)
        for a, pick in zip(asks, answers):
            if pick is not False:
                redo[a["emp"]][a["card"]] = pick
        if redo:
            # fresh copies of those travelers' records
            fresh = {}
            for emp, ov in redo.items():
                t = travelers[emp]
                for c in t["cards"]:
                    for k in ("exp", "booking", "hotel_booking", "hotel_kind", "invoice", "refunded"):
                        c.pop(k, None)
                for x in t["bookings"] + t["expenses"] + t["invoices"]:
                    for k in ("card", "_linked"):
                        x.pop(k, None)
                t["overrides"] = ov
                fresh[emp] = t
            redo_out = process_shard((list(fresh.values()), ctx))
            emps = set(fresh)
            for k in ("leaks", "spend", "trips"):
                merged[k] = [x for x in merged[k] if x["emp"] not in emps] + redo_out[k]
            merged["links"] += redo_out["links"]
    ev(stage="resolve", status="done", done=len(asks), total=len(asks),
       msg=f"{sum(1 for a in answers if a not in (False,))} picked by model" if answers else "none")

    leaks = merged["leaks"]
    # 5. root causes
    cause_stats = reason.assign_root_causes(leaks, llm, ev)
    # 6. size
    ev(stage="size", status="running", msg="paid vs in-program price, floored at zero, low / base / high")
    reason.size(leaks, ctx)
    clusters = reason.build_clusters(leaks)
    ev(stage="size", status="done", done=1, total=1, msg=f"{len(clusters)} leak clusters")
    # 7. explain
    reason.explain(clusters, leaks, recs, llm, ev)

    result = assemble(run_name, version, leaks, merged, clusters, recs, llm, norm_stats, cause_stats,
                      name_methods, len(cards), len(exps), len(bks), len(invs), len(tlist), time.time() - T0)
    # 8. evals
    ev(stage="evals", status="running", msg="scoring against planted ground truth")
    result["evals"] = E.evaluate(d / "truth", leaks, merged["links"], cards, llm, gate)
    ev(stage="evals", status="done", done=1, total=1,
       msg=f"precision {result['evals']['detection']['precision']:.1%} · recall {result['evals']['detection']['recall']:.1%}")
    result["meta"]["runtime_s"] = round(time.time() - T0, 1)
    result["meta"]["llm"] = llm.stats()
    result["meta"]["model_use"] = {
        "merchant_descriptors": norm_stats.get("unique_misses", 0), "merchant_lines_by_model": norm_stats.get("by_llm", 0),
        "hotel_matches": len(asks), "hotel_picked_by_model": sum(1 for a in (answers or []) if a not in (False,)),
        "root_cause_by_model": cause_stats.get("model", 0),
        "clusters": len(clusters), "clusters_written_by_model": sum(1 for c in clusters if c.get("text_by") == "model")}
    ev(stage="run", status="done", msg=f"done in {result['meta']['runtime_s']}s", headline=result["headline"])
    result["events"] = ev.items
    result["_llm"] = llm
    out = d / "out"
    out.mkdir(exist_ok=True)
    (out / f"result_v{version}.json").write_text(json.dumps({k: v for k, v in result.items() if k != "_llm"}, default=str))
    return result


RESOLVE_SYSTEM = (
    "You match a corporate card hotel charge to the program hotel booking it belongs to. You get the card "
    "line and up to 4 candidate bookings for the same traveler. Pick the candidate the charge belongs to, or "
    "-1 if none. A charge can be the full stay (room nights plus tax) or an incidental (parking, food) during "
    "the stay. Consider city, dates, chain, and whether the amount fits nights x nightly rate x tax."
)
RESOLVE_SCHEMA = {
    "type": "object",
    "properties": {"choice": {"type": "integer"}, "reason": {"type": "string"}},
    "required": ["choice", "reason"], "additionalProperties": False,
}


def resolve_asks(asks, recs, llm):
    if not asks:
        return []

    def work(a):
        card = {k: v for k, v in recs[a["card"]].items() if k in ("date", "merchant", "mcc", "chain", "city",
                                                                    "amount_local", "currency", "dates", "nights")}
        card["merchant"] = reason.mask_digits(card.get("merchant"))
        cands = []
        for i, (bid, kind, score) in enumerate(a["cands"]):
            b = recs[bid]
            cands.append({"choice": i, "property": b.get("property"), "chain": b.get("chain"), "city": b.get("city"),
                          "dates": b.get("dates"), "nightly": b.get("nightly"), "currency": b.get("currency"),
                          "rule_score": score})
        out = llm.json(LCFG["small_model"], RESOLVE_SYSTEM,
                       json.dumps({"card_line": card, "candidates": cands}), RESOLVE_SCHEMA)
        if not out:
            return False      # keep the rule's pick
        ch = out["choice"]
        if ch == -1:
            return None
        if 0 <= ch < len(a["cands"]):
            return a["cands"][ch][0]
        return False

    with ThreadPoolExecutor(max_workers=LCFG["workers"]) as ex:
        return list(ex.map(work, asks))


def assemble(run_name, version, leaks, merged, clusters, recs, llm, norm_stats, cause_stats, name_methods,
             n_cards, n_exps, n_bks, n_invs, n_travelers, elapsed):
    spend = merged["spend"]
    total = sum(s["usd"] for s in spend)
    outside = sum(s["usd"] for s in spend if s["status"] == "leak")
    out_leaks = [u for u in leaks if not u["in_program"]]
    rec_spend = sum(u["recoverable_spend"] for u in leaks)
    sav = {b: round(sum(u["savings"][b] for u in leaks), 2) for b in ("low", "base", "high")}

    def breakdown(field):
        agg = defaultdict(lambda: {"total": 0.0, "leaked": 0.0})
        for s in spend:
            k = s[field] or "unknown"
            agg[k]["total"] += s["usd"]
            if s["status"] == "leak":
                agg[k]["leaked"] += s["usd"]
        rows = [{"key": k, "total": round(v["total"], 2), "leaked": round(v["leaked"], 2),
                 "share": round(v["leaked"] / v["total"], 4) if v["total"] else 0} for k, v in agg.items()]
        return sorted(rows, key=lambda r: -r["leaked"])

    def leak_breakdown(field):
        agg = defaultdict(lambda: {"n": 0, "leaked": 0.0, "recoverable": 0.0, "low": 0.0, "base": 0.0, "high": 0.0})
        for u in leaks:
            a = agg[u[field] or "unknown"]
            a["n"] += 1
            a["leaked"] += u["leaked"]
            a["recoverable"] += u["recoverable_spend"]
            for b in ("low", "base", "high"):
                a[b] += u["savings"][b]
        return sorted([{"key": k, **{kk: round(vv, 2) for kk, vv in v.items()}} for k, v in agg.items()],
                      key=lambda r: -r["base"])

    # program adoption by booking count (air tickets + hotel stays)
    bookings_in = sum(1 for s in spend if s["status"] == "program" and s["category"] in ("air", "hotel") and s["usd"] > 150)
    bookings_out = sum(1 for u in out_leaks)
    cited = {r for c in clusters for r in c.get("citations", [])}
    need = set()
    for u in leaks:
        need.update(u["records"])
    need |= cited
    trip_index = {t["id"]: t for t in merged["trips"]}
    for tid in {u["trip"] for u in leaks}:
        t = trip_index.get(tid)
        if t:
            for x in t["legs"] + t["stays"]:
                need.update(x["records"])
            need.update(t["misc"])
    vendor_bd = breakdown("vendor")[:15]
    return {
        "meta": {
            "client": CLIENT, "synthetic": True, "run": run_name, "version": version,
            "period": [SIM["start"], SIM["end"]], "travelers": n_travelers,
            "counts": {"card_lines": n_cards, "expense_entries": n_exps, "program_bookings": n_bks,
                       "agency_invoice_lines": n_invs, "trips": len(merged["trips"]), "links": len(merged["links"]),
                       "leaks": len(leaks), "clusters": len(clusters)},
            "normalize": norm_stats, "root_cause_methods": cause_stats, "invoice_name_resolution": name_methods,
            "assumptions": {"realization": REALIZATION, "counterfactual_band": {"low": "+5%", "base": "0", "high": "-5%"},
                            "leak_mix": "planted: ~45% of hotel spend, ~12% of air spend (design assumption)"},
            "generated": date.today().isoformat(),
        },
        "headline": {
            "total_spend": round(total, 2), "outside_spend": round(outside, 2),
            "outside_share": round(outside / total, 4) if total else 0,
            "recoverable_spend": round(rec_spend, 2), "savings": sav,
            "adoption_by_booking": round(bookings_in / (bookings_in + bookings_out), 4) if bookings_in else 0,
            "leaked_bookings": len(out_leaks), "rate_leaks": sum(1 for u in leaks if u["in_program"]),
        },
        "breakdowns": {"category": breakdown("category"), "region": breakdown("region"), "lob": breakdown("lob"),
                       "vendor": vendor_bd, "leak_type": leak_breakdown("type"), "root_cause": leak_breakdown("root_cause")},
        "clusters": clusters,
        "leaks": leaks,
        "spend": spend,
        "records": {k: recs[k] for k in need if k in recs},
        "labels": {"leak_types": LEAK_TYPES, "root_causes": ROOT_CAUSES},
        "_trip_index": trip_index,
    }


def export(result_v1, result_v0=None, site_dir=None):
    """Write the static site's data files."""
    site = site_dir or (ROOT / "site" / "data")
    site.mkdir(parents=True, exist_ok=True)
    r = result_v1
    trip_ids = {u["trip"] for u in r["leaks"]}
    trips = {k: v for k, v in r["_trip_index"].items() if k in trip_ids}
    leaks = [{k: v for k, v in u.items() if k not in ("emp",)} | {"emp": u["emp"][4:10]} for u in r["leaks"]]
    spend_cols = ["id", "source", "usd", "category", "status", "trip", "vendor", "leak", "region", "lob", "rate_leak", "city"]
    spend = {"cols": spend_cols, "rows": [[s[c] for c in spend_cols] for s in r["spend"]]}
    run = {k: r[k] for k in ("meta", "headline", "breakdowns", "clusters", "labels")}
    run["evals"] = {"v1": r["evals"], "v0": result_v0["evals"] if result_v0 else None}
    run["meta"]["version_notes"] = VERSION_NOTES
    ws = []
    for row in r["evals"]["per_type"]:
        if row["recall"] < 0.97:
            ws.append(f"{LEAK_TYPES[row['type']]}: {row['recall']:.1%} found. Misses are {WEAK_SPOT_REASONS[row['type']]}.")
    rc = r["evals"]["root_cause"]
    if rc["confusions"]:
        top = rc["confusions"][0]
        ws.append(f"Root cause: {rc['accuracy']:.1%} right. The most common miss is \"{ROOT_CAUSES.get(top['truth'], top['truth'])}\" "
                  f"read as \"{ROOT_CAUSES.get(top['pred'], top['pred'])}\" ({top['n']:,} bookings), where neither the records nor the comment say why.")
    s1 = r["evals"]["summary"]
    ws.append(f"{s1['decoys_flagged']} of {s1['decoys_total']:,} non-booking charges (fees, incidentals, refunds) wrongly flagged.")
    run["meta"]["weak_spots"] = ws
    run["leak_count"] = len(leaks)
    (site / "run.json").write_text(json.dumps(run, default=str))
    (site / "spend.json").write_text(json.dumps(spend, default=str, separators=(",", ":")))
    split_site_data(json.loads(json.dumps(leaks, default=str)), json.loads(json.dumps(r["records"], default=str)),
                    json.loads(json.dumps(trips, default=str)), run["meta"]["period"], site)
    (site / "events.json").write_text(json.dumps(r["events"], default=str))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="default")
    ap.add_argument("--version", type=int, default=1)
    ap.add_argument("--offline", action="store_true", help="never call the model (cache + fallbacks only)")
    ap.add_argument("--export", action="store_true", help="run v0 and v1 and write site/data")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    sink = None if a.quiet else (lambda e: print(f"[{e['t']:6.1f}s] {e['stage']:<10} {e.get('status',''):<8} "
                                                 f"{str(e.get('done','')):>6}/{str(e.get('total','')):<6} {e.get('msg','')}"))
    if a.export:
        r0 = run(a.run, 0, a.offline, sink=None)
        r1 = run(a.run, 1, a.offline, sink=sink)
        export(r1, r0)
        print(json.dumps({"v0": r0["evals"]["summary"], "v1": r1["evals"]["summary"]}, indent=1))
    else:
        r = run(a.run, a.version, a.offline, sink=sink)
        print(json.dumps(r["headline"], indent=1))
        print(json.dumps(r["evals"]["summary"], indent=1))


if __name__ == "__main__":
    main()
