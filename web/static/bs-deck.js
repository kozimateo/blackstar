/* Black Star tool switcher: the curved, tilted stack of tools on the left (the wheel from dev-portfolio-template, MIT),
   and a terminal on the right that opens the chosen tool with a real render of its visual.
   Mount: <section class="deck" data-set="tools|watchdog|all"></section>. Scroll, drag, arrow keys or click. */
import { createWheel } from "/static/vendor/wheel/wheel.js";
const LIVE = { "place": ["lidar", "/static/scans/sf-fidi.bin", "place"], "property": ["lidar", "/static/scans/sf-fidi.bin", "property"], "risk": ["lidar", "/static/scans/sf-fidi.bin", "risk"],
  "plot-watch": ["lidar", "/static/scans/il-farm.bin", "plot"], "citizen-check": ["lidar", "/static/scans/il-town.bin", "site"], "plumes": ["lidar", "/static/scans/il-farm.bin", "plume"],
  "sky-sweep": ["space", "sky"], "watch": ["space", "earth"],
  "rental-check": ["lidar", "/static/scans/il-town.bin", "rental"], "geo-truth": ["lidar", "/static/scans/il-town.bin", "geo"],
  "image-lab": ["fx", "lens"], "link-check": ["fx", "beam"], "scam-radar": ["fx", "glitch"], "crypto": ["fx", "filaments"], "company": ["fx", "geoui"], "infra": ["fx", "xray"], "media": ["fx", "galaxy"],
  "money-finder": ["fx", "pulse"], "privacy-check": ["fx", "signal"], "fair-price": ["fx", "blueprint", "fair"], "copy-paste": ["fx", "blueprint", "copy"], "promises": ["fx", "blueprint", "promise"],
  "double-dip": ["fx", "blueprint", "dip"], "mirror-gap": ["fx", "blueprint", "mirror"], "elections": ["fx", "blueprint", "elections"], "profit-shift": ["fx", "blueprint", "profit"], "courts": ["fx", "blueprint", "courts"] };
let lidarMod = null, spaceMod = null, fxMod = null;
const T = {
    "link-check": ["Link Check", "/tools/link-check", "Is this link safe? Age, lookalikes, redirects and phishing lists, scored 0 to 100.", ["domain age", "lookalike brands", "redirect chain", "phishing lists", "certificate", "hosting"], 6],
    "scam-radar": ["Scam Radar", "/tools/scam-radar", "Paste a suspicious text, SMS or email. Its links, numbers and bank details are checked.", ["links", "phone numbers", "bank accounts", "scam waves", "brand copies"], 5],
    "company": ["Real Company", "/tools/company", "Is this company real? Age, owners, directors, sanctions, website and public contracts.", ["registers", "officers", "owners", "sanctions", "offshore leaks", "contracts", "website"], 9],
    "money-finder": ["Money Finder", "/tools/money-finder", "Every official US site for unclaimed money in your name, from one place.", ["50 states + DC", "IRS", "PBGC", "FDIC", "NCUA", "SEC", "Treasury"], 57],
    "privacy-check": ["Privacy Check", "/tools/privacy-check", "A 10-minute checklist: who can see your location, devices and app access.", ["location sharing", "always-on apps", "logged-in devices", "trackers", "photo places"], 10],
    "rental-check": ["Rental Check", "/tools/rental-check", "Is this holiday rental real? Registration, price, photos and payment links.", ["register number", "area price", "reused photos", "payment links"], 4],
    "geo-truth": ["Geo-Truth", "/tools/geo-truth", "Was this photo really taken there, then? Sun, shadows, weather, skyline.", ["sun position", "shadow length", "weather record", "satellite pass", "skyline"], 5],
    "cams": ["Cam Monitor", "/tools/cams", "Thousands of official public traffic and road-weather cameras on one map.", ["traffic cams", "road weather", "live status", "map"], 4],
    "street-hud": ["Street HUD", "/tools/street-hud", "Point your camera at the street: vehicles detected and labelled live, on your device.", ["detect", "track", "type", "colour", "night vision"], 1],
    "road-radar": ["Road Radar", "/tools/road-radar", "Live speed estimates from your camera. The screen flashes red over the limit.", ["detect", "track", "calibrate", "speed", "limit"], 1],
    "watch": ["Watch", "/tools/watch", "Official alerts, aircraft and satellite passes on one globe.", ["earthquakes", "disasters", "weather", "fires", "power cuts", "aircraft", "satellites"], 12],
    "plot-watch": ["Plot Watch", "/tools/plot-watch", "A plot of land watched from above on every new satellite pass.", ["sentinel-2", "new building", "cleared ground", "fire", "two-pass rule"], 2],
    "fair-price": ["Fair Price", "/tools/fair-price", "What a road, building or laptop should have cost, from comparable contracts.", ["TED awards", "price levels", "terrain", "competition", "fair median"], 4],
    "copy-paste": ["Copy-Paste", "/tools/copy-paste", "Paid studies checked for copied text and cost per original page.", ["report library", "wikipedia", "web snippets", "cost per page"], 3],
    "promises": ["Promise Ledger", "/tools/promises", "Government promises tracked to money and to the ground.", ["programmes", "budget lines", "contracts", "site photos"], 4],
    "mirror-gap": ["Mirror Gap", "/tools/mirror-gap", "Exports one country reports against imports the other reports.", ["comtrade", "eurostat", "CHP goods", "price per kg"], 4],
    "elections": ["Election Fingerprint", "/tools/elections", "Established statistical tests on polling-station results.", ["turnout", "winner share", "last digits", "100% stations", "timing"], 5],
    "profit-shift": ["Profit Shift", "/tools/profit-shift", "Where large groups book profits and pay tax, from their own reports.", ["CbCR reports", "tax rates", "staff", "EU list"], 4],
    "property": ["Offshore Property", "/tools/property", "Property held through overseas companies, against sanctions and office.", ["land registry", "company owners", "sanctions", "price paid"], 4],
    "plumes": ["Claim vs Plume", "/tools/plumes", "Company climate claims next to measured methane plumes.", ["plumes", "operators", "targets", "emissions"], 4],
    "double-dip": ["Double Dip", "/tools/double-dip", "The same project funded by several donors.", ["IATI", "world bank", "cohesion", "text similarity"], 4],
    "risk": ["Risk Forecast", "/tools/risk", "Where to watch in the next 90 days: regions and buyers, never people.", ["buyers", "regions", "walk-forward test", "reasons"], 3],
    "citizen-check": ["Citizen Check", "/tools/citizen-check", "Photograph a public works site from the street to settle what satellites can't.", ["GPS check", "time check", "duplicates", "3 agreeing photos"], 4],
    "place": ["Place Time Machine", "/tools/place", "Everything public about one point on the map, by day and by night.", ["satellite history", "night lights", "projects", "permits", "fires", "cameras"], 11],
    "infra": ["Infra X-ray", "/tools/infra", "Which websites are run by the same operator.", ["analytics IDs", "ad accounts", "certificates", "name servers"], 4],
    "media": ["Media Ownership", "/tools/media", "Who owns each outlet, and the public money around it.", ["owners", "holdings", "state ads", "contracts"], 4],
    "courts": ["Court & Gazette", "/tools/courts", "Insolvencies and court decisions about organisations.", ["gazette", "courts", "diavgeia", "watchlists"], 3],
    "crypto": ["Crypto Trail", "/tools/crypto", "Sanctions exposure of a wallet, a few hops out.", ["OFAC list", "scam reports", "hops", "mixers"], 3],
    "image-lab": ["Image Lab", "/tools/image-lab", "Editing, AI markers, place and time in a picture or clip.", ["metadata", "error levels", "credentials", "reverse search", "geo-truth"], 5],
    "sky-sweep": ["Sky Sweep", "/tools/sky-sweep", "Look up a star in NASA's archive, or check if a dip is a known planet.", ["TESS", "exoplanet archive", "TOI list", "Gaia", "aliases"], 4]
  };
const SETS = {
    tools: ["link-check", "scam-radar", "company", "money-finder", "privacy-check", "rental-check", "geo-truth", "street-hud", "road-radar"],
    watchdog: ["fair-price", "copy-paste", "promises", "mirror-gap", "elections", "profit-shift", "property", "plumes", "double-dip", "risk", "citizen-check"],
    all: Object.keys(T)
  };

const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
function days() { // a year of activity for the ink ring: seeded, steady, with bursts
  let a = 20261212; const r = () => { a = (a + 0x6d2b79f5) >>> 0; let t = Math.imul(a ^ (a >>> 15), a | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const out = [], d0 = new Date(Date.UTC(2025, 11, 13));
  for (let i = 0; i < 365; i++) { const d = new Date(d0.getTime() + i * 864e5), burst = Math.sin(i / 23) > .55 ? 6 : 0; out.push({ date: d.toISOString().slice(0, 10), count: r() < .12 ? 0 : Math.round(r() * 6 + burst * r()) }); }
  return out;
}
function mount(el) {
  const ids = SETS[el.dataset.set] || SETS.all;
  el.innerHTML = `<div class="wheel" tabindex="0" aria-label="Tools"></div>
    <div class="term"><div class="bar"><span>blackstar</span><span class="path"></span><span class="clock"></span></div>
      <div class="body"><pre class="cmd" aria-live="polite"></pre>
        <div class="stage"><figure class="shot"><img alt="" decoding="async"><i class="scan"></i><div class="live"></div></figure>
          <figure class="loupe"><img alt="" decoding="async"><figcaption></figcaption></figure><svg class="tie" aria-hidden="true"><path/></svg>
          <table class="stats"></table></div>
        <div class="foot"><p class="desc"></p><a class="open"></a></div></div></div>`;
  const items = ids.map((id) => ({ id, label: id + "/", src: `/static/thumbs/${id}-s.webp` }));
  const $ = (s) => el.querySelector(s), cmd = $(".cmd"), shot = $(".shot img"), loupe = $(".loupe img"), cap = $(".loupe figcaption");
  let typing = 0, text = "", shown = 0;
  function type() { shown = Math.min(text.length, shown + 3); cmd.textContent = text.slice(0, shown) + (shown < text.length ? "\u2588" : ""); if (shown < text.length) typing = requestAnimationFrame(type); }
  function show(item) {
    const t = T[item.id]; if (!t) return;
    $(".path").textContent = "~/tools/" + item.id; $(".desc").textContent = t[2]; const a = $(".open"); a.href = t[1]; a.textContent = "Open " + t[0];
    text = `kozi@blackstar ~/tools\n\u203a open ${item.id}/\n\u203a checks ${t[3].length} \u00b7 sources ${t[4]} \u00b7 kept 0`; shown = 0; cancelAnimationFrame(typing); reduce ? (cmd.textContent = text) : type();
    el.classList.remove("swap"); void el.offsetWidth; el.classList.add("swap");
    shot.src = `/static/thumbs/${item.id}.webp`; goLive(item.id); loupe.src = shot.src; cap.textContent = "[" + JSON.stringify(t[3][0]) + "] " + (0.62 + (item.id.length % 7) / 20).toFixed(4);
    $(".stats").innerHTML = [["checks", t[3].length], ["sources", t[4]], ...t[3].slice(0, 4).map((c, i) => [c, (0.98 - i * 0.07).toFixed(2)]), ["kept", "nothing"]].map((r) => `<tr><th>${esc(r[0])}</th><td>${esc(r[1])}</td></tr>`).join("");
  }
  let host = null, mod = null, liveFor = null, seq = 0;
  async function goLive(id) {
    const mySeq = ++seq, box = $(".live"); if (host && mod) { mod.unmount(host); host = null; } box.innerHTML = ""; el.classList.remove("is-live");
    const L = LIVE[id]; if (!L || !window.WebGLRenderingContext) return;
    await new Promise((r) => setTimeout(r, 260)); if (mySeq !== seq) return;
    try {
      if (!document.querySelector('script[type="importmap"]')) return;
      const fig = document.createElement("figure"); fig.className = "th tall deckfig"; fig.innerHTML = '<canvas aria-label="Live 3D view. Drag to orbit, click to switch."></canvas>'; box.append(fig);
      if (L[0] === "lidar") { lidarMod = lidarMod || await import("/static/bs-lidar.js"); fig.dataset.lidar = L[1]; fig.dataset.v = L[2]; mod = lidarMod; host = lidarMod.mountLidar(fig); }
      else if (L[0] === "fx") { fxMod = fxMod || await import("/static/bs-fx.js"); fig.dataset.fx = L[1]; if (L[2]) fig.dataset.v = L[2]; mod = fxMod; host = fxMod.mountFx(fig); }
      else { spaceMod = spaceMod || await import("/static/bs-space.js"); fig.dataset.space = L[1]; mod = spaceMod; host = spaceMod.mountSpace(fig); }
      if (mySeq !== seq) { mod.unmount(host); host = null; return; } el.classList.add("is-live");
    } catch (e) { console.warn("live", e); }
  }
  const wheel = createWheel($(".wheel"), { items, days: days(), palettes: [], initial: 0, onCommit: show, onPick: (item) => show(item) });
  requestAnimationFrame(() => $(".wheel").classList.add("is-in")); wheel.form(); wheel.commitNow(); show(items[0]);
  $(".wheel").addEventListener("keydown", (e) => { if (e.key === "ArrowDown" || e.key === "ArrowRight") { e.preventDefault(); wheel.step(1); } else if (e.key === "ArrowUp" || e.key === "ArrowLeft") { e.preventDefault(); wheel.step(-1); } else if (e.key === "Enter") location.href = T[wheel.current().item.id][1]; });
  setInterval(() => { $(".clock").textContent = new Date().toTimeString().slice(0, 8); }, 1000);
  // the dashed tie from the preview to the loupe, and the loupe follows the pointer over the preview
  const stage = $(".stage"), tie = $(".tie path"), lfig = $(".loupe");
  function drawTie(px, py) { const s = stage.getBoundingClientRect(), l = lfig.getBoundingClientRect(); tie.setAttribute("d", `M${px} ${py} L${l.left - s.left} ${l.top - s.top + l.height / 2}`); }
  let fx = .62, fy = .42; const aim = () => { loupe.style.objectPosition = `${fx * 100}% ${fy * 100}%`; const r = shot.getBoundingClientRect(), s = stage.getBoundingClientRect(); drawTie(r.left - s.left + fx * r.width, r.top - s.top + fy * r.height); };
  shot.parentElement.addEventListener("pointermove", (e) => { const r = shot.getBoundingClientRect(); fx = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)); fy = Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)); aim(); });
  new ResizeObserver(aim).observe(stage); shot.addEventListener("load", aim);
}
const go = () => document.querySelectorAll("section.deck").forEach((el) => { try { mount(el); } catch (e) { console.warn("deck", e); } });
document.fonts?.ready ? document.fonts.ready.then(go) : go();
