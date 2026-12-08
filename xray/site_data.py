"""Split the exported run into small files so the site loads fast.

Reads the full leaks / records / trips export and writes:
  summary.json        monthly outside-program spend by category (overview chart)
  leaks_index.json    one compact row per flagged booking (tables, filters)
  leak/NN.json        full booking + rebuilt trip + its records, sharded by booking id
  rec/NN.json         every exported record, sharded by record id
Nothing here computes a new figure; it only regroups the run's own data.

    uv run python -m xray.site_data      # re-split site/data in place
"""
from __future__ import annotations

import json
import shutil
from collections import defaultdict
from datetime import date
from pathlib import Path

from .config import ROOT

SHARDS = 64
INDEX_COLS = ["id", "type", "date", "city", "vendor", "root_cause", "cause_method", "paid", "cf",
              "s_low", "s_base", "s_high", "in_program", "recoverable", "leaked", "recoverable_spend",
              "region", "lob", "category", "emp"]


def shard(rid: str) -> str:
    """Must match shard() in site/app.js."""
    h = 0
    for ch in rid:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return f"{h % SHARDS:02d}"


def _months(start: str, end: str):
    d = date.fromisoformat(start).replace(day=1)
    e = date.fromisoformat(end)
    out = []
    while d <= e:
        out.append(d.isoformat()[:7])
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return out


def split(leaks, records, trips, period, site: Path):
    dump = lambda p, obj: p.write_text(json.dumps(obj, default=str, separators=(",", ":")))
    # monthly chart
    months = _months(*period)
    cats = ["hotel", "air", "travel_agency"]
    series = {c: [0.0] * len(months) for c in cats}
    pos = {m: i for i, m in enumerate(months)}
    for u in leaks:
        i = pos.get((u.get("date") or "")[:7])
        if i is not None and u["leaked"]:
            series[u["category"] if u["category"] in cats else "hotel"][i] += u["leaked"]
    last = max((u.get("date") or "" for u in leaks), default="")
    dump(site / "summary.json", {"months": months, "last_date": last,
                                 **{c: [round(v, 2) for v in s] for c, s in series.items()}})

    # compact index
    rows = []
    for u in leaks:
        sv = u["savings"]
        rows.append([u["id"], u["type"], u["date"], u["city"], u["vendor"], u["root_cause"], u.get("cause_method"),
                     u["paid"], u["cf"], sv["low"], sv["base"], sv["high"], int(bool(u["in_program"])),
                     int(bool(u["recoverable"])), u["leaked"], u["recoverable_spend"], u["region"], u["lob"],
                     u["category"], u["emp"]])
    dump(site / "leaks_index.json", {"cols": INDEX_COLS, "rows": rows})

    # per-booking bundles
    for d in ("leak", "rec"):
        shutil.rmtree(site / d, ignore_errors=True)
        (site / d).mkdir()
    bundles = defaultdict(dict)
    for u in leaks:
        t = trips.get(u["trip"])
        ids = set(u["records"])
        if t:
            for x in t["legs"] + t["stays"]:
                ids.update(x["records"])
        bundles[shard(u["id"])][u["id"]] = {"leak": u, "trip": t, "records": {i: records[i] for i in ids if i in records}}
    for s, b in bundles.items():
        dump(site / "leak" / f"{s}.json", b)
    recs = defaultdict(dict)
    for i, r in records.items():
        recs[shard(i)][i] = r
    for s, b in recs.items():
        dump(site / "rec" / f"{s}.json", b)
    for name in ("leaks.json", "records.json", "trips.json"):
        (site / name).unlink(missing_ok=True)


def main():
    site = ROOT / "site" / "data"
    run = json.loads((site / "run.json").read_text())
    leaks = json.loads((site / "leaks.json").read_text())
    records = json.loads((site / "records.json").read_text())
    trips = json.loads((site / "trips.json").read_text())
    split(leaks, records, trips, run["meta"]["period"], site)
    print("site data split")


if __name__ == "__main__":
    main()
