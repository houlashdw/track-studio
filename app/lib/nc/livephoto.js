/* «Живое фото» (v52): фото -> карта глубины (Depth Anything V2 Small, Apache-2.0, ONNX uint8 через onnxruntime-web, офлайн после первой загрузки)
   -> WebGL-сетка с вытеснением по глубине, камера медленно въезжает вглубь. Звук управляет только светом (пятна ламп/окон + экспозиция).
   Без частиц, без временного шума, один непрерывный план. Подключается после nightcut.js: window.NightCutTS.live. */
(function () {
'use strict';
const NC = window.NightCutTS; if (!NC || NC.live) return;
const H = NC._h, F = H.F, FW = H.FW, FH = H.FH, FPS = H.FPS, envHits = H.envHits, bassGate = H.bassGate, hash = H.hash, rng = H.rng, clamp = H.clamp, sstep = H.sstep;
const ORT_VER = '1.22.0', CACHE = 'ts-lib-v1';
const ortBase = () => window.TS_LP_ORT || ('https://cdn.jsdelivr.net/npm/onnxruntime-web@' + ORT_VER + '/dist/');
const modelUrl = () => window.TS_LP_MODEL || 'https://raw.githubusercontent.com/houlashdw/track-studio/main/app/lib/depth/dav2s_u8.onnx';
const MW = 196, MH = 350; // вход модели: 9:16, кратно 14 (14x25 патчей)
const GW = 200, GH = 350; // сетка вершин
const LW = 180, LH = 320; // карта света
const smooth = (x) => x * x * (3 - 2 * x);

/* ---------- сеть/кэш: Cache API, кэш-первым ---------- */
async function getBuf(url, onBytes) {
  let c = null; try { c = await caches.open(CACHE); const m = await c.match(url); if (m) { const b = await m.arrayBuffer(); if (onBytes) onBytes('cache', b.byteLength); return b; } } catch (e) { c = null; }
  const r = await fetch(url, { cache: 'force-cache' }); if (!r.ok) throw new Error('нужна сеть: ' + r.status);
  const cl = r.clone(), b = await r.arrayBuffer(); if (onBytes) onBytes('net', b.byteLength);
  try { if (c) await c.put(url, cl); } catch (e) { }
  return b;
}
const DM = { ort: null, sess: null, loading: null, err: null, last: null };
async function loadOrt(st) {
  if (DM.ort) return DM.ort;
  const base = ortBase(), t0 = performance.now();
  const js = await getBuf(base + 'ort.wasm.min.js', (k, n) => { st.net = st.net || k === 'net'; st.bytes += n; });
  const sU = URL.createObjectURL(new Blob([js], { type: 'text/javascript' }));
  await new Promise((ok, no) => { const s = document.createElement('script'); s.src = sU; s.onload = ok; s.onerror = () => no(new Error('ort.js не загрузился')); document.head.appendChild(s); });
  const ort = window.ort; if (!ort) throw new Error('ort нет');
  const mjs = await getBuf(base + 'ort-wasm-simd-threaded.mjs', (k, n) => { st.net = st.net || k === 'net'; st.bytes += n; });
  const wasm = await getBuf(base + 'ort-wasm-simd-threaded.wasm', (k, n) => { st.net = st.net || k === 'net'; st.bytes += n; });
  ort.env.wasm.numThreads = 1; ort.env.wasm.proxy = false; ort.env.logLevel = 'error';
  ort.env.wasm.wasmPaths = { mjs: URL.createObjectURL(new Blob([mjs], { type: 'text/javascript' })), wasm: URL.createObjectURL(new Blob([wasm], { type: 'application/wasm' })) };
  DM.ort = ort; st.ortMs = Math.round(performance.now() - t0); return ort;
}
async function loadSession(st) {
  if (DM.sess) return DM.sess;
  if (DM.loading) return DM.loading;
  DM.loading = (async () => {
    const ort = await loadOrt(st), t0 = performance.now();
    const mb = await getBuf(modelUrl(), (k, n) => { st.net = st.net || k === 'net'; st.bytes += n; });
    const mk = () => ort.InferenceSession.create(new Uint8Array(mb), { executionProviders: ['wasm'], graphOptimizationLevel: 'disabled' });
    try { DM.sess = await mk(); } catch (e) { ort.env.wasm.wasmPaths = ortBase(); DM.sess = await mk(); st.directPaths = true; }
    st.loadMs = Math.round(performance.now() - t0); st.modelMB = +(mb.byteLength / 1048576).toFixed(1); return DM.sess;
  })();
  try { return await DM.loading; } finally { DM.loading = null; }
}

/* ---------- картинка: кроп 9:16 ---------- */
function cropCover(src, W, Hh) {
  const sw = src.naturalWidth || src.videoWidth || src.width, sh = src.naturalHeight || src.videoHeight || src.height;
  const ta = W / Hh, sa = sw / sh; let cx = 0, cy = 0, cw = sw, ch = sh;
  if (sa > ta) { cw = sh * ta; cx = (sw - cw) / 2; } else { ch = sw / ta; cy = (sh - ch) / 2; }
  const c = document.createElement('canvas'); c.width = W; c.height = Hh; const g = c.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high'; g.drawImage(src, cx, cy, cw, ch, 0, 0, W, Hh); return c;
}
function boxBlur(a, w, h, r, ch) { // ch каналов, 2 прохода по осям
  if (r < 1) return a; const o = new Float32Array(a.length), t = new Float32Array(a.length), n = 2 * r + 1;
  for (let c = 0; c < ch; c++) {
    for (let y = 0; y < h; y++) { let s = 0; for (let x = -r; x <= r; x++) s += a[(y * w + Math.min(w - 1, Math.max(0, x))) * ch + c]; for (let x = 0; x < w; x++) { t[(y * w + x) * ch + c] = s / n; s += a[(y * w + Math.min(w - 1, x + r + 1)) * ch + c] - a[(y * w + Math.max(0, x - r)) * ch + c]; } }
    for (let x = 0; x < w; x++) { let s = 0; for (let y = -r; y <= r; y++) s += t[(Math.min(h - 1, Math.max(0, y)) * w + x) * ch + c]; for (let y = 0; y < h; y++) { o[(y * w + x) * ch + c] = s / n; s += t[(Math.min(h - 1, y + r + 1) * w + x) * ch + c] - t[(Math.max(0, y - r) * w + x) * ch + c]; } }
  }
  return o;
}

/* ---------- глубина: модель или запасная ---------- */
async function depthModel(crop, st) {
  const sess = await loadSession(st), ort = DM.ort, c = document.createElement('canvas'); c.width = MW; c.height = MH; const g = c.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high'; g.drawImage(crop, 0, 0, MW, MH);
  const px = g.getImageData(0, 0, MW, MH).data, N = MW * MH, x = new Float32Array(3 * N), mean = [.485, .456, .406], std = [.229, .224, .225];
  for (let i = 0; i < N; i++) for (let k = 0; k < 3; k++) x[k * N + i] = (px[i * 4 + k] / 255 - mean[k]) / std[k];
  const t0 = performance.now(), out = await sess.run({ pixel_values: new ort.Tensor('float32', x, [1, 3, MH, MW]) }); st.runMs = Math.round(performance.now() - t0);
  const o = out[Object.keys(out)[0]], d = o.data, dims = o.dims; if (dims[dims.length - 1] !== MW || dims[dims.length - 2] !== MH) throw new Error('форма глубины ' + dims.join('x'));
  return Float32Array.from(d);
}
function depthFallback(crop) { // запасная: туннель к точке схода + мягкая яркость
  const w = 112, h = 196, c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(crop, 0, 0, w, h);
  const px = g.getImageData(0, 0, w, h).data, Y = new Float32Array(w * h); for (let i = 0; i < w * h; i++) Y[i] = (.2126 * px[i * 4] + .7152 * px[i * 4 + 1] + .0722 * px[i * 4 + 2]) / 255;
  const B = boxBlur(Y, w, h, 6, 1), mean = B.reduce((a, b) => a + b, 0) / B.length, d = new Float32Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const r = Math.hypot((x / w - .5) * 1.25, y / h - .44); let v = clamp(r * 1.55, 0, 1); v = Math.pow(v, 1.15) + .1 * (y / h - .5) + .14 * (B[y * w + x] - mean); d[y * w + x] = v; }
  return { d, w, h };
}
function normDepth(d) { // p2..p98 -> 0..1
  const s = Float32Array.from(d).sort(), lo = s[Math.floor(s.length * .02)], hi = s[Math.floor(s.length * .98)], k = 1 / Math.max(1e-6, hi - lo), o = new Float32Array(d.length); for (let i = 0; i < d.length; i++) o[i] = clamp((d[i] - lo) * k, 0, 1); return o;
}
function sample(d, w, h, u, v) { const x = clamp(u * (w - 1), 0, w - 1), y = clamp(v * (h - 1), 0, h - 1), x0 = x | 0, y0 = y | 0, x1 = Math.min(w - 1, x0 + 1), y1 = Math.min(h - 1, y0 + 1), fx = x - x0, fy = y - y0; return (d[y0 * w + x0] * (1 - fx) + d[y0 * w + x1] * fx) * (1 - fy) + (d[y1 * w + x0] * (1 - fx) + d[y1 * w + x1] * fx) * fy; }

/* ---------- пятна света (лампы/окна) -> карта свечения ---------- */
function lightMap(crop) {
  const c = document.createElement('canvas'); c.width = LW; c.height = LH; const g = c.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high'; g.drawImage(crop, 0, 0, LW, LH);
  const px = g.getImageData(0, 0, LW, LH).data, N = LW * LH, Y = new Float32Array(N), C = new Float32Array(N * 3);
  for (let i = 0; i < N; i++) { const r = px[i * 4] / 255, gg = px[i * 4 + 1] / 255, b = px[i * 4 + 2] / 255; C[i * 3] = r; C[i * 3 + 1] = gg; C[i * 3 + 2] = b; Y[i] = .2126 * r + .7152 * gg + .0722 * b; }
  const b1 = boxBlur(Y, LW, LH, 5, 1), b2 = boxBlur(Y, LW, LH, 16, 1), s = Float32Array.from(Y).sort(), p90 = s[Math.floor(N * .9)], p99 = s[Math.floor(N * .995)];
  const G = new Float32Array(N), pre = new Float32Array(N); let nsp = 0;
  for (let i = 0; i < N; i++) { const th = Math.max(Y[i] - b1[i], .55 * (Y[i] - b2[i])), hi = sstep(Math.max(.4, p90), Math.max(.7, p99 * .98), Y[i]); G[i] = smooth(clamp((th - .07) / .2, 0, 1)) * hi; pre[i] = G[i]; if (G[i] > .5) nsp++; }
  // компоненты для отчёта (число пятен)
  const seen = new Uint8Array(N), stk = []; let comps = 0, area = 0;
  for (let i0 = 0; i0 < N; i0++) { if (G[i0] < .35 || seen[i0]) continue; let a = 0; stk.length = 0; stk.push(i0); seen[i0] = 1; while (stk.length) { const i = stk.pop(); a++; const x = i % LW, y = (i / LW) | 0; for (const j of [x > 0 ? i - 1 : -1, x < LW - 1 ? i + 1 : -1, y > 0 ? i - LW : -1, y < LH - 1 ? i + LW : -1]) if (j >= 0 && !seen[j] && G[j] >= .35) { seen[j] = 1; stk.push(j); } } if (a >= 2 && a < N * .06) { comps++; area += a; } }
  const rgb = new Float32Array(N * 3); for (let i = 0; i < N; i++) for (let k = 0; k < 3; k++) rgb[i * 3 + k] = C[i * 3 + k] * G[i];
  const s1 = boxBlur(rgb, LW, LH, 2, 3), s2 = boxBlur(rgb, LW, LH, 9, 3), out = new Uint8Array(N * 4);
  for (let i = 0; i < N; i++) { for (let k = 0; k < 3; k++) out[i * 4 + k] = clamp(Math.round((s1[i * 3 + k] * 1.0 + s2[i * 3 + k] * 1.8) * 255), 0, 255); out[i * 4 + 3] = 255; }
  return { data: out, w: LW, h: LH, n: comps, share: area / N };
}

/* ---------- prepare: фото -> всё нужное для рендера ---------- */
async function prepare(src, o) {
  o = o || {}; const st = { src: 'fallback', bytes: 0, net: false }, T0 = performance.now(), crop = cropCover(src, FW, FH); let dep = null, err = null, rawD = null;
  if (!o.noModel && typeof WebAssembly !== 'undefined') {
    try { const d = await depthModel(crop, st); dep = { d: normDepth(d), w: MW, h: MH }; rawD = { d, w: MW, h: MH }; st.src = 'model'; } catch (e) { err = String((e && e.message) || e); DM.err = err; DM.sess = null; }
  }
  if (!dep) { const f = depthFallback(crop); dep = { d: normDepth(f.d), w: f.w, h: f.h }; }
  st.err = err; st.depthMs = Math.round(performance.now() - T0);
  // сетка глубины: чуть сгладить (убрать зубцы)
  const gd = new Float32Array(GW * GH); for (let y = 0; y < GH; y++) for (let x = 0; x < GW; x++) gd[y * GW + x] = sample(dep.d, dep.w, dep.h, x / (GW - 1), y / (GH - 1));
  const gs = boxBlur(boxBlur(gd, GW, GH, 1, 1), GW, GH, 1, 1);
  // подложка: сильно размытое фото
  const pc = document.createElement('canvas'); pc.width = 90; pc.height = 160; const pg = pc.getContext('2d', { willReadFrequently: true }); pg.drawImage(crop, 0, 0, 90, 160);
  const pd = pg.getImageData(0, 0, 90, 160), pf = new Float32Array(90 * 160 * 3); for (let i = 0; i < 90 * 160; i++) for (let k = 0; k < 3; k++) pf[i * 3 + k] = pd.data[i * 4 + k] / 255;
  const pb = boxBlur(boxBlur(pf, 90, 160, 3, 3), 90, 160, 3, 3), pdat = new Uint8Array(90 * 160 * 4); for (let i = 0; i < 90 * 160; i++) { for (let k = 0; k < 3; k++) pdat[i * 4 + k] = Math.round(clamp(pb[i * 3 + k] * .8, 0, 1) * 255); pdat[i * 4 + 3] = 255; }
  const lm = lightMap(crop);
  const med = (() => { const g = pg.getImageData(0, 0, 90, 160).data, a = []; for (let i = 0; i < g.length; i += 4) a.push((.2126 * g[i] + .7152 * g[i + 1] + .0722 * g[i + 2]) / 255); a.sort((x, y) => x - y); return a[a.length >> 1]; })();
  const tone = { med, lift: clamp(.25 / Math.max(.05, med), 1, 1.4), p: .3, k: 5.2, mix: .8 };
  // превью глубины (png-канвас) для отладки/отчёта
  const dc = document.createElement('canvas'); dc.width = GW; dc.height = GH; const dg = dc.getContext('2d'), di = dg.createImageData(GW, GH); for (let i = 0; i < GW * GH; i++) { const v = Math.round(gs[i] * 255); di.data[i * 4] = di.data[i * 4 + 1] = di.data[i * 4 + 2] = v; di.data[i * 4 + 3] = 255; } dg.putImageData(di, 0, 0);
  const id = (hash((src.naturalWidth || src.width) + 'x' + (src.naturalHeight || src.height) + ':' + Array.from(gs.subarray(0, 4000)).map((v) => Math.round(v * 99)).join('')) >>> 0).toString(36);
  DM.last = { src: st.src, ms: st.depthMs };
  return { id, tone, crop, raw: rawD, grid: gs, gw: GW, gh: GH, plate: { data: pdat, w: 90, h: 160 }, lights: lm, depthCanvas: dc, info: { src: st.src, ms: st.depthMs, runMs: st.runMs || 0, loadMs: st.loadMs || 0, ortMs: st.ortMs || 0, modelMB: st.modelMB || 0, bytes: st.bytes, net: st.net, err, spots: lm.n } };
}

/* ---------- план ---------- */
const ZN = 1.0, ZF = 4.0, TX = Math.tan(39.6 * Math.PI / 360), TY = Math.tan(65 * Math.PI / 360);
function plan(o) {
  const ev = o.ev || {}, Lreq = [15, 30, 60].includes(o.L) ? o.L : 15, W = H.pickWindow(ev, Lreq), L = Math.round(W.L * FPS) / FPS;
  const baseSeed = String(o.seed != null ? o.seed : (ev.seed != null ? ev.seed : 'x')) + '#' + (o.counter | 0), R = rng(hash(baseSeed + '@live')), lv = o.live; if (!lv) throw new Error('нужен prepare()');
  const sh = (x) => (x || []).map((y) => { const z = y.slice(); z[0] -= W.w0; return z; }).filter((y) => y[0] > -2.5 && y[0] < L + .5);
  const bpm = ev.bpm || 120; let kick = sh(ev.kick), snare = sh(ev.snare); const noEv = !(ev.kick && ev.kick.length);
  if (noEv) { kick = []; snare = []; const bt = 60 / bpm; for (let t = 0, k = 0; t < L; t += bt, k++) { (k % 4 === 2 ? snare : kick).push([t, .8]); } }
  const hookT = W.h0 - W.w0, D = .24 + R() * .18, drift = (R() < .5 ? -1 : 1) * (L > 15 ? .09 : .05) * (.8 + R() * .4);
  // скорость въезда: плавное ускорение на хуке
  const N = Math.round(L * FPS) + 1, U = new Float32Array(N); let acc = 0; U[0] = 0;
  const hk = (t) => (hookT > .5 && hookT < L - .8) ? sstep(hookT - .3, hookT + 1.4, t) * (1 - sstep(hookT + 4.5, hookT + 6.5, t)) : 0;
  for (let i = 1; i < N; i++) { acc += (1 + .8 * hk(i / FPS)) / FPS; U[i] = acc; } for (let i = 0; i < N; i++) U[i] /= acc;
  const P = { mode: 'live', live: lv, baseSeed, L, w0: W.w0, hookT, PI: 0, pixel: 0, style: 'low', shots: [{ a: 0, b: L }], acts: [], light: [255, 200, 120], bpm, title: '', photo: null, fxList: [], tries: 1, sig: 'live|' + lv.id, kick, snare, hat: sh(ev.hat), b808: sh(ev.b808), noEv, ov: { on: false },
    D, drift, U, stepHz: bpm / 60 * (bpm > 105 ? .5 : 1), phase0: R() * 6.28,
    info: { mode: 'live', world: 'Живое фото', depth: lv.info.src, depthMs: lv.info.ms, spots: lv.info.spots, edit: 'long', cuts: 1, dolly: +(D / ZF * 100).toFixed(1), hook: hookT > 0 ? +hookT.toFixed(2) : null, aspect: '9:16', tries: 1, w0: W.w0, hookT, style: 'live', shots: 1, title: false } };
  return P;
}
function camAt(P, t) {
  if (P.camFn) return P.camFn(t); // только для тестов
  const L = P.L, i = clamp(t * FPS, 0, P.U.length - 1), i0 = Math.floor(i), f = i - i0, u = P.U[i0] * (1 - f) + P.U[Math.min(P.U.length - 1, i0 + 1)] * f;
  let p; if (L <= 15.01) p = smooth(u); else { const a = smooth(Math.min(1, u / .62)), b = smooth(clamp((u - .62) / .38, 0, 1)); p = a - .45 * b; }
  const ramp = sstep(0, 1.2, t), ph = P.phase0 + t * P.stepHz * 2 * Math.PI;
  const x = P.drift * Math.sin(Math.PI * u) * 1 + .018 * Math.sin(ph * .5) * ramp, y = .012 * Math.cos(ph) * ramp - .004, z = P.D * p;
  return { x, y, z, yaw: -x * .12 + .006 * Math.sin(ph * .5) * ramp, pitch: .004 * Math.cos(ph) * ramp, u, p };
}

/* ---------- WebGL ---------- */
const VS = `#version 300 es
in vec3 aP; in vec2 aUV; uniform vec3 uCam; uniform vec2 uRot; uniform vec2 uT;
out vec2 vUV; out float vZ;
void main(){ vec3 p=aP-uCam; float cy=cos(uRot.x), sy=sin(uRot.x), cx=cos(uRot.y), sx=sin(uRot.y);
 p=vec3(cy*p.x+sy*p.z,p.y,-sy*p.x+cy*p.z); p=vec3(p.x,cx*p.y-sx*p.z,sx*p.y+cx*p.z);
 float zz=max(p.z,.05); float n=.05,f=40.; float zc=(zz*(f+n)-2.*f*n)/(f-n);
 gl_Position=vec4(p.x/uT.x, p.y/uT.y, zc, zz); vUV=aUV; vZ=zz; }`;
const FS = `#version 300 es
precision highp float; in vec2 vUV; in float vZ; uniform sampler2D uTex; uniform sampler2D uGlow; uniform vec4 uL; uniform vec4 uC; out vec4 o;
float sc(float x){ float p=uC.x,k=uC.y; float a=1./(1.+exp(-k*(x-p))), lo=1./(1.+exp(k*p)), hi=1./(1.+exp(-k*(1.-p))); return (a-lo)/(hi-lo); }
void main(){ vec3 c=texture(uTex,vUV).rgb; vec3 gl=texture(uGlow,vUV).rgb;
 c*=uL.x*uC.w; c+=gl*uL.y;
 float l=dot(c,vec3(.2126,.7152,.0722)); vec3 s=c*min(3.,sc(l)/max(l,.002)); c=mix(c,s,uC.z);
 vec2 q=vUV-.5; float v=1.-uL.z*dot(q,q)*1.6; c*=v; o=vec4(c*uL.w,1.); }`;
function buildGL() {
  const cv = document.createElement('canvas'); cv.width = FW; cv.height = FH;
  const gl = cv.getContext('webgl2', { antialias: true, alpha: false, preserveDrawingBuffer: true }); if (!gl) return null;
  const mk = (t, s) => { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw new Error('shader: ' + gl.getShaderInfoLog(x)); return x; };
  const pr = gl.createProgram(); gl.attachShader(pr, mk(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, mk(gl.FRAGMENT_SHADER, FS)); gl.bindAttribLocation(pr, 0, 'aP'); gl.bindAttribLocation(pr, 1, 'aUV'); gl.linkProgram(pr); if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) throw new Error('link: ' + gl.getProgramInfoLog(pr));
  const U = {}; ['uCam', 'uRot', 'uT', 'uTex', 'uGlow', 'uL', 'uC'].forEach((n) => { U[n] = gl.getUniformLocation(pr, n); });
  return { cv, gl, pr, U, key: null };
}
let GLX = null;
function tex(gl, w, h, data, src) { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 0); if (src) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src); else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, data); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE); return t; }
const zOf = (d) => 1 / (1 / ZF + d * (1 / ZN - 1 / ZF));
function upload(G, lv) {
  const gl = G.gl; if (G.key === lv.id) return; G.key = lv.id;
  const gw = lv.gw, gh = lv.gh, nv = gw * gh, pos = new Float32Array(nv * 5), z = new Float32Array(nv);
  for (let y = 0; y < gh; y++) for (let x = 0; x < gw; x++) { const i = y * gw + x, u = x / (gw - 1), v = y / (gh - 1), d = lv.grid[i], zz = zOf(d); z[i] = d; pos[i * 5] = (u - .5) * 2 * TX * zz; pos[i * 5 + 1] = (.5 - v) * 2 * TY * zz; pos[i * 5 + 2] = zz; pos[i * 5 + 3] = u; pos[i * 5 + 4] = v; }
  // индексы: пропускаем квады с длинным разрывом по глубине (на месте «дыр» видна размытая подложка)
  const idx = []; let cut = 0; const thr = lv.cutThr || .05;
  for (let y = 0; y < gh - 1; y++) for (let x = 0; x < gw - 1; x++) { const a = y * gw + x, b = a + 1, c = a + gw, d2 = c + 1, mx = Math.max(z[a], z[b], z[c], z[d2]), mn = Math.min(z[a], z[b], z[c], z[d2]); if (mx - mn > thr) { cut++; continue; } idx.push(a, c, b, b, c, d2); }
  lv.cut = cut / ((gw - 1) * (gh - 1)); lv.tris = idx.length / 3;
  // подложка: 2 треугольника на дальней плоскости
  const zp = ZF * 1.04, pb = nv; const pp = new Float32Array([(0 - .5) * 2 * TX * zp * 1.15, .5 * 2 * TY * zp * 1.15, zp, 0, 0, .5 * 2 * TX * zp * 1.15, .5 * 2 * TY * zp * 1.15, zp, 1, 0, -.5 * 2 * TX * zp * 1.15, -.5 * 2 * TY * zp * 1.15, zp, 0, 1, .5 * 2 * TX * zp * 1.15, -.5 * 2 * TY * zp * 1.15, zp, 1, 1]);
  const all = new Float32Array(pos.length + pp.length); all.set(pos); all.set(pp, pos.length);
  if (!G.vao) { G.vao = gl.createVertexArray(); G.vb = gl.createBuffer(); G.ib = gl.createBuffer(); }
  gl.bindVertexArray(G.vao); gl.bindBuffer(gl.ARRAY_BUFFER, G.vb); gl.bufferData(gl.ARRAY_BUFFER, all, gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 20, 0); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 12 + 8, 12);
  const ia = new Uint32Array(idx.length + 6); ia.set(idx); ia.set([pb, pb + 2, pb + 1, pb + 1, pb + 2, pb + 3], idx.length); G.nIdx = ia.length; G.nPl = 6;
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, G.ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, ia, gl.STATIC_DRAW);
  [G.tPhoto, G.tGlow, G.tPlate, G.tNoGlow].forEach((t) => t && gl.deleteTexture(t));
  G.tPhoto = tex(gl, 0, 0, null, lv.crop); G.tGlow = tex(gl, lv.lights.w, lv.lights.h, lv.lights.data); G.tPlate = tex(gl, lv.plate.w, lv.plate.h, lv.plate.data); G.tNoGlow = tex(gl, 1, 1, new Uint8Array([0, 0, 0, 255]));
}
function state(P, t) {
  const cam = camAt(P, t), pk = envHits(P.kick, t, .11, .4), ps = envHits(P.snare, t, .08, .3), bg = bassGate(P.b808, t);
  const expo = 1 + Math.min(.05, .03 * pk + .018 * ps + .008 * bg), glow = (.55 * pk + .4 * ps + .18 * bg) * .55;
  return { cam, pk, ps, bg, expo, glow };
}
function frame(P, t) {
  const lv = P.live; if (!GLX) GLX = buildGL(); const fx = F.getContext('2d');
  const S = state(P, t); P._st = S;
  if (!GLX) { // запасной 2D: масштаб + свечение
    const k = 1 + S.cam.z * .2, w = FW * k, h = FH * k; fx.drawImage(lv.crop, (FW - w) / 2 + S.cam.x * 300, (FH - h) / 2, w, h); fx.fillStyle = 'rgba(255,220,160,' + (S.glow * .05) + ')'; fx.fillRect(0, 0, FW, FH);
  } else {
    const gl = GLX.gl; upload(GLX, lv); gl.viewport(0, 0, FW, FH); gl.clearColor(0, 0, 0, 1); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.useProgram(GLX.pr); gl.bindVertexArray(GLX.vao);
    gl.uniform3f(GLX.U.uCam, S.cam.x, S.cam.y, S.cam.z); gl.uniform2f(GLX.U.uRot, S.cam.yaw, S.cam.pitch); gl.uniform2f(GLX.U.uT, TX, TY); gl.uniform1i(GLX.U.uTex, 0); gl.uniform1i(GLX.U.uGlow, 1);
    // 1) подложка (без свечения, чуть темнее)
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, GLX.tPlate); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, GLX.tNoGlow);
    gl.uniform4f(GLX.U.uC, lv.tone.p, lv.tone.k, lv.tone.mix, lv.tone.lift); gl.uniform4f(GLX.U.uL, S.expo, 0, .5, 1); gl.drawElements(gl.TRIANGLES, GLX.nPl, gl.UNSIGNED_INT, (GLX.nIdx - GLX.nPl) * 4);
    // 2) фото-меш
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, GLX.tPhoto); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, GLX.tGlow);
    gl.uniform4f(GLX.U.uL, S.expo, S.glow, .55, 1); gl.drawElements(gl.TRIANGLES, GLX.nIdx - GLX.nPl, gl.UNSIGNED_INT, 0);
    fx.drawImage(GLX.cv, 0, 0, FW, FH);
  }
  const fd = Math.max(P.noFade0 ? 0 : 1 - sstep(0, .35, t), sstep(P.L - .4, P.L, t)); if (fd > 0) { fx.fillStyle = 'rgba(2,2,4,' + fd + ')'; fx.fillRect(0, 0, FW, FH); }
  return F;
}
const metrics = (P, t) => ({ k: envHits(P.kick, t, .09, .3), s: envHits(P.snare, t, .09, .3), b: bassGate(P.b808, t), dark: 0, sil: 0, act: 0, hook: t >= P.hookT && t < P.hookT + 4 });
NC.live = { plan, frame, metrics, prepare, camAt, state, ready: () => !!DM.sess, depthInfo: () => DM.last, _DM: DM, GW, GH, ZN, ZF, TX, TY, zOf, tune: (k, v) => { if (k === 'cut' && GLX) { GLX.key = null; } } };
})();
