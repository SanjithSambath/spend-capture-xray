"""Merchant normalization: rules first, cache, small model only on misses.

The model sees a digit-stripped merchant "shape", the card category code and the
merchant city. Never names, never account numbers.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from . import refdata as R
from .config import LLM as CFG

KINDS = ["airline", "hotel", "ota", "program_tmc", "travel_agency", "conference", "other"]

OTA_PATTERNS = [
    (re.compile(r"EXPEDIA|EXP\*"), "Expedia"),
    (re.compile(r"BKG\*|BOOKING\.C"), "Booking.com"),
    (re.compile(r"HOTELS\.?COM"), "Hotels.com"),
    (re.compile(r"AGODA"), "Agoda"),
]
CONF_WORDS = ("CVENT", "EVENTBRITE", "REGONLINE", "REGISTRATION")
MCC_TO_CARRIER = {v[2]: k for k, v in R.AIRLINES.items()}
MCC_TO_CHAIN = {v[2]: k for k, v in R.CHAINS.items() if v[2] != "7011"}
BRAND_KEYS = sorted(((v[0].upper().replace(" ", ""), k) for k, v in R.CHAINS.items()), key=lambda x: -len(x[0]))
AIRLINE_KEYS = [(v[0].split()[0], k) for k, v in R.AIRLINES.items()]  # UNITED, AMERICAN, DELTA, ...


def shape(se: str) -> str:
    s = re.sub(r"\d", "#", se.upper())
    s = re.sub(r"#+", "#", s)
    return re.sub(r"\s+", " ", s).strip()


def result(kind, canonical, chain="", carrier="", conf=1.0, method="rule"):
    return {"kind": kind, "canonical": canonical, "chain": chain, "carrier": carrier,
            "confidence": conf, "method": method}


def rule(se: str, mcc: str, chain: str, ticket: str) -> dict | None:
    up = se.upper()
    flat = up.replace(" ", "")
    if "GBT" in up:
        return result("program_tmc", R.PROGRAM_TMC)
    for pat, name in OTA_PATTERNS:
        if pat.search(up):
            return result("ota", name)
    if any(w in up for w in CONF_WORDS) or mcc in R.MCC_CONFERENCE:
        return result("conference", up.split("*")[-1].strip().title()[:30])
    if chain in R.CHAINS:
        return result("hotel", R.CHAINS[chain][0], chain=chain)
    if mcc in MCC_TO_CHAIN:
        c = MCC_TO_CHAIN[mcc]
        return result("hotel", R.CHAINS[c][0], chain=c)
    for key, c in BRAND_KEYS:
        if key in flat:
            return result("hotel", R.CHAINS[c][0], chain=c)
    if mcc in MCC_TO_CARRIER:
        c = MCC_TO_CARRIER[mcc]
        return result("airline", R.AIRLINES[c][0].title(), carrier=c)
    if ticket and ticket[:3] in R.TICKET_PREFIX_TO_CARRIER:
        c = R.TICKET_PREFIX_TO_CARRIER[ticket[:3]]
        return result("airline", R.AIRLINES[c][0].title(), carrier=c)
    for key, c in AIRLINE_KEYS:
        if up.startswith(key):
            return result("airline", R.AIRLINES[c][0].title(), carrier=c)
    return None


def fallback(mcc: str) -> dict:
    if mcc in R.MCC_HOTEL:
        return result("hotel", "Unknown hotel", conf=0.5, method="fallback")
    if mcc in R.MCC_AIR:
        return result("airline", "Unknown airline", conf=0.5, method="fallback")
    if mcc in R.MCC_TRAVEL_AGENCY:
        return result("travel_agency", "Unknown travel agency", conf=0.5, method="fallback")
    return result("other", "Other", conf=0.5, method="fallback")


SYSTEM = (
    "You normalize corporate card merchant descriptors for a travel-spend audit. "
    "For each item return the merchant kind, a canonical supplier name, and a hotel chain code "
    "or airline code when you can tell. Digits are masked as '#'. Kinds: airline (airline tickets or "
    "airline fees), hotel (a hotel property or hotel brand site), ota (online travel agency such as "
    "Expedia, Booking.com, Hotels.com, Agoda), program_tmc (the company's managed travel program agency "
    "and its fees), travel_agency (any other travel agency, e.g. a local or regional agency), "
    "conference (event registration), other. Hotel chain codes: "
    + ", ".join(f"{k}={v[0]}" for k, v in R.CHAINS.items())
    + ". Airline codes: " + ", ".join(f"{k}={v[0].title()}" for k, v in R.AIRLINES.items())
    + ". If a hotel descriptor names no brand, use kind hotel, chain_code empty, canonical 'Unbranded hotel'. "
    "Use empty strings when unknown. Confidence is 0 to 1."
)

SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "id": {"type": "integer"},
            "kind": {"type": "string", "enum": KINDS},
            "canonical": {"type": "string"},
            "chain_code": {"type": "string"},
            "airline_code": {"type": "string"},
            "confidence": {"type": "number"},
        },
        "required": ["id", "kind", "canonical", "chain_code", "airline_code", "confidence"],
        "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}


def normalize(card_rows, llm, emit=lambda **k: None, batch=40):
    """Annotate card rows in place with 'norm'. Returns stats."""
    by_shape = {}
    misses = {}
    for r in card_rows:
        sh = shape(r["SE_NAME"])
        res = rule(r["SE_NAME"], r["MCC"], r["CHAIN_CODE"], r["TICKET_NUMBER"])
        if res:
            r["norm"] = res
        else:
            key = (sh, r["MCC"], r["SE_CITY"])
            misses.setdefault(key, []).append(r)
    n_rule = sum(1 for r in card_rows if "norm" in r)
    keys = sorted(misses)
    emit(stage="normalize", status="running", done=0, total=len(keys),
         msg=f"{n_rule:,} lines matched by rules; {len(keys):,} unique descriptors to the model")
    chunks = [keys[i:i + batch] for i in range(0, len(keys), batch)]
    resolved = {}
    done = [0]

    def work(chunk):
        lines = [f"{i}. descriptor='{k[0]}' mcc={k[1]} city={k[2]}" for i, k in enumerate(chunk)]
        out = llm.json(CFG["small_model"], SYSTEM, "Normalize these merchants:\n" + "\n".join(lines), SCHEMA)
        got = {}
        if out:
            for it in out.get("items", []):
                if 0 <= it["id"] < len(chunk):
                    ch = it["chain_code"] if it["chain_code"] in R.CHAINS else ""
                    ca = it["airline_code"] if it["airline_code"] in R.AIRLINES else ""
                    got[chunk[it["id"]]] = result(it["kind"], it["canonical"], chain=ch, carrier=ca,
                                                  conf=float(it["confidence"]), method="llm")
        return chunk, got

    with ThreadPoolExecutor(max_workers=CFG["workers"]) as ex:
        for wi, (chunk, got) in enumerate(ex.map(work, chunks)):
            resolved.update(got)
            done[0] += len(chunk)
            emit(stage="normalize", status="running", done=done[0], total=len(keys), worker=wi % CFG["workers"])
    n_llm = 0
    for k, rows in misses.items():
        res = resolved.get(k) or fallback(k[1])
        n_llm += res["method"] == "llm"
        for r in rows:
            r["norm"] = res
    stats = {"lines": len(card_rows), "by_rule": n_rule, "unique_misses": len(keys),
             "by_llm": sum(len(misses[k]) for k in misses if resolved.get(k)),
             "by_fallback": sum(len(misses[k]) for k in misses if not resolved.get(k))}
    emit(stage="normalize", status="done", done=len(keys), total=len(keys),
         msg=f"rules {stats['by_rule']:,} · model {stats['by_llm']:,} · fallback {stats['by_fallback']:,}")
    return stats
