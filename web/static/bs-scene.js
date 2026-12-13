/* Black Star tool visuals: one interactive illustration at the top of each tool page.
   <figure class="th" data-scene="drone" data-v="plot" data-mode="nv"><canvas></canvas><figcaption>…</figcaption></figure>
   Everything here is drawn from code, with example values. Nothing is fetched and nothing about the visitor is kept.
   Detection boxes go on buildings, plots, vehicles, ships, documents and accounts only, never on people.
   ?frame=MS renders one frozen moment (screenshots); prefers-reduced-motion draws a still frame. */
(function () {
  "use strict";
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var QS = new URLSearchParams(location.search), FROZEN = QS.has("frame") ? +QS.get("frame") : null;
  var MONO = "'IBM Plex Mono', ui-monospace, monospace", SANS = "Inter, system-ui, sans-serif";
  var TAU = Math.PI * 2;
  function rng(seed) { return function () { seed = (seed + 0x6D2B79F5) | 0; var t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
  function hash(s) { var h = 2166136261; for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function ease(t) { t = clamp(t, 0, 1); return 1 - Math.pow(1 - t, 3); }
  function smooth(t) { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); }
  var PAL = {
    mono: { bg: "#060608", fg: "236,236,237", dim: "120,120,124", hud: "170,170,174", hi: "255,255,255", warn: "235,153,116", bad: "224,78,106", ok: "93,192,130", med: "223,204,102", info: "127,163,230" },
    nv: { bg: "#010805", fg: "178,255,206", dim: "52,128,86", hud: "150,240,182", hi: "226,255,236", warn: "238,226,140", bad: "255,140,120", ok: "178,255,206", med: "238,226,140", info: "178,255,206" },
    thermal: { bg: "#040404", fg: "230,230,230", dim: "105,105,105", hud: "205,205,205", hi: "255,255,255", warn: "255,196,120", bad: "255,112,92", ok: "205,205,205", med: "255,220,150", info: "205,205,205" }
  };

  /* ================================================================ host ================================================================ */
  var hosts = [];
  function Host(fig) {
    this.fig = fig; this.cv = fig.querySelector("canvas"); this.ctx = this.cv.getContext("2d");
    this.name = fig.getAttribute("data-scene"); this.v = fig.getAttribute("data-v") || ""; this.mode = fig.getAttribute("data-mode") || "mono";
    this.pal = PAL[this.mode] || PAL.mono; this.r = rng(hash(this.name + this.v));
    this.m = { x: -1, y: -1, in: false, down: false, dx: 0, dy: 0, moved: 0, lx: 0, ly: 0 };
    this.t0 = performance.now(); this.visible = true; this.click = null; this.clickAt = -1e9; this.state = {};
    this.scene = SCENES[this.name];
    var self = this;
    this.cv.addEventListener("pointerdown", function (e) { var p = self.pos(e); self.m.down = true; self.m.moved = 0; self.m.lx = p.x; self.m.ly = p.y; try { self.cv.setPointerCapture(e.pointerId); } catch (_) { } });
    this.cv.addEventListener("pointermove", function (e) {
      var p = self.pos(e); self.m.x = p.x; self.m.y = p.y; self.m.in = true;
      if (self.m.down) { self.m.dx += p.x - self.m.lx; self.m.dy += p.y - self.m.ly; self.m.moved += Math.abs(p.x - self.m.lx) + Math.abs(p.y - self.m.ly); self.m.lx = p.x; self.m.ly = p.y; }
    });
    this.cv.addEventListener("pointerup", function (e) { var p = self.pos(e); if (self.m.down && self.m.moved < 6) { self.click = p; self.clickAt = self.now(); } self.m.down = false; });
    this.cv.addEventListener("pointerleave", function () { self.m.in = false; self.m.down = false; });
    this.cv.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); self.click = { x: self.W / 2, y: self.H / 2, key: true }; self.clickAt = self.now(); } });
    this.resize();
    if (this.scene.init) this.scene.init(this);
  }
  Host.prototype.pos = function (e) { var r = this.cv.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
  Host.prototype.now = function () { return FROZEN != null ? FROZEN : (reduce ? 4000 : performance.now() - this.t0); };
  Host.prototype.resize = function () {
    var dpr = Math.min(2, window.devicePixelRatio || 1), w = this.fig.clientWidth, h = this.cv.clientHeight || 300;
    if (w === this.W && h === this.H) return false;
    this.W = w; this.H = h; this.dpr = dpr; this.cv.width = Math.round(w * dpr); this.cv.height = Math.round(h * dpr);
    this.vig = null; if (this.scene && this.scene.resize) this.scene.resize(this); return true;
  };
  Host.prototype.c = function (k, a) { return "rgba(" + this.pal[k] + "," + (a == null ? 1 : +a.toFixed(3)) + ")"; };
  Host.prototype.font = function (px, w, fam) { this.ctx.font = (w || 400) + " " + px + "px " + (fam || MONO); };
  Host.prototype.frame = function () {
    var t = this.now(), ctx = this.ctx;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
    ctx.fillStyle = this.pal.bg; ctx.fillRect(0, 0, this.W, this.H);
    this.scene.draw(this, t);
    this.click = null; this.m.dx = 0; this.m.dy = 0;
  };

  /* ============================================================= shared drawing ============================================================= */
  function text(s, str, x, y, o) {
    o = o || {}; var ctx = s.ctx; s.font(o.size || 10, o.weight || 400, o.fam);
    ctx.textAlign = o.align || "left"; ctx.textBaseline = o.base || "middle"; ctx.fillStyle = o.color || s.c("hud", .9);
    if ("letterSpacing" in ctx) ctx.letterSpacing = (o.track == null ? .08 : o.track) * (o.size || 10) + "px";
    ctx.fillText(str, x, y); if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
    return ctx.measureText(str).width;
  }
  function brackets(s, x, y, w, h, len, col, lw) {
    var ctx = s.ctx; ctx.strokeStyle = col; ctx.lineWidth = lw || 1.2; len = Math.min(len, w / 2, h / 2); ctx.beginPath();
    ctx.moveTo(x, y + len); ctx.lineTo(x, y); ctx.lineTo(x + len, y); ctx.moveTo(x + w - len, y); ctx.lineTo(x + w, y); ctx.lineTo(x + w, y + len);
    ctx.moveTo(x + w, y + h - len); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w - len, y + h); ctx.moveTo(x + len, y + h); ctx.lineTo(x, y + h); ctx.lineTo(x, y + h - len); ctx.stroke();
  }
  function tag(s, x, y, str, col, o) { // a small boxed label
    o = o || {}; var ctx = s.ctx, size = o.size || 9.5; s.font(size, 500);
    if ("letterSpacing" in ctx) ctx.letterSpacing = size * .08 + "px";
    var w = ctx.measureText(str).width + 10, h = size + 7, bx = o.align === "right" ? x - w : x, by = y - h / 2;
    ctx.fillStyle = o.fill || "rgba(0,0,0,.72)"; ctx.fillRect(bx, by, w, h);
    ctx.strokeStyle = col; ctx.lineWidth = 1; ctx.strokeRect(bx + .5, by + .5, w - 1, h - 1);
    ctx.fillStyle = col; ctx.textAlign = "left"; ctx.textBaseline = "middle"; ctx.fillText(str, bx + 5, y + .5);
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
    return { x: bx, y: by, w: w, h: h };
  }
  function leader(s, x, y, tx, ty, str, col, a) { // dot, elbow line, label
    var ctx = s.ctx; a = a == null ? 1 : a; if (a <= .01) return; ctx.globalAlpha = a;
    var right = tx >= x; ctx.strokeStyle = col; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(tx, ty); ctx.lineTo(tx + (right ? 12 : -12), ty); ctx.stroke();
    ctx.fillStyle = col; ctx.fillRect(x - 2, y - 2, 4, 4);
    tag(s, tx + (right ? 14 : -14), ty, str, col, { align: right ? "left" : "right" }); ctx.globalAlpha = 1;
  }
  function decode(str, p, seed) { // scramble text that settles left to right
    if (p >= 1) return str; var set = "#%&*+=/<>[]01", out = "";
    for (var i = 0; i < str.length; i++) out += str[i] === " " ? " " : (i / str.length < p ? str[i] : set[(i * 7 + Math.floor(seed / 60)) % set.length]);
    return out;
  }
  function timecode(t) { var s = Math.floor(t / 1000), f = Math.floor((t % 1000) / 1000 * 30); function p(n) { return (n < 10 ? "0" : "") + n; } return p(Math.floor(s / 3600)) + ":" + p(Math.floor(s / 60) % 60) + ":" + p(s % 60) + ":" + p(f); }
  function hud(s, t, o) { // frame chrome: corner brackets, labels, REC
    var W = s.W, H = s.H, ctx = s.ctx, col = s.c("hud", .85);
    brackets(s, 8, 8, W - 16, H - 16, 16, s.c("hud", .7), 1.5);
    if (o.tl) text(s, o.tl, 20, 22, { color: col });
    if (o.bl) text(s, o.bl, 20, H - 21, { color: s.c("hud", .7) });
    if (o.br) text(s, o.br, W - 20, H - 21, { color: s.c("hud", .7), align: "right" });
    if (o.rec !== false) {
      var on = Math.floor(t / 600) % 2 === 0 || reduce;
      var tw = text(s, timecode(t + 41000), W - 20, 22, { color: col, align: "right" });
      text(s, "REC", W - 30 - tw, 22, { color: col, align: "right" });
      if (on) { ctx.fillStyle = s.c("bad", .95); ctx.beginPath(); ctx.arc(W - 58 - tw, 22, 3.5, 0, TAU); ctx.fill(); }
    } else if (o.tr) text(s, o.tr, W - 20, 22, { color: col, align: "right" });
  }
  var NOISE = null;
  function noiseTiles() {
    if (NOISE) return NOISE; NOISE = [];
    for (var k = 0; k < 4; k++) {
      var c = document.createElement("canvas"); c.width = c.height = 160; var g = c.getContext("2d"), im = g.createImageData(160, 160), r = rng(99 + k);
      for (var i = 0; i < im.data.length; i += 4) { var v = r() * 255; im.data[i] = im.data[i + 1] = im.data[i + 2] = v; im.data[i + 3] = r() < .5 ? 34 : 0; }
      g.putImageData(im, 0, 0); NOISE.push(c);
    }
    return NOISE;
  }
  function post(s, t, o) { // sensor look: grain, scanlines, vignette, optional tint
    var ctx = s.ctx, W = s.W, H = s.H; o = o || {};
    if (o.tint) { ctx.globalCompositeOperation = "multiply"; ctx.fillStyle = o.tint; ctx.fillRect(0, 0, W, H); ctx.globalCompositeOperation = "source-over"; }
    if (o.lift) { ctx.globalCompositeOperation = "screen"; ctx.fillStyle = o.lift; ctx.fillRect(0, 0, W, H); ctx.globalCompositeOperation = "source-over"; }
    var n = noiseTiles()[Math.floor(t / 70) % 4], ox = (Math.floor(t / 70) * 37) % 160, oy = (Math.floor(t / 70) * 59) % 160;
    ctx.globalAlpha = o.grain == null ? .55 : o.grain; ctx.globalCompositeOperation = "overlay";
    for (var y = -oy; y < H; y += 160) for (var x = -ox; x < W; x += 160) ctx.drawImage(n, x, y);
    ctx.globalCompositeOperation = "source-over"; ctx.globalAlpha = 1;
    if (o.scan !== false) { ctx.fillStyle = "rgba(0,0,0,.16)"; for (var yy = 0; yy < H; yy += 3) ctx.fillRect(0, yy, W, 1); }
    if (!s.vig) { var g = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * .25, W / 2, H / 2, Math.max(W, H) * .72); g.addColorStop(0, "rgba(0,0,0,0)"); g.addColorStop(1, "rgba(0,0,0,.78)"); s.vig = g; }
    ctx.fillStyle = s.vig; ctx.fillRect(0, 0, W, H);
  }
  function dotGrid(s, step, a) { var ctx = s.ctx; ctx.fillStyle = s.c("dim", a); for (var y = step / 2; y < s.H; y += step) for (var x = step / 2; x < s.W; x += step) ctx.fillRect(x, y, 1, 1); }
  function plus(s, x, y, a) { var ctx = s.ctx; ctx.strokeStyle = s.c("hud", a); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(x - 4, y); ctx.lineTo(x + 4, y); ctx.moveTo(x, y - 4); ctx.lineTo(x, y + 4); ctx.stroke(); }
  function scanPhase(s, t, period) { var since = t - Math.max(0, s.clickAt); return s.clickAt > 0 ? since : t; }

  /* ================================================================ scenes ================================================================ */
  var SCENES = {};

  /* ---------------- drone: overhead sensor view (plots, works sites, plumes, places, risk regions) ---------------- */
  SCENES.drone = {
    init: function (s) {
      var r = s.r, GW = 1800, GH = 1100, g = document.createElement("canvas"); g.width = GW; g.height = GH; var c = g.getContext("2d");
      var v = s.v, night = v === "place";
      c.fillStyle = "#2a2a2a"; c.fillRect(0, 0, GW, GH);
      var targets = [];
      if (v === "place" || v === "risk") { // city grid
        var bs = 64;
        c.fillStyle = "#161616"; c.fillRect(0, 0, GW, GH);
        for (var by = 0; by < GH; by += bs) for (var bx = 0; bx < GW; bx += bs) {
          if (r() < .08) { c.fillStyle = "#1f2a1f"; c.fillRect(bx + 6, by + 6, bs - 12, bs - 12); continue; }
          for (var k = 0; k < 6; k++) { var w = 10 + r() * 22, h = 10 + r() * 22, x = bx + 6 + r() * (bs - 12 - w), y = by + 6 + r() * (bs - 12 - h), l = 70 + r() * 90;
            c.fillStyle = "rgb(" + (l * .35 | 0) + "," + (l * .35 | 0) + "," + (l * .35 | 0) + ")"; c.fillRect(x + 3, y + 3, w, h); c.fillStyle = "rgb(" + l + "," + l + "," + l + ")"; c.fillRect(x, y, w, h); }
        }
        c.strokeStyle = "#3a3a3a"; c.lineWidth = 10; c.beginPath(); c.moveTo(0, GH * .62); c.bezierCurveTo(GW * .3, GH * .5, GW * .6, GH * .8, GW, GH * .58); c.stroke();
        c.strokeStyle = "#0d0d0d"; c.lineWidth = 34; c.beginPath(); c.moveTo(GW * .1, 0); c.bezierCurveTo(GW * .25, GH * .4, GW * .05, GH * .7, GW * .2, GH); c.stroke();
        for (var q = 0; q < 6; q++) targets.push({ x: 300 + r() * 1200, y: 200 + r() * 700, w: 40 + r() * 50, h: 40 + r() * 50 });
      } else { // countryside: parcels, roads, buildings, trees
        var cols = 15, rows = 10, cw = GW / cols, ch = GH / rows;
        for (var j = 0; j < rows; j++) for (var i = 0; i < cols; i++) {
          var l2 = 40 + r() * 70, x0 = i * cw, y0 = j * ch, jx = function () { return (r() - .5) * cw * .28; };
          c.fillStyle = "rgb(" + (l2 | 0) + "," + (l2 | 0) + "," + (l2 | 0) + ")";
          c.beginPath(); c.moveTo(x0 + jx(), y0 + jx()); c.lineTo(x0 + cw + jx(), y0 + jx()); c.lineTo(x0 + cw + jx(), y0 + ch + jx()); c.lineTo(x0 + jx(), y0 + ch + jx()); c.closePath(); c.fill();
          c.strokeStyle = "rgba(0,0,0,.55)"; c.lineWidth = 3; c.stroke();
          if (r() < .55) { c.strokeStyle = "rgba(255,255,255," + (.04 + r() * .06) + ")"; c.lineWidth = 1; var ang = r() * Math.PI;
            for (var f = -cw; f < cw * 2; f += 7) { c.beginPath(); c.moveTo(x0 + f, y0); c.lineTo(x0 + f + Math.cos(ang) * ch * 1.4, y0 + Math.sin(ang) * ch * 1.4); c.stroke(); } }
          if (targets.length < 9 && r() < .09) targets.push({ x: x0 + cw * .15, y: y0 + ch * .15, w: cw * .7, h: ch * .7 });
        }
        for (var t2 = 0; t2 < 2600; t2++) { var tx = r() * GW, ty = r() * GH, tr = 2 + r() * 5; c.fillStyle = "rgba(10,10,10," + (.3 + r() * .4) + ")"; c.beginPath(); c.arc(tx, ty, tr, 0, TAU); c.fill(); }
        c.lineCap = "round";
        [[0, .35, .4, .2, .7, .55, 1, .4], [.25, 0, .35, .4, .2, .7, .38, 1], [0, .82, .4, .9, .7, .7, 1, .85]].forEach(function (p) {
          c.strokeStyle = "#151515"; c.lineWidth = 22; c.beginPath(); c.moveTo(p[0] * GW, p[1] * GH); c.bezierCurveTo(p[2] * GW, p[3] * GH, p[4] * GW, p[5] * GH, p[6] * GW, p[7] * GH); c.stroke();
          c.strokeStyle = "#8a8a8a"; c.lineWidth = 13; c.stroke(); c.strokeStyle = "#c9c9c9"; c.lineWidth = 1; c.setLineDash([10, 12]); c.stroke(); c.setLineDash([]);
        });
        c.lineCap = "butt";
        for (var b = 0; b < 90; b++) { var bx2 = r() * GW, by2 = r() * GH, bw = 12 + r() * 30, bh = 10 + r() * 24, lv = 150 + r() * 90;
          c.fillStyle = "rgba(0,0,0,.6)"; c.fillRect(bx2 + 5, by2 + 5, bw, bh); c.fillStyle = "rgb(" + lv + "," + lv + "," + lv + ")"; c.fillRect(bx2, by2, bw, bh);
          c.fillStyle = "rgba(0,0,0,.18)"; c.fillRect(bx2, by2 + bh / 2, bw, 1); }
        if (v === "site") { // a public works site: foundation, crane, spoil heaps
          var sx = 900, sy = 520; c.fillStyle = "#7a7a7a"; c.fillRect(sx - 120, sy - 80, 240, 160); c.fillStyle = "#b5b5b5";
          for (var gx = -100; gx <= 100; gx += 40) c.fillRect(sx + gx - 3, sy - 70, 6, 140);
          c.fillStyle = "#cfcfcf"; c.fillRect(sx - 104, sy - 66, 208, 10); c.fillRect(sx - 104, sy + 56, 208, 10);
          c.strokeStyle = "#e8e8e8"; c.lineWidth = 5; c.beginPath(); c.moveTo(sx + 140, sy - 110); c.lineTo(sx - 160, sy + 40); c.stroke();
          c.fillStyle = "rgba(0,0,0,.55)"; c.beginPath(); c.moveTo(sx + 160, sy - 90); c.lineTo(sx - 140, sy + 60); c.lineTo(sx - 135, sy + 70); c.lineTo(sx + 165, sy - 80); c.fill();
          [[sx - 230, sy + 60, 40], [sx - 260, sy - 40, 28], [sx + 200, sy + 80, 34]].forEach(function (h) { var gg = c.createRadialGradient(h[0], h[1], 0, h[0], h[1], h[2]); gg.addColorStop(0, "#d0d0d0"); gg.addColorStop(1, "rgba(120,120,120,0)"); c.fillStyle = gg; c.beginPath(); c.arc(h[0], h[1], h[2], 0, TAU); c.fill(); });
          s.state.focus = { x: sx, y: sy };
          targets = [{ x: sx - 124, y: sy - 84, w: 248, h: 168, label: "WORKS SITE 7741", sub: "3 PHOTOS AGREE", hot: true }, { x: sx + 110, y: sy - 130, w: 70, h: 60, label: "CRANE" }, { x: sx - 275, y: sy + 22, w: 80, h: 76, label: "SPOIL HEAP" }];
        }
        if (v === "plume") {
          var fx = 760, fy = 560; c.fillStyle = "#9a9a9a"; c.fillRect(fx - 90, fy - 50, 180, 100);
          [[fx - 140, fy - 10, 26], [fx - 140, fy + 50, 26], [fx + 140, fy + 10, 30]].forEach(function (k2) { c.fillStyle = "rgba(0,0,0,.55)"; c.beginPath(); c.arc(k2[0] + 5, k2[1] + 5, k2[2], 0, TAU); c.fill(); c.fillStyle = "#d8d8d8"; c.beginPath(); c.arc(k2[0], k2[1], k2[2], 0, TAU); c.fill(); c.strokeStyle = "#777"; c.lineWidth = 2; c.beginPath(); c.arc(k2[0], k2[1], k2[2] * .6, 0, TAU); c.stroke(); });
          s.state.src = { x: fx + 40, y: fy - 20 }; s.state.focus = { x: fx + 180, y: fy - 60 };
          targets = [{ x: fx - 172, y: fy - 80, w: 344, h: 170, label: "FACILITY", sub: "CLIMATE TARGET: NET ZERO 2030" }];
        }
        if (v === "plot") { targets.forEach(function (tg, i) { tg.label = "PLOT " + (1100 + i * 37); tg.sub = i === 2 ? "CHANGE ON 2 PASSES" : "NO CHANGE"; tg.hot = i === 2; }); s.state.change = targets[2]; }
      }
      if (v === "place") targets.forEach(function (tg, i) { tg.label = ["PERMIT 2291", "PROJECT EUR 1.2M", "FIRE 2023", "CAMERA (PUBLIC)", "NIGHT LIGHTS +18%", "PROMISE: PARK"][i]; tg.hot = i === 1; });
      if (v === "risk") targets.forEach(function (tg, i) { tg.label = "BUYER " + (12 + i * 7); tg.sub = "RISK " + (.31 + i * .09).toFixed(2); tg.hot = i === 3; });
      s.state.g = g; s.state.GW = GW; s.state.GH = GH; s.state.targets = targets; s.state.lock = null; s.state.night = night; s.state.pan = { x: 0, y: 0 };
      if (v === "plume") { s.state.puffs = []; for (var p = 0; p < 70; p++) s.state.puffs.push({ a: r(), o: r(), s: .6 + r() * .8 }); }
    },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H, v = s.v;
      if (s.m.down) { st.pan.x -= s.m.dx * 1.4; st.pan.y -= s.m.dy * 1.4; }
      var drift = reduce ? 0 : t;
      var base = st.focus || { x: st.GW / 2, y: st.GH / 2 }; var cx = base.x + Math.sin(drift / 9000) * (st.focus ? 60 : 160) + st.pan.x + (s.m.in && !s.m.down ? (s.m.x / W - .5) * 120 : 0);
      var cy = base.y + Math.cos(drift / 11000) * (st.focus ? 40 : 90) + st.pan.y + (s.m.in && !s.m.down ? (s.m.y / H - .5) * 80 : 0);
      cx = clamp(cx, st.GW * .3, st.GW * .7); cy = clamp(cy, st.GH * .3, st.GH * .7);
      var ang = reduce ? 0 : Math.sin(drift / 14000) * .1, z = (Math.max(W / (st.GW * .5), H / (st.GH * .5))) * (1 + (reduce ? 0 : .04 * Math.sin(drift / 7000)));
      if (st.night && st.nightMode) { /* toggled by click */ }
      function w2s(x, y) { var dx = x - cx, dy = y - cy, ca = Math.cos(ang), sa = Math.sin(ang); return { x: W / 2 + (dx * ca - dy * sa) * z, y: H / 2 + (dx * sa + dy * ca) * z }; }
      ctx.save(); ctx.translate(W / 2, H / 2); ctx.rotate(ang); ctx.scale(z, z); ctx.translate(-cx, -cy);
      ctx.drawImage(st.g, 0, 0);
      if (v === "plume") { // the plume drifts downwind from its source
        var sp = st.src; ctx.globalCompositeOperation = "lighter";
        for (var i = 0; i < st.puffs.length; i++) {
          var pf = st.puffs[i], age = ((drift / 5200 + pf.a) % 1), d = age * 520, wob = Math.sin(age * 9 + pf.o * 6) * (20 + age * 60);
          var px = sp.x + d * .92 + wob * .3, py = sp.y - d * .38 + wob, rr = (14 + age * 90) * pf.s, al = (1 - age) * .42;
          var gg = ctx.createRadialGradient(px, py, 0, px, py, rr); gg.addColorStop(0, "rgba(255,255,255," + al + ")"); gg.addColorStop(1, "rgba(255,255,255,0)"); ctx.fillStyle = gg; ctx.beginPath(); ctx.arc(px, py, rr, 0, TAU); ctx.fill();
        }
        ctx.globalCompositeOperation = "source-over";
      }
      if (v === "risk") { // heat grid over regions
        for (var gy = 0; gy < st.GH; gy += 110) for (var gx = 0; gx < st.GW; gx += 110) { var hv = .5 + .5 * Math.sin(gx * .004 + 1.3) * Math.cos(gy * .005 + .4); ctx.fillStyle = "rgba(235,153,116," + (Math.max(0, hv - .45) * .5).toFixed(3) + ")"; ctx.fillRect(gx + 2, gy + 2, 106, 106); }
      }
      if (v === "place" && st.lights) { ctx.fillStyle = "rgba(0,0,0,.65)"; ctx.fillRect(0, 0, st.GW, st.GH); var rr2 = rng(7); ctx.fillStyle = "rgba(255,226,170,.85)"; for (var k = 0; k < 1500; k++) ctx.fillRect(rr2() * st.GW, rr2() * st.GH, 2, 2); }
      ctx.restore();
      if (s.mode === "nv") { ctx.fillStyle = "rgba(0,0,0,.5)"; ctx.fillRect(0, 0, W, H); post(s, t, { tint: "rgb(70,255,150)", lift: "rgba(0,34,14,.5)", grain: .8 });
        ctx.globalCompositeOperation = "screen"; var bl = ctx.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, W * .6); bl.addColorStop(0, "rgba(40,120,70,.18)"); bl.addColorStop(1, "rgba(0,0,0,0)"); ctx.fillStyle = bl; ctx.fillRect(0, 0, W, H); ctx.globalCompositeOperation = "source-over"; }
      else if (s.mode === "thermal") { ctx.fillStyle = "rgba(0,0,0,.42)"; ctx.fillRect(0, 0, W, H); post(s, t, { grain: .55 }); }
      else post(s, t, { grain: .35, scan: false });

      // targets
      var col = s.c("fg", .9), hot = s.c("warn", .95), best = null, bd = 1e9;
      st.targets.forEach(function (tg, i) {
        var a = w2s(tg.x, tg.y), b = w2s(tg.x + tg.w, tg.y + tg.h), x = Math.min(a.x, b.x), y = Math.min(a.y, b.y), w = Math.abs(b.x - a.x), h = Math.abs(b.y - a.y);
        tg.sx = x; tg.sy = y; tg.sw = w; tg.sh = h;
        if (x > W || y > H || x + w < 0 || y + h < 0) return;
        var appear = smooth((t - 300 - i * 260) / 500); if (appear <= 0) return;
        var hov = s.m.in && s.m.x > x && s.m.x < x + w && s.m.y > y && s.m.y < y + h;
        var k2 = tg.hot ? hot : col, pad = (1 - appear) * 18;
        brackets(s, x - pad, y - pad, w + pad * 2, h + pad * 2, 9, tg.hot || hov ? k2 : s.c("fg", .55), tg.hot ? 1.6 : 1.1);
        var lx = clamp(x, 16, W - 200), ly = clamp(y - 11, 76, H - 40);
        if (tg.label && (tg.hot || hov || w > 60)) tag(s, lx, ly, decode(tg.label, appear * 1.2, t), tg.hot ? hot : s.c("fg", .85));
        if (tg.sub && (tg.hot || hov)) tag(s, lx, clamp(y + h + 11, 76, H - 40), tg.sub, tg.hot ? hot : s.c("fg", .8));
        var d = Math.hypot(s.m.x - (x + w / 2), s.m.y - (y + h / 2)); if (d < bd) { bd = d; best = tg; }
      });
      if (s.click) {
        if (v === "place") st.lights = !st.lights;
        st.lock = best && bd < 160 ? best : null; st.lockAt = t;
      }
      if (st.lock && st.lock.sw) { // lock-on animation
        var L = st.lock, p = ease((t - st.lockAt) / 450), cxl = L.sx + L.sw / 2, cyl = L.sy + L.sh / 2, rad = lerp(Math.max(L.sw, L.sh), Math.max(L.sw, L.sh) * .62, p);
        ctx.strokeStyle = s.c("hi", .9); ctx.lineWidth = 1.2; ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.arc(cxl, cyl, rad, 0, TAU); ctx.stroke(); ctx.setLineDash([]);
        ctx.beginPath(); ctx.moveTo(cxl - rad - 10, cyl); ctx.lineTo(cxl - rad + 6, cyl); ctx.moveTo(cxl + rad - 6, cyl); ctx.lineTo(cxl + rad + 10, cyl); ctx.stroke();
        tag(s, cxl + rad + 14, cyl, decode("LOCKED " + (L.label || "TARGET"), p * 1.3, t), s.c("hi", .95));
      }
      // reticle, compass, ladders
      var heading = ((ang * 180 / Math.PI) + 42 + 360) % 360, rc = s.c("hud", .8);
      ctx.strokeStyle = rc; ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(W / 2, H / 2, 22, 0, TAU); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(W / 2 - 46, H / 2); ctx.lineTo(W / 2 - 28, H / 2); ctx.moveTo(W / 2 + 28, H / 2); ctx.lineTo(W / 2 + 46, H / 2); ctx.moveTo(W / 2, H / 2 - 46); ctx.lineTo(W / 2, H / 2 - 28); ctx.moveTo(W / 2, H / 2 + 28); ctx.lineTo(W / 2, H / 2 + 46); ctx.stroke();
      ctx.fillStyle = rc; ctx.fillRect(W / 2 - 1, H / 2 - 1, 2, 2);
      var tapeW = Math.min(360, W * .5), tx0 = W / 2 - tapeW / 2;
      for (var dgr = -30; dgr <= 30; dgr += 5) { var hd = Math.round(heading / 5) * 5 + dgr, xx = W / 2 + (hd - heading) / 30 * tapeW / 2; if (xx < tx0 || xx > tx0 + tapeW) continue; var hh = ((hd % 360) + 360) % 360;
        ctx.beginPath(); ctx.moveTo(xx, 34); ctx.lineTo(xx, hh % 15 === 0 ? 44 : 40); ctx.stroke(); if (hh % 45 === 0) text(s, ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][hh / 45], xx, 54, { align: "center", color: rc, size: 9 }); }
      ctx.beginPath(); ctx.moveTo(W / 2, 30); ctx.lineTo(W / 2 - 4, 26); ctx.lineTo(W / 2 + 4, 26); ctx.closePath(); ctx.fill();
      text(s, ("00" + Math.round(heading)).slice(-3) + "°", W / 2, 66, { align: "center", color: s.c("hi", .9), size: 10 });
      var alt = 118 + Math.sin(drift / 3000) * 3;
      if (W > 520) { for (var a2 = -4; a2 <= 4; a2++) { var yy = H / 2 + a2 * 14 - ((alt % 1) * 14); ctx.beginPath(); ctx.moveTo(W - 44, yy); ctx.lineTo(W - (a2 % 2 ? 38 : 32), yy); ctx.stroke(); }
        text(s, "ALT " + alt.toFixed(0) + " M", W - 50, H / 2, { align: "right", color: rc, size: 9 }); text(s, "GSD 0.4 M/PX", 44, H / 2, { color: rc, size: 9 }); }
      var lat = 37.9 + cy / 90000, lon = 23.7 + cx / 90000;
      hud(s, t, { tl: { nv: "UAV-02  NIGHT VISION", thermal: "UAV-02  THERMAL  WHITE HOT", mono: v === "place" ? (st.lights ? "SAT  NIGHT LIGHTS" : "SAT  DAY") : "SAT  OVERHEAD" }[s.mode],
        bl: lat.toFixed(5) + " N   " + lon.toFixed(5) + " E", br: { plot: "SENTINEL-2 PASS 14 / 15", site: "PUBLIC WORKS · STREET VIEW", plume: "CH4 1,240 KG/H  EXAMPLE", place: "CLICK: DAY / NIGHT", risk: "NEXT 90 DAYS" }[v] || "" });
    }
  };

  /* ---------------- network: a 3D graph you can turn (companies, websites, media, wallets) ---------------- */
  var NET = {
    company: { hub: "EXAMPLE TRADING SA", nodes: ["BUSINESS REGISTER", "OFFICER (PUBLIC ROLE)", "PARENT COMPANY", "WEBSITE", "PUBLIC CONTRACTS", "OFFSHORE LEAKS", "SANCTIONS LIST"], flag: 6, flagText: "NAME MATCH: CHECK BEFORE TRUSTING" },
    infra: { hub: "example-news.eu", nodes: ["ANALYTICS ID", "AD ACCOUNT", "TLS CERTIFICATE", "NAME SERVER", "SHARED SERVER", "example-daily.eu", "example-wire.net"], flag: 5, flagText: "SAME OPERATOR: 4 SHARED IDS" },
    media: { hub: "EXAMPLE MEDIA SA", nodes: ["OUTLET: DAILY", "OUTLET: TV", "HOLDING CO.", "STATE ADVERTISING", "PUBLIC CONTRACTS", "OFFICIAL (PUBLIC ROLE)", "REGISTRY FILING"], flag: 3, flagText: "STATE ADS EUR 2.4M  EXAMPLE" },
    crypto: { hub: "bc1q…example", nodes: ["HOP 1", "HOP 2", "MIXER", "EXCHANGE", "SANCTIONED ADDRESS", "SCAM REPORT", "HOP 3"], flag: 4, flagText: "2 HOPS FROM A SANCTIONED ADDRESS", path: [0, 1, 4] },
    search: { hub: "YOUR SEARCH", nodes: ["ORGANISATIONS", "PUBLIC OFFICIALS", "PLACES", "WEBSITES", "SHIPS", "WALLETS", "DOCUMENTS"], flag: -1 }
  };
  SCENES.network = {
    init: function (s) {
      var cfg = NET[s.v] || NET.company, r = s.r, N = cfg.nodes.length, nodes = [{ x: 0, y: 0, z: 0, label: cfg.hub, hub: true, lvl: 0 }], edges = [];
      for (var i = 0; i < N; i++) { var yy = 1 - (i + .5) / N * 2, rad = Math.sqrt(1 - yy * yy), th = i * 2.399963; nodes.push({ x: Math.cos(th) * rad, y: yy * .7, z: Math.sin(th) * rad, label: cfg.nodes[i], lvl: 1, flag: i === cfg.flag }); edges.push([0, i + 1]); }
      for (var j = 0; j < 22; j++) { var par = 1 + (j % N), p = nodes[par], k = .35 + r() * .35; nodes.push({ x: p.x * (1 + k) + (r() - .5) * .5, y: p.y * (1 + k) + (r() - .5) * .5, z: p.z * (1 + k) + (r() - .5) * .5, lvl: 2 }); edges.push([par, nodes.length - 1]); }
      for (var e = 0; e < 5; e++) edges.push([1 + ((e * 3) % N), 1 + ((e * 3 + 2) % N)]);
      if (cfg.path) { s.state.path = [[0, cfg.path[0] + 1], [cfg.path[0] + 1, cfg.path[1] + 1], [cfg.path[1] + 1, cfg.path[2] + 1]]; s.state.path.forEach(function (pp) { edges.push(pp); }); }
      s.state.nodes = nodes; s.state.edges = edges; s.state.cfg = cfg; s.state.yaw = .4; s.state.pitch = .32; s.state.vy = 0; s.state.sel = null;
    },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H, cfg = st.cfg;
      dotGrid(s, 22, .35);
      if (s.m.down) { st.yaw += s.m.dx * .01; st.pitch = clamp(st.pitch + s.m.dy * .006, -.9, .9); st.vy = s.m.dx * .01; } else { st.yaw += (reduce ? 0 : .0025) + st.vy; st.vy *= .94; }
      if (FROZEN != null) st.yaw = .4 + FROZEN / 9000;
      var R = Math.min(W * .3, H * .36), cyw = Math.cos(st.yaw), syw = Math.sin(st.yaw), cp = Math.cos(st.pitch), sp = Math.sin(st.pitch), CX = W * .5, CY = H * .52;
      var P = st.nodes.map(function (n) { var x = n.x * cyw + n.z * syw, z = -n.x * syw + n.z * cyw, y = n.y * cp - z * sp; z = n.y * sp + z * cp; var f = 3.2 / (3.2 - z); return { x: CX + x * R * f, y: CY + y * R * f, z: z, f: f, n: n }; });
      var g = ctx.createRadialGradient(CX, CY, 0, CX, CY, R * 1.3); g.addColorStop(0, s.c("fg", .07)); g.addColorStop(1, s.c("fg", 0)); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
      var onPath = function (a, b) { return st.path && st.path.some(function (p) { return (p[0] === a && p[1] === b) || (p[0] === b && p[1] === a); }); };
      st.edges.forEach(function (e, i) {
        var a = P[e[0]], b = P[e[1]], dep = (a.z + b.z) / 2, hotE = onPath(e[0], e[1]) || (cfg.flag >= 0 && (e[1] === cfg.flag + 1 && e[0] === 0));
        ctx.strokeStyle = hotE ? s.c("bad", .85) : s.c("fg", .12 + .22 * (dep + 1) / 2); ctx.lineWidth = hotE ? 1.6 : 1;
        if (hotE) { ctx.setLineDash([5, 5]); ctx.lineDashOffset = -t / 40; }
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke(); ctx.setLineDash([]);
        if (e[0] === 0 || hotE) { var u = ((t / 1600 + i * .37) % 1); ctx.fillStyle = hotE ? s.c("bad", 1) : s.c("hi", .85); ctx.fillRect(lerp(a.x, b.x, u) - 1.5, lerp(a.y, b.y, u) - 1.5, 3, 3); }
      });
      var hover = null, hd = 20;
      P.forEach(function (p, i) { if (p.n.lvl < 2) { var d = Math.hypot(s.m.x - p.x, s.m.y - p.y); if (s.m.in && d < hd) { hd = d; hover = i; } } });
      if (s.click) st.sel = hover;
      P.slice().sort(function (a, b) { return a.z - b.z; }).forEach(function (p) {
        var n = p.n, i = P.indexOf(p), a = .35 + .65 * (p.z + 1) / 2, sz = (n.hub ? 7 : n.lvl === 1 ? 4.2 : 2.2) * p.f;
        if (n.hub) { ctx.strokeStyle = s.c("hi", .9); ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(p.x, p.y, 15 + 3 * Math.sin(t / 500), 0, TAU); ctx.stroke(); }
        ctx.fillStyle = n.flag ? s.c("bad", 1) : s.c(n.lvl === 2 ? "fg" : "hi", a); ctx.fillRect(p.x - sz / 2, p.y - sz / 2, sz, sz);
        if (n.flag) { ctx.strokeStyle = s.c("bad", .8); ctx.lineWidth = 1; ctx.strokeRect(p.x - 9, p.y - 9, 18, 18); }
      });
      var placed = [];
      P.map(function (p, i) { return i; }).filter(function (i) { return P[i].n.lvl <= 1; }).sort(function (a, b) { return (P[b].n.flag || b === hover || b === st.sel ? 1 : 0) - (P[a].n.flag || a === hover || a === st.sel ? 1 : 0) || P[b].z - P[a].z; }).forEach(function (i) {
        var p = P[i], n = p.n, key = n.hub || n.flag || i === hover || i === st.sel;
        if (!key && W < 700) return;
        var a = key ? 1 : .3 + .6 * (p.z + 1) / 2, dx = p.x - CX, dy = p.y - CY, dl = Math.hypot(dx, dy) || 1;
        var lx = n.hub ? p.x + 30 : p.x + dx / dl * 46, ly = n.hub ? p.y + 34 : p.y + dy / dl * 30 - 6;
        s.font(9.5, 500); var w = ctx.measureText(n.label).width + 40, left = lx < p.x, bx = left ? lx - w : lx;
        for (var tries = 0; tries < 8; tries++) { var hit = placed.some(function (q) { return bx < q.x + q.w && bx + w > q.x && Math.abs(ly - q.y) < 17; }); if (!hit) break; ly += dy >= 0 ? 17 : -17; }
        if (!key && placed.some(function (q) { return bx < q.x + q.w && bx + w > q.x && Math.abs(ly - q.y) < 17; })) return;
        ly = clamp(ly, 34, H - 60); placed.push({ x: bx, y: ly, w: w });
        leader(s, p.x, p.y, lx, ly, decode(n.label, (t - 200) / 900, t), n.flag ? s.c("bad", 1) : s.c(key ? "hi" : "fg", 1), a);
      });
      if (cfg.flagText && t > 1400) tag(s, 20, H - 46, decode(cfg.flagText, (t - 1400) / 700, t), s.c("bad", 1));
      hud(s, t, { tl: { company: "COMPANY GRAPH", infra: "SHARED OPERATOR SCAN", media: "OWNERSHIP GRAPH", crypto: "WALLET TRAIL", search: "PUBLIC RECORDS" }[s.v] || "GRAPH", rec: false, tr: "DRAG TO TURN · CLICK A NODE", bl: (st.nodes.length) + " NODES  " + st.edges.length + " LINKS", br: "EXAMPLE DATA" });
    }
  };

  /* ---------------- ridge: dense lines in perspective, one series flagged (watchdog statistics) ---------------- */
  var RIDGE = {
    fair: { title: "PRICE PER KM, COMPARABLE ROADS", flagRow: 22, label: "THIS CONTRACT: 2.4x THE FAIR MEDIAN", tip: function (c) { return ["CONTRACT " + (2024000 + c * 13), "EUR " + (1.1 + c / 60).toFixed(2) + "M / KM"]; }, shape: "spike" },
    mirror: { title: "EXPORTS REPORTED vs IMPORTS REPORTED", flagRow: 18, label: "GAP OPENS AFTER 2022", tip: function (c) { var y = 2018 + Math.floor(c / 22); return ["MONTH " + y + "-" + ("0" + (1 + c % 12)).slice(-2), "GAP " + (c > 90 ? (c - 90) * 1.7 : 2).toFixed(0) + "%"]; }, shape: "diverge" },
    elections: { title: "TURNOUT vs WINNER SHARE BY STATION", flagRow: 25, label: "CLUSTER AT 100% TURNOUT", tip: function (c) { return ["TURNOUT " + Math.round(30 + c / 160 * 70) + "%", "STATIONS " + (40 + (c * 7) % 90)]; }, shape: "edge" },
    profit: { title: "PROFIT vs STAFF BY COUNTRY", flagRow: 20, label: "62% OF PROFIT, 3% OF STAFF", tip: function (c) { return ["JURISDICTION " + (c % 40 + 1), "PROFIT / EMPLOYEE x" + (1 + (c % 9))]; }, shape: "spike" }
  };
  SCENES.ridge = {
    init: function (s) {
      var cfg = RIDGE[s.v] || RIDGE.fair, r = s.r, rows = 34, cols = 150, data = [];
      for (var j = 0; j < rows; j++) { var ph = [r() * 6, r() * 6, r() * 6], row = [];
        for (var i = 0; i < cols; i++) { var x = i / cols, h = .35 + .22 * Math.sin(x * 7 + ph[0]) + .14 * Math.sin(x * 17 + ph[1]) + .07 * Math.sin(x * 41 + ph[2]) + .05 * (r() - .5);
          if (j === cfg.flagRow) { if (cfg.shape === "spike") h += 1.1 * Math.exp(-Math.pow((x - .63) / .025, 2)); if (cfg.shape === "diverge") h += x > .6 ? (x - .6) * 2.2 : 0; if (cfg.shape === "edge") h += 1.2 * Math.exp(-Math.pow((x - .97) / .02, 2)); }
          if (cfg.shape === "edge" && j > 20 && j < 30) h += .4 * Math.exp(-Math.pow((x - .97) / .025, 2));
          row.push(clamp(h, 0, 1.8)); }
        data.push(row); }
      s.state.data = data; s.state.cfg = cfg; s.state.rows = rows; s.state.cols = cols;
    },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H, rows = st.rows, cols = st.cols, cfg = st.cfg;
      var tilt = s.m.in ? (s.m.y / H - .5) * .25 : 0, shift = reduce ? 0 : t / 4000;
      var hi = s.m.in ? clamp(Math.round((s.m.x - W * .08) / (W * .84) * (cols - 1)), 0, cols - 1) : Math.round((.63 + .2 * Math.sin(t / 3000)) * (cols - 1));
      var flagPt = null, hoverPt = null;
      for (var j = 0; j < rows; j++) {
        var d = j / (rows - 1), yb = H * (.22 + tilt * .2) + Math.pow(d, 1.15) * H * .66, wf = .62 + .38 * d, x0 = W / 2 - W * .42 * wf, x1 = W / 2 + W * .42 * wf, amp = (16 + 46 * d) * (H / 300);
        var row = st.data[j], flag = j === cfg.flagRow, reveal = clamp((t - j * 40) / 600, 0, 1);
        ctx.beginPath(); ctx.moveTo(x0, yb + 40);
        var pts = [];
        for (var i = 0; i < cols; i++) { var x = lerp(x0, x1, i / (cols - 1)), wv = .04 * Math.sin(i / 9 + shift + j * .4); var y = yb - (row[i] + wv) * amp * reveal; pts.push([x, y]); ctx.lineTo(x, y); }
        ctx.lineTo(x1, yb + 40); ctx.closePath(); ctx.fillStyle = s.pal.bg; ctx.fill();
        for (var h2 = 0; h2 < 3; h2++) {
          ctx.beginPath(); for (var k = 0; k < cols; k++) { if (k) ctx.lineTo(pts[k][0], pts[k][1] + h2 * 2.2); else ctx.moveTo(pts[k][0], pts[k][1] + h2 * 2.2); }
          ctx.strokeStyle = flag ? s.c("warn", h2 ? .35 : .95) : s.c("fg", (.1 + .5 * d) * (h2 ? .35 : 1)); ctx.lineWidth = flag && !h2 ? 1.6 : .8; ctx.stroke();
        }
        if (flag) { var mi = 0; for (var q = 0; q < cols; q++) if (row[q] > row[mi]) mi = q; flagPt = pts[mi]; }
        if (j === rows - 1 || flag) hoverPt = hoverPt || null;
        if (j === cfg.flagRow) st.flagPts = pts;
        if (j === rows - 1) st.frontPts = pts;
      }
      for (var gx = 0; gx <= 8; gx++) plus(s, W * .08 + gx * W * .105, H * .9, .35);
      // crosshair + tooltip on the flagged series
      var fp = st.flagPts && st.flagPts[hi];
      if (fp) {
        ctx.strokeStyle = s.c("hud", .45); ctx.lineWidth = 1; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(fp[0], 30); ctx.lineTo(fp[0], H - 30); ctx.stroke(); ctx.setLineDash([]);
        ctx.fillStyle = s.c("hi", 1); ctx.fillRect(fp[0] - 3, fp[1] - 3, 6, 6);
        var lines = cfg.tip(hi), bx = fp[0] + (fp[0] > W * .7 ? -190 : 14), by = Math.max(34, fp[1] - 50);
        ctx.fillStyle = "rgba(6,6,8,.9)"; ctx.fillRect(bx, by, 176, 40); ctx.strokeStyle = s.c("hud", .6); ctx.strokeRect(bx + .5, by + .5, 175, 39);
        text(s, lines[0], bx + 9, by + 13, { color: s.c("hud", .85), size: 9 }); text(s, lines[1], bx + 9, by + 28, { color: s.c("hi", 1), size: 10, weight: 600 });
      }
      if (flagPt && t > 900) leader(s, flagPt[0], flagPt[1], flagPt[0] + (flagPt[0] > W * .6 ? -60 : 60), flagPt[1] - 34, decode(cfg.label, (t - 900) / 800, t), s.c("warn", 1));
      hud(s, t, { tl: cfg.title, rec: false, tr: "MOVE TO READ VALUES", bl: "EACH LINE ONE SERIES  " + rows + " SERIES", br: "EXAMPLE DATA" });
    }
  };

  /* ---------------- docs: pages in perspective, scanned, with matches linked (copy-paste, courts, promises, double funding) ---------------- */
  var DOCS = {
    copy: { pages: ["PAID STUDY 2023", "EARLIER REPORT 2019", "WIKIPEDIA"], links: [[0, 3, 1, 4], [0, 9, 1, 12], [0, 14, 2, 6]], stat: "COPIED TEXT", final: 38 },
    courts: { pages: ["OFFICIAL GAZETTE  NO. 214", "COURT DECISION 4471/2024"], links: [[0, 6, 1, 3]], stat: "ORGANISATIONS MATCHED", final: 3, boxes: true },
    promise: { pages: ["PROGRAMME 2021: \"NEW SCHOOL BY 2024\"", "BUDGET LINES 2021-2025"], links: [[0, 5, 1, 8]], stat: "BUDGET SPENT", final: 41, bars: true },
    dip: { pages: ["DONOR A: PROJECT 7731", "DONOR B: PROJECT 0219"], links: [[0, 2, 1, 2], [0, 7, 1, 6], [0, 11, 1, 12]], stat: "SIMILARITY", final: 91 }
  };
  SCENES.docs = {
    init: function (s) {
      var cfg = DOCS[s.v] || DOCS.copy, r = s.r; s.state.cfg = cfg;
      s.state.lines = cfg.pages.map(function () { var L = []; for (var i = 0; i < 18; i++) L.push(.45 + r() * .5); return L; });
    },
    draw: function (s, t) {
      var st = s.state, cfg = st.cfg, ctx = s.ctx, W = s.W, H = s.H, n = cfg.pages.length;
      dotGrid(s, 24, .3);
      var since = s.clickAt > 0 ? t - s.clickAt : t, scan = clamp((since - 300) / 2600, 0, 1);
      var ph = H * .74, pw = Math.min(ph * .74, (W * .78) / n - 30), gap = Math.max(40, (W * .86 - pw * n) / Math.max(1, n - 1)), x0 = W / 2 - (pw * n + gap * (n - 1)) / 2, y0 = H * .15;
      var tilt = s.m.in ? (s.m.x / W - .5) * .5 : Math.sin(t / 4000) * .15;
      var anchors = [];
      for (var p = 0; p < n; p++) {
        var px = x0 + p * (pw + gap), skew = tilt * (p - (n - 1) / 2) * .25;
        ctx.save(); ctx.translate(px + pw / 2, y0 + ph / 2); ctx.transform(1, skew * .3, 0, 1, 0, 0); ctx.translate(-pw / 2, -ph / 2);
        ctx.fillStyle = "rgba(14,14,18,.96)"; ctx.fillRect(0, 0, pw, ph); ctx.strokeStyle = s.c("fg", .28); ctx.lineWidth = 1; ctx.strokeRect(.5, .5, pw - 1, ph - 1);
        text(s, cfg.pages[p].slice(0, Math.floor(pw / 6.4)), 10, 14, { size: 8.5, color: s.c("hud", .9) });
        ctx.fillStyle = s.c("fg", .1); ctx.fillRect(10, 24, pw - 20, 1);
        var L = st.lines[p], lh = (ph - 44) / L.length, anch = {};
        for (var i = 0; i < L.length; i++) {
          var ly = 34 + i * lh, lw = (pw - 20) * L[i], match = cfg.links.some(function (k) { return (k[0] === p && k[1] === i) || (k[2] === p && k[3] === i); });
          var scanned = p === 0 ? (i / L.length < scan) : scan > .98 || (i / L.length < scan);
          ctx.fillStyle = match && scanned ? s.c(s.v === "courts" ? "fg" : "warn", .9) : s.c("fg", .2); ctx.fillRect(10, ly, lw, Math.max(2, lh * .34));
          if (match && scanned && cfg.boxes) brackets(s, 7, ly - 4, lw + 6, lh * .34 + 8, 5, s.c("hi", .9), 1.2);
          if (match) anch[i] = { x: px + pw / 2 + (p === 0 ? pw / 2 : -pw / 2), y: y0 + ly + lh * .17 };
        }
        if (p === 0 && scan < 1) { var sy = 34 + scan * (ph - 44); var gg = ctx.createLinearGradient(0, sy - 18, 0, sy); gg.addColorStop(0, s.c("hi", 0)); gg.addColorStop(1, s.c("hi", .22)); ctx.fillStyle = gg; ctx.fillRect(0, sy - 18, pw, 18); ctx.fillStyle = s.c("hi", .9); ctx.fillRect(0, sy, pw, 1); }
        ctx.restore(); anchors.push(anch);
      }
      cfg.links.forEach(function (k, i) {
        var a = anchors[k[0]][k[1]], b = anchors[k[2]][k[3]]; if (!a || !b) return;
        var shown = clamp((scan - k[1] / 18) * 4, 0, 1); if (shown <= 0) return;
        if (k[2] > 1) { a = { x: a.x, y: a.y }; }
        var mx = (a.x + b.x) / 2, lift = -40 - i * 16;
        ctx.strokeStyle = s.c("warn", .75 * shown); ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.bezierCurveTo(mx, a.y + lift, mx, b.y + lift, b.x, b.y); ctx.stroke();
        var u = (t / 1400 + i * .3) % 1, bx = Math.pow(1 - u, 3) * a.x + 3 * Math.pow(1 - u, 2) * u * mx + 3 * (1 - u) * u * u * mx + u * u * u * b.x, by = Math.pow(1 - u, 3) * a.y + 3 * Math.pow(1 - u, 2) * u * (a.y + lift) + 3 * (1 - u) * u * u * (b.y + lift) + u * u * u * b.y;
        ctx.fillStyle = s.c("hi", shown); ctx.fillRect(bx - 1.5, by - 1.5, 3, 3);
      });
      if (cfg.bars && W > 700) { [["BUDGET SPENT", .41, "warn"], ["WORK ON SITE", .0, "bad"], ["DEADLINE PASSED", 1, "fg"]].forEach(function (b, i) {
        var bx2 = W / 2 - 110, by2 = H * .52 + i * 30, a = clamp((scan - .55) * 4, 0, 1); if (a <= 0) return; ctx.globalAlpha = a;
        text(s, b[0], bx2, by2 - 8, { size: 8.5, color: s.c("hud", .8) }); ctx.fillStyle = s.c("fg", .12); ctx.fillRect(bx2, by2, 220, 4); ctx.fillStyle = s.c(b[2], 1); ctx.fillRect(bx2, by2, 220 * b[1] * ease((scan - .55) * 3), 4);
        text(s, b[1] === 0 ? "NOT STARTED" : b[1] === 1 ? "2024" : Math.round(b[1] * 100) + "%", bx2 + 220, by2 - 8, { size: 8.5, align: "right", color: s.c(b[2], 1) }); ctx.globalAlpha = 1; }); }
      var val = Math.round(cfg.final * ease(scan)), unit = cfg.stat === "ORGANISATIONS MATCHED" ? "" : "%";
      text(s, cfg.stat, W - 20, H - 40, { align: "right", color: s.c("hud", .8), size: 9 });
      text(s, val + unit, W - 20, H - 60, { align: "right", color: s.c("warn", 1), size: 22, weight: 600, track: 0 });
      hud(s, t, { tl: { copy: "TEXT REUSE SCAN", courts: "GAZETTE + COURT WATCH", promise: "PROMISE vs MONEY", dip: "DOUBLE FUNDING CHECK" }[s.v], rec: false, tr: "CLICK TO SCAN AGAIN", bl: n + " DOCUMENTS", br: "EXAMPLE DOCUMENTS" });
    }
  };

  /* ---------------- link: a URL taken apart, checks fanning out, score dial ---------------- */
  var LINKS = [
    { url: "https://paypa1-account-verify.com/login?id=88213", score: 6, verdict: "DANGEROUS", col: "bad", marks: [[8, 32, "LOOKS LIKE paypal.com"], [8, 32, "REGISTERED 3 DAYS AGO"], [33, 49, "ASKS FOR A LOGIN"]], checks: ["DOMAIN AGE", "LOOKALIKE", "REDIRECTS", "PHISHING LISTS", "CERTIFICATE"] },
    { url: "https://www.wikipedia.org/wiki/Black_star", score: 96, verdict: "SAFE", col: "ok", marks: [[8, 25, "REGISTERED 2001"], [25, 41, "NO REDIRECTS, NO LIST HITS"]], checks: ["DOMAIN AGE", "LOOKALIKE", "REDIRECTS", "PHISHING LISTS", "CERTIFICATE"] },
    { url: "https://bit.ly/3xQ9vRt", score: 48, verdict: "BE CAREFUL", col: "warn", marks: [[8, 14, "SHORT LINK"], [14, 22, "OPENS 3 REDIRECTS"]], checks: ["DOMAIN AGE", "LOOKALIKE", "REDIRECTS", "PHISHING LISTS", "CERTIFICATE"] }
  ];
  SCENES.link = {
    init: function (s) { s.state.i = 0; },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H;
      if (s.click) st.i = (st.i + 1) % LINKS.length;
      var L = LINKS[st.i], since = s.clickAt > 0 ? t - s.clickAt : t, scan = clamp((since - 200) / 1500, 0, 1);
      dotGrid(s, 22, .28);
      var size = clamp(W / 46, 11, 19); s.font(size, 500);
      if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
      var cw = ctx.measureText("M").width, uw = cw * L.url.length, maxW = W - (W > 700 ? 300 : 60), sc = Math.min(1, maxW / uw), ux = W > 700 ? 40 : 30, uy = H * .42;
      ctx.save(); ctx.translate(ux, uy); ctx.scale(sc, sc);
      for (var i = 0; i < L.url.length; i++) {
        var mk = L.marks.filter(function (m) { return i >= m[0] && i < m[1]; })[0], done = i / L.url.length < scan;
        ctx.fillStyle = done && mk ? s.c(L.col, 1) : s.c("fg", done ? .85 : .3); ctx.textBaseline = "middle"; ctx.textAlign = "left"; ctx.fillText(L.url[i], i * cw, 0);
      }
      ctx.restore();
      var bx = ux + scan * uw * sc; if (scan < 1) { ctx.fillStyle = s.c("hi", .9); ctx.fillRect(bx, uy - size, 1.5, size * 2); var gg = ctx.createLinearGradient(bx - 60, 0, bx, 0); gg.addColorStop(0, s.c("hi", 0)); gg.addColorStop(1, s.c("hi", .15)); ctx.fillStyle = gg; ctx.fillRect(bx - 60, uy - size, 60, size * 2); }
      L.marks.forEach(function (m, k) {
        var a = clamp((scan * L.url.length - m[1]) / 4, 0, 1); if (a <= 0) return;
        var x0 = ux + m[0] * cw * sc, x1 = ux + m[1] * cw * sc, below = k % 2 === 0;
        brackets(s, x0 - 3, uy - size * .9, x1 - x0 + 6, size * 1.8, 6, s.c(L.col, a), 1.2);
        leader(s, (x0 + x1) / 2, below ? uy + size : uy - size, (x0 + x1) / 2 + 30, below ? uy + size + 30 + k * 14 : uy - size - 28, m[2], s.c(L.col, 1), a);
      });
      if (W > 700) { // dial and the checks fanning out from it (hub and arcs)
        var dx = W - 140, dy = H * .5, R = Math.min(56, H * .2), fill = ease(clamp((since - 1500) / 900, 0, 1)) * L.score / 100;
        ctx.strokeStyle = s.c("fg", .14); ctx.lineWidth = 6; ctx.beginPath(); ctx.arc(dx, dy, R, Math.PI * .75, Math.PI * 2.25); ctx.stroke();
        ctx.strokeStyle = s.c(L.col, 1); ctx.beginPath(); ctx.arc(dx, dy, R, Math.PI * .75, Math.PI * .75 + Math.PI * 1.5 * fill); ctx.stroke();
        text(s, String(Math.round(L.score * (fill / Math.max(.0001, L.score / 100)))), dx, dy - 4, { align: "center", size: 26, weight: 600, color: s.c("hi", 1), track: 0 });
        text(s, L.verdict, dx, dy + 20, { align: "center", size: 9, color: s.c(L.col, 1) });
        L.checks.forEach(function (c2, k) { var a2 = Math.PI * (.9 + k * .3), ex = dx + Math.cos(a2) * (R + 10), ey = dy + Math.sin(a2) * (R + 10), lx = dx - R - 70, ly = dy - 52 + k * 26, on = clamp((since - 1600 - k * 120) / 300, 0, 1);
          ctx.strokeStyle = s.c("fg", .25 * on); ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(ex, ey); ctx.quadraticCurveTo((ex + lx) / 2, ly, lx, ly); ctx.stroke();
          if (on > 0) tag(s, lx, ly, c2, s.c("fg", .8 * on), { align: "right", size: 8.5 }); });
      }
      hud(s, t, { tl: "LINK CHECK", rec: false, tr: "CLICK FOR ANOTHER EXAMPLE", bl: "OPENED SAFELY ON OUR SERVER, NO SCRIPTS RUN", br: "EXAMPLE " + (st.i + 1) + " / " + LINKS.length });
    }
  };

  /* ---------------- message: a phone, a suspicious text, its parts boxed ---------------- */
  var MSGS = [
    { text: ["Your parcel is on hold.", "Pay EUR 1.99 to release it:", "dhl-parcel-help.top/pay", "or call +44 7700 900123", "IBAN GB33 BUKB 2020 1555 5555 55"], hits: [[2, "LINK: 4 DAYS OLD, COPIES A COURIER BRAND"], [3, "NUMBER: REPORTED IN SCAM WAVE"], [4, "ACCOUNT: NOT THE COURIER'S"]], verdict: "LIKELY SCAM", col: "bad" },
    { text: ["Hi, your appointment is", "confirmed for Tue 10:30.", "Reply STOP to opt out."], hits: [], verdict: "NO OBVIOUS SIGNS", col: "ok" }
  ];
  SCENES.message = {
    init: function (s) { s.state.i = 0; },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H; if (s.click) st.i = (st.i + 1) % MSGS.length;
      var M = MSGS[st.i], since = s.clickAt > 0 ? t - s.clickAt : t; dotGrid(s, 22, .28);
      var ph = H * .86, pw = ph * .5, px = W > 700 ? W * .2 : W / 2 - pw / 2, py = H * .07;
      ctx.strokeStyle = s.c("fg", .5); ctx.lineWidth = 1.5; ctx.beginPath(); if (ctx.roundRect) ctx.roundRect(px, py, pw, ph, 22); else ctx.rect(px, py, pw, ph); ctx.stroke();
      ctx.fillStyle = "rgba(12,12,16,.95)"; ctx.fill(); ctx.fillStyle = s.c("fg", .3); ctx.fillRect(px + pw / 2 - 18, py + 10, 36, 4);
      text(s, "UNKNOWN SENDER", px + pw / 2, py + 30, { align: "center", size: 8.5, color: s.c("hud", .75) });
      var bx = px + 12, by = py + 48, lh = 15, bw = pw - 24, bh = M.text.length * lh + 14, appear = ease((since - 150) / 500);
      ctx.globalAlpha = appear; ctx.fillStyle = "rgba(40,40,46,.95)"; if (ctx.roundRect) { ctx.beginPath(); ctx.roundRect(bx, by, bw, bh, 10); ctx.fill(); } else ctx.fillRect(bx, by, bw, bh);
      var scan = clamp((since - 600) / 1600, 0, 1), sizeF = clamp(pw / 23, 8, 11);
      M.text.forEach(function (ln, i) { text(s, ln, bx + 9, by + 14 + i * lh, { size: sizeF, color: s.c("hi", .92), fam: SANS, track: 0 }); });
      ctx.globalAlpha = 1;
      M.hits.forEach(function (h, k) {
        var a = clamp((scan * M.text.length - h[0]) * 1.5, 0, 1); if (a <= 0) return;
        s.font(sizeF, 400, SANS); var lw = ctx.measureText(M.text[h[0]]).width, y = by + 14 + h[0] * lh;
        brackets(s, bx + 6, y - 8, lw + 8, 16, 4, s.c(M.col, a), 1.2);
        if (W > 700) leader(s, bx + lw + 15, y, px + pw + 50, py + 40 + k * 46, h[1], s.c(M.col, 1), a);
      });
      var vA = clamp((since - 2400) / 400, 0, 1);
      if (vA > 0) { if (W > 700) tag(s, px + pw + 50, py + 40 + Math.max(1, M.hits.length) * 46 + 12, decode(M.verdict, vA * 1.4, t), s.c(M.col, 1), { size: 11 }); else tag(s, px + pw / 2 - 50, py + ph - 26, M.verdict, s.c(M.col, 1)); }
      if (scan > 0 && scan < 1) { var sy = by + scan * bh; ctx.fillStyle = s.c("hi", .7); ctx.fillRect(bx, sy, bw, 1); }
      hud(s, t, { tl: "SCAM RADAR", rec: false, tr: "CLICK FOR ANOTHER MESSAGE", bl: "NUMBERS AND ACCOUNT ARE FICTIONAL EXAMPLES", br: "WE DON'T KEEP WHAT YOU PASTE" });
    }
  };

  /* ---------------- radar: who can see your location; click to switch it all off ---------------- */
  SCENES.radar = {
    init: function (s) { s.state.items = [[.3, "LOCATION SHARED WITH 2 PEOPLE"], [1.35, "APP WITH ALWAYS-ON LOCATION"], [2.3, "OLD TABLET STILL LOGGED IN"], [3.4, "UNKNOWN TRACKER NEARBY"], [4.5, "PHOTOS KEEP THEIR PLACE"], [5.5, "BROWSER HAS LOCATION ACCESS"]]; s.state.off = false; s.state.offAt = 0; },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H, cx = W * (W > 700 ? .38 : .5), cy = H * .52, R = Math.min(H * .4, W * .3);
      if (s.click) { st.off = !st.off; st.offAt = t; }
      for (var k = 1; k <= 4; k++) { ctx.strokeStyle = s.c("fg", .1 + k * .03); ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(cx, cy, R * k / 4, 0, TAU); ctx.stroke(); }
      ctx.beginPath(); ctx.moveTo(cx - R, cy); ctx.lineTo(cx + R, cy); ctx.moveTo(cx, cy - R); ctx.lineTo(cx, cy + R); ctx.stroke();
      var sw = reduce ? 1.2 : (t / 2200 * TAU) % TAU;
      var g = ctx.createConicGradient ? ctx.createConicGradient(sw - 1.2, cx, cy) : null;
      if (g) { g.addColorStop(0, s.c("fg", 0)); g.addColorStop(.19, s.c("fg", .16)); g.addColorStop(.191, s.c("fg", 0)); g.addColorStop(1, s.c("fg", 0)); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, R, 0, TAU); ctx.fill(); }
      ctx.strokeStyle = s.c("hi", .7); ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + Math.cos(sw) * R, cy + Math.sin(sw) * R); ctx.stroke();
      ctx.strokeStyle = s.c("hi", .9); ctx.lineWidth = 1.4; if (ctx.roundRect) { ctx.beginPath(); ctx.roundRect(cx - 9, cy - 16, 18, 32, 4); ctx.stroke(); } else ctx.strokeRect(cx - 9, cy - 16, 18, 32);
      var exposed = 0;
      st.items.forEach(function (it, i) {
        var a = it[0], rr = R * (.45 + (i % 3) * .2), x = cx + Math.cos(a) * rr, y = cy + Math.sin(a) * rr;
        var since = ((sw - a) % TAU + TAU) % TAU, glow = Math.max(0, 1 - since / 2.2), gone = st.off ? clamp((t - st.offAt - i * 220) / 400, 0, 1) : 0, alive = 1 - gone;
        if (alive <= .01) return; exposed++;
        ctx.fillStyle = s.c("warn", (.35 + .65 * glow) * alive); ctx.beginPath(); ctx.arc(x, y, 3.5, 0, TAU); ctx.fill();
        ctx.strokeStyle = s.c("warn", glow * .6 * alive); ctx.beginPath(); ctx.arc(x, y, 6 + (1 - glow) * 10, 0, TAU); ctx.stroke();
        if (W > 700) leader(s, x, y, W * .64, H * .16 + i * (H * .12), it[1], s.c("warn", 1), (.5 + .5 * glow) * alive);
      });
      tag(s, 20, H - 46, st.off ? (exposed ? "SWITCHING OFF…" : "0 EXPOSED. DONE IN 10 MINUTES") : exposed + " THINGS CAN SEE YOU", s.c(st.off && !exposed ? "ok" : "warn", 1), { size: 10 });
      hud(s, t, { tl: "PRIVACY CHECK", rec: false, tr: st.off ? "CLICK TO RESET" : "CLICK TO SWITCH THEM OFF", bl: "", br: "ILLUSTRATION" });
    }
  };

  /* ---------------- money: every US state searched, matches light up ---------------- */
  var TILES = "AK0.0 ME11.0 VT10.1 NH11.1 WA1.2 ID2.2 MT3.2 ND4.2 MN5.2 IL6.2 WI7.2 MI8.2 NY9.2 RI10.2 MA11.2 OR1.3 NV2.3 WY3.3 SD4.3 IA5.3 IN6.3 OH7.3 PA8.3 NJ9.3 CT10.3 CA1.4 UT2.4 CO3.4 NE4.4 MO5.4 KY6.4 WV7.4 VA8.4 MD9.4 DE10.4 AZ2.5 NM3.5 KS4.5 AR5.5 TN6.5 NC7.5 SC8.5 DC9.5 OK4.6 LA5.6 MS6.6 AL7.6 GA8.6 HI0.7 TX4.7 FL9.7".split(" ").map(function (x) { var m = x.match(/([A-Z]+)(\d+)\.(\d+)/); return { c: m[1], x: +m[2], y: +m[3] }; });
  SCENES.money = {
    draw: function (s, t) {
      var ctx = s.ctx, W = s.W, H = s.H, since = s.clickAt > 0 ? t - s.clickAt : t, cell = Math.min((W * (W > 700 ? .58 : .9)) / 12, (H - 70) / 8), ox = W > 700 ? 40 : (W - cell * 12) / 2, oy = 36 + (H - 70 - cell * 8) / 2;
      var order = TILES.map(function (tl, i) { return i; }), found = { CA: 1, NY: 1, TX: 1, IL: 1, FL: 1 }, hits = 0;
      var hover = null;
      TILES.forEach(function (tl, i) {
        var x = ox + tl.x * cell, y = oy + tl.y * cell, k = clamp((since - 200 - i * 45) / 300, 0, 1), f = found[tl.c] && k >= 1;
        if (f) hits++;
        var hov = s.m.in && s.m.x > x && s.m.x < x + cell - 3 && s.m.y > y && s.m.y < y + cell - 3; if (hov) hover = tl;
        ctx.fillStyle = f ? s.c("ok", .18) : s.c("fg", .04 + .06 * k); ctx.fillRect(x, y, cell - 3, cell - 3);
        ctx.strokeStyle = f ? s.c("ok", .9) : s.c("fg", hov ? .8 : .12 + .2 * k); ctx.lineWidth = 1; ctx.strokeRect(x + .5, y + .5, cell - 4, cell - 4);
        if (k > 0 && k < 1) { ctx.fillStyle = s.c("hi", (1 - k) * .5); ctx.fillRect(x, y, cell - 3, cell - 3); }
        text(s, tl.c, x + (cell - 3) / 2, y + (cell - 3) / 2 - (f ? 4 : 0), { align: "center", size: Math.max(7.5, cell * .22), color: f ? s.c("ok", 1) : s.c("fg", .35 + .4 * k), track: 0 });
        if (f) text(s, "$", x + (cell - 3) / 2, y + (cell - 3) / 2 + cell * .22, { align: "center", size: 9, color: s.c("ok", 1), track: 0 });
      });
      if (W > 700) {
        var rx = ox + cell * 12 + 50;
        text(s, "OFFICIAL STATE SITES SEARCHED", rx, H * .3, { size: 9, color: s.c("hud", .8) });
        text(s, String(Math.min(51, Math.max(0, Math.floor((since - 200) / 45)))) + " / 51", rx, H * .3 + 24, { size: 22, weight: 600, color: s.c("hi", 1), track: 0 });
        text(s, "POSSIBLE MATCHES TO CLAIM", rx, H * .3 + 58, { size: 9, color: s.c("hud", .8) });
        text(s, String(hits), rx, H * .3 + 82, { size: 22, weight: 600, color: s.c("ok", 1), track: 0 });
        text(s, "CLAIMING IS FREE. NEVER PAY A FINDER.", rx, H * .3 + 112, { size: 9, color: s.c("warn", 1) });
      }
      if (hover) tag(s, clamp(s.m.x + 12, 0, W - 160), s.m.y - 14, hover.c + ": OFFICIAL UNCLAIMED PROPERTY SITE", s.c("hi", .95));
      hud(s, t, { tl: "MONEY FINDER", rec: false, tr: "CLICK TO SEARCH AGAIN", bl: "YOUR NAME STAYS IN YOUR BROWSER", br: "ILLUSTRATION" });
    }
  };

  /* ---------------- rental: a listing card checked piece by piece ---------------- */
  SCENES.rental = {
    draw: function (s, t) {
      var ctx = s.ctx, W = s.W, H = s.H, since = s.clickAt > 0 ? t - s.clickAt : t; dotGrid(s, 22, .28);
      var cw = Math.min(W * .34, 300), chh = H * .8, cx = W > 700 ? W * .08 : W / 2 - cw / 2, cy = H * .1;
      ctx.fillStyle = "rgba(14,14,18,.96)"; ctx.fillRect(cx, cy, cw, chh); ctx.strokeStyle = s.c("fg", .3); ctx.strokeRect(cx + .5, cy + .5, cw - 1, chh - 1);
      var ih = chh * .52; ctx.save(); ctx.beginPath(); ctx.rect(cx + 8, cy + 8, cw - 16, ih); ctx.clip();
      var sky = ctx.createLinearGradient(0, cy, 0, cy + ih); sky.addColorStop(0, "#2a2f38"); sky.addColorStop(1, "#14161a"); ctx.fillStyle = sky; ctx.fillRect(cx + 8, cy + 8, cw - 16, ih);
      ctx.fillStyle = "#3a4048"; ctx.fillRect(cx + 8, cy + 8 + ih * .7, cw - 16, ih * .3);
      var hx = cx + cw * .25, hy = cy + 8 + ih * .38, hw = cw * .5, hh = ih * .34; ctx.fillStyle = "#d9d9d9"; ctx.fillRect(hx, hy, hw, hh);
      ctx.fillStyle = "#9a9a9a"; ctx.beginPath(); ctx.moveTo(hx - 8, hy); ctx.lineTo(hx + hw / 2, hy - hh * .55); ctx.lineTo(hx + hw + 8, hy); ctx.fill();
      ctx.fillStyle = "#4b5868"; for (var w2 = 0; w2 < 3; w2++) ctx.fillRect(hx + 10 + w2 * hw / 3.2, hy + hh * .25, hw / 6, hh * .3);
      ctx.fillStyle = "#6f8fb0"; ctx.fillRect(hx - cw * .12, cy + 8 + ih * .8, cw * .38, ih * .1);
      ctx.restore();
      text(s, "Sea-view villa, 4 guests", cx + 10, cy + ih + 26, { size: 11, fam: SANS, color: s.c("hi", .95), track: 0 });
      text(s, "EUR 89 / night", cx + 10, cy + ih + 46, { size: 10, color: s.c("fg", .85) });
      text(s, "Reg. no. 00001234567", cx + 10, cy + ih + 64, { size: 9, color: s.c("fg", .6) });
      text(s, "Pay by bank transfer, ask by email", cx + 10, cy + ih + 82, { size: 9, color: s.c("fg", .6) });
      var checks = [[cy + 8 + ih / 2, "SAME PHOTO ON ANOTHER LISTING", "bad"], [cy + ih + 46, "61% BELOW THE AREA MEDIAN", "warn"], [cy + ih + 64, "NUMBER NOT IN THE REGISTER", "bad"], [cy + ih + 82, "PAYMENT OUTSIDE THE PLATFORM", "bad"]];
      checks.forEach(function (c, i) { var a = clamp((since - 600 - i * 500) / 400, 0, 1); if (a <= 0) return;
        var y = c[0]; brackets(s, cx + 4, y - (i ? 9 : ih / 2 - 4), cw - 8, i ? 18 : ih - 8, 6, s.c(c[2], a), 1.2);
        if (W > 700) leader(s, cx + cw, y, cx + cw + 60, H * .18 + i * H * .19, c[1], s.c(c[2], 1), a); });
      if (W > 700 && since > 900) { // the other listing the photo also appears on
        var ox = W * .8, oy = H * .18, a2 = clamp((since - 900) / 400, 0, 1); ctx.globalAlpha = a2;
        ctx.fillStyle = "rgba(14,14,18,.96)"; ctx.fillRect(ox, oy, 90, 70); ctx.strokeStyle = s.c("bad", .8); ctx.strokeRect(ox + .5, oy + .5, 89, 69);
        ctx.fillStyle = "#d9d9d9"; ctx.fillRect(ox + 25, oy + 22, 40, 22); ctx.fillStyle = "#9a9a9a"; ctx.beginPath(); ctx.moveTo(ox + 21, oy + 22); ctx.lineTo(ox + 45, oy + 10); ctx.lineTo(ox + 69, oy + 22); ctx.fill();
        text(s, "OTHER CITY, 2022", ox + 45, oy + 60, { align: "center", size: 7.5, color: s.c("fg", .8) }); ctx.globalAlpha = 1; }
      hud(s, t, { tl: "RENTAL CHECK", rec: false, tr: "CLICK TO CHECK AGAIN", bl: "EXAMPLE LISTING", br: "A WARNING IS A REASON TO BE CAREFUL" });
    }
  };

  /* ---------------- globe: orbits, flights and alerts on a wire globe ---------------- */
  SCENES.globe = {
    init: function (s) {
      var r = s.r; s.state.yaw = .6; s.state.vy = 0; s.state.pitch = .35;
      s.state.pins = [[38, 23, "QUAKE M4.8", "warn"], [52, 5, "RAIL STRIKE", "med"], [35, -118, "FIRE", "bad"], [-6, 107, "FLOOD WARNING", "info"], [28, 84, "QUAKE M5.1", "warn"]];
      s.state.sats = [{ inc: .9, raan: .2, ph: 0, sp: 1 }, { inc: 1.4, raan: 1.4, ph: 2, sp: .8 }, { inc: .5, raan: 2.6, ph: 4, sp: 1.2 }];
      s.state.planes = []; for (var i = 0; i < 14; i++) s.state.planes.push({ lat0: (r() - .5) * 120, lon0: (r() - .5) * 360, h: r() * TAU, sp: .5 + r() });
    },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H, R = Math.min(H * .4, W * .28), CX = W * .5, CY = H * .55;
      if (s.m.down) { st.yaw += s.m.dx * .01; st.pitch = clamp(st.pitch + s.m.dy * .006, -1, 1); st.vy = s.m.dx * .01; } else { st.yaw += (reduce ? 0 : .0016) + st.vy; st.vy *= .94; }
      if (FROZEN != null) st.yaw = .6 + FROZEN / 12000;
      var cy = Math.cos(st.yaw), sy = Math.sin(st.yaw), cp = Math.cos(st.pitch), sp = Math.sin(st.pitch);
      function proj(lat, lon, alt) { var la = lat * Math.PI / 180, lo = lon * Math.PI / 180, rr = R * (alt || 1), x = Math.cos(la) * Math.sin(lo), y = -Math.sin(la), z = Math.cos(la) * Math.cos(lo);
        var x1 = x * cy + z * sy, z1 = -x * sy + z * cy, y1 = y * cp - z1 * sp; z1 = y * sp + z1 * cp; return { x: CX + x1 * rr, y: CY + y1 * rr, z: z1 }; }
      var g = ctx.createRadialGradient(CX - R * .3, CY - R * .3, R * .1, CX, CY, R * 1.1); g.addColorStop(0, s.c("fg", .08)); g.addColorStop(1, s.c("fg", .01)); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(CX, CY, R, 0, TAU); ctx.fill();
      ctx.strokeStyle = s.c("fg", .35); ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(CX, CY, R, 0, TAU); ctx.stroke();
      function line(pts, a) { ctx.beginPath(); var on = false; pts.forEach(function (p) { if (p.z < 0) { on = false; return; } if (on) ctx.lineTo(p.x, p.y); else { ctx.moveTo(p.x, p.y); on = true; } }); ctx.strokeStyle = s.c("fg", a); ctx.stroke(); }
      for (var la = -60; la <= 60; la += 30) { var pts = []; for (var lo = -180; lo <= 180; lo += 6) pts.push(proj(la, lo)); line(pts, .16); }
      for (var lo2 = -180; lo2 < 180; lo2 += 30) { var pts2 = []; for (var la2 = -90; la2 <= 90; la2 += 6) pts2.push(proj(la2, lo2)); line(pts2, .12); }
      st.sats.forEach(function (o, k) { // inclined orbits
        var pts3 = [], cur; for (var a = 0; a <= 360; a += 5) { var lat = Math.asin(Math.sin(o.inc) * Math.sin(a * Math.PI / 180)) * 180 / Math.PI, lon = (Math.atan2(Math.cos(o.inc) * Math.sin(a * Math.PI / 180), Math.cos(a * Math.PI / 180)) + o.raan) * 180 / Math.PI; pts3.push(proj(lat, lon, 1.22)); }
        ctx.setLineDash([3, 4]); line(pts3, .3); ctx.setLineDash([]);
        var aa = ((t / 1000 * o.sp * 12 + o.ph * 57) % 360) * Math.PI / 180, lat2 = Math.asin(Math.sin(o.inc) * Math.sin(aa)) * 180 / Math.PI, lon3 = (Math.atan2(Math.cos(o.inc) * Math.sin(aa), Math.cos(aa)) + o.raan) * 180 / Math.PI; cur = proj(lat2, lon3, 1.22);
        if (cur.z > -.1) { ctx.fillStyle = s.c("hi", 1); ctx.fillRect(cur.x - 2.5, cur.y - 2.5, 5, 5); if (k === 0 && W > 600) leader(s, cur.x, cur.y, cur.x + 40, cur.y - 26, "SAT PASS IN 06:12", s.c("hi", 1), 1); }
      });
      st.planes.forEach(function (pl) { var pos = function (dd) { return proj(clamp(pl.lat0 + Math.sin(pl.h) * dd * .3, -70, 70), pl.lon0 + Math.cos(pl.h) * dd, 1.03); }, d = (t / 1000 * pl.sp * 2) % 360, p = pos(d), q = pos(d - 6); if (p.z < 0) return;
        var tg = ctx.createLinearGradient(q.x, q.y, p.x, p.y); tg.addColorStop(0, s.c("fg", 0)); tg.addColorStop(1, s.c("fg", .7)); ctx.strokeStyle = tg; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(q.x, q.y); ctx.lineTo(p.x, p.y); ctx.stroke(); ctx.fillStyle = s.c("hi", .95); ctx.fillRect(p.x - 1.2, p.y - 1.2, 2.4, 2.4); });
      st.pins.forEach(function (pn, i) { var p = proj(pn[0], pn[1], 1); if (p.z < .05) return; var pulse = (t / 1400 + i * .2) % 1;
        ctx.strokeStyle = s.c(pn[3], (1 - pulse) * .9); ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(p.x, p.y, 3 + pulse * 16, 0, TAU); ctx.stroke(); ctx.fillStyle = s.c(pn[3], 1); ctx.fillRect(p.x - 2, p.y - 2, 4, 4);
        if (W > 600 && p.z > .3) tag(s, p.x + 10, p.y - 10, pn[2], s.c(pn[3], 1), { size: 8.5 }); });
      hud(s, t, { tl: "WATCH  LIVE FEEDS", bl: "OFFICIAL ALERT FEEDS · PUBLIC AIRCRAFT POSITIONS · SATELLITE ORBITS", br: "DRAG TO TURN" });
    }
  };

  /* ---------------- geo: was the photo taken there, then? sun and shadow move with the pointer ---------------- */
  SCENES.geo = {
    init: function (s) { var r = s.r, ridge = []; for (var i = 0; i <= 60; i++) ridge.push(.42 + .1 * Math.sin(i / 6) + .05 * Math.sin(i / 2.3) + .03 * r()); s.state.ridge = ridge; s.state.hour = 14; },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H, fw = W > 700 ? W * .62 : W - 32, fx = 16 + (W > 700 ? 8 : 0), fy = 34, fh = H - 68;
      var hour = s.m.in ? 6 + clamp((s.m.x - fx) / fw, 0, 1) * 14 : 14 + 3 * Math.sin(t / 3000);
      var sky = ctx.createLinearGradient(0, fy, 0, fy + fh); sky.addColorStop(0, "#1c1f26"); sky.addColorStop(1, "#30343c"); ctx.fillStyle = sky; ctx.fillRect(fx, fy, fw, fh);
      ctx.save(); ctx.beginPath(); ctx.rect(fx, fy, fw, fh); ctx.clip();
      var arcCx = fx + fw / 2, arcCy = fy + fh * .8, arcR = fw * .42; ctx.strokeStyle = s.c("med", .5); ctx.setLineDash([3, 4]); ctx.beginPath(); ctx.ellipse(arcCx, arcCy, arcR, arcR * .55 > fh * .7 ? fh * .7 : arcR * .55, 0, Math.PI, TAU); ctx.stroke(); ctx.setLineDash([]);
      var ry = Math.min(arcR * .55, fh * .7);
      for (var h = 6; h <= 20; h += 2) { var a = Math.PI + (h - 6) / 14 * Math.PI, x = arcCx + Math.cos(a) * arcR, y = arcCy + Math.sin(a) * ry; text(s, h + ":00", x, y - 10, { align: "center", size: 8, color: s.c("hud", .55), track: 0 }); }
      var sa = Math.PI + (hour - 6) / 14 * Math.PI, sx = arcCx + Math.cos(sa) * arcR, syy = arcCy + Math.sin(sa) * ry;
      var sg = ctx.createRadialGradient(sx, syy, 0, sx, syy, 28); sg.addColorStop(0, "rgba(255,240,200,.95)"); sg.addColorStop(1, "rgba(255,240,200,0)"); ctx.fillStyle = sg; ctx.beginPath(); ctx.arc(sx, syy, 28, 0, TAU); ctx.fill();
      ctx.fillStyle = "#0f1115"; ctx.beginPath(); ctx.moveTo(fx, fy + fh); st.ridge.forEach(function (v, i) { ctx.lineTo(fx + i / 60 * fw, fy + fh * v + fh * .18); }); ctx.lineTo(fx + fw, fy + fh); ctx.fill();
      ctx.strokeStyle = s.c("info", .8); ctx.lineWidth = 1; ctx.setLineDash([5, 4]); ctx.beginPath(); st.ridge.forEach(function (v, i) { var y = fy + fh * (v + .004 * Math.sin(i)) + fh * .18 - 2; if (i) ctx.lineTo(fx + i / 60 * fw, y); else ctx.moveTo(fx, y); }); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = "#3a3d44"; ctx.fillRect(fx, fy + fh * .86, fw, fh * .14);
      var pole = { x: fx + fw * .52, y: fy + fh * .9 }, ph = fh * .34; ctx.fillStyle = "#d6d6d6"; ctx.fillRect(pole.x - 2, pole.y - ph, 4, ph);
      var elev = Math.max(.08, Math.sin((hour - 6) / 14 * Math.PI)), slen = Math.min(fw * .45, ph / Math.tan(elev * 1.2) * .35), dir = hour < 13 ? 1 : -1;
      ctx.fillStyle = "rgba(0,0,0,.55)"; ctx.beginPath(); ctx.moveTo(pole.x - 2, pole.y); ctx.lineTo(pole.x + dir * slen, pole.y + 6); ctx.lineTo(pole.x + dir * slen, pole.y + 9); ctx.lineTo(pole.x + 2, pole.y + 3); ctx.fill();
      ctx.strokeStyle = s.c("med", .9); ctx.beginPath(); ctx.moveTo(pole.x, pole.y - ph); ctx.lineTo(pole.x + dir * slen, pole.y + 7); ctx.stroke();
      ctx.restore(); brackets(s, fx, fy, fw, fh, 14, s.c("fg", .6), 1.2);
      var claimed = 14, err = Math.abs(hour - claimed), match = err < .6;
      if (W > 700) { var rx = fx + fw + 28;
        text(s, "CLAIMED TIME", rx, fy + 20, { size: 9, color: s.c("hud", .8) }); text(s, "14:00", rx, fy + 42, { size: 20, weight: 600, color: s.c("hi", 1), track: 0 });
        text(s, "SUN AND SHADOW SAY", rx, fy + 76, { size: 9, color: s.c("hud", .8) });
        var hh = Math.floor(hour), mm = Math.floor((hour - hh) * 60); text(s, ("0" + hh).slice(-2) + ":" + ("0" + mm).slice(-2), rx, fy + 98, { size: 20, weight: 600, color: s.c(match ? "ok" : "warn", 1), track: 0 });
        text(s, "SKYLINE MATCH 94%", rx, fy + 132, { size: 9, color: s.c("info", 1) });
        tag(s, rx, fy + 160, match ? "CONSISTENT WITH THE CLAIM" : "SHADOW DOES NOT FIT " + claimed + ":00", s.c(match ? "ok" : "warn", 1)); }
      hud(s, t, { tl: "GEO-TRUTH", rec: false, tr: "MOVE ACROSS TO CHANGE THE HOUR", bl: "SUN: NOAA ALGORITHM · TERRAIN: COPERNICUS DEM", br: "ILLUSTRATION" });
    }
  };

  /* ---------------- lens: error-level view follows the pointer ---------------- */
  SCENES.lens = {
    init: function (s) { s.state.full = false; },
    resize: function (s) { s.state.img = null; },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H, iw = W > 700 ? W * .6 : W - 32, ih = H - 68, ix = 16, iy = 34;
      if (s.click) st.full = !st.full;
      if (!st.img) { // the picture and its error-level view, drawn once
        var mk = function (ela) { var c = document.createElement("canvas"); c.width = Math.max(1, Math.round(iw)); c.height = Math.max(1, Math.round(ih)); var g = c.getContext("2d"), r = rng(5);
          if (!ela) { var gr = g.createLinearGradient(0, 0, 0, ih); gr.addColorStop(0, "#3b4250"); gr.addColorStop(.55, "#8c8678"); gr.addColorStop(1, "#2b2b2b"); g.fillStyle = gr; g.fillRect(0, 0, iw, ih);
            for (var b = 0; b < 14; b++) { var bw = iw / 16 + r() * iw / 14, bh = ih * (.2 + r() * .45), bx = b * iw / 14 - 10; var lv = 34 + r() * 30 | 0; g.fillStyle = "rgb(" + lv + "," + (lv + 2) + "," + (lv + 8) + ")"; g.fillRect(bx, ih * .72 - bh, bw, bh);
              g.fillStyle = "rgba(255,220,150,.5)"; for (var w = 0; w < 8; w++) g.fillRect(bx + 4 + r() * (bw - 8), ih * .72 - bh + 6 + r() * (bh - 12), 3, 4); }
            g.fillStyle = "#1a1a1a"; g.fillRect(0, ih * .72, iw, ih * .28); g.fillStyle = "#c8c3b5"; g.fillRect(iw * .58, ih * .3, iw * .12, ih * .42); g.fillStyle = "#6e6a60"; g.fillRect(iw * .6, ih * .36, iw * .03, ih * .05); }
          else { var im = g.createImageData(c.width, c.height), d = im.data; for (var i = 0; i < d.length; i += 4) { var px = (i / 4) % c.width, py = Math.floor(i / 4 / c.width), inR = px > iw * .58 && px < iw * .7 && py > ih * .3 && py < ih * .72, v = (inR ? 120 + r() * 135 : r() * 70) * (r() < .7 ? 1 : .4); d[i] = v; d[i + 1] = v * .85; d[i + 2] = v * (inR ? .6 : 1.1); d[i + 3] = 255; } g.putImageData(im, 0, 0); }
          return c; };
        st.img = mk(false); st.ela = mk(true);
      }
      ctx.drawImage(st.img, ix, iy);
      var lx = s.m.in ? s.m.x : ix + iw * (.62 + .2 * Math.sin(t / 2500)), ly = s.m.in ? s.m.y : iy + ih * (.5 + .15 * Math.cos(t / 1900)), lr = Math.min(70, ih * .32);
      ctx.save(); ctx.beginPath(); if (st.full) ctx.rect(ix, iy, iw, ih); else ctx.arc(lx, ly, lr, 0, TAU); ctx.clip(); ctx.drawImage(st.ela, ix, iy); ctx.restore();
      if (!st.full) { ctx.strokeStyle = s.c("hi", .9); ctx.lineWidth = 1.2; ctx.beginPath(); ctx.arc(lx, ly, lr, 0, TAU); ctx.stroke(); text(s, "ERROR LEVEL", lx, ly + lr + 12, { align: "center", size: 8.5, color: s.c("hi", .9) }); }
      brackets(s, ix + iw * .58 - 4, iy + ih * .3 - 4, iw * .12 + 8, ih * .42 + 8, 8, s.c("warn", .5 + .5 * Math.abs(Math.sin(t / 600))), 1.3);
      tag(s, ix + iw * .58 - 4, iy + ih * .3 - 16, "PASTED REGION?", s.c("warn", 1), { size: 8.5 });
      brackets(s, ix, iy, iw, ih, 14, s.c("fg", .6), 1.2);
      if (W > 700) { var rx = ix + iw + 26, rows = [["CAMERA", "NOT IN FILE"], ["EDITING SOFTWARE", "FOUND"], ["CONTENT CREDENTIALS", "NONE"], ["AI GENERATOR MARKER", "NOT FOUND"], ["SEEN BEFORE", "1 OLDER COPY"]];
        rows.forEach(function (rw, i) { var a = clamp((t - 300 - i * 250) / 300, 0, 1); text(s, rw[0], rx, iy + 14 + i * 34, { size: 8.5, color: s.c("hud", .75 * a) }); text(s, rw[1], rx, iy + 28 + i * 34, { size: 11, weight: 600, color: s.c(i === 1 || i === 4 ? "warn" : "hi", a), track: 0 }); }); }
      hud(s, t, { tl: "IMAGE & VIDEO LAB", rec: false, tr: st.full ? "CLICK FOR THE LENS" : "MOVE THE LENS · CLICK FOR FULL VIEW", bl: "A MAP TO LOOK AT, NOT A VERDICT", br: "ILLUSTRATION" });
    }
  };

  /* ---------------- city: blocks in 3D, one property traced to its owner ---------------- */
  SCENES.city = {
    init: function (s) { var r = s.r, b = []; for (var gx = -5; gx <= 5; gx++) for (var gz = -4; gz <= 4; gz++) { if (r() < .15) continue; b.push({ x: gx, z: gz, h: .3 + r() * r() * 2.6, hot: gx === 1 && gz === 0 }); } s.state.b = b; s.state.yaw = .7; s.state.vy = 0; },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H;
      if (s.m.down) { st.yaw += s.m.dx * .008; st.vy = s.m.dx * .008; } else { st.yaw += (reduce ? 0 : .0012) + st.vy; st.vy *= .94; }
      if (FROZEN != null) st.yaw = .7 + FROZEN / 15000;
      var cs = Math.min(W * .058, H * .095), CX = W * (W > 700 ? .38 : .5), CY = H * .58, cy = Math.cos(st.yaw), sy = Math.sin(st.yaw), el = .55;
      function P(x, y, z) { var x1 = x * cy - z * sy, z1 = x * sy + z * cy; return { x: CX + x1 * cs, y: CY + z1 * cs * el - y * cs, d: z1 }; }
      ctx.strokeStyle = s.c("fg", .08); ctx.lineWidth = 1;
      for (var g2 = -6; g2 <= 6; g2++) { var a = P(g2 - .5, 0, -5), b = P(g2 - .5, 0, 5), c = P(-6, 0, g2 - .5), d = P(6, 0, g2 - .5); ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.moveTo(c.x, c.y); ctx.lineTo(d.x, d.y); ctx.stroke(); }
      var list = st.b.map(function (bl) { return { bl: bl, d: P(bl.x, 0, bl.z).d }; }).sort(function (p, q) { return p.d - q.d; }), hotTop = null;
      list.forEach(function (it) {
        var bl = it.bl, s2 = .36, h = bl.h, x = bl.x, z = bl.z;
        var c = [P(x - s2, 0, z - s2), P(x + s2, 0, z - s2), P(x + s2, 0, z + s2), P(x - s2, 0, z + s2)], tp = [P(x - s2, h, z - s2), P(x + s2, h, z - s2), P(x + s2, h, z + s2), P(x - s2, h, z + s2)];
        var faces = [[0, 1], [1, 2], [2, 3], [3, 0]].map(function (e) { var m = P(x + (e[0] === 0 || e[0] === 3 ? -1 : 1) * 0, 0, z); return { e: e, d: (c[e[0]].y + c[e[1]].y) / 2 }; }).sort(function (p, q) { return p.d - q.d; });
        var col = bl.hot ? "warn" : "fg";
        faces.forEach(function (f, i) { var e = f.e; ctx.beginPath(); ctx.moveTo(c[e[0]].x, c[e[0]].y); ctx.lineTo(c[e[1]].x, c[e[1]].y); ctx.lineTo(tp[e[1]].x, tp[e[1]].y); ctx.lineTo(tp[e[0]].x, tp[e[0]].y); ctx.closePath();
          ctx.fillStyle = bl.hot ? "rgba(70,40,28,.96)" : "rgba(" + (18 + i * 5) + "," + (18 + i * 5) + "," + (22 + i * 5) + ",.97)"; ctx.fill(); ctx.strokeStyle = s.c(col, bl.hot ? .9 : .22); ctx.stroke(); });
        ctx.beginPath(); tp.forEach(function (p, i) { if (i) ctx.lineTo(p.x, p.y); else ctx.moveTo(p.x, p.y); }); ctx.closePath(); ctx.fillStyle = bl.hot ? "rgba(235,153,116,.35)" : "rgba(40,40,46,.98)"; ctx.fill(); ctx.strokeStyle = s.c(col, bl.hot ? 1 : .3); ctx.stroke();
        if (!bl.hot) { ctx.fillStyle = s.c("fg", .06); for (var wy = .25; wy < h; wy += .3) { var p1 = P(x - s2, wy, z + s2), p2 = P(x + s2, wy, z + s2); ctx.fillRect(Math.min(p1.x, p2.x), p1.y, Math.abs(p2.x - p1.x), 1); } }
        if (bl.hot) hotTop = P(x, h, z);
      });
      if (hotTop) { var a1 = clamp((t - 600) / 500, 0, 1), a2 = clamp((t - 1300) / 500, 0, 1), a3 = clamp((t - 2000) / 500, 0, 1), rx = W > 700 ? W * .66 : hotTop.x + 20;
        leader(s, hotTop.x, hotTop.y, rx, H * .2, "TITLE: 14 EXAMPLE STREET, LONDON", s.c("warn", 1), a1);
        if (W > 700) { leader(s, rx + 12, H * .2 + 10, rx + 30, H * .38, "OWNER: EXAMPLE HOLDINGS LTD (BVI)", s.c("warn", 1), a2); leader(s, rx + 42, H * .38 + 10, rx + 60, H * .56, "BENEFICIAL OWNER: NOT DECLARED", s.c("bad", 1), a3); } }
      hud(s, t, { tl: "OFFSHORE PROPERTY", rec: false, tr: "DRAG TO TURN", bl: "HM LAND REGISTRY · COMPANIES HOUSE · SANCTIONS LISTS", br: "EXAMPLE PROPERTY" });
    }
  };

  /* ---------------- hub: one centre, arcs fanning out to each tool ---------------- */
  SCENES.hub = {
    init: function (s) {
      var lists = {
        tools: [["LINK CHECK", "/tools/link-check"], ["SCAM RADAR", "/tools/scam-radar"], ["REAL COMPANY", "/tools/company"], ["MONEY FINDER", "/tools/money-finder"], ["PRIVACY CHECK", "/tools/privacy-check"], ["RENTAL CHECK", "/tools/rental-check"], ["GEO-TRUTH", "/tools/geo-truth"]],
        watchdog: [["FAIR PRICE", "/tools/fair-price"], ["COPY-PASTE", "/tools/copy-paste"], ["PROMISE LEDGER", "/tools/promises"], ["MIRROR GAP", "/tools/mirror-gap"], ["ELECTION FINGERPRINT", "/tools/elections"], ["PROFIT SHIFT", "/tools/profit-shift"], ["OFFSHORE PROPERTY", "/tools/property"], ["CLAIM vs PLUME", "/tools/plumes"], ["DOUBLE DIP", "/tools/double-dip"], ["RISK FORECAST", "/tools/risk"], ["CITIZEN CHECK", "/tools/citizen-check"]]
      };
      s.state.items = lists[s.v] || lists.tools; s.state.cols = ["info", "ok", "med", "warn", "bad", "fg", "info", "ok", "med", "warn", "bad"];
      var mark = new Image(); mark.src = "/static/blackstar-mark.svg"; s.state.mark = mark;
    },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H, n = st.items.length, cx = W > 700 ? W * .26 : W * .2, cy = H / 2, R = Math.min(H * .3, 80);
      dotGrid(s, 22, .25);
      ctx.strokeStyle = s.c("fg", .35); ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(cx, cy, R, 0, TAU); ctx.stroke();
      ctx.strokeStyle = s.c("fg", .15); ctx.setLineDash([2, 4]); ctx.beginPath(); ctx.arc(cx, cy, R + 12, t / 9000, t / 9000 + TAU); ctx.stroke(); ctx.setLineDash([]);
      if (st.mark.complete && st.mark.naturalWidth) { var ms = R * 1.35; ctx.globalAlpha = .95; ctx.drawImage(st.mark, cx - ms / 2, cy - ms / 2, ms, ms); ctx.globalAlpha = 1; }
      var px = W > 700 ? W * .56 : W * .5, top = 40, step = (H - 80) / Math.max(1, n - 1), hover = -1;
      st.items.forEach(function (it, i) {
        var y = top + i * step, ang = -Math.PI / 2 + (i + .5) / n * Math.PI, ex = cx + Math.cos(ang) * (R + 4), ey = cy + Math.sin(ang) * (R + 4), col = st.cols[i % st.cols.length];
        var on = clamp((t - 200 - i * 90) / 400, 0, 1); s.font(9.5, 500); var tw = ctx.measureText(it[0]).width + 20;
        var hov = s.m.in && s.m.x > px && s.m.x < px + tw && Math.abs(s.m.y - y) < step / 2 && Math.abs(s.m.y - y) < 12; if (hov) hover = i;
        ctx.strokeStyle = s.c(col, (hov ? .95 : .45) * on); ctx.lineWidth = hov ? 1.8 : 1.2; ctx.beginPath(); ctx.moveTo(ex, ey); ctx.bezierCurveTo(ex + (px - ex) * .5, ey, px - (px - ex) * .35, y, px - 6, y); ctx.stroke();
        var u = (t / 1800 + i / n) % 1, bx = Math.pow(1 - u, 3) * ex + 3 * Math.pow(1 - u, 2) * u * (ex + (px - ex) * .5) + 3 * (1 - u) * u * u * (px - (px - ex) * .35) + u * u * u * (px - 6), by = Math.pow(1 - u, 3) * ey + 3 * Math.pow(1 - u, 2) * u * ey + 3 * (1 - u) * u * u * y + u * u * u * y;
        ctx.fillStyle = s.c(col, on); ctx.fillRect(bx - 1.5, by - 1.5, 3, 3);
        tag(s, px, y, it[0], s.c(hov ? "hi" : col, on), { size: 9.5, fill: hov ? "rgba(30,30,36,.95)" : "rgba(0,0,0,.72)" });
      });
      s.cv.style.cursor = hover >= 0 ? "pointer" : "default";
      if (s.click && hover >= 0) location.href = st.items[hover][1];
      hud(s, t, { tl: s.v === "watchdog" ? "WATCHDOG MODULES" : "EVERYDAY CHECKS", rec: false, tr: "CLICK A TOOL TO OPEN IT", bl: n + " TOOLS", br: "PUBLIC DATA ONLY" });
    }
  };

  /* ---------------- sky: a planet crosses its star; the light curve dips ---------------- */
  SCENES.sky = {
    init: function (s) { s.state.binary = false; var r = s.r, st = []; for (var i = 0; i < 160; i++) st.push([r(), r(), r()]); s.state.stars = st; s.state.pts = []; },
    draw: function (s, t) {
      var st = s.state, ctx = s.ctx, W = s.W, H = s.H; if (s.click) { st.binary = !st.binary; st.pts = []; }
      st.stars.forEach(function (p) { ctx.fillStyle = s.c("fg", .15 + .5 * p[2]); ctx.fillRect(p[0] * W, p[1] * H, 1, 1); });
      var cx = W > 700 ? W * .24 : W * .5, cy = W > 700 ? H * .5 : H * .36, R = Math.min(H * (W > 700 ? .24 : .17), 70);
      var period = 4200, ph = (t % period) / period, orbA = R * 2.3, orbB = R * .5, ang = ph * TAU, px = cx + Math.cos(ang) * orbA, py = cy + Math.sin(ang) * orbB, front = Math.sin(ang) > 0;
      ctx.strokeStyle = s.c("fg", .22); ctx.setLineDash([2, 4]); ctx.beginPath(); ctx.ellipse(cx, cy, orbA, orbB, 0, 0, TAU); ctx.stroke(); ctx.setLineDash([]);
      function planet() { var pr = st.binary ? R * .55 : R * .16; ctx.fillStyle = st.binary ? "rgba(255,214,170,1)" : "#0b0b0e"; ctx.beginPath(); ctx.arc(px, py, pr, 0, TAU); ctx.fill(); ctx.strokeStyle = s.c("fg", .6); ctx.lineWidth = 1; ctx.stroke(); }
      if (!front) planet();
      var g = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 2.4); g.addColorStop(0, "rgba(255,250,235,1)"); g.addColorStop(.38, "rgba(255,244,220,.9)"); g.addColorStop(.42, "rgba(255,236,200,.25)"); g.addColorStop(1, "rgba(255,236,200,0)"); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, R * 2.4, 0, TAU); ctx.fill();
      if (front) planet();
      var dx = Math.abs(px - cx), inTransit = front && dx < R, depth = st.binary ? (inTransit ? 1 - dx / R : 0) * .16 : (inTransit ? 1 : 0) * .012;
      var second = st.binary && !front && Math.abs(px - cx) < R ? (1 - Math.abs(px - cx) / R) * .05 : 0;
      var flux = 1 - depth - second + (s.r() - .5) * .004;
      st.pts.push([t, flux]); while (st.pts.length && t - st.pts[0][0] > period * 2.2) st.pts.shift();
      var gx = W > 700 ? W * .5 : 24, gw = W > 700 ? W * .44 : W - 48, gy = W > 700 ? H * .22 : H * .62, gh = W > 700 ? H * .52 : H * .26, lo = st.binary ? .82 : .984;
      ctx.strokeStyle = s.c("fg", .2); ctx.strokeRect(gx + .5, gy + .5, gw, gh);
      for (var k = 1; k < 4; k++) { ctx.fillStyle = s.c("fg", .08); ctx.fillRect(gx, gy + gh * k / 4, gw, 1); }
      ctx.fillStyle = s.c("hi", .85);
      st.pts.forEach(function (p) { var x = gx + gw - (t - p[0]) / (period * 2.2) * gw, y = gy + (1 - (p[1] - lo) / (1.003 - lo)) * gh; if (x > gx) ctx.fillRect(x - 1, clamp(y, gy, gy + gh) - 1, 2, 2); });
      text(s, "BRIGHTNESS", gx, gy - 10, { size: 8.5, color: s.c("hud", .7) }); text(s, "TIME", gx + gw, gy + gh + 12, { size: 8.5, color: s.c("hud", .7), align: "right" });
      tag(s, gx, gy + gh + 30, st.binary ? "DEEP V-SHAPED DIP + SECOND DIP: TWO STARS, NOT A PLANET" : "BOX-SHAPED 1.2% DIP EVERY 3.2 DAYS: PLANET CANDIDATE", s.c(st.binary ? "warn" : "ok", 1), { size: 9 });
      hud(s, t, { tl: "SKY SWEEP  TESS LIGHT CURVE", rec: false, tr: "CLICK: PLANET / ECLIPSING BINARY", bl: "NASA TESS · ESA GAIA", br: "ILLUSTRATION" });
    }
  };

  /* ================================================================ boot ================================================================ */
  function boot() {
    document.querySelectorAll("figure.th").forEach(function (fig) { if (!fig.querySelector("canvas") || !SCENES[fig.getAttribute("data-scene")]) return; try { hosts.push(new Host(fig)); } catch (e) { if (window.console) console.warn("scene", e); } });
    if (!hosts.length) return;
    if ("IntersectionObserver" in window) { var io = new IntersectionObserver(function (es) { es.forEach(function (e) { hosts.forEach(function (h) { if (h.fig === e.target) h.visible = e.isIntersecting; }); }); }); hosts.forEach(function (h) { io.observe(h.fig); }); }
    window.addEventListener("resize", function () { hosts.forEach(function (h) { h.resize(); }); });
    function loop() { hosts.forEach(function (h) { if (h.visible && !document.hidden) { h.resize(); h.frame(); } }); if (FROZEN == null && !reduce) requestAnimationFrame(loop); }
    if (reduce) { hosts.forEach(function (h) { h.frame(); }); document.addEventListener("pointermove", function () { hosts.forEach(function (h) { if (h.m.in) h.frame(); }); }); document.addEventListener("pointerup", function () { setTimeout(function () { hosts.forEach(function (h) { h.frame(); }); }, 0); }); }
    else loop();
    if (FROZEN != null) setTimeout(function () { hosts.forEach(function (h) { h.frame(); }); }, 400);
  }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(boot); else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
