// Orthographic relief. Draw only on resize, interaction and brief pulses.
(() => {
  const cv = document.getElementById('sky');
  const stage = document.getElementById('stage');
  const hero = document.getElementById('hero');
  if (!cv || !stage || !hero || !window.Path2D) return;
  const ctx = cv.getContext('2d');
  if (!ctx) return;
  const mark = new Path2D('M0 -244 C4 -143 6 -77 16 -45 Q22 -29 56 -68 Q35 -35 40 -32 L53 -35 Q32 -22 48 -17 C69 -10 128 -5 200 0 C116 4 66 9 44 17 Q30 23 53 36 L39 33 Q35 38 55 68 Q21 30 16 46 C7 79 4 155 0 262 L0 60 Q4 16 24 0 Q4 -12 0 -60 Z M0 -244 C-4 -143 -6 -77 -16 -45 Q-22 -29 -56 -68 Q-35 -35 -40 -32 L-53 -35 Q-32 -22 -48 -17 C-69 -10 -128 -5 -200 0 C-116 4 -66 9 -44 17 Q-30 23 -53 36 L-39 33 Q-35 38 -55 68 Q-21 30 -16 46 C-7 79 -4 155 0 262 L0 60 Q-4 16 -24 0 Q-4 -12 0 -60 Z');
  function project(ctx, x, y, size, yaw, pitch) {
    const s = size / 560;
    const a = Math.cos(yaw), b = Math.sin(yaw);
    const u = Math.cos(pitch), v = Math.sin(pitch);
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(s, s);
    for (let z = -6; z <= 6; z++) {
      ctx.save();
      ctx.transform(a, b*v, 0, u, z*b, -z*a*v);
      ctx.fillStyle = z === 6 ? '#f3f3ef' : '#686c72';
      ctx.fill(mark);
      ctx.restore();
    }
    ctx.restore();
  }
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  // Keep the nodes on the ellipse. Rotate a single composited layer.
  const orbitLayer = document.createElement('canvas');
  orbitLayer.width = orbitLayer.height = 1024;
  orbitLayer.setAttribute('aria-hidden','true');
  Object.assign(orbitLayer.style,{position:'absolute',inset:'auto',pointerEvents:'none',transform:'rotate(-21.77deg)'});
  cv.before(orbitLayer);
  const orbitCtx = orbitLayer.getContext('2d');
  orbitCtx.translate(512,512);
  orbitCtx.scale(1024/323,1024/323);
  orbitCtx.strokeStyle='#76787c';
  orbitCtx.beginPath();
  orbitCtx.ellipse(0,0,120,73.6,0,0,2*Math.PI);
  orbitCtx.stroke();
  orbitCtx.fillStyle='#fafafa';
  for (const x of [-120,120]) {
    orbitCtx.beginPath();
    orbitCtx.arc(x,0,2.55,0,2*Math.PI);
    orbitCtx.fill();
  }
  const spin = orbitLayer.animate([{transform:'rotate(-21.77deg)'},{transform:'rotate(338.23deg)'}],
    {duration:12000,iterations:Infinity,easing:'linear'});
  function syncMotion() {
    if (reduced.matches || document.hidden) spin.pause();
    else spin.play();
  }
  syncMotion();
  reduced.addEventListener('change',syncMotion);
  document.addEventListener('visibilitychange',syncMotion);
  let yaw = 0, pitch = 0, pointer = null, pulse = -Infinity, raf = 0;
  let x, y, size, width, height;
  const clamp = n => Math.max(-1.32, Math.min(1.32, n));
  function refresh() {
    if (!raf) raf = requestAnimationFrame(paint);
  }
  function measure() {
    const r = stage.getBoundingClientRect(), box = hero.getBoundingClientRect();
    width = box.width;
    height = box.height;
    if (!width || !height) return;
    x = r.left - box.left + r.width / 2;
    y = r.top - box.top + r.height / 2;
    size = Math.min(r.width, r.height);
    Object.assign(orbitLayer.style,{left:(x-size/2)+'px',top:(y-size/2)+'px',width:size+'px',height:size+'px'});
    const dpr = Math.min(devicePixelRatio || 1, 2, 4096 / Math.max(width,height));
    cv.style.width = width + 'px';
    cv.style.height = height + 'px';
    cv.width = Math.round(width * dpr);
    cv.height = Math.round(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    refresh();
  }
  function paint(now) {
    raf = 0;
    ctx.clearRect(0, 0, width, height);
    const t = reduced.matches ? 1 : Math.max(0, Math.min(1, (now - pulse) / 3200));
    const wave = Math.sin(Math.PI * t) ** 2;
    const balance = Math.sin(2 * Math.PI * t) * wave;
    project(ctx,x,y,size*(.84+.045*wave),yaw+.38*balance,pitch-.15*wave);
    hero.classList.add('js','named','ready');
    if (t < 1 && !document.hidden) refresh();
  }
  function impact() { pulse = performance.now(); refresh(); }
  cv.addEventListener('pointerdown', e => {
    if (e.button !== 0 || pointer) return;
    pointer = {id:e.pointerId,x:e.clientX,y:e.clientY,yaw,pitch};
    cv.setPointerCapture(e.pointerId);
    cv.classList.add('grab');
  });
  cv.addEventListener('pointermove', e => {
    if (pointer?.id !== e.pointerId) return;
    yaw = clamp(pointer.yaw + (e.clientX-pointer.x)*.009);
    pitch = clamp(pointer.pitch - (e.clientY-pointer.y)*.009);
    refresh();
  });
  cv.addEventListener('pointerup', e => {
    if (pointer?.id === e.pointerId && Math.hypot(e.clientX-pointer.x,e.clientY-pointer.y)<4) impact();
  });
  cv.addEventListener('lostpointercapture', () => { pointer=null; cv.classList.remove('grab'); });
  cv.addEventListener('keydown', e => {
    switch (e.key) {
      case 'ArrowLeft': yaw=clamp(yaw-.14); break;
      case 'ArrowRight': yaw=clamp(yaw+.14); break;
      case 'ArrowUp': pitch=clamp(pitch+.14); break;
      case 'ArrowDown': pitch=clamp(pitch-.14); break;
      case 'Home': yaw=pitch=0; break;
      case 'Enter': case ' ': impact(); break;
      default: return;
    }
    e.preventDefault();
    refresh();
  });
  cv.addEventListener('dblclick', () => { yaw=pitch=0; refresh(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh(); });
  window.BSHero = { impact };
  window.addEventListener('resize',measure);
  if (window.ResizeObserver) {
    const observer = new ResizeObserver(measure);
    observer.observe(hero);
    observer.observe(stage);
  }
  measure();
  impact();
})();
