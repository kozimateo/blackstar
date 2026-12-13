/* Black Star bar mark: the exact home-page logo animation, small, at the top middle of every page.
   Built from bs-hero.js (same drawing): a star streaks in on a glyph trail, hits, the shockwave settles into the orbit
   ring with its HUD ring, and the mark becomes a 3D logo you drag to turn; click the star to fire it again. In the
   bar a new star flies in every few seconds. ?frame=MS freezes one moment for screenshots. */
(function () {
  "use strict";
  var marks = document.querySelectorAll(".bs-mark");
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var q = new URLSearchParams(location.search), FROZEN = q.has("frame") ? +q.get("frame") : null;
  marks.forEach(function (link) { var c = link.querySelector("canvas"); if (c && c.getContext) mount(link, c); });

  function mount(link, cv) {
  var hero = link, ctx = cv.getContext("2d"), seen = false;
  /* ---------- geometry, in logo units (the 800-unit logo box, centre = 0,0) ---------- */
  var R = 332, RING_Y = 130, PHI0 = Math.asin(236 / 332), RING_W = 18;
  var RAYS = [[0, -262, 10.5], [-203, -118, 8.5], [204, -118, 8.5], [-150, 155, 8], [153, 154, 8]];
  var HUD_R = R * 1.34, LABELS = [[214, "PUBLIC DATA ONLY"], [322, "NOTHING YOU CHECK IS STORED"], [118, "TOOLS ONLINE"]];

  var W, H, DPR, CX, CY, S, Z = 1, stars = [], parts = [], sparks = [];
  var GLYPHS = ".:+*/\\|-=#%01".split("");
  var T_START = seen ? 650 : 250, T_IMPACT = 1100, END = 3200;

  function resize() {
    DPR = Math.min(2, window.devicePixelRatio || 1);
    W = cv.clientWidth; H = cv.clientHeight; if (!W || !H) return;
    cv.width = Math.round(W * DPR); cv.height = Math.round(H * DPR);
    CX = W / 2; CY = H / 2; S = H / 830; Z = H / 130;
    if (!stars.length || Math.abs(stars.w - W) > 80) makeStars();
  }
  function makeStars() {
    stars = []; stars.w = W;
    var n = Math.round(Math.min(120, W * H / 330));
    for (var i = 0; i < n; i++) stars.push({ x: Math.random() * W, y: Math.random() * H, z: Math.random(), tw: Math.random() * 6.28, g: Math.random() < .08 ? GLYPHS[(Math.random() * GLYPHS.length) | 0] : null });
  }

  /* ---------- camera ---------- */
  var cam = { yaw: 0, pitch: PHI0, vy: 0, vp: 0, drag: false, lastX: 0, lastY: 0, idleAt: 0 };
  var mouse = { x: 0, y: 0, in: false };
  function P(theta) { // ring point -> screen, plus depth 0 (far) .. 1 (near)
    var x = R * Math.cos(theta), z = R * Math.sin(theta);
    var cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw);
    var x1 = x * cy + z * sy, z1 = -x * sy + z * cy;
    return { x: CX + x1 * S, y: CY + (RING_Y + z1 * Math.sin(cam.pitch)) * S, n: (z1 / R + 1) / 2 };
  }
  function ease(t) { return t < 0 ? 0 : t > 1 ? 1 : 1 - Math.pow(1 - t, 3); }
  function back(t) { if (t <= 0) return 0; if (t >= 1) return 1; var c = 1.9; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }

  /* glow sprite, drawn once */
  var glow = document.createElement("canvas"); glow.width = glow.height = 128;
  (function () { var g = glow.getContext("2d"), gr = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(.18, "rgba(255,255,255,.55)"); gr.addColorStop(.5, "rgba(200,214,255,.12)"); gr.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = gr; g.fillRect(0, 0, 128, 128); })();
  function blob(x, y, r, a) { ctx.globalAlpha = a; ctx.drawImage(glow, x - r, y - r, r * 2, r * 2); ctx.globalAlpha = 1; }

  /* ---------- drawing ---------- */
  function drawStars(t, warp, dir, after, sp) {
    var px = mouse.in ? (mouse.x / W - .5) : 0, py = mouse.in ? (mouse.y / H - .5) : 0;
    var burst = after > 0 && after < 420 ? 1 - after / 420 : 0;
    ctx.font = Math.max(6, 10 * Z).toFixed(1) + "px 'IBM Plex Mono', monospace"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    for (var i = 0; i < stars.length; i++) {
      var s = stars[i], d = .25 + s.z * .75;
      var x = s.x - px * 8 * d, y = s.y - py * 5 * d;
      var a = (.25 + .6 * s.z) * (reduce ? 1 : .75 + .25 * Math.sin(t / 700 + s.tw));
      if (warp > .02) {            // stars stretch against the incoming star
        ctx.strokeStyle = "rgba(236,236,237," + (a * .8).toFixed(3) + ")"; ctx.lineWidth = .6 + s.z * .8;
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x - dir[0] * warp * 70 * Z * d, y - dir[1] * warp * 70 * Z * d); ctx.stroke();
      } else if (burst > 0) {      // and blow outward from the impact
        var dx = x - sp.x, dy = y - sp.y, l = Math.hypot(dx, dy) || 1, L = burst * burst * 90 * Z * d;
        ctx.strokeStyle = "rgba(236,236,237," + (a * .9).toFixed(3) + ")"; ctx.lineWidth = .6 + s.z * .8;
        ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + dx / l * L, y + dy / l * L); ctx.stroke();
      } else if (s.g) { ctx.fillStyle = "rgba(236,236,237," + (a * .55).toFixed(3) + ")"; ctx.fillText(s.g, x, y); }
      else { ctx.fillStyle = "rgba(236,236,237," + a.toFixed(3) + ")"; var r = s.z > .9 ? 1.3 : .8; ctx.fillRect(x - r / 2, y - r / 2, r, r); }
    }
  }
  function ringBand(k, alpha, front, width) {   // the orbit ring as one filled band per half, thicker on the near side
    if (k <= 0) return;
    var sp = P(-Math.PI / 2), M = 120, a0 = cam.yaw + (front ? 0 : Math.PI) - .012, span = Math.PI + .024, pts = [];
    for (var i = 0; i <= M; i++) {
      var p = P(a0 + span * i / M);
      pts.push({ x: sp.x + (p.x - sp.x) * k, y: sp.y + (p.y - sp.y) * k, w: Math.max(.4, width * S * (.8 + .4 * p.n) * (.35 + .65 * k)) / 2 });
    }
    ctx.beginPath();
    for (var j = 0; j < pts.length; j++) {
      var a = pts[Math.max(0, j - 1)], b = pts[Math.min(pts.length - 1, j + 1)], dx = b.x - a.x, dy = b.y - a.y, l = Math.hypot(dx, dy) || 1;
      pts[j].nx = -dy / l; pts[j].ny = dx / l;
      var X = pts[j].x + pts[j].nx * pts[j].w, Y = pts[j].y + pts[j].ny * pts[j].w;
      if (j) ctx.lineTo(X, Y); else ctx.moveTo(X, Y);
    }
    for (var m = pts.length - 1; m >= 0; m--) ctx.lineTo(pts[m].x - pts[m].nx * pts[m].w, pts[m].y - pts[m].ny * pts[m].w);
    ctx.closePath();
    ctx.fillStyle = "rgba(255,255,255," + alpha.toFixed(3) + ")"; ctx.fill();
  }
  function hudRing(alpha, spin) {
    if (alpha <= .01) return;
    var k = HUD_R / R, N = 120;
    for (var i = 0; i < N; i++) {
      var a = i / N * 6.2832 + spin, p = P(a), q2 = P(a + 6.2832 / N * .55);
      var x0 = CX + (p.x - CX) * k, y0 = CY + RING_Y * S + (p.y - CY - RING_Y * S) * k;
      var x1 = CX + (q2.x - CX) * k, y1 = CY + RING_Y * S + (q2.y - CY - RING_Y * S) * k;
      var major = i % 10 === 0;
      ctx.strokeStyle = "rgba(129,129,129," + (alpha * (major ? .9 : .45) * (.5 + .5 * p.n)).toFixed(3) + ")";
      ctx.lineWidth = major ? 1.4 : 1;
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
      if (major) {  // tick toward the centre
        var cx2 = CX, cy2 = CY + RING_Y * S, dx = cx2 - x0, dy = cy2 - y0, l = Math.hypot(dx, dy) || 1;
        ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x0 + dx / l * 7 * Z, y0 + dy / l * 7 * Z); ctx.stroke();
      }
    }
  }
  function labels(alpha) {
    if (alpha <= .01 || W < 640) return;
    ctx.font = "500 10px 'IBM Plex Mono', monospace"; ctx.textBaseline = "middle";
    var k = HUD_R / R;
    for (var i = 0; i < LABELS.length; i++) {
      var p = P(LABELS[i][0] * Math.PI / 180);
      var x = CX + (p.x - CX) * k, y = CY + RING_Y * S + (p.y - CY - RING_Y * S) * k;
      var left = x < CX, lx = x + (left ? -46 : 46), ly = y - 26;
      var txt = LABELS[i][1] === "TOOLS ONLINE" ? (hero.dataset.tools || "") + " TOOLS ONLINE" : LABELS[i][1];
      ctx.globalAlpha = alpha * (.55 + .45 * p.n);
      ctx.strokeStyle = "#818181"; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(lx, ly); ctx.lineTo(lx + (left ? -10 : 10), ly); ctx.stroke();
      ctx.fillStyle = "#ececed"; ctx.fillRect(x - 2, y - 2, 4, 4);
      ctx.textAlign = left ? "right" : "left"; ctx.fillStyle = "#a9a9ac";
      ctx.fillText(txt, lx + (left ? -14 : 14), ly);
      ctx.globalAlpha = 1;
    }
  }
  function starMark(x, y, grow, beamGrow, nScale) {
    var k = S * nScale;
    // beam: from the star to the opposite side of the ring
    if (beamGrow > 0) {
      var far = P(-Math.PI / 2), near = P(Math.PI / 2);
      var ex = far.x + (near.x - far.x) * beamGrow, ey = far.y + (near.y - far.y) * beamGrow;
      var dx = ex - x, dy = ey - y, l = Math.hypot(dx, dy) || 1, nx = -dy / l, ny = dx / l, w0 = 8.5 * k, w1 = 2.2 * S;
      ctx.fillStyle = "#fff"; ctx.beginPath();
      ctx.moveTo(x + nx * w0, y + ny * w0); ctx.lineTo(ex + nx * w1, ey + ny * w1); ctx.lineTo(ex - nx * w1, ey - ny * w1); ctx.lineTo(x - nx * w0, y - ny * w0); ctx.fill();
    }
    if (grow <= 0) return;
    ctx.fillStyle = "#fff";
    for (var i = 0; i < RAYS.length; i++) {
      var r = RAYS[i], tx = x + r[0] * k * grow, ty = y + r[1] * k * grow, L = Math.hypot(r[0], r[1]);
      var nx2 = -r[1] / L, ny2 = r[0] / L, w = r[2] * k;
      ctx.beginPath(); ctx.moveTo(x + nx2 * w, y + ny2 * w); ctx.lineTo(tx, ty); ctx.lineTo(x - nx2 * w, y - ny2 * w); ctx.closePath(); ctx.fill();
    }
    ctx.beginPath(); ctx.arc(x, y, 12.5 * k, 0, 6.2832); ctx.fill();
  }

  /* ---------- effects ---------- */
  var impacts = [];
  function impact(t, big) {
    impacts.push({ t: t, big: big });
    var sp = P(-Math.PI / 2), n = big ? 90 : 40;
    for (var i = 0; i < n; i++) {
      var a = Math.random() * 6.2832, v = Z * (big ? 6 : 3.5) * (0.3 + Math.random() * Math.random() * 2.2);
      sparks.push({ x: sp.x, y: sp.y, vx: Math.cos(a) * v * 1.35, vy: Math.sin(a) * v * .75, life: 1, g: Math.random() < .45 ? GLYPHS[(Math.random() * GLYPHS.length) | 0] : null });
    }
  }
  function drawImpacts(t) {
    for (var i = impacts.length - 1; i >= 0; i--) {
      var im = impacts[i], dt = t - im.t, sp = P(-Math.PI / 2), m = im.big ? 1 : .55;
      if (dt > 1400) { impacts.splice(i, 1); continue; }
      ctx.globalCompositeOperation = "lighter";
      var fl = Math.max(0, 1 - dt / 420);
      if (fl > 0) { blob(sp.x, sp.y, (90 + dt * 1.4) * m * Z * .8, fl * m); ctx.fillStyle = "rgba(255,255,255," + (fl * fl * .55 * m).toFixed(3) + ")"; if (im.big) blob(sp.x, sp.y, W * .55, fl * fl * .7); }
      var an = Math.max(0, 1 - dt / 700);       // anamorphic streak
      if (an > 0) {
        var g = ctx.createLinearGradient(0, 0, W, 0), a = an * .7 * m;
        g.addColorStop(0, "rgba(140,170,255,0)"); g.addColorStop(.42, "rgba(170,190,255," + (a * .5).toFixed(3) + ")"); g.addColorStop(.5, "rgba(255,255,255," + a.toFixed(3) + ")");
        g.addColorStop(.58, "rgba(255,190,210," + (a * .5).toFixed(3) + ")"); g.addColorStop(1, "rgba(255,180,200,0)");
        ctx.fillStyle = g; ctx.fillRect(0, sp.y - (1.5 + an * 2) * Z, W, (3 + an * 4) * Z);
      }
      var sw = dt / 900;                          // space shockwave (screen circle)
      if (sw < 1) { ctx.strokeStyle = "rgba(236,236,237," + ((1 - sw) * .5 * m).toFixed(3) + ")"; ctx.lineWidth = 1 + (1 - sw) * 3 * Z; ctx.beginPath(); ctx.arc(sp.x, sp.y, ease(sw) * Math.max(W, H) * .9 * m, 0, 6.2832); ctx.stroke(); }
      ctx.globalCompositeOperation = "source-over";
    }
  }
  function drawSparks(dtf) {
    ctx.font = Math.max(6, 9 * Z).toFixed(1) + "px 'IBM Plex Mono', monospace"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    for (var i = sparks.length - 1; i >= 0; i--) {
      var s = sparks[i]; s.x += s.vx * dtf; s.y += s.vy * dtf; s.vx *= Math.pow(.955, dtf); s.vy *= Math.pow(.955, dtf); s.life -= .012 * dtf;
      if (s.life <= 0) { sparks.splice(i, 1); continue; }
      var a = s.life * s.life;
      if (s.g) { ctx.fillStyle = "rgba(236,236,237," + a.toFixed(3) + ")"; ctx.fillText(s.g, s.x, s.y); }
      else { ctx.strokeStyle = "rgba(255,255,255," + a.toFixed(3) + ")"; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(s.x, s.y); ctx.lineTo(s.x - s.vx * 2.2, s.y - s.vy * 2.2); ctx.stroke(); }
    }
  }
  function drawTrail(dtf) {
    ctx.font = Math.max(6, 10 * Z).toFixed(1) + "px 'IBM Plex Mono', monospace"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    for (var i = parts.length - 1; i >= 0; i--) {
      var p = parts[i]; p.x += p.vx * dtf; p.y += p.vy * dtf; p.life -= .022 * dtf;
      if (p.life <= 0) { parts.splice(i, 1); continue; }
      ctx.fillStyle = "rgba(236,236,237," + (p.life * p.life * .9).toFixed(3) + ")"; ctx.fillText(p.g, p.x, p.y);
    }
  }

  /* ---------- timeline ---------- */
  var t0 = performance.now() - (FROZEN != null ? 0 : 0), last = 0, fired = false, shook = 0, raf = 0, visible = true;
  var startX, startY, FS = T_START, FI = T_IMPACT, side = 1, firstDone = false;
  function frame(now) {
    var t = FROZEN != null ? FROZEN : (reduce ? END + 1 : now - t0 + (seen ? 0 : 0));
    var dtf = Math.min(3, Math.max(.2, ((now - last) || 16) / 16.67)); last = now;
    if (FROZEN != null) { simulateTo(t); dtf = 0; }
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    ctx.clearRect(0, 0, W, H);
    if (FROZEN == null && !reduce && fired && t > FI + 7800) { FS = t + 200; FI = FS + 760; fired = false; side = -side; }

    // camera physics
    if (!cam.drag) {
      cam.yaw += cam.vy * dtf; cam.pitch += cam.vp * dtf; cam.vy *= Math.pow(.94, dtf); cam.vp *= Math.pow(.9, dtf);
      if (now - cam.idleAt > 1600 && Math.abs(cam.vy) < .002) {
        var target = Math.round(cam.yaw / 6.2832) * 6.2832 + (reduce || t < END ? 0 : .07 * Math.sin(now / 2600));
        cam.yaw += (target - cam.yaw) * .045 * dtf; cam.pitch += (PHI0 - cam.pitch) * .05 * dtf;
      }
    }
    cam.pitch = clamp(cam.pitch, .12, 1.45);

    // shake
    var sh = 0; if (t > FI && t < FI + 520) sh = (1 - (t - FI) / 520) * (firstDone ? 1.2 : 3) * Z;
    if (shook > 0) { sh = Math.max(sh, shook); shook *= Math.pow(.86, dtf); if (shook < .3) shook = 0; }
    if (sh) ctx.translate((Math.random() - .5) * sh, (Math.random() - .5) * sh);

    var sp = P(-Math.PI / 2);
    // meteor
    var flying = t >= FS && t < FI, f = clamp((t - FS) / (FI - FS), 0, 1), fe = Math.pow(f, 2.1);
    startX = side > 0 ? W + 20 : -20; startY = -H * .35;
    var mx = startX + (sp.x - startX) * fe, my = startY + (sp.y - startY) * fe;
    var dir = [sp.x - startX, sp.y - startY], dl = Math.hypot(dir[0], dir[1]); dir = [dir[0] / dl, dir[1] / dl];
    var speed = flying ? 2.4 * Math.pow(f, 1.4) : 0, warp = flying ? 2.6 * Math.pow(clamp((f - .5) / .5, 0, 1), 2) : 0;
    drawStars(t, warp, dir, t - FI, sp);
    if (flying && dtf > 0) for (var j = 0; j < (4 + speed * 14) * dtf; j++) { var back2 = Math.random() * (30 + 90 * speed) * Z, sd = (Math.random() - .5) * (6 * Z + back2 * .22); parts.push({ x: mx - dir[0] * back2 - dir[1] * sd, y: my - dir[1] * back2 + dir[0] * sd, vx: Z * (-dir[0] * (.6 + Math.random() * 2.4)) - dir[1] * sd * .03, vy: Z * (-dir[1] * (.6 + Math.random() * 2.4)) + dir[0] * sd * .03, life: .55 + Math.random() * .45, g: GLYPHS[(Math.random() * GLYPHS.length) | 0] }); }
    drawTrail(dtf);
    if (flying) {
      ctx.globalCompositeOperation = "lighter";
      var len = (60 + 520 * speed) * Z, g = ctx.createLinearGradient(mx, my, mx - dir[0] * len, my - dir[1] * len);
      g.addColorStop(0, "rgba(255,255,255,1)"); g.addColorStop(.25, "rgba(220,228,255,.45)"); g.addColorStop(1, "rgba(220,228,255,0)");
      ctx.strokeStyle = g; ctx.lineWidth = (3 + speed * 1.5) * Z; ctx.lineCap = "round";
      ctx.beginPath(); ctx.moveTo(mx, my); ctx.lineTo(mx - dir[0] * len, my - dir[1] * len); ctx.stroke(); ctx.lineCap = "butt";
      blob(mx, my, (30 + speed * 22) * Z, 1);
      ctx.globalCompositeOperation = "source-over";
    }
    if (!fired && t >= FI) { fired = true; if (FROZEN == null && !reduce) impact(FI, !firstDone); firstDone = true; }

    // ring (shockwave settling into the orbit), HUD ring, labels, star
    var after = t - T_IMPACT;
    var ringK = after <= 0 ? 0 : back(clamp(after / 820, 0, 1)), ringA = clamp(after / 160, 0, 1);
    var hudA = clamp((after - 700) / 900, 0, 1) * .9, spin = reduce ? 0 : now / 26000;
    if (ringK > 0) { hudRing(hudA, spin); ringBand(ringK, ringA, false, RING_W); }
    var grow = after <= 0 ? 0 : back(clamp((after - 40) / 620, 0, 1)), beam = clamp((after - 260) / 520, 0, 1);
    var nScale = .9 + .2 * sp.n;
    if (after > 0) {
      ctx.globalCompositeOperation = "lighter"; blob(sp.x, sp.y, 60 * Z * .7, .55 + .25 * Math.sin(now / 900)); ctx.globalCompositeOperation = "source-over";
      starMark(sp.x, sp.y, grow, ease(beam), nScale);
    }
    if (ringK > 0) ringBand(ringK, ringA, true, RING_W);
    drawSparks(dtf);
    drawImpacts(t);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);

    if (FROZEN != null) link.dataset.ready = "1";
    if (FROZEN == null && visible && !document.hidden) raf = requestAnimationFrame(frame); else raf = 0;
  }
  function simulateTo(t) { // for frozen screenshots: replay particle state roughly
    if (t > T_IMPACT && !sparks.length && t - T_IMPACT < 1400) {
      impact(T_IMPACT, true);
      var steps = Math.round((t - T_IMPACT) / 16.67); for (var i = 0; i < steps; i++) drawSparksSim();
    }
    if (t < T_IMPACT && t > T_START && !parts.length) {
      for (var k = 0; k < 40; k++) { // a trail frozen in place
        var f = clamp((t - T_START - k * 14) / (T_IMPACT - T_START), 0, 1), fe = Math.pow(f, 2.1), sp = P(-Math.PI / 2);
        var x = W + 60 + (sp.x - W - 60) * fe, y = -H * .1 + (sp.y + H * .1) * fe;
        for (var m = 0; m < 4; m++) parts.push({ x: x + (Math.random() - .5) * 14, y: y + (Math.random() - .5) * 14, vx: 0, vy: 0, life: 1 - k / 40, g: GLYPHS[(Math.random() * GLYPHS.length) | 0] });
      }
    }
  }
  function drawSparksSim() { for (var i = 0; i < sparks.length; i++) { var s = sparks[i]; s.x += s.vx; s.y += s.vy; s.vx *= .955; s.vy *= .955; s.life -= .012; } }

  /* wordmark: scramble, then settle */
  function decode() {
    var el = document.getElementById("wordmark"); if (!el) return;
    var final = el.getAttribute("data-text") || el.textContent, set = "!<>-_\\/[]{}=+*^?#01", n = 0, steps = reduce || FROZEN != null ? 1 : 26;
    (function tick() {
      n++; var p = n / steps, out = "";
      for (var i = 0; i < final.length; i++) out += final[i] === " " ? " " : (i / final.length < p ? final[i] : set[(Math.random() * set.length) | 0]);
      el.textContent = out;
      if (n < steps) setTimeout(tick, 34); else el.textContent = final;
    })();
  }

  /* ---------- input ---------- */
  function onDown(e) {
    if (e.target !== cv) return;
    var sp = P(-Math.PI / 2);
    moved = 0; downAt = [e.clientX, e.clientY];
    if (Math.hypot(e.offsetX - sp.x, e.offsetY - sp.y) < 14) { onStar = true; impact(performance.now() - t0, false); shook = 2; return; }
    onStar = false;
    cam.drag = true; cam.lastX = e.clientX; cam.lastY = e.clientY; cam.vy = cam.vp = 0; try { cv.setPointerCapture(e.pointerId); } catch (_) { } cv.classList.add("grab");
  }
  function onMove(e) {
    var r = cv.getBoundingClientRect(); mouse.x = e.clientX - r.left; mouse.y = e.clientY - r.top; mouse.in = true;
    if (!cam.drag) { var sp = P(-Math.PI / 2); cv.style.cursor = Math.hypot(mouse.x - sp.x, mouse.y - sp.y) < 14 ? "pointer" : "grab"; return; }
    moved += Math.abs(e.movementX || 0) + Math.abs(e.movementY || 0);
    var dx = e.clientX - cam.lastX, dy = e.clientY - cam.lastY; cam.lastX = e.clientX; cam.lastY = e.clientY;
    cam.yaw += dx * .03; cam.pitch += dy * .02; cam.vy = dx * .03; cam.vp = dy * .012; cam.idleAt = performance.now();
  }
  var moved = 0, downAt = null, onStar = false;
  link.addEventListener("click", function (e) {     // a drag turns the logo, a click on the star fires it; a plain click goes home
    if (moved > 4 || onStar) { e.preventDefault(); moved = 0; onStar = false; return; }
    if (!e.metaKey && !e.ctrlKey && !e.shiftKey && link.href) { e.preventDefault(); impact(performance.now() - t0, false); var h = link.href; setTimeout(function () { location.href = h; }, 300); }
  });
  function onUp() { if (cam.drag) { cam.drag = false; cam.idleAt = performance.now(); cv.classList.remove("grab"); } }
  cv.addEventListener("pointerdown", onDown); window.addEventListener("pointermove", onMove, { passive: true }); window.addEventListener("pointerup", onUp);
  hero.addEventListener("pointerleave", function () { mouse.in = false; });
  link.addEventListener("keydown", function (e) { // keyboard: arrows turn the mark, Enter fires the star
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") { cam.vy = e.key === "ArrowLeft" ? -.08 : .08; cam.idleAt = performance.now(); e.preventDefault(); }
    if (e.key === "ArrowUp" || e.key === "ArrowDown") { cam.vp = e.key === "ArrowUp" ? -.04 : .04; cam.idleAt = performance.now(); e.preventDefault(); }
    if (e.key === " ") { impact(performance.now() - t0, false); shook = 2; e.preventDefault(); }
  });

  if ("ResizeObserver" in window) new ResizeObserver(function () { resize(); if (FROZEN != null) frame(performance.now()); }).observe(cv); else window.addEventListener("resize", resize);
  if ("IntersectionObserver" in window) new IntersectionObserver(function (es) {
    visible = es[0].isIntersecting; if (visible && FROZEN == null) { cancelAnimationFrame(raf); raf = requestAnimationFrame(frame); }
  }).observe(cv);
  document.addEventListener("visibilitychange", function () { if (!document.hidden && visible && FROZEN == null) { cancelAnimationFrame(raf); raf = requestAnimationFrame(frame); } });
  function go() { resize(); raf = requestAnimationFrame(frame); }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(go); else go();
  }
})();
