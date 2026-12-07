"""Regenerate README.md from the latest exported run (site/data/run.json).

Every number in the README comes from that run; nothing is typed by hand.
    uv run python scripts/make_readme.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "site" / "data" / "run.json").read_text())


def money(v):
    a = abs(v)
    if a >= 1e6:
        return f"${v / 1e6:.2f}M"
    if a >= 1e3:
        return f"${v / 1e3:.0f}K"
    return f"${v:,.0f}"


def pct(v, d=1):
    return f"{v * 100:.{d}f}%"


def err(v):
    return ("+" if v >= 0 else "") + pct(v)


m, h = R["meta"], R["headline"]
v0, v1 = R["evals"]["v0"]["summary"], R["evals"]["v1"]["summary"]
rows = [
    ("Leak detection precision (decoys count as negatives)", "precision", pct),
    ("Leak detection recall", "recall", pct),
    ("F1", "f1", pct),
    ("Decoys flagged", "decoys_flagged", lambda v, s=None: f"{v}"),
    ("Leak type accuracy", "leak_type_accuracy", pct),
    ("Root-cause accuracy", "root_cause_accuracy", pct),
    ("Leaked-spend error", "leaked_spend_error", err),
    ("Recoverable-spend error", "recoverable_spend_error", err),
    ("Savings (price-gap) error", "savings_gap_error", err),
    ("Record linking precision / recall", None, None),
    ("Merchant normalization accuracy", "merchant_accuracy", pct),
    ("Personal data found in model prompts", "pii_in_prompts", lambda v: f"{v}"),
]
table = ["| Metric | v0 | v1 |", "|---|---:|---:|"]
for label, k, f in rows:
    if k is None:
        table.append(f"| {label} | {pct(v0['link_precision'])} / {pct(v0['link_recall'])} | "
                     f"{pct(v1['link_precision'])} / {pct(v1['link_recall'])} |")
    elif k == "decoys_flagged":
        table.append(f"| {label} | {v0[k]} of {v0['decoys_total']:,} | {v1[k]} of {v1['decoys_total']:,} |")
    elif k == "pii_in_prompts":
        table.append(f"| {label} | {v0[k]} in {v0['prompts_checked']} prompts | {v1[k]} in {v1['prompts_checked']} prompts |")
    else:
        table.append(f"| {label} | {f(v0[k])} | **{f(v1[k])}** |")
per_type = ["| Leak type | Planted | Recall v0 | Recall v1 |", "|---|---:|---:|---:|"]
pt0 = {r["type"]: r for r in R["evals"]["v0"]["per_type"]}
for r in R["evals"]["v1"]["per_type"]:
    per_type.append(f"| {r['type']} {R['labels']['leak_types'][r['type']]} | {r['truth']:,} | "
                    f"{pct(pt0[r['type']]['recall'])} | {pct(r['recall'])} |")
llm = m["llm"]
c = m["counts"]
top = "\n".join(f"{i + 1}. **{cl['title']}** · {money(cl['savings']['low'])}–{money(cl['savings']['high'])} "
                f"recoverable savings · {cl['n']:,} bookings. Fix: {cl['fix']}"
                for i, cl in enumerate(R["clusters"][:5]))

README = f"""# Spend-Capture X-Ray

Finds the corporate travel spend that is bought outside the managed travel program, sizes what it
costs, explains why each leak happened, and proposes fixes a person can approve.

**All data here is synthetic.** "{m['client']['name']}" is a fictional {m['client']['employees']:,}-person
client generated with planted ground truth. No real company, traveler or card appears anywhere.

## The problem

In a non-mandated travel program, employees can book anywhere. A large share of trips go through the
managed program; the rest go to airline apps, hotel sites, online travel agencies and local agencies.
Every leaked booking misses the negotiated rate, drops out of the volume used in the next supplier
negotiation, and leaves a traveler the company can't see. Card, expense, agency and invoice feeds rarely
meet in one place, so nobody can say exactly where the money goes or why.

## Three numbers from this run

Synthetic client, {m['travelers']:,} traveling employees, {m['period'][0]} to {m['period'][1]}, pipeline v{m['version']}:

| | |
|---|---|
| Travel spend outside the program | **{money(h['outside_spend'])} of {money(h['total_spend'])}** ({pct(h['outside_share'])}) |
| Recoverable spend (could move into the program) | **{money(h['recoverable_spend'])}** |
| Recoverable savings (range) | **{money(h['savings']['low'])}–{money(h['savings']['high'])}** (base {money(h['savings']['base'])}) |

Top leaks:

{top}

## Architecture

```mermaid
flowchart LR
  A[Card feed<br/>Amex-style] --> G
  B[Expense entries<br/>Concur-style] --> G
  C[Program bookings<br/>TMC] --> G
  D[Regional agency<br/>invoices] --> G
  G[Privacy gate<br/>HMAC IDs, drop names,<br/>scrub free text] --> N[Normalize merchants<br/>rules → cache → small model]
  N --> P{{Per traveler, in parallel}}
  P --> L[Match records<br/>keys first, fuzzy second,<br/>model picks from candidates]
  L --> T[Rebuild trips<br/>anchor on flights]
  T --> S[Detect + size leaks<br/>in code]
  S --> RC[Root cause<br/>rules; model reads comments<br/>only when signals disagree]
  RC --> X[Explain + propose fixes<br/>model, cites record IDs]
  X --> UI[X-Ray UI<br/>every number clicks through]
  S --> E[Evals vs planted truth]
```

**Code computes every dollar; models only read messy text and explain.**

## Evals (v0 → v1)

Scored against the hidden ground truth: each synthetic trip records its true channel, leak type, root cause,
amount, in-program price, recoverable flag and decoy flag.

{chr(10).join(table)}

{chr(10).join(per_type)}

**What changed in v1.** v0's biggest miss: {m['version_notes']['miss']} Fix: {m['version_notes']['1']}

Known weak spots:
{chr(10).join('- ' + w for w in m['weak_spots'])}

Model use this run: {llm['calls']} calls, {llm['cache_hits']} cache hits, ${llm['spend_usd']:.2f} spent (mode: {llm['mode']}).
Every prompt is checked for personal data before it is sent or looked up; the test suite asserts none gets through.

## How it works

- **Synthetic client** (`xray/simulate.py`). Employees take trips that emit records into four feeds: card
  transactions (Amex-style fields, real card category codes, 13-digit tickets with real airline prefixes,
  hotel chain codes), Concur-style expense entries, program bookings, and one regional agency's invoices.
  Messy merchant strings, posting lags, several currencies, name variants, missing addenda. Six planted leak
  types and six decoy types that must not be flagged.
- **Privacy gate** (`xray/privacy.py`). Employee and card IDs become HMAC tokens; names are dropped; agency
  invoices that only carry a name are resolved to a token locally; free text is scrubbed. No raw personal or
  payment data can reach a prompt (`tests/test_privacy.py`).
- **Normalize** (`xray/normalize.py`). Rules on category codes, chain codes, ticket prefixes and known
  patterns; a small model with strict JSON on the residual descriptors; everything cached.
- **Match** (`xray/core.py`). Ticket number, card transaction ID, then traveler + dates + amount; hotel
  charges scored on city, dates, chain and amount; unclear cases go to the model as "pick one of these
  candidates".
- **Rebuild trips.** Flights anchor trips; stays and other lines attach by city and dates.
- **Detect and size** (code). Off-program flights and stays, regional-agency charges, program hotels without
  the negotiated rate. Savings = max(0, paid − in-program price) × realization ({pct(m['assumptions']['realization']['low'], 0)} /
  {pct(m['assumptions']['realization']['base'], 0)} / {pct(m['assumptions']['realization']['high'], 0)}), in-program price ±5%.
  Content-gap markets and loyalty stays at non-preferred chains are not recoverable.
- **Explain** (`xray/reason.py`). Rules settle root cause where the data does; the small model reads the
  scrubbed comment where it doesn't. A larger model writes the root cause, explanation and fix for the top 20
  leak clusters, citing record IDs (citations are checked against the evidence it was given).
- **Run in parallel.** Travelers are sharded across worker processes; model calls run on a thread pool;
  every stage emits progress events the UI shows live.

## Honest limits

- The client, every record and the leak mix are synthetic. The planted mix (~45% of hotel spend and ~12% of
  air spend outside the program) is a design assumption loosely anchored to published surveys, not a
  measurement of any company.
- Synthetic feeds are cleaner than real exports, so precision and recall here overstate what a first pass
  on real data would get. The numbers show the pipeline works against known truth, not what anyone is losing.
- Realization (65% base) and the ±5% price band are assumptions. Event room blocks, guest travel, rail and
  unused credits are not modeled yet.

## How this scales / what I'd do in week 1 on site

- **Real feeds.** Adapters for the client's card files (KR-1025 / GL1025, VCF, CDF3), expense extracts and
  agency reporting, under a data agreement; replace synthetic reference data with the client's hotel program
  and contract fares.
- **More leak types.** Event room blocks, guest and candidate travel, rail, duplicate bookings, unused ticket
  credits.
- **Matching at scale.** Splink (Fellegi-Sunter on DuckDB) for probabilistic linking, with the model
  cascade only on the uncertain band; calibrate thresholds on hand labels.
- **Async agents.** Run the per-traveler fan-out on Modal and orchestrate with the OpenAI Agents API (or
  Temporal), with the pipeline stages as tools.
- **Evals from humans.** Every approve / edit / reject in the fix queue becomes a regression case; calibrate an
  explanation grader against human labels before trusting it.

## Run it

```bash
uv sync
uv run python -m xray.simulate                 # generate the synthetic client ({m['travelers']:,} travelers)
uv run python -m xray.pipeline --export        # v0 and v1, evals, writes site/data
uv run python server.py                        # http://localhost:8765 · "Run" starts a live run
uv run python -m unittest discover tests       # privacy tests
```

Model calls need `ANTHROPIC_API_KEY` (or `.env`); without one the pipeline uses its deterministic
fallbacks and the cache in `cache/llm_cache.jsonl`. Spend is capped at $20 per run.
"""
(ROOT / "README.md").write_text(README)
print("README.md written")
