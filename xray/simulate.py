"""Synthetic client simulator with planted ground truth.

Employees take trips. Each trip emits records into four feeds the way real systems
would (card transactions, expense entries, program bookings, a regional agency's
invoices). A hidden ground-truth table records what really happened on every trip.

Usage: python -m xray.simulate [--travelers N] [--seed S] [--run NAME]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import string
from datetime import date, timedelta
from pathlib import Path

from . import refdata as R
from .config import SIM, data_dir, ROOT

VARIANTS_FILE = ROOT / "xray" / "merchant_variants.json"


def d(s: str) -> date:
    return date.fromisoformat(s)


def haversine_km(a: str, b: str) -> float:
    (la1, lo1), (la2, lo2) = R.COORDS[a], R.COORDS[b]
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def market_fare(o: str, dst: str, cabin: str) -> float:
    """Round-trip market fare in USD (synthetic distance model)."""
    km = haversine_km(o, dst)
    fare = 140 + 0.105 * km
    if cabin == "J":
        fare *= 3.1
    return fare


PROGRAM_AIR_DISCOUNT = 0.115   # Emburse 2025 domestic gap ~11.5% (benchmark, used to plant data)


class Sim:
    def __init__(self, seed: int, travelers: int, start: str, end: str, tpt: float):
        self.rng = random.Random(seed)
        self.n_travelers = travelers
        self.start, self.end = d(start), d(end)
        self.tpt = tpt
        self.seq = 0
        self.variants = json.loads(VARIANTS_FILE.read_text()) if VARIANTS_FILE.exists() else {}
        self.card, self.expense, self.bookings, self.invoices = [], [], [], []
        self.truth_trips, self.truth_records = [], []
        self.employees = []
        self.hotel_program = []
        self._build_hotel_program()

    # ---------- helpers ----------
    def nid(self, prefix: str, width: int = 9) -> str:
        self.seq += 1
        return f"{prefix}{self.rng.randrange(10 ** (width - 1), 10 ** width)}{self.seq % 10}"

    def pick(self, seq, weights=None):
        return self.rng.choices(seq, weights=weights, k=1)[0] if weights else self.rng.choice(seq)

    def u(self, a, b):
        return self.rng.uniform(a, b)

    def p(self, prob):
        return self.rng.random() < prob

    def card_fx(self, cur: str) -> float:
        base = R.FX_TO_USD[cur]
        return base if cur == "USD" else base * self.u(0.975, 1.03)

    def _build_hotel_program(self):
        descriptors = ["Downtown", "Central", "Grand", "Airport", "Riverside", "City Centre", "Plaza"]
        chains = list(R.CHAINS)
        n = 0
        for ap, (city, country, region, cur) in R.AIRPORTS.items():
            if city in R.NO_PROGRAM_CONTENT:
                continue
            # Hyatt and IHG are rarely preferred: loyalty stays there are often non-recoverable.
            pool = [c for c in chains if c not in ("HY", "IC")] + (["HY"] if self.p(0.25) else [])
            for ch in self.rng.sample(pool, 3):
                n += 1
                brand = R.CHAINS[ch][0]
                name = f"{brand} {city} {self.pick(descriptors)}"
                bar_usd = R.CITY_BAR_USD[city] * self.u(0.9, 1.15)
                neg_usd = bar_usd * self.u(0.78, 0.86)
                self.hotel_program.append({
                    "PROPERTY_ID": f"P{n:04d}", "CHAIN_CODE": ch, "PROPERTY_NAME": name,
                    "CITY": city, "COUNTRY": country, "CURRENCY": cur,
                    "NEGOTIATED_RATE": round(neg_usd / R.FX_TO_USD[cur], 0 if cur in ("JPY", "KRW", "INR") else 2),
                    "BAR_RATE_EST": round(bar_usd / R.FX_TO_USD[cur], 0 if cur in ("JPY", "KRW", "INR") else 2),
                    "RATE_CODE": "XRY",
                })
        self.props_by_city = {}
        for p in self.hotel_program:
            self.props_by_city.setdefault(p["CITY"], []).append(p)

    # ---------- merchant strings ----------
    def hotel_merchant(self, brand: str, city: str, prop_name: str | None, mangled=False) -> str:
        key = f"hotel|{brand}|{city}"
        if key in self.variants and not mangled and self.p(0.5):
            return self.pick(self.variants[key])
        b = brand.upper()
        c = city.upper()
        store = f"{self.rng.randrange(1000, 9999)}"
        if mangled:
            # Program-supplier variant with no brand word at all, e.g. "GRAND CHI DTWN HTL 4521".
            short = (prop_name or f"{brand} {city}").upper().replace(b, "").strip()
            opts = [f"{short[:14]} HTL {store}", f"{c[:3]} {short[:12]} F&B/RM", f"HTL {short[:16]} {c[:8]}"]
            return self.pick(opts)[:25]
        opts = [f"{b} {c}", f"{b} {c[:10]} {store}", f"{c} {b}", f"{b[:4]} {c[:9]} HTL",
                f"{b} HOTELS {c[:8]}", f"{b}-{c[:12]}"]
        if prop_name:
            opts.append(prop_name.upper()[:25])
        return self.pick(opts)[:25]

    def airline_merchant(self, code: str, ticket: str | None) -> str:
        name = R.AIRLINES[code][0]
        opts = [f"{name} {ticket or ''}".strip(), f"{name[:12]} {ticket or ''}".strip(), name,
                f"{name.split()[0]} AIR {ticket[-6:] if ticket else ''}".strip(),
                f"{name.replace(' ', '')[:15]}"]
        return self.pick(opts)[:25]

    def ota_merchant(self, ota: str) -> tuple[str, str, str]:
        n = self.rng.randrange(10 ** 9, 10 ** 10)
        opts = {
            "EXPEDIA": [(f"EXPEDIA {n}", "BELLEVUE", "4722"), (f"EXP*EXPEDIA.COM {n % 10**6}", "SEATTLE", "4722"),
                        (f"EXPEDIA* HOTEL {n % 10**5}", "BELLEVUE", "7011")],
            "BOOKING.COM": [("BKG*HOTEL AT BOOKING.C", "AMSTERDAM", "4722"), (f"BOOKING.COM {n % 10**6}", "AMSTERDAM", "4722"),
                            ("BKG*BOOKING.COM HOTEL", "AMSTERDAM", "7011")],
            "HOTELS.COM": [(f"HOTELS.COM {n % 10**7}", "DALLAS", "4722"), ("HOTELSCOM*RESERVATION", "DALLAS", "7011")],
            "AGODA": [("AGODA.COM*HOTEL", "SINGAPORE", "4722"), (f"AGODA {n % 10**6} BKK", "BANGKOK", "4722")],
        }[ota]
        return self.pick(opts)

    # ---------- people ----------
    def make_employees(self):
        regions = ["NA", "EMEA", "APAC"]
        self._ids = set()
        by_region = {r: [a for a, v in R.AIRPORTS.items() if v[2] == r] for r in regions}
        for i in range(self.n_travelers):
            region = self.pick(regions, [0.5, 0.3, 0.2])
            weights = [3 if a == "HND" else 1 for a in by_region[region]]
            home = self.pick(by_region[region], weights)
            first, last = self.pick(R.FIRST_NAMES), self.pick(R.LAST_NAMES)
            emp_id = f"E{self.rng.randrange(100000, 999999)}"
            while emp_id in self._ids:
                emp_id = f"E{self.rng.randrange(100000, 999999)}"
            self._ids.add(emp_id)
            carriers = [c for c, v in R.AIRLINES.items() if v[3] == region]
            email_local = f"{first}.{last}".lower().replace("'", "").replace(" ", "")
            self.employees.append({
                "EMPLOYEE_ID": emp_id,
                "FIRST_NAME": first, "LAST_NAME": last,
                "EMAIL": f"{email_local}{self.rng.randrange(1, 99)}@agentmail.example",
                "CARD_ACCOUNT_NO": "37" + "".join(self.rng.choice(string.digits) for _ in range(13)),
                "REGION": region, "HOME_AIRPORT": home,
                "COST_CENTER": f"CC-{self.rng.randrange(1000, 9999)}",
                "LINE_OF_BUSINESS": self.pick(R.LINES_OF_BUSINESS, [22, 30, 12, 9, 6, 9, 8, 4]),
                "_loyal_carrier": self.pick(carriers),
                "_loyal_chain": self.pick(list(R.CHAINS), [3, 1, 1, 1, 3, 1, 1, 2, 2]),
                "_loyal": self.p(0.35),
            })

    def gds_name(self, e) -> str:
        first = e["FIRST_NAME"]
        if self.p(0.15):
            first = R.NICKNAMES.get(first, first)
        title = self.pick(["MR", "MS", "MX", ""])
        return f"{e['LAST_NAME'].upper()}/{first.upper()} {title}".strip()

    def plain_name(self, e) -> str:
        first = e["FIRST_NAME"]
        if self.p(0.25):
            first = R.NICKNAMES.get(first, first)
        if e["HOME_AIRPORT"] == "HND" and self.p(0.5):
            return f"{e['LAST_NAME']} {first}"  # family name first
        return f"{first} {e['LAST_NAME']}"

    # ---------- comments (free text, messy, contains PII the gate must scrub) ----------
    def comment(self, e, cause: str | None, city: str, brand: str | None = None) -> str:
        base = self.pick([f"Customer visit {city}", f"QBR with client in {city}", f"Team offsite {city}",
                          f"Onsite workshop {city}", f"Pipeline review {city}"])
        reveal = {
            "loyalty": [f"booked direct to keep my {brand or 'airline'} status", "need the nights for Platinum",
                        "member rate + points on brand app", "elite status, using my own account"],
            "last_minute": ["booked same day, customer escalation", "trip added last minute by mgr",
                            "had to fly out next morning"],
            "price": ["was cheaper than the portal", "portal price higher than the website",
                      "found a better rate online"],
            "content_gap": ["tool had no hotels near the office", f"nothing available in the portal for {city}",
                            "portal showed no options"],
            "attachment_gap": ["forgot to add the hotel when booking the flight", "booked hotel separately later",
                               "hotel added after flight was ticketed"],
            "regional_agency": ["booked via local agency as usual", "local travel desk handled it"],
        }
        parts = [base]
        if cause and cause in reveal and self.p(0.55):
            parts.append(self.pick(reveal[cause]))
        r = self.rng.random()
        if r < 0.18:
            parts.append(f"approved by {self.pick(self.employees)['FIRST_NAME']} {self.pick(self.employees)['LAST_NAME']}")
        elif r < 0.30:
            parts.append(f"cc {e['EMAIL']}")
        elif r < 0.38:
            parts.append(f"traveler {e['FIRST_NAME']} {e['LAST_NAME']} ph +1 415 555 {self.rng.randrange(1000, 9999)}")
        return "; ".join(parts)

    # ---------- record emitters ----------
    def emit_card(self, e, trip_id, role, *, charge, amount_local, cur, merchant, mcc, city, country,
                  chain="", ticket="", routing="", carrier="", cls="", dep="", guest="", arr="", dpt="",
                  nights="", rate="", folio="", is_leak=False, leak_type="", decoy="", post_lag=None,
                  card_amount_usd=None) -> dict:
        fx = self.card_fx(cur)
        billed = card_amount_usd if card_amount_usd is not None else round(amount_local * fx, 2)
        lag = post_lag if post_lag is not None else self.rng.randint(1, 5)
        rec = {
            "TRANS_ID": self.nid("T", 10), "ACCOUNT_NO": e["CARD_ACCOUNT_NO"], "EMPLOYEE_ID": e["EMPLOYEE_ID"],
            "CARDMEMBER_NAME": f"{e['FIRST_NAME']} {e['LAST_NAME']}".upper(),
            "CHARGE_DATE": charge.isoformat(), "POST_DATE": (charge + timedelta(days=lag)).isoformat(),
            "BILLED_AMOUNT": billed, "BILLED_CURRENCY": "USD",
            "LOCAL_AMOUNT": round(amount_local, 2), "LOCAL_CURRENCY": cur,
            "SE_NAME": merchant, "SE_CITY": city.upper()[:13], "SE_COUNTRY": country, "MCC": mcc,
            "CHAIN_CODE": chain, "TICKET_NUMBER": ticket, "PASSENGER_NAME": guest if ticket else "",
            "ROUTING": routing, "CARRIER_CODE": carrier, "CLASS_OF_SERVICE": cls, "DEPARTURE_DATE": dep,
            "GUEST_NAME": guest if nights else "", "ARRIVAL_DATE": arr, "CHECKOUT_DATE": dpt,
            "NIGHTS": nights, "ROOM_RATE": rate, "FOLIO_NUMBER": folio,
        }
        self.card.append(rec)
        self.truth_records.append({"record_id": rec["TRANS_ID"], "source": "card", "trip_id": trip_id,
                                   "role": role, "is_leak": int(is_leak), "leak_type": leak_type,
                                   "is_decoy": int(bool(decoy)), "decoy_type": decoy,
                                   "amount_usd": billed})
        return rec

    def emit_expense(self, e, trip_id, card_rec, etype, *, comment="", city="", start="", end="",
                     personal=False, amount=None, cur="USD", vendor=None) -> dict:
        rec = {
            "ReportID": self.nid("R", 8), "EntryID": self.nid("X", 9), "EmployeeID": e["EMPLOYEE_ID"],
            "EmployeeName": f"{e['LAST_NAME']}, {e['FIRST_NAME']}",
            "ExpenseTypeName": etype,
            "TransactionDate": card_rec["CHARGE_DATE"] if card_rec else start,
            "PostedAmount": card_rec["BILLED_AMOUNT"] if card_rec else amount,
            "TransactionAmount": card_rec["LOCAL_AMOUNT"] if card_rec else amount,
            "TransactionCurrencyCode": card_rec["LOCAL_CURRENCY"] if card_rec else cur,
            "VendorDescription": vendor or (card_rec["SE_NAME"].title() if card_rec else ""),
            "PaymentTypeCode": "IBIP" if personal else "CBCP",
            "CardTransactionID": (card_rec["TRANS_ID"] if card_rec and self.p(0.93) else ""),
            "LocationCity": city, "StartDate": start, "EndDate": end,
            "Comment": comment,
        }
        self.expense.append(rec)
        self.truth_records.append({"record_id": rec["EntryID"], "source": "expense", "trip_id": trip_id,
                                   "role": "expense", "is_leak": 0, "leak_type": "", "is_decoy": 0,
                                   "decoy_type": "", "amount_usd": rec["PostedAmount"]})
        return rec

    def emit_booking(self, e, trip_id, pnr, seg_type, booking_date, source, **kw) -> dict:
        rec = {"SEG_ID": self.nid("S", 8), "PNR": pnr, "TRAVELER_NAME": self.gds_name(e),
               "EMPLOYEE_ID": e["EMPLOYEE_ID"], "BOOKING_DATE": booking_date.isoformat(),
               "BOOKING_SOURCE": source, "SEGMENT_TYPE": seg_type,
               "TICKET_NUMBER": "", "VALIDATING_CARRIER": "", "ORIGIN": "", "DESTINATION": "",
               "DEPART_DATE": "", "RETURN_DATE": "", "CABIN": "", "FARE_USD": "", "LOWEST_LOGICAL_FARE_USD": "",
               "HOTEL_CHAIN": "", "PROPERTY_ID": "", "PROPERTY_NAME": "", "CITY": "", "CHECK_IN": "",
               "CHECK_OUT": "", "RATE_CODE": "", "NEGOTIATED_FLAG": "", "NIGHTLY_RATE": "", "CURRENCY": "",
               "OOP_REASON_CODE": ""}
        rec.update(kw)
        self.bookings.append(rec)
        is_leak = kw.pop("_leak", None)
        self.truth_records.append({"record_id": rec["SEG_ID"], "source": "booking", "trip_id": trip_id,
                                   "role": seg_type.lower(), "is_leak": 0, "leak_type": "", "is_decoy": 0,
                                   "decoy_type": "", "amount_usd": ""})
        return rec

    # ---------- trips ----------
    def run(self):
        self.make_employees()
        days = (self.end - self.start).days - 12
        for e in self.employees:
            n = max(0, int(round(self.rng.gauss(self.tpt, 1.6))))
            for _ in range(n):
                self.trip(e, self.start + timedelta(days=self.rng.randrange(0, days)))
            if self.p(0.03):
                self.personal_refunded(e)
        return self

    def choose_dest(self, e, content: bool | None, international_p=0.22) -> str:
        home = e["HOME_AIRPORT"]
        region = R.AIRPORTS[home][2]
        pool = [a for a in R.AIRPORTS if a != home]
        same = [a for a in pool if R.AIRPORTS[a][2] == region]
        cand = same if not self.p(international_p) else pool
        if content is True:
            cand = [a for a in cand if R.AIRPORTS[a][0] not in R.NO_PROGRAM_CONTENT] or cand
        elif content is False:
            cand = [a for a in pool if R.AIRPORTS[a][0] in R.NO_PROGRAM_CONTENT and R.AIRPORTS[a][2] == region] \
                or [a for a in pool if R.AIRPORTS[a][0] in R.NO_PROGRAM_CONTENT]
        return self.pick(cand)

    def trip(self, e, dep: date):
        self.seq += 1
        trip_id = f"TRIP{self.seq:07d}"
        jp = R.AIRPORTS[e["HOME_AIRPORT"]][1] == "JP"
        mode = "air" if self.p(0.86) else "ground"
        nights = self.pick([0, 1, 2, 3, 4, 5], [10, 22, 28, 20, 12, 8])
        if mode == "ground":
            nights = max(nights, 1)

        # Assign channel (planted truth).
        if jp and mode == "air" and self.p(0.75):
            channel, cause = "L5", "regional_agency"
        elif mode == "ground":
            r = self.rng.random()
            if r < 0.36:
                channel = "L2"
                cause = "content_gap" if self.p(0.3) else "loyalty"
            elif r < 0.68:
                channel = "L3"
                cause = "content_gap" if self.p(0.35) else "price"
            else:
                channel, cause = "program", None
        else:
            r = self.rng.random()
            if r < 0.10:
                channel = "L1"
                cause = self.pick(["loyalty", "last_minute", "price"], [0.4, 0.35, 0.25])
            elif nights > 0 and r < 0.47:
                channel = "L4"
                cause = "content_gap" if self.p(0.16) else ("loyalty" if self.p(0.3) else "attachment_gap")
            else:
                channel, cause = "program", None

        content = None
        if cause == "content_gap":
            content = False
        elif channel in ("program", "L1") or cause in ("loyalty", "price", "attachment_gap"):
            content = True
        dest = self.choose_dest(e, content)
        city, country, region, cur = R.AIRPORTS[dest]
        ret = dep + timedelta(days=nights)
        cabin = "J" if (haversine_km(e["HOME_AIRPORT"], dest) > 5500 and self.p(0.35)) else "Y"

        tr = {"trip_id": trip_id, "employee_id": e["EMPLOYEE_ID"], "channel": channel,
              "leak_type": channel if channel != "program" else "", "root_cause": cause or "",
              "dest_city": city, "dep_date": dep.isoformat(), "nights": nights, "true_amount": 0.0,
              "leaked_amount": 0.0, "counterfactual_cost": 0.0, "recoverable": 0, "is_decoy": 0,
              "record_ids": [], "leak_record_id": ""}
        before = len(self.truth_records)

        if channel == "L5":
            self.regional_agency_trip(e, tr, dest, dep, ret, nights, cabin)
        else:
            if mode == "air":
                if channel == "L1":
                    self.direct_air(e, tr, dest, dep, ret, cabin, cause)
                else:
                    self.program_air(e, tr, dest, dep, ret, cabin)
            if nights > 0:
                if channel in ("L2", "L3", "L4"):
                    self.leaked_hotel(e, tr, dest, dep, ret, nights, cause, ota=(channel == "L3" or (channel == "L4" and self.p(0.45) and cause != "loyalty")))
                elif dest and city not in R.NO_PROGRAM_CONTENT:
                    l9 = channel == "program" and self.p(0.075)
                    if l9:
                        tr["channel"] = tr["leak_type"] = "L9"
                        tr["root_cause"] = "rate_not_loaded"
                    self.program_hotel(e, tr, dest, dep, ret, nights, l9)
            if self.p(0.04):
                self.conference_fee(e, tr, dep, city)

        tr["record_ids"] = ";".join(r["record_id"] for r in self.truth_records[before:])
        tr["true_amount"] = round(tr["true_amount"], 2)
        tr["leaked_amount"] = round(tr["leaked_amount"], 2)
        tr["counterfactual_cost"] = round(tr["counterfactual_cost"], 2)
        self.truth_trips.append(tr)

    # --- air ---
    def pick_carrier(self, e, dest):
        region = R.AIRPORTS[e["HOME_AIRPORT"]][2]
        if e["_loyal"] and self.p(0.8):
            return e["_loyal_carrier"]
        return self.pick([c for c, v in R.AIRLINES.items() if v[3] == region])

    def ticket(self, carrier):
        return R.AIRLINES[carrier][1] + "".join(self.rng.choice(string.digits) for _ in range(10))

    def program_air(self, e, tr, dest, dep, ret, cabin):
        home = e["HOME_AIRPORT"]
        carrier = self.pick_carrier(e, dest)
        tk = self.ticket(carrier)
        fare = round(market_fare(home, dest, cabin) * (1 - PROGRAM_AIR_DISCOUNT) * self.u(0.93, 1.08), 2)
        lead = self.rng.randint(3, 35)
        bdate = dep - timedelta(days=lead)
        pnr = "".join(self.rng.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        source = "ONLINE" if self.p(0.75) else "AGENT"
        self.emit_booking(e, tr["trip_id"], pnr, "AIR", bdate, source, TICKET_NUMBER=tk,
                          VALIDATING_CARRIER=carrier, ORIGIN=home, DESTINATION=dest,
                          DEPART_DATE=dep.isoformat(), RETURN_DATE=ret.isoformat(), CABIN=cabin,
                          FARE_USD=fare, LOWEST_LOGICAL_FARE_USD=round(fare * self.u(0.92, 1.0), 2))
        hcur = R.AIRPORTS[home][3]
        local = fare / R.FX_TO_USD[hcur]
        has_ticket = self.p(0.86)
        tr["_pnr"] = pnr
        rec = self.emit_card(e, tr["trip_id"], "air", charge=bdate, amount_local=local, cur=hcur,
                             merchant=self.airline_merchant(carrier, tk if has_ticket else None),
                             mcc=R.AIRLINES[carrier][2] if self.p(0.8) else "4511",
                             city=R.AIRPORTS[home][0], country=R.AIRPORTS[home][1],
                             ticket=tk if has_ticket else "", routing=f"{home}-{dest}-{home}" if has_ticket else "",
                             carrier=carrier if has_ticket else "", cls=cabin if has_ticket else "",
                             dep=dep.isoformat() if has_ticket else "", guest=self.gds_name(e) if has_ticket else "",
                             card_amount_usd=fare if hcur == "USD" else None)
        tr["true_amount"] += rec["BILLED_AMOUNT"]
        tr["counterfactual_cost"] += rec["BILLED_AMOUNT"]
        self.emit_expense(e, tr["trip_id"], rec, "Airfare", comment=self.comment(e, None, R.AIRPORTS[dest][0]),
                          city=R.AIRPORTS[dest][0])
        # program TMC fee (decoy: travel-agency category, but it is the program's own fee)
        fee = 7.84 if source == "ONLINE" else 25.20
        frec = self.emit_card(e, tr["trip_id"], "tmc_fee", charge=bdate, amount_local=fee, cur="USD",
                              merchant=self.pick(["GBT TRAVEL SVC FEE", "GBT*TRAVEL SERVICE FEE", "GBT TRVL FEE 800"]),
                              mcc="4722", city="PHOENIX", country="US", decoy="program_tmc_fee",
                              card_amount_usd=fee)
        tr["true_amount"] += fee
        tr["counterfactual_cost"] += fee
        self.emit_expense(e, tr["trip_id"], frec, "Agency Booking Fees")
        if self.p(0.09):
            self.bag_fee(e, tr, carrier, dep, home)

    def bag_fee(self, e, tr, carrier, dep, home):
        emd = self.ticket(carrier)
        amt = self.pick([35.0, 40.0, 45.0, 70.0, 89.0, 119.0])
        merchant = self.pick([self.airline_merchant(carrier, emd), f"{R.AIRLINES[carrier][0][:12]} BAG FEE",
                              f"{R.AIRLINES[carrier][0][:10]} SEAT {emd[-5:]}"])[:25]
        rec = self.emit_card(e, tr["trip_id"], "bag_seat_fee", charge=dep, amount_local=amt, cur="USD",
                             merchant=merchant, mcc=R.AIRLINES[carrier][2], city=R.AIRPORTS[home][0],
                             country=R.AIRPORTS[home][1], ticket=emd if self.p(0.6) else "",
                             carrier=carrier, decoy="bag_seat_fee", card_amount_usd=amt)
        tr["true_amount"] += amt
        tr["counterfactual_cost"] += amt
        self.emit_expense(e, tr["trip_id"], rec, "Airline Fees")

    def direct_air(self, e, tr, dest, dep, ret, cabin, cause):
        home = e["HOME_AIRPORT"]
        carrier = e["_loyal_carrier"] if cause == "loyalty" else self.pick_carrier(e, dest)
        if cause == "loyalty":
            e["_loyal"] = True
        tk = self.ticket(carrier)
        prog = market_fare(home, dest, cabin) * (1 - PROGRAM_AIR_DISCOUNT) * self.u(0.95, 1.05)
        if cause == "price":
            fare = prog * self.u(0.86, 0.96)
            lead = self.rng.randint(5, 30)
        elif cause == "last_minute":
            fare = prog / (1 - PROGRAM_AIR_DISCOUNT) * self.u(1.15, 1.45)
            lead = self.rng.randint(0, 2)
        else:
            fare = prog / (1 - PROGRAM_AIR_DISCOUNT) * self.u(0.97, 1.12)
            lead = self.rng.randint(6, 40)
        bdate = dep - timedelta(days=lead)
        hcur = R.AIRPORTS[home][3]
        addendum = self.p(0.88)  # ~12% of airline charges arrive with no airline addendum
        rec = self.emit_card(e, tr["trip_id"], "air", charge=bdate, amount_local=fare / R.FX_TO_USD[hcur], cur=hcur,
                             merchant=self.airline_merchant(carrier, tk if addendum else None), mcc=R.AIRLINES[carrier][2],
                             city=R.AIRPORTS[home][0], country=R.AIRPORTS[home][1], ticket=tk if addendum else "",
                             routing=f"{home}-{dest}-{home}" if addendum else "", carrier=carrier if addendum else "",
                             cls=cabin if addendum else "", dep=dep.isoformat() if addendum else "",
                             guest=self.gds_name(e) if addendum else "", is_leak=True, leak_type="L1",
                             card_amount_usd=round(fare, 2) if hcur == "USD" else None)
        paid = rec["BILLED_AMOUNT"]
        tr["true_amount"] += paid
        tr["leaked_amount"] += paid
        tr["counterfactual_cost"] += round(prog, 2)
        tr["recoverable"] = 1 if paid > prog else 0   # cheaper outside: moving it in saves nothing
        tr["leak_record_id"] = rec["TRANS_ID"]
        self.emit_expense(e, tr["trip_id"], rec, "Airfare",
                          comment=self.comment(e, cause, R.AIRPORTS[dest][0], R.AIRLINES[carrier][0].title()),
                          city=R.AIRPORTS[dest][0])
        if self.p(0.09):
            self.bag_fee(e, tr, carrier, dep, home)

    # --- hotel ---
    def program_hotel(self, e, tr, dest, dep, ret, nights, l9):
        city, country, region, cur = R.AIRPORTS[dest]
        props = self.props_by_city[city]
        loyal = [p for p in props if p["CHAIN_CODE"] == e["_loyal_chain"]]
        prop = self.pick(loyal) if (loyal and e["_loyal"] and self.p(0.7)) else self.pick(props)
        neg = prop["NEGOTIATED_RATE"]
        rate = prop["BAR_RATE_EST"] * self.u(0.97, 1.06) if l9 else neg
        rate = round(rate, 0 if cur in ("JPY", "KRW", "INR") else 2)
        pnr = tr.get("_pnr") or "".join(self.rng.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        bdate = dep - timedelta(days=self.rng.randint(2, 30))
        seg = self.emit_booking(e, tr["trip_id"], pnr, "HOTEL", bdate, "ONLINE", HOTEL_CHAIN=prop["CHAIN_CODE"],
                                PROPERTY_ID=prop["PROPERTY_ID"], PROPERTY_NAME=prop["PROPERTY_NAME"], CITY=city,
                                CHECK_IN=dep.isoformat(), CHECK_OUT=ret.isoformat(),
                                RATE_CODE=self.pick(["BAR", "RAC", "AAA"]) if l9 else prop["RATE_CODE"],
                                NEGOTIATED_FLAG="N" if l9 else "Y", NIGHTLY_RATE=rate, CURRENCY=cur)
        tax = R.HOTEL_TAX[country]
        room = nights * rate * (1 + tax)
        incidentals_on_folio = self.u(10, 80) / R.FX_TO_USD[cur] if self.p(0.25) else 0.0
        brand = R.CHAINS[prop["CHAIN_CODE"]][0]
        mangled = self.p(0.10)
        chain_code = "" if (mangled or self.p(0.12)) else prop["CHAIN_CODE"]
        rec = self.emit_card(e, tr["trip_id"], "hotel", charge=ret, amount_local=room + incidentals_on_folio, cur=cur,
                             merchant=self.hotel_merchant(brand, city, prop["PROPERTY_NAME"], mangled=mangled),
                             mcc="7011" if mangled else R.CHAINS[prop["CHAIN_CODE"]][2], city=city, country=country,
                             chain=chain_code, guest=self.gds_name(e), arr=dep.isoformat(), dpt=ret.isoformat(),
                             nights=nights, rate=rate, folio=self.nid("F", 7),
                             decoy="program_supplier_name_variant" if mangled else "")
        paid = rec["BILLED_AMOUNT"]
        tr["true_amount"] += paid
        cf = nights * neg * (1 + tax) * self.card_fx(cur) + incidentals_on_folio * R.FX_TO_USD[cur]
        tr["counterfactual_cost"] += cf
        if l9:
            tr["recoverable"] = 1
            tr["leak_record_id"] = seg["SEG_ID"]
            tr["_l9_paid"] = paid
            tr["_l9_cf"] = cf
            for t in reversed(self.truth_records):
                if t["record_id"] == seg["SEG_ID"]:
                    t["is_leak"], t["leak_type"] = 1, "L9"
                    break
        self.emit_expense(e, tr["trip_id"], rec, "Hotel", comment=self.comment(e, None, city), city=city,
                          start=dep.isoformat(), end=ret.isoformat())
        if self.p(0.12):  # separate incidental charge at the same hotel (decoy)
            amt_usd = round(self.u(14, 95), 2)
            irec = self.emit_card(e, tr["trip_id"], "hotel_incidental", charge=dep + timedelta(days=self.rng.randint(0, max(0, nights - 1))),
                                  amount_local=amt_usd / R.FX_TO_USD[cur], cur=cur,
                                  merchant=self.hotel_merchant(brand, city, prop["PROPERTY_NAME"]),
                                  mcc=R.CHAINS[prop["CHAIN_CODE"]][2], city=city, country=country,
                                  chain=prop["CHAIN_CODE"] if self.p(0.6) else "", decoy="hotel_incidental")
            tr["true_amount"] += irec["BILLED_AMOUNT"]
            tr["counterfactual_cost"] += irec["BILLED_AMOUNT"]
            self.emit_expense(e, tr["trip_id"], irec, self.pick(["Hotel Incidentals", "Parking", "Meals"]), city=city)

    def leaked_hotel(self, e, tr, dest, dep, ret, nights, cause, ota: bool):
        city, country, region, cur = R.AIRPORTS[dest]
        props = self.props_by_city.get(city, [])
        tax = R.HOTEL_TAX[country]
        bar = R.CITY_BAR_USD[city] * self.u(0.92, 1.18)
        if cause == "loyalty":
            chain = e["_loyal_chain"]
            e["_loyal"] = True
        else:
            chain = self.pick(list(R.CHAINS))
        same = [p for p in props if p["CHAIN_CODE"] == chain]
        prop = self.pick(same) if same and self.p(0.6) else None
        neg_usd = (prop["NEGOTIATED_RATE"] * R.FX_TO_USD[cur]) if prop else (
            sum(p["NEGOTIATED_RATE"] for p in props) / len(props) * R.FX_TO_USD[cur] if props else None)
        if cause == "price" and neg_usd:
            nightly_usd = neg_usd * self.u(0.90, 0.98)
        elif cause == "loyalty":
            nightly_usd = bar * self.u(0.90, 0.95)   # member rate
        else:
            nightly_usd = bar
        nightly_local = nightly_usd / R.FX_TO_USD[cur]
        total_local = nights * nightly_local * (1 + tax)
        brand = R.CHAINS[chain][0]
        pname = prop["PROPERTY_NAME"] if prop else f"{brand} {city} {self.pick(['Midtown', 'Station', 'Harbour', 'Parkside', 'West'])}"
        lt = tr["leak_type"]
        if ota:
            ota_key = self.pick(list(R.OTAS), [5, 4, 2, 1 if region != "APAC" else 4])
            m, mcity, mcc = self.ota_merchant(ota_key)
            bdate = dep - timedelta(days=self.rng.randint(1, 25))
            rec = self.emit_card(e, tr["trip_id"], "hotel", charge=bdate, amount_local=total_local, cur=cur,
                                 merchant=m, mcc=mcc, city=mcity, country="US" if mcity in ("BELLEVUE", "SEATTLE", "DALLAS") else "NL",
                                 is_leak=True, leak_type=lt, post_lag=self.rng.randint(1, 3))
            vendor = f"{R.OTAS[ota_key]} - {pname}" if self.p(0.6) else R.OTAS[ota_key]
        else:
            prepaid = self.p(0.25)
            charge = (dep - timedelta(days=self.rng.randint(3, 20))) if prepaid else ret
            merchant = (f"{brand.upper().replace(' ', '')}.COM ADV PURCH"[:25] if prepaid
                        else self.hotel_merchant(brand, city, pname))
            rec = self.emit_card(e, tr["trip_id"], "hotel", charge=charge, amount_local=total_local, cur=cur,
                                 merchant=merchant, mcc=R.CHAINS[chain][2], city=city, country=country,
                                 chain=chain if self.p(0.85) else "", guest="" if prepaid else self.gds_name(e),
                                 arr="" if prepaid else dep.isoformat(), dpt="" if prepaid else ret.isoformat(),
                                 nights="" if prepaid else nights,
                                 rate="" if prepaid else round(nightly_local, 2), folio="" if prepaid else self.nid("F", 7),
                                 is_leak=True, leak_type=lt)
            vendor = None
        paid = rec["BILLED_AMOUNT"]
        tr["true_amount"] += paid
        tr["leaked_amount"] += paid
        if cause == "content_gap" or neg_usd is None:
            cf = paid
            recoverable = 0
        else:
            cf = nights * (prop["NEGOTIATED_RATE"] * R.FX_TO_USD[cur] if prop else neg_usd) * (1 + tax)
            # loyalty stay at a chain with no preferred property in that city cannot be recaptured
            recoverable = 0 if (cause == "loyalty" and not same) else 1
            if paid <= cf:
                recoverable = 0   # cheaper outside: moving it in saves nothing
        tr["counterfactual_cost"] += cf
        tr["recoverable"] = recoverable
        tr["leak_record_id"] = rec["TRANS_ID"]
        self.emit_expense(e, tr["trip_id"], rec, "Hotel", comment=self.comment(e, cause, city, brand + " " + R.CHAINS[chain][3]),
                          city=city, start=dep.isoformat(), end=ret.isoformat(), vendor=vendor)

    # --- regional agency (L5) ---
    def regional_agency_trip(self, e, tr, dest, dep, ret, nights, cabin):
        home = e["HOME_AIRPORT"]
        city, country, region, cur = R.AIRPORTS[dest]
        inv = f"KBT-{dep.year}-{self.rng.randrange(10000, 99999)}"
        carrier = "JL" if self.p(0.8) else self.pick_carrier(e, dest)
        tk = self.ticket(carrier)
        fare_usd = market_fare(home, dest, cabin) * self.u(0.97, 1.10)
        prog_fare = market_fare(home, dest, cabin) * (1 - PROGRAM_AIR_DISCOUNT)
        lines = []
        idate = dep - timedelta(days=self.rng.randint(4, 21))
        traveler = self.plain_name(e)
        staff = e["EMPLOYEE_ID"] if self.p(0.6) else ""
        jpy = lambda usd: round(usd / R.FX_TO_USD["JPY"], -1)
        lines.append(("AIR", f"{carrier} {self.rng.randrange(1, 999):04d} {home}-{dest} {dep.strftime('%d%b').upper()} {cabin}",
                      jpy(fare_usd), tk, prog_fare))
        if nights > 0:
            props = self.props_by_city.get(city, [])
            neg = (sum(p["NEGOTIATED_RATE"] for p in props) / len(props) * R.FX_TO_USD[cur]) if props else None
            bar = R.CITY_BAR_USD[city] * self.u(0.95, 1.15)
            ch = self.pick(list(R.CHAINS))
            h_usd = nights * bar * (1 + R.HOTEL_TAX[country])
            lines.append(("HOTEL", f"{R.CHAINS[ch][0].upper()} {city.upper()} {nights}N {dep.strftime('%d')}-{ret.strftime('%d%b').upper()}",
                          jpy(h_usd), "", (nights * neg * (1 + R.HOTEL_TAX[country])) if neg else h_usd))
        lines.append(("FEE", "SERVICE FEE / 手数料", 3300.0, "", 3300.0 * R.FX_TO_USD["JPY"]))
        total_jpy = sum(l[2] for l in lines)
        for i, (svc, desc, amt, tkt, _) in enumerate(lines, 1):
            rid = f"{inv}-{i}"
            self.invoices.append({"INVOICE_LINE_ID": rid, "INVOICE_NO": inv, "INVOICE_DATE": idate.isoformat(),
                                  "AGENCY": R.REGIONAL_AGENCY, "TRAVELER": traveler, "STAFF_NO": staff,
                                  "SERVICE": svc, "DESCRIPTION": desc, "TICKET_NO": tkt, "AMOUNT": amt,
                                  "CURRENCY": "JPY", "TRAVEL_DATE": dep.isoformat(), "CITY": city if svc != "FEE" else ""})
            self.truth_records.append({"record_id": rid, "source": "invoice", "trip_id": tr["trip_id"], "role": svc.lower(),
                                       "is_leak": 0, "leak_type": "", "is_decoy": 0, "decoy_type": "",
                                       "amount_usd": round(amt * R.FX_TO_USD["JPY"], 2)})
        rec = self.emit_card(e, tr["trip_id"], "agency_charge", charge=idate, amount_local=total_jpy, cur="JPY",
                             merchant=self.pick(["KAITO BIZ TRAVEL TOKYO", "KAITO BUSINESS TRAVEL", "KBT TRAVEL TOKYO 03"]),
                             mcc="4722", city="TOKYO", country="JP", is_leak=True, leak_type="L5")
        paid = rec["BILLED_AMOUNT"]
        tr["true_amount"] += paid
        tr["leaked_amount"] += paid
        tr["counterfactual_cost"] += sum(l[4] for l in lines)
        tr["recoverable"] = 1 if paid > sum(l[4] for l in lines) else 0
        tr["leak_record_id"] = rec["TRANS_ID"]
        self.emit_expense(e, tr["trip_id"], rec, "Travel Agency", comment=self.comment(e, "regional_agency", city),
                          city=city, start=dep.isoformat(), end=ret.isoformat(), vendor=R.REGIONAL_AGENCY)

    # --- decoys ---
    def conference_fee(self, e, tr, dep, city):
        conf = self.pick(["CVENT* DEVSUMMIT 2026", "CVENT*CLOUDCON REG", "EVENTBRITE/SALES KICKOFF",
                          "REGONLINE*DATA EXPO", "SXSW REGISTRATION"])
        amt = round(self.u(299, 1495), 2)
        rec = self.emit_card(e, tr["trip_id"], "conference_fee", charge=dep - timedelta(days=self.rng.randint(10, 60)),
                             amount_local=amt, cur="USD", merchant=conf, mcc=self.pick(["8699", "7399", "4722"], [4, 4, 2]),
                             city=city, country=next((v[1] for v in R.AIRPORTS.values() if v[0] == city), "US"), decoy="conference_fee", card_amount_usd=amt)
        self.emit_expense(e, tr["trip_id"], rec, "Conference/Seminar Fees", comment=f"registration {city}")

    def personal_refunded(self, e):
        self.seq += 1
        trip_id = f"TRIP{self.seq:07d}"
        before = len(self.truth_records)
        home = e["HOME_AIRPORT"]
        dest = self.choose_dest(e, None, 0.4)
        carrier = self.pick_carrier(e, dest)
        tk = self.ticket(carrier)
        dep = self.start + timedelta(days=self.rng.randrange(0, 300))
        fare = round(market_fare(home, dest, "Y") * self.u(0.9, 1.2), 2)
        cur = R.AIRPORTS[home][3]
        rec = self.emit_card(e, trip_id, "personal_air", charge=dep - timedelta(days=20), amount_local=fare / R.FX_TO_USD[cur],
                             cur=cur, merchant=self.airline_merchant(carrier, tk), mcc=R.AIRLINES[carrier][2],
                             city=R.AIRPORTS[home][0], country=R.AIRPORTS[home][1], ticket=tk,
                             routing=f"{home}-{dest}-{home}", carrier=carrier, cls="Y", dep=dep.isoformat(),
                             guest=self.gds_name(e), decoy="personal_refunded")
        self.emit_card(e, trip_id, "personal_refund", charge=dep - timedelta(days=self.rng.randint(2, 15)),
                       amount_local=-rec["LOCAL_AMOUNT"], cur=cur, merchant=rec["SE_NAME"], mcc=rec["MCC"],
                       city=rec["SE_CITY"].title(), country=rec["SE_COUNTRY"], ticket=tk, carrier=carrier,
                       decoy="personal_refunded", card_amount_usd=-rec["BILLED_AMOUNT"])
        self.truth_trips.append({"trip_id": trip_id, "employee_id": e["EMPLOYEE_ID"], "channel": "personal",
                                 "leak_type": "", "root_cause": "", "dest_city": R.AIRPORTS[dest][0],
                                 "dep_date": dep.isoformat(), "nights": 0, "true_amount": 0.0, "leaked_amount": 0.0,
                                 "counterfactual_cost": 0.0, "recoverable": 0, "is_decoy": 1,
                                 "record_ids": ";".join(r["record_id"] for r in self.truth_records[before:]),
                                 "leak_record_id": ""})

    # ---------- output ----------
    def write(self, out: Path):
        raw, truth = out / "raw", out / "truth"
        raw.mkdir(parents=True, exist_ok=True)
        truth.mkdir(parents=True, exist_ok=True)

        def dump(path, rows, cols=None):
            cols = cols or list(rows[0].keys())
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)

        emp_cols = ["EMPLOYEE_ID", "FIRST_NAME", "LAST_NAME", "EMAIL", "CARD_ACCOUNT_NO", "REGION",
                    "HOME_AIRPORT", "COST_CENTER", "LINE_OF_BUSINESS"]
        dump(raw / "hr_directory.csv", self.employees, emp_cols)
        self.rng.shuffle(self.card)
        self.rng.shuffle(self.expense)
        dump(raw / "card_transactions.csv", sorted(self.card, key=lambda r: r["POST_DATE"]))
        dump(raw / "expense_entries.csv", sorted(self.expense, key=lambda r: r["TransactionDate"] or ""))
        dump(raw / "program_bookings.csv", self.bookings)
        dump(raw / "regional_agency_invoices.csv", self.invoices)
        dump(raw / "hotel_program.csv", self.hotel_program)
        for t in self.truth_trips:
            for k in [k for k in t if k.startswith("_")]:
                del t[k]
        dump(truth / "ground_truth.csv", self.truth_trips)
        dump(truth / "record_truth.csv", self.truth_records)
        return {
            "employees": len(self.employees), "card": len(self.card), "expense": len(self.expense),
            "bookings": len(self.bookings), "invoices": len(self.invoices), "trips": len(self.truth_trips),
        }


def leak_mix(truth_rows):
    """Share of hotel / air spend that is leaked, from planted truth (for README sanity)."""
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--travelers", type=int, default=SIM["travelers"])
    ap.add_argument("--seed", type=int, default=SIM["seed"])
    ap.add_argument("--run", default="default")
    a = ap.parse_args(argv)
    sim = Sim(a.seed, a.travelers, SIM["start"], SIM["end"], SIM["trips_per_traveler"]).run()
    stats = sim.write(data_dir(a.run))
    print(json.dumps(stats))


if __name__ == "__main__":
    main()
