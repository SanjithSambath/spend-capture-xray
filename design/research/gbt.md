# Amex GBT visual design system: research notes

Researched 2026-12-07. Goal: restyle a data tool so it reads as a native internal Amex GBT reporting product.

Legend: **[O]** = directly observed (CSS, SVG source, or pixels in an official image). **[I]** = inferred (my reading of an image, or a judgment call).

---

## 1. Sources

| # | URL | What it gave |
|---|-----|--------------|
| S1 | https://www.amexglobalbusinesstravel.com/ | Firecrawl `branding` + screenshot. Logo SVG (inline), button styles, page layout. |
| S2 | https://www.amexglobalbusinesstravel.com/wp-content/themes/amexgbt/webroot/desktop/css/style_desktop.css?v=20261119 | Main site CSS (fetched via Firecrawl; direct curl returns 403). `@font-face`, named colour utilities, button classes. |
| S3 | https://www.amexglobalbusinesstravel.com/wp-content/themes/amexgbt/webroot/redesign/css/style_redesign.css | Redesign CSS (via Firecrawl; curl 403). Nav, jump-links, radius values. |
| S4 | https://www.amexglobalbusinesstravel.com/neo/ | Neo logo, Neo dashboard mock-up image. |
| S5 | https://www.amexglobalbusinesstravel.com/egencia/ | Egencia by Amex GBT logo, 2026 Egencia UI image, Egencia copy. |
| S6 | https://www.amexglobalbusinesstravel.com/complete-sap-concur/ | Complete product screenshot, Complete mark. |
| S7 | https://www.amexglobalbusinesstravel.com/why-amex-gbt/data-analytics-reporting/ | "Program Overview" reporting image (`insight-to-savings.png`), reporting copy. |
| S8 | https://www.amexglobalbusinesstravel.com/ca/gbtcustomeridentitysupport/ (image `wp-content/uploads/2025/06/business-travel-management-solution-screenshot-1024x682.png`) | GBT "Executive Summary" reporting dashboard image. |
| S9 | https://www.amexglobalbusinesstravel.com/press-releases/amex-gbt-adds-new-intelligence-capabilities-across-travel-expense-and-meetings-management/ (Aug 3 2026) | Travel Manager Dashboard + Complete leakage reporting feature descriptions. No product image on page. |
| S10 | https://www.amexglobalbusinesstravel.com/press-releases/american-express-global-business-travel-introduces-new-ai-powered-solutions/ (May 28 2025) | Egencia Analytics Studio NLQ description. |
| S11 | https://www.businesstravelnewseurope.com/Travel-Procurement/Amex-GBT-launches-spend-management-platform-for-SMEs (image `ik.imgkit.net/.../Landing%20Page.jpg`) | Neo1 spend dashboard (2020). |
| S12 | https://www.voyages-d-affaires.com/en/egencia-analytics-studio-reporting and https://www.voyages-d-affaires.com/en/egencia-workspace-co2-emissions | Egencia Analytics Studio (2018) and CO2 workspace (2019) screenshots. Pre-rebrand Egencia styling. |

Fetch failures (noted, not retried): direct curl of amexglobalbusinesstravel.com HTML and CSS returns HTTP 403 (bot block); traveldailymedia.com image returned 403. Firecrawl screenshot of /neo/ and /complete-sap-concur/ rendered blank white (discarded). News-site "Travel Manager Dashboard" images (ffnews, techpcvipers) are stock photos, not product UI; not saved. No public screenshot of the Aug 2026 Egencia Travel Manager Dashboard or the Complete leakage report was found.

---

## 2. Assets saved

Logos (`design/assets/gbt/`):

| File | Status |
|------|--------|
| `amex-gbt-logo-full-color.svg` | **Official [O].** Extracted verbatim from the inline SVG in the site header (S1). Blue box `#006ED2` with white "AMERICAN EXPRESS" outline lettering; wordmark "GLOBAL BUSINESS TRAVEL" in `#00195A`. viewBox `0 0 205 70`. Only change: removed two site-specific class/data attributes. |
| `amex-gbt-logo-reversed-DERIVED.svg` | **Not official [I].** Same file with the wordmark fill switched to `#FFFFFF` for navy backgrounds. The blue box stays `#006ED2`. No official reversed file was found. |
| `amex-gbt-neo-logo.png` | Official product lockup from S4 (800x355). "AMEX GBT" in bright blue, "Neo" in navy. |
| `egencia-by-amex-gbt-logo-rgb.png` | Official from S5 (861x305). |
| `complete-solution-mark.png` | Official from S6 (861x304). |
| `gbt-favicon.png` | Official site favicon (150x150). |

Screens (`design/assets/gbt/screens/`), ranked by usefulness for a reporting tool:

1. `10-gbt-program-overview-reporting.png`: GBT "Program Overview" reporting (S7). **Best colour/type reference for reporting.**
2. `08-gbt-executive-summary-reporting.png`: GBT "Overview / Executive Summary" dashboard with filter chips, KPI tiles, sparklines, and top-airlines table (S8). **Best layout reference.**
3. `03-neo-dashboard-mockup.png`: Neo web app with left nav, cards, and expense list (S4).
4. `04-egencia-2026-traveler-home.png`: current Egencia top-nav UI (S5).
5. `07-complete-sap-concur-web-home.png`: Complete web home (S6). Uses SAP Concur/Fiori shell styling.
6. `09-neo1-spend-dashboard-2020.jpg`: Neo1 KPI pipeline and donut (S11). Older.
7. `05-egencia-analytics-studio-2018.jpg` and `06-egencia-co2-workspace-2019.jpg`: legacy Egencia Analytics Studio with a right filter rail (S12). Old brand; use for layout only.
8. `01-gbt-homepage.png`: marketing site header and buttons (S1).

---

## 3. Colour

### Core palette

| Name (CSS class where one exists) | Hex | Where observed | Conf. |
|---|---|---|---|
| Bright blue / primary (`.c-bright-main`, `.c-core-bright-blue`) | `#006FCF` | Most-used non-white colour in S2 (132 uses) and S3 (37 uses). Primary button background, link underline, footer accent bar. Firecrawl `branding.primary` agrees. [O] | High |
| Deep / dark blue, navy (`.c-deep-blue`, `.c-core-dark-blue`, `data-bgc=dark-blue`) | `#00175A` | 120 uses in S2. Headings, secondary button fill, footer rule, jump-link hover. [O] | High |
| Logo box blue | `#006ED2` | Logo SVG only (S1). Practically the same as `#006FCF`. Keep it for the logo only. [O] | High |
| Logo wordmark navy | `#00195A` | Logo SVG only (S1). Practically the same as `#00175A`. [O] | High |
| Link blue (dark) | `#014C8B` | Jump-link text and headings (S3). Firecrawl `branding.link`. [O] | High |
| Light blue (`.c-core-light-blue`, `data-bgc=light-blue`) | `#66A9E2` | Mega-menu links, underline gradients (S2, S3). [O] | High |
| Bright-20 tint (`.c-bright-20`) | `#CCE2F5` | Utility class (S2). [O] | Med |
| Sky blue (`data-bgc=sky-blue`) | `#B4EBFF` | Section backgrounds, dark-mode accents (S2). [O] | Med |
| Body blue background (`data-bgc=body-blue`) | `#E8F0F9` | Tinted page or section background (S2). Firecrawl `branding.background`. [O] | High |
| Hover / active tint | `#EDF6FE` | Jump-link hover and active fill, sticky-header border (S3). [O] | High |
| Divider blue | `#D6E9FA` | Header dropdown top border, language-picker border (S3). [O] | High |
| Deepest navy | `#001142` | Mobile nav drawer background (S3). [O] | Med |
| Charcoal (`data-bgc=charcoal`) | `#152835` | Popup text and section background (S2, S3). [O] | Med |
| Yellow accent (`data-bgc=yellow`) | `#FFB900` | Alert-banner icon, submenu label, yellow button variant (S2, S3). Egencia's 2026 Search button uses a similar yellow (screen 04). [O] | High |
| Greys: gray-2 / 3 / 4 / 5 / 6 / 9 / 10 / 11-1 / 12 | `#DDDDE0` `#CDCED0` `#BFC0C1` `#E4E5E7` `#A7A8AA` `#7A7A7B` `#626262` `#49494A` `#868687` | `.c-gray-*` utilities (S2). `#DDDDE0` is used for 2px row dividers. [O] | High |
| Pagination grey | `#B2BAC0` | Carousel bullets (S3). [O] | Med |
| Text | `#000000` (body), `#00175A` (headings) | Firecrawl `branding.textPrimary`, and the headline colour in screen 01. [O] | High |

### Secondary and campaign palette (CSS has it; use sparingly or not at all)

Wine `#7D1941`, light wine `#FFD2FF`, green `#28CD6E`, deep green `#002912`, forest `#006469`. Egencia sub-brand: Egencia blue `#0374FF`, Egencia AI yellow `#FFD300`, chalk `#F8F9F1`, light yellow `#FFFAD2`, gray-6 `#A7ABAA`. All from `data-bgc=*` in S2. [O]

### Chart colours as observed in GBT reporting images [I, from pixels]

- Program Overview (screen 10): two-tone donuts in navy (about `#00175A`) and bright blue (about `#006FCF`). Square legend swatches. Table entity names in bright blue, numbers in navy. Nothing else.
- Executive Summary (screen 08): Hero KPI tile is solid navy with white text. Sparklines are bright-blue dots. Change indicators are small red up-triangles (red not sampled; I estimate about `#D0021B`).
- Neo1 (screen 09): monochrome blue ramp (dark blue, mid blue, light blue) on donut and bars.

---

## 4. Typography

- **Marketing site: Open Sans, self-hosted [O].** `@font-face` declares weights 300, 400, 500, 600, 700, and 800 from `../../css/web-fonts/open-sans-v36-...woff2` (S2). Every `font-family` in S2 and S3 is `Open Sans` or `Open Sans, sans-serif`. **Benton Sans is not loaded by the GBT theme.** It appears only in a third-party Outgrow calculator embed (`cdn.outgrow.us/.../BentonSans.css`). Ubuntu, Montserrat, and Heebo on the page also come from that embed.
- Sizes from Firecrawl branding [O]: h1 81px, h2 28.6px, body 14px. CSS sizes seen most often [O]: 18px, 14px, 16px, 1.125rem, 15px, 32px, 24px, 13px. Button text is `clamp(14px, 1rem, 16px)`.
- Weights in CSS [O]: 400, 600, 700. Links in body copy are 600 or 700. Inline text links are 500.
- Letter-spacing [O]: big headings are tight (`-1px`, `-1.5px`, `-2px`). Link text is `-.01em`. Screen 01 shows very tight display headlines.
- **Product UI [I]:** Neo, the 2026 Egencia UI, and the Neo1 dashboards look like Open Sans or a close humanist sans. The Program Overview and Executive Summary reporting images use a tighter grotesque with a flat-terminal "a". It looks like Benton Sans (the American Express brand face, licensed) or a similar face. Benton Sans is commercial. **Recommendation:** use Open Sans everywhere. If you want a more "Amex" feel for big numbers only, use a licensed Benton Sans. Free near-substitutes are Public Sans or Inter, each marked as a substitute.
- Numbers [I]: KPI values are large and medium-weight (Neo1 "GBP 3,500.00", Executive Summary "$15.30M"). Table numbers are abbreviated (`2.9M`, `750K`, `$239`) and right-aligned.

---

## 5. Components

### Buttons [O, S1/S2]
- Primary: background `#006FCF`, text white, **radius 24px (pill)**, no shadow, with a trailing right-arrow icon (screen 01 "Request a demo", "View pricing").
- Secondary / outline: white or transparent fill, 2px navy (`#00175A`) border, navy text, same pill shape.
- Navy variant: background `#00175A` with a 2px `#00175A` border (`.btn-bgc-el`). The "Login" pill in the header uses it.
- Padding `1rem 2.5rem` on large CTAs. The fill is a separate `.btn-bgc-el` layer with `border-radius: inherit`.
- **Product apps differ [I]:** the Neo mock-up (screen 03) uses small-radius (about 2-4px) solid blue buttons ("Create trip", "Create expense report") and plain blue text links ("View all trips"). Egencia 2026 uses a yellow rounded-rect Search button. Inside a dense data tool, use the Neo style (small radius), not the marketing pills.

### Radii [O, S3]
0 (inputs, secondary buttons in some contexts), 8px (jump-link active pill, small cards), 10px, 20px, 24px (primary buttons), 40px (header dropdown bottom corners, and the 182px-tall header card in screen 01), 48px or 3rem (large section cards).

### Links [O]
Bright blue `#006FCF` with a 2px underline drawn as a `linear-gradient` background (`background-size: 100% 2px`), weight 600. On white sections, links are `#014C8B` and hover to `#006FCF`.

### Shadows [O]
Minimal. `rgba(0,0,0,.08)` is the most common shadow colour (S3). Cards in the product images use thin grey borders or very light shadows.

### Layout patterns in GBT product and reporting UIs [I, from screens]
- **Executive Summary (08):** hamburger menu, then a breadcrumb title with dropdown carets ("Overview ▾ / Executive Summary ▾"). Below it, a row of grey **filter chips** ("= USD - UNITED STAT…", "= DEMO", "= Between 09/01/2022, 0…", "= Include Refunds"), then a row of dropdown selects (Travel, No Filter, Invoice Date, Compliance…). The first KPI is a **solid navy hero tile** ($ icon, "$15.30M", "Total Spend", red ▲54%). Next come white **category cards** (Air / Rail / Hotel) with an icon and title, each holding stacked metric rows (Spend, Tickets, ATP, CPM) with dotted sparklines and "▲ 51% Change". Below: an "Online Adoption 26%" progress bar and a "Top 5 Airlines" table with uppercase blue link names. GBT logo sits small at the left of the filter row. Top nav only, no left rail.
- **Program Overview (10):** centred navy page title. A 2x2 grid of donut tiles (thin 1-2px grey borders, no radius) with a centred % value and a two-item legend. A "Top Details" panel holds compact tables (Top Airlines: Spend / Bookings / ATP; Top Hotels: Spend / Nights / AADR). Flat, white, no shadows.
- **Neo (03):** white **left nav rail** (Home, Travel, Expenses, Finance, Accounting) with count badges, a light-blue active-item highlight, Notifications and Help at the bottom, and the user avatar and email in the footer. Content sits in white cards on a light grey page. The section header has a title on the left, a text link and a primary button on the right. Lists are dense rows with icon, title, sub-line date/location, and a **bold right-aligned amount** ("£32.00").
- **Egencia 2026 (04):** top nav (logo, mode icons, Trips, Tools ▾, Help, avatar with yellow initials circle). Light blue gradient hero. Section headers with a "See all trips" link at right. Status pills on cards ("Pending approval", "Action required").
- **Legacy Egencia Analytics Studio (05, 06):** dark top bar, a second row of report tabs, a KPI strip (5 metrics with "YoY Change"), a Home / Summary / Data tab switcher, a 3-up chart grid, and a **right-hand Filters rail** (Travel Date, Company Name, Currency, In Policy…) with "Include all" pills.
- Dollar display [O in images]: `$15.30M`, `2.9M`, `750K`, `$239`. Neo and Complete line items use full currency with cents (`£32.00`, `$76.90`). Neo1 shows the currency code above the value ("GBP / 3,500.00").
- Period pickers [O in images]: filter chip "Between 09/01/2022, 0…"; legacy "Transaction Date: from 1/1/18"; Power BI-style Year/Quarter/Month segmented buttons (Egencia consulting, not saved).
- Drawers: no slide-over drawer appeared in any public image. Filters sit in chips (08) or a right rail (05, 06). [I]

---

## 6. Copy and voice

Verbatim UI labels and microcopy (each under 15 words):

1. "Upcoming trips" / "View all trips" / "Create trip" (Neo, screen 03)
2. "Add expense without receipt" (Neo, screen 03)
3. "Overview / Executive Summary" (GBT reporting, screen 08)
4. "Include Refunds" (filter chip, screen 08)
5. "Top 5 Airlines" and "Online Adoption" (screen 08)
6. "Pref vs Non Pref", "Online vs Offline", "Dom vs Int", "Adv Purchase" (screen 10)
7. "Top Details": "Spend", "Bookings", "ATP", "Nights", "AADR" (screen 10)
8. "26 transactions to Justify" and "Active Spend By Status" (Neo1, screen 09)
9. "Where do you want to go?" and "Pending approval" / "Action required" (Egencia, screen 04)
10. "a shareable Travel Program Review" and "One Minute Travel Manager" (feature names, S9)
11. "Chart success with better data" (reporting page headline, S7)

**Voice:** In-product copy is terse and noun-led, and it uses the travel-manager vocabulary as-is: Spend, Bookings, ATP, CPM, AADR, In Policy, Online Adoption, Pref vs Non Pref, Leakage. Abbreviations are expected and left unexplained. Labels are short title-case nouns ("Expense box", "Top Details"). Actions are verb + object ("Create expense report", "View all reports"). Marketing copy is warmer and benefit-led ("Reclaim your time", "On-budget, in-policy travel. Made simple."). The 2026 positioning adds "program intelligence", "visibility", and "leadership-ready". For an internal reporting tool, use the product register: plain, numeric, no exclamation marks, and abbreviations a travel manager would use.

---

## 7. What to copy / what to avoid

**Copy**
- Palette core: navy `#00175A` for headings, hero KPI tiles, and chart series 1. Bright blue `#006FCF` for primary actions, links, and chart series 2. Light blue `#66A9E2` and tint `#CCE2F5` for series 3 and 4. White surfaces on `#E8F0F9` or a light grey page. Hover `#EDF6FE`, dividers `#DDDDE0` or `#D6E9FA`.
- Open Sans at 400, 600, and 700. Navy for titles, black or near-black for body.
- Two-tone navy and blue donuts, monochrome blue bars, blue entity links in top-N tables, abbreviated currency (`$2.9M`, `750K`).
- Filter-chip row under a breadcrumb title (screen 08). One solid-navy hero KPI tile followed by white metric cards.
- Neo-style left nav with count badges and a light-blue active item, if the tool needs navigation.
- Small, red ▲/▼ change indicators next to percentage deltas.

**Avoid**
- Do not use the logo box blue `#006ED2` or wordmark navy `#00195A` as UI colours. They are logo-only. Use `#006FCF` and `#00175A`.
- Do not alter the logo, recolour the box, or build a new "AMEX" lockup. Use `amex-gbt-logo-full-color.svg` as-is. The reversed SVG is unofficial; label it as such.
- Do not adopt marketing pills (24px radius, arrow icons) or 81px display headlines in a dense data UI.
- Do not use the campaign colours (wine, green, Egencia yellow and blue) unless the tool is Egencia-branded.
- Do not copy the legacy Egencia Analytics Studio colours (dark slate bar, green/red/teal charts). They predate the current brand.
- Do not use Benton Sans unless it is licensed. The GBT site itself does not load it.
- Do not use the SAP Concur shell styling from screen 07 (Fiori gradients, "SAP Concur | GBT" bar) for a GBT-only tool.

**Note:** the official logo and "American Express" marks are licensed trademarks (site footer: "American Express and certain associated logos are trademarks of American Express, used in approved formats…"). Use them only in a mock or internal context, and only with approval.
