async ([pr, seeds, hist]) => {
  const T = TSL; await T.libInit(); await T.smpInit(); const out = [], H = window.__H || (window.__H = []);
  const NOTE = { L: 60, C: 67, A: 67, P: 55, B: 38, S: 62 }, DUR = { L: .45, C: .4, A: .25, P: 1.2, B: .6, S: .3 }, SR = T.SR || 44100;
  const rootOf = (n) => String(n).split('~')[0];
  function fft(re, im) { const n = re.length; for (let i = 1, j = 0; i < n; i++) { let bit = n >> 1; for (; j & bit; bit >>= 1) j ^= bit; j ^= bit; if (i < j) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
    for (let len = 2; len <= n; len <<= 1) { const ang = -2 * Math.PI / len, wr = Math.cos(ang), wi = Math.sin(ang); for (let i = 0; i < n; i += len) { let cr = 1, ci = 0; for (let k = 0; k < len / 2; k++) { const a = i + k, b = a + len / 2, xr = re[b] * cr - im[b] * ci, xi = re[b] * ci + im[b] * cr; re[b] = re[a] - xr; im[b] = im[a] - xi; re[a] += xr; im[a] += xi; const t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t; } } } }
  function desc(l, r, f0, role) {   /* дескриптор по моно-рендеру ноты */
    const N = l.length, m = new Float32Array(N); for (let i = 0; i < N; i++) m[i] = (l[i] + r[i]) * .5;
    const h = Math.floor(.005 * SR), env = new Float32Array(N); let s = 0; for (let i = 0; i < N; i++) { s += m[i] * m[i]; if (i >= h) s -= m[i - h] * m[i - h]; env[i] = Math.sqrt(Math.max(0, s) / h); }
    let pk = 0, ip = 0; for (let i = 0; i < N; i++) if (env[i] > pk) { pk = env[i]; ip = i; } if (pk < 1e-6) return null;
    let i90 = 0; while (i90 < N && env[i90] < .9 * pk) i90++; let d20 = N - ip; for (let i = ip; i < N; i++) if (env[i] < .1 * pk) { d20 = i - ip; break; } let last = 0; for (let i = N - 1; i >= 0; i--) if (env[i] > pk * .01) { last = i; break; }
    const W = 16384, re = new Float64Array(W), im = new Float64Array(W); for (let i = 0; i < W; i++) { const j = i90 + i; re[i] = j < N ? m[j] * (.5 - .5 * Math.cos(2 * Math.PI * i / W)) : 0; } fft(re, im);
    const P = new Float64Array(W / 2); let tot = 0, wc = 0, mx = 0; for (let k = 1; k < W / 2; k++) { P[k] = re[k] * re[k] + im[k] * im[k]; const f = k * SR / W; if (f > 80 && f < 12000) { tot += P[k]; wc += P[k] * f; if (P[k] > mx) mx = P[k]; } }
    const cen = wc / (tot + 1e-18); const pks = []; let hc = 0, lastf = -1e9; for (let k = 2; k < W / 2 - 2; k++) { const f = k * SR / W; if (f < 60 || f > 14000) continue; if (P[k] > P[k - 1] && P[k] >= P[k + 1] && 10 * Math.log10(P[k] / (mx + 1e-18)) > -38) { pks.push(P[k]); if (f - lastf > Math.max(30, f0 * .6)) { hc++; lastf = f; } } }
    pks.sort((a, b) => b - a); const top3 = (pks[0] + (pks[1] || 0) + (pks[2] || 0)) / (tot + 1e-18);
    const amp = (q) => { let b = 0; for (let k = Math.floor(f0 * q * .97 * W / SR); k <= Math.ceil(f0 * q * 1.03 * W / SR) && k < W / 2; k++) b = Math.max(b, P[k]); return Math.sqrt(b); }; const odd = (amp(3) + amp(5) + amp(7)) / 3, even = (amp(2) + amp(4) + amp(6)) / 3, oe = f0 * 7 < 11000 ? odd / (even + 1e-9) : 1;
    /* вибрато: отклонение периода (автокорреляция около f0) по окнам 40 мс на удержании */
    const T0 = SR / f0, wl = Math.floor(.04 * SR), tr = []; for (let st = ip + Math.floor(.06 * SR); st + wl + Math.ceil(T0 * 1.2) < Math.min(N, last); st += Math.floor(.01 * SR)) { let bl = 0, bc = -1; for (let q = Math.floor(T0 * .94); q <= Math.ceil(T0 * 1.06); q++) { let c = 0; for (let i = 0; i < wl; i += 2) c += m[st + i] * m[st + i + q]; if (c > bc) { bc = c; bl = q; } } tr.push(1200 * Math.log2(T0 / bl)); }
    let vib = 0; if (tr.length > 12) { const mu = tr.reduce((a, b) => a + b, 0) / tr.length; vib = Math.sqrt(tr.reduce((a, b) => a + (b - mu) * (b - mu), 0) / tr.length); }
    return { cen: Math.round(cen), harm: hc, top3: +top3.toFixed(2), oe: +Math.min(oe, 99).toFixed(1), att: +(i90 / SR).toFixed(3), d20: +(d20 / SR).toFixed(2), len: +(last / SR).toFixed(2), vib: +vib.toFixed(1), role };
  }
  const LKIND = (n, p) => { const ks = [], key = (p.lib || '') + '|' + (p.eng || '') + '|' + n + '|' + rootOf(n);
    if (/flute|whistle|recorder|ocarina/i.test(key)) ks.push('flute'); if (/bell|glock|glass|kalimba|xylo|marimba|mallet|arpTick|xyloSpark|arpSq|pluckSq/i.test(key)) ks.push('mallet'); if (/harp/i.test(p.lib || n)) ks.push('harp'); if (/Pz|pizz/i.test(key)) ks.push('pizz'); if (/p125|p25|p50/.test(JSON.stringify(p.o || ''))) ks.push('chip'); if (/cow/i.test(key)) ks.push('cow'); if (/horn|trumpet/i.test(p.lib || n)) ks.push('horn'); if (T.TOYV.has(n) || T.TOYV.has(rootOf(n))) ks.push('toyv'); return ks; };
  const NAMEKIND = (nm, rl) => {   /* по листьям с весом g: что за звук (слой ≥ .3 относительно главного) */
    const ks = new Set(), walk = (n, g) => { const p = T.PRE[n]; if (!p) return; if (p.eng === 'stack') { const mx = Math.max.apply(null, p.L.map((l) => l.g)) || 1; for (const l of p.L) walk(l.n, g * l.g / mx); } else { if (g >= .3) for (const k of LKIND(n, p)) ks.add(k); if (p.mix) walk(p.mix.n, g * .5); } }; walk(nm, 1);
    const pt = T.PRE[nm] ? T.PRE[nm].tag : ''; if (pt === 'mallet') ks.add('mallet'); if (pt === 'air') ks.add('air'); if (pt === 'organ' && (rl === 'L' || rl === 'C')) ks.add('organ'); return [...ks]; };
  for (const seed of seeds) {
    const t0 = performance.now(), P = T.parsePrompt(pr), S = T.plan(P, seed, { pool: [], hist: hist ? H : [] }); const E = T.compose(S); T.assign(E, S); if (hist && S.fp) T.histPush(H, S.fp);
    const roles = { L: [...new Set(S.sv)], C: [S.counter], A: [S.arp], P: [S.pad], S: [S.stab], B: [S.bassL], Lb: [S.leadB] }, rec = { seed, pr, kinds: [], fam: {}, toys: [], toyName: false, toyAud: false, toyDrum: false, desc: {} };
    const evs = []; for (const [r, ns] of Object.entries(roles)) for (const nm of ns) if (nm) { evs.push({ ty: nm, m: NOTE[r === 'Lb' ? 'L' : r] }); evs.push({ ty: nm, m: NOTE[r === 'Lb' ? 'L' : r] + 12 }); }
    try { await T.libLoad(S, { inst: evs, bl: [] }); } catch (e) { rec.err = String(e).slice(0, 80); }
    for (const [r, ns] of Object.entries(roles)) { const rr = r === 'Lb' ? 'L' : r; for (const nm of ns) { if (!nm || !T.PRE[nm]) continue; if (r !== 'Lb') rec.fam[r] = rec.fam[r] || T.PRE[nm].tag; if (r === 'L') { /* несколько секций: все */ }
      const kinds = NAMEKIND(nm, rr); if (kinds.length) { rec.toyName = rec.toyName || kinds.some((k) => k !== 'air' || r === 'L' || r === 'A'); kinds.forEach((k) => rec.kinds.push(r + ':' + k)); rec.toys.push({ r, nm: nm.slice(0, 40), tag: T.PRE[nm].tag, nameKinds: kinds }); }
      let d = null; try { if (T.calibName) T.calibName(nm); const mm = NOTE[rr], f0 = 440 * Math.pow(2, (mm - 69) / 12), o = T.auditRender(nm, mm, DUR[rr], .8), dec = (b, n) => { const s = atob(b), u = new Uint8Array(n * 4); for (let i = 0; i < n * 4; i++) u[i] = s.charCodeAt(i); return new Float32Array(u.buffer); }; d = desc(dec(o.l, o.n), dec(o.r, o.n), f0, rr); } catch (e) { d = null; }
      if (d && rec.seed === seeds[0] && window.__DBG) console.log(JSON.stringify(d)); if (d) { rec.desc[r + ':' + nm.slice(0, 20)] = d; const isMel = r === 'L' || r === 'C' || r === 'A' || r === 'S';
        const flute = isMel && d.top3 >= .8 && d.harm <= 5 && d.len >= .3 && d.att > .01, mallet = isMel && d.d20 < .5 && d.cen > 2300 && d.harm <= 9 && d.top3 > .5 && r !== 'S', chip = isMel && d.oe > 3.2 && d.harm >= 4 && d.top3 > .4 && d.cen > 1800, vibp = isMel && d.vib > 22 && d.top3 > .6;
        if (flute || mallet || chip || vibp) { rec.toyAud = true; rec.kinds.push(r + ':a_' + (flute ? 'flute' : mallet ? 'mallet' : chip ? 'chip' : 'vib')); rec.toys.push({ r, nm: nm.slice(0, 40), tag: T.PRE[nm].tag, d }); } }
    } }
    const toyDr = /cowbell|bell|triang|whistle|wood|block|glock|xylo|marimba|kalimba|flute|chime|tambourine|shaker|clave|agogo/i; for (const c of ['perc', 'hat', 'ohat', 'crash', 'kick', 'snare', 'clap']) for (const it of (S.pal && S.pal[c]) || []) if (toyDr.test(it.f || '')) { rec.toyDrum = true; rec.toys.push({ r: 'drum:' + c, f: it.f }); }
    rec.ms = Math.round(performance.now() - t0); out.push(rec);
  }
  return out; }
