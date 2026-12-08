"""Root causes, recoverability, savings ranges, clusters and explanations.

Code decides every dollar and every rule-settled root cause. The small model only
judges root cause where the signals disagree or are missing (reading the scrubbed
expense comment). The explain model writes the narrative and the fix for the top
clusters, citing record IDs; it never produces a number that is shown as a figure.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import refdata as R
from .config import LLM as CFG, REALIZATION, COUNTERFACTUAL_BAND, ROOT_CAUSES, LEAK_TYPES

ALLOWED = {
    "L1": ["loyalty", "last_minute", "price"],
    "L2": ["loyalty", "content_gap", "price"],
    "L3": ["price", "content_gap", "loyalty"],
    "L4": ["attachment_gap", "loyalty", "content_gap", "price"],
    "L5": ["regional_agency"],
    "L9": ["rate_not_loaded"],
}
DEFAULT = {"L1": "loyalty", "L2": "loyalty", "L3": "price", "L4": "attachment_gap"}

KEYWORDS = [
    ("loyalty", ("status", "points", "member", "platinum", "elite")),
    ("last_minute", ("last minute", "same day", "next morning")),
    ("price", ("cheaper", "better rate", "price higher")),
    ("content_gap", ("no hotels", "nothing available", "no options")),
    ("attachment_gap", ("forgot", "separately", "after flight")),
]


def rule_votes(u):
    t, s = u["type"], u["signals"]
    if t == "L5":
        return ["regional_agency"]
    if t == "L9":
        return ["rate_not_loaded"]
    votes = []
    if t == "L1":
        if s.get("lead_days") is not None and s["lead_days"] <= 2:
            votes.append("last_minute")
        if s.get("paid_vs_program") and s["paid_vs_program"] < 0.97:
            votes.append("price")
        if s.get("traveler_tickets", 0) >= 3 and s.get("traveler_carrier_share", 0) >= 0.6:
            votes.append("loyalty")
        return votes
    if s.get("market_has_program_hotels") is False:   # None = market unknown: no content_gap claim
        return ["content_gap"]
    if s.get("paid_vs_program") and s["paid_vs_program"] < 0.97:
        votes.append("price")
    if s.get("traveler_stays", 0) >= 3 and s.get("traveler_chain_share", 0) >= 0.6:
        votes.append("loyalty")
    return votes


def keyword_cause(u):
    c = (u.get("comment") or "").lower()
    for cause, words in KEYWORDS:
        if cause in ALLOWED.get(u["type"], []) and any(w in c for w in words):
            return cause
    return None


CAUSE_SYSTEM = (
    "You classify why a corporate travel booking was made outside the managed travel program. "
    "You get the leak type, signals computed by code, and the traveler's expense comment (names removed). "
    "Pick exactly one root cause from the allowed list for that item. Definitions: "
    + "; ".join(f"{k} = {v}" for k, v in ROOT_CAUSES.items())
    + ". Weigh an explicit reason in the comment above weak signals. If nothing points anywhere, use the "
    "most common cause for that leak type (L1 loyalty, L2 loyalty, L3 price, L4 attachment_gap) and low confidence."
)
CAUSE_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "integer"},
                       "root_cause": {"type": "string", "enum": list(ROOT_CAUSES)},
                       "confidence": {"type": "number"}},
        "required": ["id", "root_cause", "confidence"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}


def assign_root_causes(leaks, llm, emit=lambda **k: None, batch=25):
    ask = []
    for u in leaks:
        v = rule_votes(u)
        if len(v) == 1 and not (u["type"] == "L4" and u.get("comment") and keyword_cause(u) not in (None, v[0])):
            u["root_cause"], u["cause_method"], u["cause_conf"] = v[0], "rule", 0.9
        elif u["type"] == "L4" and not v and not u.get("comment"):
            u["root_cause"], u["cause_method"], u["cause_conf"] = "attachment_gap", "rule", 0.7
        else:
            ask.append(u)
    emit(stage="root_cause", status="running", done=0, total=len(ask),
         msg=f"{len(leaks) - len(ask):,} settled by rules; {len(ask):,} need judgment")
    chunks = [ask[i:i + batch] for i in range(0, len(ask), batch)]

    def work(chunk):
        lines = []
        for i, u in enumerate(chunk):
            sig = {k: v for k, v in u["signals"].items() if k not in ("property",)}
            lines.append(json.dumps({"id": i, "leak_type": f"{u['type']} {LEAK_TYPES[u['type']]}",
                                     "allowed": ALLOWED[u["type"]], "signals": sig,
                                     "comment": u.get("comment") or ""}))
        out = llm.json(CFG["small_model"], CAUSE_SYSTEM, "Classify:\n" + "\n".join(lines), CAUSE_SCHEMA)
        got = {}
        if out:
            for it in out.get("items", []):
                if 0 <= it["id"] < len(chunk) and it["root_cause"] in ALLOWED[chunk[it["id"]]["type"]]:
                    got[it["id"]] = (it["root_cause"], float(it["confidence"]))
        return chunk, got

    done = 0
    with ThreadPoolExecutor(max_workers=CFG["workers"]) as ex:
        for wi, (chunk, got) in enumerate(ex.map(work, chunks)):
            for i, u in enumerate(chunk):
                if i in got:
                    u["root_cause"], u["cause_conf"] = got[i]
                    u["cause_method"] = "model"
                else:
                    kc = keyword_cause(u)
                    votes = rule_votes(u)
                    u["root_cause"] = kc or (votes[0] if votes else DEFAULT.get(u["type"], "price"))
                    u["cause_method"], u["cause_conf"] = "fallback", 0.5
            done += len(chunk)
            emit(stage="root_cause", status="running", done=done, total=len(ask), worker=wi % CFG["workers"])
    by = defaultdict(int)
    for u in leaks:
        by[u["cause_method"]] += 1
    emit(stage="root_cause", status="done", done=len(ask), total=len(ask),
         msg=" · ".join(f"{k} {v:,}" for k, v in sorted(by.items())))
    return dict(by)


def size(leaks, ctx):
    """Recoverability and savings range, all in code."""
    for u in leaks:
        cause = u["root_cause"]
        rec = True
        if cause == "content_gap" or u["cf"] is None:
            rec = False
        elif not u["in_program"] and u["paid"] <= u["cf"]:
            rec = False   # it cost less outside: moving it in would cost more
        elif cause == "loyalty" and u["category"] == "hotel" and not u["in_program"]:
            rec = ctx.chain_preferred(u["city"], u["chain"]) if u["chain"] else False
        u["recoverable"] = rec
        sv = {}
        for band in ("low", "base", "high"):
            if not rec or u["cf"] is None:
                sv[band] = 0.0
            else:
                sv[band] = round(max(0.0, u["paid"] - u["cf"] * COUNTERFACTUAL_BAND[band]) * REALIZATION[band], 2)
        u["savings"] = sv
        u["leaked"] = 0.0 if u["in_program"] else u["paid"]
        u["recoverable_spend"] = u["leaked"] if rec else 0.0


def cluster_key(u):
    """One cluster per fix: root cause, split by air vs hotel where the fix differs.
    Cities, vendors and teams are listed inside the cluster, not split into new ones."""
    c = u["root_cause"]
    if c in ("loyalty", "price"):
        return (c, "air" if u["category"] == "air" else "hotel")
    return (c, "all")


def build_clusters(leaks):
    groups = defaultdict(list)
    for u in leaks:
        groups[cluster_key(u)].append(u)
    out = []
    for i, (k, us) in enumerate(groups.items()):
        types = sorted({u["type"] for u in us})
        cl = {
            "key": list(k), "types": types, "root_cause": k[0], "scope": k[1], "n": len(us),
            "leaked": round(sum(u["leaked"] for u in us), 2),
            "recoverable_spend": round(sum(u["recoverable_spend"] for u in us), 2),
            "paid": round(sum(u["paid"] for u in us), 2),
            "savings": {b: round(sum(u["savings"][b] for u in us), 2) for b in ("low", "base", "high")},
            "members": [u["id"] for u in sorted(us, key=lambda u: -u["savings"]["base"])],
            "cities": top_counts(u["city"] for u in us),
            "vendors": top_counts(u["vendor"] for u in us),
            "lobs": top_counts(u["lob"] for u in us),
            "regions": top_counts(u["region"] for u in us),
        }
        out.append(cl)
    out.sort(key=lambda c: (-c["savings"]["base"], -c["leaked"]))
    for i, c in enumerate(out):
        c["id"] = f"C{i + 1:02d}"
        c["title"] = default_title(c)
    return out


def top_counts(it, n=5):
    d = defaultdict(int)
    for x in it:
        if x:
            d[x] += 1
    return sorted(d.items(), key=lambda kv: -kv[1])[:n]


def _names(pairs, n=3):
    names = [k for k, _ in pairs[:n]]
    return ", ".join(names[:-1]) + (" and " if len(names) > 1 else "") + names[-1] if names else ""


def default_title(c):
    rc, scope = c["root_cause"], c["scope"]
    return {
        "rate_not_loaded": "Program hotels booked without the negotiated rate",
        "regional_agency": "Japan books through a local agency",
        "content_gap": f"No program hotels in {_names(c['cities'], 4)}",
        "loyalty": "Frequent flyers booking their airline direct" if scope == "air"
                   else "Hotel loyalty members booking the brand direct",
        "price": "Cheaper fares found outside the program" if scope == "air"
                 else "Cheaper hotel rates found outside the program",
        "last_minute": "Last-minute tickets bought direct",
        "attachment_gap": "Program flights without a program hotel",
    }.get(rc, rc)


EXPLAIN_SYSTEM = (
    "You are a travel-program analyst writing for a corporate travel manager. You get one cluster of "
    "bookings made outside the managed program, with totals and sample evidence records computed by code. "
    "Write: a short title (max 9 words); a one-sentence root cause; a 2-3 sentence explanation grounded in "
    "the evidence; one concrete fix a human can approve; who owns the fix; and the record IDs you relied on "
    "(only IDs that appear in the evidence). Do not invent numbers: when you mention money, use only the "
    "figures given, written exactly as given. Plain, calm language. No marketing words."
)
EXPLAIN_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "root_cause": {"type": "string"},
        "explanation": {"type": "string"},
        "fix": {"type": "string"},
        "fix_owner": {"type": "string"},
        "citations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "root_cause", "explanation", "fix", "fix_owner", "citations"],
    "additionalProperties": False,
}


def mask_digits(s):
    return re.sub(r"\d", "#", s or "")


def evidence_for(cl, by_id, records):
    samples = []
    for lid in cl["members"][:3]:
        u = by_id[lid]
        recs = []
        for rid in u["records"][:6]:
            r = records.get(rid)
            if r:
                recs.append({k: (mask_digits(v) if k in ("merchant", "ticket") else v) for k, v in r.items()
                             if k in ("id", "source", "date", "merchant", "mcc", "chain", "city", "amount_usd",
                                      "type", "rate_code", "negotiated", "nightly", "currency", "route",
                                      "property", "comment", "service", "description", "ticket", "dates")})
        samples.append({"leak_id": u["id"], "leak_type": u["type"], "root_cause": u["root_cause"],
                        "paid_usd": f"{u['paid']:,.0f}", "in_program_price_usd": f"{u['cf']:,.0f}" if u["cf"] else "n/a",
                        "basis": u["cf_basis"], "signals": u["signals"], "records": recs})
    return {
        "cluster": {"leak_types": [f"{t} {LEAK_TYPES[t]}" for t in cl["types"]],
                    "root_cause": ROOT_CAUSES[cl["root_cause"]], "scope": cl["scope"],
                    "bookings": cl["n"], "leaked_spend_usd": f"{cl['leaked']:,.0f}",
                    "savings_range_usd": f"{cl['savings']['low']:,.0f} to {cl['savings']['high']:,.0f}",
                    "top_cities": cl["cities"], "top_vendors": cl["vendors"], "top_lines_of_business": cl["lobs"]},
        "samples": samples,
    }


def fix_for(cl):
    """Template fix (used when no model text): one fix per cluster, naming where it applies."""
    rc, scope = cl["root_cause"], cl["scope"]
    cities, vendors = _names(cl["cities"], 4), _names(cl["vendors"], 3)
    t = {
        ("rate_not_loaded", "all"): (f"Audit rate loading at the program hotels where the negotiated rate did not "
                                     f"apply (most in {cities}) and correct the rate codes in the booking tool.",
                                     "Hotel sourcing"),
        ("regional_agency", "all"): ("Consolidate Japan onto the global program: route the local agency's bookings "
                                     "through the program or onboard it as a partner.", "Program manager"),
        ("content_gap", "all"): (f"Source two or three program hotels each in {cities}, or add bookable hotel "
                                 f"content for those cities in the booking tool.", "Hotel sourcing"),
        ("loyalty", "air"): (f"Tell frequent flyers that program tickets earn the same miles and status, and check "
                             f"the booking tool shows the direct-channel fares of {vendors}.", "Program manager"),
        ("loyalty", "hotel"): (f"Load {vendors} member rates into the booking tool and tell travelers that program "
                               f"stays still earn points and elite nights.", "Hotel sourcing"),
        ("price", "air"): (f"Compare program fares with the public fares travelers found on {vendors} and turn on "
                           f"a fare-match check in the booking tool.", "Supplier management"),
        ("price", "hotel"): (f"Turn on rate assurance so the booking tool matches lower public rates from "
                             f"{vendors}.", "Supplier management"),
        ("last_minute", "all"): ("Speed up last-minute booking: mobile booking, a 24-hour agent line, and a fast "
                                 "approval path for trips inside 48 hours.", "Program manager"),
        ("attachment_gap", "all"): ("Offer a program hotel when a flight is booked and nudge travelers who have no "
                                    "hotel three days before departure.", "Booking tool owner"),
    }
    return t.get((rc, scope), ("Review these bookings.", "Program manager"))


def explain(clusters, leaks, records, llm, emit=lambda **k: None, top=20):
    by_id = {u["id"]: u for u in leaks}
    todo = clusters[:top]
    emit(stage="explain", status="running", done=0, total=len(todo), msg=f"writing root causes and fixes for top {len(todo)} clusters")

    def work(cl):
        ev = evidence_for(cl, by_id, records)
        allowed_ids = {r["id"] for s in ev["samples"] for r in s["records"]} | {s["leak_id"] for s in ev["samples"]}
        out = llm.json(CFG["explain_model"], EXPLAIN_SYSTEM, json.dumps(ev, default=str), EXPLAIN_SCHEMA,
                       effort="medium", max_tokens=6000)
        return cl, out, allowed_ids, ev

    done = 0
    with ThreadPoolExecutor(max_workers=CFG["workers"]) as ex:
        for wi, (cl, out, allowed, ev) in enumerate(ex.map(work, todo)):
            fix_t, owner = fix_for(cl)
            if out:
                cites = [c for c in out["citations"] if c in allowed]
                cl.update({"title": out["title"], "cause_text": out["root_cause"], "explanation": out["explanation"],
                           "fix": out["fix"], "fix_owner": out["fix_owner"], "citations": cites,
                           "bad_citations": len(out["citations"]) - len(cites), "text_by": "model"})
            else:
                s0 = ev["samples"][0]
                cl.update({"cause_text": ROOT_CAUSES[cl["root_cause"]] + ".",
                           "explanation": f"{cl['n']:,} bookings share this cause. "
                                          f"Example {s0['leak_id']}: paid ${s0['paid_usd']} against ${s0['in_program_price_usd']} in the program ({s0['basis']}).",
                           "fix": fix_t, "fix_owner": owner,
                           "citations": [r["id"] for r in s0["records"]][:4], "bad_citations": 0,
                           "text_by": "template"})
            done += 1
            emit(stage="explain", status="running", done=done, total=len(todo), worker=wi % CFG["workers"],
                 msg=cl["title"])
    for cl in clusters[top:]:
        fix_t, owner = fix_for(cl)
        cl.update({"cause_text": ROOT_CAUSES[cl["root_cause"]] + ".", "explanation": "", "fix": fix_t,
                   "fix_owner": owner, "citations": [], "bad_citations": 0, "text_by": "template"})
    emit(stage="explain", status="done", done=len(todo), total=len(todo))
