/* Spend-Capture X-Ray UI. Vanilla JS, no build step. Every number comes from data/*.json. */
const $app = document.getElementById("app");
const $drawer = document.getElementById("drawer");
const cache = {};
let RUN = null;
let LIVE = false;

const load = (name) => (cache[name] ||= fetch(`data/${name}.json`, { cache: "no-store" }).then((r) => r.json()));
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function money(v, opts = {}) {
  const a = Math.abs(v), s = v < 0 ? "-" : "";
  if (opts.exact) return s + "$" + a.toLocaleString("en-US", { maximumFractionDigits: 0 });
  if (a >= 1e6) return s + "$" + (a / 1e6).toFixed(a >= 1e7 ? 1 : 2) + "M";
  if (a >= 1e4) return s + "$" + Math.round(a / 1e3) + "K";
  if (a >= 1e3) return s + "$" + (a / 1e3).toFixed(1) + "K";
  return s + "$" + Math.round(a).toLocaleString("en-US");
}
const pct = (v, d = 1) => (v * 100).toFixed(d) + "%";
const int = (v) => Number(v).toLocaleString("en-US");
const q = (o) => "#/records?" + new URLSearchParams(o).toString();
const N = (text, query, cls = "") => `<a class="n ${cls}" href="${q(query)}" title="Show the records behind this number">${text}</a>`;
const LT = () => RUN.labels.leak_types;
const RC = () => RUN.labels.root_causes;
const typeTag = (t) => `<span class="tag" title="${esc(LT()[t])}">${t}</span>`;

/* ---------------- fix approvals (local state) ---------------- */
const FIXKEY = "xray-fixes-v1";
const fixState = () => JSON.parse(localStorage.getItem(FIXKEY) || "{}");
function setFix(id, v) {
  const s = fixState();
  if (v) s[id] = v; else delete s[id];
  localStorage.setItem(FIXKEY, JSON.stringify(s));
}

/* ---------------- router ---------------- */
async function route() {
  const h = location.hash || "#/";
  const [path, qs] = h.slice(1).split("?");
  const parts = path.split("/").filter(Boolean);
  const params = Object.fromEntries(new URLSearchParams(qs || ""));
  document.querySelectorAll("nav a").forEach((a) => a.classList.toggle("on", a.dataset.nav === (parts[0] || "overview")));
  closeDrawer();
  window.scrollTo(0, 0);
  try {
    if (!parts.length) return overview();
    if (parts[0] === "leak") return leakDetail(parts[1], parts[2]);
    if (parts[0] === "fixes") return fixes();
    if (parts[0] === "evals") return evals();
    if (parts[0] === "run") return runView();
    if (parts[0] === "records") return records(params);
    return overview();
  } catch (e) {
    $app.innerHTML = `<p class="loading">Something went wrong: ${esc(e.message)}</p>`;
    console.error(e);
  }
}

/* ---------------- overview ---------------- */
function bars(rows, field, label = (r) => r.key) {
  const max = Math.max(...rows.map((r) => r.total));
  return `<div class="legend"><span>in program</span><span class="l">outside program</span></div><div class="bars">` +
    rows.map((r) => `<div class="bar-row">
      <div class="lbl" title="${esc(label(r))}">${esc(label(r))}</div>
      <div class="bar"><i style="width:${(r.total / max) * 100}%"></i><b style="width:${(r.leaked / max) * 100}%"></b></div>
      <div class="val">${N(money(r.leaked), { kind: "spend", status: "leak", [field]: r.key })} of ${N(money(r.total), { kind: "spend", [field]: r.key })}</div>
    </div>`).join("") + `</div>`;
}

function savingsRange(s, query) {
  return N(`${money(s.low)}–${money(s.high)}`, query);
}

function overview() {
  const m = RUN.meta, h = RUN.headline, c = m.counts;
  const top = RUN.clusters.slice(0, 10);
  const period = `${fmtMonth(m.period[0])} – ${fmtMonth(m.period[1])}`;
  $app.innerHTML = `
  <div class="eyebrow">${esc(m.client.name)} (synthetic) · ${int(m.client.employees)} employees · ${int(m.travelers)} travelers analyzed · ${period} · pipeline v${m.version}</div>
  <h1 class="hero"><span class="num">${N(money(h.outside_spend), { kind: "spend", status: "leak" })}</span> of ${N(money(h.total_spend), { kind: "spend" })} travel spend is outside the program</h1>
  <p class="subhero">${savingsRange(h.savings, { kind: "leaks", recoverable: "1" })} recoverable savings <span class="muted">· base ${N(money(h.savings.base), { kind: "leaks", recoverable: "1" })} at ${pct(m.assumptions.realization.base, 0)} realization</span></p>
  <div class="banner"><span class="dot"></span>Analyzed ${int(c.card_lines)} card lines, ${int(c.expense_entries)} expense entries, ${int(c.program_bookings)} program bookings and ${int(c.agency_invoice_lines)} regional-agency invoice lines in ${m.runtime_s}s · ${int(c.trips)} trips rebuilt · <a href="#/run">watch a run</a></div>

  <div class="grid g4 section">
    <div class="card stat"><div class="k">Recoverable spend</div><div class="v">${N(money(h.recoverable_spend), { kind: "leaks", recoverable: "1" })}</div><div class="s">leaked spend that could move into the program</div></div>
    <div class="card stat"><div class="k">Bookings outside the program</div><div class="v">${N(int(h.leaked_bookings), { kind: "leaks", in_program: "0" })}</div><div class="s">air tickets, hotel stays, agency invoices</div></div>
    <div class="card stat"><div class="k">Program adoption (by booking)</div><div class="v">${pct(h.adoption_by_booking, 0)}</div><div class="s">configured: ${pct(m.client.adoption, 0)}</div></div>
    <div class="card stat"><div class="k">Program hotels missing the negotiated rate</div><div class="v">${N(int(h.rate_leaks), { kind: "leaks", type: "L9" })}</div><div class="s">in program, paid above contract</div></div>
  </div>

  <div class="section"><h2>Top 10 leaks</h2>
  <div class="card" style="padding:6px 12px"><table>
    <thead><tr><th></th><th>Leak</th><th>Root cause</th><th class="r">Bookings</th><th class="r">Spent outside</th><th class="r">Recoverable savings</th></tr></thead>
    <tbody>${top.map((cl, i) => `<tr class="click" onclick="location.hash='#/leak/${cl.id}'">
      <td class="rank">${i + 1}</td>
      <td><div>${esc(cl.title)}</div><div class="faint" style="font-size:12.5px">${cl.types.map(typeTag).join(" ")} ${esc(cl.fix ? shorten(cl.fix, 90) : "")}</div></td>
      <td>${esc(RC()[cl.root_cause])}</td>
      <td class="r">${N(int(cl.n), { kind: "leaks", cluster: cl.id })}</td>
      <td class="r">${cl.leaked ? N(money(cl.leaked), { kind: "leaks", cluster: cl.id }) : '<span class="faint">in program</span>'}</td>
      <td class="r">${savingsRange(cl.savings, { kind: "leaks", cluster: cl.id, recoverable: "1" })}</td></tr>`).join("")}
    </tbody></table></div></div>

  <div class="grid g2 section">
    <div class="card"><h3>By category</h3>${bars(RUN.breakdowns.category, "category", (r) => cap(r.key))}</div>
    <div class="card"><h3>By region</h3>${bars(RUN.breakdowns.region, "region")}</div>
    <div class="card"><h3>By line of business</h3>${bars(RUN.breakdowns.lob, "lob")}</div>
    <div class="card"><h3>Top vendors by spend outside the program</h3>${bars(RUN.breakdowns.vendor.slice(0, 8), "vendor")}</div>
  </div>

  <div class="section card"><h3>By leak type</h3><table>
    <thead><tr><th>Type</th><th class="r">Bookings</th><th class="r">Spent outside</th><th class="r">Recoverable spend</th><th class="r">Savings (low–high)</th></tr></thead>
    <tbody>${RUN.breakdowns.leak_type.map((r) => `<tr><td>${typeTag(r.key)} ${esc(LT()[r.key])}</td>
      <td class="r">${N(int(r.n), { kind: "leaks", type: r.key })}</td>
      <td class="r">${r.leaked ? N(money(r.leaked), { kind: "leaks", type: r.key }) : '<span class="faint">in program</span>'}</td>
      <td class="r">${N(money(r.recoverable), { kind: "leaks", type: r.key, recoverable: "1" })}</td>
      <td class="r">${N(`${money(r.low)}–${money(r.high)}`, { kind: "leaks", type: r.key, recoverable: "1" })}</td></tr>`).join("")}</tbody></table>
    <p class="note">Savings = max(0, paid − in-program price) × realization (low ${pct(m.assumptions.realization.low, 0)} / base ${pct(m.assumptions.realization.base, 0)} / high ${pct(m.assumptions.realization.high, 0)}), with the in-program price ±5%. Content-gap markets and loyalty stays at non-preferred chains are excluded from recoverable. Assumptions, not measurements.</p>
  </div>`;
}

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const shorten = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
function fmtMonth(iso) { const d = new Date(iso + "T00:00:00"); return d.toLocaleString("en-US", { month: "short", year: "numeric" }); }

/* ---------------- leak detail ---------------- */
async function leakDetail(cid, leakId) {
  const cl = RUN.clusters.find((c) => c.id === cid);
  if (!cl) return overview();
  $app.innerHTML = `<p class="loading muted">Loading evidence…</p>`;
  const [leaks, recs, trips] = await Promise.all([load("leaks"), load("records"), load("trips")]);
  const byId = Object.fromEntries(leaks.map((u) => [u.id, u]));
  const u = byId[leakId] || byId[cl.members[0]];
  const trip = trips[u.trip];
  const cites = (cl.citations || []).map((id) => `<a class="cite" href="javascript:openRecord('${id}')">${esc(id)}</a>`).join("");
  const fs = fixState()[cl.id];

  $app.innerHTML = `
  <a class="back" href="#/">← Overview</a>
  <div class="detail-head">
    <div class="muted" style="font-size:13px">${cl.types.map(typeTag).join(" ")} ${esc(cl.types.map((t) => LT()[t]).join(" · "))} · ${esc(RC()[cl.root_cause])}</div>
    <h1>${esc(cl.title)}</h1>
    <div class="cause"><b>Root cause.</b> ${esc(cl.cause_text || "")}</div>
    ${cl.explanation ? `<div class="explain">${esc(cl.explanation)}</div>` : ""}
    ${cites ? `<div class="note">Cited records: ${cites}</div>` : ""}
    <div class="note faint">Text by ${esc(cl.text_by)}. Every dollar figure is computed by code.</div>
  </div>

  <div class="grid g4 section">
    <div class="card stat"><div class="k">Bookings in this leak</div><div class="v">${N(int(cl.n), { kind: "leaks", cluster: cl.id })}</div></div>
    <div class="card stat"><div class="k">Spent outside the program</div><div class="v">${cl.leaked ? N(money(cl.leaked), { kind: "leaks", cluster: cl.id }) : '<span class="faint" style="font-size:18px">in program</span>'}</div></div>
    <div class="card stat"><div class="k">Recoverable spend</div><div class="v">${N(money(cl.recoverable_spend), { kind: "leaks", cluster: cl.id, recoverable: "1" })}</div></div>
    <div class="card stat"><div class="k">Recoverable savings</div><div class="v">${savingsRange(cl.savings, { kind: "leaks", cluster: cl.id, recoverable: "1" })}</div><div class="s">base ${money(cl.savings.base)}</div></div>
  </div>

  <div class="section"><h2>One booking, opened <span class="muted" style="font-weight:400;font-size:14px">· ${esc(u.id)} · ${esc(u.city || "")} · ${esc(u.date)} · traveler ${esc(u.emp)} (hashed) · ${esc(u.lob)}</span></h2>
    <div class="ev-grid">${evidence(u, trip, recs)}</div>
  </div>

  <div class="grid g2 section">
    <div class="card"><h3>In-program price vs. paid</h3>${priceCompare(u)}</div>
    <div class="card"><h3>Rebuilt trip</h3>${timeline(trip, u, recs)}</div>
  </div>

  <div class="section card fix ${fs || ""}" id="fixcard">
    <div><div class="muted" style="font-size:12.5px">Proposed fix · owner: ${esc(cl.fix_owner)}</div>
      <div style="font-size:16.5px;margin-top:4px">${esc(cl.fix)}</div>
      <div class="meta">${savingsRange(cl.savings, { kind: "leaks", cluster: cl.id, recoverable: "1" })} recoverable savings across ${int(cl.n)} bookings</div></div>
    <div>${fixButtons(cl.id)}</div>
  </div>

  <div class="section"><h2>All bookings in this leak</h2>
    <div class="card" style="padding:6px 12px">${leakTable(cl.members.slice(0, 50).map((id) => byId[id]), cl.id)}</div>
    ${cl.members.length > 50 ? `<p class="note">${N(`Show all ${int(cl.n)}`, { kind: "leaks", cluster: cl.id })}</p>` : ""}
  </div>`;
}

function fixButtons(id) {
  const s = fixState()[id];
  if (s) return `<div class="btns"><span class="status ${s === "approved" ? "ok" : "no"}">${s === "approved" ? "✓ Approved" : "Rejected"}</span><button onclick="decide('${id}', null)">Undo</button></div>`;
  return `<div class="btns"><button class="primary" onclick="decide('${id}','approved')">Approve</button><button onclick="decide('${id}','rejected')">Reject</button></div>`;
}
window.decide = (id, v) => { setFix(id, v); route(); };
window.resetFixes = () => { localStorage.removeItem(FIXKEY); route(); };

const REC_FIELDS = {
  card: [["date", "Charged"], ["posted", "Posted"], ["merchant", "Merchant"], ["mcc", "Category code"], ["chain", "Chain code"], ["city", "City"], ["amount_usd", "Billed (USD)"], ["amount_local", "Local amount"], ["currency", "Currency"], ["ticket", "Ticket"], ["route", "Routing"], ["dates", "Stay"], ["supplier", "Normalized"], ["norm_method", "Normalized by"]],
  expense: [["date", "Date"], ["type", "Expense type"], ["merchant", "Vendor"], ["amount_usd", "Amount (USD)"], ["payment", "Payment"], ["card_txn", "Card txn"], ["city", "City"], ["dates", "Dates"], ["comment", "Comment (scrubbed)"]],
  booking: [["type", "Segment"], ["pnr", "PNR"], ["date", "Booked"], ["merchant", "Supplier"], ["route", "Route"], ["ticket", "Ticket"], ["dates", "Dates"], ["amount_usd", "Fare (USD)"], ["rate_code", "Rate code"], ["negotiated", "Negotiated"], ["nightly", "Nightly"], ["currency", "Currency"], ["channel", "Channel"]],
  invoice: [["invoice", "Invoice"], ["date", "Date"], ["service", "Service"], ["description", "Description"], ["amount_local", "Amount"], ["currency", "Currency"], ["city", "City"], ["name_match", "Traveler matched by"]],
};
const SRC_LABEL = { card: "Card feed", expense: "Expense entry", booking: "Program booking", invoice: "Regional agency invoice" };

function recCard(r, hl) {
  const f = REC_FIELDS[r.source] || [];
  const rows = f.filter(([k]) => r[k] !== "" && r[k] != null).map(([k, l]) =>
    `<dt>${l}</dt><dd>${k.startsWith("amount") ? (k === "amount_usd" ? money(r[k], { exact: true }) : int(r[k])) : esc(r[k])}</dd>`).join("");
  return `<div class="ev ${hl ? "hl" : ""}"><div class="src"><span>${SRC_LABEL[r.source] || r.source}</span><a class="cite" href="javascript:openRecord('${r.id}')">${esc(r.id)}</a></div><dl>${rows}</dl></div>`;
}

function evidence(u, trip, recs) {
  const ids = new Set(u.records);
  if (trip) for (const x of [...trip.legs, ...trip.stays]) x.records.forEach((i) => ids.add(i));
  const all = [...ids].map((i) => recs[i]).filter(Boolean);
  const order = { card: 0, expense: 1, invoice: 2, booking: 3 };
  all.sort((a, b) => order[a.source] - order[b.source]);
  let html = all.slice(0, 7).map((r) => recCard(r, r.id === u.id)).join("");
  const missing = {
    L1: "No program booking for this ticket, traveler or dates.",
    L2: "No program hotel booking for this traveler, city and nights.",
    L3: "No program hotel booking for this traveler, city and nights.",
    L4: "Program flight found, but no program hotel booking for these nights.",
    L5: "No program booking: the trip went through a regional agency.",
    L9: `Program booking at a negotiated property, booked at ${esc(u.signals.rate_code)} instead of the negotiated rate.`,
  }[u.type];
  html += `<div class="ev missing"><div class="src"><span>Program</span></div>${missing}</div>`;
  return html;
}

function priceCompare(u) {
  const cf = u.cf;
  if (cf == null) return `<p>Paid ${money(u.paid, { exact: true })}. No in-program price: ${esc(u.cf_basis)}. Not counted as recoverable.</p>`;
  const max = Math.max(u.paid, cf);
  return `<div class="cmp">
    <div class="row"><span>Paid</span><div class="bar"><b style="width:${(u.paid / max) * 100}%"></b></div><span class="r">${money(u.paid, { exact: true })}</span></div>
    <div class="row"><span>In program</span><div class="bar"><i style="width:${(cf / max) * 100}%;background:var(--ink)"></i></div><span class="r">${money(cf, { exact: true })}</span></div>
  </div>
  <p class="note">Basis: ${esc(u.cf_basis)}. Gap ${money(Math.max(0, u.paid - cf), { exact: true })}; savings for this booking ${money(u.savings.low, { exact: true })}–${money(u.savings.high, { exact: true })} (base ${money(u.savings.base, { exact: true })}). ${u.recoverable ? "Recoverable." : "Not recoverable (" + esc(RC()[u.root_cause]) + ")."} Root cause: ${esc(RC()[u.root_cause])} <span class="faint">(${esc(u.cause_method)})</span>.</p>
  ${u.comment ? `<p class="note">Expense comment, names removed: “${esc(u.comment)}”</p>` : ""}`;
}

function timeline(trip, u, recs) {
  if (!trip) return `<p class="muted">No trip rebuilt.</p>`;
  const items = [];
  for (const l of trip.legs) items.push({ label: `Flight ${l.origin || "?"} → ${l.dest || "?"}`, kind: l.kind, s: l.dep, e: l.dep, recs: l.records });
  for (const s of trip.stays) items.push({ label: `Hotel · ${s.city || "unknown city"}`, kind: s.kind, s: s.start, e: s.end || s.start, recs: s.records });
  const ds = items.flatMap((i) => [i.s, i.e]).filter(Boolean).map((d) => new Date(d + "T00:00:00").getTime());
  if (!ds.length) return `<p class="muted">No dated items.</p>`;
  const t0 = Math.min(...ds) - 864e5, t1 = Math.max(...ds) + 864e5;
  const pos = (d) => ((new Date(d + "T00:00:00").getTime() - t0) / (t1 - t0)) * 100;
  const KIND = { program_air: "program", direct_air: "direct with airline", agency_air: "regional agency", program_hotel: "program", direct_hotel: "direct with hotel", ota_hotel: "OTA", agency_hotel: "regional agency" };
  const rows = items.map((i) => {
    const leak = i.recs.includes(u.id) || ["direct_air", "direct_hotel", "ota_hotel", "agency_air", "agency_hotel"].includes(i.kind) || (u.type === "L9" && i.kind === "program_hotel");
    const left = pos(i.s), w = Math.max(1.5, pos(i.e) - left);
    return `<div class="tl-row"><div>${esc(i.label)} <span class="faint">· ${KIND[i.kind] || i.kind}</span></div>
      <div class="tl-track"><div class="tl-seg ${leak ? "leak" : ""}" style="left:${left}%;width:${w}%" title="${esc(i.s)} → ${esc(i.e)}"></div></div></div>`;
  }).join("");
  const f = (t) => new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric" });
  return `<div class="timeline">${rows}<div class="tl-axis"><span>${f(t0)}</span><span>${f(t1)}</span></div></div>
    <p class="note">Trip ${esc(trip.id)} · anchored on ${esc(trip.anchor.replace("_", " "))}. Orange = bought outside the program (or off-contract rate).</p>`;
}

function leakTable(list, cluster) {
  return `<table><thead><tr><th>Booking</th><th>Type</th><th>Date</th><th>City</th><th>Vendor</th><th>Cause</th><th class="r">Paid</th><th class="r">In program</th><th class="r">Savings (base)</th></tr></thead><tbody>` +
    list.map((u) => `<tr class="click" onclick="${cluster ? `location.hash='#/leak/${cluster}/${u.id}'` : `openRecord('${u.id}')`}">
      <td class="mono">${esc(u.id)}</td><td>${typeTag(u.type)}</td><td>${esc(u.date)}</td><td>${esc(u.city)}</td><td>${esc(u.vendor)}</td>
      <td>${esc(RC()[u.root_cause])}</td><td class="r">${money(u.paid, { exact: true })}</td>
      <td class="r">${u.cf != null ? money(u.cf, { exact: true }) : "—"}</td><td class="r">${money(u.savings.base, { exact: true })}</td></tr>`).join("") + `</tbody></table>`;
}

/* ---------------- fixes ---------------- */
function fixes() {
  const st = fixState();
  const list = RUN.clusters.slice(0, 20);
  const sum = (pred) => list.filter(pred).reduce((a, c) => ({ low: a.low + c.savings.low, base: a.base + c.savings.base, high: a.high + c.savings.high, n: a.n + 1 }), { low: 0, base: 0, high: 0, n: 0 });
  const ap = sum((c) => st[c.id] === "approved"), pend = sum((c) => !st[c.id]), all = sum(() => true);
  $app.innerHTML = `
  <div class="eyebrow">Proposed fixes for the top ${list.length} leaks. Approving a fix adds its savings range to the approved total. <a href="javascript:resetFixes()">Reset decisions</a></div>
  <h1 class="hero" style="font-size:38px">Approved: <span class="num">${money(ap.low)}–${money(ap.high)}</span> <span class="muted" style="font-size:22px;font-weight:500">recoverable savings · ${ap.n} of ${list.length} fixes</span></h1>
  <div class="totals section" style="margin-top:18px">
    <div class="stat"><div class="k">Pending</div><div class="v" style="font-size:20px">${money(pend.low)}–${money(pend.high)} · ${pend.n}</div></div>
    <div class="stat"><div class="k">All proposed</div><div class="v" style="font-size:20px">${money(all.low)}–${money(all.high)}</div></div>
    <div class="stat"><div class="k">Whole run (all leaks)</div><div class="v" style="font-size:20px">${savingsRange(RUN.headline.savings, { kind: "leaks", recoverable: "1" })}</div></div>
  </div>
  <div class="section">${list.map((cl) => `
    <div class="card fix ${st[cl.id] || ""}">
      <div>
        <div class="muted" style="font-size:12.5px">${cl.types.map(typeTag).join(" ")} ${esc(RC()[cl.root_cause])} · owner: ${esc(cl.fix_owner)}</div>
        <div style="font-size:16px;margin-top:4px;font-weight:560">${esc(cl.fix)}</div>
        <div class="meta"><a href="#/leak/${cl.id}">${esc(cl.title)} →</a> · ${N(int(cl.n) + " bookings", { kind: "leaks", cluster: cl.id })}${cl.leaked ? " · " + N(money(cl.leaked) + " outside program", { kind: "leaks", cluster: cl.id }) : ""}</div>
      </div>
      <div style="text-align:right"><div class="amt">${savingsRange(cl.savings, { kind: "leaks", cluster: cl.id, recoverable: "1" })}</div>
        <div class="meta" style="margin-bottom:10px">base ${money(cl.savings.base)}</div>${fixButtons(cl.id)}</div>
    </div>`).join("")}</div>`;
}

/* ---------------- evals ---------------- */
function evals() {
  const v0 = RUN.evals.v0?.summary, v1 = RUN.evals.v1.summary, e1 = RUN.evals.v1;
  const rows = [
    ["Leak detection precision", "precision", "pct", "decoys and program bookings count as negatives"],
    ["Leak detection recall", "recall", "pct", ""],
    ["F1", "f1", "pct", ""],
    ["Decoys flagged", "decoys_flagged", "decoys", "bag/seat fees, conference fees, hotel incidentals, refunded personal travel, supplier name variants, program agency fees"],
    ["Leak type accuracy", "leak_type_accuracy", "pct", "on correctly flagged bookings"],
    ["Root-cause accuracy", "root_cause_accuracy", "pct", "vs planted cause"],
    ["Leaked-spend error", "leaked_spend_error", "err", "estimated vs planted dollars"],
    ["Recoverable-spend error", "recoverable_spend_error", "err", ""],
    ["Savings (price-gap) error", "savings_gap_error", "err", "paid − in-program price, on recoverable leaks, vs planted"],
    ["Record-linking precision", "link_precision", "pct", "card ↔ program booking"],
    ["Record-linking recall", "link_recall", "pct", ""],
    ["Merchant normalization accuracy", "merchant_accuracy", "pct", ""],
    ["Personal data found in model prompts", "pii_in_prompts", "pii", ""],
  ];
  const fmt = (s, k, t) => {
    if (!s) return "—";
    const v = s[k];
    if (t === "pct") return pct(v);
    if (t === "err") return (v >= 0 ? "+" : "") + pct(v);
    if (t === "decoys") return `${int(v)} of ${int(s.decoys_total)}`;
    if (t === "pii") return `${int(v)} in ${int(s.prompts_checked)} prompts`;
    return v;
  };
  const delta = (k, t) => {
    if (!v0) return "";
    let d = v1[k] - v0[k];
    if (t === "err") d = Math.abs(v1[k]) - Math.abs(v0[k]);
    if (Math.abs(d) < (t === "pct" || t === "err" ? 0.0005 : 1e-9)) return `<span class="faint">no change</span>`;
    const better = t === "err" || k === "decoys_flagged" || k === "pii_in_prompts" ? d < 0 : d > 0;
    const txt = t === "pct" ? (d > 0 ? "+" : "") + (d * 100).toFixed(1) + " pts" : t === "err" ? (d > 0 ? "+" : "") + (d * 100).toFixed(1) + " pts abs. error" : (d > 0 ? "+" : "") + d;
    return `<span class="${better ? "delta-up" : "delta-down"}">${txt}</span>`;
  };
  const pt = e1.per_type, pt0 = RUN.evals.v0?.per_type || [];
  $app.innerHTML = `
  <div class="eyebrow">Scored against the planted ground truth: every synthetic trip carries its true channel, leak type, root cause, amount, in-program price and decoy flag, hidden from the pipeline.</div>
  <h1 class="hero" style="font-size:38px">Evals: v0 → v1</h1>
  <div class="card section" style="padding:6px 12px"><table>
    <thead><tr><th>Metric</th><th class="r">v0</th><th class="r">v1</th><th class="r">Change</th><th>Notes</th></tr></thead>
    <tbody>${rows.map(([l, k, t, n]) => `<tr><td>${l}</td><td class="r">${fmt(v0, k, t)}</td><td class="r"><b>${fmt(v1, k, t)}</b></td><td class="r">${delta(k, t)}</td><td class="faint" style="font-size:12.5px">${n}</td></tr>`).join("")}</tbody>
  </table></div>
  <div class="grid g2 section">
    <div class="card"><h3>What changed in v1</h3><p>${esc(RUN.meta.version_notes?.[1] || "")}</p><p class="note">v0's biggest miss (regional-agency recall ${pt0.find((x) => x.type === "L5") ? pct(pt0.find((x) => x.type === "L5").recall) : "—"}): ${esc(RUN.meta.version_notes?.miss || "")}</p></div>
    <div class="card"><h3>Known weak spots (v1)</h3><ul style="margin:0;padding-left:18px">${(RUN.meta.weak_spots || []).map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>
  </div>
  <div class="card section"><h3>By leak type (v1)</h3><table>
    <thead><tr><th>Type</th><th class="r">Planted</th><th class="r">Flagged</th><th class="r">Precision</th><th class="r">Recall v0</th><th class="r">Recall v1</th></tr></thead>
    <tbody>${pt.map((r) => { const o = pt0.find((x) => x.type === r.type); return `<tr><td>${typeTag(r.type)} ${esc(LT()[r.type])}</td><td class="r">${int(r.truth)}</td><td class="r">${int(r.flagged)}</td><td class="r">${pct(r.precision)}</td><td class="r">${o ? pct(o.recall) : "—"}</td><td class="r"><b>${pct(r.recall)}</b></td></tr>`; }).join("")}</tbody></table></div>
  <div class="grid g2 section">
    <div class="card"><h3>Root cause by method (v1)</h3><table><thead><tr><th>Decided by</th><th class="r">Bookings</th><th class="r">Accuracy</th></tr></thead><tbody>
      ${Object.entries(e1.root_cause.by_method).map(([k, v]) => `<tr><td>${esc(k)}</td><td class="r">${int(v.n)}</td><td class="r">${pct(v.accuracy)}</td></tr>`).join("")}</tbody></table>
      <p class="note">“rule” = signals in the data settle it; “model” = the small model read the scrubbed comment and signals; “fallback” = keyword rules when the model is unavailable.</p></div>
    <div class="card"><h3>Dollars (v1)</h3><table><tbody>
      <tr><td>Planted leaked spend</td><td class="r">${money(e1.dollars.true_leaked, { exact: true })}</td></tr>
      <tr><td>Estimated leaked spend</td><td class="r">${money(e1.dollars.est_leaked, { exact: true })}</td></tr>
      <tr><td>Planted recoverable spend</td><td class="r">${money(e1.dollars.true_recoverable, { exact: true })}</td></tr>
      <tr><td>Estimated recoverable spend</td><td class="r">${money(e1.dollars.est_recoverable, { exact: true })}</td></tr></tbody></table>
      <p class="note">Model calls this run: ${int(RUN.meta.llm.calls)} · cache hits ${int(RUN.meta.llm.cache_hits)} · spend $${RUN.meta.llm.spend_usd.toFixed(2)} · mode ${esc(RUN.meta.llm.mode)}.</p></div>
  </div>`;
}

/* ---------------- run ---------------- */
let runTimer = null;
async function runView() {
  const evs = await load("events");
  const start = evs.find((e) => e.stage === "run" && e.status === "start");
  const stages = start?.stages || [];
  const workers = start?.workers || 8;
  $app.innerHTML = `
  <div class="eyebrow">${LIVE ? "Local server detected: this starts a real run of the pipeline on this machine." : "Static site: this replays the recorded run at real speed. Run <span class=mono>uv run python server.py</span> locally for a live run."}</div>
  <div style="display:flex;align-items:center;gap:24px;flex-wrap:wrap">
    <h1 class="hero" style="font-size:38px">Pipeline run</h1>
    <button class="primary big" id="go">${LIVE ? "Start live run" : "Replay recorded run"}</button>
    <div class="clock" id="clock">0.0s</div>
  </div>
  <div class="grid g2 section" style="grid-template-columns:1.25fr 1fr">
    <div class="card"><h3>Stages</h3><div id="stages">${stages.map((s) => `<div class="stage" id="st-${s.key}"><span class="sdot"></span><span>${esc(s.label)}</span><div class="bar"><b style="width:0%"></b></div><span class="r faint cnt"></span><div class="msg"></div></div>`).join("")}</div></div>
    <div class="card"><h3>Parallel workers</h3><div class="lanes" id="lanes">${Array.from({ length: workers }, (_, i) => `<div class="lane"><span>worker ${i + 1}</span><div class="cells" id="w-${i}"></div></div>`).join("")}</div>
      <div class="legend sw" style="margin-top:14px"><span class="normalize">merchant batches</span><span class="link">traveler shards</span><span class="root_cause">root-cause batches</span><span class="explain">explanations</span></div>
      <h3 style="margin-top:18px">Log</h3><div class="log" id="log"></div></div>
  </div>
  <div id="result" class="section"></div>`;
  document.getElementById("go").onclick = () => (LIVE ? startLive() : replay(evs));
}

function resetRunUI() {
  document.querySelectorAll(".stage").forEach((el) => { el.querySelector(".sdot").className = "sdot"; el.querySelector(".bar b").style.width = "0%"; el.querySelector(".cnt").textContent = ""; el.querySelector(".msg").textContent = ""; });
  document.querySelectorAll(".cells").forEach((c) => (c.innerHTML = ""));
  document.getElementById("log").textContent = "";
  document.getElementById("result").innerHTML = "";
}

function applyEvent(e) {
  const el = document.getElementById("st-" + e.stage);
  if (el) {
    const dot = el.querySelector(".sdot");
    dot.className = "sdot " + (e.status === "done" ? "done" : "running");
    if (e.total) {
      el.querySelector(".bar b").style.width = Math.min(100, ((e.done || 0) / e.total) * 100) + "%";
      el.querySelector(".cnt").textContent = `${int(e.done || 0)}/${int(e.total)}`;
    } else if (e.status === "done") el.querySelector(".bar b").style.width = "100%";
    if (e.msg) el.querySelector(".msg").textContent = e.msg;
  }
  if (e.worker != null && ["link", "normalize", "explain", "root_cause"].includes(e.stage)) {
    const lane = document.getElementById("w-" + e.worker);
    if (lane) lane.insertAdjacentHTML("beforeend", `<span class="cell ${e.stage}" title="${esc(e.stage)} ${esc(e.msg || "")}"></span>`);
  }
  if (e.msg && (e.status !== "running" || e.stage === "link" || e.stage === "explain")) {
    const log = document.getElementById("log");
    log.textContent += `[${(e.t ?? 0).toFixed(1)}s] ${e.stage}: ${e.msg}\n`;
    log.scrollTop = log.scrollHeight;
  }
  const clk = document.getElementById("clock");
  if (clk && e.t != null) clk.textContent = e.t.toFixed(1) + "s";
  if (e.stage === "run" && e.status === "done" && e.headline) showRunResult(e.headline);
  if (e.status === "error") document.getElementById("result").innerHTML = `<div class="card">Run failed: ${esc(e.msg)}</div>`;
}

function showRunResult(h) {
  document.getElementById("result").innerHTML = `<div class="card"><div class="muted" style="font-size:13px">Result</div>
    <div style="font-size:28px;font-weight:650;letter-spacing:-.02em;margin-top:4px"><span class="acc">${money(h.outside_spend)}</span> of ${money(h.total_spend)} travel spend is outside the program · ${money(h.savings.low)}–${money(h.savings.high)} recoverable</div>
    <p><a href="#/">Open the x-ray →</a></p></div>`;
}

function replay(evs) {
  resetRunUI();
  clearTimeout(runTimer);
  const go = document.getElementById("go");
  go.disabled = true;
  const t0 = performance.now();
  let i = 0;
  const tick = () => {
    const now = (performance.now() - t0) / 1000;
    while (i < evs.length && evs[i].t <= now) applyEvent(evs[i++]);
    const clk = document.getElementById("clock");
    if (clk) clk.textContent = now.toFixed(1) + "s";
    if (i < evs.length) runTimer = setTimeout(tick, 50);
    else go.disabled = false;
  };
  tick();
}

function startLive() {
  resetRunUI();
  const go = document.getElementById("go");
  go.disabled = true;
  go.textContent = "Running…";
  const t0 = performance.now();
  const clockTimer = setInterval(() => { const c = document.getElementById("clock"); if (c) c.textContent = ((performance.now() - t0) / 1000).toFixed(1) + "s"; }, 100);
  const es = new EventSource("/api/run");
  es.onmessage = (m) => applyEvent(JSON.parse(m.data));
  es.addEventListener("end", async () => {
    es.close();
    clearInterval(clockTimer);
    for (const k of Object.keys(cache)) delete cache[k];
    RUN = await load("run");
    go.disabled = false;
    go.textContent = "Start live run";
  });
  es.onerror = () => { es.close(); clearInterval(clockTimer); go.disabled = false; go.textContent = "Start live run"; };
}

/* ---------------- records ---------------- */
const SPEND_FILTERS = ["status", "category", "region", "lob", "vendor", "leak", "city"];
const LEAK_FILTERS = ["type", "root_cause", "cluster", "recoverable", "region", "lob", "category", "vendor", "in_program", "city"];

async function records(p) {
  const kind = p.kind === "leaks" ? "leaks" : "spend";
  const limit = +(p.limit || 100);
  $app.innerHTML = `<p class="loading muted">Loading records…</p>`;
  let html = "";
  const chips = Object.entries(p).filter(([k]) => !["kind", "limit"].includes(k))
    .map(([k, v]) => `<span class="chip">${esc(k)} = <b>${esc(k === "cluster" ? (RUN.clusters.find((c) => c.id === v)?.title || v) : v)}</b></span>`).join("");
  if (kind === "spend") {
    const sp = await load("spend");
    const ci = Object.fromEntries(sp.cols.map((c, i) => [c, i]));
    let rows = sp.rows;
    for (const f of SPEND_FILTERS) if (p[f] != null) rows = rows.filter((r) => String(r[ci[f]]) === p[f]);
    rows = rows.slice().sort((a, b) => b[ci.usd] - a[ci.usd]);
    const total = rows.reduce((a, r) => a + r[ci.usd], 0);
    html = `<div class="eyebrow">Travel spend lines (card lines, agency invoice lines, program bookings) behind the number you clicked.</div>
      <div class="filters">${chips || '<span class="chip">all travel spend</span>'}<a class="chip" href="#/records?kind=spend">clear</a></div>
      <div class="sum">${int(rows.length)} records · ${money(total, { exact: true })}</div>
      <div class="card section" style="padding:6px 12px;margin-top:16px"><table><thead><tr><th>Record</th><th>Source</th><th>Vendor</th><th>City</th><th>Category</th><th>Status</th><th>Region</th><th>Line of business</th><th class="r">USD</th></tr></thead><tbody>
      ${rows.slice(0, limit).map((r) => `<tr class="click" onclick="openRecord('${r[ci.id]}', ${JSON.stringify(r).replace(/"/g, "&quot;")})"><td class="mono">${esc(r[ci.id])}</td><td>${esc(r[ci.source])}</td><td>${esc(r[ci.vendor])}</td><td>${esc(r[ci.city])}</td><td>${esc(r[ci.category])}</td>
        <td>${r[ci.status] === "leak" ? '<span class="tag acc">outside program</span>' : r[ci.rate_leak] ? '<span class="tag acc">off-contract rate</span>' : '<span class="tag">program</span>'}</td><td>${esc(r[ci.region])}</td><td>${esc(r[ci.lob])}</td><td class="r">${money(r[ci.usd], { exact: true })}</td></tr>`).join("")}
      </tbody></table></div>`;
    if (rows.length > limit) html += `<p class="note"><a href="${q({ ...p, limit: limit + 400 })}">Show more</a> · sorted by amount</p>`;
  } else {
    const leaks = await load("leaks");
    let rows = leaks;
    const cl = p.cluster ? RUN.clusters.find((c) => c.id === p.cluster) : null;
    if (cl) { const s = new Set(cl.members); rows = rows.filter((u) => s.has(u.id)); }
    for (const f of LEAK_FILTERS) {
      if (p[f] == null || f === "cluster") continue;
      if (f === "recoverable") rows = rows.filter((u) => String(+u.recoverable) === p[f]);
      else if (f === "in_program") rows = rows.filter((u) => String(+u.in_program) === p[f]);
      else rows = rows.filter((u) => String(u[f]) === p[f]);
    }
    rows = rows.slice().sort((a, b) => b.savings.base - a.savings.base || b.paid - a.paid);
    const s = rows.reduce((a, u) => ({ leaked: a.leaked + u.leaked, rec: a.rec + u.recoverable_spend, low: a.low + u.savings.low, base: a.base + u.savings.base, high: a.high + u.savings.high }), { leaked: 0, rec: 0, low: 0, base: 0, high: 0 });
    html = `<div class="eyebrow">Flagged bookings behind the number you clicked. Click a row to see its records.</div>
      <div class="filters">${chips}<a class="chip" href="#/records?kind=leaks">clear</a></div>
      <div class="sum">${int(rows.length)} bookings · ${money(s.leaked, { exact: true })} outside program · ${money(s.rec, { exact: true })} recoverable spend · ${money(s.low, { exact: true })}–${money(s.high, { exact: true })} savings</div>
      <div class="card section" style="padding:6px 12px;margin-top:16px">${leakTable(rows.slice(0, limit), null)}</div>`;
    if (rows.length > limit) html += `<p class="note"><a href="${q({ ...p, limit: limit + 400 })}">Show more</a></p>`;
  }
  $app.innerHTML = html;
}

/* ---------------- record drawer ---------------- */
window.openRecord = async (id, spendRow) => {
  const [recs, leaks] = await Promise.all([load("records"), load("leaks")]);
  const r = recs[id];
  const u = leaks.find((x) => x.id === id);
  let html = `<button class="x" onclick="closeDrawer()">Close</button><h2 class="mono" style="font-size:16px">${esc(id)}</h2>`;
  if (r) {
    html += `<div class="muted" style="margin-bottom:12px">${SRC_LABEL[r.source] || r.source}</div><dl>` +
      Object.entries(r).filter(([k, v]) => v !== "" && v != null && k !== "id").map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("") + `</dl>`;
  } else if (spendRow) {
    html += `<p class="muted">Program spend line.</p><dl>` + ["id", "source", "usd", "category", "status", "trip", "vendor", "leak", "region", "lob", "rate_leak", "city"].map((k, i) => `<dt>${k}</dt><dd>${esc(spendRow[i])}</dd>`).join("") + `</dl>`;
  }
  if (u) {
    const cl = RUN.clusters.find((c) => c.members.includes(u.id));
    html += `<h3 style="margin-top:20px">Flagged as ${u.type} · ${esc(LT()[u.type])}</h3><dl>
      <dt>Root cause</dt><dd>${esc(RC()[u.root_cause])} (${esc(u.cause_method)})</dd>
      <dt>Paid</dt><dd>${money(u.paid, { exact: true })}</dd><dt>In program</dt><dd>${u.cf != null ? money(u.cf, { exact: true }) : "—"} · ${esc(u.cf_basis)}</dd>
      <dt>Savings</dt><dd>${money(u.savings.low, { exact: true })}–${money(u.savings.high, { exact: true })}</dd>
      <dt>Recoverable</dt><dd>${u.recoverable ? "yes" : "no"}</dd><dt>Evidence</dt><dd>${u.records.map((x) => `<a class="cite" href="javascript:openRecord('${x}')">${x}</a>`).join(" ")}</dd></dl>
      ${cl ? `<p><a href="#/leak/${cl.id}/${u.id}">Open in “${esc(cl.title)}” →</a></p>` : ""}`;
  }
  $drawer.innerHTML = html;
  $drawer.hidden = false;
};
window.closeDrawer = () => { $drawer.hidden = true; };
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

/* ---------------- boot ---------------- */
(async function boot() {
  try {
    const h = await fetch("/api/health", { cache: "no-store" });
    LIVE = h.ok && (await h.json()).live;
  } catch { LIVE = false; }
  RUN = await load("run");
  window.addEventListener("hashchange", route);
  route();
})();
