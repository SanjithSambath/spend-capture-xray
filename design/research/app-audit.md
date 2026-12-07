# Audit of the current X-Ray UI (before the GBT restyle)

Scope: `site/index.html`, `site/style.css`, `site/app.js` as of commit 23e180a. Data, pipeline and numbers are out of scope.

## Shell
| Element | Today | Problem |
|---|---|---|
| Navigation | Sticky top bar with 5 text links (Overview, Run, Fixes, Evals, Records) | Consumer-site pattern; enterprise reporting tools use a left rail with grouped sections |
| Brand | Orange ring "X-Ray" glyph + "Spend-Capture X-Ray" wordmark | Invented logo, reads as a side project; no GBT or Long Lake identity |
| Synthetic badge | Orange outlined pill, uppercase | Looks like a hackathon sticker; needs to become a quiet environment label |
| Client context | Only in the eyebrow sentence on Overview | No persistent client / period header; no period picker |
| Footer | Grey sentence + "Source" link | Fine content, wrong placement |

## Color
| Token | Value | Problem |
|---|---|---|
| `--bg` | `#f6f5f1` warm off-white | Warm paper tone is editorial, not enterprise; GBT surfaces are cool white/grey |
| `--accent` | `#d9480f` burnt orange | Used for brand mark, badge, hero number, bars, buttons hover, approved state, dots, timeline, worker cells: far beyond "leak dollars" |
| Text | `#17191e`, `#6b6e75`, `#9a9ca1` | Generic neutrals |
| Success | `#15803d` (Tailwind green-700) | Default Tailwind value |
| Error | `#b91c1c` (Tailwind red-700) | Default Tailwind value |
| Bars | `#d8d5cd` warm grey | Warm, off-palette |

## Type
- System stack (`-apple-system, Inter, Segoe UI`), no brand face.
- Hero 46px / 650 weight sentence headline: marketing-page scale, not product scale.
- Eyebrows as full sentences; product UIs use short labels.

## Components
| Component | Today | Problem |
|---|---|---|
| Hero headline | Giant sentence with dotted-underline numbers | Landing-page pattern. Replace with KPI band + one-line summary |
| KPI cards | 4 white cards, 26px values, sentence sub-labels | Too airy; no units/period labels; inconsistent with GBT card style |
| Tables | 13.5px rows, 10px padding, no sorting, no sticky header, rank column grey | Not dense; not sortable; $ alignment right but no tabular header alignment rules |
| Charts | Home-made horizontal bars (total grey + leaked orange), "of" text values | Fine idea; needs GBT chart palette, axis/legend discipline |
| Tags | Rounded pills `#efede7` | Generic |
| Buttons | Rounded 8px, black primary | Not GBT blue primary |
| Clickable numbers | Dotted underline + orange hover | Hacky; use link-blue numbers in tables, plain hover underline |
| Drawer | Plain key/value dump of the record | Needs matched records + root cause + fix, as a structured panel |
| Leak detail | Long scrolling page with evidence grid, price bars, timeline, fix card, members | Good content; needs page header, tabs/sections, consistent card chrome |
| Run view | Worker "cells" in 4 colors, pulsing dots | Playful; restyle as a job monitor (stages table, progress bars, worker lanes in greys + brand blue) |
| Evals | Table + notes cards | Fine; needs consistent table spec and status chips |
| Fixes | Cards with Approve/Reject | Needs an approval-queue look: table or list with status column, owner, range |

## Copy
- Casual phrases: "One booking, opened", "watch a run", "Something went wrong", "behind the number you clicked".
- Mixed casing in headings. Product copy should be short, sentence-case labels.
- Good: no emoji, no "AI-powered".

## Off-brand details to remove
- Orange favicon ring and brand glyph.
- Uppercase orange "SYNTHETIC DATA" pill.
- Warm paper background.
- Pulsing animations, pop-in cell animation.
- Dotted underlines on numbers.
- "Text by template (model unavailable)" phrasing in the main reading flow (move to a provenance line).
