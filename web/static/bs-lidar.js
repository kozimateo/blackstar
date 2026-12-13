/* Black Star LiDAR scans: real airborne laser scans (USGS 3DEP, public domain), shown as dense point clouds.
   <figure class="th tall" data-lidar="/static/scans/sf-fidi.bin" data-v="place|property|risk"><canvas></canvas>…</figure>
   Each variant has its own look: a drone survey with its flight path and a depth inset, a warm scan with roof edges traced,
   or a flight down a street canyon. Drag to orbit, click to re-scan / switch view. ?frame=MS freezes one moment.
   The labels are examples about the method, not claims about these real buildings. */
import * as THREE from "three";
import { OrbitControls } from "/static/vendor/three/jsm/controls/OrbitControls.js";

const QS = new URLSearchParams(location.search), FROZEN = QS.has("frame") ? +QS.get("frame") : null;
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches, MONO = "'IBM Plex Mono', ui-monospace, monospace", TAU = Math.PI * 2;
const small = matchMedia("(max-width: 700px)").matches;

const VS = `
attribute float inten; attribute float cls;
uniform float t, sweep, size, mode, maxH, hiR; uniform vec3 hiC; varying vec3 vC; varying float vA;
vec3 turbo(float x){ x=clamp(x,0.,1.); return clamp(vec3(.13572138+x*(4.6153926+x*(-42.66032258+x*(132.13108234+x*(-152.94239396+x*59.28637943)))), .09140261+x*(2.19418839+x*(4.84296658+x*(-14.18503333+x*(4.27729857+x*2.82956604)))), .1066733+x*(12.64194608+x*(-60.58204836+x*(110.36276771+x*(-89.90310912+x*27.34824973))))),0.,1.); }
void main(){
  vec4 mv = modelViewMatrix*vec4(position,1.); gl_Position = projectionMatrix*mv;
  float h = clamp(position.y/maxH,0.,1.), I = inten/255., g = cls>1.5&&cls<2.5 ? 1. : 0.;
  vec3 c;
  if (mode < .5) { c = mix(vec3(.05,.16,.34), vec3(.35,.95,.88), pow(h,.55)) * (.55+.75*I); if (g>.5) c = vec3(.10,.22,.34)*(.4+.9*I); }
  else if (mode < 1.5) { c = vec3(1.,.86,.70)*(.25+1.05*I); if (g>.5) c = vec3(.55,.42,.32)*(.25+.8*I); }
  else if (mode < 2.5) { c = vec3(.92,.94,1.)*(.25+.9*I)*(.55+.6*h); if (g>.5) c = vec3(.55,.6,.7)*(.2+.7*I); }
  else if (mode < 3.5) { c = turbo(1.-clamp(-mv.z/900.,0.,1.)); }
  else if (mode < 4.5) { float l = (.25+.9*I)*(.6+.8*h); c = vec3(.30,1.,.50)*l; if (g>.5) c = vec3(.10,.42,.20)*(.35+.9*I); }
  else if (mode < 5.5) { float l = .18+.55*I+.9*h; c = vec3(l); if (g>.5) c = vec3(.16+.32*I); }
  else if (mode > 6.5) { bool veg = cls>2.5&&cls<5.5, bl = cls>5.5&&cls<6.5; c = veg ? vec3(1.,.22,.34)*(.3+.9*I) : bl ? vec3(.55,.92,1.)*(.35+.8*I)*(.6+.6*h) : vec3(.16,.2,.26)*(.35+.9*I); }
  else { c = mix(vec3(.06,.08,.16), vec3(1.,.74,.42), clamp(.15+.85*I,0.,1.))*(.45+.9*h); if (g>.5) c = mix(vec3(.05,.06,.12), vec3(.75,.55,.35), I)*.8; }
  float d = length(position.xz - hiC.xz); if (hiR > 0. && d < hiR && g < .5) c = mix(c, vec3(1.,.42,.28)*(.5+I), .85);
  float sw = smoothstep(sweep-4., sweep, position.y) * (1.-smoothstep(sweep, sweep+.5, position.y));
  vA = position.y > sweep + .5 ? 0. : 1.; c += vec3(.8,1.,.95)*sw*1.6;
  vC = c; gl_PointSize = clamp(size * (1.+g*-.2) / -mv.z, 1.2, 4.);
}`;
const FS = `varying vec3 vC; varying float vA; void main(){ if (vA < .5) discard; vec2 d = gl_PointCoord-.5; if (dot(d,d) > .25) discard; gl_FragColor = vec4(vC, 1.); }`;

const CFG = {
  place: { mode: 0, title: "PLACE TIME MACHINE  DRONE SURVEY", cam: [-260, 210, 300], target: [0, 40, 0], path: true, inset: true, auto: .35,
    labels: [[[-40, 60, 30], "PERMIT 2291 · EXAMPLE"], [[60, 30, -50], "PUBLIC PROJECT EUR 1.2M · EXAMPLE"], [[0, 262, 0], "260 M · TALLEST RETURN"]], hi: null, modes: ["SURVEY", "DEPTH"] },
  property: { mode: 1, title: "OFFSHORE PROPERTY  PARCEL SCAN", cam: [300, 210, -320], target: [30, 40, 10], path: false, inset: false, auto: .25,
    labels: [[[45, 70, 20], "PARCEL · EXAMPLE"], [[45, 52, 20], "OWNER: OVERSEAS CO. · EXAMPLE"], [[45, 34, 20], "BENEFICIAL OWNER: NOT DECLARED · EXAMPLE"]], hi: [45, 0, 20, 26], modes: ["SCAN", "DEPTH"] },
  plot: { mode: 4, title: "UAV-02  NIGHT VISION  PLOT WATCH", cam: [-170, 150, 210], target: [0, 0, 0], auto: .3, parcel: [[-70, -110], [20, -110], [20, -10], [-70, -10]], change: [-29, -48, 14],
    labels: [[[-25, 14, -60], "PLOT 1185 · CHANGE ON 2 PASSES · EXAMPLE"], [[20, 6, -110], "PARCEL BOUNDARY"]], hi: [-29, 0, -48, 12], modes: ["NIGHT VISION", "DAY", "DEPTH"] },
  site: { mode: 1, title: "CITIZEN CHECK  WORKS SITE", cam: [190, 130, 170], target: [35, 8, -45], auto: .2, cams: [[[110, 1.6, 30], [35, 6, -45]], [[-40, 1.6, 40], [35, 6, -45]], [[95, 1.6, -130], [35, 6, -45]]],
    labels: [[[35, 18, -45], "WORKS SITE · 3 PHOTOS AGREE · EXAMPLE"], [[110, 4, 30], "PHOTO 1 · GPS OK · TIME OK"], [[-40, 4, 40], "PHOTO 2 · GPS OK"], [[95, 4, -130], "PHOTO 3 · NEW ANGLE"]], hi: [35, 0, -45, 16], modes: ["SCAN", "DEPTH"] },
  plume: { mode: 5, title: "UAV-02  THERMAL  WHITE HOT", cam: [-160, 120, 190], target: [-10, 10, -30], auto: .25, plume: [-29, 3, -48],
    labels: [[[-29, 8, -48], "SOURCE · SIMULATED"], [[40, 45, -70], "CH4 PLUME 1,240 KG/H · SIMULATED EXAMPLE"]], hi: null, modes: ["THERMAL", "DEPTH"] },
  rental: { mode: 7, title: "RENTAL CHECK  LISTING VS ROOF", cam: [25, 62, 70], target: [-30, 4, -15], auto: .25,
    labels: [[[-30, 9, -15], "LISTED HOUSE · ROOF MATCHES THE PHOTOS · EXAMPLE"], [[-60, 6, 40], "SAME PHOTOS ON 3 OTHER LISTINGS · EXAMPLE"]], hi: [-30, 0, -15, 13], modes: ["FALSE COLOUR", "DEPTH"] },
  geo: { mode: 6, title: "GEO-TRUTH  SUN, SHADOW, SKYLINE", cam: [30, 40, 330], target: [150, 70, 120], auto: .08, sun: { top: [170, 55, 150], az: 3.4907, elev: 41 },
    labels: [[[170, 55, 150], "GRAIN ELEVATOR · 55 M · FROM LIDAR"], [[110.5, 1, 128.4], "SHADOW 63 M → SUN 41° · FITS 14:20 · EXAMPLE"]], hi: null, modes: ["DAY", "DEPTH"] },
  risk: { mode: 2, title: "RISK FORECAST  STREET CANYON", cam: [88, 11, 165], target: [88, 14, 45], path: false, inset: false, auto: 0, fly: true,
    labels: [[[70, 34, 40], "BUYER 47 · RISK 0.71 · EXAMPLE"], [[108, 28, -30], "3 SINGLE-BID AWARDS · EXAMPLE"]], hi: null, modes: ["NIGHT", "DEPTH"] }
};

class Scan {
  constructor(fig) {
    this.fig = fig; this.v = fig.dataset.v || "place"; this.cfg = CFG[this.v] || CFG.place; this.cv = fig.querySelector("canvas");
    this.ov = document.createElement("canvas"); this.ov.className = "ov"; this.ov.style.pointerEvents = "none"; this.ov.setAttribute("aria-hidden", "true"); fig.insertBefore(this.ov, this.cv.nextSibling);
    this.r = new THREE.WebGLRenderer({ canvas: this.cv, antialias: false, preserveDrawingBuffer: FROZEN != null }); this.r.setPixelRatio(Math.min(small ? 1.5 : 2, devicePixelRatio || 1));
    this.scene = new THREE.Scene(); this.scene.background = new THREE.Color(0x030407); this.cam = new THREE.PerspectiveCamera(42, 2, 1, 6000);
    this.cam.position.set(...this.cfg.cam); this.ctl = new OrbitControls(this.cam, this.cv); this.ctl.target.set(...this.cfg.target); this.ctl.enableZoom = false; this.ctl.enablePan = false; this.ctl.enableDamping = true;
    this.ctl.maxPolarAngle = 1.45; this.ctl.autoRotate = !reduce && FROZEN == null && this.cfg.auto > 0; this.ctl.autoRotateSpeed = this.cfg.auto;
    this.ctl.addEventListener("start", () => { this.dragged = true; }); this.mi = 0; this.t0 = performance.now(); this.sweepAt = 0; this.visible = true; this.ready = false;
    let down = null; this.cv.addEventListener("pointerdown", e => down = [e.clientX, e.clientY]);
    this.cv.addEventListener("pointerup", e => { if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 5) this.toggle(); down = null; });
    this.cv.tabIndex = 0; this.cv.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); this.toggle(); } });
    this.load(fig.dataset.lidar);
  }
  now() { return FROZEN != null ? FROZEN : reduce ? 9000 : performance.now() - this.t0; }
  toggle() { this.mi = (this.mi + 1) % this.cfg.modes.length; this.sweepAt = this.now(); }
  async load(url) {
    const buf = await (await fetch(url)).arrayBuffer(), n0 = buf.byteLength / 8, step = small ? 2 : 1, n = Math.floor(n0 / step);
    const dv = new DataView(buf), pos = new Float32Array(n * 3), inten = new Float32Array(n), cls = new Float32Array(n); let maxH = 1;
    for (let i = 0, j = 0; j < n; i += step, j++) { const o = i * 8; pos[j * 3] = dv.getInt16(o, true) / 20; pos[j * 3 + 1] = dv.getInt16(o + 2, true) / 20; pos[j * 3 + 2] = dv.getInt16(o + 4, true) / 20; inten[j] = dv.getUint8(o + 6); cls[j] = dv.getUint8(o + 7); if (pos[j * 3 + 1] > maxH) maxH = pos[j * 3 + 1]; }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(pos, 3)); g.setAttribute("inten", new THREE.BufferAttribute(inten, 1)); g.setAttribute("cls", new THREE.BufferAttribute(cls, 1));
    const hi = this.cfg.hi;
    this.mat = new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, uniforms: { t: { value: 0 }, sweep: { value: 1e4 }, size: { value: 420 }, mode: { value: this.cfg.mode }, maxH: { value: Math.min(maxH, 160) }, hiR: { value: hi ? hi[3] : 0 }, hiC: { value: new THREE.Vector3(...(hi ? hi.slice(0, 3) : [0, 0, 0])) } } });
    this.pts = new THREE.Points(g, this.mat); this.scene.add(this.pts); this.n = n; this.maxH = maxH;
    if (this.cfg.path) { // a survey drone's flight path, as in a SLAM scan
      const pts = Array.from({ length: 220 }, (_, i) => { const a = i / 220 * TAU * 1.1; return new THREE.Vector3(Math.cos(a) * 120 + Math.sin(a * 3) * 18, 150 + Math.sin(a * 2) * 12, Math.sin(a) * 105); });
      this.path = pts; this.pathLine = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: 0xff4a3d })); this.scene.add(this.pathLine);
      this.drone = new THREE.Group(); const dm = new THREE.LineBasicMaterial({ color: 0xffffff }); const box = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(9, 3, 6)), dm); this.drone.add(box);
      const fr = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.ConeGeometry(10, 18, 4, 1, true)), new THREE.LineBasicMaterial({ color: 0xff4a3d, transparent: true, opacity: .7 })); fr.rotation.x = Math.PI; fr.position.y = -10; this.drone.add(fr); this.scene.add(this.drone);
    }
    if (this.cfg.fly) { const gh = new THREE.GridHelper(600, 120, 0x5a6070, 0x2a2e38); gh.position.y = .3; gh.material.transparent = true; gh.material.opacity = .55; this.scene.add(gh); this.scene.fog = new THREE.FogExp2(0x030407, .006); }
    if (this.cfg.parcel) { const P = this.cfg.parcel.map(q => new THREE.Vector3(q[0], 3, q[1])); this.scene.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(P), new THREE.LineDashedMaterial({ color: 0xffb070, dashSize: 4, gapSize: 3 })).computeLineDistances()); }
    if (this.cfg.cams) this.cfg.cams.forEach(([from, to]) => { const g2 = new THREE.Group(), m = new THREE.LineBasicMaterial({ color: 0xffd2a0 });
      const fr = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.ConeGeometry(9, 16, 4, 1, true)), m); fr.rotation.x = -Math.PI / 2; fr.position.z = 8; g2.add(fr); g2.position.set(...from); g2.lookAt(new THREE.Vector3(...to)); this.scene.add(g2);
      this.scene.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...from), new THREE.Vector3(...to)]), new THREE.LineDashedMaterial({ color: 0xffd2a0, dashSize: 2, gapSize: 2, transparent: true, opacity: .6 })).computeLineDistances()); });
    if (this.cfg.plume) { const N = small ? 9000 : 22000, pp = new Float32Array(N * 3), seed = new Float32Array(N); for (let i = 0; i < N; i++) seed[i] = Math.random();
      const pg = new THREE.BufferGeometry(); pg.setAttribute("position", new THREE.BufferAttribute(pp, 3)); pg.setAttribute("seed", new THREE.BufferAttribute(seed, 1));
      this.plumeMat = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { t: { value: 0 }, src: { value: new THREE.Vector3(...this.cfg.plume) } },
        vertexShader: "attribute float seed; uniform float t; uniform vec3 src; varying float a; void main(){ float f=fract(t*.05+seed*7.31); float h1=fract(seed*91.7)-.5, h2=fract(seed*53.3)-.5; vec3 p=src+vec3(f*170.+h1*f*70.+sin(f*7.+seed*30.)*6., f*f*55.+h2*f*22., -f*60.+h2*f*80.); a=(1.-f)*(.35+.65*fract(seed*13.)); vec4 mv=modelViewMatrix*vec4(p,1.); gl_Position=projectionMatrix*mv; gl_PointSize=clamp((3.+f*14.)*300./-mv.z,1.,22.); }",
        fragmentShader: "varying float a; void main(){ vec2 d=gl_PointCoord-.5; float r=dot(d,d); if(r>.25) discard; gl_FragColor=vec4(vec3(1.,.97,.92)*a*(1.-r*4.)*.22,1.); }" });
      this.scene.add(new THREE.Points(pg, this.plumeMat)); }
    if (this.cfg.sun) { // the sun, the ray over the tallest structure and the shadow it must cast (checked against the photo)
      const S = this.cfg.sun, V = THREE.Vector3, top = new V(...S.top), el = S.elev * Math.PI / 180, dir = new V(Math.cos(S.az), 0, Math.sin(S.az)), L = S.top[1] / Math.tan(el);
      const base = new V(top.x, .6, top.z), tip = new V(top.x + dir.x * L, .6, top.z + dir.z * L), toSun = new V(-dir.x * Math.cos(el), Math.sin(el), -dir.z * Math.cos(el)), sun = top.clone().addScaledVector(toSun, 105);
      const warm = 0xffc46b, add = o => this.scene.add(o);
      add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([sun, tip]), new THREE.LineDashedMaterial({ color: warm, dashSize: 5, gapSize: 3 })).computeLineDistances());
      add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([base, tip]), new THREE.LineBasicMaterial({ color: 0xff7a4a })));
      const side = new V(-dir.z, 0, dir.x), arc = []; for (let i = 0; i <= 64; i++) { const a = Math.PI * i / 64; arc.push(base.clone().addScaledVector(side, Math.cos(a) * 150).addScaledVector(new V(0, 1, 0), Math.sin(a) * 125).addScaledVector(dir, -50)); }
      add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(arc), new THREE.LineDashedMaterial({ color: 0x8a7a5a, dashSize: 3, gapSize: 5, transparent: true, opacity: .7 })).computeLineDistances());
      const ang = []; for (let i = 0; i <= 16; i++) { const a = el * i / 16; ang.push(tip.clone().addScaledVector(dir, -Math.cos(a) * 22).add(new V(0, Math.sin(a) * 22, 0))); } add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(ang), new THREE.LineBasicMaterial({ color: warm })));
      const sg = new THREE.BufferGeometry().setFromPoints([sun]); this.sunPts = new THREE.Points(sg, new THREE.PointsMaterial({ color: 0xffe2a8, size: 26, sizeAttenuation: false, transparent: true, opacity: .95, blending: THREE.AdditiveBlending, depthWrite: false, map: (() => { const c = document.createElement("canvas"); c.width = c.height = 64; const g = c.getContext("2d"), r = g.createRadialGradient(32, 32, 0, 32, 32, 32); r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(.25, "rgba(255,226,168,.8)"); r.addColorStop(1, "rgba(255,180,90,0)"); g.fillStyle = r; g.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); })() })); add(this.sunPts);
      this.cfg.labels.push([sun.toArray(), "SUN · AZ " + Math.round((S.az * 180 / Math.PI + 90 + 360) % 360) + "° · ALT " + S.elev + "°"]); }
    if (this.cfg.inset) { this.inCam = new THREE.PerspectiveCamera(60, 1.6, 1, 6000); }
    this.ready = true; this.sweepAt = FROZEN != null ? -1e5 : this.now();
    if (FROZEN != null) { this.frame(); setTimeout(() => { this.frame(); document.documentElement.dataset.ready = "1"; }, 300); }
  }
  size() { const w = this.fig.clientWidth, h = this.cv.clientHeight || 480; if (w === this.W && h === this.H) return; this.W = w; this.H = h; this.r.setSize(w, h, false); this.cam.aspect = w / h; this.cam.updateProjectionMatrix();
    const d = Math.min(2, devicePixelRatio || 1); this.ov.width = w * d; this.ov.height = h * d; this.dpr = d; }
  project(v) { const p = new THREE.Vector3(...v).project(this.cam); return p.z > 1 || p.z < -1 ? null : [(p.x * .5 + .5) * this.W, (1 - (p.y * .5 + .5)) * this.H]; }
  frame() {
    if (!this.ready) return; this.size(); const t = this.now(), s = t / 1000, u = this.mat.uniforms;
    const since = t - this.sweepAt; u.sweep.value = reduce || FROZEN != null && FROZEN > 6000 ? 1e4 : -5 + since / 1000 * 70; if (since > 6000) u.sweep.value = 1e4;
    u.mode.value = ({ DEPTH: 3, "NIGHT VISION": 4, THERMAL: 5, "WARM SCAN": 1 })[this.cfg.modes[this.mi]] ?? this.cfg.mode; u.size.value = this.H * (this.r.getPixelRatio()) * .9;
    if (this.cfg.fly) { const z = 165 - ((s * 9) % 300); if (!this.dragged) { this.cam.position.set(88 + Math.sin(s * .2) * 2, 11 + Math.sin(s * .5) * 1.5, z); this.ctl.target.set(88, 14, z - 120); } }
    if (FROZEN != null && this.cfg.auto) { const a = FROZEN / 20000; const p = new THREE.Vector3(...this.cfg.cam).sub(new THREE.Vector3(...this.cfg.target)); p.applyAxisAngle(new THREE.Vector3(0, 1, 0), a); this.cam.position.copy(p.add(new THREE.Vector3(...this.cfg.target))); }
    if (this.plumeMat) this.plumeMat.uniforms.t.value = s;
    if (this.cfg.change) u.hiR.value = this.cfg.change[2] * (.85 + .25 * Math.sin(s * 3));
    if (this.drone) { const i = (s * 9) % this.path.length, a = this.path[Math.floor(i)], b = this.path[(Math.floor(i) + 1) % this.path.length]; this.drone.position.lerpVectors(a, b, i % 1); this.drone.lookAt(b); }
    this.ctl.update(); this.r.setScissorTest(false); this.r.setViewport(0, 0, this.W, this.H); this.r.render(this.scene, this.cam);
    if (this.inCam && this.W > 640 && this.cfg.modes[this.mi] !== "DEPTH") { // what the drone's camera sees, coloured by depth
      const iw = Math.round(this.W * .22), ih = Math.round(iw / 1.6), ix = this.W - iw - 24, iy = 54; this.inset = [ix, iy, iw, ih];
      this.inCam.position.copy(this.drone.position); this.inCam.lookAt(0, 0, 0); u.mode.value = 3; this.r.setScissorTest(true); this.r.setScissor(ix, this.H - iy - ih, iw, ih); this.r.setViewport(ix, this.H - iy - ih, iw, ih);
      this.r.render(this.scene, this.inCam); this.r.setScissorTest(false); u.mode.value = this.cfg.mode;
    } else this.inset = null;
    this.overlay(t);
  }
  overlay(t) {
    const o = this.ov.getContext("2d"), W = this.W, H = this.H, cfg = this.cfg; o.setTransform(this.dpr, 0, 0, this.dpr, 0, 0); o.clearRect(0, 0, W, H);
    const txt = (s, x, y, c, size = 10, align = "left", w = 400) => { o.font = `${w} ${size}px ${MONO}`; o.textAlign = align; o.textBaseline = "middle"; o.fillStyle = c; if ("letterSpacing" in o) o.letterSpacing = size * .1 + "px"; o.fillText(s, x, y); const m = o.measureText(s).width; if ("letterSpacing" in o) o.letterSpacing = "0px"; return m; };
    const tag = (x, y, s, c, right) => { o.font = `500 9.5px ${MONO}`; if ("letterSpacing" in o) o.letterSpacing = ".9px"; const w = o.measureText(s).width + 12; if ("letterSpacing" in o) o.letterSpacing = "0px"; const bx = right ? x - w : x; o.fillStyle = "rgba(2,3,6,.75)"; o.fillRect(bx, y - 9, w, 18); o.strokeStyle = c; o.lineWidth = 1; o.strokeRect(bx + .5, y - 8.5, w - 1, 17); txt(s, bx + 6, y + .5, c, 9.5, "left", 500); };
    const fg = "rgba(236,236,237,.95)", dim = "rgba(236,236,237,.85)", hot = "rgba(255,120,90,1)"; o.shadowColor = "rgba(0,0,0,.9)"; o.shadowBlur = 4;
    let gr = o.createLinearGradient(0, 0, 0, 60); gr.addColorStop(0, "rgba(0,0,0,.7)"); gr.addColorStop(1, "rgba(0,0,0,0)"); o.fillStyle = gr; o.fillRect(0, 0, W, 60);
    gr = o.createLinearGradient(0, H - 60, 0, H); gr.addColorStop(0, "rgba(0,0,0,0)"); gr.addColorStop(1, "rgba(0,0,0,.75)"); o.fillStyle = gr; o.fillRect(0, H - 60, W, 60);
    const ap = Math.min(1, Math.max(0, (t - this.sweepAt - 1800) / 800)); const placed = [];
    cfg.labels.forEach((L, i) => { if (small && i > 0) return; const p = this.project(L[0]); if (!p || p[0] < 0 || p[0] > W || p[1] < 0 || p[1] > H) return; o.globalAlpha = ap;
      const right = p[0] < W * .55; let lx = p[0] + (right ? 60 : -60), ly = Math.max(50, p[1] - 30); for (let k = 0; k < 8 && placed.some(q => Math.abs(q - ly) < 22); k++) ly += 22; placed.push(ly);
      const c = cfg.hi || i === 0 ? hot : fg; o.strokeStyle = c; o.lineWidth = 1; o.beginPath(); o.moveTo(p[0], p[1]); o.lineTo(lx, ly); o.lineTo(lx + (right ? 10 : -10), ly); o.stroke(); o.fillStyle = c; o.fillRect(p[0] - 2, p[1] - 2, 4, 4);
      tag(lx + (right ? 12 : -12), ly, L[1], c, !right); o.globalAlpha = 1; });
    if (this.drone) { const p = this.project(this.drone.position.toArray()); if (p) txt("UAV-02", p[0] + 12, p[1] - 12, "rgba(255,255,255,.9)", 9); }
    if (this.inset) { const I = this.inset; o.strokeStyle = "rgba(236,236,237,.6)"; o.strokeRect(I[0] + .5, I[1] + .5, I[2], I[3]); txt("UAV-02 CAMERA · DEPTH", I[0] + 6, I[1] - 9, dim, 8.5); }
    o.strokeStyle = "rgba(236,236,237,.6)"; o.lineWidth = 1.4; const l = 18, x = 10, y = 10, w = W - 20, h = H - 20; o.beginPath(); o.moveTo(x, y + l); o.lineTo(x, y); o.lineTo(x + l, y); o.moveTo(x + w - l, y); o.lineTo(x + w, y); o.lineTo(x + w, y + l); o.moveTo(x + w, y + h - l); o.lineTo(x + w, y + h); o.lineTo(x + w - l, y + h); o.moveTo(x + l, y + h); o.lineTo(x, y + h); o.lineTo(x, y + h - l); o.stroke();
    txt(cfg.title, 24, 26, fg); const sec = Math.floor((t + 41000) / 1000), tc = String(Math.floor(sec / 60) % 60).padStart(2, "0") + ":" + String(sec % 60).padStart(2, "0");
    const tw = txt("REC " + tc, W - 24, 26, fg, 10, "right"); if (Math.floor(t / 600) % 2 === 0) { o.fillStyle = "#e04e6a"; o.beginPath(); o.arc(W - 32 - tw, 26, 3.5, 0, TAU); o.fill(); }
    txt(cfg.modes.map((m, i) => i === this.mi ? `[${m}]` : m).join("  "), 24, H - 24, dim, 9);
    txt(small ? (this.n / 1e6).toFixed(1) + "M POINTS" : (this.n / 1e6).toFixed(2) + "M LASER POINTS · DRAG TO ORBIT · CLICK TO RESCAN", W - 24, H - 24, dim, 9, "right");
  }
}
const hosts = [];
let looping = false;
const loop = () => { hosts.forEach(h => { if (h.visible && !document.hidden && !h.dead) h.frame(); }); if (FROZEN == null) requestAnimationFrame(loop); };
export function mountLidar(fig) { const h = new Scan(fig); hosts.push(h); if (!looping && FROZEN == null) { looping = true; loop(); } return h; }
export function unmount(h) { h.dead = true; const k = hosts.indexOf(h); if (k >= 0) hosts.splice(k, 1); try { h.ctl.dispose(); h.r.dispose(); h.r.forceContextLoss(); } catch (e) { } h.ov.remove(); }
document.querySelectorAll("figure.th[data-lidar]").forEach(f => { if (f.closest("section.deck")) return; try { mountLidar(f); } catch (e) { console.warn("lidar", e); } });
if ("IntersectionObserver" in window) { const io = new IntersectionObserver(es => es.forEach(e => hosts.forEach(h => { if (h.fig === e.target) h.visible = e.isIntersecting; }))); hosts.forEach(h => io.observe(h.fig)); }
