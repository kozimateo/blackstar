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
  var activeMic=null, pal, input, list, items = [], idx = 0, opener = null;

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
    const bar=document.createElement("div");
    bar.className="halo-actions";
    bar.innerHTML='<a href="/#sky-dive">Sky Dive ↘</a><button type="button">Speak</button><button type="button">Read choices</button><small role="status"></small>';
    pal.querySelector(".q").after(bar);
    const [mic,read]=bar.querySelectorAll("button"), note=bar.querySelector("small");
    bar.querySelector("a").onclick=e=>{
      close();
      const sky=document.getElementById("sky-dive");
      if(sky){e.preventDefault();sky.scrollIntoView({block:"start"});sky.querySelector("button")?.focus({preventScroll:true})}
    };
    const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
    mic.disabled=!Speech;
    read.disabled=!window.speechSynthesis;
    const hint=Speech?"Say a tool name or Sky Dive. Your browser may process voice online.":"Voice input unavailable here. Type a tool name.";
    note.textContent=hint;
    read.onclick=()=>{
      const names=Array.from(list.querySelectorAll("a")).slice(0,3).map(a=>a.innerText).join(". ");
      speechSynthesis.cancel();
      speechSynthesis.speak(new SpeechSynthesisUtterance(names||"Try Sky Dive or another tool name"));
    };
    mic.onclick=()=>{
      if(activeMic){activeMic.abort();return}
      const rec=new Speech();
      rec.lang="en-US";
      rec.onresult=e=>{
        if(activeMic!==rec||!pal.classList.contains("open"))return;
        const clean=s=>s.toLowerCase().replace(/[^a-z0-9]/g,"");
        const phrase=e.results[0][0].transcript.replace(/^(open|show|go to) +/i,"").trim();
        if(clean(phrase)==="skydive"){bar.querySelector("a").click();return}
        const match=TOOLS.find(t=>clean(t[1])===clean(phrase));
        if(match){close();location.assign(match[2]);return}
        input.value=phrase;render();note.textContent="Choose a match or try again.";
      };
      rec.onerror=()=>{note.textContent="No voice input. Check microphone access or type instead."};
      rec.onend=()=>{if(activeMic===rec){activeMic=null;mic.textContent="Speak"}};
      try{rec.start();activeMic=rec;mic.textContent="Stop";note.textContent=hint}catch{note.textContent="Voice unavailable. Type instead."}
    };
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
    activeMic?.abort();window.speechSynthesis?.cancel();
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
  const skin=document.createElement("style");
  skin.textContent=`
  body #bs-halo{position:fixed;right:18px;bottom:18px;width:clamp(58px,6vw,78px);height:auto;aspect-ratio:1;padding:0;border:none;background:transparent;touch-action:none;cursor:grab;z-index:3010;filter:drop-shadow(0 5px 8px #0009)}
  body #bs-halo:active{cursor:grabbing}
  .halo-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:12px 16px;border-bottom:1px solid #363638}
  body .bs-pal .halo-actions :is(a,button){display:block;background:#242427;color:#fafafa;font:12px Inter,Arial,sans-serif;border:1px solid #424247;border-radius:20px;padding:8px 12px;cursor:pointer;text-decoration:none}
  .halo-actions small{width:100%;font:12px/1.45 Inter,Arial,sans-serif;color:#b9b9be}
  .halo-actions button:disabled{opacity:.5}
  body .bs-pal .box{overflow:auto;max-height:78dvh}
  body.home .catalog{gap:clamp(6px,1vw,15px);padding:clamp(10px,2.4vw,36px);background:#070708}
  body.home .catalog .instrument:not(.hero){background:linear-gradient(145deg,#19191b,#101012);border:1px solid #29292b;border-radius:8px}
  .catalog .lookup .bs-q{border-bottom:1px solid #505054}
  .catalog .readout a:hover{color:#ff8268}
  body.home #sky-dive{scroll-margin:80px;background:radial-gradient(ellipse at 74% 58%,#1b1d21,transparent 58%),#09090a}
  body.home #sky-dive h2,body.home #bs-workbench h2{font:400 clamp(38px,5.6vw,86px)/1 Inter,Arial,sans-serif;letter-spacing:-.065em}
  main[data-board]{padding-bottom:100px}
  main[data-board] h1{letter-spacing:-.059em;line-height:1.04;text-wrap:balance}
  main[data-board] :is(input:not([type=checkbox],[type=radio],[type=range]),textarea,select){border-radius:5px;border-color:#404044}
  main[data-board] .card{background:#131315;border:1px solid #29292d;border-radius:7px}
  main[data-board] th{letter-spacing:.055em;font:11px/1.45 "IBM Plex Mono",monospace;text-transform:uppercase}
  main[data-board] td{font-variant-numeric:tabular-nums}
  body .leaflet-container{background:#101113}
  body .leaflet-tile-pane{filter:grayscale(1) invert(1) contrast(.86) brightness(.93)}
  body .leaflet-control-zoom a{background:#19191b;color:white}
  body .leaflet-tooltip{background:#0d0e10eb;color:white;border:1px solid #ffffff36;border-left:3px solid #ff7046;font:11px monospace}
  @media(max-width:680px){body.home .catalog{padding:8px}body #bs-halo{right:10px;bottom:12px}}
  `;
  if(location.pathname==="/tools/road-radar"){
    skin.textContent+=`
      body{background:#071510}
      main[data-board]{--point:#c8ff90;--paper:#c8ff90}
      main[data-board] h1{color:#e4faea}
      main[data-board] .bs-section:before{content:"";display:inline-block;width:38px;height:12px;transform:skewX(-28deg);margin-right:12px;background:repeating-linear-gradient(90deg,#c8ff90 0 3px,transparent 3px 6px)}
      main[data-board] .live-wrap{border:1px solid #42725f;border-radius:12px;background:radial-gradient(ellipse,#163a30,#06120d)}
      main[data-board]>.ctl{background:#112a21;border:1px solid #244c3c;border-radius:10px;padding:16px;gap:12px}
      main[data-board] #status{font:12px/1.6 "IBM Plex Mono",monospace;color:#c3e6cf;border-left:2px solid #a8e984;padding:6px 12px}
      main[data-board] .ctl input{background:#091c15;border-color:#487861;color:#e3fae9}
      main[data-board] button.primary:hover{background:#eaffcf}
    `;
  }
  document.head.append(skin);
  halo.title="Halo · Drag to move, press to explore";
  halo.setAttribute("aria-label",halo.title);
  const c=document.createElement("canvas");
  c.width=c.height=216;c.style.cssText="width:100%;height:100%;display:block";
  halo.replaceChildren(c);
  const ctx=c.getContext("2d"),reduce=matchMedia("(prefers-reduced-motion: reduce)");
  let start,dragged=false,look=0,tilt=0,phase=0,last=-100;
  const place=(x,y)=>{
    halo.style.left=Math.max(0,Math.min(innerWidth-halo.offsetWidth,x))+"px";
    halo.style.top=Math.max(0,Math.min(innerHeight-halo.offsetHeight,y))+"px";
    halo.style.right=halo.style.bottom="auto";
  };
  halo.onpointerdown=e=>{
    if(!e.isPrimary||e.button!==0)return;
    const r=halo.getBoundingClientRect();start=[e.clientX,e.clientY,r.x,r.y];dragged=false;halo.setPointerCapture(e.pointerId)
  };
  halo.onpointermove=e=>{
    if(!start)return;
    const dx=e.clientX-start[0],dy=e.clientY-start[1];
    if(Math.hypot(dx,dy)>5)dragged=true;
    if(dragged)place(start[2]+dx,start[3]+dy)
  };
  halo.onlostpointercapture=()=>{start=null};
  halo.addEventListener("click",e=>{if(dragged&&e.detail){e.stopImmediatePropagation();dragged=false}},true);
  addEventListener("resize",()=>{if(halo.style.left)place(halo.offsetLeft,halo.offsetTop)});
  addEventListener("pointermove",e=>{
    const r=halo.getBoundingClientRect();
    look=Math.tanh((e.clientX-r.x-r.width/2)/180);tilt=Math.tanh((e.clientY-r.y-r.height/2)/180)
  },{passive:true});
  function draw(now){
    if(!reduce.matches)requestAnimationFrame(draw);
    if(now-last<30&&!reduce.matches)return;
    last=now;
    const t=reduce.matches?0:now/1000,on=halo.getAttribute("aria-expanded")==="true";
    phase+=((on?1:0)-phase)*(reduce.matches?1:.13);
    ctx.setTransform(3,0,0,3,108,108+5*Math.sin(2*t));ctx.clearRect(-40,-40,80,80);
    function ball(x,y,r,hot){
      const g=ctx.createRadialGradient(x-r*.36,y-r*.55,0,x,y,r);
      ["#fff",hot?"#ff9861":"#dce4ec",hot?"#e64114":"#60636b","#101116","#ccc"].forEach((v,i)=>g.addColorStop([0,.25,.49,.87,1][i],v));
      ctx.fillStyle=g;ctx.beginPath();ctx.arc(x,y,r,0,7);ctx.fill()
    }
    const parts=[{z:0,paint:()=>{
      ball(0,0,14-phase*2,false);
      ctx.fillStyle="#090a0d";ctx.beginPath();ctx.ellipse(look*3,tilt*3,9,6,0,0,7);ctx.fill();
      for(const x of [-3,3]){ctx.fillStyle=on?"#ff7950":"white";ctx.beginPath();ctx.ellipse(look*4+x,tilt*4,1.3,Math.sin(t*1.7)>.993?.45:2.7,0,0,7);ctx.fill()}
    }}];
    for(let i=0;i<96;i++){
      const a=i*Math.PI/48+t*.44+phase*1.2,d=23+phase*4,b=.86+.32*Math.sin(t*.8)+tilt*.23;
      const u=d*Math.cos(a),v=d*Math.sin(a)*Math.cos(b),z=d*Math.sin(a)*Math.sin(b),k=106/(106-z),w=-.57+.32*look;
      const x=k*(u*Math.cos(w)-v*Math.sin(w)),y=k*(v*Math.cos(w)+u*Math.sin(w));
      parts.push({z,paint:()=>{if(i%12===0)ball(x,y,k*(3.25+phase),i===0);else{ctx.fillStyle="#e4ebff99";ctx.fillRect(x,y,.9,.9)}}})
    }
    parts.sort((a,b)=>a.z-b.z).forEach(p=>p.paint())
  }
  draw(0);reduce.addEventListener("change",()=>draw(performance.now()));
  new MutationObserver(()=>{if(reduce.matches)draw(0)}).observe(halo,{attributes:true,attributeFilter:["aria-expanded"]});
  halo.onclick=()=>pal?.classList.contains("open")?close():open();
  halo.addEventListener("keydown",event=>{if(event.key==="Escape")close()});
  function install(){
    document.body.append(halo);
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
  // Keep the native, task-specific viewers. Omit generic demo scenes on forms.
  const viewers=["sky-sweep","watch","place","scam-radar","image-lab","geo-truth","infra","crypto","link-check"];
  if(!viewers.includes(slug))page.querySelector(":scope > figure.th")?.remove();
  if(!["sky-sweep","watch","place"].includes(slug))return;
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
  main .bs-diagram { position:relative;scroll-margin-top:90px;display:grid;grid-template-columns:1fr;margin:4px 0 20px;max-width:720px;overflow:hidden;border:1px solid #313233;background:#070708;border-radius:6px; }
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
    expand(true);
  };
  image.src = "/static/instruments/" + slug + ".svg";
})();
