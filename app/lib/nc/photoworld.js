/* «Мир по фото» (v58): ГЕНЕРИК, без классов локаций. Фото -> глубина DAV2 (livephoto.js, сырая) -> метрическая шкала по плоскости пола (камера 1,6 м) ->
   облако точек -> нормали -> кусочно-плоская модель: пол, потолок, боковые стены (вид сверху: главная ось и пики расстояний), остаток (деревья, предметы) = сетка по глубине.
   Текстуры плоскостей = ректифицированные куски самого фото (обратная проекция + проверка видимости по глубине + заливка дыр push-pull), продолжение вглубь = модуль длиной
   в найденный период (автокорреляция вдоль оси) или зеркальный тайл; остаток повторяется копиями вдоль пути; дальний фон = размытое фото «на бесконечности».
   Камера — игрок от 1-го лица по свободной зоне пола. Звук = только свет (пятна фото пульсируют на кик/снейр/808). Подключается после livephoto.js: NightCutTS.pw. */
(function () {
'use strict';
const NC = window.NightCutTS; if (!NC || !NC.live || NC.pw) return;
const H = NC._h, F = H.F, FW = H.FW, FH = H.FH, FPS = H.FPS, envHits = H.envHits, bassGate = H.bassGate, hash = H.hash, rng = H.rng, clamp = H.clamp, sstep = H.sstep;
const TY = NC.live.TY, FOC = (FH / 2) / TY, TXP = (FW / 2) / FOC, CX = FW / 2, CY = FH / 2, HCAM = 1.6, LW = 180, LH = 320;
const sm = (x) => x * x * (3 - 2 * x);

/* ---------- мелочи ---------- */
function blur1(a, w, h, r) { if (r < 1) return Float32Array.from(a); const t = new Float32Array(a.length), o = new Float32Array(a.length), n = 2 * r + 1;
  for (let y = 0; y < h; y++) { let s = 0; for (let x = -r; x <= r; x++) s += a[y * w + clamp(x, 0, w - 1)]; for (let x = 0; x < w; x++) { t[y * w + x] = s / n; s += a[y * w + Math.min(w - 1, x + r + 1)] - a[y * w + Math.max(0, x - r)]; } }
  for (let x = 0; x < w; x++) { let s = 0; for (let y = -r; y <= r; y++) s += t[clamp(y, 0, h - 1) * w + x]; for (let y = 0; y < h; y++) { o[y * w + x] = s / n; s += t[Math.min(h - 1, y + r + 1) * w + x] - t[Math.max(0, y - r) * w + x]; } }
  return o; }
const pct = (arr, p) => { const s = Float32Array.from(arr).sort(); return s.length ? s[Math.min(s.length - 1, Math.floor(s.length * p))] : 0; };
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
function distTransform(occ, w, h) { // чамфер 3-4 в клетках, occ=1 — занято
  const d = new Float32Array(w * h), INF = 1e4; for (let i = 0; i < w * h; i++) d[i] = occ[i] ? 0 : INF;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { let v = d[y * w + x]; if (x > 0) v = Math.min(v, d[y * w + x - 1] + 1); if (y > 0) { v = Math.min(v, d[(y - 1) * w + x] + 1); if (x > 0) v = Math.min(v, d[(y - 1) * w + x - 1] + 1.414); if (x < w - 1) v = Math.min(v, d[(y - 1) * w + x + 1] + 1.414); } d[y * w + x] = v; }
  for (let y = h - 1; y >= 0; y--) for (let x = w - 1; x >= 0; x--) { let v = d[y * w + x]; if (x < w - 1) v = Math.min(v, d[y * w + x + 1] + 1); if (y < h - 1) { v = Math.min(v, d[(y + 1) * w + x] + 1); if (x < w - 1) v = Math.min(v, d[(y + 1) * w + x + 1] + 1.414); if (x > 0) v = Math.min(v, d[(y + 1) * w + x - 1] + 1.414); } d[y * w + x] = v; }
  return d; }

/* ---------- push-pull: заливка невидимых текселей ---------- */
function pullPush(col, wt, w, h) {
  const lv = [{ c: col, w: wt, W: w, H: h }];
  while (lv[lv.length - 1].W > 1 || lv[lv.length - 1].H > 1) {
    const a = lv[lv.length - 1], W2 = (a.W + 1) >> 1, H2 = (a.H + 1) >> 1, c = new Float32Array(W2 * H2 * 4), ww = new Float32Array(W2 * H2);
    for (let y = 0; y < H2; y++) for (let x = 0; x < W2; x++) { let sw = 0, r = 0, g = 0, b = 0, q = 0; for (let dy = 0; dy < 2; dy++) for (let dx = 0; dx < 2; dx++) { const xx = Math.min(a.W - 1, 2 * x + dx), yy = Math.min(a.H - 1, 2 * y + dy), i = yy * a.W + xx, k = a.w[i]; if (k > 0) { sw += k; r += a.c[i * 4] * k; g += a.c[i * 4 + 1] * k; b += a.c[i * 4 + 2] * k; q += a.c[i * 4 + 3] * k; } }
      const j = y * W2 + x; if (sw > 0) { c[j * 4] = r / sw; c[j * 4 + 1] = g / sw; c[j * 4 + 2] = b / sw; c[j * 4 + 3] = q / sw; ww[j] = Math.min(1, sw); } }
    lv.push({ c, w: ww, W: W2, H: H2 });
  }
  const top = lv[lv.length - 1]; if (top.w[0] <= 0) { top.c[0] = top.c[1] = top.c[2] = .3; top.w[0] = 1; }
  for (let L = lv.length - 2; L >= 0; L--) { const a = lv[L], b = lv[L + 1];
    for (let y = 0; y < a.H; y++) for (let x = 0; x < a.W; x++) { const i = y * a.W + x, k = a.w[i]; if (k >= 1) continue;
      const fx = clamp((x + .5) / 2 - .5, 0, b.W - 1), fy = clamp((y + .5) / 2 - .5, 0, b.H - 1), x0 = fx | 0, y0 = fy | 0, x1 = Math.min(b.W - 1, x0 + 1), y1 = Math.min(b.H - 1, y0 + 1), tx = fx - x0, ty = fy - y0;
      for (let ch = 0; ch < 4; ch++) { const v = (b.c[(y0 * b.W + x0) * 4 + ch] * (1 - tx) + b.c[(y0 * b.W + x1) * 4 + ch] * tx) * (1 - ty) + (b.c[(y1 * b.W + x0) * 4 + ch] * (1 - tx) + b.c[(y1 * b.W + x1) * 4 + ch] * tx) * ty; a.c[i * 4 + ch] = a.c[i * 4 + ch] * k + v * (1 - k); }
      a.w[i] = 1; } }
}

/* ---------- фото: уровни яркости для ректификации ---------- */
function photoLevels(crop, lm) {
  const lv = [], mk = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high'; g.drawImage(crop, 0, 0, w, h); return { w, h, d: g.getImageData(0, 0, w, h).data }; };
  lv.push(mk(FW, FH), mk(FW >> 1, FH >> 1), mk(FW >> 2, FH >> 2), mk(FW >> 3, FH >> 3));
  return { lv, lm };
}
function sampPhoto(PL, px, py, level, out) { // билинейно, координаты в пикселях кадра FWxFH
  const L = PL.lv[level], s = L.w / FW, x = clamp(px * s - .5, 0, L.w - 1), y = clamp(py * s - .5, 0, L.h - 1), x0 = x | 0, y0 = y | 0, x1 = Math.min(L.w - 1, x0 + 1), y1 = Math.min(L.h - 1, y0 + 1), tx = x - x0, ty = y - y0, d = L.d;
  const a = (y0 * L.w + x0) * 4, b = (y0 * L.w + x1) * 4, c = (y1 * L.w + x0) * 4, e = (y1 * L.w + x1) * 4, w00 = (1 - tx) * (1 - ty), w10 = tx * (1 - ty), w01 = (1 - tx) * ty, w11 = tx * ty;
  out[0] = (d[a] * w00 + d[b] * w10 + d[c] * w01 + d[e] * w11) / 255; out[1] = (d[a + 1] * w00 + d[b + 1] * w10 + d[c + 1] * w01 + d[e + 1] * w11) / 255; out[2] = (d[a + 2] * w00 + d[b + 2] * w10 + d[c + 2] * w01 + d[e + 2] * w11) / 255; }

/* ---------- анализ: калибровка, облако, плоскости ---------- */
function analyze(lv, o) {
  o = o || {}; const T0 = performance.now(), raw = lv.raw; if (!raw) return null;
  const gw = raw.w, gh = raw.h, N = gw * gh, R = rng(hash('pw:' + lv.id)), info = { gw, gh };
  const d = blur1(raw.d, gw, gh, 1), px = (i) => (i + .5) * FW / gw, py = (j) => (j + .5) * FH / gh;
  // --- метрическая шкала по полу: нижняя огибающая d(y) линейна по строке
  const ys = [], ds = [];
  for (let j = Math.floor(gh * .5); j < gh; j++) { const a = []; for (let i = Math.floor(gw * .22); i < Math.ceil(gw * .78); i++) a.push(d[j * gw + i]); ys.push(py(j)); ds.push(pct(a, .25)); }
  const dr = Math.max(...ds) - Math.min(...ds) + 1e-6, tol = .035 * dr; let best = null;
  for (let it = 0; it < 400; it++) { const a = Math.floor(R() * ys.length), b = Math.floor(R() * ys.length); if (Math.abs(ys[a] - ys[b]) < 80) continue; const s = (ds[a] - ds[b]) / (ys[a] - ys[b]), c = ds[a] - s * ys[a]; if (s <= 0) continue;
    let n = 0; for (let k = 0; k < ys.length; k++) if (Math.abs(ds[k] - (s * ys[k] + c)) < tol) n++; if (!best || n > best.n) best = { s, c, n }; }
  let calib = 'fallback', delta = 0, kappa = 1, yh = CY;
  if (best) { // МНК по инлайерам
    let sx = 0, sy = 0, sxx = 0, sxy = 0, n = 0; for (let k = 0; k < ys.length; k++) if (Math.abs(ds[k] - (best.s * ys[k] + best.c)) < tol) { sx += ys[k]; sy += ds[k]; sxx += ys[k] * ys[k]; sxy += ys[k] * ds[k]; n++; }
    if (n >= 8) { const s = (n * sxy - sx * sy) / Math.max(1e-9, n * sxx - sx * sx), c = (sy - s * sx) / n, y0 = -c / s, fr = n / ys.length;
      info.floor = { s, c, yh: y0, frac: +fr.toFixed(2) };
      if (s > 0 && fr > .45 && y0 > -.6 * FH && y0 < .78 * FH && Math.abs(Math.atan((CY - y0) / FOC)) < .5) { yh = y0; delta = Math.atan((CY - yh) / FOC); kappa = s * FOC * HCAM / Math.cos(delta); calib = 'floor'; } }
  }
  if (calib !== 'floor') { const md = pct(d, .5); kappa = 6 * md; }
  const sd = Math.sin(delta), cd = Math.cos(delta); info.calib = calib; info.deltaDeg = +(delta * 180 / Math.PI).toFixed(1); info.kappa = +kappa.toFixed(3);
  // --- облако (непривязанные к оси координаты, камера в (0,HCAM,0))
  const X = new Float32Array(N), Y = new Float32Array(N), Zp = new Float32Array(N), ZC = new Float32Array(N), sky = new Uint8Array(N), dmin = kappa / 100;
  for (let j = 0; j < gh; j++) for (let i = 0; i < gw; i++) { const k = j * gw + i, zc = kappa / Math.max(d[k], dmin * .5); sky[k] = d[k] < dmin ? 1 : 0; const z = Math.min(zc, 120), xr = (px(i) - CX) / FOC, yr = (CY - py(j)) / FOC, Xc = xr * z, Yc = yr * z;
    ZC[k] = z; X[k] = Xc; Y[k] = HCAM + Yc * cd - z * sd; Zp[k] = Yc * sd + z * cd; }
  // --- нормали
  const NX = new Float32Array(N), NY = new Float32Array(N), NZ = new Float32Array(N), nv = new Uint8Array(N), q = 2;
  for (let j = q; j < gh - q; j++) for (let i = q; i < gw - q; i++) { const k = j * gw + i; if (sky[k]) continue; const a = k + q, b = k - q, c2 = k + q * gw, e = k - q * gw; if (sky[a] || sky[b] || sky[c2] || sky[e]) continue;
    const z0 = ZC[k]; if (Math.abs(ZC[a] - ZC[b]) > .25 * z0 + .15 || Math.abs(ZC[c2] - ZC[e]) > .25 * z0 + .15) continue;
    const tx = [X[a] - X[b], Y[a] - Y[b], Zp[a] - Zp[b]], ty = [X[c2] - X[e], Y[c2] - Y[e], Zp[c2] - Zp[e]]; let n = cross(tx, ty); const l = Math.hypot(n[0], n[1], n[2]); if (l < 1e-9) continue; n = n.map((v) => v / l);
    if (n[0] * (0 - X[k]) + n[1] * (HCAM - Y[k]) + n[2] * (0 - Zp[k]) < 0) n = n.map((v) => -v); NX[k] = n[0]; NY[k] = n[1]; NZ[k] = n[2]; nv[k] = 1; }
  // --- главная ось: вид сверху, вертикальные поверхности
  const vert = []; for (let j = q; j < gh - q; j += 2) for (let i = q; i < gw - q; i += 2) { const k = j * gw + i; if (!nv[k]) continue; if (Math.abs(NY[k]) < .5 && Y[k] > .2 && Y[k] < 3.5 && ZC[k] > .8 && ZC[k] < 35) vert.push(k); }
  let theta = 0; const NB = 334, hist = new Float32Array(NB), binOf = (qq) => Math.floor((qq + 20) / .12);
  const scoreT = (th) => { hist.fill(0); const c = Math.cos(th), s = Math.sin(th); for (const k of vert) { const b = binOf(X[k] * c - Zp[k] * s); if (b >= 0 && b < NB) hist[b] += clamp(ZC[k], 1, 20); } let sc = 0; for (let b = 0; b < NB; b++) sc += hist[b] * hist[b]; return sc * (1 - .6 * Math.abs(th) / .785); };
  if (vert.length > 150) { let bs = -1; for (let a = -30; a <= 30; a += 1.5) { const s = scoreT(a * Math.PI / 180); if (s > bs) { bs = s; theta = a * Math.PI / 180; } } }
  const ct = Math.cos(theta), st = Math.sin(theta); info.thetaDeg = +(theta * 180 / Math.PI).toFixed(1); info.nVert = vert.length;
  // выровненные координаты всех точек
  const XA = new Float32Array(N), ZA = new Float32Array(N); for (let k = 0; k < N; k++) { XA[k] = X[k] * ct - Zp[k] * st; ZA[k] = X[k] * st + Zp[k] * ct; }
  // --- боковые стены: пики по q=x'
  const walls = {}; { hist.fill(0); const idxBy = []; for (const k of vert) { if (ZA[k] < 0 || ZA[k] > 40) continue; const b = binOf(XA[k]); if (b >= 0 && b < NB) { hist[b] += clamp(ZC[k], 1, 20); } idxBy.push(k); }
    let tot = 0; for (let b = 0; b < NB; b++) tot += hist[b]; const hs = new Float32Array(NB); for (let b = 1; b < NB - 1; b++) hs[b] = (hist[b - 1] + 2 * hist[b] + hist[b + 1]) / 4;
    for (const sd2 of [-1, 1]) { const cands = [];
      for (let b = 3; b < NB - 3; b++) { const qv = -20 + (b + .5) * .12; if (qv * sd2 < .45) continue; if (hs[b] < hs[b - 1] || hs[b] <= hs[b + 1]) continue; let mass = 0; for (let t2 = -3; t2 <= 3; t2++) mass += hist[b + t2]; if (mass < Math.max(.045 * tot, 30)) continue;
        const ins = idxBy.filter((k) => Math.abs(XA[k] - qv) < .36); if (ins.length < 25) continue; const zs = ins.map((k) => ZA[k]), yss = ins.map((k) => Y[k]), zext = pct(zs, .95) - pct(zs, .05), yext = pct(yss, .95) - pct(yss, .05);
        if (zext < 3.2 || yext < .9) continue; cands.push({ qv, mass, ins, zext, yext, sc: mass / (1 + .15 * Math.abs(qv)) }); }
      cands.sort((a, b) => b.sc - a.sc); if (cands[0]) { const c = cands[0], xs = c.ins.map((k) => XA[k]); const xw = pct(xs, .5); walls[sd2 < 0 ? 'L' : 'R'] = { x: xw, mass: c.mass, zext: c.zext, yext: c.yext, top: pct(c.ins.map((k) => Y[k]), .97), n: c.ins.length }; } } }
  info.walls = { L: walls.L ? +walls.L.x.toFixed(2) : null, R: walls.R ? +walls.R.x.toFixed(2) : null };
  // --- потолок: горизонтальные поверхности, смотрящие вниз
  let ceilH = null; { const cy = []; let nn = 0; for (let k = 0; k < N; k++) if (!sky[k]) nn++; for (let j = q; j < gh - q; j += 2) for (let i = q; i < gw - q; i += 2) { const k = j * gw + i; if (nv[k] && NY[k] < -.7 && Y[k] > 1.9 && Y[k] < 9 && ZC[k] < 40) cy.push(Y[k]); }
    if (cy.length > .012 * nn / 4 && cy.length > 60) { const hb = new Float32Array(120); for (const v of cy) { const b = Math.floor(v / .1); if (b >= 0 && b < 120) hb[b]++; } let bi = 0; for (let b = 1; b < 119; b++) if (hb[b - 1] + hb[b] + hb[b + 1] > hb[bi - 1 >= 0 ? bi - 1 : 0] + hb[bi] + hb[bi + 1]) bi = b; const near = cy.filter((v) => Math.abs(v - (bi + .5) * .1) < .35); if (near.length > .6 * cy.length * .5 && near.length > 50) ceilH = pct(near, .5); } }
  info.ceil = ceilH != null ? +ceilH.toFixed(2) : null;
  // --- назначение пикселей плоскостям
  const asg = new Uint8Array(N); // 1 пол 2 потолок 3 стена
  for (let k = 0; k < N; k++) { if (sky[k]) { asg[k] = 9; continue; } const z = ZC[k], tl = .13 + .012 * z;
    if (nv[k] ? NY[k] > .55 : true) { if (Math.abs(Y[k]) < tl) { asg[k] = 1; continue; } }
    if (ceilH != null && Math.abs(Y[k] - ceilH) < tl + .05 && (!nv[k] || NY[k] < -.5)) { asg[k] = 2; continue; }
    for (const s2 of ['L', 'R']) { const w = walls[s2]; if (w && Math.abs(XA[k] - w.x) < .17 + .016 * z && ZA[k] > -1 && (!nv[k] || Math.abs(NY[k]) < .6) && Y[k] > .05) { asg[k] = 3; break; } } }
  // --- остаток: сетка по глубине (выровненные координаты)
  const gx = gw - 1, gy = gh - 1, qm = new Uint8Array(gx * gy);
  for (let j = 0; j < gy; j++) for (let i = 0; i < gx; i++) { const k = j * gw + i, ks = [k, k + 1, k + gw, k + gw + 1]; let ok = true, allp = true, zmn = 1e9, zmx = 0, ymx = -9, ymn = 9; for (const m of ks) { if (asg[m] === 9) { ok = false; break; } if (asg[m] === 0) allp = false; zmn = Math.min(zmn, ZC[m]); zmx = Math.max(zmx, ZC[m]); ymx = Math.max(ymx, Y[m]); ymn = Math.min(ymn, Y[m]); }
    if (!ok || allp) continue; if (zmx - zmn > .045 * zmn + .07) continue; if (zmn > 60) continue; qm[j * gx + i] = 1; }
  // связные компоненты: отбросить мелкие/плоские «обломки»
  const comp = new Int32Array(gx * gy).fill(-1); let nc = 0, dropped = 0; const stack = [];
  for (let s0 = 0; s0 < gx * gy; s0++) { if (!qm[s0] || comp[s0] >= 0) continue; let cnt = 0, maxY = -9, minY = 9, sx = 0, sz = 0; const lst = []; stack.length = 0; stack.push(s0); comp[s0] = nc;
    while (stack.length) { const c = stack.pop(); cnt++; lst.push(c); const i = c % gx, j = (c / gx) | 0, k = j * gw + i; maxY = Math.max(maxY, Y[k]); minY = Math.min(minY, Y[k]); sz += ZA[k];
      if (i > 0 && qm[c - 1] && comp[c - 1] < 0) { comp[c - 1] = nc; stack.push(c - 1); } if (i < gx - 1 && qm[c + 1] && comp[c + 1] < 0) { comp[c + 1] = nc; stack.push(c + 1); } if (j > 0 && qm[c - gx] && comp[c - gx] < 0) { comp[c - gx] = nc; stack.push(c - gx); } if (j < gy - 1 && qm[c + gx] && comp[c + gx] < 0) { comp[c + gx] = nc; stack.push(c + gx); } }
    nc++; if (cnt < 90 || (maxY < .3 && cnt < 900) || (minY > 2.3 && cnt < 400 && ceilH != null)) { for (const c of lst) qm[c] = 0; dropped += cnt; } }
  info.resQuads = qm.reduce((a, b) => a + b, 0); info.dropQuads = dropped;
  // --- свободная ширина и конец прохода: сетка препятствий (поверхности остатка на высоте .25..2)
  const obs = []; for (let j = 0; j < gy; j += 1) for (let i = 0; i < gx; i += 1) { if (!qm[j * gx + i]) continue; const k = j * gw + i; if (Y[k] > .25 && Y[k] < 2.0 && ZA[k] > 0) obs.push(XA[k], ZA[k]); }
  const xl = walls.L ? walls.L.x : -9, xr = walls.R ? walls.R.x : 9;
  // конец: первая строка z', где вся свободная ширина занята (клиренс .45)
  let Pz = 24; { const cs = .1, nx = Math.ceil((xr - xl) / cs) + 1, nz = Math.ceil(40 / cs) + 1, occ = new Uint8Array(nx * nz); for (let m = 0; m < obs.length; m += 2) { const ix = Math.round((obs[m] - xl) / cs), iz = Math.round(obs[m + 1] / cs); if (ix >= 0 && ix < nx && iz >= 0 && iz < nz) occ[iz * nx + ix] = 1; }
    const dt = distTransform(occ, nx, nz); let fb = 99; for (let iz = 8; iz < nz; iz++) { let free = false; for (let ix = Math.ceil(.55 / cs); ix < nx - Math.ceil(.55 / cs); ix++) if (dt[iz * nx + ix] * cs > .45) { free = true; break; } if (!free) { fb = iz * cs; break; } }
    info.firstBlock = fb < 99 ? +fb.toFixed(1) : null; if (fb < 99) Pz = clamp(fb - .9, 5, 24); }
  info.Pz = +Pz.toFixed(1);
  info.ms = Math.round(performance.now() - T0);
  return { info, gw, gh, N, calib, delta, theta, kappa, yh, X, Y, ZA, XA, ZC, sky, asg, qm, walls, ceilH, Pz, obs, d };
}

/* ---------- ректификация плоскости из фото ---------- */
function rectify(A, PL, kind, fix, o) { // kind: floor|ceil|wall; fix: y (floor/ceil) или x' (wall)
  const th = A.theta, ct = Math.cos(th), st = Math.sin(th), sd = Math.sin(A.delta), cd = Math.cos(A.delta);
  const U = o.U, v0 = o.v0, v1 = o.v1; let tsz = o.tsz || Math.max(.05, U / 1000, (v1 - v0) / 480); const Wt = Math.ceil(U / tsz), Ht = Math.ceil((v1 - v0) / tsz);
  const col = new Float32Array(Wt * Ht * 4), wt = new Float32Array(Wt * Ht), ZCm = A.ZC, gw = A.gw, gh = A.gh, tmp = [0, 0, 0], lm = PL.lm; let nval = 0;
  const zAt = (pxx, pyy) => { const x = clamp(pxx / FW * gw - .5, 0, gw - 1), y = clamp(pyy / FH * gh - .5, 0, gh - 1), x0 = x | 0, y0 = y | 0, x1 = Math.min(gw - 1, x0 + 1), y1 = Math.min(gh - 1, y0 + 1), tx = x - x0, ty = y - y0, a = ZCm; return (a[y0 * gw + x0] * (1 - tx) + a[y0 * gw + x1] * tx) * (1 - ty) + (a[y1 * gw + x0] * (1 - tx) + a[y1 * gw + x1] * tx) * ty; };
  const skyAt = (pxx, pyy) => A.sky[clamp(Math.round(pyy / FH * gh - .5), 0, gh - 1) * gw + clamp(Math.round(pxx / FW * gw - .5), 0, gw - 1)];
  const u0 = o.u0 || 0, nrm = kind === 'wall' ? [1, 0, 0] : [0, 1, 0];
  for (let j = 0; j < Ht; j++) { const v = v0 + (j + .5) * tsz; for (let i = 0; i < Wt; i++) { const u = u0 + (i + .5) * tsz; let xq, y, zq;
      if (kind === 'wall') { xq = fix; y = v; zq = u; } else { xq = v; y = fix; zq = u; }
      const x = xq * ct + zq * st, z = -xq * st + zq * ct, pcx = x, pcy = y - HCAM, pcz = z, xc = pcx, yc = pcy * cd + pcz * sd, zc = -pcy * sd + pcz * cd;
      if (zc < .25) continue; const ppx = CX + FOC * xc / zc, ppy = CY - FOC * yc / zc; if (ppx < 1 || ppx > FW - 2 || ppy < 1 || ppy > FH - 2) continue;
      const zm = zAt(ppx, ppy); if (Math.abs(zc - zm) > .11 * zc + .14 && !(skyAt(ppx, ppy) && false)) continue;
      const rl = Math.hypot(pcx, pcy, pcz), cosi = Math.abs((kind === 'wall' ? (pcx * ct - pcz * st) : pcy) / rl), fp = tsz * FOC / zc / Math.sqrt(Math.max(.08, cosi)), lev = clamp(Math.round(Math.log2(Math.max(1, fp))), 0, 3);
      sampPhoto(PL, ppx, ppy, lev, tmp); const k = j * Wt + i; col[k * 4] = tmp[0]; col[k * 4 + 1] = tmp[1]; col[k * 4 + 2] = tmp[2];
      const li = (Math.min(LH - 1, Math.max(0, Math.round(ppy / FH * LH))) * LW + Math.min(LW - 1, Math.max(0, Math.round(ppx / FW * LW)))) * 4; col[k * 4 + 3] = Math.max(lm.data[li], lm.data[li + 1], lm.data[li + 2]) / 255; wt[k] = 1; nval++; } }
  // колонки: доля валидных
  const cv = new Float32Array(Wt); for (let i = 0; i < Wt; i++) { let s = 0; for (let j = 0; j < Ht; j++) s += wt[j * Wt + i]; cv[i] = s / Ht; }
  const vmask = Float32Array.from(wt), c0 = Float32Array.from(col);
  return { kind, fix, u0, U: Wt * tsz, v0, v1: v0 + Ht * tsz, tsz, Wt, Ht, col, wt, cv, vmask, c0, nval, frac: nval / (Wt * Ht) };
}
const SHARP = { on: true, fpMax: .035, tmin: .003, maxT: 1.3e6, maxC: .5e6, maxW: .8e6, dim: 3072, nearPen: .1, det: 1, fogP: .5, fogK: 1.3, acMax: .3, detL: 2.2, pmMax: 3.2, detRamp: 2.2, mir: 1, us: .5, rad: 1 };
function sharpenTex(Pl, amt, rad) { // мягкая нерезкая маска по яркости (тайл фото растянут до ~1-2 текселей на пиксель фото)
  const W = Pl.Wt, H = Pl.Ht, d = Pl.data, n = W * H, Y = new Float32Array(n); for (let i = 0; i < n; i++) Y[i] = .2126 * d[i * 4] + .7152 * d[i * 4 + 1] + .0722 * d[i * 4 + 2];
  const B = blur1(Y, W, H, Math.max(1, Math.round(rad))); for (let i = 0; i < n; i++) { const m = Math.min(1, .25 + Y[i] / 64), dl = (Y[i] - B[i]) * amt * m, c = Math.max(-18, Math.min(18, dl)); for (let k = 0; k < 3; k++) d[i * 4 + k] = clamp(Math.round(d[i * 4 + k] + c), 0, 255); } }
function mirrorFill(Pl) { // пол/потолок: в колонке (фиксированный z) видна лишь полоса по x; снаружи — зеркало полосы (сохраняет зерно, вместо горизонтальных мазков pull-push)
  const W = Pl.Wt, H = Pl.Ht, col = Pl.col, wt = Pl.wt, minL = Math.max(8, Math.round(.5 / Pl.tsz));
  for (let i = 0; i < W; i++) { let bs = -1, bl = 0, rs = -1, last = -9; for (let j = 0; j <= H; j++) { const ok = j < H && wt[j * W + i] > 0; if (ok) { if (rs < 0) rs = j; last = j; } else if (rs >= 0 && (j >= H || j - last > 3)) { if (last - rs + 1 > bl) { bl = last - rs + 1; bs = rs; } rs = -1; } }
    if (bl < minL || bl >= H) continue; const ja = bs, jb = bs + bl - 1, L = bl, per = 2 * L;
    for (let j = 0; j < H; j++) { if (j >= ja && j <= jb) continue; let m = (j < ja ? ja - 1 - j : j - jb - 1) % per; if (m >= L) m = per - 1 - m; const js = j < ja ? ja + m : jb - m, k = j * W + i, q = js * W + i; if (wt[q] <= 0) continue; col[k * 4] = col[q * 4]; col[k * 4 + 1] = col[q * 4 + 1]; col[k * 4 + 2] = col[q * 4 + 2]; col[k * 4 + 3] = col[q * 4 + 3]; wt[k] = 1; } } }
function buildDetail(Pl, firstU) { // высокочастотная «фактура» (зерно) из самой плотной части тайла пола/потолка: относительный контраст, зеркальный тайл вдоль u
  const tsz = Pl.tsz, da = Math.max(Pl.u0 + .2, firstU + .15), i0 = Math.round((da - Pl.u0) / tsz), Wd = Math.min(Math.round(SHARP.detL / tsz), Pl.Wt - i0), H = Pl.Ht; if (Wd < 40) return;
  const Y = new Float32Array(Wd * H); for (let j = 0; j < H; j++) for (let i = 0; i < Wd; i++) { const k = (j * Pl.Wt + i0 + i) * 4; Y[j * Wd + i] = .2126 * Pl.data[k] + .7152 * Pl.data[k + 1] + .0722 * Pl.data[k + 2]; }
  const B = blur1(Y, Wd, H, Math.max(3, Math.round(.045 / tsz))), d = new Uint8Array(Wd * H * 4);
  for (let i = 0; i < Wd * H; i++) { const rel = clamp((Y[i] - B[i]) / (B[i] + 8), -.6, .6), v = clamp(Math.round(128 + rel * 212), 0, 255); d[i * 4] = d[i * 4 + 1] = d[i * 4 + 2] = v; d[i * 4 + 3] = 255; }
  let ac = 0; { const lagMax = 60, nS = 40; for (let q = 0; q < nS; q++) { const i = Math.floor((q + .5) * Wd / nS); let m = 0, nn = 0; const col = []; for (let j = 0; j < H; j++) { const k = j * Wd + i; if (B[k] > 1) { col.push((Y[k] - B[k]) / (B[k] + 8)); } } if (col.length < 400) continue; let v0 = 0; for (const x of col) v0 += x * x; if (v0 < 1e-6) continue; for (let lag = 6; lag <= lagMax; lag++) { let c = 0; for (let j = 0; j + lag < col.length; j++) c += col[j] * col[j + lag]; m = Math.max(m, c / v0); } ac += m; nn++; } ac = ac / Math.max(1, nS); }
  Pl.detAc = ac; if (ac > SHARP.acMax) return;
  Pl.det = { W: Wd, H, data: d, a: Pl.u0 + i0 * tsz, L: Wd * tsz, r0: Math.max(da + SHARP.detL, firstU + SHARP.detRamp) }; }
function finishTex(Pl) { // заливка и в Uint8
  if (SHARP.on && SHARP.mir && Pl.kind !== 'wall') mirrorFill(Pl);
  pullPush(Pl.col, Pl.wt, Pl.Wt, Pl.Ht); const n = Pl.Wt * Pl.Ht, u8 = new Uint8Array(n * 4); for (let i = 0; i < n * 4; i++) u8[i] = clamp(Math.round(Pl.col[i] * 255), 0, 255); Pl.data = u8; }
function findPeriod(Pl) { // период вдоль u по автокорреляции профилей колонок (8 полос по v)
  const NBd = 8, step = 2, nc = Math.floor(Pl.Wt / step), tsz = Pl.tsz * step; const f = [], ok = [];
  for (let c = 0; c < nc; c++) { const ff = new Float32Array(NBd), oo = new Uint8Array(NBd); for (let b = 0; b < NBd; b++) { let s = 0, n = 0; const j0 = Math.floor(b * Pl.Ht / NBd), j1 = Math.floor((b + 1) * Pl.Ht / NBd); for (let jj = j0; jj < j1; jj++) for (let ii = c * step; ii < c * step + step; ii++) { const k = jj * Pl.Wt + ii; if (Pl.vmask[k] > 0) { s += .2126 * Pl.c0[k * 4] + .7152 * Pl.c0[k * 4 + 1] + .0722 * Pl.c0[k * 4 + 2]; n++; } } if (n >= .35 * (j1 - j0) * step) { ff[b] = s / n; oo[b] = 1; } } f.push(ff); ok.push(oo); }
  // стандартизация по полосам
  for (let b = 0; b < NBd; b++) { let s = 0, n = 0; for (let c = 0; c < nc; c++) if (ok[c][b]) { s += f[c][b]; n++; } if (n < 8) { for (let c = 0; c < nc; c++) ok[c][b] = 0; continue; } const m = s / n; let v = 0; for (let c = 0; c < nc; c++) if (ok[c][b]) v += (f[c][b] - m) ** 2; const sdv = Math.sqrt(v / n) + 1e-4; for (let c = 0; c < nc; c++) if (ok[c][b]) f[c][b] = (f[c][b] - m) / sdv; }
  const lmin = Math.max(3, Math.round(.9 / tsz)), lmax = Math.min(Math.round(9 / tsz), Math.floor(nc * .55)), cs = []; let bestC = -9;
  for (let lag = lmin; lag <= lmax; lag++) { let s = 0, n = 0, cols = 0; for (let c = 0; c + lag < nc; c++) { let u = 0; for (let b = 0; b < NBd; b++) if (ok[c][b] && ok[c + lag][b]) { s += f[c][b] * f[c + lag][b]; n++; u++; } if (u >= 3) cols++; } const r = (cols >= Math.max(12, Math.round(2 / tsz)) && n > 60) ? s / n : -9; cs.push(r); if (r > bestC) bestC = r; }
  let lagBest = -1; for (let k = 1; k < cs.length - 1; k++) if (cs[k] >= .84 * bestC && cs[k] >= cs[k - 1] && cs[k] >= cs[k + 1] && cs[k] > .4) { lagBest = k; break; }
  if (bestC > .4 && lagBest >= 0) return { periodic: true, p: (lagBest + lmin) * tsz, corr: bestC };
  return { periodic: false, p: 0, corr: bestC };
}
function moduleOf(Pl, per, ucap) { // окно модуля [uA, uA+pm] с лучшим покрытием
  const cv = Pl.cv, tsz = Pl.tsz; let iv = 0; for (let i = Pl.Wt - 1; i >= 0; i--) if (cv[i] >= .2) { iv = i + 1; break; }
  let i0 = 0; for (let i = 0; i < iv; i++) if (cv[i] >= .2) { i0 = i; break; } Pl.firstU = i0 * tsz;
  if (ucap) iv = Math.min(iv, Math.max(Math.round(2.5 / tsz), Math.floor(Math.max(ucap, Pl.firstU + 6.5) / tsz))); const uvis = iv * tsz; Pl.uvis = Math.max(.5, uvis - .3);
  let pm = per.periodic ? per.p : Math.min(5, Math.max(1.2, .45 * uvis)); pm = Math.min(pm, Math.max(.8, (ucap ? uvis - Pl.firstU : uvis) * .8)); if (ucap && Pl.kind !== 'wall') pm = Math.min(pm, SHARP.pmMax); const wn = Math.round(pm / tsz); let bestA = 0, bestS = -1e9;
  for (let a = Math.round((ucap ? Math.max(1.2, Pl.firstU) : 1.2) / tsz); a + wn <= iv - Math.round(.3 / tsz); a += 2) { let s = 0; for (let i = a; i < a + wn; i += 2) s += cv[i]; s = s / (wn / 2) - (ucap ? SHARP.nearPen : .012) * (a * tsz - (ucap ? Pl.firstU : 0)); if (s > bestS) { bestS = s; bestA = a; } }
  if (bestS === -1e9) bestA = Math.max(0, Math.round((uvis - pm) / 2 / tsz)); Pl.uA = bestA * tsz; Pl.pm = pm; Pl.periodic = per.periodic; Pl.corr = per.corr; Pl.modCov = bestS;
}

/* ---------- построение мира ---------- */
function build(lv, o) {
  const T0 = performance.now(); const A = analyze(lv, o); if (!A) return null;
  const PL = photoLevels(lv.crop, lv.lights), planes = [], info = A.info, th = A.theta;
  const xl = A.walls.L ? A.walls.L.x : null, xr = A.walls.R ? A.walls.R.x : null;
  // пол
  const fv0 = xl != null ? xl - .6 : (xr != null ? Math.min(-8, xr - 16) : -8), fv1 = xr != null ? xr + .6 : (xl != null ? Math.max(8, xl + 16) : 8), Uf = 36;
  const mk = (kind, fix, v0, v1, U, name) => { const Pc = rectify(A, PL, kind, fix, { U, v0, v1 }); Pc.name = name; if (Pc.frac < .02 || Pc.nval < 200) return null; const per = findPeriod(Pc);
    // плотность текселей: фото вдоль z разрешает z^2/(FOC*h) на пиксель -> дальше SHARP.fpMax прямая текстура фото только мылит; берём модуль из ближней (плотной) части и тайлим
    const hh = kind === 'wall' ? Math.max(.8, Math.abs(fix)) : Math.max(.5, Math.abs(fix - HCAM)), ucap = SHARP.on ? Math.max(4.5, Math.sqrt(SHARP.fpMax * FOC * hh)) : 0;
    moduleOf(Pc, per, ucap);
    if (!SHARP.on) { finishTex(Pc); return Pc; }
    const us = Math.max(0, Math.floor((Pc.firstU - .3) * 10) / 10), Uf2 = Math.min(U, Pc.uvis + 1.2) - us, area = Uf2 * (v1 - v0), tszF = Math.max(SHARP.tmin, Math.sqrt(area / (kind === 'wall' ? SHARP.maxW : kind === 'ceil' ? SHARP.maxC : SHARP.maxT)), Math.max(Uf2, v1 - v0) / SHARP.dim);
    const Pl = rectify(A, PL, kind, fix, { U: Uf2, v0, v1, tsz: tszF, u0: us }); Pl.name = name; Pl.uvis = Math.min(Pc.uvis, us + Pl.U - .9); Pl.uA = Pc.uA; Pl.pm = Math.min(Pc.pm, Pl.uvis * .8); Pl.periodic = Pc.periodic; Pl.corr = Pc.corr; Pl.modCov = Pc.modCov; Pl.nval = Math.max(Pl.nval, Pc.nval);
    finishTex(Pl); if (SHARP.us > 0) sharpenTex(Pl, SHARP.us, SHARP.rad); if (SHARP.det > 0 && kind === 'floor') buildDetail(Pl, Pc.firstU); return Pl; };
  const fl = mk('floor', 0, fv0, fv1, Uf, 'floor'); if (fl) planes.push(fl);
  if (A.ceilH != null) { const c = mk('ceil', A.ceilH, fv0, fv1, Uf, 'ceil'); if (c) planes.push(c); }
  const wallTop = (w) => A.ceilH != null ? A.ceilH : Math.max(3.2, Math.min(12, w.top + .4));
  for (const s of ['L', 'R']) { const w = A.walls[s]; if (!w) continue; const Hh = wallTop(w), Pl = mk('wall', w.x, 0, Hh, Uf, 'wall' + s); if (Pl) { Pl.side = s; Pl.top = Hh; planes.push(Pl); } else { delete A.walls[s]; } }
  info.planes = planes.map((p) => ({ n: p.name, area: +(p.U * (p.v1 - p.v0) * p.frac).toFixed(1), frac: +p.frac.toFixed(2), uvis: +p.uvis.toFixed(1), per: p.periodic ? +p.pm.toFixed(2) : 0, corr: +(p.corr || 0).toFixed(2), det: p.det ? 1 : 0, dac: +((p.detAc || 0)).toFixed(2), tex: p.Wt + 'x' + p.Ht }));
  info.degPlanes = planes.filter((p) => !(p.U > 1 && p.v1 - p.v0 > .5 && isFinite(p.pm) && p.pm > 0.3 && p.nval > 200)).length;
  // остаток -> буферы
  const gw = A.gw, gh = A.gh, gx = gw - 1, gy = gh - 1, N = A.N, Pz = A.Pz, vpos = new Float32Array(N * 5), vok = new Uint8Array(N), idx = [], q = A.qm;
  for (let j = 0; j < gh; j++) for (let i = 0; i < gw; i++) { const k = j * gw + i; vpos[k * 5] = A.XA[k]; vpos[k * 5 + 1] = A.Y[k]; vpos[k * 5 + 2] = A.ZA[k]; vpos[k * 5 + 3] = (i + .5) / gw; vpos[k * 5 + 4] = (j + .5) / gh; }
  let deg = 0, nt = 0; const obsRes = [];
  for (let j = 0; j < gy; j++) for (let i = 0; i < gx; i++) { if (!q[j * gx + i]) continue; const a = j * gw + i, b = a + 1, c = a + gw, e = c + 1, zc = (A.ZA[a] + A.ZA[b] + A.ZA[c] + A.ZA[e]) / 4; if (zc >= Pz || zc < -.2) continue;
    for (const tri of [[a, c, b], [b, c, e]]) { const p0 = tri[0], p1 = tri[1], p2 = tri[2], ux = vpos[p1 * 5] - vpos[p0 * 5], uy = vpos[p1 * 5 + 1] - vpos[p0 * 5 + 1], uz = vpos[p1 * 5 + 2] - vpos[p0 * 5 + 2], wx = vpos[p2 * 5] - vpos[p0 * 5], wy = vpos[p2 * 5 + 1] - vpos[p0 * 5 + 1], wz = vpos[p2 * 5 + 2] - vpos[p0 * 5 + 2], ar = Math.hypot(uy * wz - uz * wy, uz * wx - ux * wz, ux * wy - uy * wx) / 2;
      if (!(ar > 1e-7) || !isFinite(ar)) { deg++; continue; } idx.push(p0, p1, p2); nt++; }
    const yy = A.Y[a]; if (yy > .25 && yy < 2.0) obsRes.push(A.XA[a], A.ZA[a]); }
  info.resTris = nt; info.degTris = deg;
  const ia = new Uint32Array(idx);
  // фон «на бесконечности»: размытое фото
  const W = { A, info, planes, pos: vpos, idx: ia, Pz, theta: th, delta: A.delta, lv, PL, walls: A.walls, ceilH: A.ceilH, obs: Float32Array.from(obsRes), id: lv.id, tone: lv.tone, fogD: clamp(1.5 * pct(A.ZC, .9) * (SHARP.on ? SHARP.fogK : 1), 14, 60) };
  // базовая поза камеры (выровненные координаты)
  W.cam0 = poseFrom(-th, -A.delta, 0); W.cam0.pos = [0, HCAM, 0];
  // цвет тумана: среднее по полосе горизонта плейта
  { const p = lv.plate, yh = clamp(Math.round(A.yh / FH * p.h), 4, p.h - 5); let r = 0, g = 0, b = 0, n = 0; const px = [];
    for (let y = yh - 4; y <= yh + 4; y++) for (let x = 0; x < p.w; x++) { const k = (y * p.w + x) * 4; r += p.data[k]; g += p.data[k + 1]; b += p.data[k + 2]; n++; px.push([.2126 * p.data[k] + .7152 * p.data[k + 1] + .0722 * p.data[k + 2], k]); }
    let fr = r / n, fg = g / n, fb = b / n;
    if (SHARP.on && SHARP.fogP > 0) { px.sort((u, v) => u[0] - v[0]); const m = Math.max(1, Math.floor(px.length * SHARP.fogP)); let r2 = 0, g2 = 0, b2 = 0; for (let i = 0; i < m; i++) { const k = px[i][1]; r2 += p.data[k]; g2 += p.data[k + 1]; b2 += p.data[k + 2]; } fr = Math.min(fr, r2 / m); fg = Math.min(fg, g2 / m); fb = Math.min(fb, b2 / m); }
    W.fog = [fr / 255 * .95, fg / 255 * .95, fb / 255 * .95]; }
  planPath(W);
  W.ms = Math.round(performance.now() - T0); info.buildMs = W.ms; info.analyzeMs = A.info.ms; return W;
}
function poseFrom(yaw, pitch, roll) {
  const sy = Math.sin(yaw), cy = Math.cos(yaw), sp = Math.sin(pitch), cp = Math.cos(pitch);
  const Fv = [sy * cp, sp, cy * cp], Rv = [cy, 0, -sy], Uv = [-sy * sp, cp, -cy * sp];
  if (roll) { const c = Math.cos(roll), s = Math.sin(roll); return { F: Fv, R: [Rv[0] * c + Uv[0] * s, Rv[1] * c + Uv[1] * s, Rv[2] * c + Uv[2] * s], U: [Uv[0] * c - Rv[0] * s, Uv[1] * c - Rv[1] * s, Uv[2] * c - Rv[2] * s], yaw, pitch, roll }; }
  return { F: Fv, R: Rv, U: Uv, yaw, pitch, roll: 0 };
}

/* ---------- маршрут по свободной зоне ---------- */
function planPath(W) {
  const A = W.A, xl = (W.walls.L ? W.walls.L.x + .62 : -7), xr = (W.walls.R ? W.walls.R.x - .62 : 7), cs = .1, dz = .25, ZW = 70, nz = Math.round(ZW / dz) + 1;
  let lo = xl, hi = xr; if (hi - lo < .3) { const m = (lo + hi) / 2; lo = m - .15; hi = m + .15; }
  const nx = Math.round((hi - lo) / cs) + 1, occ = new Uint8Array(nx * nz), Pz = W.Pz, obs = W.obs, nk = Math.ceil(ZW / Pz) + 1;
  for (let k = 0; k < nk; k++) for (let m = 0; m < obs.length; m += 2) { const ix = Math.round((obs[m] - lo) / cs), iz = Math.round((obs[m + 1] + k * Pz) / dz); if (ix >= 0 && ix < nx && iz >= 0 && iz < nz) occ[iz * nx + ix] = 1; }
  // клиренс: расстояние до ближайшей занятой клетки по x, z в метрах (грубо — чамфер по клеткам, ось z шире)
  const dt = distTransform(occ, nx, nz), clr = (ix, iz) => { const v = dt[iz * nx + ix]; return v * Math.min(cs, dz); };
  // DP: x в клетках; шаг по z — 1 клетка dz; |dx| ≤ 1 клетка за шаг
  let ix0 = clamp(Math.round((0 - lo) / cs), 0, nx - 1); const INF = 1e12, cost = new Float32Array(nx * nz).fill(INF), from = new Int16Array(nx * nz); const xc = (lo + hi) / 2;
  const pen = (ix, iz, z) => { const c = clr(ix, iz); const need = z < 1.5 ? .2 : .52; if (c < need) return 600 + (need - c) * 2000; if (c < 1.3) return (1.3 - c) * (1.3 - c) * 14; return 0; };
  cost[0 * nx + ix0] = 0;
  for (let iz = 1; iz < nz; iz++) { for (let ix = 0; ix < nx; ix++) { let b = INF, bf = 0; for (let dx = -1; dx <= 1; dx++) { const p = ix + dx; if (p < 0 || p >= nx) continue; const cc = cost[(iz - 1) * nx + p] + .7 * Math.abs(dx); if (cc < b) { b = cc; bf = dx; } }
      if (b < INF) { cost[iz * nx + ix] = b + pen(ix, iz, iz * dz) + .012 * Math.abs(lo + ix * cs - xc) + .004 * Math.abs(ix - ix0) * cs; from[iz * nx + ix] = bf; } } }
  let be = 0, bc = INF; for (let ix = 0; ix < nx; ix++) if (cost[(nz - 1) * nx + ix] < bc) { bc = cost[(nz - 1) * nx + ix]; be = ix; }
  const xs = new Float32Array(nz); let cur = be; for (let iz = nz - 1; iz >= 0; iz--) { xs[iz] = lo + cur * cs; cur -= from[iz * nx + cur]; }
  // сглаживание (±6 клеток по z), но старт строго в x=0
  const sx = new Float32Array(nz); for (let iz = 0; iz < nz; iz++) { let s = 0, n = 0; for (let k = -6; k <= 6; k++) { const j = clamp(iz + k, 0, nz - 1); s += xs[j]; n++; } sx[iz] = s / n; } for (let iz = 0; iz < nz; iz++) { const a = clamp(1 - iz * dz / 3, 0, 1); sx[iz] = sx[iz] * (1 - a) + 0 * a; if (iz * dz < 3) sx[iz] = sx[iz]; }
  W.path = { xs: sx, dz, nz, lo, hi, cost: bc, clr: (x, z) => { const ix = clamp(Math.round((x - lo) / cs), 0, nx - 1), iz = clamp(Math.round(z / dz), 0, nz - 1); return clr(ix, iz); } };
  W.info.pathCost = Math.round(bc);
}
const pathX = (W, z) => { const P = W.path, f = clamp(z / P.dz, 0, P.nz - 1.001), i = f | 0; return P.xs[i] * (1 - (f - i)) + P.xs[i + 1] * (f - i); };

/* ---------- WebGL ---------- */
const VS = `#version 300 es
in vec3 aP; in vec2 aUV; uniform vec3 uCam,uR,uU,uF; uniform vec2 uT; out vec2 vUV; out vec3 vW;
void main(){ vec3 d=aP-uCam; vec3 p=vec3(dot(d,uR),dot(d,uU),dot(d,uF)); float n=.08,f=400.;
 gl_Position=vec4(p.x/uT.x,p.y/uT.y,(p.z*(f+n)-2.*f*n)/(f-n),p.z); vUV=aUV; vW=aP; }`;
const TSC = `
uniform vec4 uC; uniform vec4 uL;
float sc(float x){ float p=uC.x,k=uC.y; float a=1./(1.+exp(-k*(x-p))), lo=1./(1.+exp(k*p)), hi=1./(1.+exp(-k*(1.-p))); return (a-lo)/(hi-lo); }`;
const TONE = TSC + `
uniform vec3 uFogC; uniform float uFog; uniform vec3 uCam;
vec3 finish(vec3 c, vec3 w, vec2 sp){ c*=uL.x*uC.w; float l=dot(c,vec3(.2126,.7152,.0722)); vec3 s=c*min(3.,sc(l)/max(l,.002)); c=mix(c,s,uC.z);
 float dist=length(w-uCam); float fg=1.-exp(-pow(dist/uFog,1.7)); c=mix(c,uFogC,clamp(fg,0.,1.)); vec2 q=sp-.5; c*=1.-uL.z*dot(q,q)*1.6; return c*uL.w; }`;
const FS_RES = `#version 300 es
precision highp float; in vec2 vUV; in vec3 vW; uniform sampler2D uTex; uniform sampler2D uGlow; uniform float uBr; out vec4 o;
${TONE}
void main(){ vec3 c=texture(uTex,vUV).rgb; vec3 g=texture(uGlow,vUV).rgb; c+=g*uL.y; c*=uBr; o=vec4(finish(c,vW,vUV),1.); }`;
const FS_PL = `#version 300 es
precision highp float; in vec2 vUV; in vec3 vW; uniform sampler2D uPT; uniform vec4 uA; uniform vec4 uB; uniform vec3 uK; uniform int uMode; uniform sampler2D uDT; uniform vec4 uD; out vec4 o;
${TONE}
float hsh(float n){ return fract(sin(n*91.345+uK.y*17.13)*43758.5453); }
float pp(float x,float L){ float m=mod(x,2.*L); return m<L?m:2.*L-m; }
vec4 tf(float u,float v,vec2 gu,vec2 gv){ return textureGrad(uPT,vec2((u-uB.w)/uB.z,(v-uB.x)/(uB.y-uB.x)),gu,gv); }
void main(){ float u=vW.z, v=(uMode==0)?vW.x:vW.y; float ct=uK.z; // uK.z = cos(0) ; координаты уже выровнены
 vec2 gu=vec2(dFdx(u)/uB.z,dFdy(u)/uB.z); vec2 gvv=vec2(dFdx(v)/(uB.y-uB.x),dFdy(v)/(uB.y-uB.x));
 float vm=uB.x+pp(v-uB.x,uB.y-uB.x); vec2 dsx=vec2(dFdx(u)/uB.z,dFdx(v)/(uB.y-uB.x)), dsy=vec2(dFdy(u)/uB.z,dFdy(v)/(uB.y-uB.x));
 float uvis=uA.y; float band=.8; float w=smoothstep(uvis-band,uvis+band,u); if(uB.w>0.) w=max(w,1.-smoothstep(uB.w+.15,uB.w+.15+band,u));
 float uc=clamp(u,uB.w+.001,uvis+band-.002); vec4 d1=textureGrad(uPT,vec2((uc-uB.w)/uB.z,(vm-uB.x)/(uB.y-uB.x)),dsx,dsy);
 vec4 col=d1; float br=1.;
 if(w>0.){ float n=floor((u-uA.z)/uA.w); float ph=u-uA.z-n*uA.w; if(uK.x<.5 && mod(n,2.)!=0.) ph=uA.w-ph; float um=uA.z+ph;
  vec4 d2=textureGrad(uPT,vec2((um-uB.w)/uB.z,(vm-uB.x)/(uB.y-uB.x)),dsx,dsy); col=mix(d1,d2,w); br=1.+.07*(hsh(n)-.5)*2.*w; }
 if(uD.y>0.){ float wd=max(smoothstep(uD.z,uD.z+2.2,u),w); if(wd>0.){ float ud=pp(u-uD.x,uD.y)/uD.y; vec2 gx=vec2(dFdx(u)/uD.y,dFdx(v)/(uB.y-uB.x)), gy=vec2(dFdy(u)/uD.y,dFdy(v)/(uB.y-uB.x)); float dt=textureGrad(uDT,vec2(ud,(vm-uB.x)/(uB.y-uB.x)),gx,gy).r; col.rgb*=clamp(1.+(dt-.5)*1.2*wd*uD.w,.55,1.6); } }
 vec3 c=col.rgb*br; c+=col.rgb*col.a*uL.y*1.6; o=vec4(finish(c,vW,gl_FragCoord.xy/vec2(${FW}.,${FH}.)),1.); }`;
const VS_SKY = `#version 300 es
out vec2 vN; void main(){ vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2); vN=p*2.-1.; gl_Position=vec4(vN,1.,1.); }`;
const FS_SKY = `#version 300 es
precision highp float; in vec2 vN; uniform vec3 uR,uU,uF,uR0,uU0,uF0; uniform vec2 uT; uniform sampler2D uTex; uniform vec2 uPF; out vec4 o;
${TSC}
void main(){ vec3 r=uF+vN.x*uT.x*uR+vN.y*uT.y*uU; float zc=dot(r,uF0), xc=dot(r,uR0), yc=dot(r,uU0); vec2 uv;
 if(zc>.08){ uv=vec2((${CX.toFixed(1)}+uPF.x*xc/zc)/${FW}.,(${CY.toFixed(1)}-uPF.x*yc/zc)/${FH}.); } else { uv=vec2(xc>0.?1.:0.,yc>0.?0.:1.); }
 vec3 c=texture(uTex,clamp(uv,0.,1.)).rgb*.85; c*=uL.x*uC.w; float l=dot(c,vec3(.2126,.7152,.0722)); vec3 s=c*min(3.,sc(l)/max(l,.002)); c=mix(c,s,uC.z); vec2 q=vN*.5; c*=1.-uL.z*dot(q,q)*1.6; o=vec4(c*uL.w,1.); }`;
let G = null;
function mkShader(gl, t, s) { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw new Error('shader: ' + gl.getShaderInfoLog(x)); return x; }
function mkProg(gl, vs, fs, names) { const p = gl.createProgram(); gl.attachShader(p, mkShader(gl, gl.VERTEX_SHADER, vs)); gl.attachShader(p, mkShader(gl, gl.FRAGMENT_SHADER, fs)); gl.bindAttribLocation(p, 0, 'aP'); gl.bindAttribLocation(p, 1, 'aUV'); gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error('link: ' + gl.getProgramInfoLog(p)); const U = {}; names.forEach((n) => { U[n] = gl.getUniformLocation(p, n); }); return { p, U }; }
function buildGL() {
  const cv = document.createElement('canvas'); cv.width = FW; cv.height = FH; const gl = cv.getContext('webgl2', { antialias: true, alpha: false, preserveDrawingBuffer: true }); if (!gl) return null;
  const com = ['uCam', 'uR', 'uU', 'uF', 'uT', 'uC', 'uL', 'uFogC', 'uFog'];
  const res = mkProg(gl, VS, FS_RES, com.concat(['uTex', 'uGlow', 'uBr'])), pl = mkProg(gl, VS, FS_PL, com.concat(['uPT', 'uA', 'uB', 'uK', 'uMode', 'uDT', 'uD'])), sky = mkProg(gl, VS_SKY, FS_SKY, ['uR', 'uU', 'uF', 'uR0', 'uU0', 'uF0', 'uT', 'uTex', 'uPF', 'uC', 'uL']);
  return { cv, gl, res, pl, sky, key: null, emptyVao: gl.createVertexArray() };
}
function texFrom(gl, w, h, data, src, wrap, mip) { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, 0); if (src) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src); else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
  if (mip) { gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); const ext = gl.getExtension('EXT_texture_filter_anisotropic'); if (ext) gl.texParameterf(gl.TEXTURE_2D, ext.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, gl.getParameter(ext.MAX_TEXTURE_MAX_ANISOTROPY_EXT))); } else gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrap); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, wrap); return t; }
function upload(W) {
  const gl = G.gl; if (G.key === W.id) return; G.key = W.id;
  for (const k of ['tPhoto', 'tGlow', 'tPlate', 'tNo']) if (G[k]) gl.deleteTexture(G[k]); (G.ptex || []).forEach((t) => gl.deleteTexture(t)); (G.dtex || []).forEach((t) => t && gl.deleteTexture(t));
  if (!G.vao) { G.vao = gl.createVertexArray(); G.vb = gl.createBuffer(); G.ib = gl.createBuffer(); G.qvao = gl.createVertexArray(); G.qb = gl.createBuffer(); }
  gl.bindVertexArray(G.vao); gl.bindBuffer(gl.ARRAY_BUFFER, G.vb); gl.bufferData(gl.ARRAY_BUFFER, W.pos, gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 20, 0); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 20, 12);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, G.ib); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, W.idx, gl.STATIC_DRAW); G.nIdx = W.idx.length;
  const lv = W.lv; G.tPhoto = texFrom(gl, 0, 0, null, lv.crop, gl.CLAMP_TO_EDGE, false); G.tGlow = texFrom(gl, lv.lights.w, lv.lights.h, lv.lights.data, null, gl.CLAMP_TO_EDGE, false); G.tPlate = texFrom(gl, lv.plate.w, lv.plate.h, lv.plate.data, null, gl.CLAMP_TO_EDGE, false); G.tNo = texFrom(gl, 1, 1, new Uint8Array([0, 0, 0, 255]), null, gl.CLAMP_TO_EDGE, false);
  G.ptex = W.planes.map((p) => texFrom(gl, p.Wt, p.Ht, p.data, null, gl.CLAMP_TO_EDGE, true)); G.dtex = W.planes.map((p) => p.det ? texFrom(gl, p.det.W, p.det.H, p.det.data, null, gl.CLAMP_TO_EDGE, true) : null);
  gl.bindVertexArray(G.qvao); gl.bindBuffer(gl.ARRAY_BUFFER, G.qb); gl.bufferData(gl.ARRAY_BUFFER, 4 * 5 * 4, gl.DYNAMIC_DRAW); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 20, 0); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 20, 12);
}
function setCam(gl, U, S) { gl.uniform3f(U.uCam, S.pos[0], S.pos[1], S.pos[2]); gl.uniform3fv(U.uR, S.R); gl.uniform3fv(U.uU, S.U); gl.uniform3fv(U.uF, S.F); gl.uniform2f(U.uT, TXP, TY); }
function setTone(gl, U, W, st) { gl.uniform4f(U.uC, W.tone.p, W.tone.k, W.tone.mix, W.tone.lift); gl.uniform4f(U.uL, st.expo, st.glow, .55, 1); if (U.uFogC) { gl.uniform3fv(U.uFogC, W.fog); gl.uniform1f(U.uFog, W.fogD); } }

/* ---------- камера: игрок ---------- */
function walkState(P) { // z(t): интеграл скорости; шаги на сетке бита
  if (P._walk) return P._walk; const N = Math.round(P.L * FPS) + 1, z = new Float32Array(N), tw = P.pw.tw, bt = 60 / (P.bpm || 120); let acc = 0; z[0] = 0;
  const hk = (t) => (P.hookT > .5 && P.hookT < P.L - .8) ? sstep(P.hookT - .3, P.hookT + 1.2, t) * (1 - sstep(P.hookT + 4.5, P.hookT + 6.5, t)) : 0;
  const v0 = 1.45 + .12 * (P.pw.R ? P.pw.R() : 0);
  for (let i = 1; i < N; i++) { const t = i / FPS, v = v0 * sm(clamp((t - tw) / 1.6, 0, 1)) * (1 + .22 * hk(t)); acc += v / FPS; z[i] = acc; }
  return P._walk = { z, v0 };
}
function poseAt(P, t) {
  const W = P.pw.W, Wk = walkState(P), tw = P.pw.tw, i = clamp(t * FPS, 0, Wk.z.length - 1.001), i0 = i | 0, zz = Wk.z[i0] * (1 - (i - i0)) + Wk.z[i0 + 1] * (i - i0), x = pathX(W, zz);
  const ramp = sm(clamp((t - tw) / 1.8, 0, 1)), r = sm(clamp((t - tw) / 2.4, 0, 1)), ph = P.pw.ph;
  const hd = Math.atan2(pathX(W, zz + 1.4) - pathX(W, Math.max(0, zz - 1.4)), 2.8), sh = Math.atan2(pathX(W, zz + 4) - pathX(W, zz), 4);
  const gy = (.05 * Math.sin(.7 * t + ph[0]) + .03 * Math.sin(1.9 * t + ph[1])) * ramp, gp = (.028 * Math.sin(.55 * t + ph[2]) + .014 * Math.sin(1.7 * t + ph[3])) * ramp;
  const sf = P.pw.stepHz, stepA = Math.cos(2 * Math.PI * sf * t + ph[4]) * ramp, bob = .011 * stepA, side = .008 * Math.sin(Math.PI * sf * t + ph[4]) * ramp;
  const yaw0 = W.cam0.yaw, pit0 = W.cam0.pitch, yaw = yaw0 * (1 - r) + (.8 * hd + .2 * sh) * r + gy, pitch = pit0 * (1 - r) + 0 * r + gp, roll = .0035 * Math.sin(Math.PI * sf * t + ph[4] + 1) * ramp;
  const pz = poseFrom(yaw, pitch, roll), pos = [x + side * Math.cos(yaw), HCAM + bob, zz - side * Math.sin(yaw)];
  return { pos, R: pz.R, U: pz.U, F: pz.F, yaw, pitch, roll, z: zz };
}

/* ---------- план ---------- */
function plan(o) {
  const lv = o.live; if (!lv || !lv.raw) throw new Error('нужна сырая глубина');
  const P = NC.live.plan(Object.assign({}, o, { mode: 'live' })); const hyb = o.pmode !== 'world' && o.hybrid !== false && o.mode !== 'pw-world';
  const key = 'pw:' + lv.id; let W = lv._pw; if (!W) W = lv._pw = build(lv, o); if (!W) throw new Error('мир не построен');
  const R = rng(hash(P.baseSeed + '@pw')), T0 = hyb ? Math.min(2.6, P.L * .25) : 0, T = hyb ? Math.min(1.0, P.L * .1) : 0;
  P.mode = 'pw'; P.noFade0 = true; P.pw = { W, hyb, T0, T, tw: hyb ? T0 : .5, ph: [R() * 6.28, R() * 6.28, R() * 6.28, R() * 6.28, R() * 6.28], stepHz: P.stepHz, R, dm: null };
  P.sig = 'pw|' + lv.id; P.info.mode = 'pw'; P.info.world = hyb ? 'Фото → проход' : 'Мир по фото'; P.info.style = 'pw'; P.info.pw = { calib: W.info.calib, planes: W.info.planes.map((p) => p.n), pz: W.Pz, ms: W.ms, tris: W.info.resTris };
  P.p2w = null; return P;
}
function depthMap(P) { // для кроссфейда: 0 дальнее .. 1 ближнее
  const Pw = P.pw; if (Pw.dm) return Pw.dm; const lv = P.live, gw = lv.gw, gh = lv.gh, o = new Float32Array(FW * FH);
  for (let y = 0; y < FH; y++) { const v = y / (FH - 1) * (gh - 1), y0 = Math.floor(v), y1 = Math.min(gh - 1, y0 + 1), fy = v - y0; for (let x = 0; x < FW; x++) { const u = x / (FW - 1) * (gw - 1), x0 = Math.floor(u), x1 = Math.min(gw - 1, x0 + 1), fx = u - x0; o[y * FW + x] = (lv.grid[y0 * gw + x0] * (1 - fx) + lv.grid[y0 * gw + x1] * fx) * (1 - fy) + (lv.grid[y1 * gw + x0] * (1 - fx) + lv.grid[y1 * gw + x1] * fx) * fy; } }
  return Pw.dm = o; }
function renderWorld(P, t, again) {
  const W = P.pw.W; if (!G) G = buildGL(); const fx = F.getContext('2d'); if (!G) { fx.fillStyle = '#111'; fx.fillRect(0, 0, FW, FH); return false; }
  const gl = G.gl; upload(W); const S0 = poseAt(P, t), pk = envHits(P.kick, t, .11, .4), ps = envHits(P.snare, t, .08, .3), bg = bassGate(P.b808, t), st = { expo: 1 + Math.min(.05, .03 * pk + .018 * ps + .008 * bg), glow: (.55 * pk + .4 * ps + .18 * bg) * .55 }; P._pst = { pk, ps, bg, pose: S0 };
  gl.viewport(0, 0, FW, FH); gl.clearColor(0, 0, 0, 1); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.disable(gl.CULL_FACE); gl.depthMask(true); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  // 1) фон на бесконечности
  { const s = G.sky; gl.useProgram(s.p); gl.bindVertexArray(G.emptyVao); gl.depthMask(false); gl.uniform3fv(s.U.uR, S0.R); gl.uniform3fv(s.U.uU, S0.U); gl.uniform3fv(s.U.uF, S0.F); gl.uniform3fv(s.U.uR0, W.cam0.R); gl.uniform3fv(s.U.uU0, W.cam0.U); gl.uniform3fv(s.U.uF0, W.cam0.F); gl.uniform2f(s.U.uT, TXP, TY); gl.uniform2f(s.U.uPF, FOC, 0);
    gl.uniform4f(s.U.uC, W.tone.p, W.tone.k, W.tone.mix, W.tone.lift); gl.uniform4f(s.U.uL, st.expo, 0, .5, 1); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, G.tPlate); gl.uniform1i(s.U.uTex, 0); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.depthMask(true); }
  // 2) плоскости
  { const s = G.pl; gl.useProgram(s.p); setCam(gl, s.U, S0); setTone(gl, s.U, W, st); gl.bindVertexArray(G.qvao); gl.bindBuffer(gl.ARRAY_BUFFER, G.qb);
    const zc0 = S0.pos[2] - 4, zc1 = S0.pos[2] + 170, wl = W.walls.L ? W.walls.L.x : null, wr = W.walls.R ? W.walls.R.x : null;
    W.planes.forEach((p, k) => { let v; const EXT = 60;
      if (p.kind === 'floor' || p.kind === 'ceil') { const y = p.kind === 'floor' ? 0 : p.fix; v = [-EXT, y, zc0, 0, 0, EXT, y, zc0, 0, 0, -EXT, y, zc1, 0, 0, EXT, y, zc1, 0, 0]; }
      else { const x = p.fix; v = [x, 0, zc0, 0, 0, x, p.top, zc0, 0, 0, x, 0, zc1, 0, 0, x, p.top, zc1, 0, 0]; }
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, new Float32Array(v)); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, G.ptex[k]); gl.uniform1i(s.U.uPT, 0); { const dd = p.det, dt = G.dtex[k]; if (dd && dt) { gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, dt); gl.uniform1i(s.U.uDT, 2); gl.uniform4f(s.U.uD, dd.a, dd.L, dd.r0, 1); gl.activeTexture(gl.TEXTURE0); } else gl.uniform4f(s.U.uD, 0, 0, 0, 0); } { const dd = p.det, dt = G.dtex[k]; if (dd && dt) { gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, dt); gl.uniform1i(s.U.uDT, 2); gl.uniform4f(s.U.uD, dd.a, dd.L, dd.r0, 1); gl.activeTexture(gl.TEXTURE0); } else { gl.uniform4f(s.U.uD, 0, 0, 0, 0); } }
      gl.uniform4f(s.U.uA, 0, p.uvis, p.uA, p.pm); gl.uniform4f(s.U.uB, p.v0, p.v1, p.U, p.u0 || 0); gl.uniform3f(s.U.uK, p.periodic ? 1 : 0, (hash(W.id) % 997) / 7, 1); gl.uniform1i(s.U.uMode, p.kind === 'wall' ? 1 : 0); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); }); }
  // 3) остаток (копии вдоль z)
  { const s = G.res; gl.useProgram(s.p); setCam(gl, s.U, S0); setTone(gl, s.U, W, st); gl.bindVertexArray(G.vao); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, G.tPhoto); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, G.tGlow); gl.uniform1i(s.U.uTex, 0); gl.uniform1i(s.U.uGlow, 1);
    const k0 = Math.max(0, Math.floor((S0.pos[2] - 2) / W.Pz)), k1 = Math.floor((S0.pos[2] + W.fogD * 2.2) / W.Pz);
    for (let k = k0; k <= Math.min(k1, k0 + 3); k++) { gl.uniform3f(s.U.uCam, S0.pos[0], S0.pos[1], S0.pos[2] - k * W.Pz); gl.uniform1f(s.U.uBr, k === 0 ? 1 : 1 + .08 * ((hash(W.id + k) % 100) / 50 - 1)); gl.drawElements(gl.TRIANGLES, G.nIdx, gl.UNSIGNED_INT, 0); } }
  if (!G.warm && !again) { G.warm = 1; gl.finish(); return renderWorld(P, t, 1); }
  gl.finish(); fx.drawImage(G.cv, 0, 0, FW, FH); return true;
}
let CVA = null;
function frame(P, t) {
  const Pw = P.pw, fx = F.getContext('2d'); t = clamp(t, 0, P.L);
  if (Pw.hyb && t < Pw.T0 - .02) return NC.live.frame(P, t);
  if (Pw.hyb && t < Pw.T0 + Pw.T) {
    if (!CVA) { CVA = document.createElement('canvas'); CVA.width = FW; CVA.height = FH; } NC.live.frame(P, Math.min(t, Pw.T0)); const ga = CVA.getContext('2d', { willReadFrequently: true }); ga.drawImage(F, 0, 0);
    renderWorld(P, t); const A0 = ga.getImageData(0, 0, FW, FH), F0 = fx.getImageData(0, 0, FW, FH), a = A0.data, b = F0.data, dm = depthMap(P), T = Pw.T;
    for (let i = 0, n = FW * FH; i < n; i++) { const ts = Pw.T0 + .55 * T * dm[i], q = clamp((t - ts) / (.45 * T), 0, 1), al = q * q * (3 - 2 * q), j = i * 4, ia = 1 - al; b[j] = a[j] * ia + b[j] * al; b[j + 1] = a[j + 1] * ia + b[j + 1] * al; b[j + 2] = a[j + 2] * ia + b[j + 2] * al; }
    fx.putImageData(F0, 0, 0); return F; }
  renderWorld(P, t);
  const fd = Math.max(sstep(P.L - .4, P.L, t), 0); if (fd > 0) { fx.fillStyle = 'rgba(2,2,4,' + fd + ')'; fx.fillRect(0, 0, FW, FH); }
  return F;
}
const metrics = (P, t) => ({ k: envHits(P.kick, t, .09, .3), s: envHits(P.snare, t, .09, .3), b: bassGate(P.b808, t), dark: 0, sil: 0, act: 0, hook: t >= P.hookT && t < P.hookT + 4 });
function pathHits(P, r) { r = r || .35; const W = P.pw.W; let hits = 0, mn = 99, n = 0, first = null; const nk = Math.ceil(80 / W.Pz) + 1, obs = W.obs;
  for (let t = 0; t <= P.L; t += 1 / 30) { const c = poseAt(P, t), x = c.pos[0], z = c.pos[2]; n++; let d = 99; for (let k = Math.max(0, Math.floor(z / W.Pz) - 1); k <= Math.min(nk, Math.floor(z / W.Pz) + 1); k++) for (let m = 0; m < obs.length; m += 2) { const dd = Math.hypot(obs[m] - x, obs[m + 1] + k * W.Pz - z); if (dd < d) d = dd; }
    const wl = W.walls.L ? x - W.walls.L.x : 99, wr = W.walls.R ? W.walls.R.x - x : 99; d = Math.min(d, wl, wr); if (d < r) { hits++; if (!first) first = { t: +t.toFixed(2), x: +x.toFixed(2), z: +z.toFixed(2), d: +d.toFixed(2) }; } if (d < mn) mn = d; }
  return { hits, n, minD: mn, first }; }
function dump(W) { // отладка: ректифицированные текстуры -> dataURL
  const out = {}; for (const p of W.planes) { const c = document.createElement('canvas'); c.width = p.Wt; c.height = p.Ht; const g = c.getContext('2d'), im = g.createImageData(p.Wt, p.Ht); for (let j = 0; j < p.Ht; j++) for (let i = 0; i < p.Wt; i++) { const a = (j * p.Wt + i) * 4, b = ((p.Ht - 1 - j) * p.Wt + i) * 4; im.data[b] = p.data[a]; im.data[b + 1] = p.data[a + 1]; im.data[b + 2] = p.data[a + 2]; im.data[b + 3] = 255; } g.putImageData(im, 0, 0); out[p.name] = c.toDataURL('image/png'); }
  return out; }
NC.pw = { SHARP, _d: { rectify, photoLevels, analyze }, plan, frame, metrics, build, analyze, poseAt, pathHits, dump, depthMap, renderWorld, poseFrom, FOC, TXP, ready: (lv) => !!(lv && lv.raw) };
})();
