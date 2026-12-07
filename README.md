# Spend-Capture X-Ray

Finds the corporate travel spend that is bought outside the managed travel program, sizes what it
costs, explains why each leak happened, and proposes fixes a person can approve.

**All data here is synthetic.** "AgentMail" is a fictional 60,000-person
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
| Recoverable spend (could move into the program) | **$5.34M** |
| Recoverable savings (range) | **$409K–$1.00M** (base $670K) |

Top leaks:

1. **Program flights without a program hotel** · $198K–$468K recoverable savings · 2,950 bookings. Fix: Prompt for a program hotel at flight booking and send a post-booking nudge (all regions).
2. **Japan books through a local agency** · $78K–$221K recoverable savings · 751 bookings. Fix: Consolidate Japan onto the global program: route the local agency's bookings through the program or onboard it as a partner.
3. **Last-minute tickets bought direct** · $58K–$115K recoverable savings · 426 bookings. Fix: Speed up last-minute booking for all teams: mobile booking and a 24h agent line.
4. **Marriott loyalty bookings outside the program** · $5K–$14K recoverable savings · 267 bookings. Fix: Make Marriott bookable in the program with loyalty points and member benefits, and tell travelers.
5. **Hilton loyalty bookings outside the program** · $5K–$13K recoverable savings · 310 bookings. Fix: Make Hilton bookable in the program with loyalty points and member benefits, and tell travelers.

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
| Recoverable-spend error | -4.6% | **+1.7%** |
| Savings (price-gap) error | -1.2% | **-1.4%** |
| Record linking precision / recall | 100.0% / 96.8% | 100.0% / 96.8% |
| Merchant normalization accuracy | 100.0% | **100.0%** |
| Personal data found in model prompts | 0 in 245 prompts | 0 in 245 prompts |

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
- L1 recall 86.2%: direct tickets whose card line arrives without the airline addendum (no ticket number or route) look like airline fees.
- L2 recall 96.0%: hotel stays whose card line can't be placed in a city and dates.
- L3 recall 97.0%: OTA charges with no expense entry to give city and dates.
- Root cause 94.4%: most common confusion is planted 'loyalty' read as 'attachment_gap' (366 bookings) when neither the data nor the comment says why.
- 3 of 16,304 decoys flagged; synthetic feeds are cleaner than real exports.

Model use this run: 0 calls, 0 cache hits, $0.00 spent (mode: off).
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
