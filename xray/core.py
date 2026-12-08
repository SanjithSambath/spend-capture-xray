"""Per-traveler work: link records, rebuild trips, detect leaks and size them.

All deterministic. Runs in worker processes, one shard of travelers each.
Uncertain hotel links are returned as 'ask' items for the model to pick from candidates.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta

from . import refdata as R

CITY_INFO = {v[0]: {"country": v[1], "region": v[2], "currency": v[3], "airport": k} for k, v in R.AIRPORTS.items()}
CITY_BY_UPPER = {c.upper()[:13]: c for c in CITY_INFO}
AIR_BENCHMARK_GAP = 0.115   # domestic air negotiated vs market (Emburse 2025), last-resort counterfactual


def D(s):
    return date.fromisoformat(s) if s else None


def fnum(s, default=0.0):
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- context
class Ctx:
    """Shared, read-only context (built once, shipped to workers)."""

    def __init__(self, hotel_program, bookings, version: int):
        self.version = version
        self.props_by_city = defaultdict(list)
        for p in hotel_program:
            self.props_by_city[p["CITY"]].append(p)
        # program fare table from the client's own program bookings
        fares = defaultdict(list)
        per_km = defaultdict(list)
        for b in bookings:
            if b["SEGMENT_TYPE"] == "AIR" and b["FARE_USD"]:
                f = float(b["FARE_USD"])
                fares[(b["ORIGIN"], b["DESTINATION"], b["CABIN"])].append(f)
                km = km_between(b["ORIGIN"], b["DESTINATION"])
                if km:
                    per_km[b["CABIN"]].append((km, f))
        self.fare_table = {k: statistics.median(v) for k, v in fares.items() if len(v) >= 2}
        self.fare_model = {}
        for cabin, pts in per_km.items():
            n = len(pts)
            mx = sum(p[0] for p in pts) / n
            my = sum(p[1] for p in pts) / n
            var = sum((p[0] - mx) ** 2 for p in pts) or 1
            b1 = sum((p[0] - mx) * (p[1] - my) for p in pts) / var
            self.fare_model[cabin] = (my - b1 * mx, b1)

    def program_fare(self, o, d, cabin):
        if (o, d, cabin) in self.fare_table:
            return self.fare_table[(o, d, cabin)], "program median, same route"
        km = km_between(o, d)
        a, b = self.fare_model.get(cabin) or self.fare_model.get("Y", (150, 0.1))
        return a + b * (km or 1500), "program fare model by distance"

    def negotiated_nightly_usd(self, city, chain):
        props = self.props_by_city.get(city, [])
        if not props:
            return None, "no program hotels in market"
        cur = props[0]["CURRENCY"]
        same = [p for p in props if p["CHAIN_CODE"] == chain]
        if same:
            return float(same[0]["NEGOTIATED_RATE"]) * R.FX_TO_USD[cur], f"negotiated rate, {same[0]['PROPERTY_NAME']}"
        med = statistics.median(float(p["NEGOTIATED_RATE"]) for p in props)
        return med * R.FX_TO_USD[cur], "median negotiated rate in market"

    def chain_preferred(self, city, chain):
        return any(p["CHAIN_CODE"] == chain for p in self.props_by_city.get(city, []))


def km_between(a, b):
    from .simulate import haversine_km
    if a in R.COORDS and b in R.COORDS:
        return haversine_km(a, b)
    return None


def city_from_se(se_city):
    return CITY_BY_UPPER.get((se_city or "").upper()[:13])


# ---------------------------------------------------------------- linking
def link(t, ctx: Ctx):
    cards, exps, bks, invs = t["cards"], t["expenses"], t["bookings"], t["invoices"]
    links = []   # (a, b, method, confidence)
    by_card_exp = {}
    for e in exps:
        if e["card_id"]:
            by_card_exp[e["card_id"]] = e
    card_by_id = {c["id"]: c for c in cards}
    for c in cards:
        e = by_card_exp.get(c["id"])
        if not e:  # fuzzy: amount + date
            for e2 in exps:
                if not e2.get("_linked") and not e2["card_id"] and abs(e2["usd"] - c["usd"]) < 0.02 and \
                        e2["date"] and abs((e2["date"] - c["charge"]).days) <= 2:
                    e = e2
                    links.append((c["id"], e["id"], "amount+date", 0.8))
                    break
        else:
            links.append((c["id"], e["id"], "card_txn_id", 1.0))
        if e:
            e["_linked"] = True
            c["exp"] = e

    # refunds: negative line nets out its original
    for c in cards:
        if c["usd"] < 0:
            for o in cards:
                if o is not c and not o.get("refunded") and o["usd"] > 0 and \
                        ((c["ticket"] and o["ticket"] == c["ticket"]) or (o["se"] == c["se"] and abs(o["usd"] + c["usd"]) < 0.02)):
                    o["refunded"] = c["refunded"] = True
                    links.append((c["id"], o["id"], "refund", 1.0))
                    break

    # air: card <-> program air booking
    air_b = [b for b in bks if b["type"] == "AIR"]
    by_ticket = {b["ticket"]: b for b in air_b if b["ticket"]}
    for c in cards:
        if c["norm"]["kind"] != "airline" or c.get("refunded"):
            continue
        b = by_ticket.get(c["ticket"]) if c["ticket"] else None
        if b:
            c["booking"] = b
            b["card"] = c
            links.append((c["id"], b["id"], "ticket_number", 1.0))
            continue
        if c["ticket"]:
            continue  # a ticket with no program booking: that's a direct ticket or an ancillary
        best = None
        for b2 in air_b:
            if b2.get("card"):
                continue
            dd = abs((c["charge"] - b2["bdate"]).days)
            amt_ok = abs(c["usd"] - b2["fare"]) <= 0.01 * b2["fare"] + 0.02
            if dd <= 1 and amt_ok:
                best = b2
                break
        if best:
            c["booking"] = best
            best["card"] = c
            links.append((c["id"], best["id"], "traveler+date+amount", 0.85))

    # hotel: card <-> program hotel booking
    asks = []
    hot_b = [b for b in bks if b["type"] == "HOTEL"]
    for c in cards:
        if c["norm"]["kind"] != "hotel" or c.get("refunded"):
            continue
        city = city_from_se(c["se_city"])
        cands = []
        for b in hot_b:
            if city and b["city"] != city:
                continue
            if not (b["cin"] - timedelta(days=1) <= c["charge"] <= b["cout"] + timedelta(days=3)):
                continue
            score = 0.35
            ch = c["norm"]["chain"]
            if ch and b["chain"]:
                score += 0.3 if ch == b["chain"] else -0.4
            if c["charge"] == b["cout"]:
                score += 0.15
            info = CITY_INFO.get(b["city"], {})
            expected_local = b["nights"] * b["nightly"] * (1 + R.HOTEL_TAX.get(info.get("country"), 0.12))
            ratio = c["local"] / expected_local if expected_local else 0
            kind = "stay" if 0.95 <= ratio <= 1.35 else ("incidental" if ratio < 0.35 else "other")
            if kind == "stay":
                score += 0.25
            elif kind == "incidental":
                score += 0.1
            else:
                score -= 0.2
            cands.append((round(score, 3), b, kind))
        cands.sort(key=lambda x: -x[0])
        if not cands:
            continue
        ov = t.get("overrides") or {}
        if c["id"] in ov:  # the model picked from candidates on a previous pass
            pick = next((x for x in cands if x[1]["id"] == ov[c["id"]]), None)
            if pick:
                _attach_hotel(c, pick[1], pick[2], links, 0.9)
                links[-1] = links[-1][:2] + ("model_select:" + pick[2], 0.9)
            continue
        top = cands[0]
        ambiguous = (len(cands) > 1 and cands[0][0] - cands[1][0] < 0.1) or 0.35 <= top[0] < 0.55
        if ambiguous:
            asks.append({"card": c["id"], "cands": [(b["id"], k, s) for s, b, k in cands[:4]]})
        if top[0] >= 0.5 or (ambiguous and top[0] >= 0.35):
            _attach_hotel(c, top[1], top[2], links, top[0])

    # regional agency: card charge <-> invoice
    inv_by_no = defaultdict(list)
    for i in invs:
        inv_by_no[i["inv_no"]].append(i)
    for c in cards:
        if c["norm"]["kind"] != "travel_agency":
            continue
        for no, lines in inv_by_no.items():
            if lines[0].get("card"):
                continue
            total = sum(l["amount"] for l in lines)
            if abs(total - c["local"]) <= 1 and abs((lines[0]["date"] - c["charge"]).days) <= 5:
                for l in lines:
                    l["card"] = c
                c["invoice"] = lines
                links.append((c["id"], no, "invoice_total+date", 0.95))
                break
    return links, asks


def _attach_hotel(c, b, kind, links, score):
    c["hotel_booking"] = b
    c["hotel_kind"] = kind
    if kind == "stay" and not b.get("card"):
        b["card"] = c
    links.append((c["id"], b["id"], f"hotel:{kind}", round(min(1.0, score), 2)))


# ---------------------------------------------------------------- trips
def routing_dest(routing, origin_hint=None):
    parts = [p for p in (routing or "").split("-") if p]
    if len(parts) >= 2:
        return parts[0], parts[1]
    return None, None


INV_AIR_RE = re.compile(r"^(\w\w) \d+ (\w{3})-(\w{3})(?: \w+ ([A-Z]))?")
INV_HOTEL_RE = re.compile(r"(\d+)N ")


def build_trips(t, ctx: Ctx):
    """Anchor on flights; attach stays and other lines by city and dates."""
    emp = t["emp"]
    legs = []   # air legs
    for b in t["bookings"]:
        if b["type"] == "AIR":
            legs.append({"kind": "program_air", "dep": b["dep"], "ret": b["ret"], "origin": b["origin"],
                         "dest": b["dest"], "booking": b, "card": b.get("card"), "cabin": b["cabin"]})
    for c in t["cards"]:
        if c["norm"]["kind"] == "airline" and not c.get("booking") and not c.get("refunded") and c["usd"] > 0:
            o, d = routing_dest(c["routing"])
            if not d:
                continue  # no itinerary: ancillary fee, handled as a misc line
            dep = c["dep"] or c["charge"]
            legs.append({"kind": "direct_air", "dep": dep, "ret": None, "origin": o, "dest": d, "card": c,
                         "cabin": c["cls"] or "Y"})
    inv_by_no = defaultdict(list)
    for i in t["invoices"]:
        inv_by_no[i["inv_no"]].append(i)
    for no, lines in inv_by_no.items():
        for l in lines:
            m = INV_AIR_RE.match(l["desc"]) if l["service"] == "AIR" else None
            if m:
                legs.append({"kind": "agency_air", "dep": l["travel_date"], "ret": None, "origin": m.group(2),
                             "dest": m.group(3), "invoice": lines, "card": lines[0].get("card"), "cabin": "Y"})
    legs.sort(key=lambda x: x["dep"])

    stays = []
    for b in t["bookings"]:
        if b["type"] == "HOTEL":
            stays.append({"kind": "program_hotel", "start": b["cin"], "end": b["cout"], "city": b["city"],
                          "booking": b, "card": b.get("card")})
    for c in t["cards"]:
        k = c["norm"]["kind"]
        if c.get("refunded") or c["usd"] <= 0:
            continue
        if k == "hotel" and not c.get("hotel_booking"):
            e = c.get("exp")
            start = c["arr"] or (e and e["start"]) or c["charge"]
            end = c["dpt"] or (e and e["end"]) or None
            city = city_from_se(c["se_city"]) or (e and e["city"]) or None
            stays.append({"kind": "direct_hotel", "start": start, "end": end, "city": city, "card": c})
        elif k == "ota":
            e = c.get("exp")
            stays.append({"kind": "ota_hotel", "start": (e and e["start"]) or c["charge"], "end": e and e["end"],
                          "city": e and e["city"], "card": c})
    for no, lines in inv_by_no.items():
        for l in lines:
            if l["service"] == "HOTEL":
                m = INV_HOTEL_RE.search(l["desc"])
                n = int(m.group(1)) if m else 1
                stays.append({"kind": "agency_hotel", "start": l["travel_date"], "end": l["travel_date"] + timedelta(days=n),
                              "city": l["city"], "invoice": lines, "card": lines[0].get("card"), "nights": n})

    trips = []
    for i, leg in enumerate(legs):
        nxt = legs[i + 1]["dep"] if i + 1 < len(legs) else None
        end = leg["ret"] or (leg["dep"] + timedelta(days=7))
        if nxt and nxt < end:
            end = nxt
        trips.append({"id": f"{emp[4:12]}-{i + 1:02d}", "emp": emp, "start": leg["dep"] - timedelta(days=1),
                      "end": end + timedelta(days=1), "legs": [leg], "stays": [], "misc": [],
                      "dest_city": R.AIRPORTS.get(leg["dest"], (None,))[0], "anchor": leg["kind"]})
    # merge agency legs from same invoice into one trip
    for s in stays:
        best = None
        for tr in trips:
            if s["start"] and tr["start"] <= s["start"] <= tr["end"]:
                if s["city"] == tr["dest_city"] or best is None:
                    best = tr
        if best:
            best["stays"].append(s)
        else:
            trips.append({"id": f"{emp[4:12]}-h{len(trips) + 1:02d}", "emp": emp, "start": s["start"],
                          "end": s["end"] or s["start"], "legs": [], "stays": [s], "misc": [],
                          "dest_city": s["city"], "anchor": s["kind"]})
    used = set()
    for tr in trips:
        for x in tr["legs"] + tr["stays"]:
            if x.get("card"):
                used.add(x["card"]["id"])
            for l in x.get("invoice") or []:
                if l.get("card"):
                    used.add(l["card"]["id"])
    for c in t["cards"]:
        if c["id"] in used:
            continue
        # misc: fees, ancillaries, incidentals, conference, refunds
        best = min(trips, key=lambda tr: abs((tr["start"] - c["charge"]).days), default=None)
        if best and abs((best["start"] - c["charge"]).days) <= 45:
            best["misc"].append(c)
        else:
            trips.append({"id": f"{emp[4:12]}-m{len(trips) + 1:02d}", "emp": emp, "start": c["charge"],
                          "end": c["charge"], "legs": [], "stays": [], "misc": [c], "dest_city": None,
                          "anchor": "unattached"})
    return trips


# ---------------------------------------------------------------- detection + sizing
def _share(counter, key):
    tot = sum(counter.values())
    return (counter[key] / tot) if tot else 0.0


def detect(t, trips, ctx: Ctx):
    prof = t["profile"]
    carriers = Counter()
    chains = Counter()
    for tr in trips:
        for l in tr["legs"]:
            c = l.get("card")
            if c and c["norm"]["carrier"]:
                carriers[c["norm"]["carrier"]] += 1
            elif l.get("booking"):
                carriers[l["booking"]["carrier"]] += 1
        for s in tr["stays"]:
            ch = (s.get("booking") or {}).get("chain") or (s.get("card") or {}).get("norm", {}).get("chain")
            if ch:
                chains[ch] += 1

    leaks = []
    spend = []   # spend lines (one per travel spend record)

    def add_spend(rec_id, source, amount, category, status, tr, vendor, leak_id="", rate_leak=False):
        spend.append({"id": rec_id, "emp": t["emp"], "source": source, "usd": round(amount, 2), "category": category,
                      "status": status, "trip": tr["id"] if tr else "", "vendor": vendor, "leak": leak_id,
                      "region": prof["region"], "lob": prof["lob"], "rate_leak": rate_leak,
                      "city": (tr or {}).get("dest_city") or ""})

    for tr in trips:
        has_program_air = any(l["kind"] == "program_air" for l in tr["legs"])
        # agency trips (L5): one unit per invoice
        seen_inv = set()
        for x in tr["legs"] + tr["stays"]:
            inv = x.get("invoice")
            if inv and inv[0]["inv_no"] not in seen_inv:
                seen_inv.add(inv[0]["inv_no"])
                card = inv[0].get("card")
                paid = card["usd"] if card else sum(l["amount"] for l in inv) * R.FX_TO_USD["JPY"]
                fx_scale = paid / (sum(l["amount"] for l in inv) or 1)
                cf = 0.0
                for l in inv:
                    if l["service"] == "AIR":
                        m = INV_AIR_RE.match(l["desc"])
                        f, _ = ctx.program_fare(m.group(2), m.group(3), m.group(4) or "Y") if m else (l["amount"] * fx_scale * 0.885, "")
                        cf += f
                    elif l["service"] == "HOTEL":
                        m = INV_HOTEL_RE.search(l["desc"])
                        n = int(m.group(1)) if m else 1
                        neg, _ = ctx.negotiated_nightly_usd(l["city"], None)
                        tax = R.HOTEL_TAX.get(CITY_INFO.get(l["city"], {}).get("country"), 0.12)
                        cf += n * neg * (1 + tax) if neg else l["amount"] * fx_scale
                    else:
                        cf += l["amount"] * fx_scale
                lid = card["id"] if card else inv[0]["id"]
                leaks.append(_unit(lid, "L5", tr, prof, paid, cf, "travel_agency", R.REGIONAL_AGENCY,
                                   records=[l["id"] for l in inv] + ([card["id"]] if card else []) +
                                   ([card["exp"]["id"]] if card and card.get("exp") else []),
                                   signals={"agency_country": "JP", "invoice_lines": len(inv),
                                            "name_match": inv[0]["name_method"]},
                                   comment=(card or {}).get("exp", {}).get("comment", "") if card else "",
                                   cf_basis="program fares and negotiated rates for the same itinerary"))
                for l in inv:
                    cat = {"AIR": "air", "HOTEL": "hotel"}.get(l["service"], "fees")
                    add_spend(l["id"], "invoice", l["amount"] * fx_scale, cat, "leak", tr, R.REGIONAL_AGENCY, lid)

        for l in tr["legs"]:
            c = l.get("card")
            if l["kind"] == "program_air":
                amt = c["usd"] if c else l["booking"]["fare"]
                add_spend(c["id"] if c else l["booking"]["id"], "card" if c else "booking", amt, "air", "program", tr,
                          (c or {}).get("norm", {}).get("canonical") or R.AIRLINES.get(l["booking"]["carrier"], ("",))[0].title())
            elif l["kind"] == "direct_air":
                cf, basis = ctx.program_fare(l["origin"], l["dest"], l["cabin"])
                lead = (l["dep"] - c["charge"]).days if l["dep"] else None
                sig = {"lead_days": lead, "carrier": c["norm"]["carrier"],
                       "traveler_carrier_share": round(_share(carriers, c["norm"]["carrier"]), 2),
                       "traveler_tickets": sum(carriers.values()),
                       "paid_vs_program": round(c["usd"] / cf, 2) if cf else None}
                leaks.append(_unit(c["id"], "L1", tr, prof, c["usd"], cf, "air", c["norm"]["canonical"],
                                   records=[c["id"]] + ([c["exp"]["id"]] if c.get("exp") else []), signals=sig,
                                   comment=(c.get("exp") or {}).get("comment", ""), cf_basis=basis,
                                   carrier=c["norm"]["carrier"]))
                add_spend(c["id"], "card", c["usd"], "air", "leak", tr, c["norm"]["canonical"], c["id"])

        for s in tr["stays"]:
            c = s.get("card")
            if s["kind"] == "program_hotel":
                b = s["booking"]
                info = CITY_INFO.get(b["city"], {})
                tax = R.HOTEL_TAX.get(info.get("country"), 0.12)
                fx = R.FX_TO_USD.get(b["cur"], 1.0)
                paid = c["usd"] if c else b["nights"] * b["nightly"] * (1 + tax) * fx
                prop = next((p for p in ctx.props_by_city.get(b["city"], []) if p["PROPERTY_ID"] == b["prop_id"]), None)
                rate_leak = False
                if prop:
                    neg = float(prop["NEGOTIATED_RATE"])
                    if b["neg_flag"] != "Y" or b["nightly"] > neg * 1.02:
                        rate_leak = True
                        cf = paid - b["nights"] * (b["nightly"] - neg) * (1 + tax) * fx
                        leaks.append(_unit(b["id"], "L9", tr, prof, paid, cf, "hotel", R.CHAINS.get(b["chain"], ("",))[0],
                                           records=[b["id"]] + ([c["id"]] if c else []) + ([c["exp"]["id"]] if c and c.get("exp") else []),
                                           signals={"rate_code": b["rate_code"], "negotiated_flag": b["neg_flag"],
                                                    "booked_nightly": b["nightly"], "negotiated_nightly": neg,
                                                    "currency": b["cur"], "property": prop["PROPERTY_NAME"]},
                                           comment="", cf_basis=f"negotiated rate {neg:g} {b['cur']} at {prop['PROPERTY_NAME']}",
                                           chain=b["chain"], in_program=True))
                add_spend(c["id"] if c else b["id"], "card" if c else "booking", paid, "hotel", "program", tr,
                          R.CHAINS.get(b["chain"], ("",))[0], leaks[-1]["id"] if rate_leak else "", rate_leak)
            elif s["kind"] in ("direct_hotel", "ota_hotel"):
                lt = "L4" if has_program_air else ("L3" if s["kind"] == "ota_hotel" else "L2")
                city = s["city"] or tr.get("dest_city")   # OTA charges carry the OTA's city, not the hotel's
                info = CITY_INFO.get(city or "", {})
                tax = R.HOTEL_TAX.get(info.get("country"), 0.12)
                nights = int(fnum(c["nights"], 0)) or ((s["end"] - s["start"]).days if s.get("end") and s.get("start") else 1)
                nights = max(1, nights)
                chain = c["norm"]["chain"]
                neg, basis = ctx.negotiated_nightly_usd(city, chain) if city else (None, "unknown market")
                cf = nights * neg * (1 + tax) if neg else None
                sig = {"market_has_program_hotels": bool(ctx.props_by_city.get(city)) if city else None,
                       "chain": chain, "chain_is_preferred_in_market": ctx.chain_preferred(city, chain) if chain else False,
                       "traveler_chain_share": round(_share(chains, chain), 2) if chain else 0,
                       "traveler_stays": sum(chains.values()),
                       "paid_vs_program": round(c["usd"] / cf, 2) if cf else None,
                       "channel": "ota" if s["kind"] == "ota_hotel" else "hotel direct",
                       "trip_has_program_flight": has_program_air, "nights": nights}
                leaks.append(_unit(c["id"], lt, tr, prof, c["usd"], cf, "hotel", c["norm"]["canonical"],
                                   records=[c["id"]] + ([c["exp"]["id"]] if c.get("exp") else []) +
                                   [l["booking"]["id"] for l in tr["legs"] if l.get("booking")],
                                   signals=sig, comment=(c.get("exp") or {}).get("comment", ""), cf_basis=basis,
                                   chain=chain))
                add_spend(c["id"], "card", c["usd"], "hotel", "leak", tr, c["norm"]["canonical"], c["id"])

        for c in tr["misc"]:
            k = c["norm"]["kind"]
            if c.get("refunded") or k in ("conference", "other"):
                continue
            if k == "travel_agency" and ctx.version >= 1 and c["usd"] > 0:
                # v1: a non-program agency charge is a leak even when its invoice can't be tied to the traveler
                cf = c["usd"] * (1 - AIR_BENCHMARK_GAP)
                leaks.append(_unit(c["id"], "L5", tr, prof, c["usd"], cf, "travel_agency", c["norm"]["canonical"],
                                   records=[c["id"]] + ([c["exp"]["id"]] if c.get("exp") else []),
                                   signals={"invoice_matched": False, "merchant_kind": k},
                                   comment=(c.get("exp") or {}).get("comment", ""),
                                   cf_basis="benchmark gap 11.5% (no itinerary; Emburse 2025)"))
                add_spend(c["id"], "card", c["usd"], "agency", "leak", tr, c["norm"]["canonical"], c["id"])
                continue
            cat = {"airline": "air", "hotel": "hotel", "program_tmc": "fees", "ota": "hotel",
                   "travel_agency": "fees"}.get(k, "other")
            add_spend(c["id"], "card", c["usd"], cat, "program", tr, c["norm"]["canonical"])
    return leaks, spend


def _unit(uid, lt, tr, prof, paid, cf, category, vendor, *, records, signals, comment, cf_basis,
          carrier="", chain="", in_program=False):
    return {"id": uid, "type": lt, "trip": tr["id"], "emp": tr["emp"], "category": category,
            "vendor": vendor or "", "carrier": carrier, "chain": chain, "city": tr.get("dest_city") or "",
            "region": prof["region"], "lob": prof["lob"], "cost_center": prof["cost_center"],
            "date": (tr["start"] + timedelta(days=1)).isoformat() if tr.get("start") else "",
            "paid": round(paid, 2), "cf": round(cf, 2) if cf is not None else None, "cf_basis": cf_basis,
            "records": records, "signals": signals, "comment": comment, "in_program": in_program}


def serialize_trip(tr):
    def rid(x):
        out = []
        if x.get("booking"):
            out.append(x["booking"]["id"])
        if x.get("card"):
            out.append(x["card"]["id"])
        for l in x.get("invoice") or []:
            out.append(l["id"])
        return out
    return {"id": tr["id"], "emp": tr["emp"], "start": tr["start"].isoformat() if tr["start"] else "",
            "end": tr["end"].isoformat() if tr["end"] else "", "dest_city": tr["dest_city"], "anchor": tr["anchor"],
            "legs": [{"kind": l["kind"], "dep": l["dep"].isoformat() if l["dep"] else "", "origin": l["origin"],
                      "dest": l["dest"], "records": rid(l)} for l in tr["legs"]],
            "stays": [{"kind": s["kind"], "start": s["start"].isoformat() if s.get("start") else "",
                       "end": s["end"].isoformat() if s.get("end") else "", "city": s["city"], "records": rid(s)}
                      for s in tr["stays"]],
            "misc": [c["id"] for c in tr["misc"]]}


def process_shard(args):
    """Worker entry: link, rebuild, detect for a shard of travelers."""
    shard, ctx = args
    out = {"leaks": [], "spend": [], "trips": [], "links": [], "asks": [], "n": len(shard)}
    for t in shard:
        links, asks = link(t, ctx)
        trips = build_trips(t, ctx)
        leaks, spend = detect(t, trips, ctx)
        out["leaks"] += leaks
        out["spend"] += spend
        out["trips"] += [serialize_trip(tr) for tr in trips]
        out["links"] += links
        for a in asks:
            a["emp"] = t["emp"]
        out["asks"] += asks
    return out
