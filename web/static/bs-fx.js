/* Black Star tool visuals (three.js). One look per tool, each after the reference the owner picked:
     lens     Image Lab     a real photo (NASA, public domain) as a 3D particle relief; a scan band shows its error levels
     beam     Link Check    a beam of light shot through the parts of a link; the bad part bends it red
     glitch   Scam Radar    an example scam message that glitches apart and shows what gave it away
     filaments Crypto Trail wallets joined by bundles of blue filaments, value flowing hop by hop
     geoui    Real Company  the company as a wireframe solid, ringed by panels of what public registers say
     xray     Infra X-ray   sites on a grid; an x-ray plane shows the IDs and servers they share
     galaxy   Media         outlets as a spiral galaxy, one arm per owner, public money falling in
     blueprint Watchdog     self-drawing technical line drawings with the formula each tool uses
     pulse    Money Finder  one search pulsing out to every official state site on a dome
     signal   Privacy Check a phone and the signals that reveal its location; click turns them off
   <figure class="th" data-fx="lens"><canvas></canvas><figcaption>…</figcaption></figure>
   Drag to turn, click to switch view or fire again. ?frame=MS freezes one moment (screenshots).
   Everything written on these visuals is an example about the method, never a claim about a real person or company. */
import * as THREE from "three";
import { OrbitControls } from "/static/vendor/three/jsm/controls/OrbitControls.js";
import { EffectComposer } from "/static/vendor/three/jsm/postprocessing/EffectComposer.js";
import { RenderPass } from "/static/vendor/three/jsm/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "/static/vendor/three/jsm/postprocessing/UnrealBloomPass.js";
import { ShaderPass } from "/static/vendor/three/jsm/postprocessing/ShaderPass.js";
import { OutputPass } from "/static/vendor/three/jsm/postprocessing/OutputPass.js";

const QS = new URLSearchParams(location.search), FROZEN = QS.has("frame") ? +QS.get("frame") : null;
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches, small = matchMedia("(max-width: 700px)").matches;
const MONO = "'IBM Plex Mono', ui-monospace, monospace", TAU = Math.PI * 2;
const clamp = (v, a, b) => v < a ? a : v > b ? b : v, ease = t => 1 - Math.pow(1 - clamp(t, 0, 1), 3);
const TURBO = `vec3 turbo(float x){ x=clamp(x,0.,1.); return clamp(vec3(.13572138+x*(4.6153926+x*(-42.66032258+x*(132.13108234+x*(-152.94239396+x*59.28637943)))), .09140261+x*(2.19418839+x*(4.84296658+x*(-14.18503333+x*(4.27729857+x*2.82956604)))), .1066733+x*(12.64194608+x*(-60.58204836+x*(110.36276771+x*(-89.90310912+x*27.34824973))))),0.,1.); }`;
const NOISE = `float h1(float n){return fract(sin(n)*43758.5453);} float h2(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
vec3 h3(vec3 p){ p=fract(p*vec3(.1031,.1030,.0973)); p+=dot(p,p.yxz+33.33); return fract((p.xxy+p.yxx)*p.zyx)-.5; }`;

/* ---------- the shared frame: renderer, bloom, HUD overlay, input ---------- */
class FX {
  constructor(fig) {
    this.fig = fig; this.v = fig.dataset.fx; this.cv = fig.querySelector("canvas");
    this.ov = document.createElement("canvas"); this.ov.className = "ov"; this.ov.setAttribute("aria-hidden", "true"); fig.insertBefore(this.ov, this.cv.nextSibling);
    this.r = new THREE.WebGLRenderer({ canvas: this.cv, antialias: true, preserveDrawingBuffer: FROZEN != null, powerPreference: "high-performance" });
    this.r.setPixelRatio(Math.min(small ? 1.5 : 2, devicePixelRatio || 1)); this.r.toneMapping = THREE.ACESFilmicToneMapping; this.r.toneMappingExposure = 1;
    this.scene = new THREE.Scene(); this.scene.background = new THREE.Color(0x030305);
    this.cam = new THREE.PerspectiveCamera(38, 2, .5, 8000);
    this.ctl = new OrbitControls(this.cam, this.ov); this.ctl.enableZoom = false; this.ctl.enablePan = false; this.ctl.enableDamping = true; this.ctl.dampingFactor = .06; this.ctl.rotateSpeed = .5;
    this.ptr = { x: 0, y: 0, nx: 0, ny: 0, in: false, at: -1e9 }; this.mi = 0; this.t0 = performance.now(); this.last = this.t0; this.visible = true; this.clicks = [];
    const ov = this.ov; let down = null;
    ov.addEventListener("pointermove", e => { const b = ov.getBoundingClientRect(); this.ptr.x = e.clientX - b.left; this.ptr.y = e.clientY - b.top; this.ptr.nx = this.ptr.x / b.width * 2 - 1; this.ptr.ny = -(this.ptr.y / b.height) * 2 + 1; this.ptr.in = true; this.ptr.at = performance.now(); });
    ov.addEventListener("pointerleave", () => { this.ptr.in = false; });
    ov.addEventListener("pointerdown", e => down = [e.clientX, e.clientY]);
    ov.addEventListener("pointerup", e => { if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 5) this.click(); down = null; });
    ov.tabIndex = 0; ov.setAttribute("role", "img"); ov.setAttribute("aria-label", this.cv.getAttribute("aria-label") || "");
    this.cv.removeAttribute("tabindex");
    ov.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); this.click(); } });
    this.composer = new EffectComposer(this.r); this.composer.addPass(new RenderPass(this.scene, this.cam));
    this.bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), .9, .55, .12); this.composer.addPass(this.bloom);
    this.s = BUILD[this.v](this);
    if (this.s.post) this.composer.addPass(this.s.post);
    this.composer.addPass(new OutputPass());
    this.resize(); if ("ResizeObserver" in window) { this.ro = new ResizeObserver(() => this.resize()); this.ro.observe(this.cv); }
  }
  click() { this.clicks.push(this.time()); this.s.click && this.s.click(this.time()); }
  time() { return FROZEN != null ? FROZEN : performance.now() - this.t0; }
  resize() {
    const W = this.cv.clientWidth, H = this.cv.clientHeight; if (!W || !H) return; this.W = W; this.H = H; this.dpr = Math.min(2, devicePixelRatio || 1);
    this.r.setSize(W, H, false); this.composer.setSize(W, H); this.cam.aspect = W / H; this.cam.updateProjectionMatrix();
    this.ov.width = Math.round(W * this.dpr); this.ov.height = Math.round(H * this.dpr); this.ov.style.height = H + "px";
    this.s.resize && this.s.resize(W, H);
    if (FROZEN != null) this.frame();
  }
  project(v) { const p = (v.isVector3 ? v.clone() : new THREE.Vector3(...v)).project(this.cam); if (p.z > 1) return null; return [(p.x + 1) / 2 * this.W, (1 - p.y) / 2 * this.H]; }
  frame() {
    if (!this.W) return; const now = performance.now(), t = this.time(), dt = FROZEN != null ? 16 : Math.min(50, now - this.last); this.last = now;
    this.s.update(t, dt); this.ctl.update(); this.composer.render(); this.hud(t);
    if (FROZEN != null) this.fig.dataset.ready = "1";
  }
  hud(t) {
    const o = this.ov.getContext("2d"), W = this.W, H = this.H; o.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); o.clearRect(0, 0, W, H);
    const H_ = { o, W, H, t, small,
      txt: (s, x, y, c, size = 10, align = "left", w = 400) => { o.font = `${w} ${size}px ${MONO}`; o.textAlign = align; o.textBaseline = "middle"; o.fillStyle = c; if ("letterSpacing" in o) o.letterSpacing = size * .1 + "px"; o.fillText(s, x, y); const m = o.measureText(s).width; if ("letterSpacing" in o) o.letterSpacing = "0px"; return m; },
      tag: (x, y, s, c, right, bg = "rgba(2,3,6,.78)") => { o.font = `500 9.5px ${MONO}`; if ("letterSpacing" in o) o.letterSpacing = ".9px"; const w = o.measureText(s).width + 12; if ("letterSpacing" in o) o.letterSpacing = "0px"; const bx = right ? x - w : x; o.fillStyle = bg; o.fillRect(bx, y - 9, w, 18); o.strokeStyle = c; o.lineWidth = 1; o.strokeRect(bx + .5, y - 8.5, w - 1, 17); H_.txt(s, bx + 6, y + .5, c, 9.5, "left", 500); return w; },
      callout: (p, s, c, side, dy = -28, k = 1) => { if (!p) return; o.font = `500 9.5px ${MONO}`; const mw = q => o.measureText(q).width + 1.0 * q.length + 12;
        while (mw(s) > W - 60 && s.includes(" · ")) s = s.slice(0, s.lastIndexOf(" · "));
        let lx = p[0] + side * 56 * k; if (side > 0 && lx + 22 + mw(s) > W - 12) { side = -1; lx = p[0] - 56 * k; } else if (side < 0 && lx - 22 - mw(s) < 12) { side = 1; lx = p[0] + 56 * k; }
        if (side > 0 && lx + 22 + mw(s) > W - 12) lx = W - 34 - mw(s); if (side < 0 && lx - 22 - mw(s) < 12) lx = 34 + mw(s);
        const ly = clamp(p[1] + dy, 46, H - 46); o.strokeStyle = c; o.lineWidth = 1; o.beginPath(); o.moveTo(p[0], p[1]); o.lineTo(lx, ly); o.lineTo(lx + side * 10, ly); o.stroke(); o.fillStyle = c; o.fillRect(p[0] - 2, p[1] - 2, 4, 4); H_.tag(lx + side * 12, ly, s, c, side < 0); }
    };
    const fg = "rgba(236,236,237,.95)", dim = "rgba(236,236,237,.8)";
    o.shadowColor = "rgba(0,0,0,.9)"; o.shadowBlur = 4;
    let gr = o.createLinearGradient(0, 0, 0, 56); gr.addColorStop(0, "rgba(0,0,0,.65)"); gr.addColorStop(1, "rgba(0,0,0,0)"); o.fillStyle = gr; o.fillRect(0, 0, W, 56);
    gr = o.createLinearGradient(0, H - 56, 0, H); gr.addColorStop(0, "rgba(0,0,0,0)"); gr.addColorStop(1, "rgba(0,0,0,.7)"); o.fillStyle = gr; o.fillRect(0, H - 56, W, 56);
    this.s.hud && this.s.hud(H_);
    o.strokeStyle = "rgba(236,236,237,.6)"; o.lineWidth = 1.4; const l = 18, x = 10, y = 10, w = W - 20, h = H - 20;
    o.beginPath(); o.moveTo(x, y + l); o.lineTo(x, y); o.lineTo(x + l, y); o.moveTo(x + w - l, y); o.lineTo(x + w, y); o.lineTo(x + w, y + l); o.moveTo(x + w, y + h - l); o.lineTo(x + w, y + h); o.lineTo(x + w - l, y + h); o.moveTo(x + l, y + h); o.lineTo(x, y + h); o.lineTo(x, y + h - l); o.stroke();
    H_.txt(this.s.title, 24, 26, fg);
    const sec = Math.floor((t + 37000) / 1000), tc = String(Math.floor(sec / 60) % 60).padStart(2, "0") + ":" + String(sec % 60).padStart(2, "0");
    const tw = H_.txt((this.s.rec || "LIVE") + " " + tc, W - 24, 26, fg, 10, "right"); if (Math.floor(t / 600) % 2 === 0) { o.fillStyle = "#e04e6a"; o.beginPath(); o.arc(W - 32 - tw, 26, 3.5, 0, TAU); o.fill(); }
    if (this.s.modes) H_.txt(this.s.modes.map((m, i) => i === this.mi ? `[${m}]` : m).join("  "), 24, H - 24, dim, 9);
    H_.txt(small ? this.s.hintS || "DRAG · TAP" : this.s.hint || "DRAG TO TURN · CLICK TO SWITCH", W - 24, H - 24, dim, 9, "right");
    o.shadowBlur = 0;
  }
}

/* ---------- helpers ---------- */
function textPoints(lines, opt) {   // sample a block of text into points (x, y, glyph brightness)
  const { w = 900, size = 44, lh = 1.35, font = "500", step = 2, x0 = 0, align = "left" } = opt;
  const c = document.createElement("canvas"), H = Math.ceil(lines.length * size * lh + size); c.width = w; c.height = H;
  const g = c.getContext("2d"); g.fillStyle = "#000"; g.fillRect(0, 0, w, H); g.fillStyle = "#fff"; g.textBaseline = "top"; g.font = `${font} ${size}px ${MONO}`; g.textAlign = align;
  lines.forEach((s, i) => g.fillText(s, align === "center" ? w / 2 : x0, size * .4 + i * size * lh));
  const d = g.getImageData(0, 0, w, H).data, out = [];
  for (let y = 0; y < H; y += step) for (let x = 0; x < w; x += step) { const a = d[(y * w + x) * 4]; if (a > 60) out.push(x - w / 2, H / 2 - y, a / 255, Math.floor(y / (size * lh))); }
  return { pts: out, w, h: H };
}
const pointsMat = (vs, fs, uniforms, blending = THREE.AdditiveBlending) => new THREE.ShaderMaterial({ vertexShader: vs, fragmentShader: fs, uniforms, transparent: true, depthWrite: false, blending });

/* =====================================================================================================
   IMAGE LAB · lens — a NASA night photo (public domain) as ~90k particles in relief.
   A scan band moves down the picture and shows its error-level map (recompression difference, turbo colours);
   the pointer pushes particles aside like a hand through smoke; click: PHOTO → ERROR LEVEL → DEPTH.
   ===================================================================================================== */
function lens(fx) {
  fx.scene.background = new THREE.Color(0x020203); fx.bloom.strength = .55; fx.bloom.threshold = .3; fx.bloom.radius = .5;
  fx.cam.fov = 34; fx.cam.position.set(-150, 20, 760); fx.ctl.target.set(0, 0, 0); fx.ctl.minPolarAngle = .9; fx.ctl.maxPolarAngle = 2.2; fx.ctl.minAzimuthAngle = -.8; fx.ctl.maxAzimuthAngle = .8;
  const u = { t: { value: 0 }, mode: { value: 0 }, sweep: { value: 0 }, build: { value: 0 }, mouse: { value: new THREE.Vector3(1e4, 0, 0) }, push: { value: 0 }, px: { value: 2 }, flash: { value: 0 } };
  const vs = `${NOISE}${TURBO}
  attribute vec3 col; attribute float err; attribute float lum; uniform float t, mode, sweep, build, push, px, flash; uniform vec3 mouse; varying vec3 vC; varying float vA;
  void main(){
    vec3 p = position; float seed = h2(position.xy*.37);
    float b = clamp(build*1.6 - seed*.6, 0., 1.); b = b*b*(3.-2.*b);
    vec3 scat = h3(position*.013+7.)*vec3(1400.,900.,1600.);
    p = mix(p + scat, p, b);
    vec3 d = p - mouse; float r = length(d.xy); float f = push*exp(-r*r/(2.*48.*48.));
    p += normalize(d + vec3(0.,0.,.001))*f*70. + vec3(h3(position*.05+t*.3).xy*f*40., f*90.);
    p += h3(position*.02 + t*.08)*1.6;
    vec4 mv = modelViewMatrix*vec4(p,1.); gl_Position = projectionMatrix*mv;
    float inBand = smoothstep(sweep-26., sweep-2., p.y) * (1.-smoothstep(sweep+2., sweep+26., p.y));
    vec3 photo = col*1.25, ela = turbo(.08+err*.95)*(.25+1.1*err), dep = mix(vec3(.05,.25,.6), vec3(.6,1.,.95), lum)*(.4+lum);
    vec3 c = mode < .5 ? photo : (mode < 1.5 ? ela : dep);
    vec3 alt = mode < .5 ? ela : photo;
    c = mix(c, alt*1.4, inBand*.92) + vec3(.7,.85,1.)*inBand*.18;
    c += vec3(1.,.95,.9)*flash*(1.-seed)*.6;
    vC = c*(.55+.45*b)*.5; vA = .35 + .65*b;
    gl_PointSize = clamp(px*560./-mv.z*(1.+f*1.5), 1., 6.);
  }`;
  const fs = `varying vec3 vC; varying float vA; void main(){ vec2 d=gl_PointCoord-.5; float r=dot(d,d); if(r>.25) discard; gl_FragColor=vec4(vC*vA*(1.-r*2.2),1.); }`;
  const geo = new THREE.BufferGeometry(); let pts = null;
  const mat = pointsMat(vs, fs, u, THREE.AdditiveBlending); pts = new THREE.Points(geo, mat); pts.frustumCulled = false; fx.scene.add(pts);
  let n = 0, loaded = false, H = 411;
  fetch("/static/fx/deer.bin").then(r => r.arrayBuffer()).then(buf => {
    const dv = new DataView(buf); n = buf.byteLength / 12;
    const P = new Float32Array(n * 3), C = new Float32Array(n * 3), E = new Float32Array(n), L = new Float32Array(n);
    for (let i = 0; i < n; i++) { const o = i * 12; P[i * 3] = dv.getInt16(o, true) / 10; P[i * 3 + 1] = dv.getInt16(o + 2, true) / 10; P[i * 3 + 2] = dv.getInt16(o + 4, true) / 10;
      C[i * 3] = Math.pow(dv.getUint8(o + 6) / 255, 1.6); C[i * 3 + 1] = Math.pow(dv.getUint8(o + 7) / 255, 1.6); C[i * 3 + 2] = Math.pow(dv.getUint8(o + 8) / 255, 1.6); E[i] = dv.getUint8(o + 9) / 255; L[i] = dv.getUint8(o + 10) / 255; }
    geo.setAttribute("position", new THREE.BufferAttribute(P, 3)); geo.setAttribute("col", new THREE.BufferAttribute(C, 3)); geo.setAttribute("err", new THREE.BufferAttribute(E, 1)); geo.setAttribute("lum", new THREE.BufferAttribute(L, 1));
    loaded = true; fx.t0 = performance.now() - (FROZEN != null ? 0 : 0); if (FROZEN != null) fx.frame();
  });
  const ray = new THREE.Raycaster(), plane = new THREE.Plane(new THREE.Vector3(0, 0, 1), -10), hit = new THREE.Vector3(); let push = 0, flashAt = -1e9;
  fx.ctl.autoRotate = false;
  const modes = ["PHOTO", "ERROR LEVEL", "DEPTH"];
  return {
    title: small ? "IMAGE LAB  ELA" : "IMAGE LAB  ERROR LEVEL ANALYSIS", rec: "SCAN", modes, hint: "MOVE TO STIR · DRAG TO TURN · CLICK TO SWITCH", hintS: "DRAG · TAP TO SWITCH",
    click(t) { fx.mi = (fx.mi + 1) % 3; u.mode.value = fx.mi; flashAt = t; },
    resize(W, H) { u.px.value = W < 600 ? 1.4 : 2; fx.camR = Math.max(560 / (W / H), 420) * 1.05 / (2 * Math.tan(17 * Math.PI / 180)); fx.cam.position.setLength(fx.camR); },
    update(t) {
      if (!loaded) return;
      u.t.value = t / 1000; u.build.value = reduce ? 1 : ease((t - 150) / 2400);
      u.sweep.value = 260 - ((t / 22) % 620); u.flash.value = Math.max(0, 1 - (t - flashAt) / 500);
      const want = fx.ptr.in && FROZEN == null ? 1 : 0; push += (want - push) * .08; u.push.value = push;
      if (fx.ptr.in) { ray.setFromCamera({ x: fx.ptr.nx, y: fx.ptr.ny }, fx.cam); if (ray.ray.intersectPlane(plane, hit)) u.mouse.value.lerp(hit, .35); }
      if (FROZEN == null && !fx.ctl.state) { const a = Math.sin(t / 5200) * .22; if (!fx.dragged) { fx.cam.position.x = Math.sin(a) * fx.camR; fx.cam.position.z = Math.cos(a) * fx.camR; } }
    },
    hud(h) {
      if (!loaded || u.build.value < .95) return; const o = h.o, a = clamp((fx.time() - 2400) / 700, 0, 1); o.globalAlpha = a;
      const sp = fx.project([200, u.sweep.value, 20]); if (sp) { h.txt("SCAN Y " + String(Math.round(u.sweep.value + 205)).padStart(3, "0"), Math.min(h.W - 30, sp[0] + 14), sp[1], "rgba(180,220,255,.9)", 8.5); }
      h.callout(fx.project([-20, 40, 40]), h.small ? "ERROR LEVEL EVEN" : "ERROR LEVEL EVEN · NO PASTE FOUND", "rgba(127,163,230,1)", 1, -50);
      if (!h.small) h.callout(fx.project([-200, -120, 0]), "EXIF: 2005-08-08 · CAMERA DATA OK", "rgba(236,236,237,.95)", -1, -30);
      if (!h.small) h.callout(fx.project([200, -60, 0]), "EARLIER COPIES: 1 · SAME PICTURE", "rgba(93,192,130,1)", 1, -30);
      o.globalAlpha = 1;
    }
  };
}

/* =====================================================================================================
   LINK CHECK · beam — a link fired as a beam of light through glass gates, one per part of the link
   (scheme, subdomain, domain, path, query). Dust in the tunnel lights up where the beam passes. At the
   look-alike domain the beam bends and turns red. Click fires the next example link.
   ===================================================================================================== */
const LINKS = [
  { parts: ["https://", "examplebank.com.", "secure-verify.xyz", "/login", "?id=48213"], bad: 2, flag: "LOOK-ALIKE: REAL NAME IN SUBDOMAIN · DOMAIN 3 DAYS OLD", verdict: "LIKELY SCAM" },
  { parts: ["http://", "parcel-", "track-fee.top", "/pay", "?ref=sms"], bad: 2, flag: "NO HTTPS · NEW CHEAP DOMAIN · ASKS FOR PAYMENT", verdict: "LIKELY SCAM" },
  { parts: ["https://", "www.", "example.org", "/news", "/2026"], bad: -1, flag: "DOMAIN 19 YEARS OLD · NO WARNINGS IN PUBLIC LISTS", verdict: "LOOKS SAFE" }
];
function beam(fx) {
  fx.scene.background = new THREE.Color(0x010103); fx.bloom.strength = .75; fx.bloom.radius = .5; fx.bloom.threshold = .22;
  fx.cam.fov = 40; fx.cam.position.set(260, 70, 280); fx.ctl.target.set(0, 0, -40); fx.ctl.minPolarAngle = .6; fx.ctl.maxPolarAngle = 2.3;
  const GZ = [200, 110, 10, -110, -210], L0 = 360, L1 = -340;
  const u = { t: { value: 0 }, head: { value: L0 }, bend: { value: 0 }, badZ: { value: 10 }, red: { value: 0 } };
  /* dust */
  const N = small ? 22000 : 52000, P = new Float32Array(N * 3), S = new Float32Array(N);
  for (let i = 0; i < N; i++) { const r = Math.pow(Math.random(), .55) * 150, a = Math.random() * TAU; P[i * 3] = Math.cos(a) * r; P[i * 3 + 1] = Math.sin(a) * r * .7; P[i * 3 + 2] = L1 + Math.random() * (L0 - L1); S[i] = Math.random(); }
  const dg = new THREE.BufferGeometry(); dg.setAttribute("position", new THREE.BufferAttribute(P, 3)); dg.setAttribute("seed", new THREE.BufferAttribute(S, 1));
  const beamPath = `vec2 axis(float z){ float k = smoothstep(badZ, badZ-230., z); k = k*k*bend; return vec2(k*120., -k*70.); }`;
  const dust = new THREE.Points(dg, pointsMat(`${NOISE} uniform float t, head, bend, badZ, red; attribute float seed; varying vec3 vC; ${beamPath}
    void main(){ vec3 p = position; p.xy += vec2(sin(t*.3+seed*40.), cos(t*.25+seed*31.))*3.; p.z += sin(t*.2+seed*9.)*4.;
      vec2 ax = axis(p.z); float d = length(p.xy-ax); float lit = exp(-d*d/(2.*16.*16.)) * step(head, p.z);
      float edge = exp(-pow(d-26.,2.)/40.)*.25*step(head,p.z);
      bool after = p.z < badZ && red > .5;
      vec3 c = after ? vec3(1.,.25,.3) : vec3(.75,.85,1.);
      vC = c*(lit*.55+edge*.5) + vec3(.35,.38,.45)*(.05+.09*seed);
      vec4 mv = modelViewMatrix*vec4(p,1.); gl_Position = projectionMatrix*mv; gl_PointSize = clamp((1.+lit*1.4)*240./-mv.z, 1., 3.5); }`,
    `varying vec3 vC; void main(){ vec2 d=gl_PointCoord-.5; if(dot(d,d)>.25) discard; gl_FragColor=vec4(vC,1.); }`, u));
  dust.frustumCulled = false; fx.scene.add(dust);
  /* the beam: a ribbon of glowing segments following the axis, drawn up to the head */
  const SEG = 260, bp = new Float32Array(SEG * 2 * 3), bz = new Float32Array(SEG * 2), bs = new Float32Array(SEG * 2), idx = [];
  for (let i = 0; i < SEG; i++) { const z = L0 + (L1 - L0) * i / (SEG - 1); for (let k = 0; k < 2; k++) { bz[i * 2 + k] = z; bs[i * 2 + k] = k ? 1 : -1; } if (i < SEG - 1) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } }
  const bg = new THREE.BufferGeometry(); bg.setAttribute("position", new THREE.BufferAttribute(bp, 3)); bg.setAttribute("bz", new THREE.BufferAttribute(bz, 1)); bg.setAttribute("side", new THREE.BufferAttribute(bs, 1)); bg.setIndex(idx);
  const beamMat = new THREE.ShaderMaterial({ uniforms: u, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    vertexShader: `uniform float t, head, bend, badZ, red; attribute float bz; attribute float side; varying float vS; varying float vZ; ${beamPath}
      void main(){ vec2 ax = axis(bz); vec3 p = vec3(ax, bz); vec4 c = modelViewMatrix*vec4(p,1.);
        vec4 c2 = modelViewMatrix*vec4(vec3(axis(bz-2.), bz-2.),1.); vec2 dir = normalize(c2.xy-c.xy); vec2 nrm = vec2(-dir.y, dir.x);
        c.xy += nrm*side*4.5; vS = side; vZ = bz; gl_Position = projectionMatrix*c; }`,
    fragmentShader: `uniform float t, head, badZ, red; varying float vS; varying float vZ;
      void main(){ if (vZ < head) discard; float core = exp(-vS*vS*10.), halo = exp(-vS*vS*2.5)*.35;
        float pulse = .75+.25*sin(vZ*.08 - t*18.); float tip = exp(-(vZ-head)*.04);
        vec3 c = (red > .5 && vZ < badZ) ? vec3(1.,.22,.28) : vec3(.82,.9,1.);
        gl_FragColor = vec4(c*(core*1.3+halo*.5)*pulse + vec3(1.)*tip*core*1.6, 1.); }` });
  const bm = new THREE.Mesh(bg, beamMat); bm.frustumCulled = false; fx.scene.add(bm);
  /* gates */
  const gates = GZ.map((z, i) => {
    const g = new THREE.Group(); g.position.z = z; const w = 130 - i * 6, hgt = 92 - i * 4;
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(w, hgt, 4)), new THREE.LineBasicMaterial({ color: 0x9aa6c0, transparent: true, opacity: .55 }));
    const pane = new THREE.Mesh(new THREE.PlaneGeometry(w, hgt), new THREE.MeshBasicMaterial({ color: 0x9fb4ff, transparent: true, opacity: .035, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending }));
    const ticks = []; for (let k = -4; k <= 4; k++) ticks.push(-w / 2, k * 9, 0, -w / 2 + (k % 2 ? 5 : 10), k * 9, 0, w / 2, k * 9, 0, w / 2 - (k % 2 ? 5 : 10), k * 9, 0);
    const tg = new THREE.BufferGeometry(); tg.setAttribute("position", new THREE.Float32BufferAttribute(ticks, 3));
    const tl = new THREE.LineSegments(tg, new THREE.LineBasicMaterial({ color: 0x9aa6c0, transparent: true, opacity: .45 }));
    const ring = new THREE.Mesh(new THREE.RingGeometry(10, 11.2, 48), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false }));
    g.add(edges, pane, tl, ring); fx.scene.add(g); return { g, edges, pane, ring, z };
  });
  let li = 0, fireAt = 0;
  const fire = t => { fireAt = t; };
  fx.ctl.autoRotate = !reduce && FROZEN == null; fx.ctl.autoRotateSpeed = .25;
  const modes = ["LINK 1", "LINK 2", "LINK 3"];
  return {
    title: small ? "LINK CHECK  BEAM" : "LINK CHECK  ONE LINK, PART BY PART", rec: "TRACE", modes, hint: "DRAG TO TURN · CLICK FOR THE NEXT LINK", hintS: "DRAG · TAP NEXT LINK",
    click(t) { li = (li + 1) % LINKS.length; fx.mi = li; fire(t); },
    update(t) {
      const L = LINKS[li], k = (t - fireAt - 300) / 1700, head = L0 + (L1 - 20 - L0) * clamp(k, 0, 1);
      u.t.value = t / 1000; u.head.value = reduce ? L1 - 20 : head;
      u.badZ.value = L.bad >= 0 ? GZ[L.bad] : -1e4; const past = L.bad >= 0 && u.head.value < GZ[L.bad];
      u.red.value = past ? 1 : 0; u.bend.value = past ? ease((GZ[L.bad] - u.head.value) / 160) : 0;
      gates.forEach((g, i) => { const hitk = clamp(1 - (u.head.value - g.z + 0) / -1, 0, 1), passed = u.head.value < g.z, bad = i === L.bad && passed;
        const since = passed ? (g.z - u.head.value) / 80 : 0; g.ring.material.opacity = passed ? Math.max(0, 1 - since) * .9 : 0; g.ring.scale.setScalar(1 + since * 4);
        g.edges.material.color.set(bad ? 0xff4a5a : (passed ? 0xd8e2ff : 0x7d879c)); g.edges.material.opacity = passed ? .95 : .45; g.pane.material.color.set(bad ? 0xff3344 : 0x9fb4ff); g.pane.material.opacity = bad ? .12 : (passed ? .06 : .03);
        g.ring.material.color.set(bad ? 0xff4a5a : 0xffffff); void hitk; });
      if (!fireAt && t > 200 && FROZEN == null) fire(200);
    },
    hud(h) {
      const L = LINKS[li], o = h.o;
      // the link itself, parts lit as the beam passes them
      o.font = `500 ${h.small ? 10 : 12}px ${MONO}`; let x = 24; const y = 50;
      L.parts.forEach((p, i) => { const passed = u.head.value < GZ[i], bad = i === L.bad && passed; const w = o.measureText(p).width;
        o.fillStyle = bad ? "rgba(255,90,100,1)" : passed ? "rgba(236,236,237,1)" : "rgba(236,236,237,.35)"; o.textAlign = "left"; o.textBaseline = "middle"; o.fillText(p, x, y);
        if (bad) { o.fillStyle = "rgba(255,90,100,.9)"; o.fillRect(x, y + 9, w, 1.5); } x += w; });
      const names = ["SCHEME", "SUBDOMAIN", "DOMAIN", "PATH", "QUERY"];
      gates.forEach((g, i) => { const passed = u.head.value < g.z; if (h.small && i % 2) return; const p = fx.project([-(130 - i * 6) / 2, (92 - i * 4) / 2 + 8, g.z]); if (!p) return;
        h.txt(names[i] + (passed ? (i === L.bad ? " ✕" : " ✓") : ""), p[0], p[1], i === L.bad && passed ? "rgba(255,90,100,1)" : passed ? "rgba(236,236,237,.95)" : "rgba(236,236,237,.45)", 8.5); });
      const done = u.head.value <= L1 - 10 || reduce;
      if (L.bad >= 0 && u.head.value < GZ[L.bad]) h.callout(fx.project([0, 0, GZ[L.bad]]), h.small ? "LOOK-ALIKE DOMAIN" : L.flag, "rgba(255,90,100,1)", 1, -62);
      if (done) { const c = L.bad >= 0 ? "rgba(255,90,100,1)" : "rgba(93,192,130,1)"; h.tag(24, h.H - 46, (L.bad >= 0 ? "VERDICT: " : "VERDICT: ") + L.verdict + " · EXAMPLE", c, false); if (L.bad < 0 && !h.small) h.txt(L.flag, 24, h.H - 66, "rgba(93,192,130,1)", 9); }
    }
  };
}

/* =====================================================================================================
   SCAM RADAR · glitch — an example scam message held in a phone frame. It is made of light points and
   it breaks up: RGB split, torn rows, blocks that jump. Between bursts the parts that gave it away light up.
   Pointer over it makes it glitch harder; click runs the scan again.
   ===================================================================================================== */
function glitch(fx) {
  fx.scene.background = new THREE.Color(0x020204); fx.bloom.strength = .9; fx.bloom.threshold = .08; fx.bloom.radius = .45;
  fx.cam.fov = 34; fx.cam.position.set(0, 0, 900); fx.ctl.target.set(0, 0, 0); fx.ctl.minAzimuthAngle = -.6; fx.ctl.maxAzimuthAngle = .6; fx.ctl.minPolarAngle = 1.1; fx.ctl.maxPolarAngle = 2.05;
  const MSG = ["+44 7700 900•••   now", "", "Your parcel is held at", "customs. Pay the £1.99", "fee today or it will be", "returned:", "parcel-fee-uk.top/pay", "", "Reply STOP to opt out"];
  const FLAG = { 1: [6], 2: [3, 4], 0: [0] };   // 0 sender, 1 link, 2 urgency+money
  const tp = textPoints(MSG, { w: 760, size: 40, lh: 1.42, step: small ? 3 : 2, x0: 40 });
  const n = tp.pts.length / 4, P = new Float32Array(n * 3), R = new Float32Array(n), Ln = new Float32Array(n);
  for (let i = 0; i < n; i++) { P[i * 3] = tp.pts[i * 4]; P[i * 3 + 1] = tp.pts[i * 4 + 1]; P[i * 3 + 2] = (Math.random() - .5) * 3; R[i] = Math.random(); Ln[i] = tp.pts[i * 4 + 3]; }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(P, 3)); g.setAttribute("seed", new THREE.BufferAttribute(R, 1)); g.setAttribute("line", new THREE.BufferAttribute(Ln, 1));
  const u = { t: { value: 0 }, glitch: { value: 0 }, flagA: { value: -1 }, flagB: { value: -1 }, flagC: { value: -1 }, reveal: { value: 0 }, build: { value: 0 } };
  const m = new THREE.Points(g, pointsMat(`${NOISE} uniform float t, glitch, flagA, flagB, flagC, reveal, build; attribute float seed; attribute float line; varying vec3 vC;
    void main(){ vec3 p = position; float row = floor(p.y/7.); float gl = glitch;
      float tear = step(.82, h1(row*3.1 + floor(t*14.)))*gl; p.x += (h1(row + floor(t*20.))-.5)*160.*tear;
      float blk = step(.9, h2(floor(p.xy/vec2(60.,28.)) + floor(t*9.)))*gl; p.xy += (vec2(h1(row*7.+floor(t*9.)), h1(row*3.+5.))-.5)*vec2(90.,24.)*blk;
      p.z += (seed-.5)*gl*120.;
      float b = clamp(build*1.4 - seed*.4, 0., 1.); p = mix(p + vec3((seed-.5)*900., (fract(seed*7.)-.5)*600., (fract(seed*13.)-.5)*800.), p, b*b*(3.-2.*b));
      bool fl = abs(line-flagA)<.5 || abs(line-flagB)<.5 || abs(line-flagC)<.5;
      vec3 c = fl ? mix(vec3(.9,.92,1.), vec3(1.,.22,.3), reveal) : vec3(.8,.83,.92)*(1.-reveal*.5);
      vC = c*(.75+.25*seed);
      vec4 mv = modelViewMatrix*vec4(p,1.); gl_Position = projectionMatrix*mv; gl_PointSize = clamp(${small ? "2.6" : "2.3"}*900./-mv.z, 1., 5.); }`,
    `varying vec3 vC; void main(){ vec2 d=gl_PointCoord-.5; if(dot(d,d)>.25) discard; gl_FragColor=vec4(vC,1.); }`, u));
  m.frustumCulled = false;
  /* phone frame */
  const PW = 820, PH = tp.h + 170, frame = new THREE.Group();
  const shape = new THREE.Shape(), r = 46, x0 = -PW / 2, y0 = -PH / 2;
  shape.moveTo(x0 + r, y0); shape.lineTo(x0 + PW - r, y0); shape.quadraticCurveTo(x0 + PW, y0, x0 + PW, y0 + r); shape.lineTo(x0 + PW, y0 + PH - r); shape.quadraticCurveTo(x0 + PW, y0 + PH, x0 + PW - r, y0 + PH); shape.lineTo(x0 + r, y0 + PH); shape.quadraticCurveTo(x0, y0 + PH, x0, y0 + PH - r); shape.lineTo(x0, y0 + r); shape.quadraticCurveTo(x0, y0, x0 + r, y0);
  const outline = new THREE.Line(new THREE.BufferGeometry().setFromPoints(shape.getPoints(64)), new THREE.LineBasicMaterial({ color: 0x8890a6, transparent: true, opacity: .6 }));
  const bubble = new THREE.Mesh(new THREE.PlaneGeometry(PW - 70, tp.h + 30), new THREE.MeshBasicMaterial({ color: 0x1a1d2a, transparent: true, opacity: .55 })); bubble.position.set(0, -24, -4);
  frame.add(outline, bubble, m); m.position.y = -24; fx.scene.add(frame);
  const scan = new THREE.Mesh(new THREE.PlaneGeometry(PW - 40, 3), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: .0, blending: THREE.AdditiveBlending })); scan.position.z = 6; frame.add(scan);
  /* glitch post: RGB split + scanlines + row tears on the final image */
  const post = new ShaderPass({ uniforms: { tDiffuse: { value: null }, t: { value: 0 }, amt: { value: 0 } },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: `${NOISE} uniform sampler2D tDiffuse; uniform float t, amt; varying vec2 vUv;
      void main(){ vec2 uv = vUv; float row = floor(uv.y*90.); float tear = step(.86, h1(row + floor(t*18.)))*amt; uv.x += (h1(row*1.7+floor(t*30.))-.5)*.06*tear;
        float s = .006*amt + .0012; vec3 c = vec3(texture2D(tDiffuse, uv + vec2(s,0.)).r, texture2D(tDiffuse, uv).g, texture2D(tDiffuse, uv - vec2(s,0.)).b);
        c *= .92 + .08*sin(vUv.y*900.); c += (h2(vUv*vec2(800.,600.)+t)-.5)*.05*(.3+amt);
        gl_FragColor = vec4(c,1.); }` });
  let scanAt = 300;
  const order = [0, 1, 2], fl = [["SENDER", "NUMBER NOT FROM THE SERVICE · REPORTED 214×"], ["LINK", "DOMAIN 2 DAYS OLD · NOT THE COURIER"], ["PRESSURE", "SMALL FEE + DEADLINE = CLASSIC PARCEL SCAM"]];
  return {
    post, title: small ? "SCAM RADAR  SCAN" : "SCAM RADAR  ONE MESSAGE, SCANNED", rec: "SCAN", hint: "HOVER TO BREAK IT · CLICK TO SCAN AGAIN", hintS: "TAP TO SCAN AGAIN",
    click(t) { scanAt = t; },
    resize(W, H) { const fit = Math.max(PW / (W / H) * 1.15, PH * 1.18); fx.cam.position.setLength(fit / (2 * Math.tan(fx.cam.fov * Math.PI / 360))); },
    update(t) {
      const k = t - scanAt; u.t.value = t / 1000; post.uniforms.t.value = t / 1000; u.build.value = reduce ? 1 : ease((t) / 1600);
      let gl = 0; if (k > 0 && k < 900) gl = Math.sin(k / 900 * Math.PI) * 1.0; const burst = (t % 5200) > 4800 ? .7 : 0; gl = Math.max(gl, burst, fx.ptr.in && FROZEN == null ? .35 + .3 * Math.sin(t / 70) ** 2 : 0);
      if (reduce) gl = 0; u.glitch.value = gl; post.uniforms.amt.value = gl;
      const step = clamp(Math.floor((k - 900) / 900), -1, 2); u.flagA.value = step >= 0 ? FLAG[order[0]][0] : -1; u.flagB.value = step >= 1 ? FLAG[order[1]][0] : -1; u.flagC.value = step >= 2 ? FLAG[order[2]][0] : -1;
      if (step >= 2) u.flagC.value = FLAG[2][0]; u.reveal.value = clamp((k - 900) / 400, 0, 1);
      const sy = PH / 2 - ((k / 1800) % 1) * PH; scan.position.y = sy; scan.material.opacity = k < 1800 ? .55 : 0;
      if (FROZEN == null && !fx.dragged) { frame.rotation.y = Math.sin(t / 4000) * .12; frame.rotation.x = Math.sin(t / 5300) * .05; }
    },
    hud(h) {
      const k = fx.time() - scanAt, step = clamp(Math.floor((k - 900) / 900), -1, 2);
      const ly = i => -24 + tp.h / 2 - 16 - 20 - i * 40 * 1.42, anchors = [[-250, ly(0)], [100, ly(6)], [150, ly(3)]];
      for (let i = 0; i <= step; i++) { const a = anchors[i], v = new THREE.Vector3(a[0], a[1], 0).applyMatrix4(frame.matrixWorld);
        h.callout(fx.project(v), h.small ? fl[i][0] : fl[i][0] + " · " + fl[i][1] + " · EXAMPLE", "rgba(255,90,100,1)", i === 2 ? 1 : (i === 1 ? 1 : -1), i === 1 ? 46 : -30, h.small ? .6 : 1); }
      if (step >= 2) h.tag(24, h.H - 46, "VERDICT: LIKELY SCAM · PARCEL FEE · EXAMPLE", "rgba(255,90,100,1)", false);
    }
  };
}

/* =====================================================================================================
   CRYPTO TRAIL · filaments — wallets as glowing knots joined by bundles of blue filaments; value flows
   along them hop by hop until the trail reaches a sanctioned address (red). Click traces it again.
   ===================================================================================================== */
function filaments(fx) {
  fx.scene.background = new THREE.Color(0x010207); fx.bloom.strength = .7; fx.bloom.radius = .45; fx.bloom.threshold = .12;
  fx.cam.fov = 40; fx.cam.position.set(0, 120, 520); fx.ctl.target.set(0, 0, 0); fx.ctl.autoRotate = !reduce && FROZEN == null; fx.ctl.autoRotateSpeed = .35;
  const rnd = (() => { let a = 7; return () => (a = (a * 16807) % 2147483647) / 2147483647; })();
  const N = [{ p: [-300, 0, 0], h: 0, name: "START WALLET" }];
  const hops = [3, 4, 3, 1];
  hops.forEach((k, h) => { for (let i = 0; i < k; i++) N.push({ p: [-300 + (h + 1) * 150, (i - (k - 1) / 2) * 95 + (rnd() - .5) * 30, (rnd() - .5) * 160], h: h + 1 }); });
  const last = N.length - 1; N[last].p = [310, 10, 0]; N[last].bad = true; N[last].name = "SANCTIONED ADDRESS · PUBLIC LIST";
  const E = []; for (let h = 1; h <= hops.length; h++) { const cur = N.filter(n => n.h === h), prev = N.filter(n => n.h === h - 1); cur.forEach(c => { const ps = prev.slice().sort(() => rnd() - .5).slice(0, h === hops.length ? prev.length : 1 + (rnd() < .4 ? 1 : 0)); ps.forEach(pv => E.push([N.indexOf(pv), N.indexOf(c), h])); }); }
  const path = [0]; for (let h = 1; h <= hops.length; h++) { const e = E.filter(e => e[0] === path[path.length - 1] && e[2] === h); const pick = h === hops.length ? E.find(e => e[2] === h && path.includes(e[0])) || e[0] : e[0] || E.find(x => x[2] === h); if (!pick) break; if (!path.includes(pick[0])) path.push(pick[0]); path.push(pick[1]); }
  const onPath = (a, b) => { for (let i = 0; i < path.length - 1; i++) if (path[i] === a && path[i + 1] === b) return true; return false; };
  const u = { t: { value: 0 }, prog: { value: 0 } };
  const F = small ? 22 : 46, SEG = 48, pos = [], aU = [], aH = [], aS = [], aP = [];
  E.forEach(([a, b, h]) => { const A = new THREE.Vector3(...N[a].p), B = new THREE.Vector3(...N[b].p), hot = onPath(a, b) ? 1 : 0;
    for (let f = 0; f < F; f++) { const sp = (rnd() - .5) * 2, sz = (rnd() - .5) * 2, seed = rnd(), bulge = 14 + rnd() * 26;
      const mid = A.clone().lerp(B, .5).add(new THREE.Vector3(0, sp * bulge, sz * bulge));
      const curve = new THREE.QuadraticBezierCurve3(A, mid, B), pts = curve.getPoints(SEG);
      for (let i = 0; i < SEG; i++) { [pts[i], pts[i + 1]].forEach((q, k) => { pos.push(q.x, q.y, q.z); aU.push((i + k) / SEG); aH.push(h); aS.push(seed); aP.push(hot); }); } } });
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("u", new THREE.Float32BufferAttribute(aU, 1)); g.setAttribute("hop", new THREE.Float32BufferAttribute(aH, 1)); g.setAttribute("seed", new THREE.Float32BufferAttribute(aS, 1)); g.setAttribute("hot", new THREE.Float32BufferAttribute(aP, 1));
  const lines = new THREE.LineSegments(g, new THREE.ShaderMaterial({ uniforms: u, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `uniform float t, prog; attribute float u; attribute float hop; attribute float seed; attribute float hot; varying float vA; varying vec3 vC;
      void main(){ vec3 p = position; p.y += sin(u*9.+t*1.3+seed*20.)*2.*sin(u*3.1416); p.z += cos(u*7.+t*1.1+seed*13.)*2.*sin(u*3.1416);
        float reach = clamp(prog - (hop-1.), 0., 1.); float shown = step(u, reach);
        float flow = pow(.5+.5*sin((u*14. - t*3.5 - seed*6.)), 8.);
        float last = step(3.5, hop);
        vC = mix(vec3(.25,.5,1.), vec3(.55,.85,1.), seed); if (hot > .5 && last > .5) vC = mix(vC, vec3(1.,.25,.35), .85);
        vA = shown*((.025 + .05*seed) + flow*(.12 + .4*hot)) * (hot > .5 ? 1.5 : .7);
        gl_Position = projectionMatrix*modelViewMatrix*vec4(p,1.); }`,
    fragmentShader: `varying float vA; varying vec3 vC; void main(){ gl_FragColor = vec4(vC*vA, 1.); }` }));
  lines.frustumCulled = false; fx.scene.add(lines);
  const knots = N.map((n, i) => { const m = new THREE.Mesh(new THREE.IcosahedronGeometry(n.bad ? 9 : (i === 0 ? 8 : 5), 1), new THREE.MeshBasicMaterial({ color: n.bad ? 0xff3a4a : 0xbfd8ff, wireframe: true, transparent: true, opacity: .9 }));
    const core = new THREE.Mesh(new THREE.SphereGeometry(n.bad ? 4.5 : 2.6, 16, 12), new THREE.MeshBasicMaterial({ color: n.bad ? 0xff5060 : 0xffffff })); m.add(core); m.position.set(...n.p); fx.scene.add(m); return m; });
  const dust = new Float32Array(3000 * 3); for (let i = 0; i < 3000; i++) { dust[i * 3] = (rnd() - .5) * 1400; dust[i * 3 + 1] = (rnd() - .5) * 700; dust[i * 3 + 2] = (rnd() - .5) * 900; }
  const dg = new THREE.BufferGeometry(); dg.setAttribute("position", new THREE.BufferAttribute(dust, 3)); fx.scene.add(new THREE.Points(dg, new THREE.PointsMaterial({ color: 0x5577aa, size: 1.2, sizeAttenuation: false, transparent: true, opacity: .45 })));
  let at = 0;
  return {
    title: small ? "CRYPTO TRAIL" : "CRYPTO TRAIL  4 HOPS, PUBLIC LEDGER", rec: "TRACE", hint: "DRAG TO TURN · CLICK TO TRACE AGAIN", hintS: "DRAG · TAP TO TRACE",
    click(t) { at = t; },
    update(t) { u.t.value = t / 1000; u.prog.value = reduce ? 9 : (t - at) / 1100; knots.forEach((k, i) => { const h = N[i].h, on = u.prog.value > h - .05 ? 1 : .25; k.material.opacity = on * .9; k.rotation.y = t / 2000 + i; k.children[0].material.opacity = on; k.scale.setScalar(N[i].bad && u.prog.value > hops.length ? 1 + .25 * Math.sin(t / 160) : 1); }); },
    hud(h) {
      const p = u.prog.value; h.callout(fx.project(N[0].p), "WALLET 0x7a3f…e19c · EXAMPLE", "rgba(191,216,255,1)", -1, -34, h.small ? .5 : 1);
      if (p > hops.length) h.callout(fx.project(N[last].p), h.small ? "SANCTIONED · 4 HOPS" : "SANCTIONED ADDRESS · OFFICIAL LIST · 4 HOPS AWAY", "rgba(255,90,100,1)", -1, -44, h.small ? .5 : 1);
      if (!h.small) for (let k = 1; k <= hops.length; k++) { const x = N.find(n => n.h === k).p[0]; const q = fx.project([x, -230, 0]); if (q) h.txt("HOP " + k + (p > k ? " ✓" : ""), q[0], q[1], p > k ? "rgba(236,236,237,.9)" : "rgba(236,236,237,.35)", 8.5, "center"); }
      if (p > hops.length + .5) h.tag(24, h.H - 46, "A LEAD, NOT PROOF · EXCHANGES AND MIXERS ALSO MOVE MONEY", "rgba(223,204,102,1)", false);
    }
  };
}

/* =====================================================================================================
   REAL COMPANY · geometric UI — the company as a wireframe solid inside turning rings; around it float the
   panels of what the public registers say (registry, filings, contracts, sanctions lists, address, directors).
   Click brings the next panel to the front.
   ===================================================================================================== */
function panelTex(lines, accent, w = 512, h = 300) {
  const c = document.createElement("canvas"); c.width = w; c.height = h; const g = c.getContext("2d");
  g.fillStyle = "rgba(8,9,14,.82)"; g.fillRect(0, 0, w, h); g.strokeStyle = accent; g.lineWidth = 2; g.strokeRect(1, 1, w - 2, h - 2);
  g.fillStyle = accent; g.fillRect(0, 0, w, 44); g.fillStyle = "#05060a"; g.font = `600 22px ${MONO}`; g.textBaseline = "middle"; g.fillText(lines[0], 18, 23);
  g.font = `400 21px ${MONO}`; lines.slice(1).forEach((s, i) => { g.fillStyle = i % 2 ? "rgba(236,236,237,.7)" : "rgba(236,236,237,.95)"; g.fillText(s, 18, 78 + i * 34); });
  for (let i = 0; i < 18; i++) { g.fillStyle = "rgba(236,236,237,.25)"; g.fillRect(w - 26, 58 + i * 12, 8 * ((i * 7) % 3 + 1) / 3, 2); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}
function geoui(fx) {
  fx.scene.background = new THREE.Color(0x030305); fx.bloom.strength = .55; fx.bloom.threshold = .35; fx.bloom.radius = .4;
  fx.cam.fov = 36; fx.cam.position.set(0, 60, 640); fx.ctl.target.set(0, 0, 0); fx.ctl.minPolarAngle = 1.0; fx.ctl.maxPolarAngle = 2.1;
  const core = new THREE.Group(); fx.scene.add(core);
  const ico = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(70, 1)), new THREE.LineBasicMaterial({ color: 0xd8dcff, transparent: true, opacity: .8 }));
  const oct = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.OctahedronGeometry(40, 0)), new THREE.LineBasicMaterial({ color: 0xb9a6ff }));
  const dots = new THREE.Points(new THREE.IcosahedronGeometry(70, 1), new THREE.PointsMaterial({ color: 0xffffff, size: 3, sizeAttenuation: false }));
  core.add(ico, oct, dots);
  const rings = [110, 150, 205].map((r, i) => { const pts = []; const n = 180; for (let k = 0; k < n; k++) { if (i === 1 && k % 6 > 3) continue; const a0 = k / n * TAU, a1 = (k + (i === 2 ? .3 : 1)) / n * TAU; pts.push(Math.cos(a0) * r, 0, Math.sin(a0) * r, Math.cos(a1) * r, 0, Math.sin(a1) * r); }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3)); const l = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x8a8fa6, transparent: true, opacity: .55 - i * .1 })); l.rotation.x = .35 + i * .12; l.rotation.z = (i - 1) * .18; fx.scene.add(l); return l; });
  const ticks = []; for (let k = 0; k < 72; k++) { const a = k / 72 * TAU, r0 = 240, r1 = k % 6 ? 248 : 262; ticks.push(Math.cos(a) * r0, Math.sin(a) * r0, 0, Math.cos(a) * r1, Math.sin(a) * r1, 0); }
  const tg = new THREE.BufferGeometry(); tg.setAttribute("position", new THREE.Float32BufferAttribute(ticks, 3)); const dial = new THREE.LineSegments(tg, new THREE.LineBasicMaterial({ color: 0x6d7287, transparent: true, opacity: .6 })); fx.scene.add(dial);
  const P = [
    ["REGISTRY", "Northwind Trading Ltd", "No. 0841 2290 · active", "since 2011 · EXAMPLE"],
    ["FILINGS", "accounts filed 2025", "turnover 4.2M · staff 38", "on time 12/13 yrs"],
    ["DIRECTORS", "2 directors · 1 secretary", "public names held back", "until legal review"],
    ["CONTRACTS", "6 public awards", "EUR 1.9M total", "2 single-bid · a lead"],
    ["SANCTIONS", "0 matches", "EU · UK · UN · US lists", "checked today"],
    ["ADDRESS", "shared by 214 firms", "registered agent", "common, often innocent"]];
  const acc = ["#b9a6ff", "#7fa3e6", "#9aa0b4", "#dfcc66", "#5dc082", "#eb9974"];
  const panels = P.map((L, i) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(150, 88), new THREE.MeshBasicMaterial({ map: panelTex(L, acc[i]), transparent: true, side: THREE.DoubleSide, depthWrite: false })); fx.scene.add(m);
    const lg = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]); const ln = new THREE.Line(lg, new THREE.LineBasicMaterial({ color: new THREE.Color(acc[i]), transparent: true, opacity: .6 })); fx.scene.add(ln); return { m, ln, a: i / P.length * TAU }; });
  let focus = 0, rot = 0, rotTo = 0, at = 0;
  return {
    title: small ? "REAL COMPANY" : "REAL COMPANY  WHAT THE PUBLIC RECORDS SAY", rec: "CHECK", hint: "DRAG TO TURN · CLICK FOR THE NEXT RECORD", hintS: "DRAG · TAP NEXT", modes: small ? null : P.map(p => p[0]),
    click(t) { focus = (focus + 1) % P.length; fx.mi = focus; rotTo = -focus / P.length * TAU; at = t; },
    update(t, dt) {
      const k = reduce ? 1 : ease(t / 1600); core.rotation.y = t / 3000; core.rotation.x = Math.sin(t / 4000) * .3; oct.rotation.y = -t / 1500; core.scale.setScalar(.2 + .8 * k);
      rings.forEach((r, i) => { r.rotation.y = t / (2600 + i * 1700) * (i % 2 ? -1 : 1); }); dial.rotation.z = -t / 9000;
      if (FROZEN == null && !reduce) rotTo -= dt * .00005; rot += (rotTo - rot) * .05;
      panels.forEach((p, i) => { const a = p.a + rot, R = 290 * k, front = Math.cos(a);
        p.m.position.set(Math.sin(a) * R, (i % 2 ? 60 : -60) + Math.sin(t / 1500 + i) * 6, Math.cos(a) * R * .7);
        p.m.lookAt(fx.cam.position); const isF = i === focus; p.m.scale.setScalar((isF ? 1.18 : .9) * k); p.m.material.opacity = (.35 + .65 * (front * .5 + .5)) * k;
        const pa = p.ln.geometry.attributes.position; pa.setXYZ(0, 0, 0, 0); pa.setXYZ(1, p.m.position.x * .82, p.m.position.y * .82, p.m.position.z * .82); pa.needsUpdate = true; p.ln.material.opacity = isF ? .9 : .25; });
    },
    hud(h) { const o = h.o, a = clamp((fx.time() - 1400) / 600, 0, 1); o.globalAlpha = a; h.txt("NORTHWIND TRADING LTD · EXAMPLE", h.W / 2, 50, "rgba(236,236,237,.95)", 9.5, "center", 500); if (!h.small) h.txt("A FLAG IS A LEAD, NOT AN ACCUSATION", h.W / 2, h.H - 46, "rgba(223,204,102,.9)", 8.5, "center"); o.globalAlpha = 1; }
  };
}

/* =====================================================================================================
   INFRA X-RAY · xray — websites as wireframe blocks on a grid. An x-ray plane sweeps across: where it
   passes, the shared analytics IDs and servers show as beams joining sites into one cluster.
   ===================================================================================================== */
function xray(fx) {
  fx.scene.background = new THREE.Color(0x020306); fx.bloom.strength = .8; fx.bloom.threshold = .1; fx.bloom.radius = .5;
  fx.cam.fov = 38; fx.cam.position.set(330, 300, 380); fx.ctl.target.set(0, 0, 0); fx.ctl.maxPolarAngle = 1.35; fx.ctl.autoRotate = !reduce && FROZEN == null; fx.ctl.autoRotateSpeed = .3;
  const rnd = (() => { let a = 11; return () => (a = (a * 16807) % 2147483647) / 2147483647; })();
  const sites = [], G = 7, SP = 70;
  for (let i = 0; i < G; i++) for (let j = 0; j < G; j++) { if (rnd() < .25) continue; const h = 14 + rnd() * 50, x = (i - (G - 1) / 2) * SP + (rnd() - .5) * 18, z = (j - (G - 1) / 2) * SP + (rnd() - .5) * 18; sites.push({ x, z, h, cl: -1 }); }
  const clusters = [[0, 3, 7, 12, 18], [5, 9, 22, 27], [15, 30, 33]];
  clusters.forEach((c, k) => c.forEach(i => { if (sites[i]) sites[i].cl = k; }));
  const ccol = [0x7fa3e6, 0xeb9974, 0xb9a6ff];
  const grid = new THREE.GridHelper(G * SP + 60, 28, 0x23252e, 0x15161c); fx.scene.add(grid);
  const u = { sweep: { value: -400 } };
  const blocks = sites.map(s => { const geo = new THREE.BoxGeometry(34, s.h, 34); const e = new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: 0x9aa0b4, transparent: true, opacity: .55 }));
    const f = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: 0x0b0d14, transparent: true, opacity: .85 })); const g = new THREE.Group(); g.add(f, e); g.position.set(s.x, s.h / 2, s.z); fx.scene.add(g); return { g, e, s }; });
  const beams = []; clusters.forEach((c, k) => { for (let a = 0; a < c.length; a++) for (let b = a + 1; b < c.length; b++) { const A = sites[c[a]], B = sites[c[b]]; if (!A || !B) continue;
    const mid = new THREE.Vector3((A.x + B.x) / 2, Math.max(A.h, B.h) + 40 + rnd() * 50, (A.z + B.z) / 2); const cur = new THREE.QuadraticBezierCurve3(new THREE.Vector3(A.x, A.h, A.z), mid, new THREE.Vector3(B.x, B.h, B.z));
    const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints(cur.getPoints(40)), new THREE.LineBasicMaterial({ color: ccol[k], transparent: true, opacity: 0 })); fx.scene.add(l); beams.push({ l, k, x: Math.min(A.x, B.x) }); } });
  const plane = new THREE.Mesh(new THREE.PlaneGeometry(G * SP + 80, 180), new THREE.MeshBasicMaterial({ color: 0x9fd0ff, transparent: true, opacity: .07, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false }));
  plane.rotation.y = Math.PI / 2; plane.position.y = 90; fx.scene.add(plane);
  const edge = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(G * SP + 80, 180)), new THREE.LineBasicMaterial({ color: 0xbfe0ff })); edge.rotation.y = Math.PI / 2; edge.position.y = 90; fx.scene.add(edge);
  let at = 0, mode = 0;
  return {
    title: small ? "INFRA X-RAY" : "INFRA X-RAY  SHARED IDS AND SERVERS", rec: "SCAN", modes: ["ANALYTICS ID", "SERVER", "CERTIFICATE"], hint: "DRAG TO TURN · CLICK TO SCAN FOR THE NEXT LINK TYPE", hintS: "DRAG · TAP NEXT",
    click(t) { at = t; mode = (mode + 1) % 3; fx.mi = mode; },
    update(t) { const x = reduce ? 400 : -300 + ((t - at) / 4200) * 700; const sx = clamp(x, -300, 400); plane.position.x = edge.position.x = sx; plane.visible = edge.visible = x < 390;
      blocks.forEach(b => { const hit = b.s.x < sx, on = hit && b.s.cl >= 0 && (b.s.cl === mode || mode === -1 || true); b.e.material.color.set(hit && b.s.cl >= 0 ? ccol[b.s.cl] : 0x9aa0b4); b.e.material.opacity = hit ? (b.s.cl >= 0 ? 1 : .35) : .55; void on; });
      beams.forEach(b => { b.l.material.opacity = b.x < sx ? (b.k === mode ? 1 : .35) : 0; }); },
    hud(h) { const names = ["UA-4471902 · 5 SITES", "SERVER 203.0.113.7 · 4 SITES", "SAME CERTIFICATE · 3 SITES"];
      clusters.forEach((c, k) => { const s = sites[c[0]]; if (!s || plane.position.x < s.x) return; h.callout(fx.project([s.x, s.h + 4, s.z]), names[k] + " · EXAMPLE", k === mode ? ["rgba(127,163,230,1)", "rgba(235,153,116,1)", "rgba(185,166,255,1)"][k] : "rgba(236,236,237,.6)", k === 1 ? -1 : 1, -30 - k * 6, h.small ? .5 : 1); });
      if (plane.position.x > 380 && !h.small) h.txt("SHARED SET-UP IS COMMON (AGENCIES, HOSTS) · A LEAD, NOT PROOF", 24, h.H - 46, "rgba(223,204,102,.95)", 9); }
  };
}

/* =====================================================================================================
   MEDIA · galaxy — outlets as stars of a spiral galaxy; each arm is one owner group. Public money (ads,
   subsidies) falls in toward the owners as bright streams. Click picks the next owner arm.
   ===================================================================================================== */
function galaxy(fx) {
  fx.scene.background = new THREE.Color(0x010103); fx.bloom.strength = 1.0; fx.bloom.threshold = .05; fx.bloom.radius = .65;
  fx.cam.fov = 40; fx.cam.position.set(0, 330, 430); fx.ctl.target.set(0, 0, 0); fx.ctl.autoRotate = !reduce && FROZEN == null; fx.ctl.autoRotateSpeed = .45; fx.ctl.maxPolarAngle = 1.4;
  const ARMS = 4, N = small ? 26000 : 60000, P = new Float32Array(N * 3), A = new Float32Array(N), S = new Float32Array(N), R = new Float32Array(N);
  for (let i = 0; i < N; i++) { const arm = i % ARMS, r = Math.pow(Math.random(), .7) * 300 + 8, a = arm / ARMS * TAU + r * .018 + (Math.random() - .5) * (.55 - r / 900), y = (Math.random() - .5) * (24 - r / 16) * Math.random();
    const off = (Math.random() - .5) * r * .12; P[i * 3] = Math.cos(a) * r + off; P[i * 3 + 1] = y; P[i * 3 + 2] = Math.sin(a) * r + off; A[i] = arm; S[i] = Math.random(); R[i] = r; }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(P, 3)); g.setAttribute("arm", new THREE.BufferAttribute(A, 1)); g.setAttribute("seed", new THREE.BufferAttribute(S, 1)); g.setAttribute("rad", new THREE.BufferAttribute(R, 1));
  const u = { t: { value: 0 }, sel: { value: 0 }, build: { value: 0 }, px: { value: 1 } };
  const pts = new THREE.Points(g, pointsMat(`uniform float t, sel, build, px; attribute float arm; attribute float seed; attribute float rad; varying vec3 vC;
    void main(){ vec3 p = position; float sp = t*.05*(80./(rad+40.)); float c = cos(sp), s = sin(sp); p.xz = mat2(c,-s,s,c)*p.xz; p *= .2 + .8*build;
      vec3 cols[4]; cols[0]=vec3(.55,.7,1.); cols[1]=vec3(1.,.72,.55); cols[2]=vec3(.75,.65,1.); cols[3]=vec3(.6,.95,.8);
      vec3 col = arm<.5?cols[0]:arm<1.5?cols[1]:arm<2.5?cols[2]:cols[3]; float on = abs(arm-sel)<.5 ? 1. : .3;
      float core = exp(-rad/60.); vC = mix(col*on, vec3(1.,.95,.85), core*.7)*(.35+.65*seed)*(.6 + 1.2*core) * .55;
      vec4 mv = modelViewMatrix*vec4(p,1.); gl_Position = projectionMatrix*mv; gl_PointSize = clamp(px*(seed>.985?3.4:1.3)*420./-mv.z, .8, 5.); }`,
    `varying vec3 vC; void main(){ vec2 d=gl_PointCoord-.5; float r=dot(d,d); if(r>.25) discard; gl_FragColor=vec4(vC*(1.-r*3.),1.); }`, u));
  pts.frustumCulled = false; fx.scene.add(pts);
  const M = 1400, MP = new Float32Array(M * 3), MS = new Float32Array(M); for (let i = 0; i < M; i++) { MS[i] = Math.random(); }
  const mg = new THREE.BufferGeometry(); mg.setAttribute("position", new THREE.BufferAttribute(MP, 3)); mg.setAttribute("seed", new THREE.BufferAttribute(MS, 1));
  const um = { t: { value: 0 }, sel: { value: 0 } };
  const money = new THREE.Points(mg, pointsMat(`uniform float t, sel; attribute float seed; varying float vA;
    void main(){ float k = fract(seed*7.3 + t*(.08+.06*fract(seed*91.))); float a = sel/4.*6.2832 + 2.2 + (fract(seed*13.7)-.5)*.9; float r = 360.*(1.-k)+20. + (fract(seed*37.)-.5)*40.; float y = 140.*(1.-k)*(1.-k) + (fract(seed*53.)-.5)*30.*(1.-k);
      vec3 p = vec3(cos(a+k*1.6)*r, y, sin(a+k*1.6)*r); vA = sin(k*3.1416);
      vec4 mv = modelViewMatrix*vec4(p,1.); gl_Position = projectionMatrix*mv; gl_PointSize = clamp(2.2*420./-mv.z, 1., 4.); }`,
    `varying float vA; void main(){ vec2 d=gl_PointCoord-.5; if(dot(d,d)>.25) discard; gl_FragColor=vec4(vec3(1.,.85,.4)*vA, 1.); }`, um));
  money.frustumCulled = false; fx.scene.add(money);
  const owners = ["OWNER GROUP A · 14 OUTLETS", "OWNER GROUP B · 9 OUTLETS", "OWNER GROUP C · 6 OUTLETS", "INDEPENDENT · 22 OUTLETS"];
  let sel = 0;
  return {
    title: small ? "MEDIA OWNERSHIP" : "MEDIA  WHO OWNS WHAT, AND THE PUBLIC MONEY AROUND IT", rec: "MAP", modes: small ? null : ["A", "B", "C", "INDEPENDENT"], hint: "DRAG TO TURN · CLICK FOR THE NEXT OWNER", hintS: "DRAG · TAP NEXT",
    click() { sel = (sel + 1) % 4; fx.mi = sel; },
    resize(W) { u.px.value = W < 600 ? .8 : 1; },
    update(t) { u.t.value = um.t.value = t / 1000; u.sel.value = um.sel.value = sel; u.build.value = reduce ? 1 : ease(t / 2200); },
    hud(h) { const a = sel / 4 * TAU + 2.2 + .8, p = fx.project([Math.cos(a) * 170, 0, Math.sin(a) * 170]); h.callout(p, owners[sel] + " · EXAMPLE", "rgba(236,236,237,.95)", 1, -40, h.small ? .5 : 1);
      if (!h.small) h.txt("GOLD: PUBLIC ADVERTISING AND SUBSIDIES, FROM OFFICIAL SPENDING DATA · EXAMPLE", 24, h.H - 46, "rgba(255,216,102,.95)", 9); }
  };
}

/* =====================================================================================================
   BLUEPRINT · line drawings — each watchdog tool as a technical line drawing that draws itself, stroke by
   stroke, with dimension lines and the formula the tool uses. One object per tool:
     fair: bell surface of comparable contracts with one spike · copy: two documents, copied lines tied ·
     promise: a bridge, built only as far as the money went · courts: a court building and the gazette ·
     dip: two donors funding one school · mirror: a container ship between two ledgers ·
     elections: a ballot box and a digit histogram · profit: a thin tower against a wide factory
   Drag to turn; click redraws it.
   ===================================================================================================== */
class Lines {
  constructor() { this.p = []; this.o = []; this.k = []; this.n = 0; }
  seg(a, b, kind = 0) { this.p.push(...a, ...b); this.o.push(this.n, this.n); this.k.push(kind, kind); this.n++; }
  poly(pts, kind = 0, close = false) { for (let i = 0; i < pts.length - 1; i++) this.seg(pts[i], pts[i + 1], kind); if (close) this.seg(pts[pts.length - 1], pts[0], kind); }
  box(x, y, z, w, h, d, kind = 0) { const X = [x - w / 2, x + w / 2], Y = [y, y + h], Z = [z - d / 2, z + d / 2];
    const c = (i, j, k) => [X[i], Y[j], Z[k]]; [[0, 0, 0, 1, 0, 0], [1, 0, 0, 1, 0, 1], [1, 0, 1, 0, 0, 1], [0, 0, 1, 0, 0, 0], [0, 1, 0, 1, 1, 0], [1, 1, 0, 1, 1, 1], [1, 1, 1, 0, 1, 1], [0, 1, 1, 0, 1, 0], [0, 0, 0, 0, 1, 0], [1, 0, 0, 1, 1, 0], [1, 0, 1, 1, 1, 1], [0, 0, 1, 0, 1, 1]]
      .forEach(e => this.seg(c(e[0], e[1], e[2]), c(e[3], e[4], e[5]), kind)); }
  circle(cx, cy, cz, r, n = 48, kind = 0, axis = "y", a0 = 0, a1 = TAU) { const pts = []; for (let i = 0; i <= n; i++) { const a = a0 + (a1 - a0) * i / n, c = Math.cos(a) * r, s = Math.sin(a) * r; pts.push(axis === "y" ? [cx + c, cy, cz + s] : axis === "z" ? [cx + c, cy + s, cz] : [cx, cy + c, cz + s]); } this.poly(pts, kind); }
  cyl(x, y, z, r, h, n = 24, kind = 0) { this.circle(x, y, z, r, n, kind); this.circle(x, y + h, z, r, n, kind); for (let i = 0; i < 4; i++) { const a = i / 4 * TAU; this.seg([x + Math.cos(a) * r, y, z + Math.sin(a) * r], [x + Math.cos(a) * r, y + h, z + Math.sin(a) * r], kind); } }
  dim(a, b, off, kind = 2) { const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), O = new THREE.Vector3(...off), A2 = A.clone().add(O), B2 = B.clone().add(O), d = B2.clone().sub(A2).normalize().multiplyScalar(6), n = O.clone().normalize().multiplyScalar(4);
    this.seg(a, A2.clone().add(O.clone().normalize().multiplyScalar(5)).toArray(), kind); this.seg(b, B2.clone().add(O.clone().normalize().multiplyScalar(5)).toArray(), kind); this.seg(A2.toArray(), B2.toArray(), kind);
    this.seg(A2.toArray(), A2.clone().add(d).add(n).toArray(), kind); this.seg(A2.toArray(), A2.clone().add(d).sub(n).toArray(), kind); this.seg(B2.toArray(), B2.clone().sub(d).add(n).toArray(), kind); this.seg(B2.toArray(), B2.clone().sub(d).sub(n).toArray(), kind);
    return A2.clone().lerp(B2, .5).toArray(); }
  mesh(u) { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(this.p, 3)); g.setAttribute("ord", new THREE.Float32BufferAttribute(this.o.map(o => o / Math.max(1, this.n)), 1)); g.setAttribute("kind", new THREE.Float32BufferAttribute(this.k, 1));
    const m = new THREE.LineSegments(g, new THREE.ShaderMaterial({ uniforms: u, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      vertexShader: `uniform float prog, t; attribute float ord; attribute float kind; varying float vA; varying vec3 vC;
        void main(){ float on = smoothstep(ord, ord+.002, prog); float pen = exp(-pow((prog-ord)*90.,2.));
          vC = kind < .5 ? vec3(.86,.88,.95) : kind < 1.5 ? vec3(1.,.3,.38) : kind < 2.5 ? vec3(.5,.66,.95) : vec3(.36,.38,.46);
          vA = on*(kind > 2.5 ? .55 : .95) + pen*2.5; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
      fragmentShader: `varying float vA; varying vec3 vC; void main(){ gl_FragColor = vec4(vC*vA, 1.); }` })); m.frustumCulled = false; return m; }
}
const BP = {
  fair(L) { const N = 26, S = 10, mu = 0, sg = 5.5; for (let i = 0; i < N; i++) { const row = []; for (let j = 0; j < N; j++) { const x = (i - N / 2) * S, z = (j - N / 2) * S, r = Math.hypot(i - N / 2, (j - N / 2) * 1.6); row.push([x, 120 * Math.exp(-((r - mu) ** 2) / (2 * sg * sg)), z]); } L.poly(row, 3); }
      for (let j = 0; j < N; j += 2) { const col = []; for (let i = 0; i < N; i++) { const x = (i - N / 2) * S, z = (j - N / 2) * S, r = Math.hypot(i - N / 2, (j - N / 2) * 1.6); col.push([x, 120 * Math.exp(-(r * r) / (2 * sg * sg)), z]); } L.poly(col, 3); }
      L.box(-120, 0, 0, 3, 210, 3, 1); L.circle(-120, 210, 0, 9, 24, 1, "z"); const m = L.dim([0, 0, 0], [0, 120, 0], [150, 0, 0]); const d = L.dim([0, 0, 0], [-120, 0, 0], [0, 0, 150]);
      return { labels: [[[-120, 220, 0], "THIS CONTRACT · 3.4× THE MEDIAN · EXAMPLE", 1], [m, "MEDIAN OF 412 SIMILAR", 2], [d, "z = (x − μ) / σ = 4.1", 2]], formula: "z = (x − μ) / σ    FLAG WHEN z > 3", cam: [260, 200, 330] }; },
  copy(L) { const page = (x, ry, hl) => { const w = 150, h = 200; L.poly([[x - w / 2, 0, 0], [x + w / 2, 0, 0], [x + w / 2, h, 0], [x - w / 2, h, 0]], 0, true); L.seg([x + w / 2 - 24, h, 0], [x + w / 2, h - 24, 0]);
        for (let i = 0; i < 14; i++) { const y = h - 26 - i * 12.5, len = 110 - ((i * 37) % 40); L.seg([x - w / 2 + 14, y, 0], [x - w / 2 + 14 + len, y, 0], hl.includes(i) ? 1 : 3); } };
      page(-120, 0, [3, 4, 5, 9]); page(120, 0, [2, 3, 4, 10]); [[3, 2], [4, 3], [5, 4], [9, 10]].forEach(([a, b]) => { const ya = 200 - 26 - a * 12.5, yb = 200 - 26 - b * 12.5; L.seg([-120 - 75 + 14 + 100, ya, 0], [120 - 75 + 10, yb, 0], 1); });
      const d = L.dim([-195, 0, 0], [195, 0, 0], [0, -30, 0]);
      return { labels: [[[-40, 200 - 26 - 4 * 12.5, 0], "4 PASSAGES MATCH A 2019 REPORT · EXAMPLE", 1], [d, "PAID STUDY  ←→  EARLIER PUBLIC TEXT", 2], [[120, 205, 0], "PUBLISHED 2019 · PUBLIC", 0]], formula: "J(A,B) = |A ∩ B| / |A ∪ B| = 0.31", cam: [60, 140, 420], target: [0, 90, 0] }; },
  promise(L) { const span = 380, H = 60; L.poly([[-span / 2 - 30, 0, -20], [span / 2 + 30, 0, -20]], 3); L.poly([[-span / 2 - 30, 0, 20], [span / 2 + 30, 0, 20]], 3);
      for (const z of [-20, 20]) { const pts = []; for (let i = 0; i <= 40; i++) { const x = -span / 2 + span * i / 40; pts.push([x, H + 60 * Math.sin(Math.PI * i / 40), z]); } L.poly(pts.slice(0, 25), 0); L.poly(pts.slice(24), 1); for (let i = 0; i <= 40; i += 4) { const x = -span / 2 + span * i / 40; L.seg([x, H, z], [x, H + 60 * Math.sin(Math.PI * i / 40), z], i > 24 ? 1 : 0); } }
      L.poly([[-span / 2, H, -20], [span / 2 * .2, H, -20]], 0); L.poly([[-span / 2, H, 20], [span / 2 * .2, H, 20]], 0); L.poly([[span / 2 * .2, H, -20], [span / 2, H, -20]], 1); L.poly([[span / 2 * .2, H, 20], [span / 2, H, 20]], 1);
      for (const x of [-span / 2, span / 2]) L.box(x, 0, 0, 16, H, 50, 0); const d1 = L.dim([-span / 2, 0, 30], [span / 2 * .2, 0, 30], [0, 0, 60]); const d2 = L.dim([span / 2 * .2, 0, 30], [span / 2, 0, 30], [0, 0, 60], 1);
      return { labels: [[d1, "BUILT · 60% · SATELLITE 2026-05 · EXAMPLE", 2], [d2, "PAID BUT NOT ON THE GROUND · EXAMPLE", 1], [[-span / 2, H + 70, 0], "PROMISE 2023: NEW BRIDGE · EUR 14M", 0]], formula: "progress = built / paid = 0.60 / 1.00", cam: [-60, 220, 430], target: [0, 50, 0] }; },
  courts(L) { const W = 220, D = 110; L.box(0, 0, 0, W + 40, 10, D + 30); L.box(0, 10, 0, W + 20, 8, D + 15); for (let i = 0; i < 8; i++) L.cyl(-W / 2 + 14 + i * (W - 28) / 7, 18, D / 2 - 6, 6, 110, 16); L.box(0, 128, 0, W + 20, 12, D + 15);
      L.poly([[-W / 2 - 10, 140, D / 2 + 7], [0, 185, D / 2 + 7], [W / 2 + 10, 140, D / 2 + 7]], 0, true); L.poly([[-W / 2 - 10, 140, -D / 2 - 7], [0, 185, -D / 2 - 7], [W / 2 + 10, 140, -D / 2 - 7]], 0, true); L.seg([0, 185, D / 2 + 7], [0, 185, -D / 2 - 7]);
      const doc = (x, y, z, k) => { L.poly([[x, y, z], [x + 60, y, z], [x + 60, y + 80, z], [x, y + 80, z]], k, true); for (let i = 0; i < 6; i++) L.seg([x + 8, y + 66 - i * 11, z], [x + 8 + 40 - (i * 13) % 18, y + 66 - i * 11, z], k === 1 ? 1 : 3); };
      doc(W / 2 + 50, 60, 40, 1); doc(W / 2 + 70, 40, 60, 0); L.seg([W / 2 + 50, 100, 40], [W / 2, 100, D / 2 + 7], 2);
      return { labels: [[[W / 2 + 80, 140, 40], "GAZETTE: INSOLVENCY NOTICE · EXAMPLE", 1], [[0, 190, 0], "COURT DECISIONS · PUBLIC", 0], [[W / 2 + 20, 100, 50], "MATCHED ON NAME + REG. NO.", 2]], formula: "match = name ≈ ∧ reg_no =   (NAME ALONE IS NOT ENOUGH)", cam: [330, 170, 330], target: [40, 80, 0] }; },
  dip(L) { L.box(0, 0, 0, 150, 70, 90); L.poly([[-80, 70, 50], [0, 115, 50], [80, 70, 50]], 0); L.poly([[-80, 70, -50], [0, 115, -50], [80, 70, -50]], 0); L.seg([0, 115, 50], [0, 115, -50]); L.box(0, 0, 46, 24, 40, 2); for (let i = 0; i < 3; i++) L.box(-50 + i * 50, 38, 46, 22, 16, 2);
      const coin = (x, k) => { for (let i = 0; i < 5; i++) L.circle(x, 20 + i * 9, -10, 26, 40, k); }; coin(-230, 0); coin(230, 0);
      L.seg([-230, 70, -10], [-75, 60, 0], 2); L.seg([230, 70, -10], [75, 60, 0], 1);
      const d = L.dim([-75, 0, 60], [75, 0, 60], [0, 0, 40]);
      return { labels: [[[-230, 75, -10], "DONOR A · EUR 2.1M", 0], [[230, 75, -10], "DONOR B · EUR 1.9M · SAME SCHOOL · EXAMPLE", 1], [d, "BUILT ONCE · COST EUR 2.2M", 2]], formula: "A + B = 4.0M  >  cost 2.2M   → ASK WHERE 1.8M WENT", cam: [0, 190, 430], target: [0, 50, 0] }; },
  mirror(L) { const hull = []; for (let i = 0; i <= 20; i++) { const x = -150 + 300 * i / 20, k = Math.abs(i - 10) / 10; hull.push([x, 30 * (1 - k ** 6) - 30 + (i > 17 ? (i - 17) * 6 : 0), 0]); }
      for (const z of [-26, 26]) { L.poly(hull.map(p => [p[0], p[1], z]), 0); L.poly([[-150, 18, z], [150, 18, z]], 0); }
      for (let i = 0; i <= 20; i += 2) L.seg([hull[i][0], hull[i][1], -26], [hull[i][0], hull[i][1], 26], 3);
      for (let i = 0; i < 5; i++) for (let j = 0; j < 2; j++) L.box(-110 + i * 44, 18 + j * 22, 0, 40, 22, 48, i === 3 && j === 1 ? 1 : 0);
      L.box(125, 18, 0, 22, 50, 40, 0);
      const led = (x, k) => { L.poly([[x - 40, 0, 0], [x + 40, 0, 0], [x + 40, 110, 0], [x - 40, 110, 0]], k, true); for (let i = 0; i < 6; i++) L.seg([x - 30, 94 - i * 15, 0], [x + 30, 94 - i * 15, 0], 3); };
      led(-270, 0); led(270, 0); L.seg([-230, 60, 0], [-150, 30, 0], 2); L.seg([150, 30, 0], [230, 60, 0], 1);
      return { labels: [[[-270, 118, 0], "COUNTRY A SAYS IT SENT 1.20 BN", 0], [[270, 118, 0], "COUNTRY B SAYS IT GOT 0.74 BN · EXAMPLE", 1], [[22, 40, 26], "GAP 0.46 BN", 2]], formula: "gap = | X(A→B) − M(B←A) | / X = 38%   (FREIGHT, TIMING AND RE-EXPORTS EXPLAIN SOME)", cam: [0, 160, 470], target: [0, 40, 0] }; },
  elections(L) { L.box(-150, 0, 0, 120, 110, 90); L.box(-150, 110, 0, 128, 6, 98); L.box(-150, 116, 0, 50, 2, 6, 0); L.poly([[-170, 120, 0], [-130, 120, 0], [-125, 165, 0], [-175, 165, 0]], 0, true); L.seg([-165, 150, 0], [-140, 150, 0], 3); L.seg([-165, 140, 0], [-145, 140, 0], 3);
      const ben = [30.1, 17.6, 12.5, 9.7, 7.9, 6.7, 5.8, 5.1, 4.6], obs = [10.2, 9.8, 10.4, 9.1, 10.7, 9.6, 10.3, 9.9, 10.0]; // last digits: expected flat
      for (let d = 0; d < 10; d++) { const x = 20 + d * 24, h = 6 * [10.2, 9.8, 10.4, 9.1, 10.7, 15.9, 10.3, 9.9, 10.0, 4.0][d]; L.box(x, 0, 0, 16, h, 16, d === 5 || d === 9 ? 1 : 0); }
      L.seg([10, 60, 12], [262, 60, 12], 2); void ben; void obs;
      return { labels: [[[20 + 5 * 24, 6 * 15.9 + 6, 0], "DIGIT 5 TOO OFTEN · 1 REGION · EXAMPLE", 1], [[260, 62, 12], "EXPECTED 10% EACH", 2], [[-150, 172, 0], "POLLING-STATION RESULTS · OFFICIAL", 0]], formula: "χ² = Σ (O − E)² / E = 24.6   p = 0.003   A PATTERN, NOT PROOF OF FRAUD", cam: [80, 180, 420], target: [40, 60, 0] }; },
  profit(L) { L.box(-150, 0, 0, 40, 260, 40, 1); for (let i = 1; i < 20; i++) L.seg([-170, i * 13, 20], [-130, i * 13, 20], 3); L.box(-150, 260, 0, 10, 26, 10, 1);
      L.box(110, 0, 0, 240, 60, 120); for (let i = 0; i < 6; i++) L.poly([[-10 + i * 40, 60, -60], [10 + i * 40, 82, -60], [10 + i * 40, 82, 60], [-10 + i * 40, 60, 60]], 0); L.cyl(200, 60, -30, 9, 70, 16); L.cyl(176, 60, -30, 9, 55, 16);
      const d1 = L.dim([-170, 0, 30], [-170, 260, 30], [-40, 0, 0], 1); const d2 = L.dim([-10, 0, 70], [230, 0, 70], [0, 0, 40]);
      return { labels: [[d1, "BOOKED HERE: 71% OF PROFIT · 4 STAFF · EXAMPLE", 1], [d2, "WORK DONE HERE: 1,900 STAFF · 6% OF PROFIT", 2], [[-150, 290, 0], "LOW-TAX OFFICE", 0]], formula: "profit per employee: 17.8M  vs  3.2k   (PUBLIC COUNTRY-BY-COUNTRY REPORTS)", cam: [-160, 220, 420], target: [20, 90, 0] }; }
};
const BP_TITLES = { fair: "FAIR PRICE  ONE CONTRACT VS 412 LIKE IT", copy: "COPY-PASTE  PAID STUDY VS PUBLIC TEXT", promise: "PROMISES  BUDGET VS GROUND", courts: "COURTS  GAZETTE + DECISIONS", dip: "DOUBLE DIP  TWO DONORS, ONE PROJECT", mirror: "MIRROR GAP  SENT VS RECEIVED", elections: "ELECTIONS  STATION-LEVEL PATTERNS", profit: "PROFIT SHIFT  BOOKED VS WORKED" };
function blueprint(fx) {
  const v = fx.fig.dataset.v || "fair"; fx.scene.background = new THREE.Color(0x040507); fx.bloom.strength = .45; fx.bloom.threshold = .2; fx.bloom.radius = .35;
  const L = new Lines(), spec = BP[v](L), u = { prog: { value: 0 }, t: { value: 0 } }; const g = new THREE.Group(); g.add(L.mesh(u)); fx.scene.add(g);
  const grid = new THREE.GridHelper(900, 45, 0x15171e, 0x0e0f14); grid.position.y = -.5; fx.scene.add(grid);
  const box = new THREE.Box3(); for (let i = 0; i < L.p.length; i += 3) box.expandByPoint(new THREE.Vector3(L.p[i], L.p[i + 1], L.p[i + 2]));
  const ctr = box.getCenter(new THREE.Vector3()), ext = box.getSize(new THREE.Vector3()), dir = new THREE.Vector3(...spec.cam).sub(new THREE.Vector3(...(spec.target || [0, 60, 0]))).normalize();
  fx.cam.fov = 34; fx.ctl.target.copy(ctr); fx.ctl.maxPolarAngle = 1.5;
  fx.ctl.autoRotate = !reduce && FROZEN == null; fx.ctl.autoRotateSpeed = .3; let at = 0;
  return {
    title: small ? BP_TITLES[v].split("  ")[0] : BP_TITLES[v], rec: "DRAW", hint: "DRAG TO TURN · CLICK TO REDRAW", hintS: "DRAG · TAP TO REDRAW",
    click(t) { at = t; },
    resize(W, H) { const tv = Math.tan(17 * Math.PI / 180), hy = (ext.y * .5 + 40) * 1.18, hx = (Math.max(ext.x, ext.z) * .5 + 30) * 1.12;
      const d = Math.max(hy / tv, hx / (tv * (W / H))) + Math.min(ext.x, ext.z) * .35; fx.cam.position.copy(ctr).addScaledVector(dir, d); },
    update(t) { u.t.value = t / 1000; u.prog.value = reduce ? 1.01 : clamp((t - at - 200) / 3600, 0, 1.01); },
    hud(h) { const a = clamp((u.prog.value - .85) / .15, 0, 1); if (a <= 0) return; const o = h.o; o.globalAlpha = a; const cols = ["rgba(236,236,237,.95)", "rgba(255,90,100,1)", "rgba(127,163,230,1)"];
      spec.labels.forEach((l, i) => { if (h.small && i > 0) return; h.callout(fx.project(l[0]), l[1], cols[l[2]], i % 2 ? -1 : 1, i % 2 ? 30 : -34, h.small ? .5 : 1); });
      if (!h.small) { o.font = `italic 400 13px ${MONO}`; o.fillStyle = "rgba(236,236,237,.92)"; o.textAlign = "left"; o.textBaseline = "middle"; o.fillText(spec.formula, 24, h.H - 46); }
      o.globalAlpha = 1; }
  };
}

/* =====================================================================================================
   MONEY FINDER · pulse — one search at the centre, light pulses out along the lines to every official
   state unclaimed-property site on a dome above it; the states you lived in answer in gold.
   ===================================================================================================== */
const STATES = "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split(" ");
function labelTex(s, col) { const c = document.createElement("canvas"); c.width = 128; c.height = 64; const g = c.getContext("2d"); g.font = `600 34px ${MONO}`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = col; g.fillText(s, 64, 34); const t = new THREE.CanvasTexture(c); t.anisotropy = 4; return t; }
function pulse(fx) {
  fx.scene.background = new THREE.Color(0x030304); fx.bloom.strength = .85; fx.bloom.threshold = .12; fx.bloom.radius = .5;
  fx.cam.fov = 40; fx.cam.position.set(0, 200, 640); fx.ctl.target.set(0, 110, 0); fx.ctl.maxPolarAngle = 1.55; fx.ctl.autoRotate = !reduce && FROZEN == null; fx.ctl.autoRotateSpeed = .35;
  const lived = ["IL", "TX", "NY"], R = 300, nodes = [];
  STATES.forEach((st, i) => { const k = i + .5, phi = Math.acos(1 - k / STATES.length * .92), th = Math.PI * (1 + Math.sqrt(5)) * k; const p = new THREE.Vector3(Math.cos(th) * Math.sin(phi) * R, Math.cos(phi) * R * .62 + 20, Math.sin(th) * Math.sin(phi) * R);
    const hit = lived.includes(st), m = new THREE.Mesh(new THREE.PlaneGeometry(26, 13), new THREE.MeshBasicMaterial({ map: labelTex(st, hit ? "#ffd866" : "#c9ccd6"), transparent: true, depthWrite: false, side: THREE.DoubleSide }));
    const fr = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.PlaneGeometry(30, 16)), new THREE.LineBasicMaterial({ color: hit ? 0xffd866 : 0x5c6070, transparent: true, opacity: .8 })); m.add(fr); m.position.copy(p); fx.scene.add(m); nodes.push({ st, p, m, fr, hit, d: p.length() }); });
  const pos = [], uu = [], dd = [], hh = []; nodes.forEach(n => { const mid = n.p.clone().multiplyScalar(.5).add(new THREE.Vector3(0, 40, 0)), c = new THREE.QuadraticBezierCurve3(new THREE.Vector3(0, 30, 0), mid, n.p), pts = c.getPoints(30);
    for (let i = 0; i < 30; i++) { pos.push(...pts[i].toArray(), ...pts[i + 1].toArray()); uu.push(i / 30, (i + 1) / 30); dd.push(n.d, n.d); hh.push(n.hit ? 1 : 0, n.hit ? 1 : 0); } });
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("u", new THREE.Float32BufferAttribute(uu, 1)); g.setAttribute("hit", new THREE.Float32BufferAttribute(hh, 1));
  const un = { k: { value: 0 }, t: { value: 0 } };
  fx.scene.add(new THREE.LineSegments(g, new THREE.ShaderMaterial({ uniforms: un, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `uniform float k, t; attribute float u; attribute float hit; varying float vA; varying float vH; void main(){ float head = k; float on = step(u, head); float glow = exp(-pow((u-head)*12.,2.)); float back = step(1.,head)*hit*(.5+.5*sin(u*30.-t*6.));
      vA = on*.12 + glow*.9 + back*.7; vH = hit*step(1.,head); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: `varying float vA; varying float vH; void main(){ gl_FragColor = vec4(mix(vec3(.6,.75,1.), vec3(1.,.82,.35), vH)*vA, 1.); }` })));
  const core = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.OctahedronGeometry(16, 0)), new THREE.LineBasicMaterial({ color: 0xffffff })); core.position.y = 30; fx.scene.add(core);
  for (let i = 1; i <= 5; i++) { const pts = []; for (let k = 0; k <= 96; k++) { const a = k / 96 * TAU; pts.push(new THREE.Vector3(Math.cos(a) * i * 60, 0, Math.sin(a) * i * 60)); } fx.scene.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: 0x24262f }))); }
  let at = 0;
  return {
    title: small ? "MONEY FINDER" : "MONEY FINDER  ONE SEARCH, EVERY OFFICIAL STATE SITE", rec: "SEARCH", hint: "DRAG TO TURN · CLICK TO SEARCH AGAIN", hintS: "DRAG · TAP TO SEARCH",
    click(t) { at = t; },
    update(t) { un.t.value = t / 1000; un.k.value = reduce ? 2 : clamp((t - at - 300) / 1500, 0, 2); core.rotation.y = t / 900; nodes.forEach(n => { n.m.lookAt(fx.cam.position); const arrived = un.k.value >= 1; n.fr.material.opacity = arrived ? (n.hit ? 1 : .55) : .3; n.m.material.opacity = arrived ? (n.hit ? 1 : .65) : .35; n.m.scale.setScalar(arrived && n.hit ? 1.25 + .1 * Math.sin(t / 200) : 1); }); },
    hud(h) { if (un.k.value < 1) return; const o = h.o; nodes.filter(n => n.hit).forEach((n, i) => { if (h.small && i) return; h.callout(fx.project(n.m.position), n.st + " · RECORD TO CHECK · EXAMPLE", "rgba(255,216,102,1)", n.p.x > 0 ? 1 : -1, -26 - i * 8, h.small ? .5 : 1); });
      if (!h.small) h.txt("51 OFFICIAL SITES · FREE TO SEARCH · BLACK STAR NEVER SEES YOUR NAME", 24, h.H - 46, "rgba(236,236,237,.9)", 9); void o; }
  };
}

/* =====================================================================================================
   PRIVACY CHECK · signal — a phone with the signals that give its location away: GPS from above,
   mobile network, Wi-Fi and Bluetooth as expanding shells of light. Click switches the next one off.
   ===================================================================================================== */
function signal(fx) {
  fx.scene.background = new THREE.Color(0x020304); fx.bloom.strength = .55; fx.bloom.threshold = .15; fx.bloom.radius = .5;
  fx.cam.fov = 38; fx.cam.position.set(300, 210, 480); fx.ctl.target.set(0, 110, 0); fx.ctl.autoRotate = !reduce && FROZEN == null; fx.ctl.autoRotateSpeed = .5;
  const phone = new THREE.Group(); const body = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(34, 68, 5)), new THREE.LineBasicMaterial({ color: 0xffffff }));
  const scr = new THREE.Mesh(new THREE.PlaneGeometry(29, 58), new THREE.MeshBasicMaterial({ color: 0x1a2236 })); scr.position.z = 2.6; phone.add(body, scr); phone.position.y = 34; fx.scene.add(phone);
  const KINDS = [{ n: "GPS", c: [.55, .85, 1], r: 0, sp: 1 }, { n: "MOBILE NETWORK", c: [1, .55, .4], r: 220, sp: .55 }, { n: "WI-FI", c: [.75, .6, 1], r: 130, sp: .9 }, { n: "BLUETOOTH", c: [.45, 1, .7], r: 60, sp: 1.4 }];
  const u = { t: { value: 0 }, off: { value: new THREE.Vector4(0, 0, 0, 0) } };
  const N = small ? 9000 : 20000, P = new Float32Array(N * 3), K = new Float32Array(N), S = new Float32Array(N);
  for (let i = 0; i < N; i++) { const k = i % 4; K[i] = k; S[i] = Math.random(); const th = Math.random() * TAU, ph = Math.acos(Math.random() * (k === 0 ? 1 : 2) - (k === 0 ? 0 : 1)); P[i * 3] = Math.sin(ph) * Math.cos(th); P[i * 3 + 1] = Math.cos(ph); P[i * 3 + 2] = Math.sin(ph) * Math.sin(th); }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(P, 3)); g.setAttribute("kind", new THREE.BufferAttribute(K, 1)); g.setAttribute("seed", new THREE.BufferAttribute(S, 1));
  const pts = new THREE.Points(g, pointsMat(`uniform float t; uniform vec4 off; attribute float kind; attribute float seed; varying vec3 vC;
    void main(){ vec3 d = position; vec3 p; float a;
      float o = kind<.5?off.x:kind<1.5?off.y:kind<2.5?off.z:off.w;
      if (kind < .5) { float f = fract(seed*3.7 - t*.35); p = vec3(d.x*40.*(1.-f), 360.*(1.-f)+34., d.z*40.*(1.-f)); a = f*(1.-f)*1.6; vC = vec3(.55,.85,1.); }
      else { float R = kind<1.5?240.:kind<2.5?150.:70.; float spd = kind<1.5?.25:kind<2.5?.45:.8; float f = fract(seed*2.3 + t*spd*.5); float r = R*f; p = d*r + vec3(0.,34.,0.); p.y = max(p.y, 0.); a = sin(f*3.1416)*(1.-f)*.9;
        vC = kind<1.5?vec3(1.,.55,.4):kind<2.5?vec3(.75,.6,1.):vec3(.45,1.,.7); }
      a *= 1.-o; vC *= a*.55;
      vec4 mv = modelViewMatrix*vec4(p,1.); gl_Position = projectionMatrix*mv; gl_PointSize = clamp(2.*420./-mv.z, 1., 3.5); }`,
    `varying vec3 vC; void main(){ vec2 d=gl_PointCoord-.5; if(dot(d,d)>.25) discard; gl_FragColor=vec4(vC,1.); }`, u));
  pts.frustumCulled = false; fx.scene.add(pts);
  const sat = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(20, 8, 8)), new THREE.LineBasicMaterial({ color: 0xbfe0ff })); sat.position.set(0, 380, 0); fx.scene.add(sat);
  const wing = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(60, 1, 14)), new THREE.LineBasicMaterial({ color: 0x7fa3e6 })); sat.add(wing);
  const tower = new L2(); fx.scene.add(tower.obj); tower.obj.position.set(-200, 0, -80);
  fx.scene.add(new THREE.GridHelper(700, 35, 0x1c1e26, 0x121319));
  let n = 0, offAt = [-1, -1, -1, -1];
  return {
    title: small ? "PRIVACY CHECK" : "PRIVACY CHECK  WHAT CAN SEE WHERE YOU ARE", rec: "LIVE", modes: KINDS.map(k => k.n), hint: "DRAG TO TURN · CLICK TO SWITCH THE NEXT ONE OFF", hintS: "DRAG · TAP TO SWITCH OFF",
    click(t) { if (n >= 4) { n = 0; offAt = [-1, -1, -1, -1]; fx.mi = 0; return; } offAt[n] = t; n++; fx.mi = Math.min(3, n); },
    update(t) { u.t.value = t / 1000; const o = offAt.map(a => a < 0 ? 0 : clamp((t - a) / 700, 0, 1)); u.off.value.set(...o); sat.visible = o[0] < 1; },
    hud(h) { const anchors = [[0, 300, 0], [-160, 34, 0], [100, 34, 0], [50, 34, 30]];
      KINDS.forEach((k, i) => { if (h.small && i % 2) return; const off = offAt[i] >= 0; h.callout(fx.project(anchors[i]), k.n + (off ? " · OFF" : " · ON") + (h.small ? "" : (i === 1 ? " · ALWAYS SEEN BY YOUR CARRIER" : i === 0 ? " · APPS YOU ALLOWED" : "")), off ? "rgba(93,192,130,1)" : `rgba(${k.c.map(c => Math.round(c * 255)).join(",")},1)`, i % 2 ? -1 : 1, -26, h.small ? .5 : 1); }); }
  };
}
class L2 { constructor() { const L = new Lines(); L.seg([0, 0, 0], [0, 150, 0]); for (let i = 0; i < 6; i++) { const y = i * 25; L.seg([-12 + i * 2, y, 0], [12 - i * 2, y + 25, 0]); L.seg([12 - i * 2, y, 0], [-12 + i * 2, y + 25, 0]); } L.box(0, 150, 0, 30, 10, 4); this.obj = new THREE.LineSegments(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(L.p, 3)), new THREE.LineBasicMaterial({ color: 0xff8c66 })); } }

const BUILD = { lens, beam, glitch, filaments, geoui, xray, galaxy, blueprint, pulse, signal };

/* ---------- mounting ---------- */
const hosts = []; let looping = false;
const loop = () => { hosts.forEach(h => { if (h.visible && !document.hidden && !h.dead) h.frame(); }); if (FROZEN == null) requestAnimationFrame(loop); };
export function mountFx(fig) { const h = new FX(fig); h.ctl.addEventListener("start", () => { h.dragged = true; }); hosts.push(h); if (FROZEN == null && !looping) { looping = true; loop(); } else if (FROZEN != null) h.frame(); return h; }
export function unmount(h) { h.dead = true; const k = hosts.indexOf(h); if (k >= 0) hosts.splice(k, 1); try { h.ro && h.ro.disconnect(); h.ctl.dispose(); h.r.dispose(); h.r.forceContextLoss(); } catch (e) { } h.ov.remove(); }
const io = "IntersectionObserver" in window ? new IntersectionObserver(es => es.forEach(e => hosts.forEach(h => { if (h.fig === e.target) h.visible = e.isIntersecting; }))) : null;
document.querySelectorAll("figure.th[data-fx]").forEach(f => { if (f.closest("section.deck")) return; try { const h = mountFx(f); io && io.observe(f); void h; } catch (e) { console.warn("fx", e); } });
