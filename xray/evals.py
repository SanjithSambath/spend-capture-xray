"""Evals against the planted ground truth (one table), plus the misses to hill-climb on."""
from __future__ import annotations

import csv
from collections import Counter, defaultdict

from .config import REALIZATION

KIND_FOR_ROLE = {
    "air": {"airline"}, "bag_seat_fee": {"airline"}, "personal_air": {"airline"}, "personal_refund": {"airline"},
    "hotel": {"hotel", "ota"}, "hotel_incidental": {"hotel"}, "tmc_fee": {"program_tmc"},
    "agency_charge": {"travel_agency"}, "conference_fee": {"conference"},
}


def _read(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def evaluate(truth_dir, leaks, links, cards, llm, gate):
    rt = _read(truth_dir / "record_truth.csv")
    gt = {t["trip_id"]: t for t in _read(truth_dir / "ground_truth.csv")}
    rec = {r["record_id"]: r for r in rt}
    truth_leaks = {r["record_id"]: r for r in rt if r["is_leak"] == "1"}
    decoys = {r["record_id"]: r for r in rt if r["is_decoy"] == "1"}
    pred = {u["id"]: u for u in leaks}

    tp = [i for i in pred if i in truth_leaks]
    fp = [i for i in pred if i not in truth_leaks]
    fn = [i for i in truth_leaks if i not in pred]
    p, r, f1 = prf(len(tp), len(fp), len(fn))
    decoys_flagged = [i for i in fp if i in decoys]

    type_ok = sum(1 for i in tp if pred[i]["type"] == truth_leaks[i]["leak_type"])
    cause_rows = [(pred[i], gt[rec[i]["trip_id"]]["root_cause"]) for i in tp]
    cause_ok = sum(1 for u, c in cause_rows if u.get("root_cause") == c)
    cause_by_method = defaultdict(lambda: [0, 0])
    for u, c in cause_rows:
        m = cause_by_method[u.get("cause_method", "?")]
        m[0] += u.get("root_cause") == c
        m[1] += 1

    # per leak type
    per_type = []
    for lt in ["L1", "L2", "L3", "L4", "L5", "L9"]:
        t_ids = {i for i, x in truth_leaks.items() if x["leak_type"] == lt}
        p_ids = {i for i, u in pred.items() if u["type"] == lt}
        tpp = len(t_ids & p_ids)
        pp, rr, ff = prf(tpp, len(p_ids - t_ids), len(t_ids - p_ids))
        per_type.append({"type": lt, "truth": len(t_ids), "flagged": len(p_ids), "precision": round(pp, 4),
                         "recall": round(rr, 4), "f1": round(ff, 4)})

    # dollars
    true_leaked = sum(float(t["leaked_amount"]) for t in gt.values() if t["leak_type"] not in ("", "L9"))
    true_recov = sum(float(t["leaked_amount"]) for t in gt.values()
                     if t["leak_type"] not in ("", "L9") and t["recoverable"] == "1")
    est_leaked = sum(u["leaked"] for u in leaks)
    est_recov = sum(u["recoverable_spend"] for u in leaks)
    # price gap (paid minus in-program price) on correctly flagged, truly recoverable leaks
    true_gap = est_gap = 0.0
    for i in tp:
        t = gt[rec[i]["trip_id"]]
        if t["recoverable"] != "1":
            continue
        nonleak = float(t["true_amount"]) - float(t["leaked_amount"])
        if t["leak_type"] == "L9":
            tg = float(t["true_amount"]) - float(t["counterfactual_cost"])
        else:
            tg = float(t["leaked_amount"]) - (float(t["counterfactual_cost"]) - nonleak)
        true_gap += max(0.0, tg)
        u = pred[i]
        est_gap += max(0.0, u["paid"] - u["cf"]) if (u["cf"] is not None and u["recoverable"]) else 0.0
    est_sav = {b: sum(u["savings"][b] for u in leaks) for b in ("low", "base", "high")}

    # linking: card <-> program booking pairs
    truth_pairs = set()
    by_trip = defaultdict(list)
    for x in rt:
        by_trip[x["trip_id"]].append(x)
    for tid, xs in by_trip.items():
        bk = {x["role"]: x["record_id"] for x in xs if x["source"] == "booking"}
        for x in xs:
            if x["source"] == "card" and x["role"] in ("air", "hotel") and x["is_leak"] == "0" and x["role"] in bk:
                truth_pairs.add((x["record_id"], bk[x["role"]]))
    pred_pairs = {(a, b) for a, b, m, c in links
                  if m in ("ticket_number", "traveler+date+amount", "hotel:stay", "model_select:stay")}
    lp, lr, lf = prf(len(pred_pairs & truth_pairs), len(pred_pairs - truth_pairs), len(truth_pairs - pred_pairs))

    # normalization: category right, and supplier actually named (not "Unknown ...")
    n_ok = n_tot = n_named = n_travel = 0
    for c in cards:
        x = rec.get(c["id"])
        if x and x["role"] in KIND_FOR_ROLE:
            n_tot += 1
            n_ok += c["norm"]["kind"] in KIND_FOR_ROLE[x["role"]]
        if c["norm"]["kind"] in ("airline", "hotel", "ota", "travel_agency"):
            n_travel += 1
            n_named += not c["norm"]["canonical"].startswith("Unknown")

    # privacy: rescan every prompt that was built
    pii_hits = 0
    for prompt in llm.prompt_log:
        try:
            gate.assert_no_pii(prompt)
        except Exception:
            pii_hits += 1

    # misses, for the hill-climb
    fn_by = Counter(f"{truth_leaks[i]['leak_type']}" for i in fn)
    fp_by = Counter((decoys[i]["decoy_type"] if i in decoys else f"{rec[i]['role']}" if i in rec else "unknown") +
                    f" -> flagged {pred[i]['type']}" for i in fp)
    fn_samples = [{"id": i, "type": truth_leaks[i]["leak_type"], "trip": truth_leaks[i]["trip_id"]} for i in fn[:25]]
    fp_samples = [{"id": i, "flagged": pred[i]["type"], "truth_role": rec.get(i, {}).get("role"),
                   "decoy": rec.get(i, {}).get("decoy_type"), "trip": rec.get(i, {}).get("trip_id")} for i in fp[:25]]
    cause_conf = Counter((c, u.get("root_cause")) for u, c in cause_rows if u.get("root_cause") != c)

    summary = {
        "precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4),
        "decoys_flagged": len(decoys_flagged), "decoys_total": len(decoys),
        "leak_type_accuracy": round(type_ok / len(tp), 4) if tp else 0,
        "root_cause_accuracy": round(cause_ok / len(tp), 4) if tp else 0,
        "leaked_spend_error": round((est_leaked - true_leaked) / true_leaked, 4) if true_leaked else 0,
        "recoverable_spend_error": round((est_recov - true_recov) / true_recov, 4) if true_recov else 0,
        "savings_gap_error": round(est_gap / true_gap - 1, 4) if true_gap else 0,
        "link_precision": round(lp, 4), "link_recall": round(lr, 4),
        "merchant_accuracy": round(n_ok / n_tot, 4) if n_tot else 0,
        "supplier_named": round(n_named / n_travel, 4) if n_travel else 0,
        "pii_in_prompts": pii_hits, "prompts_checked": len(llm.prompt_log),
    }
    return {
        "summary": summary,
        "detection": {"precision": p, "recall": r, "f1": f1, "tp": len(tp), "fp": len(fp), "fn": len(fn),
                      "decoys_flagged_by_type": dict(Counter(decoys[i]["decoy_type"] for i in decoys_flagged)),
                      "decoys_total_by_type": dict(Counter(x["decoy_type"] for x in decoys.values()))},
        "per_type": per_type,
        "dollars": {"true_leaked": round(true_leaked, 2), "est_leaked": round(est_leaked, 2),
                    "true_recoverable": round(true_recov, 2), "est_recoverable": round(est_recov, 2),
                    "est_savings": {k: round(v, 2) for k, v in est_sav.items()},
                    "true_price_gap": round(true_gap, 2), "est_price_gap": round(est_gap, 2)},
        "root_cause": {"accuracy": summary["root_cause_accuracy"],
                       "by_method": {k: {"correct": v[0], "n": v[1], "accuracy": round(v[0] / v[1], 4) if v[1] else 0}
                                     for k, v in cause_by_method.items()},
                       "confusions": [{"truth": a, "pred": b, "n": n} for (a, b), n in cause_conf.most_common(10)]},
        "linking": {"precision": lp, "recall": lr, "truth_pairs": len(truth_pairs), "pred_pairs": len(pred_pairs)},
        "misses": {"false_negatives_by_type": dict(fn_by), "false_positives_by_kind": dict(fp_by.most_common(15)),
                   "fn_samples": fn_samples, "fp_samples": fp_samples},
    }
