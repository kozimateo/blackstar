/* Black Star: the tool launcher and nav behaviour, loaded on every page by the shared nav.
   Press / or Ctrl+K (Cmd+K on a Mac) anywhere to find a tool. Nothing typed here leaves the page,
   except when you choose "Search public records", which opens /search?q=... like the home page form. */
(function () {
  "use strict";
  if(window.BlackStar)return;
  var TOOLS = [
    ["Lab","Bar","/static/labs/bar/index.html","Position a floating control and inspect its bounds.","interactive"],
    ["Lab","Frame Diff","/static/labs/frame-diff/index.html","Compare a pair of sample frames at different thresholds.","interactive"],
    ["Lab","Review","/static/labs/review/index.html","Practice approving and rejecting proposed actions.","interactive"],
    ["Everyday checks", "Link Check", "/tools/link-check", "Is this link safe? Age, lookalikes, redirects and phishing lists, scored 0 to 100.", "url phishing domain"],
    ["Everyday checks", "Scam Radar", "/tools/scam-radar", "Paste a suspicious text, SMS or email. Checks its links, numbers and bank details.", "sms email message fraud"],
    ["Everyday checks", "Real Company", "/tools/company", "Is this company real? Age, owners, directors, sanctions, website and public contracts.", "business registry"],
    ["Everyday checks", "Money Finder", "/tools/money-finder", "Search official US sites for unclaimed money in your name.", "unclaimed property"],
    ["Everyday checks", "Privacy Check", "/tools/privacy-check", "A 10-minute checklist: who can see your location, devices and app access.", "iphone android location"],
    ["Everyday checks", "Rental Check", "/tools/rental-check", "Is this holiday rental real? Registration number, price, photos and payment links.", "airbnb booking listing"],
    ["Everyday checks", "Plot Watch", "/tools/plot-watch", "Changes to land and building plots over time.", "land building"],
    ["Watch", "Cam Monitor", "/tools/cams", "Thousands of official public traffic and road-weather cameras on one map.", "camera traffic map"],
    ["Watch", "Street HUD", "/tools/street-hud", "Point your camera at the street: vehicles detected and labelled live, on your device.", "camera live detection vehicles night vision"],
    ["Watch", "Road Radar", "/tools/road-radar", "Live vehicle speed estimates from your camera; the screen flashes red over the limit.", "speed camera traffic live"],
    ["Watch", "Watch", "/tools/watch", "Disruptions, aircraft and satellite passes.", "aircraft satellite ships"],
    ["Watch", "Geo-Truth", "/tools/geo-truth", "Was this photo really taken there, then?", "photo location exif"],
    ["Watchdog", "Watchdog modules", "/tools/watchdog", "How public money and public power are used. Every result is a signal, with sources.", "hub"],
    ["Watchdog", "Fair Price", "/tools/fair-price", "What a road, building or laptop should have cost, from comparable contracts.", "procurement"],
    ["Watchdog", "Copy-Paste Consultants", "/tools/copy-paste", "Paid studies checked for copied text and cost per original page.", "plagiarism"],
    ["Watchdog", "Promise Ledger", "/tools/promises", "Government promises tracked to money and to the ground.", ""],
    ["Watchdog", "Mirror Gap", "/tools/mirror-gap", "Exports one country reports against imports the other reports.", "trade sanctions"],
    ["Watchdog", "Election Fingerprint", "/tools/elections", "Established statistical tests on polling-station results.", "vote"],
    ["Watchdog", "Profit Shift Radar", "/tools/profit-shift", "Where large groups book profits and pay tax.", "tax"],
    ["Watchdog", "Offshore Property", "/tools/property", "Property held through overseas companies, checked against sanctions and public office.", "real estate"],
    ["Watchdog", "Claim vs Plume", "/tools/plumes", "Company climate claims next to measured emissions and methane plumes.", "methane climate"],
    ["Watchdog", "Double Dip", "/tools/double-dip", "The same project funded by several donors.", "grants"],
    ["Watchdog", "Risk Forecast", "/tools/risk", "Where to watch in the next 90 days: regions and buyers, never people.", ""],
    ["Watchdog", "Citizen Check", "/tools/citizen-check", "Photograph a public works site from the street.", "survey"],
    ["Investigate", "Places", "/tools/place", "Everything public about a point on the map.", "place time machine"],
    ["Investigate", "Infra X-ray", "/tools/infra", "Which websites share an operator.", "hosting dns"],
    ["Investigate", "Media Ownership", "/tools/media", "Who owns each outlet.", "news"],
    ["Investigate", "Court & Gazette Watch", "/tools/courts", "Insolvencies and court decisions about organisations.", "legal"],
    ["Investigate", "Crypto Trail", "/tools/crypto", "Sanctions exposure of a wallet.", "bitcoin wallet"],
    ["Investigate", "Image Lab", "/tools/image-lab", "Editing, AI markers, place and time in a picture or clip.", "video forensic"],
    ["Space", "Sky Sweep", "/tools/sky-sweep", "Look up a star in NASA's archive, or check whether a dip you found is a known planet.", "exoplanet tess gaia telescope"],
    ["Records", "Published cases", "/cases", "Reviewed cases with their sources and right of reply.", ""],
    ["Records", "Methods", "/methods", "How every check works.", ""],
    ["Records", "Corrections", "/corrections", "Corrections and right of reply.", ""],
    ["Records", "Journalists", "/leads", "Lead queue for reporters.", ""]
  ];
  var pal, input, list, items = [], idx = 0, opener = null;

  function score(t, q) {
    var name = t[1].toLowerCase(), hay = (t[1] + " " + t[0] + " " + t[3] + " " + t[4]).toLowerCase(), s = 0;
    var parts = q.toLowerCase().split(/\s+/).filter(Boolean);
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      if (hay.indexOf(p) < 0) return -1;
      s += name.indexOf(p) === 0 ? 3 : name.indexOf(p) > 0 ? 2 : 1;
    }
    return s;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  function build() {
    pal = document.createElement("div");
    pal.className = "bs-pal"; pal.setAttribute("role", "dialog"); pal.setAttribute("aria-modal", "true"); pal.setAttribute("aria-label", "Find a tool");
    pal.innerHTML = '<div class="box"><div class="q"><span>$</span><input type="text" autocomplete="off" spellcheck="false" placeholder="Find a tool, or type something to search public records" aria-label="Find a tool"></div><ul role="listbox"></ul><div class="foot"><span>↑ ↓ choose</span><span>Enter open</span><span>Esc close</span></div></div>';
    document.body.appendChild(pal);
    input = pal.querySelector("input"); list = pal.querySelector("ul");
    input.addEventListener("input", render);
    input.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      else if (e.key === "Enter") { e.preventDefault(); go(); }
      else if (e.key === "Tab") { e.preventDefault(); move(e.shiftKey ? -1 : 1); }
    });
    pal.addEventListener("mousedown", function (e) { if (e.target === pal) close(); });
    list.addEventListener("mousemove", function (e) {
      var a = e.target.closest("a"); if (!a) return; var n = +a.getAttribute("data-i"); if (n !== idx) { idx = n; mark(); }
    });
  }
  function render() {
    var q = input.value.trim(), rows = [];
    if (!q) rows = TOOLS.map(function (t) { return t; });
    else {
      var scored = [];
      TOOLS.forEach(function (t) { var s = score(t, q); if (s >= 0) scored.push([s, t]); });
      scored.sort(function (a, b) { return b[0] - a[0]; });
      rows = scored.map(function (x) { return x[1]; });
    }
    items = rows.map(function (t) { return { href: t[2], title: t[1], sub: t[3], tag: t[0] }; });
    if (q) items.push({ href: "/search?q=" + encodeURIComponent(q), title: "Search public records for “" + q + "”", sub: "Organisations, officials in their public role, places, websites, wallets and documents.", tag: "Search" });
    idx = 0; list.innerHTML = items.map(function (it, i) {
      return '<li><a href="' + esc(it.href) + '" data-i="' + i + '" role="option"><b>' + esc(it.title) + '</b><em>' + esc(it.tag) + '</em><small>' + esc(it.sub) + '</small></a></li>';
    }).join("") || '<li class="none">Nothing matches.</li>';
    mark();
  }
  function mark() {
    var els = list.querySelectorAll("a");
    for (var i = 0; i < els.length; i++) {
      var on = i === idx; els[i].classList.toggle("on", on); els[i].setAttribute("aria-selected", on ? "true" : "false");
      if (on) { var t = els[i].offsetTop, h = els[i].offsetHeight; if (t < list.scrollTop) list.scrollTop = t - 6; else if (t + h > list.scrollTop + list.clientHeight) list.scrollTop = t + h - list.clientHeight + 6; }
    }
  }
  function move(d) { if (!items.length) return; idx = (idx + d + items.length) % items.length; mark(); }
  function go() { if (items[idx]) location.href = items[idx].href; }
  function open() {
    halo.setAttribute("aria-expanded","true");
    if (!pal) build();
    opener = document.activeElement; input.value = ""; render(); pal.classList.add("open"); document.documentElement.style.overflow = "hidden"; input.focus();
  }
  function close() {
    halo.setAttribute("aria-expanded","false");
    if (!pal) return; pal.classList.remove("open"); document.documentElement.style.overflow = "";
    if (opener && opener.focus) try { opener.focus(); } catch (e) { }
  }
  function typing(el) { return el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable); }

  document.addEventListener("keydown", function (e) {
    var isOpen = pal && pal.classList.contains("open");
    if (e.key === "Escape" && isOpen) { e.preventDefault(); close(); return; }
    if ((e.key === "k" || e.key === "K") && (e.ctrlKey || e.metaKey)) { e.preventDefault(); isOpen ? close() : open(); return; }
    if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey && !isOpen && !typing(document.activeElement)) { e.preventDefault(); open(); }
  });
  document.addEventListener("click", function (e) { if (e.target.closest && e.target.closest(".bs-launch")) open(); });

  /* nav: mark the current page, keep it in view, show a fade only while more links lie to the right */
  function navInit() {
    var nav = document.querySelector("header.top nav"); if (!nav) return;
    var path = location.pathname.replace(/\/+$/, "") || "/", best = null, bl = -1;
    nav.querySelectorAll("a").forEach(function (a) {
      var h = a.getAttribute("href").replace(/\/+$/, "") || "/";
      var hit = path === h || (h !== "/tools" && path.indexOf(h + "/") === 0);
      if (hit && h.length > bl) { best = a; bl = h.length; }
    });
    if (best) { best.setAttribute("aria-current", "page"); var c = best.offsetLeft - (nav.clientWidth - best.offsetWidth) / 2; nav.scrollLeft = Math.max(0, c); }
    function fade() { if (nav.scrollWidth - nav.clientWidth - nav.scrollLeft > 4) nav.setAttribute("data-more", ""); else nav.removeAttribute("data-more"); }
    nav.addEventListener("scroll", fade, { passive: true }); window.addEventListener("resize", fade); fade();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", navInit); else navInit();
  /* halo rims on tool tiles follow the pointer */
  document.addEventListener("pointermove", function (e) {
    var a = e.target.closest && e.target.closest(".mods a.card"); if (!a) return;
    var r = a.getBoundingClientRect(); a.style.setProperty("--mx", (e.clientX - r.left) + "px"); a.style.setProperty("--my", (e.clientY - r.top) + "px");
  }, { passive: true });
  const halo=document.createElement("button");
  halo.type="button";halo.id="bs-halo";halo.title="Halo · Find a tool (Ctrl K)";
  halo.setAttribute("aria-label",halo.title);halo.setAttribute("aria-expanded","false");
  halo.innerHTML='<svg viewBox="-128 -128 256 256" aria-hidden="true"><circle r="95"/>'+
    Array.from({length:8},(_,i)=>'<g transform="rotate('+45*i+')"><circle cy="-95" r="28"/></g>').join("")+'</svg>';
  halo.onclick=()=>pal?.classList.contains("open")?close():open();
  halo.addEventListener("keydown",event=>{if(event.key==="Escape")close()});
  function install(){
    document.body.append(halo);
    if(!matchMedia("(prefers-reduced-motion: reduce)").matches){
      halo.querySelector("svg").animate([{transform:"scale(.3)"},{transform:"scale(1)"}],{duration:540,easing:"ease-out"});
      halo.querySelectorAll("g circle").forEach((node,i)=>node.animate([{transform:"scale(0)"},{transform:"scale(1)"},{transform:"scale(.38)"}],{duration:900,delay:260+i*58,fill:"backwards"}));
    }
    const head=document.querySelector("main h1:not(.wordmark):not(.sr-only)");
    const row=TOOLS.find(t=>t[2]===location.pathname);
    if(head&&row&&!location.pathname.startsWith("/static/")){
      const tag=document.createElement("div");tag.className="bs-section";
      tag.textContent=row[0]+" / "+String(TOOLS.filter(t=>t[0]===row[0]).indexOf(row)+1).padStart(2,"0");
      head.before(tag);
    }
    const sky=document.getElementById("sky-dive");
    if(!sky)return;
    sky.hidden=false;
    const plot=sky.querySelector("svg"),links=sky.querySelector("nav"),detail=sky.querySelector("output");
    const groups=[...new Set(TOOLS.map(t=>t[0]))];
    function select(group){
      const matches=TOOLS.filter(t=>t[0]===group);
      detail.textContent=matches.length+" destinations";
      links.replaceChildren(...matches.map(t=>{
        const link=document.createElement("a");link.href=t[2];link.textContent=t[1];link.title=t[3];return link;
      }));
      sky.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",String(b.value===group)));
      plot.setAttribute("data-layer",String(groups.indexOf(group)));
      for(const path of plot.querySelectorAll("path"))path.setAttribute("opacity",path.dataset.group===group?"1":".17");
    }
    groups.forEach((g,i)=>{
      const b=document.createElement("button");b.type="button";b.value=g;b.textContent=g;b.onclick=()=>select(g);
      sky.querySelector(".layers").append(b);
      const path=document.createElementNS(plot.namespaceURI,"path");
      path.dataset.group=g;
      path.setAttribute("d","M40 "+(145+i*8)+" Q230 "+(8+i*12)+" 384 "+(110+i*8)+" T740 "+(78+i*17));
      plot.append(path);
    });
    select("Investigate");
  }
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",install);else install();
  window.BlackStar = { open: open, tools: TOOLS };
})();

/* Diagram previews use the same SVG assets as the project gallery. */
(() => {
  const page = document.querySelector("main");
  const tool = window.BlackStar?.tools.find(t => t[2] === location.pathname);
  if (!page || !tool || !location.pathname.startsWith("/tools/")) return;
  const slug = tool[2].split("/").pop();
  const original = page.querySelector(":scope > figure.th");
  const panel = document.createElement("section");
  panel.className = "bs-diagram";
  panel.setAttribute("aria-label", tool[1]+" illustration");
  const image = new Image();
  image.alt = tool[1]+" · animated example";
  image.width = 720; image.height = 366;
  const control = document.createElement("button");
  control.type = "button";
  panel.append(control, image);
  const css = document.createElement("style");
  css.textContent = `
  main .bs-diagram { position:relative;scroll-margin-top:90px;display:grid;grid-template-columns:1fr;margin:4px 0 20px;max-width:720px;overflow:hidden;border:1px solid #313233;background:#101112;border-radius:6px; }
  main .bs-diagram img{display:block;width:100%;height:auto;grid-row:1}
  main .bs-diagram button {display:block;justify-self:start;margin:8px 12px;padding:8px 14px;border:1px solid #474747;border-radius:40px;color:#eee;background:#212224;font:12px "IBM Plex Mono",monospace;cursor:pointer}
  main .bs-diagram button:hover{background:#eee;color:#101010}
  main .bs-diagram img[hidden],main>figure.th.bs-stowed{display:none!important}
  main .bs-diagram.compact{width:fit-content;background:transparent;border:0;margin:0 0 8px;float:none}
  main .bs-diagram.compact button{margin:0}
  main .bs-diagram.on-map{position:fixed;bottom:32px;left:12px;max-width:min(410px,75vw);z-index:1100;float:none}
  @media(min-width:960px){main>.bs-diagram.paired:not(.compact,.on-map){float:right;width:46%;margin:0 0 20px 24px}main>.bs-diagram~:is(section,.stack,.card,.table-wrap,footer,h2){clear:both}}
  `;
  document.head.append(css);
  if(original)panel.classList.add("paired");
  if(slug==="cams")panel.classList.add("on-map");
  function expand(on) {
    image.hidden = !on;
    panel.classList.toggle("compact", !on);
    original?.classList.toggle("bs-stowed", on);
    control.setAttribute("aria-expanded",String(on));
    control.textContent = on ? (original ? "Open interactive view" : "Hide illustration") : "Show illustration";
    if (!on && original) window.dispatchEvent(new Event("resize"));
  }
  control.onclick = () => expand(image.hidden);
  image.onload = () => {
    if(original) original.before(panel); else page.prepend(panel);
    expand(!["cams","street-hud","road-radar"].includes(slug));
  };
  image.src = "/static/instruments/" + slug + ".svg";
})();
