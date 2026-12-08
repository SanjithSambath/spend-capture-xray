# Spend-Capture X-Ray

Finds the corporate travel spend that is bought outside the managed travel program, sizes what it
costs, explains why each leak happened, and proposes fixes a person can approve.

**All data here is synthetic.** "AgentMail" is a synthetic 4,000-traveler
client generated with planted ground truth. No real company, traveler or card appears anywhere.

## The problem

In a non-mandated travel program, employees can book anywhere. A large share of trips go through the
managed program; the rest go to airline apps, hotel sites, online travel agencies and local agencies.
Every leaked booking misses the negotiated rate, drops out of the volume used in the next supplier
negotiation, and leaves a traveler the company can't see. Card, expense, agency and invoice feeds rarely
meet in one place, so nobody can say exactly where the money goes or why.

## Three numbers from this run

Synthetic client, 4,000 traveling employees, 2025-12-01 to 2026-11-30, pipeline v1:

| | |
|---|---|
| Travel spend outside the program | **$6.84M of $20.53M** (33.3%) |
| Recoverable spend (could move into the program) | **$4.89M** |
| Recoverable savings (range) | **$409K–$999K** (base $670K) |

Top leaks:

1. **Program flights with the hotel booked elsewhere** · $198K–$468K recoverable savings · 2,951 bookings. Fix: Offer a program hotel at the moment a flight is booked, and remind travelers who have a program flight but no hotel three days before departure.
2. **Japan-based travelers book through a local agency** · $78K–$221K recoverable savings · 751 bookings. Fix: Move the Japan office onto the global program: give travelers there program access with local-language support, or onboard Kaito Business Travel as a program partner that books at program fares and reports its bookings.
3. **Last-minute tickets bought direct from the airline** · $58K–$115K recoverable savings · 426 bookings. Fix: Make urgent booking through the program faster than going direct: a 24-hour agent line and mobile booking, with approval after the fact for trips inside 48 hours.
4. **Program hotels booked without the negotiated rate** · $37K–$90K recoverable savings · 557 bookings. Fix: Audit rate loading at the affected program hotels, starting with Seattle, Zurich, Boston, London and Paris, and correct the rate codes so the negotiated rate shows first in the booking tool.
5. **Frequent flyers booking their preferred airline direct** · $19K–$54K recoverable savings · 505 bookings. Fix: Tell frequent flyers that program tickets earn the same miles and status credit, add their loyalty numbers to their program profiles, and check that the booking tool shows the airlines' own direct fares.

## Architecture

```mermaid
flowchart LR
  A[Card feed<br/>Amex-style] --> G
  B[Expense entries<br/>Concur-style] --> G
  C[Program bookings<br/>TMC] --> G
  D[Regional agency<br/>invoices] --> G
  G[Privacy gate<br/>HMAC IDs, drop names,<br/>scrub free text] --> N[Normalize merchants<br/>rules → cache → small model]
  N --> P{Per traveler, in parallel}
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

| Metric | v0 | v1 |
|---|---:|---:|
| Leak detection precision (decoys count as negatives) | 100.0% | **100.0%** |
| Leak detection recall | 95.9% | **97.8%** |
| F1 | 97.9% | **98.9%** |
| Decoys flagged | 3 of 16,304 | 3 of 16,304 |
| Leak type accuracy | 99.3% | **99.3%** |
| Root-cause accuracy | 94.3% | **94.4%** |
| Leaked-spend error | -6.5% | **-1.8%** |
| Recoverable-spend error | -5.2% | **+1.7%** |
| Savings (price-gap) error | -1.3% | **-1.5%** |
| Record linking precision / recall | 100.0% / 96.8% | 100.0% / 96.8% |
| Merchant normalization accuracy | 100.0% | **100.0%** |
| Personal data found in model prompts | 0 in 227 prompts | 0 in 227 prompts |

| Leak type | Planted | Recall v0 | Recall v1 |
|---|---:|---:|---:|
| L1 Air booked direct with the airline | 1,398 | 86.2% | 86.2% |
| L2 Hotel booked on the brand's site | 858 | 96.0% | 96.0% |
| L3 Hotel booked through an OTA | 754 | 97.0% | 97.0% |
| L4 Program flight, hotel booked elsewhere | 4,471 | 99.9% | 99.9% |
| L5 Booked through a regional agency | 751 | 77.4% | 100.0% |
| L9 Program hotel without the negotiated rate | 557 | 100.0% | 100.0% |

**What changed in v1.** v0's biggest miss: the regional agency's invoice names the traveler (often family name first, no staff number), the name matched several employees, so the invoice never joined a traveler and its card charge was treated as an agency fee. Fix: Regional-agency charges on the card feed are flagged as leaks even when the agency's invoice can't be tied to a traveler, and invoice traveler names that collide across the company are narrowed to employees based in the agency's country.

Known weak spots:
- Air booked direct with the airline: 86.2% found. Misses are direct tickets whose card line arrives without the airline addendum (no ticket number or route), so they look like airline fees.
- Hotel booked on the brand's site: 96.0% found. Misses are hotel stays whose card line can't be placed in a city and dates.
- Hotel booked through an OTA: 97.0% found. Misses are OTA charges with no expense entry to give city and dates.
- Root cause: 94.4% right. The most common miss is "Loyalty status / member rate" read as "Hotel not attached to the program flight" (367 bookings), where neither the records nor the comment say why.
- 3 of 16,304 non-booking charges (fees, incidentals, refunds) wrongly flagged.

Model use this run: 0 calls, 48 cache hits, $0.00 spent (mode: cache-only).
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
  the negotiated rate. Savings = max(0, paid − in-program price) × realization (50% /
  65% / 80%), in-program price ±5%.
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
uv run python -m xray.simulate                 # generate the synthetic client (4,000 travelers)
uv run python -m xray.pipeline --export        # v0 and v1, evals, writes site/data
uv run python server.py                        # http://localhost:8765 · "Run" starts a live run
uv run python -m unittest discover tests       # privacy tests
```

Model calls need `ANTHROPIC_API_KEY` (or `.env`); without one the pipeline uses its deterministic
fallbacks and the cache in `cache/llm_cache.jsonl`. Spend is capped at $20 per run.
