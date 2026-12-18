/* Трек Студия — рисованная обложка по звучанию трека. Офлайн, без моделей и картинок, детерминированно (сид трека + вариант).
   Вход: TSL.lastEvents (события трека) → признаки (профиль, темп, лад, яркость, плотность, энергия хука, 808, кривая громкости) → сцена тонов → стилизация
   (тушь/штрих, гуашь, линогравюра, пиксель-арт, манга-скрин) + бумажная текстура, неровный контур, палитра 3–5 цветов. */
(function () {
  'use strict';
  const clamp = (x, a, b) => (x < a ? a : x > b ? b : x), lerp = (a, b, t) => a + (b - a) * t;
  function hash(s) { let h = 2166136261; for (const c of String(s)) { h ^= c.codePointAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
  function rng(h) { return () => { h = (h + 0x6d2b79f5) | 0; let t = Math.imul(h ^ h >>> 15, 1 | h); t ^= t + Math.imul(t ^ t >>> 7, 61 | t); return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
  const HOOK = /hook|хук|chorus|припев/i;
  /* вклад профиля: [яркость, агрессия, мечтательность] 0..1 */
  const PROF = { darkphonk: [.2, .7, .1], glitchcore: [.55, .85, .2], hyperpop: [.85, .6, .5], rage: [.4, 1, .05], plugg: [.55, .35, .6], lofi: [.4, .1, .85], drill: [.25, .85, .05], jump: [.7, .9, .1], cinematic: [.3, .3, .6], dnb: [.55, .8, .2], ambient: [.45, .05, 1], experimental: [.5, .6, .4] };

  /* ---------- признаки из звучания ---------- */
  function feat(ev) {
    ev = ev || {}; const dur = Math.max(10, ev.dur || 60), bpm = ev.bpm || 120, pr = (ev.palette && ev.palette.profile) || '';
    const pf = PROF[pr] || [.5, .5, .3], cnt = (a) => (a ? a.length : 0);
    const dens = clamp((cnt(ev.kick) + cnt(ev.snare) + .45 * cnt(ev.hat) + .6 * cnt(ev.perc)) / dur / (bpm / 60 * 3.2), 0, 1.3) / 1.3;
    const secs = (ev.sections || []).filter((s) => s.t1 > s.t0);
    const NB = 28, bins = new Array(NB).fill(0), add = (a, w, f) => { for (const e of a || []) { const i = clamp(Math.floor(e[0] / dur * NB), 0, NB - 1); bins[i] += w * (f ? f(e) : 1); } };
    add(ev.kick, .8); add(ev.snare, .6); add(ev.hat, .15); add(ev.b808, 1.0, (e) => Math.min(1.5, .4 + e[1])); add(ev.lead, .5); add(ev.arp, .2); add(ev.stab, .5);
    for (const p of ev.pad || []) bins[clamp(Math.floor(p[0] / dur * NB), 0, NB - 1)] += .8;
    const mx = Math.max(1e-6, ...bins), curve = bins.map((v, i) => { const a = bins[Math.max(0, i - 1)], b = bins[Math.min(NB - 1, i + 1)]; return clamp((v * .6 + a * .2 + b * .2) / mx, 0, 1); });
    let he = .5; const hooks = secs.filter((s) => HOOK.test(s.name));
    if (hooks.length) { const rate = (s) => { let n = 0; for (const a of [ev.kick, ev.snare, ev.b808, ev.lead]) for (const e of a || []) if (e[0] >= s.t0 && e[0] < s.t1) n++; return n / (s.t1 - s.t0); }; const hr = hooks.reduce((q, s) => q + rate(s), 0) / hooks.length, ot = secs.filter((s) => !HOOK.test(s.name)); const orr = ot.length ? ot.reduce((q, s) => q + rate(s), 0) / ot.length : hr; he = clamp(hr / Math.max(1e-6, hr + orr) * 1.0, 0, 1); }
    // лад: тоника — по басу (взвешено длиной), терция по мелодическим нотам
    const pcw = new Array(12).fill(0); for (const e of ev.b808 || []) pcw[((e[2] % 12) + 12) % 12] += e[1];
    let tn = 0; for (let i = 1; i < 12; i++) if (pcw[i] > pcw[tn]) tn = i;
    let w3 = 0, w4 = 0; for (const a of [ev.lead, ev.arp, ev.stab]) for (const e of a || []) { const d = (((e[2] - tn) % 12) + 12) % 12; if (d === 3) w3 += e[1]; else if (d === 4) w4 += e[1]; }
    for (const p of ev.pad || []) for (const m of p[2] || []) { const d = (((m - tn) % 12) + 12) % 12; if (d === 3) w3 += p[1]; else if (d === 4) w4 += p[1]; }
    const minor = w3 >= w4;
    let lm = 0, ln = 0; for (const e of ev.lead || []) { lm += e[2]; ln++; } const leadMid = ln ? lm / ln : 62;
    const hatD = clamp(cnt(ev.hat) / dur / (bpm / 60 * 4), 0, 1.5) / 1.5;
    const brightness = clamp(.5 * pf[0] + .3 * clamp((leadMid - 50) / 30, 0, 1) + .2 * hatD + (minor ? -.06 : .06), 0, 1);
    let bt = 0; for (const e of ev.b808 || []) bt += e[1]; const bass = clamp(bt / dur * 1.2, 0, 1);
    const aggr = clamp(.45 * pf[1] + .3 * dens + .15 * (ev.palette ? ev.palette.glitch || 0 : 0) + .1 * clamp((bpm - 90) / 90, 0, 1), 0, 1);
    const dream = pf[2];
    const mood = dream > .55 && aggr < .45 ? 'dream' : aggr > .62 ? 'aggr' : brightness < .42 ? 'dark' : dream > .4 ? 'dream' : 'dark';
    return { pr, bpm, dur, dens, he, minor, brightness, bass, aggr, dream, mood, curve, tn, hue: ev.palette ? ev.palette.hue || 0 : 0, glitch: ev.palette ? ev.palette.glitch || 0 : 0, grain: ev.palette && ev.palette.grain };
  }

  /* ---------- палитра 3–5 цветов ---------- */
  function hsl2rgb(h, s, l) { h = ((h % 360) + 360) % 360 / 360; s = clamp(s, 0, 1); l = clamp(l, 0, 1); const f = (n) => { const k = (n + h * 12) % 12, a = s * Math.min(l, 1 - l); return l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)); }; return [f(0) * 255, f(8) * 255, f(4) * 255]; }
  function palette(F, pal, r, dk) {
    if (pal && pal.length >= 3) { // цвета клипа (мир хоррор-клипа): ink = тёмный пол, затем стена, пол, свет, акцент
      const c = pal.map((x) => x.map((v) => clamp(v, 0, 255))), m = (a, b, t) => a.map((v, i) => lerp(v, b[i], t));
      const ink = m(c[1], [4, 4, 8], .82), mid1 = m(c[1], c[0], .45), mid2 = m(c[0], c[2], .25), hi = m(c[2], [255, 250, 235], .25), acc = c[3] || c[2];
      return { ramp: [ink, m(ink, mid1, .6), mid1, mid2, hi], paper: m(ink, mid1, .35), accent: acc, ink };
    }
    const H = F.hue + (F.minor ? 200 : 20) * .3, s0 = F.minor ? .38 : .55, warm = F.minor ? -1 : 1;
    const lo = lerp(.04, .1, F.brightness), ink = hsl2rgb(H + 210, .35, lo);
    const c1 = hsl2rgb(H + 215 + 10 * r(), s0, lerp(.16, .3, F.brightness)), c2 = hsl2rgb(H + 15 * warm, s0 + .15, lerp(.32, .55, F.brightness)), c3 = hsl2rgb(H + 35 * warm + 20 * r(), .5 + .3 * F.aggr, lerp(.55, .78, F.brightness)), hi = hsl2rgb(H + 50 * warm, .65, lerp(.82, .93, F.brightness));
    return { ramp: [ink, c1, c2, c3, hi], paper: hsl2rgb(H + 30, F.minor ? .18 : .32, lerp(.14, .86, dk ? 0 : F.brightness)), accent: hsl2rgb(H + 160, .8, .5), ink };
  }

  /* ---------- шум ---------- */
  function noiseTable(seed) { const r = rng(seed), T = new Float32Array(256 * 256); for (let i = 0; i < T.length; i++)T[i] = r(); return T; }
  function vnoise(T, x, y) { const xi = Math.floor(x), yi = Math.floor(y), fx = x - xi, fy = y - yi, u = fx * fx * (3 - 2 * fx), v = fy * fy * (3 - 2 * fy); const g = (a, b) => T[((b & 255) << 8) | (a & 255)]; return lerp(lerp(g(xi, yi), g(xi + 1, yi), u), lerp(g(xi, yi + 1), g(xi + 1, yi + 1), u), v); }

  /* ---------- сцена тонов (0 — чёрный, 1 — свет) ---------- */
  function scene(kind, F, r, w, h, loc) {
    const cv = document.createElement('canvas'); cv.width = w; cv.height = h; const g = cv.getContext('2d', { willReadFrequently: true });
    const gr = (v) => { const k = Math.round(clamp(v, 0, 1) * 255); return 'rgb(' + k + ',' + k + ',' + k + ')'; };
    const S0 = lerp(.3, .78, F.brightness) * (F.mood === 'dark' ? .88 : 1), spiky = F.minor || F.aggr > .6, R = (a, b) => a + (b - a) * r();
    const lx = (F.minor ? R(.15, .35) : R(.55, .85)) * w, ly = (F.minor ? R(.5, .66) : R(.18, .4)) * h, glowR = (.16 + .3 * F.he + .08 * F.brightness) * w;
    const poly = (pts, v) => { g.fillStyle = gr(v); g.beginPath(); pts.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.closePath(); g.fill(); };
    const jag = (x0, y0, x1, y1, n, amp) => { const o = [[x0, y0]]; for (let i = 1; i < n; i++) { const t = i / n; o.push([lerp(x0, x1, t) + (r() - .5) * amp, lerp(y0, y1, t) + (r() - .5) * amp]); } o.push([x1, y1]); return o; };
    const glow = (x, y, rad, a) => { const q = g.createRadialGradient(x, y, 0, x, y, rad); q.addColorStop(0, 'rgba(255,255,255,' + a + ')'); q.addColorStop(.4, 'rgba(255,255,255,' + a * .35 + ')'); q.addColorStop(1, 'rgba(255,255,255,0)'); g.globalCompositeOperation = 'lighter'; g.fillStyle = q; g.fillRect(0, 0, w, h); g.globalCompositeOperation = 'source-over'; };
    const sky = (top, bot) => { const q = g.createLinearGradient(0, 0, 0, h); q.addColorStop(0, gr(top)); q.addColorStop(1, gr(bot)); g.fillStyle = q; g.fillRect(0, 0, w, h); };
    const curve = F.curve, cAt = (x) => { const p = x / w * (curve.length - 1), i = Math.floor(p), f = p - i; return lerp(curve[i], curve[Math.min(curve.length - 1, i + 1)], f); };
    const ridge = (base, amp, v) => { const pts = [[0, h], [0, base]]; const n = 56; for (let i = 0; i <= n; i++) { const x = i / n * w; pts.push([x, base - cAt(x) * amp * (spiky ? (i % 2 ? 1 : .55) : 1)]); } pts.push([w, h]); poly(pts, v); };
    const nRh = 5 + Math.round(F.bpm / 22), figure = (cx, by, sz, v) => { return; // силуэт отключён
      const hh = sz * (F.minor ? 1.1 : 1); g.fillStyle = gr(v); g.beginPath(); g.arc(cx, by - hh * .86, hh * .075, 0, 7); g.fill();
      poly([[cx - hh * .09, by - hh * .78], [cx + hh * .09, by - hh * .78], [cx + hh * .07, by - hh * .38], [cx - hh * .07, by - hh * .38]], v);
      g.lineWidth = hh * .045; g.strokeStyle = gr(v); g.lineCap = 'round';
      g.beginPath(); g.moveTo(cx - hh * .08, by - hh * .74); g.lineTo(cx - hh * (F.aggr > .6 ? .3 : .13), by - hh * (F.aggr > .6 ? .9 : .42)); g.moveTo(cx + hh * .08, by - hh * .74); g.lineTo(cx + hh * .14, by - hh * .4); g.moveTo(cx - hh * .03, by - hh * .38); g.lineTo(cx - hh * .06, by); g.moveTo(cx + hh * .03, by - hh * .38); g.lineTo(cx + hh * .06, by); g.stroke();
    };
    if (kind === 'figure') {
      g.fillStyle = gr(S0 * .6); g.fillRect(0, 0, w, h);
      const dx0 = w * R(.34, .4), dx1 = w - dx0, dy0 = h * R(.1, .16), dy1 = h * .7;
      poly([[0, h * .7], [w, h * .7], [w, h], [0, h]], S0 * .22);
      poly([[dx0, dy1], [dx1, dy1], [w * (.5 + (F.minor ? .5 : .4)), h], [w * (.5 - (F.minor ? .5 : .4)), h]], .5); // свет на полу
      poly([[dx0, dy0], [dx1, dy0], [dx1, dy1], [dx0, dy1]], 1); glow(w * .5, h * .4, glowR * 1.3, .5 + .3 * F.he);
      for (let i = -6; i <= 6; i++) { g.strokeStyle = gr(.12); g.lineWidth = 2; g.beginPath(); g.moveTo(w * .5 + i * w * .02, dy1); g.lineTo(w * .5 + i * w * .16, h); g.stroke(); }
      figure(w * .5, h * .7, h * (.34 + .06 * F.brightness), 0);
      const side = w * (.06 + .18 * F.bass); poly([[0, 0], [side, 0], [side * .5, h], [0, h]], 0); poly([[w, 0], [w - side, 0], [w - side * .5, h], [w, h]], 0);
      ridge(h * .97, h * .08, 0);
    } else if (kind === 'room') {
      sky(S0 * .85, S0 * .45); const ww = w * R(.22, .3), wx = lx < w * .5 ? w * R(.58, .7) : w * R(.1, .2), wy = h * R(.14, .22), wh = h * R(.3, .38);
      poly([[0, h * .68], [w, h * .68], [w, h], [0, h]], S0 * .18);
      for (let i = 0; i < 9; i++) { g.strokeStyle = gr(.07); g.lineWidth = 3; g.beginPath(); g.moveTo(w * i / 8, h * .68); g.lineTo(w * (.5 + (i / 8 - .5) * 2.2), h); g.stroke(); }
      poly([[wx, wy], [wx + ww, wy], [wx + ww, wy + wh], [wx, wy + wh]], .78 + .2 * F.brightness);
      g.fillStyle = gr(1); g.beginPath(); g.arc(wx + ww * R(.35, .65), wy + wh * R(.3, .45), ww * .14, 0, 7); g.fill();
      g.strokeStyle = gr(.04); g.lineWidth = w * .012; g.strokeRect(wx, wy, ww, wh); g.beginPath(); g.moveTo(wx + ww / 2, wy); g.lineTo(wx + ww / 2, wy + wh); g.moveTo(wx, wy + wh * .55); g.lineTo(wx + ww, wy + wh * .55); g.stroke();
      glow(wx + ww / 2, wy + wh / 2, glowR * 1.2, .45 + .3 * F.he);
      poly([[wx - ww * .35, wy + wh * 1.3], [wx + ww * 1.35, wy + wh * 1.3], [wx + ww * 1.6, h], [wx - ww * .6, h]], .32); // пятно света
      const bx = wx < w * .5 ? w * .02 : w * .46; poly([[bx, h * .62], [bx + w * .5, h * .62], [bx + w * .52, h * .84], [bx - w * .02, h * .84]], .02); // кровать
      g.fillStyle = gr(.02); g.fillRect(bx, h * .76, w * .5, h * .24);
      const lampx = lx < w * .5 ? w * .8 : w * .2; g.strokeStyle = gr(.03); g.lineWidth = 3; g.beginPath(); g.moveTo(lampx, 0); g.lineTo(lampx, h * .26); g.stroke(); poly([[lampx - w * .05, h * .34], [lampx + w * .05, h * .34], [lampx + w * .025, h * .26], [lampx - w * .025, h * .26]], .85); glow(lampx, h * .33, glowR * .5, .5 * (1 - F.minor * .3));
      if (loc === 11) { const wl = h * .78; g.fillStyle = gr(.25 + .2 * F.brightness); g.fillRect(0, wl, w, h - wl); g.strokeStyle = gr(.7); g.lineWidth = 2; for (let i = 0; i < 12; i++) { g.beginPath(); g.moveTo(r() * w, wl + r() * (h - wl)); g.lineTo(r() * w + w * .1, wl + r() * (h - wl)); g.stroke(); } }
      ridge(h * 1.0, h * .1, 0); figure(w * R(.3, .7), h * .8, h * .18, 0);
    } else if (kind === 'forest') {
      sky(S0 * .9 + .12, S0 * .75 + .1); const mx = lx, my = Math.min(ly, h * .4); g.fillStyle = gr(1); g.beginPath(); g.arc(mx, my, w * (.05 + .05 * F.brightness), 0, 7); g.fill(); glow(mx, my, glowR * 1.5, .6);
      ridge(h * .62, h * .18, S0 * .6 + .05);
      const layers = [[.64, .26, .36], [.78, .38, .17], [1.0, .6, .03]];
      layers.forEach(([by, tw, v], li) => { const n = nRh - li; for (let i = 0; i < n; i++) { const cx = (i + .2 + r() * .6) / n * w, th = h * (.28 + .22 * li + .08 * r()), bw = w * tw * (.12 + .06 * r()) * (spiky ? .8 : 1.1), base = h * by;
        for (let k = 0; k < 4; k++) poly([[cx - bw * (1 - k * .2), base - th * (k * .22)], [cx, base - th * (k * .22 + .45) - (spiky ? th * .1 : 0)], [cx + bw * (1 - k * .2), base - th * (k * .22)]], v);
        g.fillStyle = gr(v); g.fillRect(cx - bw * .06, base - th * .2, bw * .12, th * .3); }
        const q = g.createLinearGradient(0, h * (by - .1), 0, h * by); q.addColorStop(0, 'rgba(255,255,255,0)'); q.addColorStop(1, 'rgba(255,255,255,' + (.14 + .1 * (1 - F.aggr)) + ')'); g.fillStyle = q; g.fillRect(0, h * (by - .1), w, h * .1); });
      poly([[w * .42, h * .82], [w * .58, h * .82], [w * .85, h], [w * .15, h]], S0 * .8 + .1); figure(w * .5, h * .9, h * .16, 0);
      g.fillStyle = gr(0); g.fillRect(0, h * .95, w, h * .05);
    } else if (kind === 'city') {
      sky(S0 * .6, S0 * 1.25 + .12); const mx = lx, my = Math.min(ly, h * .36); g.fillStyle = gr(1); g.beginPath(); g.arc(mx, my, w * (.06 + .04 * F.he), 0, 7); g.fill(); glow(mx, my, glowR * 1.4, .55);
      const n = 12 + Math.round(F.dens * 14); let x = 0; const wins = [];
      for (let i = 0; i < n && x < w; i++) { const bw = w / n * (.7 + r() * .8), bh = h * (.18 + .42 * cAt(x + bw / 2)) + r() * h * .05, top = h * .86 - bh; poly([[x, h], [x, top], [x + bw, top + (spiky && r() < .4 ? -bh * .08 : 0)], [x + bw, h]], .05 + .04 * r());
        if (r() < .3) { g.fillStyle = gr(.05); g.fillRect(x + bw * .5, top - h * .06, 3, h * .06); }
        for (let wy = top + 14; wy < h * .84; wy += h * .035) for (let wx = x + bw * .15; wx < x + bw * .85; wx += w * .024) if (r() < .12 + .25 * F.dens) wins.push([wx, wy]);
        x += bw; }
      g.fillStyle = gr(.85); for (const [wx, wy] of wins) g.fillRect(wx, wy, w * .011, h * .014);
      g.fillStyle = gr(0); g.fillRect(0, h * .86, w, h * .14); poly([[0, h * .86], [w, h * .86], [w, h * .9], [0, h * .93]], 0); figure(w * R(.55, .8), h * .87, h * .14, 0);
    } else { // object: кассета/лампа
      sky(S0 * .75, S0 * .45); for (let i = 0; i < 24; i++) { const a = i / 24 * 6.283 + r() * .1; poly([[w / 2, h * .46], [w / 2 + Math.cos(a - .04) * w, h * .46 + Math.sin(a - .04) * w], [w / 2 + Math.cos(a + .04) * w, h * .46 + Math.sin(a + .04) * w]], .22 + .3 * F.he); }
      glow(w / 2, h * .46, glowR * 1.6, .7);
      const cw = w * .66, ch = cw * .62, cx = w / 2 - cw / 2, cy = h * .46 - ch / 2; poly([[cx, cy + ch * .06], [cx + cw, cy], [cx + cw, cy + ch], [cx, cy + ch * .94]], .06);
      g.fillStyle = gr(.8); g.fillRect(cx + cw * .1, cy + ch * .16, cw * .8, ch * .36); for (const k of [.3, .7]) { g.fillStyle = gr(.05); g.beginPath(); g.arc(cx + cw * k, cy + ch * .34, ch * .12, 0, 7); g.fill(); g.fillStyle = gr(.7); g.beginPath(); g.arc(cx + cw * k, cy + ch * .34, ch * .05, 0, 7); g.fill(); }
      poly([[cx + cw * .22, cy + ch], [cx + cw * .78, cy + ch], [cx + cw * .7, cy + ch * .72], [cx + cw * .3, cy + ch * .72]], .02);
      g.fillStyle = gr(.03); g.fillRect(0, h * .78, w, h * .22); ridge(h * 1.0, h * .13, 0);
    }
    // общий шум-«пылинки» света у агрессивных
    if (F.aggr > .55) { g.fillStyle = gr(.9); for (let i = 0; i < 40 + F.dens * 160; i++) g.fillRect(r() * w, r() * h, 2, 2 + r() * 8); }
    return g.getImageData(0, 0, w, h);
  }

  /* ---------- стилизация ---------- */
  const BAY = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
  function stylize(style, td, tw, th, W, H, P, T, r) {
    const out = new ImageData(W, H), o = out.data, td0 = td.data, sx = tw / W, sy = th / H, ramp = P.ramp, paper = P.paper;
    const tone = (x, y) => td0[((clamp(y | 0, 0, th - 1) * tw) + clamp(x | 0, 0, tw - 1)) * 4] / 255;
    const col = (t) => { const p = clamp(t, 0, .9999) * (ramp.length - 1), i = p | 0, f = p - i; return [lerp(ramp[i][0], ramp[i + 1][0], f), lerp(ramp[i][1], ramp[i + 1][1], f), lerp(ramp[i][2], ramp[i + 1][2], f)]; };
    const ang = r() * 3.14, ca = Math.cos(ang), sa = Math.sin(ang), per = 6 + r() * 3, blk = 6;
    const detail = 1 + P.dens * 1.4;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const nz = vnoise(T, x * .02, y * .02), nz2 = vnoise(T, x * .09 + 40, y * .09), wx = (nz - .5) * 9, wy = (nz2 - .5) * 9;
      let tx = (x + wx) * sx, ty = (y + wy) * sy, t = tone(tx, ty), c, i = (y * W + x) * 4;
      const e = Math.abs(tone(tx + 2, ty) - tone(tx - 2, ty)) + Math.abs(tone(tx, ty + 2) - tone(tx, ty - 2));
      if (style === 'ink') {
        const dk = 1 - t, l1 = ((x * ca + y * sa) / (per / detail) + nz * 2) % 1, l2 = ((x * sa - y * ca) / (per / detail) + nz2 * 2) % 1;
        let inkv = 0; if (dk > .25 && l1 < (dk - .2) * .9) inkv = 1; if (dk > .6 && l2 < (dk - .55) * .9) inkv = 1; if (dk > .88) inkv = 1;
        const wash = col(Math.pow(t, 1.3) * .8 + .06); c = inkv ? ramp[0] : [lerp(paper[0], wash[0], .55), lerp(paper[1], wash[1], .55), lerp(paper[2], wash[2], .55)];
        if (e > .28 && nz2 < .85) c = ramp[0];
      } else if (style === 'gouache') {
        const br = vnoise(T, (x * ca + y * sa) * .006, (x * sa - y * ca) * .09) - .5, q = Math.floor(clamp(t * 4.4 + br * .9 + (nz - .5) * .4, 0, 4.99)); c = col(q / 4);
        if (e > .4 && nz2 < .75) c = ramp[0]; const dl = vnoise(T, x * .5, y * .5); c = [c[0] * (.93 + .07 * dl), c[1] * (.93 + .07 * dl), c[2] * (.93 + .07 * dl)];
      } else if (style === 'linocut') {
        const ph = (x * ca + y * sa) / (4.2 + 5 * t) + nz * 1.6, carve = Math.abs((ph % 1) - .5) * 2, thr = 1 - t * 1.15;
        const solid = t < .09, lit = t > .62 && carve < thr * .55 + (t - .62) * .6; c = solid ? ramp[0] : (carve > thr * .85 + .1 && t < .88) ? ramp[0] : (lit ? ramp[Math.min(4, 3 + (t > .9 ? 1 : 0))] : P.paperL);
        if (e > .3) c = ramp[0];
      } else if (style === 'pixel') {
        const bx = Math.floor(x / blk) * blk + blk / 2, by = Math.floor(y / blk) * blk + blk / 2;
        const tt = tone(bx * sx, by * sy), b = BAY[(Math.floor(x / blk) & 3) + ((Math.floor(y / blk) & 3) << 2)] / 16 - .5;
        const ee = Math.abs(tone((bx + blk) * sx, by * sy) - tone((bx - blk) * sx, by * sy)) + Math.abs(tone(bx * sx, (by + blk) * sy) - tone(bx * sx, (by - blk) * sy));
        const q = clamp(Math.round(tt * 4 + b * 1.1), 0, 4); c = ramp[q]; if (ee > .4 && tt < .6) c = ramp[0];
      } else { // manga
        const ps = 8 + 2 * P.dens, u = (x * .7071 + y * .7071), v = (x * .7071 - y * .7071), cu = (Math.floor(u / ps) + .5) * ps, cv2 = (Math.floor(v / ps) + .5) * ps, d = Math.hypot(u - cu, v - cv2), rad = (1 - t) * ps * .78;
        const solid = t < .16, dot = d < rad; c = solid ? ramp[0] : dot ? ramp[0] : P.paperM; if (t > .93) c = P.paperL; if (e > .3 && nz2 < .9) c = ramp[0];
      }
      // бумага: волокна, пятна, виньетка
      const fib = vnoise(T, x * .6, y * .04) - .5, stain = vnoise(T, x * .004 + 9, y * .004) - .5, vg = 1 - .35 * Math.pow(Math.hypot(x / W - .5, y / H - .5) * 1.5, 2.2);
      const k = (1 + fib * .07 + stain * .12) * vg;
      o[i] = clamp(c[0] * k, 0, 255); o[i + 1] = clamp(c[1] * k, 0, 255); o[i + 2] = clamp(c[2] * k, 0, 255); o[i + 3] = 255;
    }
    return out;
  }

  function lettering(g, text, W, H, P, r) { // неровные «ручные» буквы
    const fs = W * .085, y = H - W * .09; g.save(); g.font = 'bold ' + fs + 'px "Impact","Arial Black",sans-serif'; g.textBaseline = 'middle'; g.textAlign = 'left';
    let t = text.toUpperCase(); while (g.measureText(t).width > W * .88 && fs > 20) { g.font = 'bold ' + Math.max(20, (parseFloat(g.font.split(' ')[1]) * .93)) + 'px "Impact","Arial Black",sans-serif'; t = t.length > 40 ? t.slice(0, 40) : t; if (g.measureText(t).width <= W * .88) break; if (t.length < 6) break; t = t.slice(0, -1); }
    let x = W * .06; const ink = 'rgb(' + P.ink.map(Math.round) + ')', hi = 'rgb(' + P.ramp[4].map(Math.round) + ')';
    for (const ch of t) { const dy = (r() - .5) * fs * .12, rot = (r() - .5) * .12; g.save(); g.translate(x, y + dy); g.rotate(rot); g.lineWidth = fs * .14; g.lineJoin = 'round'; g.strokeStyle = ink; g.strokeText(ch, 0, 0); g.fillStyle = hi; g.fillText(ch, 0, 0); g.restore(); x += g.measureText(ch).width * 1.02; }
    g.restore();
  }

  const STYLES = ['ink', 'gouache', 'linocut', 'pixel', 'manga'];
  function pickStyle(F, r, forced) {
    if (forced && STYLES.includes(forced)) return forced;
    const w = { ink: 1 + (F.mood === 'dark' ? 1 : 0), gouache: 1 + (F.mood === 'dream' ? 1.4 : 0), linocut: 1 + (F.aggr > .5 ? 1.2 : 0) + (F.minor ? .4 : 0), pixel: .8 + (F.glitch > .4 ? 1 : 0) + (F.pr === 'jump' ? .6 : 0), manga: .9 + (F.aggr > .6 ? 1 : 0) + (F.brightness > .6 ? .5 : 0) };
    let s = 0; for (const k of STYLES) s += w[k]; let q = r() * s; for (const k of STYLES) { q -= w[k]; if (q <= 0) return k; } return 'ink';
  }
  function pickKind(F, r, loc) {
    if (loc === 10) return 'forest'; if (loc === 11) return 'room'; if (loc === 12) return 'city'; if (loc === 13 || loc === 0 || loc === 1) return r() < .5 ? 'city' : 'room';
    const o = F.mood === 'dream' ? ['object', 'room', 'forest'] : F.mood === 'aggr' ? ['city', 'room', 'forest'] : ['room', 'forest', 'city'];
    return o[Math.floor(r() * o.length)];
  }

  /* ---------- публичный API ---------- */
  function drawPaint(cv, ev, o) {
    o = o || {}; const t0 = performance.now(), tall = o.tall === true, W = o.w || 1080, H = o.h || (tall ? 1920 : 1080);
    const F = feat(ev), seed = o.seed != null ? o.seed : ((ev && ev.seed) || 1), r = rng(hash('cover' + seed + ':' + (o.variant | 0)));
    const dark = F.mood === 'dark' || F.brightness < .4, pal = o.pal || (window.NC_LAST && o.useClip ? window.NC_LAST.pal : null);
    const P = palette(F, pal, r, dark); P.paperL = P.ramp[4].map((v, i) => lerp(v, P.paper[i], .25)); P.paperM = P.paper.map((v, i) => lerp(v, P.paperL[i], .45)); P.dens = F.dens;
    const style = pickStyle(F, r, o.style), loc = o.loc != null ? o.loc : (o.useClip && window.NC_LAST ? window.NC_LAST.loc : -1), kind = o.kind || pickKind(F, r, loc);
    // тональное разрешение: пиксель-арт и манга считаем на половине, остальное на 0,5
    const sc = style === 'pixel' ? .25 : .5, tw = Math.round(W * sc), th = Math.round(H * sc);
    const td = scene(kind, F, r, tw, th, loc), T = noiseTable(hash('n' + seed + o.variant));
    const img = stylize(style, td, tw, th, W, H, P, T, r);
    cv.width = W; cv.height = H; const g = cv.getContext('2d'); g.putImageData(img, 0, 0);
    if (o.text) lettering(g, String(o.text), W, H, P, r);
    let lum = 0, n = 0; for (let i = 0; i < img.data.length; i += 64) { lum += .3 * img.data[i] + .59 * img.data[i + 1] + .11 * img.data[i + 2]; n++; }
    return { style, kind, mood: F.mood, minor: F.minor, brightness: F.brightness, aggr: F.aggr, dens: F.dens, he: F.he, bass: F.bass, bpm: F.bpm, lum: lum / n / 255, ms: Math.round(performance.now() - t0), palette: P.ramp.map((c) => c.map(Math.round)), w: W, h: H };
  }

  /* ---------- ИИ-банк обложек (app/lib/covers/, FLUX.1 [schnell], Apache-2.0) ----------
     Лениво: индекс (сеть-первой 4,5 с → кэш ts-lib-v1) и одна картинка. Нет индекса/сети/кэша → прежняя рисованная обложка.
     Выбор детерминирован от сида+варианта: настроение по профилю, сцена по локации клипа, яркость; история последних 30; затем перекраска 30 % в палитру трека,
     кроп/сдвиг, статичное зерно, название по флажку. */
  const CB = { base: null, idx: null, p: null, imgs: new Map(), mem: { map: {}, hist: [] }, fail: 0 };
  const cbBase = () => (window.TS_COVER_BASE || 'https://raw.githubusercontent.com/houlashdw/track-studio/main/app/lib/covers/').replace(/\/?$/, '/');
  const lsG = (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } }, lsS = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { } };
  function bankOn(o) { return !(o && o.bank === false) && window.TS_COVER_BANK !== false && lsG('ts_cbank') !== '0'; }
  async function cbFetch(url, asBlob, tmo) {
    let c = null; try { c = await caches.open('ts-lib-v1'); } catch (e) { }
    const net = async () => { const ac = new AbortController(), to = setTimeout(() => ac.abort(), tmo || 15000); try { const r = await fetch(url, { signal: ac.signal }); clearTimeout(to); if (!r.ok) throw new Error('http ' + r.status); if (c) { try { await c.put(url, r.clone()); } catch (e) { } } return r; } catch (e) { clearTimeout(to); throw e; } };
    const cached = async () => { if (!c) return null; try { return await c.match(url); } catch (e) { return null; } };
    let r; if (asBlob) { r = await cached(); if (!r) r = await net(); } else { try { r = await net(); } catch (e) { r = await cached(); if (!r) throw e; } }
    return asBlob ? r.blob() : r.json();
  }
  function bankInit() {
    if (CB.idx) return Promise.resolve(CB.idx); if (CB.p) return CB.p;
    CB.p = cbFetch(cbBase() + 'index.json', false, 4500).then((j) => { if (!j || !j.items || !j.items.length) throw new Error('пустой индекс'); CB.idx = j; return j; }).catch((e) => { CB.p = null; CB.fail++; return null; });
    return CB.p;
  }
  async function bankImg(f) {
    if (CB.imgs.has(f)) return CB.imgs.get(f);
    const b = await cbFetch(cbBase() + f, true, 15000), bm = await createImageBitmap(b);
    CB.imgs.set(f, bm); if (CB.imgs.size > 8) { const k = CB.imgs.keys().next().value; const o = CB.imgs.get(k); CB.imgs.delete(k); try { o.close(); } catch (e) { } } return bm;
  }
  /* профиль → настроения банка (веса) */
  const BM = { darkphonk: { dark: 5, cold: 2, sodium: 1.5 }, drill: { cold: 3, dark: 3, sodium: 1 }, rage: { red: 5, dark: 2, glitchy: 1 }, glitchcore: { glitchy: 5, red: 2, dark: 1 }, hyperpop: { glitchy: 4, dreamy: 3, red: 1 }, plugg: { dreamy: 4, sodium: 2, cold: 1 }, lofi: { sodium: 3, dreamy: 3, cold: 2 }, jump: { red: 4, glitchy: 3, dark: 1 }, cinematic: { cold: 3, dark: 3, sodium: 2 }, dnb: { glitchy: 3, cold: 3, dark: 2 }, ambient: { dreamy: 4, cold: 3, dark: 1 }, experimental: { glitchy: 2, dreamy: 2, dark: 2, cold: 1, red: 1, sodium: 1 } };
  const BMF = { dark: { dark: 4, cold: 2, sodium: 1 }, aggr: { red: 4, glitchy: 2, dark: 2 }, dream: { dreamy: 4, cold: 2, sodium: 1 } };
  const SC_LOC = { 12: ['street', 'yard', 'parking'], 10: ['pylons', 'rails', 'forest'], 11: ['pier', 'room'], 1: ['bus', 'corridor'], 13: ['room', 'corridor', 'stairwell'], 0: ['room', 'corridor', 'stairwell'] };
  function bankMoods(F) { return BM[F.pr] || BMF[F.mood] || BMF.dark; }
  function wpick(w, r) { let s = 0; for (const k in w) s += w[k]; let q = r() * s; for (const k in w) { q -= w[k]; if (q <= 0) return k; } return Object.keys(w)[0]; }
  function bankHist() { const h = lsG('ts_cbhist'); try { return h ? JSON.parse(h) : CB.mem.hist; } catch (e) { return CB.mem.hist; } }
  function bankMap() { const h = lsG('ts_cbmap'); try { return h ? JSON.parse(h) : CB.mem.map; } catch (e) { return CB.mem.map; } }
  /* выбор: одна и та же пара (сид, вариант) всегда даёт ту же картинку (запоминается), новая — не из последних 30 */
  function bankPick(ev, o) {
    const idx = CB.idx; if (!idx) return null; o = o || {}; const F = feat(ev), seed = o.seed != null ? o.seed : ((ev && ev.seed) || 1), vr = o.variant | 0, key = seed + ':' + vr;
    const map = bankMap(), by = {}; for (const it of idx.items) by[it.f] = it;
    if (map[key] && by[map[key]]) return { it: by[map[key]], F, key, mood: by[map[key]].mood };
    const r = rng(hash('bank' + seed + ':' + vr)), mood = o.mood || wpick(bankMoods(F), r), hist = new Set(bankHist());
    const loc = o.loc != null ? o.loc : (o.useClip && window.NC_LAST ? window.NC_LAST.loc : -1), wantSc = SC_LOC[loc] || null;
    let sc = idx.items.filter((it) => it.mood === mood); if (sc.length < 8) sc = idx.items;
    const scored = sc.map((it) => ({ it, s: (wantSc && wantSc.includes(it.scene) ? 1.2 : 0) - Math.abs((it.bright || .3) - F.brightness * .6) * 1.4 + r() * 1.1 - (hist.has(it.f) ? 9 : 0) })).sort((a, b) => b.s - a.s);
    const it = scored[0].it; map[key] = it.f; const ks = Object.keys(map); if (ks.length > 500) delete map[ks[0]];
    const h2 = bankHist().filter((x) => x !== it.f); h2.push(it.f); while (h2.length > 30) h2.shift();
    CB.mem.map = map; CB.mem.hist = h2; lsS('ts_cbmap', JSON.stringify(map)); lsS('ts_cbhist', JSON.stringify(h2));
    return { it, F, key, mood };
  }
  /* картинка → холст: кроп/сдвиг, перекраска 30 % в палитру трека (по яркости), статичное зерно */
  function bankPaint(cv, bm, pk, o, ev) {
    const W = o.w || 1080, H = o.h || (o.tall ? 1920 : 1080), r = rng(hash('bpaint' + pk.key)), t0 = performance.now();
    const sw = bm.width, sh = bm.height, zoom = 1 + .06 * r(), ar = W / H;
    let cw = sw / zoom, ch = cw / ar; if (ch > sh / zoom) { ch = sh / zoom; cw = ch * ar; } if (cw > sw) { cw = sw; ch = cw / ar; }
    const cx = (sw - cw) * (.2 + .6 * r()), cy = (sh - ch) * (.3 + .4 * r());
    cv.width = W; cv.height = H; const g = cv.getContext('2d', { willReadFrequently: true }); g.imageSmoothingQuality = 'high'; g.drawImage(bm, cx, cy, cw, ch, 0, 0, W, H);
    const P = palette(pk.F, o.pal || (window.NC_LAST && o.useClip ? window.NC_LAST.pal : null), rng(hash('bpal' + pk.key)), pk.F.mood === 'dark'), ramp = P.ramp, k = o.mix != null ? o.mix : .3;
    const img = g.getImageData(0, 0, W, H), d = img.data, n = ramp.length - 1, lut = new Float32Array(256 * 3);
    for (let v = 0; v < 256; v++) { const p = clamp(v / 255 * 1.05, 0, .9999) * n, i = p | 0, f = p - i; for (let c = 0; c < 3; c++) lut[v * 3 + c] = lerp(ramp[i][c], ramp[i + 1][c], f); }
    const T = noiseTable(hash('bgrain' + pk.key)), gr = .028;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = (y * W + x) * 4, L = Math.round(.3 * d[i] + .59 * d[i + 1] + .11 * d[i + 2]), nz = (T[((y & 255) << 8) | (x & 255)] - .5) * 255 * gr;
      d[i] = clamp(lerp(d[i], lut[L * 3], k) + nz, 0, 255); d[i + 1] = clamp(lerp(d[i + 1], lut[L * 3 + 1], k) + nz, 0, 255); d[i + 2] = clamp(lerp(d[i + 2], lut[L * 3 + 2], k) + nz, 0, 255);
    }
    g.putImageData(img, 0, 0);
    if (o.text) lettering(g, String(o.text), W, H, Object.assign(P, { ramp }), r);
    return { style: 'ai', kind: pk.it.scene, mood: pk.F.mood, bankMood: pk.it.mood, bank: pk.it.f, minor: pk.F.minor, brightness: pk.F.brightness, aggr: pk.F.aggr, dens: pk.F.dens, he: pk.F.he, bass: pk.F.bass, bpm: pk.F.bpm, lum: pk.it.bright, ms: Math.round(performance.now() - t0), palette: ramp.map((c) => c.map(Math.round)), w: W, h: H };
  }
  /* асинхронно: индекс → выбор → картинка → холст. Возвращает метаданные или null (банка нет) */
  async function bankLoad(ev, o) {
    o = o || {}; if (!bankOn(o)) return null; const idx = await bankInit(); if (!idx) return null;
    const pk = bankPick(ev, o); if (!pk) return null; try { return { pk, bm: await bankImg(pk.it.f) }; } catch (e) { return null; }
  }
  async function bankDraw(cv, ev, o) { const l = await bankLoad(ev, o); return l ? bankPaint(cv, l.bm, l.pk, o || {}, ev) : null; }
  /* ---------- обложка из кадра клипа (v47): кадр 3D-сцены «Атмосферы» → рисованный вид ----------
     Свой стилизатор (без моделей): размытие-«заливка» → DoG-контур тушью с неровностью → постеризация в палитру трека →
     заливка по стилю (гуашь / акварель / линогравюра / манга-растр / пиксель) → бумага, статичное зерно, виньетка. Всё детерминировано от сида+варианта. */
  const FSTYLES = ['gouache', 'watercolor', 'linocut', 'manga', 'pixel'];
  const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
  function boxBlur(a, w, h, r) {
    const t = new Float32Array(a.length), o = new Float32Array(a.length), k = 1 / (2 * r + 1);
    for (let y = 0; y < h; y++) { const b = y * w; let s = 0; for (let x = -r; x <= r; x++) s += a[b + clamp(x, 0, w - 1)]; for (let x = 0; x < w; x++) { t[b + x] = s * k; s += a[b + Math.min(w - 1, x + r + 1)] - a[b + Math.max(0, x - r)]; } }
    for (let x = 0; x < w; x++) { let s = 0; for (let y = -r; y <= r; y++) s += t[clamp(y, 0, h - 1) * w + x]; for (let y = 0; y < h; y++) { o[y * w + x] = s * k; s += t[Math.min(h - 1, y + r + 1) * w + x] - t[Math.max(0, y - r) * w + x]; } }
    return o;
  }
  function frameScore(c) {   /* детальность/яркость кадра: энтропия яркости, плотность краёв, средняя яркость, доля чёрного */
    const sw = 96, sh = Math.max(8, Math.round(96 * c.height / c.width)), t = document.createElement('canvas'); t.width = sw; t.height = sh;
    const g = t.getContext('2d', { willReadFrequently: true }); g.drawImage(c, 0, 0, sw, sh); const d = g.getImageData(0, 0, sw, sh).data, L = new Float32Array(sw * sh), bins = new Float32Array(32);
    let m = 0, dk = 0; for (let i = 0; i < L.length; i++) { const l = (.3 * d[i * 4] + .59 * d[i * 4 + 1] + .11 * d[i * 4 + 2]) / 255; L[i] = l; m += l; if (l < .05) dk++; bins[Math.min(31, Math.floor(l * 32))]++; }
    m /= L.length; dk /= L.length; let ent = 0; for (const b of bins) if (b) { const p = b / L.length; ent -= p * Math.log2(p); }
    let ed = 0; for (let y = 1; y < sh - 1; y++)for (let x = 1; x < sw - 1; x++) { const i = y * sw + x; ed += Math.abs(L[i + 1] - L[i - 1]) + Math.abs(L[i + sw] - L[i - sw]); } ed /= (sw - 2) * (sh - 2);
    const ok = dk < .62 && m > .045 && ent > 1.8 && ed > .012, score = (ok ? 1 : 0) + .45 * ent / 5 + .4 * Math.min(1, ed / .12) + .15 * (1 - Math.min(1, Math.abs(m - .34) / .34));
    return { mean: m, ent, edge: ed, dark: dk, ok, score };
  }
  function drawFrame(cv, src, ev, o) {
    o = o || {}; const t0 = performance.now(), tall = o.tall === true, W = o.w || 1080, H = o.h || (tall ? 1920 : 1080);
    const F = feat(ev), seed = o.seed != null ? o.seed : ((ev && ev.seed) || 1), vr = o.variant | 0, r = rng(hash('cfr' + seed + ':' + vr));
    const dark = F.mood === 'dark' || F.brightness < .4, P = palette(F, o.pal || (window.NC_LAST && o.useClip ? window.NC_LAST.pal : null), r, dark);
    { const lum = (c) => (.3 * c[0] + .59 * c[1] + .11 * c[2]) / 255, lift = (c, mn) => { const l = lum(c); if (l >= mn) return c; const k = (mn - l) / Math.max(.05, 1 - l); return c.map((v) => lerp(v, 255, k)); };
      P.ramp = [P.ramp[0], lift(P.ramp[1], .14), lift(P.ramp[2], .3), lift(P.ramp[3], .52), lift(P.ramp[4], .78)]; }   /* кадры ночных сцен темны: поднимаем средние/светлые ступени, чёрная тушь остаётся */
    P.paperL = P.ramp[4].map((v, i) => lerp(v, P.paper[i], .25)); P.paperM = P.paper.map((v, i) => lerp(v, P.paperL[i], .45)); P.dens = F.dens;
    const sw = { gouache: 1 + (F.mood === 'dream' ? 1.2 : 0), watercolor: .7 + (F.mood === 'dream' ? 1.6 : 0) + (F.pr === 'lofi' || F.pr === 'ambient' ? .8 : 0), linocut: .9 + (F.aggr > .5 ? 1.3 : 0), manga: .8 + (F.aggr > .6 ? 1 : 0) + (F.brightness > .6 ? .5 : 0), pixel: .6 + (F.glitch > .4 ? 1 : 0) + (F.pr === 'jump' ? .8 : 0) };
    let style = o.style && FSTYLES.includes(o.style) ? o.style : null; if (!style) { let s = 0; for (const k of FSTYLES) s += sw[k]; let q = r() * s; style = 'gouache'; for (const k of FSTYLES) { q -= sw[k]; if (q <= 0) { style = k; break; } } }
    const ww = Math.round(W / 2), wh = Math.round(H / 2), T = noiseTable(hash('fn' + seed + ':' + vr)), ramp = P.ramp;
    // кроп источника под формат (центр + сдвиг по варианту для 9:16)
    const sa = src.width / src.height, ta = W / H; let cw = src.width, ch = src.height; if (sa > ta) cw = Math.round(src.height * ta); else ch = Math.round(src.width / ta);
    const cx = Math.round((src.width - cw) * (tall ? (.5 + (r() - .5) * .5) : .5)), cy = Math.round((src.height - ch) * .5);
    const wc = document.createElement('canvas'); wc.width = ww; wc.height = wh; const wg = wc.getContext('2d', { willReadFrequently: true }); wg.imageSmoothingQuality = 'high'; wg.drawImage(src, cx, cy, cw, ch, 0, 0, ww, wh);
    const id = wg.getImageData(0, 0, ww, wh), d = id.data, n = ww * wh, R = new Float32Array(n), G = new Float32Array(n), B = new Float32Array(n);
    for (let i = 0; i < n; i++) { R[i] = d[i * 4] / 255; G[i] = d[i * 4 + 1] / 255; B[i] = d[i * 4 + 2] / 255; }
    const rs = style === 'watercolor' ? 3 : style === 'pixel' ? 1 : 2, Rb = boxBlur(boxBlur(R, ww, wh, rs), ww, wh, rs), Gb = boxBlur(boxBlur(G, ww, wh, rs), ww, wh, rs), Bb = boxBlur(boxBlur(B, ww, wh, rs), ww, wh, rs);
    const L = new Float32Array(n); for (let i = 0; i < n; i++) L[i] = .3 * Rb[i] + .59 * Gb[i] + .11 * Bb[i];
    // растяжка тона по перцентилям
    const hs = new Uint32Array(256); for (let i = 0; i < n; i++) hs[Math.min(255, L[i] * 255 | 0)]++; let acc = 0, lo = 0, hi = 255; for (let i = 0; i < 256; i++) { acc += hs[i]; if (acc < n * .03) lo = i; if (acc < n * .985) hi = i; } lo /= 255; hi = Math.max(lo + .1, hi / 255);
    const TN = new Float32Array(n); for (let i = 0; i < n; i++) TN[i] = Math.pow(clamp((L[i] - lo) / (hi - lo), 0, 1), .8 + .25 * (1 - F.brightness));
    // контур: DoG (толщина от сида)
    const r1 = 1 + (r() < .5 ? 0 : 1), thick = r1 === 1 ? 1 : 1.5, e1 = boxBlur(L, ww, wh, r1), e2 = boxBlur(L, ww, wh, r1 * 3 + 1), th = (style === 'linocut' ? .02 : style === 'watercolor' ? .02 : .016) * (1.25 - .35 * thick / 1.5), wob = style === 'pixel' ? 0 : (style === 'linocut' ? 2.6 : 1.8);
    const ramp3 = (t, o3) => { const q = clamp(t, 0, 1) * 4, k = Math.min(3, q | 0), f = q - k, a = ramp[k], b = ramp[k + 1]; o3[0] = a[0] + (b[0] - a[0]) * f; o3[1] = a[1] + (b[1] - a[1]) * f; o3[2] = a[2] + (b[2] - a[2]) * f; };
    const rgb = [0, 0, 0], out = id.data, ink0 = ramp[0], ia = { gouache: .85, watercolor: .5, linocut: 1, manga: 1, pixel: .7 }[style];
    const bayer = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5], cell = 6, pe = style === 'pixel' ? new Float32Array(n) : null;
    if (style === 'pixel') { // блоки cell×cell: средний тон
      for (let by = 0; by < wh; by += cell)for (let bx = 0; bx < ww; bx += cell) { let s = 0, c = 0, ed = 0; for (let y = by; y < Math.min(wh, by + cell); y++)for (let x = bx; x < Math.min(ww, bx + cell); x++) { const i = y * ww + x; s += TN[i]; ed += Math.abs(e1[i] - e2[i]); c++; } s /= c; ed /= c; for (let y = by; y < Math.min(wh, by + cell); y++)for (let x = bx; x < Math.min(ww, bx + cell); x++) { const i = y * ww + x; pe[i] = ed > th * 1.3 ? 1 : 0; L[i] = s; } }
    }
    for (let y = 0; y < wh; y++) for (let x = 0; x < ww; x++) {
      const i = y * ww + x; let tn = style === 'pixel' ? L[i] : TN[i];
      const ox = wob ? Math.round((vnoise(T, x / 17, y / 17) - .5) * 2 * wob) : 0, oy = wob ? Math.round((vnoise(T, x / 17 + 40, y / 17 + 40) - .5) * 2 * wob) : 0, j = clamp(y + oy, 0, wh - 1) * ww + clamp(x + ox, 0, ww - 1), e = e1[j] - e2[j];
      let ink = style === 'pixel' ? pe[i] : Math.max(smooth(th, th * 2.6, -e), .55 * smooth(th * 1.3, th * 3, e));
      let cr, cg, cb; const ofr = R[i], ofg = G[i], ofb = B[i];
      if (style === 'gouache') { const q = tn * 4, k = Math.floor(q), f = q - k, t2 = (k + smooth(.38, .62, f)) / 4 + (vnoise(T, x / 5, y / 2.5) - .5) * .05; ramp3(t2, rgb); cr = rgb[0] * .78 + ofr * 255 * .22; cg = rgb[1] * .78 + ofg * 255 * .22; cb = rgb[2] * .78 + ofb * 255 * .22; }
      else if (style === 'watercolor') { const wsh = (vnoise(T, x / 40, y / 40) - .5) * .14, q = (tn + wsh) * 6, k = Math.floor(q), f = q - k, t2 = (k + smooth(.15, .85, f)) / 6; ramp3(t2, rgb); const pool = 1 - .16 * vnoise(T, x / 3, y / 3) - .08 * Math.max(0, vnoise(T, x / 9 + 7, y / 9) - .55); cr = (rgb[0] * .6 + ofr * 255 * .4) * pool; cg = (rgb[1] * .6 + ofg * 255 * .4) * pool; cb = (rgb[2] * .6 + ofb * 255 * .4) * pool; }
      else if (style === 'linocut') {
        const nz = (vnoise(T, x / 4, y / 4) - .5) * .12, t3 = tn + nz; let c;
        if (t3 < .2) c = ramp[0]; else if (t3 > .62) c = ramp[4]; else { const ln = Math.sin((x + y) * (.55 + .2 * (1 - t3)) + vnoise(T, x / 25, y / 25) * 6) > (t3 - .2) / .42 * 1.6 - .8; c = ln ? ramp[0] : ramp[3]; if (t3 > .5 && !ln) c = ramp[3]; else if (!ln) c = ramp[2]; }
        cr = c[0]; cg = c[1]; cb = c[2];
      }
      else if (style === 'manga') {
        const u = (x + y) * .7071, v = (x - y) * .7071, p = 5.5, du = (((u / p) % 1) + 1) % 1 - .5, dv = (((v / p) % 1) + 1) % 1 - .5, dist = Math.hypot(du, dv), rad = (1 - tn) * .72;
        let c; if (tn < .16) c = ramp[0]; else if (tn > .86) c = ramp[4]; else c = dist < rad ? ramp[0] : (tn > .55 ? ramp[4] : ramp[3]);
        cr = c[0]; cg = c[1]; cb = c[2];
      }
      else { // pixel: 5 уровней + Bayer 4×4 на блоках
        const bi = ((Math.floor(y / cell) & 3) << 2) | (Math.floor(x / cell) & 3), dth = (bayer[bi] / 16 - .5) / 4.5, q = clamp(tn + dth, 0, 1) * 4, k = Math.round(q); ramp3(k / 4, rgb); cr = rgb[0]; cg = rgb[1]; cb = rgb[2];
      }
      const k2 = ink * ia; cr = cr * (1 - k2) + ink0[0] * k2; cg = cg * (1 - k2) + ink0[1] * k2; cb = cb * (1 - k2) + ink0[2] * k2;
      const p4 = i * 4; out[p4] = cr < 0 ? 0 : cr > 255 ? 255 : cr; out[p4 + 1] = cg < 0 ? 0 : cg > 255 ? 255 : cg; out[p4 + 2] = cb < 0 ? 0 : cb > 255 ? 255 : cb; out[p4 + 3] = 255;
    }
    wg.putImageData(id, 0, 0);
    cv.width = W; cv.height = H; const g = cv.getContext('2d'); g.imageSmoothingEnabled = style !== 'pixel'; g.imageSmoothingQuality = 'high'; g.drawImage(wc, 0, 0, W, H);
    // бумага: мягкие пятна (multiply), волокна, статичное зерно, виньетка
    const pc = document.createElement('canvas'); pc.width = 108; pc.height = Math.round(108 * H / W); const pg = pc.getContext('2d'), pd = pg.createImageData(pc.width, pc.height);
    for (let y = 0; y < pc.height; y++)for (let x = 0; x < pc.width; x++) { const v = 214 + 41 * (vnoise(T, x / 7, y / 7) * .6 + vnoise(T, x / 2.3 + 90, y / 2.3) * .4); const q = (y * pc.width + x) * 4; pd.data[q] = pd.data[q + 1] = pd.data[q + 2] = v; pd.data[q + 3] = 255; }
    pg.putImageData(pd, 0, 0); g.globalCompositeOperation = 'multiply'; g.imageSmoothingEnabled = true; g.drawImage(pc, 0, 0, W, H); g.globalCompositeOperation = 'source-over';
    const nf = style === 'watercolor' ? 160 : 90; g.lineWidth = 1; for (let i = 0; i < nf; i++) { const x = r() * W, y = r() * H, a = r() * 6.28, l = 8 + r() * 26; g.strokeStyle = r() < .5 ? 'rgba(255,255,240,.06)' : 'rgba(0,0,0,.07)'; g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + Math.cos(a) * l * .5 + 3, y + Math.sin(a) * l * .5, x + Math.cos(a) * l, y + Math.sin(a) * l); g.stroke(); }
    const fin = g.getImageData(0, 0, W, H), fd = fin.data, vcx = W / 2, vcy = H * .5, mr = Math.hypot(vcx, vcy);
    for (let y = 0; y < H; y++) { const dy = y - vcy; for (let x = 0; x < W; x++) { const q = (y * W + x) * 4, hsh = (Math.imul(x, 73856093) ^ Math.imul(y, 19349663) ^ (seed | 0) ^ Math.imul(vr, 83492791)) >>> 0, nn = (((hsh >>> 8) & 255) / 255 - .5) * 16, v = 1 - .5 * Math.pow(Math.hypot(x - vcx, dy) / mr, 2.4); fd[q] = clamp(fd[q] * v + nn, 0, 255); fd[q + 1] = clamp(fd[q + 1] * v + nn, 0, 255); fd[q + 2] = clamp(fd[q + 2] * v + nn, 0, 255); } }
    g.putImageData(fin, 0, 0);
    if (o.text) lettering(g, String(o.text), W, H, P, r);
    let lum = 0, nn2 = 0; for (let i = 0; i < fd.length; i += 64) { lum += .3 * fd[i] + .59 * fd[i + 1] + .11 * fd[i + 2]; nn2++; }
    return { style, kind: 'clipframe', frame: true, mood: F.mood, minor: F.minor, brightness: F.brightness, lum: lum / nn2 / 255, ms: Math.round(performance.now() - t0), palette: ramp.map((c) => c.map(Math.round)), w: W, h: H };
  }

  function draw(cv, ev, o) {
    o = o || {}; const tok = (cv.__cbTok = (cv.__cbTok || 0) + 1);
    if (bankOn(o) && CB.idx) { try { const pk = bankPick(ev, o); if (pk && CB.imgs.has(pk.it.f)) return bankPaint(cv, CB.imgs.get(pk.it.f), pk, o, ev); } catch (e) { console.error(e); } }
    const res = drawPaint(cv, ev, o);
    if (bankOn(o) && CB.fail < 3) bankLoad(ev, o).then((l) => { if (l && cv.__cbTok === tok) Object.assign(res, bankPaint(cv, l.bm, l.pk, o, ev)); }).catch(() => { });
    return res;
  }
  window.TSCover = { draw, drawPaint, bankDraw, bankInit, bankPick, bankOn, feat, STYLES, drawFrame, frameScore, FSTYLES, version: 3, _cb: CB };
})();
