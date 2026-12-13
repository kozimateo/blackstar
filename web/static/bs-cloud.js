/* Black Star 3D point-cloud visuals (WebGL). One per tool page, inside <figure class="th" data-cloud="…" data-v="…" data-mode="…">.
   Scenes are built from hundreds of thousands of points, the way a laser or photo scan looks, with a HUD drawn on top.
   Drag to orbit, click to switch the view (sensor colours / depth). Everything is generated in the browser from code;
   nothing is fetched and nothing about the visitor is kept. ?frame=MS freezes one moment (screenshots). */
(function () {
  "use strict";
  var QS = new URLSearchParams(location.search), FROZEN = QS.has("frame") ? +QS.get("frame") : null;
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var MONO = "'IBM Plex Mono', ui-monospace, monospace", TAU = Math.PI * 2;
  function rng(seed) { return function () { seed = (seed + 0x6D2B79F5) | 0; var t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function smooth(t) { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); }
  function hash2(x, y) { var h = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return h - Math.floor(h); }
  function noise(x, y) { var ix = Math.floor(x), iy = Math.floor(y), fx = x - ix, fy = y - iy, u = fx * fx * (3 - 2 * fx), v = fy * fy * (3 - 2 * fy);
    return lerp(lerp(hash2(ix, iy), hash2(ix + 1, iy), u), lerp(hash2(ix, iy + 1), hash2(ix + 1, iy + 1), u), v); }
  function fbm(x, y) { var s = 0, a = .5; for (var i = 0; i < 5; i++) { s += a * noise(x, y); x *= 2.03; y *= 2.03; a *= .5; } return s; }

  /* ------------------------------------------------------------ point buffer ------------------------------------------------------------ */
  function Cloud() { this.p = []; this.c = []; this.s = []; this.k = []; }
  Cloud.prototype.add = function (x, y, z, r, g, b, size, kind) { this.p.push(x, y, z); this.c.push(r, g, b); this.s.push(size || 1); this.k.push(kind || 0); };
  Cloud.prototype.line = function (a, b, n, col, size, jit, r, kind) { for (var i = 0; i <= n; i++) { var t = i / n, j = jit || 0; this.add(lerp(a[0], b[0], t) + (r() - .5) * j, lerp(a[1], b[1], t) + (r() - .5) * j, lerp(a[2], b[2], t) + (r() - .5) * j, col[0], col[1], col[2], size, kind); } };
  Cloud.prototype.count = function () { return this.s.length; };

  /* ------------------------------------------------------------ scene builders ------------------------------------------------------------ */
  var TEAL = function (h) { return [lerp(.10, .55, h), lerp(.30, .95, h), lerp(.55, .90, h)]; };
  var GREY = function (h) { var v = lerp(.35, 1, h); return [v, v, v * 1.02]; };
  var HOT = [1, .55, .32], RED = [1, .22, .3], OK = [.36, .9, .55];

  function building(C, r, x0, z0, w, d, h, col, hot, density) {
    var step = .32 / (density || 1), floors = Math.max(1, Math.round(h / 1.05)), bays = function (len) { return Math.max(1, Math.round(len / 1.3)); };
    function face(ax, az, bx, bz) {
      var len = Math.hypot(bx - ax, bz - az), nU = Math.ceil(len / step), nV = Math.ceil(h / step), nb = bays(len);
      for (var i = 0; i <= nU; i++) for (var j = 0; j <= nV; j++) {
        var u = i / nU, y = j / nV * h, bu = (u * nb) % 1, fv = (y / h * floors) % 1;
        var win = bu > .22 && bu < .78 && fv > .3 && fv < .82, edge = Math.abs(bu - .22) < .04 || Math.abs(bu - .78) < .04 || Math.abs(fv - .3) < .05 || Math.abs(fv - .82) < .05;
        if (win && !edge && r() < .8) continue;
        var lit = hot ? 1 : (edge ? 1 : .55), hh = y / 14;
        var c = hot ? HOT : col(clamp(.25 + hh * .6, 0, 1));
        C.add(lerp(ax, bx, u) + (r() - .5) * .05, y + (r() - .5) * .05, lerp(az, bz, u) + (r() - .5) * .05, c[0] * lit, c[1] * lit, c[2] * lit, edge ? 1.15 : .9);
      }
    }
    face(x0, z0, x0 + w, z0); face(x0 + w, z0, x0 + w, z0 + d); face(x0 + w, z0 + d, x0, z0 + d); face(x0, z0 + d, x0, z0);
    var c2 = hot ? HOT : col(.95);
    for (var a = 0; a <= w; a += step * 1.4) for (var b = 0; b <= d; b += step * 1.4) if (r() < .5) C.add(x0 + a, h, z0 + b, c2[0] * .7, c2[1] * .7, c2[2] * .7, .9);
    for (var e = 0; e <= w; e += step * .6) { C.add(x0 + e, h, z0, c2[0], c2[1], c2[2], 1.3); C.add(x0 + e, h, z0 + d, c2[0], c2[1], c2[2], 1.3); }
    for (var f = 0; f <= d; f += step * .6) { C.add(x0, h, z0 + f, c2[0], c2[1], c2[2], 1.3); C.add(x0 + w, h, z0 + f, c2[0], c2[1], c2[2], 1.3); }
  }
  function tree(C, r, x, z, s, col) { var n = 260 * s; for (var i = 0; i < n; i++) { var a = r() * TAU, u = r() * 2 - 1, rr = Math.cbrt(r()) * 1.1 * s, q = Math.sqrt(1 - u * u); var c = col(.35 + r() * .3);
    C.add(x + Math.cos(a) * q * rr, 1.6 * s + u * rr * .9, z + Math.sin(a) * q * rr, c[0] * .8, c[1] * .9, c[2] * .8, .9); } for (var j = 0; j < 20; j++) C.add(x, j / 20 * 1.6 * s, z, .3, .3, .3, .8); }
  function vehicle(C, r, x, z, ang, len, col) { // a car sampled as a point shell: body, cabin, wheels
    var ca = Math.cos(ang), sa = Math.sin(ang), W = len * .42;
    function put(u, y, v, c, s) { C.add(x + u * ca - v * sa, y, z + u * sa + v * ca, c[0], c[1], c[2], s); }
    for (var i = 0; i < 520; i++) { var u = (r() - .5) * len, v = (r() - .5) * W, top = .55 + (Math.abs(u) < len * .22 ? .45 : 0) * (1 - Math.pow(Math.abs(u) / (len * .3), 4));
      var face = r(); if (face < .4) put(u, r() * top, (r() < .5 ? -.5 : .5) * W, col, .9); else if (face < .75) put(u, top, v, col, 1); else put((r() < .5 ? -.5 : .5) * len, r() * .55, v, col, 1); }
    [[-.32, -.5], [.32, -.5], [-.32, .5], [.32, .5]].forEach(function (wv) { for (var k = 0; k < 24; k++) { var a = k / 24 * TAU; put(wv[0] * len + Math.cos(a) * .16, .16 + Math.sin(a) * .16, wv[1] * W, [.85, .85, .9], 1.1); } });
  }

  var BUILD = {};
  BUILD.city = function (v, r) {
    var C = new Cloud(), col = TEAL, anchors = [], N = 7, cell = 7.5, half = N * cell / 2, hot = { property: [1, 0], place: [0, 1], risk: [2, -1] }[v] || [0, 0];
    for (var gx = 0; gx < N; gx++) for (var gz = 0; gz < N; gz++) {
      var bx = -half + gx * cell + 1.4, bz = -half + gz * cell + 1.4, ix = gx - 3, iz = gz - 3, park = (ix === -2 && iz === 2) || (ix === 3 && iz === -3);
      if (park) { for (var t = 0; t < 7; t++) tree(C, r, bx + r() * 4.5, bz + r() * 4.5, .8 + r() * .5, function (h) { return [.25, .55 + h * .3, .4]; }); continue; }
      var nb = 1 + (r() < .55 ? 1 : 0) + (r() < .3 ? 1 : 0), dist = Math.hypot(ix, iz);
      for (var b = 0; b < nb; b++) {
        var w = nb === 1 ? 4.7 : 2 + r() * 1.6, d = nb === 1 ? 4.7 : 2 + r() * 2.4, x = bx + (nb === 1 ? 0 : (b % 2) * (4.7 - w)), z = bz + (nb === 1 ? 0 : (b > 1 ? 4.7 - d : 0));
        var h = (2.5 + r() * r() * 13) * (1.25 - dist * .12), isHot = ix === hot[0] && iz === hot[1] && b === 0;
        if (isHot) h = Math.max(h, 8);
        building(C, r, x, z, w, d, h, col, isHot, 1);
        if (isHot) anchors.push({ p: [x + w / 2, h + .5, z + d / 2], hot: true });
      }
    }
    for (var i = -half; i <= half; i += .35) for (var j = 0; j <= N; j++) { // streets: kerbs, lane dashes
      var o = -half + j * cell; [[i, .0, o + .35], [i, 0, o + 1.05], [o + .35, 0, i], [o + 1.05, 0, i]].forEach(function (q) { C.add(q[0], 0, q[2], .25, .45, .55, .8); });
      if ((i * 2 | 0) % 3 === 0) { C.add(i, 0, o + .7, .9, .9, .75, 1); C.add(o + .7, 0, i, .9, .9, .75, 1); } }
    for (var k = 0; k < 60000; k++) { var gx2 = (r() - .5) * 2 * half, gz2 = (r() - .5) * 2 * half; C.add(gx2, 0, gz2, .09, .16, .22, .7); }
    for (var q = 0; q < 26; q++) { var lane = Math.floor(r() * N) , along = (r() - .5) * 2 * half, horiz = r() < .5, o2 = -half + lane * cell + .7; vehicle(C, r, horiz ? along : o2, horiz ? o2 : along, horiz ? 0 : Math.PI / 2, 1.1, [.92, .92, .98]); }
    var path = []; for (var s2 = 0; s2 <= 140; s2++) { var a = s2 / 140 * TAU * .85; path.push([Math.cos(a) * 15 + Math.sin(a * 2) * 4, 16 + Math.sin(a * 3) * 2, Math.sin(a) * 13]); }
    return { cloud: C, anchors: anchors, path: path, target: [0, 3, 0], dist: 52, pitch: .62, extent: half };
  };
  BUILD.terrain = function (v, r) {
    var C = new Cloud(), anchors = [], W = 60, D = 40, step = .2, col = v === "plume" ? GREY : TEAL;
    function H(x, z) { return fbm(x * .04 + 3, z * .04 + 7) * 7 - 3.5 + (v === "site" && Math.abs(x) < 4.2 && Math.abs(z) < 3 ? -1.2 : 0); }
    var plots = [], pr = rng(77); for (var i = 0; i < 14; i++) plots.push({ x: (pr() - .5) * W * .9, z: (pr() - .5) * D * .9, a: pr() * Math.PI, w: 6 + pr() * 6 });
    for (var x = -W / 2; x <= W / 2; x += step) for (var z = -D / 2; z <= D / 2; z += step) {
      if (r() < .45) continue;
      var y = H(x, z), pl = plots[(Math.floor((x + 40) / 9) * 7 + Math.floor((z + 40) / 8)) % plots.length], fur = .5 + .5 * Math.sin((x * Math.cos(pl.a) + z * Math.sin(pl.a)) * 6);
      var c = col(clamp((y + 3.5) / 7, 0, 1)), b = .35 + .45 * fur;
      C.add(x + (r() - .5) * step, y, z + (r() - .5) * step, c[0] * b, c[1] * b, c[2] * b, .85);
    }
    for (var gx = -W / 2; gx <= W / 2; gx += 9) for (var zz = -D / 2; zz <= D / 2; zz += .12) C.add(gx, H(gx, zz) + .05, zz, .4, .55, .6, .9); // field boundaries
    for (var gz = -D / 2; gz <= D / 2; gz += 8) for (var xx = -W / 2; xx <= W / 2; xx += .12) C.add(xx, H(xx, gz) + .05, gz, .4, .55, .6, .9);
    for (var t = 0; t < 1200; t++) { var rx = -W / 2 + t / 1200 * W, rz = Math.sin(rx * .08) * 9 - 3; [-.5, .5].forEach(function (o) { C.add(rx, H(rx, rz + o) + .05, rz + o, .85, .85, .8, 1.1); }); }
    for (var tr = 0; tr < 90; tr++) { var tx = (r() - .5) * W, tz = (r() - .5) * D; tree(C, r, tx, tz, .6 + r() * .4, function (h) { var c = col(.4 + h * .3); return [c[0] * .7, c[1], c[2] * .7]; }); }
    for (var bb = 0; bb < 14; bb++) { var bx = (r() - .5) * W * .85, bz = (r() - .5) * D * .85; building(C, r, bx, bz, 1.5 + r() * 2, 1.2 + r() * 1.5, 1 + r() * 2.5, col, false, 1.4); }
    if (v === "plot") { var px = 8, pz = 4, pw = 7, pd = 5; // the watched plot, outlined, with new construction inside
      for (var e = 0; e <= 1; e += .004) [[px + e * pw, pz], [px + pw, pz + e * pd], [px + pw - e * pw, pz + pd], [px, pz + pd - e * pd]].forEach(function (q) { C.add(q[0], H(q[0], q[1]) + .1, q[1], HOT[0], HOT[1], HOT[2], 1.3); });
      building(C, r, px + 2, pz + 1.5, 3, 2, 1.6, col, true, 1.6); anchors.push({ p: [px + pw / 2, H(px, pz) + 2.5, pz + pd / 2], hot: true }); }
    if (v === "site") { // excavation, rebar grid, a lattice crane, spoil heaps
      for (var ex = -4; ex <= 4; ex += .5) for (var ez = -2.8; ez <= 2.8; ez += .08) { C.add(ex, -1.1, ez, .9, .9, .85, 1); }
      for (var ez2 = -2.8; ez2 <= 2.8; ez2 += .5) for (var ex2 = -4; ex2 <= 4; ex2 += .08) C.add(ex2, -1.1, ez2, .9, .9, .85, 1);
      for (var cy = 0; cy <= 14; cy += .05) [[5, 3], [5.6, 3], [5, 3.6], [5.6, 3.6]].forEach(function (q) { C.add(q[0], cy, q[1], 1, .95, .7, 1); });
      for (var cx = -7; cx <= 8; cx += .05) { C.add(cx, 14, 3.3, 1, .95, .7, 1.1); C.add(cx, 14.6, 3.3, 1, .95, .7, .9); if (Math.abs((cx * 2) % 1) < .06) C.line([cx, 14, 3.3], [cx + .5, 14.6, 3.3], 12, [1, .95, .7], .8, 0, r); }
      for (var s = 0; s < 3; s++) { var hx = -8 + s * 3, hz = -5; for (var k = 0; k < 2500; k++) { var a2 = r() * TAU, rr = Math.sqrt(r()) * 1.8; C.add(hx + Math.cos(a2) * rr, H(hx, hz) + (1.8 - rr) * .9, hz + Math.sin(a2) * rr, .75, .7, .6, .9); } }
      anchors.push({ p: [0, 1, 0], hot: true }, { p: [5.3, 14.5, 3.3] }, { p: [-5, 1.5, -5] }); }
    if (v === "plume") { // tanks, and the plume drifting downwind (animated in the shader)
      [[-3, -2], [-3, 2], [3, 0]].forEach(function (q) { for (var a3 = 0; a3 < TAU; a3 += .02) for (var yy = 0; yy < 2.4; yy += .15) C.add(q[0] + Math.cos(a3) * 1.6, H(q[0], q[1]) + yy, q[1] + Math.sin(a3) * 1.6, .95, .95, .95, 1); });
      for (var m = 0; m < 26000; m++) C.add(1, H(1, 0) + 2, 0, 1, .98, .95, r(), 1);
      anchors.push({ p: [1, H(1, 0) + 3, 0], hot: true }, { p: [12, 9, -4] }); }
    return { cloud: C, anchors: anchors, path: null, target: [0, 0, 0], dist: 42, pitch: .78, extent: 30 };
  };
  BUILD.globe = function (v, r) {
    var C = new Cloud(), anchors = [], R = 10, N = 90000, g = Math.PI * (3 - Math.sqrt(5));
    for (var i = 0; i < N; i++) { var y = 1 - (i / (N - 1)) * 2, rr = Math.sqrt(1 - y * y), th = g * i, x = Math.cos(th) * rr, z = Math.sin(th) * rr;
      var lat = Math.asin(y), lon = Math.atan2(z, x), land = fbm(lon * 1.6 + 5, lat * 2.2 + 3) > .52;
      if (!land && r() < .7) continue;
      var c = land ? [.55, .8, .95] : [.08, .16, .28]; C.add(x * R, y * R, z * R, c[0], c[1], c[2], land ? 1 : .8); }
    for (var k = 0; k < 3; k++) { var inc = [.9, 1.35, .45][k], ra = [.2, 1.4, 2.6][k]; for (var a = 0; a < TAU; a += .004) { var px = Math.cos(a) * R * 1.35, pz = Math.sin(a) * R * 1.35, py = pz * Math.sin(inc), pz2 = pz * Math.cos(inc);
      C.add(px * Math.cos(ra) - pz2 * Math.sin(ra), py, px * Math.sin(ra) + pz2 * Math.cos(ra), .6, .65, .75, .7); } }
    [[38, 23, RED], [52, 5, [1, .85, .4]], [35, -118, HOT], [-6, 107, [.5, .7, 1]], [28, 84, RED]].forEach(function (pn) { var la = pn[0] * Math.PI / 180, lo = pn[1] * Math.PI / 180;
      var x = Math.cos(la) * Math.cos(lo), y = Math.sin(la), z = Math.cos(la) * Math.sin(lo); for (var h = 0; h < 3; h += .03) C.add(x * (R + h), y * (R + h), z * (R + h), pn[2][0], pn[2][1], pn[2][2], 1.2); anchors.push({ p: [x * (R + 3), y * (R + 3), z * (R + 3)], hot: pn[2] === RED }); });
    for (var s = 0; s < 6000; s++) { var u = r() * 2 - 1, a2 = r() * TAU, q = Math.sqrt(1 - u * u), d = 60 + r() * 40; C.add(q * Math.cos(a2) * d, u * d, q * Math.sin(a2) * d, .8, .8, .85, .6 + r()); }
    return { cloud: C, anchors: anchors, path: null, target: [0, 0, 0], dist: 34, pitch: .3, extent: 14, spin: true };
  };
  BUILD.sky = function (v, r) {
    var C = new Cloud(), N = 140000;
    for (var i = 0; i < N; i++) { var arm = i % 2, d = Math.pow(r(), 1.6) * 30, a = arm * Math.PI + d * .42 + (r() - .5) * (.5 + d * .02), th = (r() - .5) * (1.6 - d * .03);
      var x = Math.cos(a) * d + (r() - .5) * 2, z = Math.sin(a) * d + (r() - .5) * 2, y = th * (1 + (30 - d) * .05);
      var core = Math.exp(-d / 5), c = [lerp(.45, 1, core) + .1 * r(), lerp(.55, .85, core), lerp(1, .6, core)]; C.add(x * 1.6 - 55, y * 1.6 + 22, z * 1.6 - 95, c[0], c[1], c[2], 1 + r() * .9, 3); }
    for (var s = 0; s < 9000; s++) { var u = r() * 2 - 1, a2 = r() * TAU, q = Math.sqrt(1 - u * u), dd = 90 + r() * 40; C.add(q * Math.cos(a2) * dd, u * dd, q * Math.sin(a2) * dd, .85, .85, .9, .6 + r() * 1.2, 2); }
    for (var k = 0; k < 9000; k++) { var u2 = r() * 2 - 1, a3 = r() * TAU, q2 = Math.sqrt(1 - u2 * u2), rr = 3 * Math.cbrt(r()); C.add(q2 * Math.cos(a3) * rr, u2 * rr, q2 * Math.sin(a3) * rr, 1, .93, .78, 1.3); }
    for (var o = 0; o < TAU; o += .006) C.add(Math.cos(o) * 9, 0, Math.sin(o) * 9, .55, .6, .7, .7);
    for (var p = 0; p < 2600; p++) { var u3 = r() * 2 - 1, a4 = r() * TAU, q3 = Math.sqrt(1 - u3 * u3); C.add(q3 * Math.cos(a4) * .7, u3 * .7, q3 * Math.sin(a4) * .7, .25, .35, .5, 1.1, 5); }
    return { cloud: C, anchors: [{ p: [0, 3.5, 0] }], path: null, target: [0, 0, 0], dist: 24, pitch: .2, extent: 12 };
  };
  var NETS = {
    company: { hub: "EXAMPLE TRADING SA", nodes: ["BUSINESS REGISTER", "OFFICER (PUBLIC ROLE)", "PARENT COMPANY", "WEBSITE", "PUBLIC CONTRACTS", "OFFSHORE LEAKS", "SANCTIONS LIST"], flag: 6, note: "NAME MATCH: CHECK BEFORE TRUSTING" },
    infra: { hub: "example-news.eu", nodes: ["ANALYTICS ID", "AD ACCOUNT", "TLS CERTIFICATE", "NAME SERVER", "SHARED SERVER", "example-daily.eu", "example-wire.net"], flag: 5, note: "SAME OPERATOR: 4 SHARED IDS" },
    media: { hub: "EXAMPLE MEDIA SA", nodes: ["OUTLET: DAILY", "OUTLET: TV", "HOLDING CO.", "STATE ADVERTISING", "PUBLIC CONTRACTS", "OFFICIAL (PUBLIC ROLE)", "REGISTRY FILING"], flag: 3, note: "STATE ADS EUR 2.4M  EXAMPLE" },
    crypto: { hub: "bc1q…example", nodes: ["HOP 1", "HOP 2", "MIXER", "EXCHANGE", "SANCTIONED ADDRESS", "SCAM REPORT", "HOP 3"], flag: 4, note: "2 HOPS FROM A SANCTIONED ADDRESS" },
    search: { hub: "YOUR SEARCH", nodes: ["ORGANISATIONS", "PUBLIC OFFICIALS", "PLACES", "WEBSITES", "SHIPS", "WALLETS", "DOCUMENTS"], flag: -1 }
  };
  BUILD.network = function (v, r) {
    var cfg = NETS[v] || NETS.company, C = new Cloud(), anchors = [], pos = [[0, 0, 0]];
    cfg.nodes.forEach(function (n, i) { var y = 1 - (i + .5) / cfg.nodes.length * 2, rr = Math.sqrt(1 - y * y), th = i * 2.4; pos.push([Math.cos(th) * rr * 12, y * 7, Math.sin(th) * rr * 12]); });
    pos.forEach(function (p, i) { var flag = i - 1 === cfg.flag, n = i === 0 ? 7000 : 3200, sp = i === 0 ? 1.6 : 1.05, c = flag ? RED : i === 0 ? [1, 1, 1] : [.6, .85, 1];
      for (var k = 0; k < n; k++) { var u = r() * 2 - 1, a = r() * TAU, q = Math.sqrt(1 - u * u), d = sp * Math.pow(r(), 2.2); C.add(p[0] + q * Math.cos(a) * d, p[1] + u * d, p[2] + q * Math.sin(a) * d, c[0], c[1], c[2], .8 + (1 - d / sp) * .8); }
      for (var m = 0; m < 3; m++) { var sx = p[0] + (r() - .5) * 9, sy = p[1] + (r() - .5) * 6, sz = p[2] + (r() - .5) * 9; if (i) { C.line(p, [sx, sy, sz], 120, [.4, .5, .6], .6, .08, r); for (var k2 = 0; k2 < 500; k2++) { var d2 = .5 * Math.pow(r(), 2); C.add(sx + (r() - .5) * d2 * 2, sy + (r() - .5) * d2 * 2, sz + (r() - .5) * d2 * 2, .5, .65, .8, .8); } } }
      anchors.push({ p: [p[0], p[1] + (i ? 1.4 : 2.2), p[2]], label: i ? cfg.nodes[i - 1] : cfg.hub, hot: flag, hub: i === 0 });
      if (i) { var flagEdge = flag, mid = [(p[0]) * .5, p[1] * .5 + 3, p[2] * .5]; for (var e = 0; e <= 1; e += .002) { var a1 = lerp(0, mid[0], e), b1 = lerp(mid[0], p[0], e); var x = lerp(a1, b1, e), y = lerp(lerp(0, mid[1], e), lerp(mid[1], p[1], e), e), z = lerp(lerp(0, mid[2], e), lerp(mid[2], p[2], e), e); var c2 = flagEdge ? RED : [.75, .85, 1]; C.add(x, y, z, c2[0], c2[1], c2[2], .9, 4); } } });
    for (var s = 0; s < 5000; s++) C.add((r() - .5) * 70, (r() - .5) * 40, (r() - .5) * 70, .5, .55, .6, .5 + r() * .6, 2);
    return { cloud: C, anchors: anchors, path: null, target: [0, 0, 0], dist: 27, pitch: .35, extent: 14, spin: true, cfg: cfg };
  };

  /* ------------------------------------------------------------ WebGL ------------------------------------------------------------ */
  var VS = [
    "attribute vec3 p; attribute vec3 c; attribute float s; attribute float k;",
    "uniform mat4 M; uniform float t, sc, mode, near, far; uniform vec3 tint; varying vec3 vc; varying float va;",
    "vec3 turbo(float x){ x=clamp(x,0.,1.); return clamp(vec3(.13572138+x*(4.6153926+x*(-42.66032258+x*(132.13108234+x*(-152.94239396+x*59.28637943)))), .09140261+x*(2.19418839+x*(4.84296658+x*(-14.18503333+x*(4.27729857+x*2.82956604)))), .1066733+x*(12.64194608+x*(-60.58204836+x*(110.36276771+x*(-89.90310912+x*27.34824973))))),0.,1.); }",
    "void main(){ vec3 q=p; float a=1.;",
    " if(k>.5&&k<1.5){ float f=fract(t*.06+s*13.7); float h=fract(s*91.3)-.5, h2=fract(s*57.1)-.5; q+=vec3(f*22.+h*f*8., f*f*9.+h2*2.*f, h*f*10.+sin(f*9.+s*40.)*1.5); a=(1.-f)*.55; }",
    " if(k>1.5&&k<2.5){ a=.55+.45*sin(t*1.3+s*80.); }",
    " if(k>2.5&&k<3.5){ vec3 r=q-vec3(-55.,22.,-95.); float d=length(r.xz); float w=t*.02/(.4+d*.05); float cs=cos(w), sn=sin(w); r.xz=mat2(cs,-sn,sn,cs)*r.xz; q=r+vec3(-55.,22.,-95.); }",
    " if(k>3.5&&k<4.5){ a=.25+.75*pow(fract(s*40.-t*.35),6.); }",
    " if(k>4.5&&k<5.5){ float o=t*.7; q.xz+=vec2(cos(o),sin(o))*9.; }",
    " vec4 g=M*vec4(q,1.); gl_Position=g; gl_PointSize=max(1.,s*sc/g.w);",
    " float dz=clamp((g.w-near)/(far-near),0.,1.); vec3 col=c;",
    " if(mode>.5&&mode<1.5){ float l=dot(c,vec3(.33)); col=vec3(.35,1.,.55)*l*1.5; }",
    " if(mode>1.5&&mode<2.5){ float l=dot(c,vec3(.33)); col=vec3(l*1.3); }",
    " if(mode>2.5){ col=turbo(1.-dz)*.9; }",
    " vc=col*tint; va=a*(1.-dz*.55); }"].join("\n");
  var FS = "precision mediump float; varying vec3 vc; varying float va; void main(){ vec2 d=gl_PointCoord-.5; float r=dot(d,d); if(r>.25) discard; gl_FragColor=vec4(vc*va*(1.-r*3.2),1.); }";
  function sh(gl, type, src) { var s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; }
  function mat(out, fov, asp, n, f, eye, tgt) {
    var F = 1 / Math.tan(fov / 2), zx = eye[0] - tgt[0], zy = eye[1] - tgt[1], zz = eye[2] - tgt[2], zl = Math.hypot(zx, zy, zz); zx /= zl; zy /= zl; zz /= zl;
    var xx = zz, xz = -zx, xl = Math.hypot(xx, xz) || 1; xx /= xl; xz /= xl; var yx = zy * xz, yy = zz * xx - zx * xz, yz = -zy * xx;
    var V = [xx, yx, zx, 0, 0, yy, zy, 0, xz, yz, zz, 0, -(xx * eye[0] + xz * eye[2]), -(yx * eye[0] + yy * eye[1] + yz * eye[2]), -(zx * eye[0] + zy * eye[1] + zz * eye[2]), 1];
    var P = [F / asp, 0, 0, 0, 0, F, 0, 0, 0, 0, (f + n) / (n - f), -1, 0, 0, 2 * f * n / (n - f), 0];
    for (var i = 0; i < 4; i++) for (var j = 0; j < 4; j++) { var s = 0; for (var k = 0; k < 4; k++) s += P[k * 4 + j] * V[i * 4 + k]; out[i * 4 + j] = s; }
    return out;
  }

  /* ------------------------------------------------------------ host ------------------------------------------------------------ */
  var LABELS = {
    city: { property: [["TITLE: 14 EXAMPLE STREET", "OWNER: EXAMPLE HOLDINGS LTD (BVI)", "BENEFICIAL OWNER: NOT DECLARED"]], place: [["PROJECT EUR 1.2M (PUBLIC)", "PERMIT 2291 · 2023", "NIGHT LIGHTS +18%"]], risk: [["BUYER 47 · RISK 0.71", "3 SINGLE-BID AWARDS", "NEXT 90 DAYS"]] },
    terrain: { plot: [["PLOT 1185 · NEW STRUCTURE", "SEEN ON 2 PASSES"]], site: [["WORKS SITE 7741 · 3 PHOTOS AGREE"], ["CRANE"], ["SPOIL HEAPS"]], plume: [["FACILITY · TARGET NET ZERO 2030"], ["CH4 PLUME 1,240 KG/H  EXAMPLE"]] },
    globe: { "": [["QUAKE M4.8"], ["RAIL STRIKE"], ["FIRE"], ["FLOOD WARNING"], ["QUAKE M5.1"]] },
    sky: { "": [["HOST STAR · TIC 307210830  EXAMPLE"]] }
  };
  var TITLES = { city: { property: "OFFSHORE PROPERTY  POINT SCAN", place: "PLACE TIME MACHINE  POINT SCAN", risk: "RISK FORECAST  CITY SCAN" }, terrain: { plot: "UAV-02  PLOT SCAN", site: "UAV-02  WORKS SITE SCAN", plume: "UAV-02  THERMAL  PLUME" }, globe: { "": "WATCH  LIVE FEEDS" }, sky: { "": "SKY SWEEP  TRANSIT" }, network: {} };
  var MODES = { city: ["DAY", "NIGHT VISION", "DEPTH"], terrain: ["DAY", "NIGHT VISION", "THERMAL", "DEPTH"], globe: ["DAY", "DEPTH"], sky: ["VISIBLE", "DEPTH"], network: ["GRAPH", "DEPTH"] };
  var MODEIDX = { "DAY": 0, "VISIBLE": 0, "GRAPH": 0, "NIGHT VISION": 1, "THERMAL": 2, "DEPTH": 3 };

  function Host(fig) {
    var self = this; this.fig = fig; this.kind = fig.getAttribute("data-cloud"); this.v = fig.getAttribute("data-v") || "";
    this.cv = fig.querySelector("canvas"); this.ov = document.createElement("canvas"); this.ov.className = "ov"; fig.insertBefore(this.ov, this.cv.nextSibling);
    var gl = this.cv.getContext("webgl", { antialias: false, alpha: false, preserveDrawingBuffer: FROZEN != null, premultipliedAlpha: false });
    if (!gl) throw new Error("no webgl"); this.gl = gl; this.o = this.ov.getContext("2d");
    var S = BUILD[this.kind](this.v, rng(1234 + this.v.length * 97)); this.S = S; this.n = S.cloud.count();
    var pr = gl.createProgram(); gl.attachShader(pr, sh(gl, gl.VERTEX_SHADER, VS)); gl.attachShader(pr, sh(gl, gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr); gl.useProgram(pr); this.pr = pr;
    function buf(name, arr, size) { var b = gl.createBuffer(), loc = gl.getAttribLocation(pr, name); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(arr), gl.STATIC_DRAW); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 0, 0); }
    buf("p", S.cloud.p, 3); buf("c", S.cloud.c, 3); buf("s", S.cloud.s, 1); buf("k", S.cloud.k, 1);
    S.cloud = null;
    this.u = {}; ["M", "t", "sc", "mode", "near", "far", "tint"].forEach(function (k) { self.u[k] = gl.getUniformLocation(pr, k); });
    gl.disable(gl.DEPTH_TEST); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
    this.yaw = .6; this.pitch = S.pitch; this.dist = S.dist; this.vy = 0; this.M = new Float32Array(16);
    var modes = MODES[this.kind]; this.modes = modes; var start = fig.getAttribute("data-mode"); this.mi = start === "nv" ? 1 : start === "thermal" ? Math.max(0, modes.indexOf("THERMAL")) : 0;
    this.m = { x: 0, y: 0, in: false, down: false, lx: 0, ly: 0, moved: 0 }; this.t0 = performance.now(); this.visible = true; this.binary = false; this.flash = -1e9;
    this.ov.addEventListener("pointerdown", function (e) { self.m.down = true; self.m.moved = 0; self.m.lx = e.clientX; self.m.ly = e.clientY; try { self.ov.setPointerCapture(e.pointerId); } catch (_) { } });
    this.ov.addEventListener("pointermove", function (e) { var r = self.ov.getBoundingClientRect(); self.m.x = e.clientX - r.left; self.m.y = e.clientY - r.top; self.m.in = true;
      if (self.m.down) { var dx = e.clientX - self.m.lx, dy = e.clientY - self.m.ly; self.m.moved += Math.abs(dx) + Math.abs(dy); self.yaw += dx * .008; self.vy = dx * .008; self.pitch = clamp(self.pitch + dy * .005, .05, 1.45); self.m.lx = e.clientX; self.m.ly = e.clientY; self.idle = performance.now(); } });
    this.ov.addEventListener("pointerup", function () { if (self.m.down && self.m.moved < 6) self.toggle(); self.m.down = false; });
    this.ov.addEventListener("pointerleave", function () { self.m.in = false; self.m.down = false; });
    this.ov.tabIndex = 0; this.ov.setAttribute("aria-label", this.cv.getAttribute("aria-label") || "Interactive 3D illustration");
    this.ov.addEventListener("keydown", function (e) { if (e.key === "ArrowLeft") self.vy = -.05; else if (e.key === "ArrowRight") self.vy = .05; else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); self.toggle(); } });
    this.cv.removeAttribute("tabindex");
  }
  Host.prototype.toggle = function () { if (this.kind === "sky" && this.mi === 0 && !this.binary) { this.binary = true; this.flash = this.now(); return; } this.binary = false; this.mi = (this.mi + 1) % this.modes.length; this.flash = this.now(); };
  Host.prototype.now = function () { return FROZEN != null ? FROZEN : reduce ? 3000 : performance.now() - this.t0; };
  Host.prototype.size = function () { var dpr = Math.min(2, devicePixelRatio || 1), w = this.fig.clientWidth, h = this.cv.clientHeight || 330;
    if (this.W !== w || this.H !== h) { this.W = w; this.H = h; this.dpr = dpr; this.cv.width = Math.round(w * dpr); this.cv.height = Math.round(h * dpr); this.ov.width = this.cv.width; this.ov.height = this.cv.height; } };
  Host.prototype.project = function (p) { var M = this.M, x = M[0] * p[0] + M[4] * p[1] + M[8] * p[2] + M[12], y = M[1] * p[0] + M[5] * p[1] + M[9] * p[2] + M[13], w = M[3] * p[0] + M[7] * p[1] + M[11] * p[2] + M[15];
    return w <= .1 ? null : [(x / w * .5 + .5) * this.W, (1 - (y / w * .5 + .5)) * this.H, w]; };
  Host.prototype.draw = function () {
    this.size(); var gl = this.gl, t = this.now(), S = this.S, W = this.W, H = this.H;
    if (!this.m.down) { this.yaw += (S.spin || this.kind !== "sky" ? (reduce ? 0 : .0016) : .0008) + this.vy; this.vy *= .94; }
    if (FROZEN != null) this.yaw = .6 + FROZEN / 9000;
    var eye = [S.target[0] + Math.cos(this.pitch) * Math.sin(this.yaw) * this.dist, S.target[1] + Math.sin(this.pitch) * this.dist, S.target[2] + Math.cos(this.pitch) * Math.cos(this.yaw) * this.dist];
    var near = Math.max(1, this.dist - S.extent * 1.6), far = this.dist + S.extent * 1.6;
    mat(this.M, .9, W / H, .5, 400, eye, S.target);
    gl.viewport(0, 0, this.cv.width, this.cv.height); gl.clearColor(.018, .018, .024, 1); gl.clear(gl.COLOR_BUFFER_BIT);
    var mode = MODEIDX[this.modes[this.mi]] || 0, tint = this.kind === "sky" && this.binary ? [1, .85, .75] : [1, 1, 1];
    gl.uniformMatrix4fv(this.u.M, false, this.M); gl.uniform1f(this.u.t, t / 1000); gl.uniform1f(this.u.sc, H * this.dpr * .055); gl.uniform1f(this.u.mode, mode);
    gl.uniform1f(this.u.near, near); gl.uniform1f(this.u.far, far); gl.uniform3fv(this.u.tint, tint);
    gl.drawArrays(gl.POINTS, 0, this.n);
    // depth inset, the way scanning rigs show it
    if (W > 640 && mode !== 3 && this.kind !== "sky") { var iw = Math.round(W * .2), ih = Math.round(iw * .62), ix = W - iw - 22, iy = H - ih - 40, d = this.dpr;
      gl.enable(gl.SCISSOR_TEST); gl.scissor(ix * d, (H - iy - ih) * d, iw * d, ih * d); gl.viewport(ix * d, (H - iy - ih) * d, iw * d, ih * d); gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT);
      var M2 = mat(new Float32Array(16), .9, iw / ih, .5, 400, eye, S.target); gl.uniformMatrix4fv(this.u.M, false, M2); gl.uniform1f(this.u.mode, 3); gl.uniform1f(this.u.sc, ih * d * .1); gl.drawArrays(gl.POINTS, 0, this.n); gl.disable(gl.SCISSOR_TEST); this.inset = [ix, iy, iw, ih]; } else this.inset = null;
    this.overlay(t, mode);
  };
  Host.prototype.overlay = function (t, mode) {
    var o = this.o, W = this.W, H = this.H, S = this.S, self = this, fg = mode === 1 ? "178,255,206" : "236,236,237";
    o.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); o.clearRect(0, 0, W, H);
    function txt(s, x, y, c, size, align, w) { o.font = (w || 400) + " " + (size || 10) + "px " + MONO; o.textAlign = align || "left"; o.textBaseline = "middle"; o.fillStyle = c; if ("letterSpacing" in o) o.letterSpacing = (size || 10) * .08 + "px"; o.fillText(s, x, y); var m = o.measureText(s).width; if ("letterSpacing" in o) o.letterSpacing = "0px"; return m; }
    function tag(x, y, s, c, right) { o.font = "500 9.5px " + MONO; if ("letterSpacing" in o) o.letterSpacing = ".76px"; var w = o.measureText(s).width + 10; if ("letterSpacing" in o) o.letterSpacing = "0px"; var bx = right ? x - w : x; o.fillStyle = "rgba(3,3,5,.78)"; o.fillRect(bx, y - 8, w, 16); o.strokeStyle = c; o.lineWidth = 1; o.strokeRect(bx + .5, y - 7.5, w - 1, 15); txt(s, bx + 5, y + .5, c, 9.5, "left", 500); return w; }
    function decode(s, p) { if (p >= 1) return s; var set = "#%&*+=/<>01", out = ""; for (var i = 0; i < s.length; i++) out += s[i] === " " ? " " : i / s.length < p ? s[i] : set[(i * 7 + (t / 60 | 0)) % set.length]; return out; }
    function brk(x, y, w, h, l, c, lw) { o.strokeStyle = c; o.lineWidth = lw || 1.4; o.beginPath(); o.moveTo(x, y + l); o.lineTo(x, y); o.lineTo(x + l, y); o.moveTo(x + w - l, y); o.lineTo(x + w, y); o.lineTo(x + w, y + l); o.moveTo(x + w, y + h - l); o.lineTo(x + w, y + h); o.lineTo(x + w - l, y + h); o.moveTo(x + l, y + h); o.lineTo(x, y + h); o.lineTo(x, y + h - l); o.stroke(); }
    // drone trajectory (red), with the drone
    if (S.path) { o.strokeStyle = "rgba(255,80,70,.9)"; o.lineWidth = 1.4; o.beginPath(); var first = true, head = Math.floor((t / 120) % S.path.length);
      for (var i = 0; i <= head; i++) { var q = this.project(S.path[i]); if (!q) { first = true; continue; } if (first) { o.moveTo(q[0], q[1]); first = false; } else o.lineTo(q[0], q[1]); } o.stroke();
      var hp = this.project(S.path[head]); if (hp) { o.strokeStyle = "rgba(255,255,255,.95)"; o.strokeRect(hp[0] - 6, hp[1] - 4, 12, 8); o.beginPath(); o.moveTo(hp[0] - 10, hp[1] - 6); o.lineTo(hp[0] + 10, hp[1] + 6); o.moveTo(hp[0] + 10, hp[1] - 6); o.lineTo(hp[0] - 10, hp[1] + 6); o.stroke(); txt("UAV-02", hp[0] + 12, hp[1] - 10, "rgba(255,255,255,.9)", 9); } }
    // labels on leader lines
    var labs = (LABELS[this.kind] || {})[this.v] || (LABELS[this.kind] || {})[""] || [], placed = [];
    S.anchors.forEach(function (a, i) {
      var q = self.project(a.p); if (!q || q[0] < 0 || q[0] > W || q[1] < 0 || q[1] > H) return;
      var lines = a.label ? [a.label] : (labs[i] || []); if (!lines.length) return;
      if (W < 640 && !a.hot && !a.hub) return;
      var appear = clamp((t - 500 - i * 250) / 700, 0, 1); if (appear <= 0) return;
      var right = q[0] < W * .62, lx = q[0] + (right ? 46 : -46), ly = q[1] - 30;
      for (var k = 0; k < 8 && placed.some(function (p) { return Math.abs(p[1] - ly) < 18 * Math.max(1, p[2]) && Math.abs(p[0] - lx) < 200; }); k++) ly += 18;
      ly = clamp(ly, 46, H - 50 - lines.length * 18); placed.push([lx, ly, lines.length]);
      var c = a.hot ? "rgba(255,140,100,1)" : "rgba(" + fg + ",.95)"; o.globalAlpha = appear;
      o.strokeStyle = c; o.lineWidth = 1; o.beginPath(); o.moveTo(q[0], q[1]); o.lineTo(lx, ly); o.lineTo(lx + (right ? 10 : -10), ly); o.stroke(); o.fillStyle = c; o.fillRect(q[0] - 2, q[1] - 2, 4, 4);
      if (a.hot) { var rr = 10 + 4 * Math.sin(t / 300); o.beginPath(); o.arc(q[0], q[1], rr, 0, TAU); o.stroke(); }
      lines.forEach(function (s, j) { tag(lx + (right ? 12 : -12), ly + j * 18, decode(s, appear * 1.3 - j * .2), j ? "rgba(" + fg + ",.85)" : c, !right); });
      o.globalAlpha = 1;
    });
    // sky: transit light curve on the right
    if (this.kind === "sky") {
      var sp = this.project([0, 0, 0]); if (sp) { var R0 = 3.4 * this.H * .9 / sp[2], g0 = o.createRadialGradient(sp[0], sp[1], 0, sp[0], sp[1], R0 * 3.2); g0.addColorStop(0, "rgba(255,244,220,.75)"); g0.addColorStop(.3, "rgba(255,230,190,.22)"); g0.addColorStop(1, "rgba(255,220,180,0)"); o.globalCompositeOperation = "lighter"; o.fillStyle = g0; o.fillRect(sp[0] - R0 * 3.2, sp[1] - R0 * 3.2, R0 * 6.4, R0 * 6.4);
        var g1 = o.createLinearGradient(0, sp[1] - 1, 0, sp[1] + 1); o.fillStyle = "rgba(200,215,255,.18)"; o.fillRect(0, sp[1] - 1, W, 2); o.globalCompositeOperation = "source-over"; }
      var gx = W > 640 ? W * .62 : 20, gw = W > 640 ? W * .33 : W - 40, gy = W > 640 ? H * .34 : H - 120, gh = W > 640 ? H * .34 : 70, P = 6, ph = ((t / 1000) % P) / P, bin = this.binary;
      o.strokeStyle = "rgba(" + fg + ",.25)"; o.strokeRect(gx + .5, gy + .5, gw, gh); txt("BRIGHTNESS", gx, gy - 10, "rgba(" + fg + ",.7)", 8.5); txt("ORBIT PHASE", gx + gw, gy + gh + 12, "rgba(" + fg + ",.7)", 8.5, "right");
      o.fillStyle = "rgba(255,255,255,.9)";
      for (var s2 = 0; s2 < 260; s2++) { var f = s2 / 260, ang = f * TAU, inT = Math.abs(Math.sin(ang)) < .16 && Math.cos(ang) > 0, dep = bin ? (Math.abs(Math.sin(ang)) < .2 && Math.cos(ang) > 0 ? (1 - Math.abs(Math.sin(ang)) / .2) * .7 : Math.abs(Math.sin(ang)) < .2 ? (1 - Math.abs(Math.sin(ang)) / .2) * .25 : 0) : (inT ? .14 : 0);
        var y = gy + gh * .2 + dep * gh * .7 + hash2(s2, 3) * 3; if (f <= ph || FROZEN != null) o.fillRect(gx + f * gw - 1, y - 1, 2, 2); }
      tag(gx, gy + gh + 30, bin ? "V-SHAPED DIP + SECOND DIP: ECLIPSING BINARY" : "BOX-SHAPED 1.2% DIP EVERY 3.2 DAYS: PLANET CANDIDATE", bin ? "rgba(235,153,116,1)" : "rgba(93,192,130,1)");
    }
    if (this.kind === "network" && S.cfg.note && t > 1500) tag(20, H - 52, decode(S.cfg.note, (t - 1500) / 700), "rgba(224,78,106,1)");
    if (this.inset) { var I = this.inset; o.strokeStyle = "rgba(" + fg + ",.55)"; o.strokeRect(I[0] + .5, I[1] + .5, I[2], I[3]); txt("DEPTH", I[0] + 6, I[1] + 10, "rgba(255,255,255,.9)", 8.5); }
    // frame chrome
    brk(9, 9, W - 18, H - 18, 16, "rgba(" + fg + ",.6)", 1.5);
    var title = (TITLES[this.kind] || {})[this.v] || (TITLES[this.kind] || {})[""] || ((NETS[this.v] && { company: "COMPANY GRAPH", infra: "SHARED OPERATOR SCAN", media: "OWNERSHIP GRAPH", crypto: "WALLET TRAIL", search: "PUBLIC RECORDS" }[this.v]) || "SCAN");
    txt(title, 22, 24, "rgba(" + fg + ",.92)", 10);
    var tc = (function () { var s = Math.floor((t + 41000) / 1000), f = Math.floor((t % 1000) / 33.4); function p(n) { return (n < 10 ? "0" : "") + n; } return p(Math.floor(s / 60) % 60) + ":" + p(s % 60) + ":" + p(f); })();
    var tw = txt("REC " + tc, W - 22, 24, "rgba(" + fg + ",.92)", 10, "right"); if (Math.floor(t / 600) % 2 === 0) { o.fillStyle = "rgba(224,78,106,1)"; o.beginPath(); o.arc(W - 30 - tw, 24, 3.5, 0, TAU); o.fill(); }
    var modeTxt = this.modes.map(function (m, i) { return i === self.mi ? "[" + m + "]" : m; }).join("  ");
    txt(modeTxt, 22, H - 22, "rgba(" + fg + ",.75)", 9);
    txt((this.n / 1000 | 0) + "K POINTS · DRAG TO ORBIT · CLICK TO SWITCH", W - 22, H - 22, "rgba(" + fg + ",.55)", 9, "right");
    var fl = clamp(1 - (t - this.flash) / 300, 0, 1); if (fl > 0) { o.fillStyle = "rgba(255,255,255," + fl * .18 + ")"; o.fillRect(0, 0, W, H); }
    o.fillStyle = "rgba(0,0,0,.12)"; for (var y2 = 0; y2 < H; y2 += 3) o.fillRect(0, y2, W, 1);
  };

  /* ------------------------------------------------------------ boot ------------------------------------------------------------ */
  var hosts = [];
  function boot() {
    document.querySelectorAll("figure.th[data-cloud]").forEach(function (fig) { try { hosts.push(new Host(fig)); fig.classList.add("gl"); } catch (e) { fig.classList.add("nogl"); if (window.console) console.warn("cloud", e); } });
    if (!hosts.length) return;
    if ("IntersectionObserver" in window) { var io = new IntersectionObserver(function (es) { es.forEach(function (e) { hosts.forEach(function (h) { if (h.fig === e.target) h.visible = e.isIntersecting; }); }); }); hosts.forEach(function (h) { io.observe(h.fig); }); }
    (function loop() { hosts.forEach(function (h) { if (h.visible && !document.hidden) h.draw(); }); if (FROZEN == null && !reduce) requestAnimationFrame(loop); })();
    if (reduce) { setInterval(function () { hosts.forEach(function (h) { if (h.m.down || h.flash > 0) h.draw(); }); }, 60); }
  }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(boot); else boot();
})();
