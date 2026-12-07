# Spend Capture design system

The product should read as a native Amex GBT reporting tool, the way Neo and GBT program reporting look, built by Long Lake's forward-deployed team.
Sources: `research/gbt.md` (GBT site CSS via Firecrawl, product imagery), `research/longlake.md`, `research/app-audit.md`.
Every screen follows this file. If a screen needs something not covered here, add it here first.

Honesty rules (non-negotiable):
- Every screen says the data is synthetic: the `Synthetic` tag on the client picker in the header, plus the disclosure in the left rail footer.
- The rail footer reads "Concept prototype on synthetic data. Not an Amex GBT production system." Do not remove it.
- The Long Lake mark reads "Long Lake FDE" and links to llmh.com. It is a credit line, not a claim that Long Lake shipped the product.

## 1. Tokens

### Color
| Token | Hex | Use | Source |
|---|---|---|---|
| `--gbt-blue` | `#006FCF` | Primary buttons, links, selected nav, active tab, sort arrow, progress | GBT CSS primary |
| `--gbt-blue-hover` | `#005BAA` | Primary hover | derived |
| `--gbt-navy` | `#00175A` | Headings, KPI values, hero KPI fill, in-program bars, headline numbers | GBT CSS navy |
| `--link-dark` | `#014C8B` | Links in body copy on white | GBT CSS |
| `--blue-tint` | `#E8F0F9` | Active nav fill, selected row, info chips | GBT CSS background |
| `--blue-hover` | `#EDF6FE` | Row hover, menu hover | GBT CSS hover |
| `--blue-line` | `#D6E9FA` | Dividers under brand surfaces | GBT CSS |
| `--blue-soft` | `#66A9E2` | Secondary chart series | GBT CSS |
| `--ink` | `#1B1B1F` | Body text | derived from GBT greys |
| `--ink-2` | `#49494A` | Secondary text | GBT gray-11-1 |
| `--ink-3` | `#626262` | Labels, captions | GBT gray-12 |
| `--ink-4` | `#A7A8AA` | Disabled, axis ticks | GBT gray-6 |
| `--line` | `#DDDDE0` | Card borders, table header rule | GBT gray-2 |
| `--line-2` | `#E4E5E7` | Row dividers | GBT gray-5 |
| `--canvas` | `#F4F6F9` | App background | derived, cool |
| `--leak` | `#C8102E` | **The one accent.** Only for dollars and bars that are outside the program (or off-contract) | chosen: GBT reporting marks adverse change in red |
| `--leak-tint` | `#FBE9EC` | Leak status chips, flagged-record wash | derived |
| `--ok` | `#0E7C4A` | Approved status only | derived |
| `--warn` | `#FFB900` | Synthetic tag border only | GBT yellow accent |

Rules:
- Red appears only on money (or bars, segments, chips) that represents spend outside the program or an off-contract rate. Never on buttons, headings, icons, or decoration.
- Logo colors `#006ED2` / `#00195A` live inside the logo file only.
- No gradients. No colored shadows. No other hues.

### Type
- Family: **Open Sans** (the GBT site loads only Open Sans), fallback system sans. Numbers use tabular figures.
- Scale (px / weight): page title 22 / 600 navy, tracking -0.01em · panel title 14 / 600 navy · body 13.5 / 400 · table 13 / 400, header 11.5 / 600 · label 12 / 600 grey · KPI value 26 / 600 navy · hero KPI value 30 / 600 white · caption 12 / 400.
- Long Lake mark text: 12 / 600 grey.
- Monospace only for record IDs, tickets, PNRs.

### Spacing and shape
- 4px grid: 4, 8, 12, 16, 20, 24, 32.
- Radius 4px on cards, inputs, buttons, chips (Neo product style, not the 24px marketing pills).
- Borders 1px `--line`; shadows only `0 1px 2px rgba(0,0,0,.06)` on cards and `0 12px 32px rgba(0,0,0,.18)` on the drawer and menus.
- Rail 240px, top bar 56px, content padding 24px, max content width 1480px.

## 2. Layout
- **Left rail** (white): Amex GBT logo (official SVG, 30px high), product name "Spend Capture", grouped nav (Analysis: Overview, Leaks, Fix queue, Records; Pipeline: Run, Evals). Selected item: blue-tint fill, blue text and icon. Footer: Long Lake FDE mark, disclosure line, source link.
- **Top bar** (white, 56px): breadcrumb "Spend Capture / Page"; right side: client picker (org icon, "Client", **AgentMail**, `Synthetic` tag), period picker (calendar icon, date range), run stamp.
- **Scope chips** under the page title, GBT reporting style: `= USD`, `= AgentMail`, `= Booking date 12/01/2025 – 11/30/2026`, `= Refunds netted`. They describe what the figures include.
- **Page header**: title left, actions right (secondary then primary).

## 3. Components
### KPI band
- One **hero KPI** first: solid navy card, white label and value (GBT "Total Spend" tile).
- Then white KPI cards: 12px grey label, 26px navy value, 12px caption. The "Spend outside program" card's value is red, with a 3px red top rule. No other KPI uses red.
- Values link to the records behind them; hover underlines.

### Tables (dense, sortable)
- Header row: `#F8F9FB` fill, 11.5px / 600 grey, sticky, click to sort; active column navy with a blue ▲/▼.
- Rows 32-36px (7px vertical padding), 1px `--line-2` dividers, hover `--blue-hover`, selected `--blue-tint`.
- Dollars right-aligned, tabular, whole dollars in tables (`$2,600`), short form in KPIs and charts (`$6.84M`, `$670K`).
- Names that open something are blue links (GBT "Top Airlines" style). Leak dollars red, other dollars ink.
- Status chips: 11.5px / 600, 3px radius: Pending review (blue on tint), Approved (green on light green), Rejected (grey), Outside program (red on red tint), In program (grey).

### Charts
- Flat, no 3D, no gradients, light grid lines `--line-2`, axis labels 10.5px grey.
- Horizontal share bars: track `#EEF0F4`, total segment `#C5D3E6`, outside-program segment red, value text "outside of total" plus share %.
- Monthly column chart: stacked; outside-program spend only, so the three categories use red, `#E06A7B`, `#F2B8C1` (red family only, since all of it is leak dollars).
- Legends are square swatches with 12px grey text, above the chart.

### Drawer
- Right side, 560px, white, drawer shadow, navy scrim at 18%.
- Sticky header: kicker (record or leak type), title, close icon.
- Three-cell KPI strip (bookings or paid / outside program or program price / savings).
- Sections in order: **Matched records** (table: record, matched on, amount), **Root cause** (lead sentence, method, recoverability, traveler comment with names removed), **Proposed fix** (text, owner, savings range, status, Approve / Reject).
- Sticky footer with the primary action ("Open full analysis").

### Buttons
- Primary: `--gbt-blue` fill, white 13px / 600 text, 4px radius, 34px high. Secondary: white, 1px `--line`, navy text. Small: 28px.
- Icons 15-18px, line style, `currentColor`.

## 4. Copy rules
- Plain, enterprise, sentence case. Short labels over sentences ("Spend outside program", not "Money you're leaking").
- No emoji. Never "AI-powered", "magic", "smart", "revolutionary". Do not mention models in headings; provenance goes in small grey text.
- Talk about the client's program, bookings, travelers, suppliers. Use GBT terms where they fit: program, preferred, off-channel, adoption, negotiated rate.
- Numbers: `$6.84M`, `$670K`, `33.3%`, `4,000 travelers`. Ranges with spaced en dash: `$409K – $1.00M`.
- Dates: `Dec 1, 2025` in prose; `12/01/2025` in scope chips (GBT reporting style).
- Errors and empty states state what happened and what to do, in one line.

## 5. Do / don't
- Do: white surfaces, navy headings, blue actions, one red for leak dollars, dense tables, small radius.
- Don't: warm backgrounds, orange, pills, oversized marketing headlines, pulsing or bouncing animation, dotted underlines, emoji.
