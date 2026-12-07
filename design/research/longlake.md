# Long Lake brand capture

Research date: 2026-12-07. Purpose: a small "Long Lake FDE" attribution mark in a GBT-branded product footer/nav.

## Important: longlake.com is not Long Lake's site

`https://longlake.com` returns a parked page ("This domain may be for sale", served by abovedomains.com). Firecrawl could not scrape it at all; curl got the parked HTML. Nothing on it belongs to the company.

Long Lake's real site is **https://llmh.com** (Long Lake Management Holdings; contact address contact@llmh.com). It is a SvelteKit site with a Sanity CMS. Everything below comes from llmh.com unless noted. Firecrawl was not retried on llmh.com; curl fetched HTML, CSS, and brand files directly.

## Acquisition of Amex GBT

Long Lake closed its $6.3B all-cash take-private of American Express Global Business Travel on Sep 29, 2026 (announced May 4, 2026); GBTG delisted from NYSE.
https://www.amexglobalbusinesstravel.com/press-releases/long-lake-worlds-first-ai-holding-company-completes-acquisition-amex-gbt/

## Logo and wordmark

| File | What | Official? |
|---|---|---|
| `design/assets/longlake/long-lake-wordmark-white.png` | Mark + "LONG LAKE" lockup, white on transparent, 4034x405 | Official (`https://llmh.com/brand/long-lake-wordmark.png`, used in site header on desktop) |
| `design/assets/longlake/long-lake-mark-white.png` | Square mark only, white on transparent, 1801x1801 | Official (`https://llmh.com/brand/long-lake-mark.png`, header on mobile) |
| `design/assets/longlake/long-lake-favicon.svg` | Mark as SVG: white `#fffefe` mark on `#030a0d` tile with 1px radius, 20x20 | Official (`https://llmh.com/favicon.svg`). Only vector version found |
| `design/assets/longlake/long-lake-mark-DERIVED.svg` | Same path as favicon, tile removed, `fill="currentColor"`, viewBox cropped to the mark | **Derived by us**, not official |
| `design/assets/longlake/preview-*-on-dark.png` | PNGs composited on `#030a0d` for viewing only | Previews, not for use |

Notes:
- The mark is a square outline holding two nested "L" strokes and a "V"-like notch (reads as stacked L's / a lake horizon). It is geometric, flat, single-color.
- The wordmark is a raster image, not live text. Letters are uppercase "LONG LAKE", wide-tracked, monoline geometric sans. The font is not declared anywhere; letterforms are close to Inter/DIN-style grotesque but unconfirmed. Treat the wordmark as artwork, do not retype it.
- No SVG of the full wordmark exists at guessed paths (`/brand/*.svg`, `/logo.svg` all 404). No public brand/press kit page found.
- Only white (reversed) versions are published. A dark-on-light version would be a recolor of the SVG mark (acceptable via `currentColor` derived file) or of the PNG.

## Colors (exact, from CSS and CMS settings)

| Token / source | Hex | Use on site |
|---|---|---|
| `--color-bg` (inline on `<body>`, CMS `backgroundColor`) | `#030a0d` | Page background, near-black blue |
| `--color-fg` (inline, CMS `foregroundColor`) | `#fffefe` | Text, logo fill |
| `--color-graphic` (inline, CMS `graphicColor`) | `#484d50` | Line graphics, stroke 1.5 |
| CMS `colorFloodColor` | `#baced9` | Pale blue-grey "color flood" transition |
| CMS `colorFloodLogoColor` | `#030a0d` | Logo color during the flood |
| `--color-fg-muted` (CSS default) | `#a3a3ad` | Muted text |
| `--color-accent` (CSS default) | `#7c92ff` | Periwinkle accent (focus/links) |
| `--color-accent-contrast` | `#0c0c0e` | Text on accent |
| `theme-color` meta | `#000000` | Browser chrome |
| Translucent whites | `#ffffff80`, `#fffc`, `#ffffff1f`, `#ffffff1a`, `#ffffff0f` | Borders, cards, dividers |

Overall: monochrome. Dark water-photo/video backgrounds dimmed 75% and blurred 5px; white type; color comes from imagery, not UI.

## Type

- One family: **Inter** (variable, weights 100-900), self-hosted at `/fonts/inter-latin-wght-normal.woff2`.
- Stack: `--font-sans: "Inter", Helvetica, sans-serif`.
- Weights used in CSS: 400 (most), 500, 700; 100/900 only in the face range.
- Scale (desktop to mobile): display 33/29/21px, body and subhead 20/18/17px, display numerals 96/80/64px with -1px tracking. Letter-spacing otherwise 0.
- Easing token `--ease-ll: cubic-bezier(.45,.12,.25,1)`.

## Tone of voice

Calm, long-horizon, confident, plainspoken. Short declarative sentences. No hype vocabulary; talks about "businesses", "operators", "decades". Verbatim (llmh.com home, careers, blog, Ashby postings):

1. "We think in decades." (home)
2. "Greatness takes time." (home)
3. "Built in-house" / "Built together" / "Built to last" (home section heads)
4. "Bring frontier AI to the real economy." (careers)
5. "buy, hold, and improve forever" (blog, Alex Taubman)
6. "Most AI companies build demos." (Ashby Technology posting)

## How they describe forward-deployed engineering

- Ashby postings boilerplate: Long Lake transforms businesses "through a shared AI platform, forward-deployed engineers, and a world-class M&A / operations team."
- Home: "Our engineers and operators work inside our companies, codesigning systems..."
- Careers: engineers, investors, and operators work side by side, "from underwriting a company to deploying agents into its core workflows."
- Technology role: some engineers are "embedded with portfolio companies, running discovery, shipping vertical tools, automating workflows and driving adoption"; success is something in "daily production use, not a pilot or a proof of concept."
- There is also a "Forward Deployed Growth" role (seen on hiringcafe.com mirror).
- The platform is named **Nexus** ("the AI platform for knowledge work").
- llmh.com itself never uses the phrase "forward deployed"; it appears in job postings. Use lowercase hyphenated "forward-deployed" to match their copy.

## Recommendation: tiny Long Lake mark in a GBT-branded footer

GBT owns the page; Long Lake is the attribution. Keep it quiet and monochrome, which also matches Long Lake's own style.

- **Lockup:** derived SVG mark (`long-lake-mark-DERIVED.svg`) + live text "Long Lake FDE" set in the product's UI font (or Inter 500 if available). Do not use the raster wordmark at this size: its wide tracking collapses below ~16px tall and it is white-only. Do not invent an "FDE" version of their uppercase wordmark.
  - Alternative phrasing in Long Lake's own register: "Built with Long Lake forward-deployed engineering".
- **Size:** mark 12-14px square, text 12px, weight 500, letter-spacing 0, gap 6px between mark and text. Vertically center mark on the text cap height. Total height under 16px.
- **Color on a light GBT footer:** mark and text in one neutral grey, e.g. GBT navy `#00195A` at 60-70% opacity or a grey like `#6b6e75`; hover to full `#00195A`. Do not use GBT blue `#006ED2` (reads as a link/brand claim) or Long Lake's `#7c92ff` accent (clashes with GBT blues).
- **Color on a dark footer:** `#fffefe` at 70% opacity, matching Long Lake's own fg.
- **Placement:** right side of footer, after GBT copyright, separated by a thin divider or a middle dot. Never next to the Amex GBT logo at equal size; GBT mark should stay at least 2x larger.
- **Clear space:** at least the mark's own width on all sides.
- **Link (optional):** to https://llmh.com, not longlake.com (parked domain).
- **Legal caution:** no public brand guidelines or usage permission found. The files are pulled from their live site; confirm usage with Long Lake before shipping externally.

## Sources

- https://longlake.com (parked domain; Firecrawl failed, curl returned for-sale page)
- https://llmh.com (home, HTML + inline CMS settings)
- https://llmh.com/careers
- https://llmh.com/press
- https://llmh.com/blog/next-century-of-great-companies
- https://llmh.com/about (404)
- https://llmh.com/favicon.svg
- https://llmh.com/brand/long-lake-wordmark.png
- https://llmh.com/brand/long-lake-mark.png
- https://llmh.com/_app/immutable/assets/0.CrWRcRHl.css, /2.CI71xpwd.css, /LinkMark.oUBvq7h5.css
- https://api.ashbyhq.com/posting-api/job-board/long-lake (Technology, Finance postings)
- https://jobs.ashbyhq.com/long-lake/fb2228ce-80d9-4d3c-afae-bc01e7e9f023 (Technology)
- https://hiringcafe.com/job/forward-deployed-growth-long-lake-new-york-city-new-york-g8e9wrdldqgjcbqu
- https://www.amexglobalbusinesstravel.com/press-releases/long-lake-worlds-first-ai-holding-company-completes-acquisition-amex-gbt/
- https://www.businesswire.com/news/home/20260929141717/en/
- https://www.businesstravelnews.com/Intelligence/Long-Lake-Completes-Amex-GBT-Acquisition
