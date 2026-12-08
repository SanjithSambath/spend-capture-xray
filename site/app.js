/* Spend Capture. Vanilla JS, no build step. Every number on screen is read from data/*.json (one pipeline run). */
const $app = document.getElementById("app");
const $drawer = document.getElementById("drawer");
const $scrim = document.getElementById("scrim");
const cache = {};
let RUN = null;
let LIVE = false;

const load = (name) => (cache[name] ||= fetch(`data/${name}.json`).then((r) => r.json()));
/* Must match shard() in xray/site_data.py */
const shard = (id) => { let h = 0; for (let i = 0; i < id.length; i++) h = (Math.imul(h, 31) + id.charCodeAt(i)) >>> 0; return String(h % 64).padStart(2, "0"); };
async function loadIndex() {
  return (cache._index ||= load("leaks_index").then((d) => d.rows.map((r) => {
    const o = Object.fromEntries(d.cols.map((c, i) => [c, r[i]]));
    o.savings = { low: o.s_low, base: o.s_base, high: o.s_high };
    o.in_program = !!o.in_program;
    o.recoverable = !!o.recoverable;
    return o;
  })));
}
const loadBundle = async (id) => (await load(`leak/${shard(id)}`))[id];   /* { leak, trip, records } */
const loadRec = async (id) => (await load(`rec/${shard(id)}`))[id];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/* ---------------- formatting ---------------- */
function money(v, opts = {}) {
  const a = Math.abs(v), s = v < 0 ? "-" : "";
  if (opts.exact) return s + "$" + a.toLocaleString("en-US", { maximumFractionDigits: 0 });
  if (a >= 1e6) return s + "$" + (a / 1e6).toFixed(a >= 1e7 ? 1 : 2) + "M";
  if (a >= 1e4) return s + "$" + Math.round(a / 1e3) + "K";
  if (a >= 1e3) return s + "$" + (a / 1e3).toFixed(1) + "K";
  return s + "$" + Math.round(a).toLocaleString("en-US");
}
const range = (s) => `${money(s.low)} – ${money(s.high)}`;
const pct = (v, d = 1) => (v * 100).toFixed(v > 0.999 && v < 1 ? 2 : d) + "%";
const int = (v) => Number(v).toLocaleString("en-US");
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);
const fmtDate = (iso) => (iso ? new Date(iso + "T00:00:00").toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "");
const fmtMonth = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-US", { month: "short", year: "numeric" });
const q = (o) => "#/records?" + new URLSearchParams(o).toString();
const link = (text, query, cls = "") => `<a class="num-link ${cls}" href="${q(query)}" title="View records">${text}</a>`;
const LT = () => RUN.labels.leak_types;
const RC = () => RUN.labels.root_causes;
const LT_SHORT = { L1: "Air direct", L2: "Hotel direct", L3: "Hotel via OTA", L4: "Hotel not attached", L5: "Regional agency", L9: "Off-contract rate" };
const typeChip = (t) => `<span class="chip" title="${esc(LT()[t])}">${esc(LT_SHORT[t] || t)}</span>`;
const CATEGORY = { air: "Air", hotel: "Hotel", fees: "Agency fees", agency: "Agency, no invoice", other: "Other" };
const icon = (name) => `<svg class="ic" aria-hidden="true"><use href="#i-${name}"/></svg>`;

/* ---------------- fix decisions (local) ---------------- */
const FIXKEY = "spend-capture-fixes";
const fixState = () => JSON.parse(localStorage.getItem(FIXKEY) || "{}");
function setFix(id, v) {
  const s = fixState();
  if (v) s[id] = v; else delete s[id];
  localStorage.setItem(FIXKEY, JSON.stringify(s));
}
window.decide = (id, v) => { setFix(id, v); refresh(); };
/* Approved fixes, summed from the run's own savings ranges (one proposed fix per leak). */
function approved() {
  const st = fixState();
  const list = RUN.clusters.filter((c) => st[c.id] === "approved");
  return list.reduce((a, c) => ({ low: a.low + c.savings.low, base: a.base + c.savings.base, high: a.high + c.savings.high, n: a.n + 1 }), { low: 0, base: 0, high: 0, n: 0 });
}
const approvedLine = () => {
  const ap = approved();
  return ap.n ? `<span class="ok-text">Approved ${range(ap)}</span> · ${ap.n} of ${RUN.clusters.length} fixes` : `No fixes approved yet · <a href="#/fixes">Review fixes</a>`;
};
window.resetFixes = () => { localStorage.removeItem(FIXKEY); refresh(); };
function refresh() {
  const open = $drawer.dataset.open;
  route(true);
  if (open) reopenDrawer(open);
}

/* ---------------- sortable tables ---------------- */
const TABLES = {};
function table(id, cols, rows, opt = {}) {
  const t = (TABLES[id] = TABLES[id] || { sort: opt.sort, dir: opt.dir || "desc" });
  Object.assign(t, { cols, rows, opt });
  return `<div class="tbl-wrap" id="tbl-${id}">${tableInner(id)}</div>`;
}
function tableInner(id) {
  const { cols, rows, opt, sort, dir } = TABLES[id];
  let data = rows.slice();
  const col = cols.find((c) => c.key === sort);
  if (col) {
    const v = col.sortVal || ((r) => r[col.key]);
    data.sort((a, b) => { const x = v(a), y = v(b); const c = typeof x === "string" ? String(x).localeCompare(String(y)) : (x ?? -Infinity) - (y ?? -Infinity); return dir === "asc" ? c : -c; });
  }
  const limit = opt.limit || data.length;
  TABLES[id].view = data;
  const head = cols.map((c) => {
    const on = c.key === sort;
    const sortable = c.sortable !== false;
    return `<th class="${c.align === "r" ? "r" : ""} ${sortable ? "sortable" : ""} ${on ? "on" : ""}" ${sortable ? `onclick="sortTable('${id}','${c.key}')"` : ""} style="${c.width ? `width:${c.width}` : ""}">${esc(c.label)}${sortable ? `<span class="sort">${on ? (dir === "asc" ? "▲" : "▼") : ""}</span>` : ""}</th>`;
  }).join("");
  const body = data.slice(0, limit).map((r, i) => `<tr class="${opt.onRow ? "click" : ""} ${opt.rowClass ? opt.rowClass(r) : ""}" ${opt.onRow ? `onclick="rowClick('${id}',${i})"` : ""}>${cols.map((c) => `<td class="${c.align === "r" ? "r" : ""} ${c.cls || ""}">${c.fmt ? c.fmt(r[c.key], r) : esc(r[c.key])}</td>`).join("")}</tr>`).join("");
  const empty = !data.length ? `<tr><td colspan="${cols.length}" class="empty">${esc(opt.empty || "No records match these filters.")}</td></tr>` : "";
  const foot = data.length > limit ? `<div class="tbl-foot">Showing ${int(limit)} of ${int(data.length)}. ${opt.more ? `<a href="${opt.more}">Show more</a>` : ""}</div>` : "";
  return `<table class="dt ${opt.dense === false ? "" : "dense"}"><thead><tr>${head}</tr></thead><tbody>${body}${empty}</tbody></table>${foot}`;
}
window.sortTable = (id, key) => {
  const t = TABLES[id];
  if (t.sort === key) t.dir = t.dir === "asc" ? "desc" : "asc";
  else { t.sort = key; t.dir = t.cols.find((c) => c.key === key)?.align === "r" ? "desc" : "asc"; }
  document.getElementById("tbl-" + id).innerHTML = tableInner(id);
};
window.rowClick = (id, i) => TABLES[id].opt.onRow(TABLES[id].view[i]);

/* ---------------- primitives ---------------- */
const pageHead = (title, sub, actions = "", crumbs = "") =>
  `<div class="page-head"><div>${crumbs ? `<div class="crumbs">${crumbs}</div>` : ""}<h1>${title}</h1>${sub ? `<div class="page-sub">${sub}</div>` : ""}</div><div class="page-actions">${actions}</div></div>`;
const kpi = (label, value, sub = "", href = "", cls = "") =>
  `<${href ? `a href="${href}"` : "div"} class="kpi ${cls} ${href ? "kpi-link" : ""}"><div class="kpi-label">${label}</div><div class="kpi-value">${value}</div>${sub ? `<div class="kpi-sub">${sub}</div>` : ""}</${href ? "a" : "div"}>`;
const panel = (title, body, opt = {}) =>
  `<section class="panel ${opt.cls || ""}">${title ? `<header class="panel-head"><h2>${title}</h2>${opt.right ? `<div class="panel-right">${opt.right}</div>` : ""}</header>` : ""}<div class="panel-body ${opt.flush ? "flush" : ""}">${body}</div></section>`;

function hbars(rows, field, label = (r) => r.key) {
  const max = Math.max(...rows.map((r) => r.total));
  return `<div class="hbars">${rows.map((r) => `<div class="hb">
    <div class="hb-label" title="${esc(label(r))}">${esc(label(r))}</div>
    <div class="hb-track"><span class="hb-total" style="width:${(r.total / max) * 100}%"></span><span class="hb-leak" style="width:${(r.leaked / max) * 100}%"></span></div>
    <div class="hb-val">${link(money(r.leaked), { kind: "spend", status: "leak", [field]: r.key }, "leak")}<span class="hb-of"> of ${link(money(r.total), { kind: "spend", [field]: r.key })}</span></div>
    <div class="hb-pct">${pct(r.share, 0)}</div></div>`).join("")}</div>`;
}
const usDate = (iso) => { const [y, mo, d] = iso.split("-"); return `${mo}/${d}/${y}`; };
const scope = () => `<div class="scope"><span>= <b>USD</b></span><span>= <b>${esc(RUN.meta.client.name)}</b> (synthetic)</span><span>= Booking date <b>${usDate(RUN.meta.period[0])} – ${usDate(RUN.meta.period[1])}</b></span><span>= Refunds <b>netted</b></span><span>= Program agency fees <b>included</b></span></div>`;
const legend = () => `<div class="legend"><span class="lg lg-in">In program</span><span class="lg lg-out">Outside program</span></div>`;

/* ---------------- router ---------------- */
let lastPath = "";
async function route(keepScroll) {
  const h = location.hash || "#/";
  const [path, qs] = h.slice(1).split("?");
  const parts = path.split("/").filter(Boolean);
  const params = Object.fromEntries(new URLSearchParams(qs || ""));
  const section = parts[0] === "leak" ? "leaks" : parts[0] || "overview";
  document.querySelectorAll(".rail nav a").forEach((a) => a.classList.toggle("on", a.dataset.nav === section));
  document.getElementById("crumb").textContent = { overview: "Overview", leaks: "Leaks", fixes: "Fix queue", evals: "Evals", run: "Pipeline run", records: "Records", method: "How it works" }[section] || "Overview";
  if (!keepScroll && path !== lastPath) { window.scrollTo(0, 0); closeDrawer(); }
  lastPath = path;
  try {
    if (!parts.length) return overview();
    if (parts[0] === "leaks") return leaksPage(params);
    if (parts[0] === "leak") return leakDetail(parts[1], parts[2]);
    if (parts[0] === "fixes") return fixes();
    if (parts[0] === "evals") return evals();
    if (parts[0] === "run") return runView();
    if (parts[0] === "records") return records(params);
    if (parts[0] === "method") return method();
    return overview();
  } catch (e) {
    $app.innerHTML = `<div class="notice">This view could not be loaded. ${esc(e.message)}</div>`;
    console.error(e);
  }
}

/* ---------------- overview ---------------- */
function clusterCols(prefix = "") {
  return [
    { key: "rank", label: "#", align: "r", width: "36px", fmt: (v) => `<span class="muted">${v}</span>` },
    { key: "title", label: "Leak", fmt: (v, r) => `<div class="cell-title">${esc(v)}</div><div class="cell-sub">${r.types.map(typeChip).join(" ")}</div>` },
    { key: "cause", label: "Root cause", fmt: (v) => esc(v) },
    { key: "n", label: "Bookings", align: "r", fmt: (v, r) => link(int(v), { kind: "leaks", cluster: r.id }) },
    { key: "leaked", label: "Spend outside program", align: "r", fmt: (v, r) => (v ? link(money(v, { exact: true }), { kind: "leaks", cluster: r.id }, "leak") : `<span class="muted">In program</span>`) },
    { key: "recoverable_spend", label: "Recoverable spend", align: "r", fmt: (v, r) => (r.leaked ? link(money(v, { exact: true }), { kind: "leaks", cluster: r.id, recoverable: "1" }) : `<span class="muted" title="Already booked in the program; the saving is the rate gap">Already in program</span>`) },
    { key: "save", label: "Recoverable savings", align: "r", sortVal: (r) => r.savings.base, fmt: (v, r) => link(range(r.savings), { kind: "leaks", cluster: r.id, recoverable: "1" }) },
    { key: "status", label: "Fix", sortVal: (r) => fixState()[r.id] || "", fmt: (v, r) => statusChip(fixState()[r.id]) },
  ];
}
const clusterRows = (list) => list.map((c) => ({ ...c, rank: RUN.clusters.indexOf(c) + 1, cause: RC()[c.root_cause], save: c.savings.base }));
const statusChip = (s) => (s === "approved" ? `<span class="status ok">Approved</span>` : s === "rejected" ? `<span class="status no">Rejected</span>` : `<span class="status pend">Pending review</span>`);

function overview() {
  const m = RUN.meta, h = RUN.headline, c = m.counts;
  const rows = clusterRows(RUN.clusters);
  $app.innerHTML = `
  ${pageHead("Spend capture overview", `How much of ${esc(m.client.name)}'s travel was booked outside the managed program, why, and what to fix. One pipeline run on synthetic data.`,
    `<a class="btn" href="#/method">How it works</a><a class="btn btn-primary" href="#/fixes">Review fixes</a>`)}
  <section class="guide">
    <div class="guide-step"><span class="gs-n">1</span><div><b>Read</b> the client's exports: ${int(c.card_lines)} card transactions, ${int(c.expense_entries)} expense entries, ${int(c.program_bookings)} program bookings, ${int(c.agency_invoice_lines)} regional-agency invoice lines, the hotel program and the traveler list.</div></div>
    <div class="guide-step"><span class="gs-n">2</span><div><b>Match</b> every travel charge to a program booking: ticket number for air; traveler, city, dates, chain and amount for hotels. No match means it was booked outside the program.</div></div>
    <div class="guide-step"><span class="gs-n">3</span><div><b>Group</b> the misses by root cause into ${int(RUN.clusters.length)} leaks, size each one against the program price, and propose one fix per leak.</div></div>
    <div class="guide-step"><span class="gs-n">4</span><div><b>Check</b> the result against the hidden answer key: ${pct(RUN.evals.v1.summary.precision)} precision, ${pct(RUN.evals.v1.summary.recall)} recall. <a href="#/evals">See evals</a></div></div>
  </section>
  <p class="hint">Every figure is a link to the records behind it.</p>
  <div class="kpis kpis-4">
    ${kpi("Total travel spend", link(money(h.total_spend), { kind: "spend" }), `${int(m.travelers)} travelers, 12 months`, "", "kpi-hero")}
    ${kpi("Booked outside the program", link(money(h.outside_spend), { kind: "spend", status: "leak" }, "leak"), `${pct(h.outside_share)} of travel spend · ${int(h.leaked_bookings)} bookings`, "", "kpi-leak")}
    ${kpi("Could move into the program", link(money(h.recoverable_spend), { kind: "leaks", recoverable: "1" }), "Where the program has a cheaper option")}
    ${kpi("Savings if it moves", link(range(h.savings), { kind: "leaks", recoverable: "1" }), `Most likely ${money(h.savings.base)}<div class="kpi-approved">${approvedLine()}</div>`)}
  </div>
  ${panel(`The ${int(RUN.clusters.length)} leaks <span class="muted h-sub">ranked by savings · select one for the evidence and the fix</span>`, table("top", clusterCols(), rows, { sort: "rank", dir: "asc", onRow: (r) => openClusterDrawer(r.id) }), { flush: true })}
  <div class="grid g-2-1">
    ${panel("Spend outside the program by month", `<div id="trend" class="chart-ph">Loading…</div>`, { right: `<span class="muted small">By travel date · USD</span>` })}
    ${panel("By category", legend() + hbars(RUN.breakdowns.category, "category", (r) => CATEGORY[r.key] || cap(r.key)))}
  </div>
  <details class="more"><summary>More breakdowns: region, line of business, supplier, leak type</summary>
  <div class="grid g-3">
    ${panel("By region", legend() + hbars(RUN.breakdowns.region, "region"))}
    ${panel("By line of business", legend() + hbars(RUN.breakdowns.lob, "lob"))}
    ${panel("Top suppliers outside the program", legend() + hbars(RUN.breakdowns.vendor.slice(0, 7), "vendor"))}
  </div>
  ${panel("By leak type", table("types", [
      { key: "key", label: "Leak type", fmt: (v) => `${typeChip(v)} <span class="muted">${esc(LT()[v])}</span>` },
      { key: "n", label: "Bookings", align: "r", fmt: (v, r) => link(int(v), { kind: "leaks", type: r.key }) },
      { key: "leaked", label: "Spend outside program", align: "r", fmt: (v, r) => (v ? link(money(v, { exact: true }), { kind: "leaks", type: r.key }, "leak") : `<span class="muted">In program</span>`) },
      { key: "recoverable", label: "Recoverable spend", align: "r", fmt: (v, r) => (r.leaked ? link(money(v, { exact: true }), { kind: "leaks", type: r.key, recoverable: "1" }) : `<span class="muted">Already in program</span>`) },
      { key: "base", label: "Savings", align: "r", fmt: (v, r) => link(`${money(r.low)} – ${money(r.high)}`, { kind: "leaks", type: r.key }) },
    ], RUN.breakdowns.leak_type, { sort: "base" }), { flush: true })}
  </details>
  <p class="footnote">Savings per booking = (price paid − program price) × share realistically recaptured: ${pct(m.assumptions.realization.low, 0)} / ${pct(m.assumptions.realization.base, 0)} / ${pct(m.assumptions.realization.high, 0)} for low / most likely / high, with the program price ±5%. Bookings that were cheaper outside, markets with no program hotels, and loyalty stays at chains the program doesn't carry are not counted as movable. <a href="#/method">Method</a></p>`;
  drawTrend();
}

async function drawTrend() {
  const sm = await load("summary");
  const el = document.getElementById("trend");
  if (!el) return;
  const months = sm.months;
  const last = sm.last_date || "";
  const lastMonth = months[months.length - 1];
  const endOfLast = new Date(new Date(lastMonth + "-01T00:00:00").getFullYear(), new Date(lastMonth + "-01T00:00:00").getMonth() + 1, 0).getDate();
  const partial = last.startsWith(lastMonth) && +last.slice(8, 10) < endOfLast - 3;
  const cats = ["hotel", "air", "travel_agency"];
  const agg = Object.fromEntries(months.map((m, i) => [m, { hotel: sm.hotel[i], air: sm.air[i], travel_agency: sm.travel_agency[i] }]));
  const max = Math.max(...months.map((m) => cats.reduce((a, c) => a + agg[m][c], 0)));
  const nice = Math.ceil(max / 2e5) * 2e5;
  const W = 640, H = 220, L = 44, B = 24, bw = (W - L) / months.length;
  const y = (v) => H - B - (v / nice) * (H - B - 8);
  const grid = [0, 0.25, 0.5, 0.75, 1].map((f) => `<line x1="${L}" x2="${W}" y1="${y(nice * f)}" y2="${y(nice * f)}" class="gl"/><text x="${L - 8}" y="${y(nice * f) + 4}" class="ax" text-anchor="end">${money(nice * f)}</text>`).join("");
  const bars = months.map((m, i) => {
    let acc = 0;
    const x = L + i * bw + bw * 0.22, w = bw * 0.56;
    const segs = cats.map((c) => { const v = agg[m][c]; const r = `<rect x="${x}" y="${y(acc + v)}" width="${w}" height="${Math.max(0, y(acc) - y(acc + v))}" class="s-${c}"><title>${fmtMonth(m + "-01")} · ${c === "travel_agency" ? "Regional agency" : cap(c)}: ${money(v, { exact: true })}</title></rect>`; acc += v; return r; }).join("");
    const part = partial && m === lastMonth;
    return `<g ${part ? 'class="partial"' : ""}>${segs}</g><text x="${x + w / 2}" y="${H - 6}" class="ax" text-anchor="middle">${new Date(m + "-01T00:00:00").toLocaleDateString("en-US", { month: "short" })}${part ? "*" : ""}</text>`;
  }).join("");
  el.className = "";
  el.innerHTML = `<div class="legend"><span class="lg s-hotel">Hotel</span><span class="lg s-air">Air</span><span class="lg s-travel_agency">Regional agency (air and hotel)</span></div>
    <svg viewBox="0 0 ${W} ${H}" class="chart" role="img" aria-label="Spend outside program by month">${grid}${bars}</svg>
    ${partial ? `<div class="muted small">* ${fmtMonth(lastMonth + "-01")} is partial: the latest trip in the exports starts ${fmtDate(last)}.</div>` : ""}`;
}

/* ---------------- leaks list ---------------- */
function leaksPage(p) {
  let list = RUN.clusters;
  if (p.type) list = list.filter((c) => c.types.includes(p.type));
  if (p.cause) list = list.filter((c) => c.root_cause === p.cause);
  const opts = (obj, cur, key) => `<option value="">All</option>` + Object.entries(obj).map(([k, v]) => `<option value="${k}" ${cur === k ? "selected" : ""}>${esc(key === "type" ? LT_SHORT[k] : v)}</option>`).join("");
  const sum = list.reduce((a, c) => ({ n: a.n + c.n, leaked: a.leaked + c.leaked, low: a.low + c.savings.low, high: a.high + c.savings.high }), { n: 0, leaked: 0, low: 0, high: 0 });
  $app.innerHTML = `
  ${pageHead("Leaks", "Bookings outside the program, grouped by cause and scope. Select a row for matched records, root cause and the proposed fix.")}
  <div class="toolbar">
    <label>Leak type <select onchange="setParam('type', this.value)">${opts(LT(), p.type, "type")}</select></label>
    <label>Root cause <select onchange="setParam('cause', this.value)">${opts(RC(), p.cause, "cause")}</select></label>
    <div class="toolbar-sum">${int(list.length)} leaks · ${int(sum.n)} bookings · <span class="leak">${money(sum.leaked)}</span> outside program · ${money(sum.low)} – ${money(sum.high)} recoverable savings</div>
  </div>
  ${panel("", table("all", clusterCols(), clusterRows(list), { sort: "save", onRow: (r) => openClusterDrawer(r.id), limit: 200 }), { flush: true })}`;
}
window.setParam = (k, v) => {
  const [path, qs] = location.hash.slice(1).split("?");
  const p = new URLSearchParams(qs || "");
  if (v) p.set(k, v); else p.delete(k);
  location.hash = path + (p.toString() ? "?" + p : "");
};

/* ---------------- leak detail ---------------- */
async function leakDetail(cid, leakId) {
  const cl = RUN.clusters.find((c) => c.id === cid);
  if (!cl) return overview();
  $app.innerHTML = `<div class="loading">Loading leak analysis…</div>`;
  const [index, b] = await Promise.all([loadIndex(), loadBundle(leakId && cl.members.includes(leakId) ? leakId : cl.members[0])]);
  const byId = Object.fromEntries(index.map((x) => [x.id, x]));
  const { leak: u, trip, records: recs } = b;
  const st = fixState()[cl.id];
  const cites = (cl.citations || []).map((id) => `<a class="rec-id" href="javascript:openRecord('${id}')">${esc(id)}</a>`).join(" ");
  const members = cl.members.map((id) => byId[id]).filter(Boolean);

  $app.innerHTML = `
  ${pageHead(esc(cl.title), `${cl.types.map(typeChip).join(" ")} <span class="sep">·</span> ${esc(RC()[cl.root_cause])} <span class="sep">·</span> Leak ${esc(cl.id)}`,
    statusChip(st), `<a href="#/leaks">Leaks</a> <span class="sep">/</span> ${esc(cl.title)}`)}
  <div class="kpis kpis-4">
    ${kpi("Bookings", link(int(cl.n), { kind: "leaks", cluster: cl.id }))}
    ${kpi("Spend outside program", cl.leaked ? link(money(cl.leaked), { kind: "leaks", cluster: cl.id }, "leak") : `<span class="muted">In program</span>`, "", "", "kpi-leak")}
    ${kpi("Recoverable spend", cl.leaked ? link(money(cl.recoverable_spend), { kind: "leaks", cluster: cl.id, recoverable: "1" }) : `<span class="muted">Already in program</span>`, cl.leaked ? "" : "Saving comes from fixing the rate")}
    ${kpi("Recoverable savings", link(range(cl.savings), { kind: "leaks", cluster: cl.id, recoverable: "1" }), `Base ${money(cl.savings.base)}`)}
  </div>
  <div class="grid g-2-1">
    ${panel("Root cause", `<p class="lead">${esc(cl.cause_text || RC()[cl.root_cause])}</p>${cl.explanation ? `<p>${esc(cl.explanation)}</p>` : ""}
      ${cites ? `<div class="kv-line"><span class="muted">Cited records</span> ${cites}</div>` : ""}
      <div class="provenance">${cl.text_by === "model" ? "Written by Claude from the evidence records" : "Template text"}. Every dollar figure is computed in code from the records.</div>`)}
    ${panel("Proposed fix", fixBlock(cl))}
  </div>
  ${panel(`Example booking <span class="muted h-sub">${esc(u.id)} · ${esc(u.city || "Unknown city")} · ${fmtDate(u.date)} · Traveler ${esc(u.emp)} · ${esc(u.lob)}</span>`,
    `<div class="evidence">${evidence(u, trip, recs)}</div>`)}
  <div class="grid g-2">
    ${panel("Price paid vs. program price", priceCompare(u))}
    ${panel("Rebuilt trip", timeline(trip, u))}
  </div>
  ${panel(`Bookings in this leak <span class="muted h-sub">${int(cl.n)}</span>`, table("members", bookingCols(), members, { sort: "save", limit: 100, onRow: (r) => (location.hash = `#/leak/${cl.id}/${r.id}`), more: q({ kind: "leaks", cluster: cl.id }), rowClass: (r) => (r.id === u.id ? "sel" : "") }), { flush: true })}`;
}

function fixBlock(cl) {
  const st = fixState()[cl.id];
  return `<p class="lead">${esc(cl.fix)}</p>
    <dl class="kv"><dt>Owner</dt><dd>${esc(cl.fix_owner)}</dd><dt>Recoverable savings</dt><dd>${link(range(cl.savings), { kind: "leaks", cluster: cl.id, recoverable: "1" })} <span class="muted">base ${money(cl.savings.base)}</span></dd><dt>Bookings</dt><dd>${int(cl.n)}</dd><dt>Status</dt><dd>${statusChip(st)}</dd><dt>Approved to date</dt><dd>${approvedLine()}</dd></dl>
    <div class="actions">${st ? `<button class="btn" onclick="decide('${cl.id}', null)">Undo decision</button>` : `<button class="btn btn-primary" onclick="decide('${cl.id}','approved')">Approve fix</button><button class="btn" onclick="decide('${cl.id}','rejected')">Reject</button>`}</div>`;
}

function bookingCols() {
  return [
    { key: "id", label: "Booking", fmt: (v) => `<span class="mono">${esc(v)}</span>` },
    { key: "type", label: "Type", fmt: (v) => typeChip(v) },
    { key: "date", label: "Travel date", fmt: (v) => fmtDate(v) },
    { key: "city", label: "City" },
    { key: "vendor", label: "Supplier" },
    { key: "root_cause", label: "Root cause", fmt: (v) => esc(RC()[v]) },
    { key: "paid", label: "Paid", align: "r", fmt: (v, r) => `<span class="${r.in_program ? "" : "leak"}">${money(v, { exact: true })}</span>` },
    { key: "cf", label: "Program price", align: "r", fmt: (v) => (v != null ? money(v, { exact: true }) : `<span class="muted">n/a</span>`) },
    { key: "save", label: "Savings (base)", align: "r", sortVal: (r) => r.savings.base, fmt: (v, r) => money(r.savings.base, { exact: true }) },
  ];
}

/* ---------------- evidence ---------------- */
const REC_FIELDS = {
  card: [["date", "Charged"], ["posted", "Posted"], ["merchant", "Merchant"], ["mcc", "MCC"], ["chain", "Chain code"], ["city", "Merchant city"], ["amount_usd", "Billed (USD)"], ["amount_local", "Local amount"], ["currency", "Currency"], ["ticket", "Ticket"], ["route", "Routing"], ["dates", "Stay"], ["supplier", "Normalized supplier"], ["norm_method", "Normalized by"]],
  expense: [["date", "Date"], ["type", "Expense type"], ["merchant", "Vendor"], ["amount_usd", "Amount (USD)"], ["payment", "Payment type"], ["card_txn", "Card transaction"], ["city", "City"], ["dates", "Dates"], ["comment", "Comment (names removed)"]],
  booking: [["type", "Segment"], ["pnr", "PNR"], ["date", "Booked"], ["merchant", "Supplier"], ["route", "Route"], ["ticket", "Ticket"], ["dates", "Dates"], ["amount_usd", "Fare (USD)"], ["rate_code", "Rate code"], ["negotiated", "Negotiated"], ["nightly", "Nightly rate"], ["currency", "Currency"], ["channel", "Channel"]],
  invoice: [["invoice", "Invoice"], ["date", "Date"], ["service", "Service"], ["description", "Description"], ["amount_local", "Amount"], ["currency", "Currency"], ["city", "City"], ["name_match", "Traveler matched by"]],
};
const CAUSE_BY = { rule: "Decided by rules: the records settle it", model: "Decided by Claude from the comment and signals", fallback: "Most likely cause for this leak type (signals were mixed)" };
const SRC_LABEL = { card: "Card transaction", expense: "Expense entry", booking: "Program booking", invoice: "Agency invoice" };
const NORM = { rule: "Rules", llm: "Claude (cached answer)", fallback: "Card category code only" };

function fieldVal(k, v) {
  if (k === "amount_usd") return money(v, { exact: true });
  if (k === "amount_local" || k === "nightly") return Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 });
  if (k === "date" || k === "posted") return fmtDate(v);
  if (k === "norm_method") return NORM[v] || v;
  if (k === "negotiated") return v === "Y" ? "Yes" : v === "N" ? "No" : v;
  return esc(v);
}
function recCard(r, hl) {
  const rows = (REC_FIELDS[r.source] || []).filter(([k]) => r[k] !== "" && r[k] != null).map(([k, l]) => `<dt>${l}</dt><dd>${fieldVal(k, r[k])}</dd>`).join("");
  return `<div class="rec ${hl ? "rec-hl" : ""}"><div class="rec-head"><span>${SRC_LABEL[r.source] || r.source}</span><a class="rec-id" href="javascript:openRecord('${r.id}')">${esc(r.id)}</a></div><dl>${rows}</dl></div>`;
}
const MISSING = {
  L1: "No program booking for this ticket, traveler or travel dates.",
  L2: "No program hotel booking for this traveler, city and nights.",
  L3: "No program hotel booking for this traveler, city and nights.",
  L4: "Program flight on file. No program hotel booking for these nights.",
  L5: "No program booking. The trip was booked through a regional agency.",
};
function tripRecords(u, trip, recs) {
  const ids = new Set(u.records);
  if (trip) for (const x of [...trip.legs, ...trip.stays]) x.records.forEach((i) => ids.add(i));
  const order = { card: 0, expense: 1, invoice: 2, booking: 3 };
  return [...ids].map((i) => recs[i]).filter(Boolean).sort((a, b) => order[a.source] - order[b.source]);
}
function evidence(u, trip, recs) {
  const all = tripRecords(u, trip, recs);
  let html = all.slice(0, 7).map((r) => recCard(r, r.id === u.id)).join("");
  const msg = u.type === "L9" ? `Booked at rate code ${esc(u.signals.rate_code)} instead of the negotiated rate (${Number(u.signals.negotiated_nightly).toLocaleString("en-US")} ${esc(u.signals.currency)} per night).` : MISSING[u.type];
  html += `<div class="rec rec-missing"><div class="rec-head"><span>Program check</span></div><p>${msg}</p></div>`;
  return html;
}

function priceCompare(u) {
  const cf = u.cf;
  if (cf == null) return `<p>Paid ${money(u.paid, { exact: true })}. No program price available: ${esc(u.cf_basis)}. Excluded from recoverable spend.</p>`;
  const max = Math.max(u.paid, cf);
  return `<div class="cmp">
    <div class="cmp-row"><span>Paid</span><div class="hb-track"><span class="hb-leak" style="width:${(u.paid / max) * 100}%"></span></div><span class="r ${u.in_program ? "" : "leak"}">${money(u.paid, { exact: true })}</span></div>
    <div class="cmp-row"><span>Program price</span><div class="hb-track"><span class="hb-prog" style="width:${(cf / max) * 100}%"></span></div><span class="r">${money(cf, { exact: true })}</span></div>
  </div>
  <dl class="kv"><dt>Basis</dt><dd>${esc(cap(u.cf_basis))}</dd><dt>Price gap</dt><dd>${money(Math.max(0, u.paid - cf), { exact: true })}</dd>
  <dt>Savings</dt><dd>${money(u.savings.low, { exact: true })} – ${money(u.savings.high, { exact: true })} <span class="muted">base ${money(u.savings.base, { exact: true })}</span></dd>
  <dt>Recoverable</dt><dd>${u.recoverable ? "Yes" : `No · ${esc(RC()[u.root_cause])}`}</dd>
  <dt>Root cause</dt><dd>${esc(RC()[u.root_cause])} <span class="muted">· ${esc(CAUSE_BY[u.cause_method] || u.cause_method)}</span></dd>
  ${u.comment ? `<dt>Traveler comment</dt><dd>“${esc(u.comment)}”</dd>` : ""}</dl>`;
}

function timeline(trip, u) {
  if (!trip) return `<p class="muted">No trip could be rebuilt for this booking.</p>`;
  const items = [];
  for (const l of trip.legs) items.push({ label: `Flight ${l.origin || "?"}–${l.dest || "?"}`, kind: l.kind, s: l.dep, e: l.dep, recs: l.records });
  for (const s of trip.stays) items.push({ label: `Hotel · ${s.city || "City unknown"}`, kind: s.kind, s: s.start, e: s.end || s.start, recs: s.records });
  const ds = items.flatMap((i) => [i.s, i.e]).filter(Boolean).map((d) => new Date(d + "T00:00:00").getTime());
  if (!ds.length) return `<p class="muted">No dated items.</p>`;
  const t0 = Math.min(...ds) - 864e5, t1 = Math.max(...ds) + 864e5;
  const pos = (d) => ((new Date(d + "T00:00:00").getTime() - t0) / (t1 - t0)) * 100;
  const KIND = { program_air: "Program", direct_air: "Direct with airline", agency_air: "Regional agency", program_hotel: "Program", direct_hotel: "Direct with hotel", ota_hotel: "Online travel agency", agency_hotel: "Regional agency" };
  const leakKinds = ["direct_air", "direct_hotel", "ota_hotel", "agency_air", "agency_hotel"];
  const rows = items.map((i) => {
    const leak = leakKinds.includes(i.kind) || (u.type === "L9" && i.kind === "program_hotel");
    const left = pos(i.s), w = Math.max(1.6, pos(i.e) - left);
    return `<div class="tl-row"><div><div>${esc(i.label)}</div><div class="cell-sub">${KIND[i.kind] || i.kind} · ${fmtDate(i.s)}${i.e !== i.s ? ` – ${fmtDate(i.e)}` : ""}</div></div>
      <div class="tl-track"><span class="tl-seg ${leak ? "leak" : ""}" style="left:${left}%;width:${w}%"></span></div></div>`;
  }).join("");
  const f = (t) => new Date(t).toLocaleDateString("en-US", { month: "short", day: "numeric" });
  return `${rows}<div class="tl-axis"><span>${f(t0)}</span><span>${f(t1)}</span></div>
    <div class="legend"><span class="lg lg-prog">In program</span><span class="lg lg-out">Outside program or off-contract</span><span class="muted small">Trip ${esc(trip.id)}</span></div>`;
}

/* ---------------- fix queue ---------------- */
function fixes() {
  const st = fixState();
  const list = RUN.clusters;
  const sum = (pred) => list.filter(pred).reduce((a, c) => ({ low: a.low + c.savings.low, base: a.base + c.savings.base, high: a.high + c.savings.high, n: a.n + 1 }), { low: 0, base: 0, high: 0, n: 0 });
  const ap = sum((c) => st[c.id] === "approved"), pend = sum((c) => !st[c.id]), rej = sum((c) => st[c.id] === "rejected"), all = sum(() => true);
  const rows = list.map((c) => ({ ...c, rank: RUN.clusters.indexOf(c) + 1, save: c.savings.base, status: st[c.id] || "" }));
  $app.innerHTML = `
  ${pageHead("Fix queue", `One proposed fix per leak. Approving a fix adds its savings range to the approved total on the overview.`, `<button class="btn" onclick="resetFixes()">Reset decisions</button>`)}
  <div class="kpis kpis-4">
    ${kpi("Approved savings", range(ap), `${ap.n} of ${list.length} fixes · base ${money(ap.base)}`, "", "kpi-ok")}
    ${kpi("Pending review", range(pend), `${pend.n} fixes`)}
    ${kpi("Rejected", int(rej.n), rej.n ? `${range(rej)} not pursued` : "No fixes rejected")}
    ${kpi("All proposed fixes", range(all), `Run total ${link(range(RUN.headline.savings), { kind: "leaks", recoverable: "1" })}`)}
  </div>
  ${panel("", table("fixq", [
      { key: "rank", label: "#", align: "r", width: "36px", fmt: (v) => `<span class="muted">${v}</span>` },
      { key: "fix", label: "Proposed fix", fmt: (v, r) => `<div class="cell-title">${esc(v)}</div><div class="cell-sub"><a href="#/leak/${r.id}" onclick="event.stopPropagation()">${esc(r.title)}</a> · ${r.types.map(typeChip).join(" ")}</div>` },
      { key: "fix_owner", label: "Owner" },
      { key: "n", label: "Bookings", align: "r", fmt: (v, r) => link(int(v), { kind: "leaks", cluster: r.id }) },
      { key: "save", label: "Recoverable savings", align: "r", fmt: (v, r) => link(range(r.savings), { kind: "leaks", cluster: r.id, recoverable: "1" }) },
      { key: "status", label: "Status", fmt: (v) => statusChip(v) },
      { key: "act", label: "", sortable: false, align: "r", fmt: (v, r) => r.status ? `<button class="btn btn-sm" onclick="event.stopPropagation();decide('${r.id}', null)">Undo</button>` : `<span class="btn-pair"><button class="btn btn-sm btn-primary" onclick="event.stopPropagation();decide('${r.id}','approved')">Approve</button><button class="btn btn-sm" onclick="event.stopPropagation();decide('${r.id}','rejected')">Reject</button></span>` },
    ], rows, { sort: "save", onRow: (r) => openClusterDrawer(r.id), dense: false }), { flush: true })}`;
}

/* ---------------- evals ---------------- */
function evals() {
  const v0 = RUN.evals.v0?.summary, v1 = RUN.evals.v1.summary, e1 = RUN.evals.v1;
  const rows = [
    ["Leak detection precision", "precision", "pct", "Decoys and program bookings count as negatives"],
    ["Leak detection recall", "recall", "pct", ""],
    ["F1", "f1", "pct", ""],
    ["Decoys flagged", "decoys_flagged", "decoys", "Bag and seat fees, conference fees, hotel incidentals, refunded personal travel, supplier name variants, program agency fees"],
    ["Leak type accuracy", "leak_type_accuracy", "pct", "On correctly flagged bookings"],
    ["Root-cause accuracy", "root_cause_accuracy", "pct", "Against the planted cause"],
    ["Leaked-spend error", "leaked_spend_error", "err", "Estimated vs. planted dollars"],
    ["Recoverable-spend error", "recoverable_spend_error", "err", ""],
    ["Savings (price-gap) error", "savings_gap_error", "err", "Price paid minus program price, recoverable leaks"],
    ["Record-linking precision", "link_precision", "pct", "Card transaction to program booking"],
    ["Record-linking recall", "link_recall", "pct", ""],
    ["Merchant category accuracy", "merchant_accuracy", "pct", "Airline, hotel, online agency, other agency, fee"],
    ["Supplier named", "supplier_named", "pct", "Travel card lines resolved to a named airline, hotel brand or agency, or marked as an independent hotel"],
    ["Personal data in model prompts", "pii_in_prompts", "pii", "Every prompt is scanned before use"],
  ];
  const fmt = (s, k, t) => {
    if (!s || s[k] == null) return "—";
    const v = s[k];
    if (t === "pct") return pct(v);
    if (t === "err") return (v >= 0 ? "+" : "") + pct(v);
    if (t === "decoys") return `${int(v)} of ${int(s.decoys_total)}`;
    if (t === "pii") return `${int(v)} of ${int(s.prompts_checked)} prompts`;
    return v;
  };
  const delta = (k, t) => {
    if (!v0 || v0[k] == null) return "";
    let d = v1[k] - v0[k];
    if (t === "err") d = Math.abs(v1[k]) - Math.abs(v0[k]);
    if (Math.abs(d) < (t === "pct" || t === "err" ? 0.0005 : 1e-9)) return `<span class="muted">No change</span>`;
    const better = t === "err" || k === "decoys_flagged" || k === "pii_in_prompts" ? d < 0 : d > 0;
    const txt = t === "pct" ? (d > 0 ? "+" : "") + (d * 100).toFixed(1) + " pts" : t === "err" ? (d > 0 ? "+" : "") + (d * 100).toFixed(1) + " pts error" : (d > 0 ? "+" : "") + d;
    return `<span class="${better ? "pos" : "neg"}">${txt}</span>`;
  };
  const pt0 = RUN.evals.v0?.per_type || [];
  const l50 = pt0.find((x) => x.type === "L5");
  $app.innerHTML = `
  ${pageHead("Evals", "Each run is scored against the planted ground truth: every synthetic trip carries its true channel, leak type, root cause, amount, program price and decoy flag, hidden from the pipeline.")}
  <div class="kpis kpis-4">
    ${kpi("Precision", pct(v1.precision), `v0 ${fmt(v0, "precision", "pct")}`)}
    ${kpi("Recall", pct(v1.recall), `v0 ${fmt(v0, "recall", "pct")}`)}
    ${kpi("Leaked-spend error", fmt(v1, "leaked_spend_error", "err"), `v0 ${fmt(v0, "leaked_spend_error", "err")}`)}
    ${kpi("Decoys flagged", `${int(v1.decoys_flagged)}`, `of ${int(v1.decoys_total)} planted decoys`)}
  </div>
  ${panel("Scorecard: v0 to v1", `<table class="dt dense"><thead><tr><th>Metric</th><th class="r">v0</th><th class="r">v1</th><th class="r">Change</th><th>Notes</th></tr></thead><tbody>
    ${rows.map(([l, k, t, n]) => `<tr><td>${l}</td><td class="r">${fmt(v0, k, t)}</td><td class="r strong">${fmt(v1, k, t)}</td><td class="r">${delta(k, t)}</td><td class="muted small">${n}</td></tr>`).join("")}</tbody></table>`, { flush: true })}
  <div class="grid g-2">
    ${panel("Change in v1", `<p>${esc(RUN.meta.version_notes?.[1] || "")}</p><p class="muted small">Largest v0 miss${l50 ? ` (regional agency recall ${pct(l50.recall)})` : ""}: ${esc(RUN.meta.version_notes?.miss || "")}</p>`)}
    ${panel("Known gaps in v1", `<ul class="list">${(RUN.meta.weak_spots || []).map((w) => `<li>${esc(w)}</li>`).join("")}</ul>`)}
  </div>
  ${panel("By leak type (v1)", table("evtype", [
      { key: "type", label: "Leak type", fmt: (v) => `${typeChip(v)} <span class="muted">${esc(LT()[v])}</span>` },
      { key: "truth", label: "Planted", align: "r", fmt: int },
      { key: "flagged", label: "Flagged", align: "r", fmt: int },
      { key: "precision", label: "Precision", align: "r", fmt: (v) => pct(v) },
      { key: "r0", label: "Recall v0", align: "r", fmt: (v) => (v != null ? pct(v) : "—") },
      { key: "recall", label: "Recall v1", align: "r", fmt: (v) => `<b>${pct(v)}</b>` },
    ], e1.per_type.map((r) => ({ ...r, r0: pt0.find((x) => x.type === r.type)?.recall })), { sort: "truth" }), { flush: true })}
  <div class="grid g-2">
    ${panel("Root cause by decision method (v1)", `<table class="dt dense"><thead><tr><th>Decided by</th><th class="r">Bookings</th><th class="r">Accuracy</th></tr></thead><tbody>
      ${Object.entries(e1.root_cause.by_method).map(([k, v]) => `<tr><td>${esc({ rule: "Rules (the records settle it)", model: "Claude (reads the comment and signals)", fallback: "Most likely cause for the leak type (mixed signals)" }[k] || k)}</td><td class="r">${int(v.n)}</td><td class="r">${pct(v.accuracy)}</td></tr>`).join("")}</tbody></table>`, { flush: true })}
    ${panel("Dollars (v1)", `<table class="dt dense"><tbody>
      <tr><td>Planted spend outside program</td><td class="r">${money(e1.dollars.true_leaked, { exact: true })}</td></tr>
      <tr><td>Estimated spend outside program</td><td class="r">${money(e1.dollars.est_leaked, { exact: true })}</td></tr>
      <tr><td>Planted recoverable spend</td><td class="r">${money(e1.dollars.true_recoverable, { exact: true })}</td></tr>
      <tr><td>Estimated recoverable spend</td><td class="r">${money(e1.dollars.est_recoverable, { exact: true })}</td></tr>
      <tr><td>Model answers used · live API calls</td><td class="r">${int(RUN.meta.llm.cache_hits + RUN.meta.llm.calls)} · ${int(RUN.meta.llm.calls)}</td></tr></tbody></table>`, { flush: true })}
  </div>`;
}

/* ---------------- how it works ---------------- */
function method() {
  const m = RUN.meta, c = m.counts, mu = m.model_use || {}, s1 = RUN.evals.v1.summary;
  const sec = (title, body) => panel(title, `<div class="prose">${body}</div>`);
  const LT_DEF = {
    L1: "Air ticket bought directly from the airline (card charge with a ticket number that has no program booking).",
    L2: "Hotel booked directly with the hotel or its brand site.",
    L3: "Hotel booked through an online travel agency such as Expedia or Booking.com.",
    L4: "Flight booked in the program, hotel for the same trip booked somewhere else.",
    L5: "Trip booked through a regional agency that is not part of the program (Japan in this client).",
    L9: "Hotel booked in the program but not at the negotiated rate.",
  };
  $app.innerHTML = `
  ${pageHead("How it works", "What the pipeline reads, how it decides a booking is outside the program, how the money is sized, and where a model is used.")}
  ${sec("What this is", `<p>A concept for finding travel spend that a managed program is missing, built for Long Lake. The client is synthetic: ${int(m.travelers)} travelers over 12 months, generated with a hidden answer key (the true channel, leak type, root cause and program price of every trip) so the output can be scored. Every number on every page comes from one pipeline run, and every number links to the records behind it.</p>`)}
  ${sec("1 · What it reads", `<table class="dt dense"><thead><tr><th>Export</th><th>Where it comes from in practice</th><th class="r">Rows</th><th>Used for</th></tr></thead><tbody>
    <tr><td>Corporate card transactions</td><td>Card issuer's commercial data feed</td><td class="r">${int(c.card_lines)}</td><td>What was actually paid, to whom, with airline ticket and hotel stay details</td></tr>
    <tr><td>Expense entries</td><td>Expense tool export</td><td class="r">${int(c.expense_entries)}</td><td>Trip dates, hotel city behind online-agency charges, traveler comments</td></tr>
    <tr><td>Program bookings</td><td>The travel management company's own booking records</td><td class="r">${int(c.program_bookings)}</td><td>The definition of "in program"</td></tr>
    <tr><td>Regional agency invoices</td><td>Invoices from a local agency outside the program</td><td class="r">${int(c.agency_invoice_lines)}</td><td>Trips the card feed only shows as one agency charge</td></tr>
    <tr><td>Hotel program</td><td>The client's negotiated hotel list and rates</td><td class="r">—</td><td>Program price for hotels; which markets have program hotels</td></tr>
    <tr><td>Traveler list</td><td>HR directory</td><td class="r">${int(m.travelers)}</td><td>Joins the files; region and line of business</td></tr></tbody></table>
    <p class="muted small">Names, emails and card numbers are replaced with hashed IDs before anything else runs. Only travel merchants are in this card feed; a real feed would first be filtered by merchant category code.</p>`)}
  ${sec("2 · How a booking is marked in or out of the program", `<p>The program's booking records are the source of truth. A charge counts as in program only if it matches a program booking.</p>
    <ul class="list">
      <li><b>Air.</b> An airline charge looks the same whether the program or the airline's website issued the ticket, so the ticket number on the card charge is matched to the program booking. Ticket with no program booking: booked direct. No ticket number on the charge: matched on traveler, date and amount.</li>
      <li><b>Hotel.</b> Program hotels are also paid at checkout, so the charge is matched on traveler, city, dates, chain and amount (nights × rate × tax). No match: booked direct or through an online agency, depending on the merchant.</li>
      <li><b>Agencies.</b> The program agency's own fees are in program. Online travel agencies and any other agency are outside it; regional-agency charges are tied to their invoices to see the trip underneath.</li>
      <li><b>Not travel bookings.</b> Conference fees, bag and seat fees, hotel incidentals and refunded personal trips are planted as decoys and should not be flagged. ${int(s1.decoys_flagged)} of ${int(s1.decoys_total)} were.</li>
    </ul>
    <p>Bookings are then rebuilt into trips per traveler (flight out, hotel, flight back). That is how a program flight with a hotel booked elsewhere is found: neither record looks wrong on its own.</p>`)}
  ${sec("3 · The six kinds of leak", `<table class="dt dense"><tbody>${Object.keys(LT_DEF).map((k) => `<tr><td style="width:170px">${typeChip(k)}</td><td>${esc(LT_DEF[k])}</td></tr>`).join("")}</tbody></table>`)}
  ${sec("4 · Root cause", `<p>Each flagged booking gets one cause. Rules decide where the records settle it: a ticket bought within 2 days of departure is last-minute; a market with no program hotels is a content gap; a traveler who keeps booking the same chain or airline is a loyalty case; a price below the program's is "cheaper outside". Where the signals are mixed, a reason named in the traveler's expense comment decides it; failing that, the most likely cause for that leak type is used. Root-cause accuracy against the answer key: ${pct(s1.root_cause_accuracy)}.</p>
    <table class="dt dense"><tbody>${Object.entries(RC()).map(([k, v]) => `<tr><td style="width:280px">${esc(v)}</td><td class="muted">${esc({ loyalty: "Traveler books the airline or hotel brand they hold status with", last_minute: "Bought close to departure, outside the booking tool", price: "Traveler found a lower price outside the program", content_gap: "The program has no hotels in that city", attachment_gap: "Flight booked in the program, hotel not added", regional_agency: "A country books through its own local agency", rate_not_loaded: "Program hotel booked, negotiated rate not applied" }[k] || "")}</td></tr>`).join("")}</tbody></table>`)}
  ${sec("5 · How the money is sized", `<ul class="list">
      <li><b>Program price</b> for each flagged booking: for hotels, the negotiated rate in that city (same chain where the program has one) × nights × tax; for air, the program's own fares on the same route and cabin, or a distance-based fare model where the program has no fares on that route.</li>
      <li><b>Savings</b> = (price paid − program price) × the share realistically recaptured: ${pct(m.assumptions.realization.low, 0)} low, ${pct(m.assumptions.realization.base, 0)} most likely, ${pct(m.assumptions.realization.high, 0)} high, with the program price moved ±5%. Never below zero.</li>
      <li><b>Not counted as movable:</b> bookings that were cheaper outside, cities with no program hotels, and loyalty stays at chains the program doesn't carry in that city.</li>
      <li>The realization shares and the ±5% band are assumptions, not measured.</li></ul>`)}
  ${sec("6 · Where a model is used, and where it isn't", `<p>Code computes every dollar, every match and every rule. A model (Claude) only reads messy text and writes the narrative:</p>
    <ul class="list">
      <li><b>Merchant names</b> the rules can't read: ${int(mu.merchant_descriptors || 0)} unique descriptors (${int(mu.merchant_lines_by_model || 0)} card lines).</li>
      <li><b>Unclear hotel matches:</b> picks one of the candidate program bookings or none, for ${int(mu.hotel_matches || 0)} charges.</li>
      <li><b>Leak write-ups:</b> title, root cause, explanation, fix and owner for ${int(mu.clusters_written_by_model || 0)} of ${int(mu.clusters || 0)} leaks, citing record IDs that are checked against the evidence.</li></ul>
    <p>Every prompt is scanned for personal data before use (${int(s1.pii_in_prompts)} found in ${int(s1.prompts_checked)}). In this deployment the model's answers were written ahead of the run and are replayed from a cache: ${int(m.llm.cache_hits)} answers used, ${int(m.llm.calls)} live API calls.</p>`)}
  ${sec("7 · Known limits", `<ul class="list">${(m.weak_spots || []).map((w) => `<li>${esc(w)}</li>`).join("")}<li>The synthetic exports are cleaner than real ones; the real test is one client's actual files.</li></ul>`)}`;
}

/* ---------------- run ---------------- */
let runTimer = null;
async function runView() {
  const evs = await load("events");
  const start = evs.find((e) => e.stage === "run" && e.status === "start");
  const stages = start?.stages || [];
  const workers = start?.workers || 8;
  $app.innerHTML = `
  ${pageHead("Pipeline run", LIVE ? "Runs the full pipeline on this machine against the client's feeds." : "Replays the most recent run at recorded speed. Live runs require the local server.",
    `<span class="clock" id="clock">0.0 s</span><button class="btn btn-primary" id="go">${icon("play")}${LIVE ? "Start run" : "Replay last run"}</button>`)}
  <div class="grid g-3-2">
    ${panel("Stages", `<table class="dt stages"><thead><tr><th style="width:28px"></th><th>Stage</th><th style="width:34%">Progress</th><th class="r">Items</th></tr></thead><tbody>
      ${stages.map((s) => `<tr id="st-${s.key}"><td><span class="sdot"></span></td><td><div>${esc(s.label)}</div><div class="cell-sub msg"></div></td><td><div class="prog"><span></span></div></td><td class="r cnt muted"></td></tr>`).join("")}</tbody></table>`, { flush: true })}
    ${panel("Workers", `<div class="lanes">${Array.from({ length: workers }, (_, i) => `<div class="lane"><span class="muted">Worker ${i + 1}</span><div class="cells" id="w-${i}"></div></div>`).join("")}</div>
      <div class="legend"><span class="lg c-normalize">Merchant batches</span><span class="lg c-link">Traveler shards</span><span class="lg c-root_cause">Root-cause batches</span><span class="lg c-explain">Explanations</span></div>`)}
  </div>
  <div id="result"></div>
  ${panel("Log", `<div class="log" id="log"></div>`)}`;
  document.getElementById("go").onclick = () => (LIVE ? startLive() : replay(evs));
}
function resetRunUI() {
  document.querySelectorAll(".stages tbody tr").forEach((el) => { el.querySelector(".sdot").className = "sdot"; el.querySelector(".prog span").style.width = "0%"; el.querySelector(".cnt").textContent = ""; el.querySelector(".msg").textContent = ""; });
  document.querySelectorAll(".cells").forEach((c) => (c.innerHTML = ""));
  document.getElementById("log").textContent = "";
  document.getElementById("result").innerHTML = "";
}
function applyEvent(e) {
  const el = document.getElementById("st-" + e.stage);
  if (el) {
    el.querySelector(".sdot").className = "sdot " + (e.status === "done" ? "done" : "running");
    if (e.total) {
      el.querySelector(".prog span").style.width = Math.min(100, ((e.done || 0) / e.total) * 100) + "%";
      el.querySelector(".cnt").textContent = `${int(e.done || 0)} / ${int(e.total)}`;
    } else if (e.status === "done") el.querySelector(".prog span").style.width = "100%";
    if (e.msg) el.querySelector(".msg").textContent = e.msg;
  }
  if (e.worker != null && ["link", "normalize", "explain", "root_cause"].includes(e.stage)) {
    const lane = document.getElementById("w-" + e.worker);
    if (lane) lane.insertAdjacentHTML("beforeend", `<span class="cell c-${e.stage}"></span>`);
  }
  if (e.msg && (e.status !== "running" || e.stage === "link" || e.stage === "explain")) {
    const log = document.getElementById("log");
    if (log) { log.textContent += `${(e.t ?? 0).toFixed(1).padStart(6)} s  ${e.stage.padEnd(10)} ${e.msg}\n`; log.scrollTop = log.scrollHeight; }
  }
  const clk = document.getElementById("clock");
  if (clk && e.t != null) clk.textContent = e.t.toFixed(1) + " s";
  if (e.stage === "run" && e.status === "done" && e.headline) showRunResult(e.headline);
  if (e.status === "error") document.getElementById("result").innerHTML = `<div class="notice">Run failed: ${esc(e.msg)}</div>`;
}
function showRunResult(h) {
  document.getElementById("result").innerHTML = `<div class="kpis kpis-4 run-result">
    ${kpi("Total travel spend", money(h.total_spend))}
    ${kpi("Spend outside program", `<span class="leak">${money(h.outside_spend)}</span>`, `${pct(h.outside_share)} of total`, "", "kpi-leak")}
    ${kpi("Recoverable savings", range(h.savings), `Base ${money(h.savings.base)}`)}
    <a class="kpi kpi-link kpi-cta" href="#/"><div class="kpi-label">Results</div><div class="kpi-value small-v">Open overview ${icon("arrow")}</div></a></div>`;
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
    if (clk) clk.textContent = now.toFixed(1) + " s";
    if (i < evs.length) runTimer = setTimeout(tick, 50);
    else go.disabled = false;
  };
  tick();
}
function startLive() {
  resetRunUI();
  const go = document.getElementById("go");
  go.disabled = true;
  go.lastChild.textContent = "Running";
  const es = new EventSource("/api/run");
  es.onmessage = (m) => applyEvent(JSON.parse(m.data));
  es.addEventListener("end", async () => {
    es.close();
    for (const k of Object.keys(cache)) delete cache[k];  /* includes _index */
    RUN = await load("run");
    renderHeader();
    go.disabled = false;
    go.lastChild.textContent = "Start run";
  });
  es.onerror = () => { es.close(); go.disabled = false; go.lastChild.textContent = "Start run"; };
}

/* ---------------- records ---------------- */
const SPEND_FILTERS = ["status", "category", "region", "lob", "vendor", "leak", "city"];
const LEAK_FILTERS = ["type", "root_cause", "cluster", "recoverable", "region", "lob", "category", "vendor", "in_program", "city"];
const FILTER_LABEL = { status: "Status", category: "Category", region: "Region", lob: "Line of business", vendor: "Supplier", leak: "Leak", city: "City", type: "Leak type", root_cause: "Root cause", cluster: "Leak", recoverable: "Recoverable", in_program: "In program" };
function filterVal(k, v) {
  if (k === "cluster") return RUN.clusters.find((c) => c.id === v)?.title || v;
  if (k === "status") return v === "leak" ? "Outside program" : "In program";
  if (k === "type") return LT_SHORT[v] || v;
  if (k === "root_cause") return RC()[v] || v;
  if (k === "recoverable" || k === "in_program") return v === "1" ? "Yes" : "No";
  if (k === "category") return CATEGORY[v] || v;
  return v;
}

async function records(p) {
  const kind = p.kind === "leaks" ? "leaks" : "spend";
  const limit = +(p.limit || 200);
  $app.innerHTML = `<div class="loading">Loading records…</div>`;
  const chips = Object.entries(p).filter(([k]) => !["kind", "limit"].includes(k))
    .map(([k, v]) => `<span class="filter">${esc(FILTER_LABEL[k] || k)}: <b>${esc(filterVal(k, v))}</b></span>`).join("");
  const tabs = `<div class="tabs"><a class="${kind === "spend" ? "on" : ""}" href="#/records?kind=spend">Spend lines</a><a class="${kind === "leaks" ? "on" : ""}" href="#/records?kind=leaks">Flagged bookings</a></div>`;
  if (kind === "spend") {
    const sp = await load("spend");
    const ci = Object.fromEntries(sp.cols.map((c, i) => [c, i]));
    let rows = sp.rows;
    for (const f of SPEND_FILTERS) if (p[f] != null) rows = rows.filter((r) => String(r[ci[f]]) === p[f]);
    const objs = rows.map((r) => Object.fromEntries(sp.cols.map((c, i) => [c, r[i]])));
    const total = objs.reduce((a, r) => a + r.usd, 0);
    const out = objs.reduce((a, r) => a + (r.status === "leak" ? r.usd : 0), 0);
    $app.innerHTML = `
    ${pageHead("Records", "Travel spend lines behind the selected figure: card transactions, agency invoice lines and program bookings.")}
    ${tabs}
    <div class="toolbar">${chips || `<span class="filter">All travel spend</span>`}${chips ? `<a href="#/records?kind=spend">Clear filters</a>` : ""}
      <div class="toolbar-sum">${int(objs.length)} records · ${money(total, { exact: true })}${out && out !== total ? ` · <span class="leak">${money(out, { exact: true })}</span> outside program` : ""}</div></div>
    ${panel("", table("spend", [
        { key: "id", label: "Record", fmt: (v) => `<span class="mono">${esc(v)}</span>` },
        { key: "source", label: "Source", fmt: (v) => esc(SRC_LABEL[v] || v) },
        { key: "vendor", label: "Supplier" },
        { key: "city", label: "City" },
        { key: "category", label: "Category", fmt: (v) => esc(CATEGORY[v] || v) },
        { key: "status", label: "Channel", fmt: (v, r) => (v === "leak" ? `<span class="status leakst">Outside program</span>` : r.rate_leak ? `<span class="status leakst">Off-contract rate</span>` : `<span class="status in">In program</span>`) },
        { key: "region", label: "Region" },
        { key: "lob", label: "Line of business" },
        { key: "usd", label: "Amount (USD)", align: "r", fmt: (v, r) => `<span class="${r.status === "leak" ? "leak" : ""}">${money(v, { exact: true })}</span>` },
      ], objs, { sort: "usd", limit, more: q({ ...p, limit: limit + 500 }), onRow: (r) => openRecord(r.id, r) }), { flush: true })}`;
  } else {
    let rows = await loadIndex();
    const cl = p.cluster ? RUN.clusters.find((c) => c.id === p.cluster) : null;
    if (cl) { const s = new Set(cl.members); rows = rows.filter((u) => s.has(u.id)); }
    for (const f of LEAK_FILTERS) {
      if (p[f] == null || f === "cluster") continue;
      if (f === "recoverable") rows = rows.filter((u) => String(+u.recoverable) === p[f]);
      else if (f === "in_program") rows = rows.filter((u) => String(+u.in_program) === p[f]);
      else rows = rows.filter((u) => String(u[f]) === p[f]);
    }
    const s = rows.reduce((a, u) => ({ leaked: a.leaked + u.leaked, rec: a.rec + u.recoverable_spend, low: a.low + u.savings.low, base: a.base + u.savings.base, high: a.high + u.savings.high }), { leaked: 0, rec: 0, low: 0, base: 0, high: 0 });
    $app.innerHTML = `
    ${pageHead("Records", "Flagged bookings behind the selected figure. Select a row for matched records, root cause and fix.")}
    ${tabs}
    <div class="toolbar">${chips}${chips ? `<a href="#/records?kind=leaks">Clear filters</a>` : ""}
      <div class="toolbar-sum">${int(rows.length)} bookings · ${s.leaked ? `<span class="leak">${money(s.leaked, { exact: true })}</span> outside program · ${money(s.rec, { exact: true })} recoverable` : "Booked in the program at the wrong rate"} · ${money(s.low, { exact: true })} – ${money(s.high, { exact: true })} savings</div></div>
    ${panel("", table("leaksrec", bookingCols(), rows.map((u) => ({ ...u, save: u.savings.base })), { sort: "save", limit, more: q({ ...p, limit: limit + 500 }), onRow: (r) => openBookingDrawer(r.id) }), { flush: true })}`;
  }
}

/* ---------------- drawer ---------------- */
function showDrawer(key, html) {
  $drawer.innerHTML = html;
  $drawer.dataset.open = key;
  $drawer.classList.add("open");
  $scrim.classList.add("open");
}
window.closeDrawer = () => { $drawer.classList.remove("open"); $scrim.classList.remove("open"); delete $drawer.dataset.open; };
function reopenDrawer(key) {
  const [t, id] = key.split(":");
  if (t === "cluster") openClusterDrawer(id);
  else if (t === "booking") openBookingDrawer(id);
  else openRecord(id);
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

function matchedTable(list, primaryId) {
  const card = list.find((r) => r.source === "card");
  const basis = (r) => {
    if (r.id === primaryId) return "Flagged record";
    if (r.source === "expense") return card && r.card_txn === card.id ? "Card transaction ID" : "Traveler, date, amount";
    if (r.source === "invoice") return "Invoice total and date";
    if (r.source === "booking") return "Same traveler and trip";
    if (r.source === "card") return "Same traveler and trip";
    return "";
  };
  return `<table class="dt dense"><thead><tr><th>Record</th><th>Matched on</th><th class="r">Amount</th></tr></thead><tbody>
    ${list.map((r) => `<tr class="click" onclick="openRecord('${r.id}')"><td><div>${esc(SRC_LABEL[r.source])}</div><div class="cell-sub mono">${esc(r.id)} · ${fmtDate(r.date)}${r.merchant ? " · " + esc(r.merchant) : ""}</div></td><td class="small">${basis(r)}</td>
      <td class="r">${r.amount_usd != null && r.amount_usd !== "" ? money(r.amount_usd, { exact: true }) : r.amount_local ? `${Number(r.amount_local).toLocaleString("en-US")} ${esc(r.currency)}` : ""}</td></tr>`).join("")}</tbody></table>`;
}

window.openClusterDrawer = async (id) => {
  const cl = RUN.clusters.find((c) => c.id === id);
  const { leak: u, trip, records: recs } = await loadBundle(cl.members[0]);
  const list = tripRecords(u, trip, recs);
  showDrawer("cluster:" + id, `
    <div class="dr-head"><div><div class="dr-kicker">Leak ${esc(cl.id)} · ${cl.types.map(typeChip).join(" ")}</div><h2>${esc(cl.title)}</h2></div><button class="icon-btn" onclick="closeDrawer()" aria-label="Close">${icon("x")}</button></div>
    <div class="dr-kpis">
      <div><div class="kpi-label">Bookings</div><div class="v">${int(cl.n)}</div></div>
      <div><div class="kpi-label">Outside program</div><div class="v ${cl.leaked ? "leak" : ""}">${cl.leaked ? money(cl.leaked) : "In program"}</div></div>
      <div><div class="kpi-label">Recoverable savings</div><div class="v">${range(cl.savings)}</div></div>
    </div>
    <section class="dr-sec"><h3>Root cause</h3><p class="lead">${esc(cl.cause_text || RC()[cl.root_cause])}</p>${cl.explanation ? `<p>${esc(cl.explanation)}</p>` : ""}</section>
    <section class="dr-sec"><h3>Proposed fix</h3>${fixBlock(cl)}</section>
    <section class="dr-sec"><h3>Matched records <span class="muted h-sub">largest booking, ${esc(u.id)}</span></h3>${matchedTable(list, u.id)}</section>
    <div class="dr-foot"><a class="btn btn-primary" href="#/leak/${cl.id}">Open full analysis</a><a class="btn" href="${q({ kind: "leaks", cluster: cl.id })}">View all ${int(cl.n)} bookings</a></div>`);
};

window.openBookingDrawer = async (id) => {
  const b = await loadBundle(id);
  if (!b) return openRecord(id, null, true);
  const { leak: u, trip, records: recs } = b;
  const cl = RUN.clusters.find((c) => c.members.includes(u.id));
  const list = tripRecords(u, trip, recs);
  showDrawer("booking:" + id, `
    <div class="dr-head"><div><div class="dr-kicker">Booking · ${typeChip(u.type)} ${esc(LT()[u.type])}</div><h2 class="mono-h">${esc(u.id)}</h2><div class="muted small">${esc(u.vendor)} · ${esc(u.city || "City unknown")} · ${fmtDate(u.date)} · ${esc(u.lob)}</div></div><button class="icon-btn" onclick="closeDrawer()" aria-label="Close">${icon("x")}</button></div>
    <div class="dr-kpis">
      <div><div class="kpi-label">Paid</div><div class="v ${u.in_program ? "" : "leak"}">${money(u.paid, { exact: true })}</div></div>
      <div><div class="kpi-label">Program price</div><div class="v">${u.cf != null ? money(u.cf, { exact: true }) : "n/a"}</div></div>
      <div><div class="kpi-label">Savings</div><div class="v">${money(u.savings.low, { exact: true })} – ${money(u.savings.high, { exact: true })}</div></div>
    </div>
    <section class="dr-sec"><h3>Matched records</h3>${matchedTable(list, u.id)}</section>
    <section class="dr-sec"><h3>Root cause</h3><p class="lead">${esc(RC()[u.root_cause])}</p>
      <dl class="kv"><dt>Decided by</dt><dd>${esc(CAUSE_BY[u.cause_method] || u.cause_method)}</dd><dt>Recoverable</dt><dd>${u.recoverable ? "Yes" : "No"}</dd><dt>Program price basis</dt><dd>${esc(cap(u.cf_basis))}</dd>${u.comment ? `<dt>Traveler comment</dt><dd>“${esc(u.comment)}”</dd>` : ""}</dl></section>
    ${cl ? `<section class="dr-sec"><h3>Proposed fix <span class="muted h-sub">${esc(cl.title)}</span></h3>${fixBlock(cl)}</section>` : ""}
    <div class="dr-foot">${cl ? `<a class="btn btn-primary" href="#/leak/${cl.id}/${u.id}">Open in leak analysis</a>` : ""}</div>`);
};

window.openRecord = async (id, spendRow, notLeak) => {
  if (!notLeak && (await loadBundle(id))) return openBookingDrawer(id);
  const r = await loadRec(id);
  let body = "";
  if (r) body = `<dl class="kv">${Object.entries(r).filter(([k, v]) => v !== "" && v != null && k !== "id" && k !== "source").map(([k, v]) => `<dt>${esc(((REC_FIELDS[r.source] || []).find(([kk]) => kk === k) || [k, cap(k.replace(/_/g, " "))])[1])}</dt><dd>${fieldVal(k, v)}</dd>`).join("")}</dl>`;
  else if (spendRow) body = `<dl class="kv"><dt>Source</dt><dd>${esc(SRC_LABEL[spendRow.source] || spendRow.source)}</dd><dt>Supplier</dt><dd>${esc(spendRow.vendor)}</dd><dt>Amount</dt><dd>${money(spendRow.usd, { exact: true })}</dd><dt>Category</dt><dd>${esc(CATEGORY[spendRow.category] || spendRow.category)}</dd><dt>Channel</dt><dd>${spendRow.status === "leak" ? "Outside program" : "In program"}</dd><dt>Region</dt><dd>${esc(spendRow.region)}</dd><dt>Line of business</dt><dd>${esc(spendRow.lob)}</dd><dt>Trip</dt><dd class="mono">${esc(spendRow.trip)}</dd></dl>`;
  const ownerId = spendRow && spendRow.leak && spendRow.leak !== id ? spendRow.leak : null;
  const owner = ownerId ? (await loadBundle(ownerId))?.leak : null;
  showDrawer("record:" + id, `
    <div class="dr-head"><div><div class="dr-kicker">${esc(SRC_LABEL[r?.source || spendRow?.source] || "Record")}</div><h2 class="mono-h">${esc(id)}</h2></div><button class="icon-btn" onclick="closeDrawer()" aria-label="Close">${icon("x")}</button></div>
    <section class="dr-sec">${body || `<p class="muted">Program spend line with no flagged booking.</p>`}</section>
    ${owner ? `<section class="dr-sec"><h3>Part of a flagged booking</h3><p><a href="javascript:openBookingDrawer('${owner.id}')">${esc(owner.id)} · ${esc(LT()[owner.type])}</a></p></section>` : ""}`);
};

/* ---------------- shell ---------------- */
function renderHeader() {
  const m = RUN.meta;
  document.getElementById("client-name").textContent = m.client.name;
  document.getElementById("period").textContent = `${fmtDate(m.period[0])} – ${fmtDate(m.period[1])}`;
  document.getElementById("period-opt").textContent = `${fmtMonth(m.period[0])} – ${fmtMonth(m.period[1])}`;
}
window.toggleRail = (open) => {
  const r = document.querySelector(".rail");
  const on = open ?? !r.classList.contains("open");
  r.classList.toggle("open", on);
  document.getElementById("rail-scrim").classList.toggle("open", on);
};
document.addEventListener("click", (e) => { if (e.target.closest(".rail nav a")) toggleRail(false); });
window.toggleMenu = (id) => {
  document.querySelectorAll(".menu").forEach((x) => { if (x.id !== id) x.hidden = true; });
  const el = document.getElementById(id);
  el.hidden = !el.hidden;
};
document.addEventListener("click", (e) => { if (!e.target.closest(".picker")) document.querySelectorAll(".menu").forEach((x) => (x.hidden = true)); });

(async function boot() {
  try {
    const h = await fetch("/api/health", { cache: "no-store" });
    LIVE = h.ok && (await h.json()).live;
  } catch { LIVE = false; }
  RUN = await load("run");
  renderHeader();
  window.addEventListener("hashchange", () => route());
  route();
})();
