#!/usr/bin/env python3
"""A/B трёх рендереров голоса на одних и тех же нотах и слогах: v11 (git worktree HEAD~, /tmp/base/app с voxSay), v12 (app), кандидат Gemini (GEMINI_JS, по умолчанию /home/claude/gemini_voice.js).
Метрики: ASR-опознание тест-слов (закрытый набор, en/ru), HNR, внеполосная энергия >10 кГц (алиасинг), «звон» (узкие негармонические пики), клики на стыке нот, центроид, ошибка высоты.
Код Gemini берётся без правок логики; тест-патч — только возможность задать слог на ноте (note.syl) и отключить его клип регистра нет (он зажимает ноты в 57..76 — это и есть его поведение).
Запуск: python3 tools/vox_ab.py [--seeds 2] [--save /home/claude/out_vox3]"""
import sys, os, json, base64, argparse, threading, http.server, functools, re
import numpy as np, soundfile as sf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asr_meter as AM
from playwright.sync_api import sync_playwright
ap = argparse.ArgumentParser(); ap.add_argument('--seeds', type=int, default=2); ap.add_argument('--save', default=''); ap.add_argument('--gemini', default='/home/claude/gemini_voice.js'); ap.add_argument('--base', default='/tmp/base/app'); ap.add_argument('--model', default='base')
A = ap.parse_args(); HERE = os.path.dirname(os.path.abspath(__file__)); APP = os.path.join(HERE, '..', 'app'); SR = 44100
def S(on='', v='a', v2=None, cod=''): return {'on': on, 'v': v, 'v2': v2, 'cod': cod}
src = open(os.path.join(HERE, 'vox_words.py')).read(); i0 = src.index("WORDS = {"); i1 = src.index("class Q(")
exec(src[i0:i1])
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
def serve(d):
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=os.path.abspath(d))); threading.Thread(target=s.serve_forever, daemon=True).start(); return f'http://127.0.0.1:{s.server_port}/index.html'
GJ = open(A.gemini).read().replace("const syl = bank[(idx + (opts.seed || 0)) % bank.length];", "const syl = note.syl || bank[(idx + (opts.seed || 0)) % bank.length];")
GSAY = GJ + """
window.gemSay = (words, opt) => { const MAP = { w: '', th: 's', d: 't', b: 'm', p: 'k', v: 'm', z: 's', ch: 't', g: 'k', f: 's', sh: 's', h: 's', l: 'r', y: 'n' }, out = {}, sung = opt.mode !== 'spoken';
  const ctx = { sampleRate: 44100, createBuffer: (c, l, sr) => { const a = new Float32Array(l); return { getChannelData: () => a }; } };
  for (const w of words) { const notes = []; let cur = .12, k = 0; for (const sy of w.syl) { const d = sung ? (k === w.syl.length - 1 ? .5 : .3) : .13 + (sy.v2 ? .06 : 0), m = sung ? (opt.m || 58) + [0, 2, -2, 3, 0][k % 5] : (opt.m || 46) - k * .6;
      let c = (sy.on || '').split(' ').filter(Boolean).pop() || ''; if (c in MAP) c = MAP[c]; if (!c) c = 'm'; notes.push({ startSec: cur, durSec: d, midi: m, isHook: true, syl: { c, v1: sy.v, v2: sy.v2 || sy.v } }); cur += d; k++; }
    const b = ctx.createBuffer(1, 0, 44100); let buf; const ctx2 = { sampleRate: 44100, createBuffer: (c, l) => { buf = new Float32Array(l); return { getChannelData: () => buf }; } }; renderVocaloidV2(ctx2, notes, 120, { seed: opt.seed || 0 });
    let pk = 0; for (const v of buf) pk = Math.max(pk, Math.abs(v)); const g = pk > 0 ? .7 / pk : 1; const x = buf.map((v) => v * g); let s = ''; const u = new Uint8Array(x.buffer); for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode.apply(null, u.subarray(i, i + 32768)); out[w.id] = btoa(s); } return out; };
"""
def f32(b): return np.frombuffer(base64.b64decode(b), dtype=np.float32)
def acf_f0(x, fe):
    seg = x - x.mean(); n = len(seg); ac = np.correlate(seg, seg, 'full')[n - 1:]; ac /= ac[0] + 1e-20; lo = int(SR / (fe * 1.12)); hi = int(SR / (fe / 1.12)); k = lo + int(np.argmax(ac[lo:hi + 1])); r = min(max(ac[k], 1e-3), .9999); return SR / k, 10 * np.log10(r / (1 - r))
def vowel_metrics(x, fe):
    seg = x[int(.2 * SR):int(.5 * SR)]; f, hnr = acf_f0(seg, fe); perr = abs(1200 * np.log2(f / fe)); P = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), 1 << 15)) ** 2; fr = np.fft.rfftfreq(1 << 15, 1 / SR)
    hi = 10 * np.log10(P[fr > 10000].sum() / P.sum() + 1e-20); cen = (P * fr).sum() / P.sum()
    # звон: узкие негармонические пики 300-6000 Гц над сглаженной (±300 Гц) огибающей
    L = 10 * np.log10(P + 1e-20); sm = np.convolve(L, np.ones(int(600 / (fr[1])) | 1) / (int(600 / fr[1]) | 1), 'same'); ex = L - sm; band = (fr > 300) & (fr < 6000); ring = -99
    for j in np.where(band)[0][1:-1]:
        if ex[j] > ex[j - 1] and ex[j] >= ex[j + 1]:
            kk = fr[j] / f; 
            if abs(kk - round(kk)) * f > .18 * f: ring = max(ring, ex[j])
    return hnr, perr, hi, cen, ring
def click(x):
    d2 = np.abs(x[2:] - 2 * x[1:-1] + x[:-2]); j = int(.12 * SR + .3 * SR); w = d2[j - int(.004 * SR):j + int(.004 * SR)].max(); ref = np.median(d2[int(.2 * SR):int(.38 * SR)]) + 1e-9; return float(w / ref)
res = {}; V = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    P = {'v11': b.new_page(), 'v12': b.new_page(), 'gemini': b.new_page()}; urls = {'v11': serve(A.base), 'v12': serve(APP), 'gemini': serve(APP)}
    for k, pg in P.items():
        pg.goto(urls[k]); pg.wait_for_function('!!window.TSL', timeout=30000)
        if k == 'gemini': pg.add_script_tag(content=GSAY)
    def say(k, ws, mode, sd, m=0):
        o = {'mode': mode, 'bus': 0, 'seed': sd, 'V': {}}
        if m: o['m'] = m
        return P[k].evaluate("([w,o])=>" + ("gemSay" if k == 'gemini' else "TSL.voxSay") + "(w,o)", [ws, o])
    for k in P:
        for lang in ('en', 'ru'):
            ws = [{'id': w, 'syl': v} for w, v in WORDS[lang].items()]
            for mode in ('sung', 'spoken'):
                items = []
                for sd in range(A.seeds):
                    out = say(k, ws, mode, sd, (58 if mode == 'sung' else 46) + [0, 1.6, -1.4, .8][sd % 4])
                    for w in ws:
                        x = f32(out[w['id']]); items.append((w['id'], x, SR))
                        if A.save and sd == 0 and k == 'gemini' and mode == 'sung' and lang == 'en' and w['id'] == 'hello': os.makedirs(A.save, exist_ok=True); sf.write(f'{A.save}/gemini_dry_hello_sung.wav', x, SR)
                r = AM.closed_set(items, lang, list(WORDS[lang]), A.model); res[(k, lang, mode)] = r[:3]
        vm = []; vs = [{'id': v, 'syl': [S('', v)]} for v in 'aiueo']
        for sd in range(2):
            out = say(k, vs, 'sung', sd, 57)
            for v in 'aiueo': x = f32(out[v]); vm.append(vowel_metrics(x, 440 * 2 ** ((57 - 69) / 12)))
        V[k] = np.mean(vm, 0)
        two = say(k, [{'id': 'j', 'syl': [S('', 'a'), S('', 'a')]}], 'sung', 0, 57); V[k] = list(V[k]) + [click(f32(two['j']))]
        if A.save and k == 'gemini':
            sg = say(k, [{'id': 'm', 'syl': [S('m', 'a'), S('k', 'i'), S('n', 'u'), S('s', 'e'), S('t', 'o')]}], 'sung', 0, 58); sf.write(f'{A.save}/gemini_dry_sung_syllables.wav', f32(sg['m']), SR)
    b.close()
print('ASR-опознание (закрытый набор из 10 слов, шанс 10 %): %, P(истина), маржа')
for k in ('v11', 'v12', 'gemini'):
    print(f'  {k:7s}', ' | '.join(f'{l} {m}: {res[(k,l,m)][0]*100:.0f}% P{res[(k,l,m)][1]:.2f} {res[(k,l,m)][2]:+.2f}' for l in ('en', 'ru') for m in ('sung', 'spoken')))
print('акустика (гласные a i u e o, m=57): HNR дБ | ошибка высоты цент | энергия >10 кГц дБ | центроид Гц | звон: макс. негарм. пик над огибающей дБ | клик на стыке (x медианы)')
for k in ('v11', 'v12', 'gemini'): v = V[k]; print(f'  {k:7s} {v[0]:5.1f} | {v[1]:5.1f} | {v[2]:6.1f} | {v[3]:5.0f} | {v[4]:5.1f} | {v[5]:5.1f}')
