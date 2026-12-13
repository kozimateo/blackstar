/* Black Star space visuals (three.js): Sky Sweep's star system and Watch's Earth from orbit.
   Real imagery: Earth day, night lights and clouds, Milky Way and planet maps from Solar System Scope (CC BY 4.0),
   based on NASA data. Drag to orbit; click to switch (planet / eclipsing binary, day / night).
   ?frame=MS freezes one moment (screenshots). Nothing is fetched beyond these files and nothing is kept. */
import * as THREE from "three";
import { EffectComposer } from "/static/vendor/three/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "/static/vendor/three/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "/static/vendor/three/jsm/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "/static/vendor/three/jsm/postprocessing/OutputPass.js";
import { OrbitControls } from "/static/vendor/three/jsm/controls/OrbitControls.js";

const QS = new URLSearchParams(location.search), FROZEN = QS.has("frame") ? +QS.get("frame") : null;
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const MONO = "'IBM Plex Mono', ui-monospace, monospace", TAU = Math.PI * 2, T = "/static/space/";
const loader = new THREE.TextureLoader();
function tex(name, srgb = true) { const t = loader.load(T + name); if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; }
function glowTex(stops) { const c = document.createElement("canvas"); c.width = c.height = 256; const g = c.getContext("2d"), r = g.createRadialGradient(128, 128, 0, 128, 128, 128);
  stops.forEach(s => r.addColorStop(s[0], s[1])); g.fillStyle = r; g.fillRect(0, 0, 256, 256); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; }
function streakTex() { const c = document.createElement("canvas"); c.width = 1024; c.height = 32; const g = c.getContext("2d"), l = g.createLinearGradient(0, 0, 1024, 0);
  l.addColorStop(0, "rgba(120,150,255,0)"); l.addColorStop(.45, "rgba(170,190,255,.5)"); l.addColorStop(.5, "rgba(255,255,255,1)"); l.addColorStop(.55, "rgba(170,190,255,.5)"); l.addColorStop(1, "rgba(120,150,255,0)");
  g.fillStyle = l; for (let y = 0; y < 32; y++) { g.globalAlpha = Math.exp(-Math.pow((y - 16) / 3.2, 2)); g.fillRect(0, y, 1024, 1); } const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; }
function sprite(map, size, color = 0xffffff, opacity = 1) { const m = new THREE.SpriteMaterial({ map, color, transparent: true, opacity, blending: THREE.AdditiveBlending, depthWrite: false }); const s = new THREE.Sprite(m); s.scale.set(size, size, 1); return s; }

class Space {
  constructor(fig) {
    this.fig = fig; this.kind = fig.dataset.space; this.cv = fig.querySelector("canvas");
    this.ov = document.createElement("canvas"); this.ov.className = "ov"; this.ov.setAttribute("aria-hidden", "true"); this.ov.style.pointerEvents = "none"; fig.insertBefore(this.ov, this.cv.nextSibling);
    const r = this.renderer = new THREE.WebGLRenderer({ canvas: this.cv, antialias: true, preserveDrawingBuffer: FROZEN != null, powerPreference: "high-performance" });
    r.setPixelRatio(Math.min(2, devicePixelRatio || 1)); r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 1.05;
    this.scene = new THREE.Scene(); this.camera = new THREE.PerspectiveCamera(38, 2, .1, 4000);
    this.controls = new OrbitControls(this.camera, this.cv); this.controls.enableZoom = false; this.controls.enablePan = false; this.controls.enableDamping = true; this.controls.dampingFactor = .06; this.controls.rotateSpeed = .5;
    this.controls.autoRotate = !reduce && FROZEN == null; this.controls.autoRotateSpeed = .25;
    this.t0 = performance.now(); this.alt = false; this.flash = -1e9; this.visible = true;
    let down = null; this.cv.addEventListener("pointerdown", e => down = [e.clientX, e.clientY]);
    this.cv.addEventListener("pointerup", e => { if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 5) this.toggle(); down = null; });
    this.cv.tabIndex = 0; this.cv.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); this.toggle(); } });
    const bg = new THREE.Mesh(new THREE.SphereGeometry(1800, 64, 32), new THREE.MeshBasicMaterial({ map: tex("milky-way-8k.jpg"), side: THREE.BackSide, color: 0x9a9a9a }));
    this.scene.add(bg); this.bg = bg;
    this.kind === "earth" ? this.buildEarth() : this.buildSky();
    this.composer = new EffectComposer(r); this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloom = new UnrealBloomPass(new THREE.Vector2(512, 512), this.kind === "earth" ? .55 : .7, .5, .85); this.composer.addPass(this.bloom); this.composer.addPass(new OutputPass());
    this.resize();
  }
  now() { return FROZEN != null ? FROZEN : reduce ? 4000 : performance.now() - this.t0; }
  toggle() { this.alt = !this.alt; this.flash = this.now(); if (this.onToggle) this.onToggle(); }
  resize() { const w = this.fig.clientWidth, h = this.cv.clientHeight || 420; if (w === this.W && h === this.H) return; this.W = w; this.H = h;
    this.renderer.setSize(w, h, false); this.composer && this.composer.setSize(w, h); this.camera.aspect = w / h; this.camera.updateProjectionMatrix();
    const d = Math.min(2, devicePixelRatio || 1); this.ov.width = w * d; this.ov.height = h * d; this.dpr = d; }
  project(v) { const p = v.clone().project(this.camera); return p.z > 1 ? null : [(p.x * .5 + .5) * this.W, (1 - (p.y * .5 + .5)) * this.H]; }

  /* ---------------- Sky Sweep: a star, a transiting planet, a ringed giant, the Milky Way ---------------- */
  buildSky() {
    const S = this.scene;
    S.add(new THREE.AmbientLight(0x223044, .35));
    const sun = new THREE.Mesh(new THREE.SphereGeometry(6, 96, 64), new THREE.MeshBasicMaterial({ map: tex("2k_sun.jpg"), color: new THREE.Color(2.4, 1.9, 1.35), toneMapped: false })); S.add(sun); this.sun = sun;
    const corona = sprite(glowTex([[0, "rgba(255,240,215,1)"], [.12, "rgba(255,214,160,.85)"], [.32, "rgba(255,170,110,.22)"], [1, "rgba(255,140,90,0)"]]), 30); S.add(corona); this.corona = corona;
    const streak = sprite(streakTex(), 1); streak.scale.set(260, 5, 1); S.add(streak); this.streak = streak;
    const light = new THREE.PointLight(0xfff1dc, 2.4, 0, 0); S.add(light);
    this.planetMat = new THREE.MeshStandardMaterial({ map: tex("2k_neptune.jpg"), roughness: 1, metalness: 0 });
    const planet = new THREE.Mesh(new THREE.SphereGeometry(1.5, 64, 48), this.planetMat); S.add(planet); this.planet = planet;
    const buddy = new THREE.Mesh(new THREE.SphereGeometry(4.2, 64, 48), new THREE.MeshBasicMaterial({ map: tex("2k_sun.jpg"), color: new THREE.Color(2.2, 1.0, .55), toneMapped: false })); buddy.visible = false; S.add(buddy); this.buddy = buddy;
    const buddyGlow = sprite(glowTex([[0, "rgba(255,190,140,1)"], [.3, "rgba(255,120,70,.3)"], [1, "rgba(255,90,50,0)"]]), 26); buddy.add(buddyGlow);
    const orbit = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(Array.from({ length: 256 }, (_, i) => new THREE.Vector3(Math.cos(i / 256 * TAU) * 21, 0, Math.sin(i / 256 * TAU) * 21))),
      new THREE.LineDashedMaterial({ color: 0x8fa4c8, dashSize: 1, gapSize: .8, transparent: true, opacity: .45 })); orbit.computeLineDistances(); S.add(orbit);
    const giant = new THREE.Group(); giant.position.set(-21, -10, 26); S.add(giant);
    const gm = new THREE.Mesh(new THREE.SphereGeometry(6.5, 96, 64), new THREE.MeshStandardMaterial({ map: tex("2k_saturn.jpg"), roughness: 1 })); giant.add(gm);
    const ringTex = tex("2k_saturn_ring_alpha.png"); const rg = new THREE.RingGeometry(8.3, 15.2, 160, 1), uv = rg.attributes.uv, pos = rg.attributes.position;
    for (let i = 0; i < uv.count; i++) { const x = pos.getX(i), y = pos.getY(i), d = Math.hypot(x, y); uv.setXY(i, (d - 8.3) / 6.9, .5); }
    const ring = new THREE.Mesh(rg, new THREE.MeshBasicMaterial({ map: ringTex, transparent: true, side: THREE.DoubleSide, depthWrite: false, color: 0xb8ad9c, opacity: .85 })); ring.rotation.x = -Math.PI / 2 + .72; ring.rotation.y = .18; giant.add(ring); this.giant = giant; giant.rotation.z = .2;
    const jup = new THREE.Mesh(new THREE.SphereGeometry(3, 64, 48), new THREE.MeshStandardMaterial({ map: tex("2k_jupiter.jpg"), roughness: 1 })); jup.position.set(-75, 24, -60); S.add(jup); this.jup = jup;
    const dust = new THREE.BufferGeometry(), N = 5000, dp = new Float32Array(N * 3); for (let i = 0; i < N; i++) { const a = Math.random() * TAU, r = 30 + Math.random() * 90; dp[i * 3] = Math.cos(a) * r; dp[i * 3 + 1] = (Math.random() - .5) * 6; dp[i * 3 + 2] = Math.sin(a) * r; }
    dust.setAttribute("position", new THREE.BufferAttribute(dp, 3)); S.add(new THREE.Points(dust, new THREE.PointsMaterial({ color: 0xb8c4dc, size: .16, transparent: true, opacity: .55, depthWrite: false })));
    this.camera.position.set(16, 7, 62); this.controls.target.set(0, 0, 0); this.controls.minPolarAngle = .5; this.controls.maxPolarAngle = 1.9;
    this.curve = [];
  }
  /* ---------------- Watch: Earth from orbit, day side, night lights, clouds, alerts, satellites, aircraft ---------------- */
  buildEarth() {
    const S = this.scene, sunDir = new THREE.Vector3(-1, .25, .35).normalize(); this.sunDir = sunDir;
    const mat = new THREE.ShaderMaterial({
      uniforms: { day: { value: tex("earth-day-4k.jpg") }, night: { value: tex("earth-night-4k.jpg") }, sun: { value: sunDir }, nightOnly: { value: 0 } },
      vertexShader: "varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main(){ vUv=uv; vN=normalize(mat3(modelMatrix)*normal); vec4 w=modelMatrix*vec4(position,1.); vV=normalize(cameraPosition-w.xyz); gl_Position=projectionMatrix*viewMatrix*w; }",
      fragmentShader: "uniform sampler2D day, night; uniform vec3 sun; uniform float nightOnly; varying vec2 vUv; varying vec3 vN; varying vec3 vV; void main(){ float l=dot(vN,sun); float k=smoothstep(-.15,.25,l)*(1.-nightOnly); vec3 d=texture2D(day,vUv).rgb*(.08+1.1*max(l,0.)); vec3 n=texture2D(night,vUv).rgb*vec3(1.6,1.25,.85)*2.2; vec3 c=mix(n,d,k); float rim=pow(1.-max(dot(vN,vV),0.),3.); c+=vec3(.25,.5,1.)*rim*(.25+.9*max(l,0.))*(1.-nightOnly*.6); gl_FragColor=vec4(c,1.); }"
    });
    const R = 10, earth = new THREE.Mesh(new THREE.SphereGeometry(R, 192, 128), mat); S.add(earth); this.earth = earth; this.earthMat = mat;
    const ct = tex("earth-clouds-4k.jpg", false); const clouds = new THREE.Mesh(new THREE.SphereGeometry(R * 1.008, 160, 112), new THREE.MeshPhongMaterial({ map: ct, alphaMap: ct, transparent: true, opacity: .85, depthWrite: false, shininess: 2 })); S.add(clouds); this.clouds = clouds;
    const atm = new THREE.Mesh(new THREE.SphereGeometry(R * 1.03, 128, 96), new THREE.ShaderMaterial({ transparent: true, blending: THREE.AdditiveBlending, side: THREE.FrontSide, depthWrite: false, uniforms: { sun: { value: sunDir } },
      vertexShader: "varying vec3 vN; varying vec3 vW; void main(){ vN=normalize(mat3(modelMatrix)*normal); vec4 w=modelMatrix*vec4(position,1.); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }",
      fragmentShader: "uniform vec3 sun; varying vec3 vN; varying vec3 vW; void main(){ vec3 v=normalize(cameraPosition-vW); float f=pow(1.-max(dot(vN,v),0.),4.5)*2.2; float s=.35+.9*max(dot(normalize(vW),sun),0.); gl_FragColor=vec4(vec3(.32,.6,1.)*f*s,1.); }" })); S.add(atm);
    S.add(new THREE.DirectionalLight(0xffffff, 2.2).translateOnAxis(sunDir, 100)); S.add(new THREE.AmbientLight(0x1a2233, .25));
    const sunSp = sprite(glowTex([[0, "rgba(255,255,255,1)"], [.08, "rgba(255,240,220,.9)"], [.3, "rgba(255,200,150,.15)"], [1, "rgba(255,180,120,0)"]]), 90); sunSp.position.copy(sunDir.clone().multiplyScalar(400)); S.add(sunSp);
    const st = sprite(streakTex(), 1); st.scale.set(500, 7, 1); st.position.copy(sunSp.position); S.add(st);
    const ll = (la, lo, r) => { const a = la * Math.PI / 180, b = (lo + 180) * Math.PI / 180; return new THREE.Vector3(-r * Math.cos(a) * Math.cos(b), r * Math.sin(a), r * Math.cos(a) * Math.sin(b)); };
    this.ll = ll; this.R = R;
    this.pins = [[38, 23, "QUAKE M4.8  ATHENS", 0xe04e6a], [52.4, 4.9, "RAIL STRIKE  NL", 0xdfcc66], [34.1, -118.2, "FIRE  LOS ANGELES", 0xeb9974], [-6.2, 106.8, "FLOOD WARNING  JAKARTA", 0x7fa3e6], [28.2, 84, "QUAKE M5.1  NEPAL", 0xe04e6a], [41, 29, "POWER CUT  ISTANBUL", 0xdfcc66]].map(p => {
      const g = new THREE.Group(), pos = ll(p[0], p[1], R * 1.003); g.position.copy(pos); g.lookAt(pos.clone().multiplyScalar(2));
      const dot = new THREE.Mesh(new THREE.CircleGeometry(.09, 24), new THREE.MeshBasicMaterial({ color: new THREE.Color(p[3]).multiplyScalar(3), toneMapped: false })); g.add(dot);
      const ring = new THREE.Mesh(new THREE.RingGeometry(.15, .18, 48), new THREE.MeshBasicMaterial({ color: p[3], transparent: true, toneMapped: false, side: THREE.DoubleSide })); g.add(ring);
      earth.add(g); return { g, ring, label: p[2], color: p[3] }; });
    this.sats = [0, 1, 2].map(i => { const inc = [.9, 1.4, .5][i], raan = [.3, 1.6, 2.7][i], r = R * [1.18, 1.32, 1.25][i]; const pts = Array.from({ length: 257 }, (_, k) => { const a = k / 256 * TAU, v = new THREE.Vector3(Math.cos(a) * r, 0, Math.sin(a) * r); v.applyAxisAngle(new THREE.Vector3(1, 0, 0), inc); v.applyAxisAngle(new THREE.Vector3(0, 1, 0), raan); return v; });
      const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineDashedMaterial({ color: 0xb8c8e8, dashSize: .25, gapSize: .2, transparent: true, opacity: .55 })); line.computeLineDistances(); S.add(line);
      const sat = new THREE.Mesh(new THREE.SphereGeometry(.07, 12, 8), new THREE.MeshBasicMaterial({ color: new THREE.Color(3, 3, 3), toneMapped: false })); S.add(sat); return { pts, sat, sp: [1, .7, 1.25][i], name: ["SENTINEL-2A", "ISS", "LANDSAT 9"][i] }; });
    const N = 160, ap = new Float32Array(N * 3); this.planes = Array.from({ length: N }, () => ({ la: (Math.random() - .5) * 120, lo: (Math.random() - .5) * 360, h: Math.random() * TAU, v: .4 + Math.random() }));
    this.planeGeo = new THREE.BufferGeometry(); this.planeGeo.setAttribute("position", new THREE.BufferAttribute(ap, 3));
    earth.add(new THREE.Points(this.planeGeo, new THREE.PointsMaterial({ color: new THREE.Color(2.2, 2.2, 2.4), size: .05, toneMapped: false, transparent: true })));
    this.camera.position.set(-11, 9, 31); this.controls.target.set(0, 0, 0); earth.rotation.y = -1.9;
    this.onToggle = () => { this.earthMat.uniforms.nightOnly.value = this.alt ? 1 : 0; this.clouds.visible = !this.alt; };
  }
  frame() {
    this.resize(); const t = this.now(), s = t / 1000;
    if (FROZEN != null) { this.controls.autoRotate = false; }
    if (this.kind === "sky") {
      const a = s * .55 + 1.2, P = this.alt ? this.buddy : this.planet; this.planet.visible = !this.alt; this.buddy.visible = this.alt;
      P.position.set(Math.cos(a) * 21, 0, Math.sin(a) * 21); this.planet.rotation.y = s * .4; this.sun.rotation.y = s * .03; this.giant.rotation.y = s * .02; this.jup.rotation.y = s * .1;
      // brightness seen from the camera: how much of the star the companion covers
      const sp = this.sun.position.clone().project(this.camera), pp = P.position.clone().project(this.camera), dStar = this.sun.position.distanceTo(this.camera.position), dP = P.position.distanceTo(this.camera.position);
      const rs = 6 / dStar, rp = (this.alt ? 4.2 : 1.5) / dP, sep = Math.hypot((sp.x - pp.x) * this.camera.aspect, sp.y - pp.y) / (2 * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)));
      let cover = 0; if (dP < dStar) cover = Math.max(0, Math.min(1, (rs + rp - sep) / (2 * rp))) * Math.min(1, (rp * rp) / (rs * rs));
      let flux = 1 - cover * (this.alt ? .9 : 1); if (this.alt && dP > dStar) flux -= Math.max(0, Math.min(1, (rs + rp - sep) / (2 * rp))) * .25;
      this.flux = flux; this.corona.material.opacity = .4 + .6 * flux; this.streak.material.opacity = .35 + .65 * flux;
      this.curve.push([t, flux]); while (this.curve.length && t - this.curve[0][0] > 22000) this.curve.shift();
      if (FROZEN != null && this.curve.length < 3) for (let k = 0; k < 400; k++) { const tt = t - (400 - k) * 50, aa = tt / 1000 * .55 + 1.2, f = Math.cos(aa) > 0 && Math.abs(Math.sin(aa)) < .14 ? 1 - .012 : 1; this.curve.unshift([tt, f]); }
    } else {
      this.earth.rotation.y = -1.9 + s * .012; this.clouds.rotation.y = this.earth.rotation.y + s * .004;
      this.pins.forEach((p, i) => { const k = ((s * .7 + i * .23) % 1); p.ring.scale.setScalar(1 + k * 4); p.ring.material.opacity = 1 - k; });
      this.sats.forEach(o => { const f = (s * .02 * o.sp + o.sp) % 1, i = f * 256, a = o.pts[Math.floor(i)], b = o.pts[Math.min(256, Math.floor(i) + 1)]; o.sat.position.lerpVectors(a, b, i % 1); });
      const ap = this.planeGeo.attributes.position; this.planes.forEach((pl, i) => { const d = s * pl.v * 1.5, v = this.ll(Math.max(-75, Math.min(75, pl.la + Math.sin(pl.h) * d)), pl.lo + Math.cos(pl.h) * d * 2, this.R * 1.012); ap.setXYZ(i, v.x, v.y, v.z); }); ap.needsUpdate = true;
    }
    this.controls.update(); this.composer.render(); this.overlay(t);
  }
  overlay(t) {
    const o = this.ov.getContext("2d"), W = this.W, H = this.H; o.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); o.clearRect(0, 0, W, H);
    const txt = (s, x, y, c, size = 10, align = "left", w = 400) => { o.font = `${w} ${size}px ${MONO}`; o.textAlign = align; o.textBaseline = "middle"; o.fillStyle = c; if ("letterSpacing" in o) o.letterSpacing = size * .1 + "px"; o.fillText(s, x, y); const m = o.measureText(s).width; if ("letterSpacing" in o) o.letterSpacing = "0px"; return m; };
    const tag = (x, y, s, c, right) => { o.font = `500 9.5px ${MONO}`; if ("letterSpacing" in o) o.letterSpacing = ".9px"; const w = o.measureText(s).width + 12; if ("letterSpacing" in o) o.letterSpacing = "0px"; const bx = right ? x - w : x; o.fillStyle = "rgba(2,3,6,.72)"; o.fillRect(bx, y - 9, w, 18); o.strokeStyle = c; o.lineWidth = 1; o.strokeRect(bx + .5, y - 8.5, w - 1, 17); txt(s, bx + 6, y + .5, c, 9.5, "left", 500); };
    const placed = []; const lead = (v, s, c, dx = 50, dy = -34) => { const p = this.project(v); if (!p || p[0] < 0 || p[0] > W || p[1] < 0 || p[1] > H) return; const right = p[0] < W * .5, lx = p[0] + (right ? dx : -dx); let ly = Math.max(52, p[1] + dy); for (let k = 0; k < 10 && placed.some(q => Math.abs(q[1] - ly) < 22 && Math.abs(q[0] - lx) < 260); k++) ly += 22; placed.push([lx, ly]);
      o.strokeStyle = c; o.lineWidth = 1; o.beginPath(); o.moveTo(p[0], p[1]); o.lineTo(lx, ly); o.lineTo(lx + (right ? 10 : -10), ly); o.stroke(); o.fillStyle = c; o.fillRect(p[0] - 2, p[1] - 2, 4, 4); tag(lx + (right ? 12 : -12), ly, s, c, !right); };
    const brk = (x, y, w, h, l, c) => { o.strokeStyle = c; o.lineWidth = 1.4; o.beginPath(); o.moveTo(x, y + l); o.lineTo(x, y); o.lineTo(x + l, y); o.moveTo(x + w - l, y); o.lineTo(x + w, y); o.lineTo(x + w, y + l); o.moveTo(x + w, y + h - l); o.lineTo(x + w, y + h); o.lineTo(x + w - l, y + h); o.moveTo(x + l, y + h); o.lineTo(x, y + h); o.lineTo(x, y + h - l); o.stroke(); };
    const fg = "rgba(236,236,237,.92)", dim = "rgba(236,236,237,.6)";
    if (this.kind === "sky") {
      lead(new THREE.Vector3(-4.5, 4.5, 0), "HOST STAR  TIC 307210830", fg, 70, -30);
      if (!this.alt) lead(this.planet.position.clone().add(new THREE.Vector3(0, 1.6, 0)), "PLANET CANDIDATE  P = 3.2 D", "rgba(127,163,230,1)", 40, -26);
      else lead(this.buddy.position.clone().add(new THREE.Vector3(0, 4.4, 0)), "SECOND STAR  ECLIPSING BINARY", "rgba(235,153,116,1)", 40, -26);
      const small = W < 640, gx = small ? 18 : W - 330, gy = small ? H - 112 : 62, gw = small ? W - 36 : 300, gh = small ? 56 : 120;
      o.fillStyle = "rgba(2,3,6,.6)"; o.fillRect(gx, gy, gw, gh); o.strokeStyle = "rgba(236,236,237,.25)"; o.strokeRect(gx + .5, gy + .5, gw, gh);
      txt("TESS LIGHT CURVE", gx, gy - 12, dim, 9); txt(((this.flux || 1) * 100).toFixed(2) + "%", gx + gw, gy - 12, fg, 9, "right", 600);
      const lo = this.alt ? .05 : .975; o.fillStyle = this.alt ? "rgba(235,153,116,1)" : "rgba(255,255,255,.95)";
      o.strokeStyle = o.fillStyle; o.lineWidth = 1.3; o.beginPath(); let first = true;
      this.curve.forEach(([tt, f]) => { const x = gx + gw - (t - tt) / 22000 * gw, y = Math.min(gy + gh - 4, Math.max(gy + 4, gy + 10 + (1 - (f - lo) / (1.003 - lo)) * (gh - 20))); if (x <= gx) return; if (first) { o.moveTo(x, y); first = false; } else o.lineTo(x, y); }); o.stroke();
      if (!small) { o.font = `400 9px ${MONO}`; o.textAlign = "left"; o.fillStyle = dim; o.fillText(this.alt ? "DEEP V DIP + SECOND DIP: TWO STARS, NOT A PLANET" : "BOX-SHAPED DIP EVERY ORBIT: PLANET CANDIDATE", gx, gy + gh + 14); }
    } else {
      this.pins.forEach(p => { const w = p.g.getWorldPosition(new THREE.Vector3()); if (w.clone().normalize().dot(this.camera.position.clone().normalize()) < .25) return; lead(w, p.label, "#" + new THREE.Color(p.color).getHexString(), 44, -26); });
      const s0 = this.sats[1]; if (s0.sat.position.clone().normalize().dot(this.camera.position.clone().normalize()) > .1) lead(s0.sat.position, s0.name + "  PASS IN 06:12", fg, 40, -22);
    }
    brk(10, 10, W - 20, H - 20, 18, "rgba(236,236,237,.6)");
    txt(this.kind === "sky" ? "SKY SWEEP  TRANSIT" : (this.alt ? "WATCH  NIGHT SIDE" : "WATCH  LIVE FEEDS"), 24, 26, fg);
    const sec = Math.floor((t + 41000) / 1000), tc = String(Math.floor(sec / 60) % 60).padStart(2, "0") + ":" + String(sec % 60).padStart(2, "0") + ":" + String(Math.floor(t % 1000 / 33.4)).padStart(2, "0");
    const tw = txt("REC " + tc, W - 24, 26, fg, 10, "right"); if (Math.floor(t / 600) % 2 === 0) { o.fillStyle = "#e04e6a"; o.beginPath(); o.arc(W - 32 - tw, 26, 3.5, 0, TAU); o.fill(); }
    txt(this.kind === "sky" ? (this.alt ? "PLANET  [ECLIPSING BINARY]" : "[PLANET]  ECLIPSING BINARY") : (this.alt ? "DAY  [NIGHT LIGHTS]" : "[DAY]  NIGHT LIGHTS"), 24, H - 24, dim, 9);
    txt("DRAG TO ORBIT · CLICK TO SWITCH", W - 24, H - 24, dim, 9, "right");
    const fl = Math.max(0, 1 - (t - this.flash) / 350); if (fl > 0) { o.fillStyle = `rgba(255,255,255,${fl * .25})`; o.fillRect(0, 0, W, H); }
  }
}
const hosts = [];
let looping = false;
const loop = () => { hosts.forEach(h => { if (h.visible && !document.hidden && !h.dead) h.frame(); }); if (FROZEN == null) requestAnimationFrame(loop); };
export function mountSpace(fig) { const h = new Space(fig); hosts.push(h); if (!looping && FROZEN == null) { looping = true; loop(); } return h; }
export function unmount(h) { h.dead = true; const k = hosts.indexOf(h); if (k >= 0) hosts.splice(k, 1); try { h.controls.dispose(); h.renderer.dispose(); h.renderer.forceContextLoss(); } catch (e) { } h.ov.remove(); }
function boot() {
  document.querySelectorAll("figure.th[data-space]").forEach(f => { if (f.closest("section.deck")) return; try { hosts.push(new Space(f)); } catch (e) { f.classList.add("nogl"); console.warn("space", e); } });
  if ("IntersectionObserver" in window) { const io = new IntersectionObserver(es => es.forEach(e => hosts.forEach(h => { if (h.fig === e.target) h.visible = e.isIntersecting; }))); hosts.forEach(h => io.observe(h.fig)); }
  if (FROZEN != null) { THREE.DefaultLoadingManager.onLoad = () => setTimeout(() => { hosts.forEach(h => h.frame()); document.documentElement.dataset.ready = "1"; }, 100); setTimeout(loop, 1500); } else if (hosts.length) { looping = true; loop(); }
}
boot();
