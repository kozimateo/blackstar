/* Street HUD and Road Radar, live from the visitor's own camera.
   Detection runs here, in the browser: onnxruntime-web + YOLO11n (COCO). Nothing leaves the device.
   People are pixelated on screen and never labelled; nothing reads plates or recognises faces.
 */
(function () {
  "use strict";
  var MODE = document.body.getAttribute("data-mode") || "hud";
  var $ = function (s) { return document.querySelector(s); };
  var cv = $("#view"), ctx = cv.getContext("2d"), video = document.createElement("video");
  video.muted = true; video.playsInline = true; video.setAttribute("playsinline", "");
  var S = 416, MODEL = "/static/models/vehicles-yolo11n-416.onnx";
  var VEH = { 1: "BICYCLE", 2: "CAR", 3: "MOTORBIKE", 5: "BUS", 6: "TRAIN", 7: "TRUCK" }, PERSON = 0;
  var session = null, running = false, busy = false, stream = null, facing = "environment", night = false;
  var tracks = [], nextId = 1, lastInfer = 0, inferMs = 0, fpsDet = 0, counts = {}, seen = {};
  var calib = { a: null, b: null, m: 10, setting: false }, limit = 50;
  var src = video, demoImg = null, prep = document.createElement("canvas"); prep.width = prep.height = S;
  var pctx = prep.getContext("2d", { willReadFrequently: true });
  var pix = document.createElement("canvas"), pixc = pix.getContext("2d");
  var MONO = "'IBM Plex Mono', ui-monospace, monospace";
  var status = $("#status");
  function say(t, cls) { status.textContent = t; status.className = "st " + (cls || ""); }

  /* ---------------- model ---------------- */
  async function loadModel() {
    if (session) return session;
    if (!window.ort) throw new Error("The detector didn't load. Reload the page.");
    ort.env.wasm.wasmPaths = "/static/vendor/ort/"; ort.env.wasm.numThreads = 1;
    say("Loading the detector (11 MB, once)…");
    var r = await fetch(MODEL); if (!r.ok) throw new Error("The detector file is missing (" + r.status + ").");
    var total = +r.headers.get("content-length") || 10644314, got = 0, parts = [], rd = r.body.getReader();
    for (;;) { var x = await rd.read(); if (x.done) break; parts.push(x.value); got += x.value.length; say("Loading the detector… " + Math.min(100, Math.round(got / total * 100)) + "%"); }
    var buf = new Uint8Array(got), o = 0; parts.forEach(function (p) { buf.set(p, o); o += p.length; });
    session = await ort.InferenceSession.create(buf, { executionProviders: ["wasm"], graphOptimizationLevel: "all" });
    return session;
  }

  /* ---------------- camera ---------------- */
  async function startCamera() {
    stopCamera();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error("This browser can't open a camera. Try Chrome or Safari, over https.");
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: facing }, width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
    video.srcObject = stream; await video.play(); src = video;
  }
  function stopCamera() { if (stream) stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; }
  function srcSize() { return src === video ? [video.videoWidth, video.videoHeight] : [demoImg.naturalWidth, demoImg.naturalHeight]; }

  /* ---------------- detection ---------------- */
  function iou(a, b) { var x1 = Math.max(a[0], b[0]), y1 = Math.max(a[1], b[1]), x2 = Math.min(a[2], b[2]), y2 = Math.min(a[3], b[3]), i = Math.max(0, x2 - x1) * Math.max(0, y2 - y1); return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i + 1e-6); }
  async function detect() {
    var wh = srcSize(), W = wh[0], H = wh[1]; if (!W || !H) return null;
    var sc = Math.min(S / W, S / H), dw = W * sc, dh = H * sc, ox = (S - dw) / 2, oy = (S - dh) / 2;
    pctx.fillStyle = "#727272"; pctx.fillRect(0, 0, S, S); pctx.drawImage(src, ox, oy, dw, dh);
    var d = pctx.getImageData(0, 0, S, S).data, n = S * S, f = new Float32Array(3 * n);
    for (var i = 0, j = 0; i < n; i++, j += 4) { f[i] = d[j] / 255; f[n + i] = d[j + 1] / 255; f[2 * n + i] = d[j + 2] / 255; }
    var feeds = {}; feeds[session.inputNames[0]] = new ort.Tensor("float32", f, [1, 3, S, S]);
    var out = (await session.run(feeds))[session.outputNames[0]], o = out.data, A = out.dims[2], cand = [];
    for (var k = 0; k < A; k++) {
      var best = -1, bs = 0;
      for (var c = 0; c < 80; c++) { if (!(c in VEH) && c !== PERSON) continue; var v = o[(4 + c) * A + k]; if (v > bs) { bs = v; best = c; } }
      if (bs < (best === PERSON ? .3 : .35)) continue;
      var cx = o[k], cy = o[A + k], bw = o[2 * A + k], bh = o[3 * A + k];
      cand.push({ c: best, s: bs, b: [(cx - bw / 2 - ox) / sc, (cy - bh / 2 - oy) / sc, (cx + bw / 2 - ox) / sc, (cy + bh / 2 - oy) / sc] });
    }
    cand.sort(function (a, b) { return b.s - a.s; });
    var keep = []; cand.forEach(function (x) { if (keep.every(function (y) { return iou(x.b, y.b) < .45; })) keep.push(x); });
    return keep.slice(0, 40);
  }

  /* ---------------- tracking ---------------- */
  function colourName(b) {
    var wh = srcSize(), x = Math.max(0, (b[0] + b[2]) / 2 - (b[2] - b[0]) * .15), y = Math.max(0, b[1] + (b[3] - b[1]) * .25), w = Math.max(2, (b[2] - b[0]) * .3), h = Math.max(2, (b[3] - b[1]) * .25);
    pix.width = 6; pix.height = 6; pixc.drawImage(src, x, y, Math.min(w, wh[0] - x), Math.min(h, wh[1] - y), 0, 0, 6, 6);
    var d = pixc.getImageData(0, 0, 6, 6).data, r = 0, g = 0, bl = 0; for (var i = 0; i < d.length; i += 4) { r += d[i]; g += d[i + 1]; bl += d[i + 2]; } r /= 36; g /= 36; bl /= 36;
    var mx = Math.max(r, g, bl), mn = Math.min(r, g, bl), sat = mx ? (mx - mn) / mx : 0;
    if (sat < .2) return mx > 185 ? "WHITE" : mx > 115 ? "SILVER" : mx > 60 ? "GREY" : "BLACK";
    if (r === mx) return g > bl * 1.3 && g > r * .62 ? (g > r * .85 ? "YELLOW" : "ORANGE") : "RED";
    if (g === mx) return "GREEN"; return "BLUE";
  }
  function update(dets, now) {
    tracks.forEach(function (t) { t.hit = false; });
    dets.forEach(function (d) {
      var best = null, bi = .25; tracks.forEach(function (t) { if (t.hit || (t.c === PERSON) !== (d.c === PERSON)) return; var v = iou(t.b, d.b); if (v > bi) { bi = v; best = t; } });
      if (!best) { best = { id: nextId++, c: d.c, b: d.b.slice(), sb: d.b.slice(), hist: [], votes: {}, born: now, conf: d.s, col: null }; tracks.push(best); if (d.c !== PERSON) { counts[VEH[d.c]] = (counts[VEH[d.c]] || 0) + 1; } }
      best.hit = true; best.b = d.b; best.last = now; best.conf = best.conf * .8 + d.s * .2; best.votes[d.c] = (best.votes[d.c] || 0) + d.s;
      var vc = +Object.keys(best.votes).sort(function (a, b) { return best.votes[b] - best.votes[a]; })[0]; if (best.c !== PERSON) best.c = vc;
      best.hist.push([now, (d.b[0] + d.b[2]) / 2, d.b[3]]); while (best.hist.length && now - best.hist[0][0] > 1500) best.hist.shift();
      (best.trail = best.trail || []).push([(d.b[0] + d.b[2]) / 2, (d.b[1] * .35 + d.b[3] * .65)]); if (best.trail.length > 70) best.trail.shift();
      if (best.c !== PERSON && (!best.col || Math.random() < .08)) best.col = colourName(d.b);
    });
    tracks = tracks.filter(function (t) { return now - t.last < 900; });
  }
  function speedOf(t) { // km/h along the calibrated road line, from the bottom-centre of the box
    if (!calib.a || !calib.b || t.hist.length < 4) return null;
    var h = t.hist, a = h[0], b = h[h.length - 1], dt = (b[0] - a[0]) / 1000; if (dt < .35) return null;
    var ux = calib.b[0] - calib.a[0], uy = calib.b[1] - calib.a[1], L = Math.hypot(ux, uy); if (L < 10) return null;
    var along = ((b[1] - a[1]) * ux + (b[2] - a[2]) * uy) / L, mps = Math.abs(along) / (L / calib.m) / dt;
    return { kmh: mps * 3.6, dir: along >= 0 ? 1 : -1 };
  }

  /* ---------------- drawing ---------------- */
  var view = { sc: 1, ox: 0, oy: 0 };
  function resize() {
    var dpr = Math.min(2, devicePixelRatio || 1), r = cv.getBoundingClientRect();
    if (cv.width !== Math.round(r.width * dpr) || cv.height !== Math.round(r.height * dpr)) { cv.width = Math.round(r.width * dpr); cv.height = Math.round(r.height * dpr); }
    return [r.width, r.height, dpr];
  }
  function txt(s, x, y, o) { o = o || {}; ctx.font = (o.w || 400) + " " + (o.size || 10) + "px " + MONO; ctx.textAlign = o.align || "left"; ctx.textBaseline = o.base || "middle"; ctx.fillStyle = o.color || "rgba(236,236,237,.9)"; if ("letterSpacing" in ctx) ctx.letterSpacing = (o.track == null ? .08 : o.track) * (o.size || 10) + "px"; ctx.fillText(s, x, y); var w = ctx.measureText(s).width; if ("letterSpacing" in ctx) ctx.letterSpacing = "0px"; return w; }
  function brk(x, y, w, h, l, col, lw) { ctx.strokeStyle = col; ctx.lineWidth = lw || 1; l = Math.min(l, w / 2, h / 2); ctx.beginPath(); ctx.moveTo(x, y + l); ctx.lineTo(x, y); ctx.lineTo(x + l, y); ctx.moveTo(x + w - l, y); ctx.lineTo(x + w, y); ctx.lineTo(x + w, y + l); ctx.moveTo(x + w, y + h - l); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w - l, y + h); ctx.moveTo(x + l, y + h); ctx.lineTo(x, y + h); ctx.lineTo(x, y + h - l); ctx.stroke(); }
  function toV(p) { return [view.ox + p[0] * view.sc, view.oy + p[1] * view.sc]; }
  function fromV(x, y) { return [(x - view.ox) / view.sc, (y - view.oy) / view.sc]; }
  function clock() { var d = new Date(); function p(n) { return (n < 10 ? "0" : "") + n; } return p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds()); }

  function draw(now) {
    var r = resize(), W = r[0], H = r[1]; ctx.setTransform(r[2], 0, 0, r[2], 0, 0);
    ctx.fillStyle = "#050507"; ctx.fillRect(0, 0, W, H);
    var live = running && (src !== video || video.readyState >= 2), wh = live ? srcSize() : [16, 9];
    view.sc = Math.max(W / wh[0], H / wh[1]); view.ox = (W - wh[0] * view.sc) / 2; view.oy = (H - wh[1] * view.sc) / 2;
    if (live) {
      ctx.filter = night ? "grayscale(1) brightness(1.5) contrast(1.25)" : "grayscale(.35) contrast(1.08) brightness(.82)";
      ctx.drawImage(src, view.ox, view.oy, wh[0] * view.sc, wh[1] * view.sc); ctx.filter = "none";
      if (night) { ctx.globalCompositeOperation = "multiply"; ctx.fillStyle = "rgb(70,255,150)"; ctx.fillRect(0, 0, W, H); ctx.globalCompositeOperation = "source-over"; }
      // people: pixelated, never labelled
      tracks.forEach(function (t) { if (t.c !== PERSON) return; var a = toV([t.b[0], t.b[1]]), b = toV([t.b[2], t.b[3]]), w = b[0] - a[0], h = b[1] - a[1]; if (w < 2 || h < 2) return;
        pix.width = Math.max(1, Math.round(w / 12)); pix.height = Math.max(1, Math.round(h / 12)); pixc.drawImage(src, t.b[0], t.b[1], t.b[2] - t.b[0], t.b[3] - t.b[1], 0, 0, pix.width, pix.height);
        ctx.imageSmoothingEnabled = false; ctx.drawImage(pix, a[0], a[1], w, h); ctx.imageSmoothingEnabled = true; });
      ctx.fillStyle = "rgba(0,0,0,.14)"; for (var yy = 0; yy < H; yy += 3) ctx.fillRect(0, yy, W, 1);
      var vg = ctx.createRadialGradient(W / 2, H / 2, Math.min(W, H) * .3, W / 2, H / 2, Math.max(W, H) * .75); vg.addColorStop(0, "rgba(0,0,0,0)"); vg.addColorStop(1, "rgba(0,0,0,.6)"); ctx.fillStyle = vg; ctx.fillRect(0, 0, W, H);
    }
    var fg = night ? "178,255,206" : "236,236,237", warn = "224,78,106", speeding = false;
    // light trails: each vehicle leaves a ribbon of fine strands behind it
    if (live) { ctx.globalCompositeOperation = "lighter";
      tracks.forEach(function (t) { if (t.c === PERSON || !t.trail || t.trail.length < 4) return; var pts = t.trail.map(toV), n = pts.length;
        for (var k = 0; k < 7; k++) { var off = (k - 3) * 2.2; ctx.beginPath();
          for (var i = 0; i < n; i++) { var a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)], dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy) || 1, wob = Math.sin(i * .5 + now / 300 + k) * 1.2;
            var x = pts[i][0] - dy / l * (off + wob), y = pts[i][1] + dx / l * (off + wob); if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y); }
          var g = ctx.createLinearGradient(pts[0][0], pts[0][1], pts[n - 1][0], pts[n - 1][1]); g.addColorStop(0, "rgba(150,130,255,0)"); g.addColorStop(.7, "rgba(170,160,255,.35)"); g.addColorStop(1, "rgba(235,235,255,.9)");
          ctx.strokeStyle = g; ctx.lineWidth = k === 3 ? 1.6 : .8; ctx.stroke(); } });
      ctx.globalCompositeOperation = "source-over"; }
    if (!live) { // idle: a white starburst, lines rushing to the centre
      var cxs = W / 2, cys = H / 2 - 10, R = Math.hypot(W, H) / 2; ctx.lineWidth = 1;
      for (var q = 0; q < 220; q++) { var ang = q / 220 * 6.283 + Math.sin(q * 12.9) * .02, ph = ((now / 2400 + (Math.sin(q * 78.2) * .5 + .5)) % 1), r0 = R * (1 - ph), r1 = r0 * (.55 + .35 * (Math.sin(q * 3.1) * .5 + .5));
        ctx.strokeStyle = "rgba(236,236,237," + (ph * .55).toFixed(3) + ")"; ctx.beginPath(); ctx.moveTo(cxs + Math.cos(ang) * r0, cys + Math.sin(ang) * r0); ctx.lineTo(cxs + Math.cos(ang) * r1, cys + Math.sin(ang) * r1); ctx.stroke(); }
      var gl0 = ctx.createRadialGradient(cxs, cys, 0, cxs, cys, 60); gl0.addColorStop(0, "rgba(255,255,255,.9)"); gl0.addColorStop(1, "rgba(255,255,255,0)"); ctx.fillStyle = gl0; ctx.fillRect(cxs - 60, cys - 60, 120, 120);
      ctx.strokeStyle = "rgba(236,236,237,.5)"; ctx.beginPath(); ctx.moveTo(0, cys); ctx.lineTo(W, cys); ctx.stroke(); }
    // calibration line
    if (MODE === "radar" && calib.a) { var A = toV(calib.a), B = calib.b ? toV(calib.b) : A; ctx.strokeStyle = "rgba(223,204,102,.9)"; ctx.lineWidth = 1.5; ctx.setLineDash([6, 5]); ctx.beginPath(); ctx.moveTo(A[0], A[1]); ctx.lineTo(B[0], B[1]); ctx.stroke(); ctx.setLineDash([]);
      [A, B].forEach(function (p) { ctx.strokeStyle = "rgba(223,204,102,1)"; ctx.beginPath(); ctx.arc(p[0], p[1], 6, 0, 6.283); ctx.stroke(); });
      if (calib.b) txt(calib.m + " M", (A[0] + B[0]) / 2 + 10, (A[1] + B[1]) / 2, { color: "rgba(223,204,102,1)", size: 10 }); }
    // vehicles: big ones get a card, small ones a short label
    var vs = tracks.filter(function (t) { return t.c !== PERSON && t.last === lastInfer; }).sort(function (a, b) { return (b.b[2] - b.b[0]) * (b.b[3] - b.b[1]) - (a.b[2] - a.b[0]) * (a.b[3] - a.b[1]); });
    var cards = [];
    vs.forEach(function (t, i) {
      t.sb = t.sb.map(function (v, k) { return v + (t.b[k] - v) * .5; });
      var a = toV([t.sb[0], t.sb[1]]), b = toV([t.sb[2], t.sb[3]]), w = b[0] - a[0], h = b[1] - a[1], sp = MODE === "radar" ? speedOf(t) : null, fast = sp && sp.kmh > limit;
      if (fast) speeding = true;
      var col = fast ? "rgba(" + warn + ",1)" : "rgba(" + fg + ",.95)", id = "V-" + (t.id < 10 ? "0" : "") + t.id;
      if (i < 2 && w > 60) {
        brk(a[0], a[1], w, h, 12, col, 1.4); ctx.strokeStyle = fast ? "rgba(" + warn + ",.35)" : "rgba(" + fg + ",.25)"; ctx.lineWidth = 1; ctx.strokeRect(a[0] + .5, a[1] + .5, w - 1, h - 1);
        var rows = [["TYPE", VEH[t.c]], ["COLOUR", t.col || "…"], ["CERTAINTY", Math.round(t.conf * 100) + "%"], ["TRACKED", ((now - t.born) / 1000).toFixed(1) + " S"]];
        if (MODE === "radar") rows.push(["SPEED", sp ? Math.round(sp.kmh) + " KM/H" : calib.b ? "MEASURING" : "SET THE ROAD"]);
        var cw = 176, ch = 44 + rows.length * 17, right = b[0] + 16 + cw < W - 10, cx = right ? b[0] + 16 : a[0] - 16 - cw, cy = Math.max(56, Math.min(H - ch - 46, a[1]));
        if (cx < 10) { cx = Math.min(W - cw - 10, a[0]); cy = Math.min(H - ch - 46, b[1] + 12); }
        if (cards.some(function (q) { return cx < q[0] + cw && cx + cw > q[0] && cy < q[1] + q[2] && cy + ch > q[1]; })) cy = cards[cards.length - 1][1] + cards[cards.length - 1][2] + 10;
        cards.push([cx, cy, ch]);
        ctx.strokeStyle = col; ctx.beginPath(); ctx.moveTo(right ? b[0] : a[0], a[1] + h * .3); ctx.lineTo(right ? cx : cx + cw, cy + 16); ctx.stroke();
        ctx.fillStyle = "rgba(4,4,6,.86)"; ctx.fillRect(cx, cy, cw, ch); ctx.strokeStyle = fast ? col : "rgba(" + fg + ",.4)"; ctx.strokeRect(cx + .5, cy + .5, cw - 1, ch - 1);
        txt(id, cx + 10, cy + 18, { size: 20, w: 600, color: col, track: 0 }); txt(VEH[t.c], cx + cw - 10, cy + 18, { size: 9, align: "right", color: "rgba(" + fg + ",.7)" });
        ctx.fillStyle = "rgba(" + fg + ",.15)"; ctx.fillRect(cx + 10, cy + 34, cw - 20, 1);
        rows.forEach(function (rw, k) { var y = cy + 48 + k * 17; txt("0" + (k + 1), cx + 10, y, { size: 8.5, color: "rgba(" + fg + ",.4)" }); txt(rw[0], cx + 30, y, { size: 8.5, color: "rgba(" + fg + ",.6)" }); txt(rw[1], cx + cw - 10, y, { size: 9.5, w: 600, align: "right", color: k === 4 && fast ? col : "rgba(" + fg + ",1)" }); });
      } else {
        brk(a[0], a[1], w, h, 6, col, 1);
        var label = (t.id < 10 ? "0" : "") + t.id + "  " + VEH[t.c] + (sp ? "  " + Math.round(sp.kmh) : ""); ctx.font = "500 9px " + MONO; var lw = ctx.measureText(label).width + 10;
        ctx.fillStyle = "rgba(4,4,6,.8)"; ctx.fillRect(a[0], a[1] - 16, lw, 14); txt(label, a[0] + 5, a[1] - 9, { size: 9, w: 500, color: col, track: .04 });
      }
    });
    // over the limit: the whole frame flickers red
    if (speeding) { // the red flicker: the scene drops dark, red light runs down it, a glowing warning
      var on = Math.random() < .75; ctx.fillStyle = "rgba(10,0,0," + (on ? .45 : .62) + ")"; ctx.fillRect(0, 0, W, H);
      ctx.globalCompositeOperation = "lighter";
      for (var st = 0; st < 5; st++) { var sx = (Math.sin(st * 91.7 + Math.floor(now / 140) * .3) * .5 + .5) * W, sg = ctx.createLinearGradient(sx - 14, 0, sx + 14, 0); sg.addColorStop(0, "rgba(255,30,40,0)"); sg.addColorStop(.5, "rgba(255,40,50," + (on ? .5 : .2) + ")"); sg.addColorStop(1, "rgba(255,30,40,0)"); ctx.fillStyle = sg; ctx.fillRect(sx - 14, 0, 28, H); }
      ctx.fillStyle = "rgba(255,25,35," + (on ? .14 : .06) + ")"; ctx.fillRect(0, 0, W, H); ctx.globalCompositeOperation = "source-over";
      ctx.save(); ctx.shadowColor = "rgba(255,20,30,1)"; ctx.shadowBlur = on ? 28 : 12; txt("SLOW DOWN", W / 2, H / 2, { align: "center", size: Math.min(72, W / 7), w: 600, color: "rgba(255," + (on ? 60 : 40) + ",60,1)", track: .02 }); ctx.restore();
      txt("OVER " + limit + " KM/H", W / 2, H / 2 + Math.min(48, W / 11), { align: "center", size: 12, w: 600, color: "rgba(255,120,120,1)" }); }
    // frame chrome
    brk(10, 10, W - 20, H - 20, 18, "rgba(" + fg + ",.55)", 1.5);
    txt(MODE === "radar" ? "ROAD RADAR" : "STREET HUD", 22, 26, { color: "rgba(" + fg + ",.9)" });
    txt((night ? "NIGHT  " : "") + (running ? "LIVE  " + clock() : "CAMERA OFF"), W - 22, 26, { align: "right", color: "rgba(" + fg + ",.9)" });
    if (running && Math.floor(now / 600) % 2 === 0) { ctx.fillStyle = "rgba(224,78,106,1)"; ctx.beginPath(); ctx.arc(W - 30 - (night ? 54 : 0) - ctx.measureText((night ? "NIGHT  " : "") + "LIVE  " + clock()).width - 16, 26, 3.5, 0, 6.283); ctx.fill(); }
    var keys = Object.keys(counts), cs = keys.length ? keys.map(function (k) { return k + " " + counts[k]; }).join("   ") : "NO VEHICLES YET";
    txt(cs, 22, H - 26, { color: "rgba(" + fg + ",.75)", size: 9 });
    if (running) txt("DETECT " + Math.round(inferMs) + " MS  ON THIS DEVICE", W - 22, H - 26, { align: "right", color: "rgba(" + fg + ",.6)", size: 9 });
    for (var tk = 0; tk < 40; tk++) { var x = 22 + tk * (W - 44) / 39; ctx.fillStyle = "rgba(" + fg + "," + (tk % 5 ? .2 : .45) + ")"; ctx.fillRect(x, H - 42, 1, tk % 5 ? 4 : 7); }
    if (!running) { txt(MODE === "radar" ? "POINT YOUR CAMERA AT A ROAD" : "POINT YOUR CAMERA AT THE STREET", W / 2, H / 2 - 10, { align: "center", size: 12, w: 600, color: "rgba(236,236,237,.9)" }); txt("NOTHING LEAVES YOUR DEVICE", W / 2, H / 2 + 14, { align: "center", size: 9, color: "rgba(236,236,237,.55)" }); }
    if (MODE === "radar" && calib.setting) txt(calib.a ? "TAP THE SECOND POINT" : "TAP TWO POINTS ALONG THE ROAD, A KNOWN DISTANCE APART", W / 2, 56, { align: "center", size: 10, color: "rgba(223,204,102,1)" });
  }

  /* ---------------- loop ---------------- */
  async function step() {
    if (!running || busy || !session) return; busy = true;
    try { var t0 = performance.now(), dets = await detect(); inferMs = inferMs * .8 + (performance.now() - t0) * .2; if (dets) { lastInfer = performance.now(); update(dets, lastInfer); } }
    catch (e) { say("Detection stopped: " + e.message, "bad"); running = false; }
    busy = false;
  }
  function loop(now) { step(); draw(now); requestAnimationFrame(loop); }
  requestAnimationFrame(loop);

  /* ---------------- controls ---------------- */
  async function start() {
    $("#go").disabled = true;
    try {
      await loadModel();
      say("Asking for the camera…"); await startCamera();
      running = true; tracks = []; counts = {};
      say(MODE === "radar" && !calib.b ? "Live. Tap Set road, then two points a known distance apart along the road." : "Live. Detection runs on this device; nothing is sent or saved.", "ok");
      $("#go").textContent = "Stop camera"; $("#go").disabled = false; $("#flip").disabled = false;
    } catch (e) {
      var m = e && e.name === "NotAllowedError" ? "Camera access was blocked. Allow the camera for this site in your browser settings, then press Start again." : e && e.name === "NotFoundError" ? "No camera found on this device." : (e && e.message) || String(e);
      say(m, "bad"); $("#go").disabled = false;
    }
  }
  function stop() { running = false; stopCamera(); tracks = []; $("#go").textContent = "Start camera"; $("#flip").disabled = true; say("Camera off."); }
  $("#go").addEventListener("click", function () { running ? stop() : start(); });
  $("#flip").addEventListener("click", async function () { facing = facing === "environment" ? "user" : "environment"; try { await startCamera(); } catch (e) { say(e.message, "bad"); } });
  $("#nv").addEventListener("click", function () { night = !night; this.setAttribute("aria-pressed", night); });
  if (MODE === "radar") {
    $("#setroad").addEventListener("click", function () { calib = { a: null, b: null, m: +$("#dist").value || 10, setting: true }; say("Tap two points along the road, " + calib.m + " m apart (lane markings are a good guide)."); });
    $("#dist").addEventListener("change", function () { calib.m = +this.value || 10; });
    $("#lim").addEventListener("change", function () { limit = +this.value || 50; });
    cv.addEventListener("pointerdown", function (e) {
      if (!calib.setting) return; var r = cv.getBoundingClientRect(), p = fromV(e.clientX - r.left, e.clientY - r.top);
      if (!calib.a) calib.a = p; else { calib.b = p; calib.setting = false; say("Road set. Speeds show once a vehicle has been tracked for half a second. They are estimates.", "ok"); }
    });
  }
  window.addEventListener("pagehide", stopCamera);
})();
