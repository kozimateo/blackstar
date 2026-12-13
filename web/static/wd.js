// Shared helpers for the watchdog module pages (Phase 7). No external libraries.
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = (x, d = 0) => x == null || x === "" || isNaN(x) ? "–" : Number(x).toLocaleString("en-GB", {maximumFractionDigits: d, minimumFractionDigits: 0});
const eur = x => x == null ? "–" : "€" + num(x);
async function getJSON(url, opts) { const r = await fetch(url, opts); if (!r.ok) throw new Error((await r.text()).slice(0, 300)); return r.json(); }
// cols: [[key, label, formatter?]]; onRow(row) makes rows clickable
function table(el, rows, cols, onRow) {
  if (!rows || !rows.length) { el.innerHTML = '<p class="muted">Nothing yet.</p>'; return; }
  el.innerHTML = `<div class="table-wrap"><table><thead><tr>${cols.map(c => `<th>${esc(c[1])}</th>`).join("")}</tr></thead><tbody>` +
    rows.map((r, i) => `<tr data-i="${i}"${onRow ? ' style="cursor:pointer"' : ""}>${cols.map(c => `<td>${c[2] ? c[2](r[c[0]], r) : esc(r[c[0]])}</td>`).join("")}</tr>`).join("") +
    "</tbody></table></div>";
  if (onRow) el.querySelectorAll("tbody tr").forEach(tr => tr.onclick = () => onRow(rows[+tr.dataset.i]));
}
// horizontal strip plot: values with one highlighted (a), plus p50/p90 marks
function strip(el, values, mark, p50, p90, unit) {
  const all = values.concat([mark, p50, p90]).filter(v => v != null && v > 0);
  if (!all.length) { el.innerHTML = ""; return; }
  const lo = Math.log(Math.min(...all)) - 0.1, hi = Math.log(Math.max(...all)) + 0.1, X = v => 10 + 580 * (Math.log(v) - lo) / (hi - lo);
  const acc = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() || "#ececed";
  el.innerHTML = `<svg viewBox="0 0 600 70" style="width:100%;height:auto">` +
    values.map(v => `<circle cx="${X(v).toFixed(1)}" cy="30" r="3" fill="#888" fill-opacity=".55"/>`).join("") +
    (p50 ? `<line x1="${X(p50)}" x2="${X(p50)}" y1="12" y2="48" stroke="#ccc" stroke-dasharray="3 3"/><text x="${X(p50)}" y="62" fill="#aaa" font-size="10" text-anchor="middle">fair median</text>` : "") +
    (p90 ? `<line x1="${X(p90)}" x2="${X(p90)}" y1="12" y2="48" stroke="#ccc"/><text x="${X(p90)}" y="10" fill="#aaa" font-size="10" text-anchor="middle">90th pct</text>` : "") +
    (mark ? `<circle cx="${X(mark)}" cy="30" r="6" fill="${acc}"/><text x="${X(mark)}" y="62" fill="${acc}" font-size="10" text-anchor="middle">this one</text>` : "") +
    `</svg><div class="faint" style="font-size:12px">${esc(unit)} (log scale) · grey dots: comparable contracts</div>`;
}
