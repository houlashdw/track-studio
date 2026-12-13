#!/usr/bin/env python3
"""Извлечение шаблонов флоу из готовых песен: сетка бита по инструменталу, слоги по стему голоса (метка гласной как в voice_grid),
статистика посадки на сетку, библиотека шаблонов (tools/flow_templates.json). Слов/текстов не читает и не пишет — только времена.
python3 tools/flow_extract.py analyze NAME NO_VOCALS VOCALS OUT.json      — песня со стемами (сетка по инструменталу: кик 40–160 Гц, снейр на бэкбите, хэт; слоги стема голоса)
python3 tools/flow_extract.py analyze_ev NAME BEAT_DIR OUT.json VOX [VOX2..]  — голос на бит локалки с известными событиями (local_beat.py)
Дальше: python3 tools/flow_build.py tools/flow_templates.json OUT1.json OUT2.json ..."""
import os, sys, json
import numpy as np, librosa
from scipy.signal import butter, sosfilt, find_peaks
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import voice_grid as VG
SR = 22050; HOP = 256


def _flux(M, f, lo, hi):
    e = np.log10((M[(f >= lo) & (f < hi)] ** 2).sum(0) + 1e-9) * 10; return np.maximum(np.diff(e, prepend=e[0]), 0)


def bands_onsets(y, sr=SR):
    """по ПЕРКУССИВНОЙ части (hpss): кик = пики потока 40–160 Гц (808/бас-атаки тоже считаются «низом»), снейр/клэп = пики sqrt(180–420 × 1,5–5 кГц), хэт = 7–14 кГц.
    Снейр на плотном миксе шумит -> финальная фильтрация по слотам в `snare_by_slots` (после сетки). -> dict class -> [[t, сила 0..1]]"""
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=HOP)); f = librosa.fft_frequencies(sr=sr, n_fft=1024); P = librosa.decompose.hpss(S, margin=3.0)[1]; out = {}
    ds = {'kick': _flux(P, f, 40, 160), 'snare': np.sqrt(_flux(P, f, 180, 420) * _flux(P, f, 1500, 5000)), 'hat': _flux(P, f, 7000, 14000)}
    for k, d in ds.items():
        d = np.convolve(d, np.ones(2) / 2, 'same'); pc = {'kick': 93, 'snare': 88, 'hat': 70}[k]; thr = np.percentile(d, pc)
        pk, _ = find_peaks(d, height=max(thr, .8), distance=int((.06 if k == 'snare' else .045) * sr / HOP)); h = d[pk]; mx = np.percentile(h, 95) + 1e-9 if len(h) else 1
        out[k] = [[float(p * HOP / sr), float(min(d[p] / mx, 1.))] for p in pk]
    out['_snd'] = ds['snare']; return out


def snare_backbeat(d, g, ph, sr=SR):
    """снейр в плотном миксе: ищем только на бэкбите — слот 8 (хаф-тайм) или 4+12 (обычный) такта; выбор по свёрнутой энергии потока снейр-полосы,
    в такте событие есть, если пик потока у слота >= 45 % от 75-го перцентиля по тактам. -> ([[t, сила]], слоты)"""
    st = g['step']; bar = st * 16; fr = HOP / sr; nb = int((len(d) * fr - g['t0']) // bar) - 1; vals = {}
    def at(b, s):
        t = g['t0'] + (b * 16 + ph + s) * st; i = int(round(t / fr)); w = d[max(0, i - 3):i + 4]; return (float(w.max()) if len(w) else 0.), float((max(0, i - 3) + int(np.argmax(w))) * fr) if len(w) else t
    for s in (4, 8, 12): vals[s] = [at(b, s) for b in range(nb)]
    en = {s: float(np.mean([v for v, _ in vals[s]])) for s in vals}
    slots = [8] if en[8] > .8 * (en[4] + en[12]) / 2 * 1.0 and en[8] > max(en[4], en[12]) * 1.0 else [4, 12]
    out = []
    for s in slots:
        v = np.array([x for x, _ in vals[s]]); thr = .45 * np.percentile(v, 75)
        for (x, t) in vals[s]:
            if x >= thr: out.append([t, float(min(x / (np.percentile(v, 95) + 1e-9), 1.))])
    return sorted(out), slots, {str(k): round(v, 2) for k, v in en.items()}


def fit_grid(ev, bpm0, dur):
    """темп и фаза 1/16: максимум резонанса onset'ов (кик+снейр+хэт с весами) по сетке 1/16; затем номер слота начала такта по кику/снейру"""
    ts = []; ws = []
    for k, w in (('kick', 2.), ('snare', 1.), ('hat', .7)):
        for t, v in ev[k]: ts.append(t); ws.append(w * (.3 + v))
    ts = np.array(ts); ws = np.array(ws); best = None
    for bpm in np.arange(bpm0 * .96, bpm0 * 1.04, .02):
        st = 240. / bpm / 16; z = (ws * np.exp(2j * np.pi * ts / st)).sum(); r = abs(z) / ws.sum()
        if best is None or r > best[0]: best = (r, bpm, float(np.angle(z) / (2 * np.pi)))
    r, bpm, ph = best; st = 240. / bpm / 16; t0 = ph * st
    return dict(bpm=float(bpm), step=float(st), t0=float(t0 % st), res=float(r))


def downbeat(ev, g):
    st = g['step']; sc = np.zeros(16); K = np.zeros((16, 16)); Sn = np.zeros((16, 16))
    for ph in range(16):
        k = np.zeros(16); s = np.zeros(16); c = np.zeros(16)
        for t, v in ev['kick']: q = int(round((t - g['t0']) / st)); k[(q - ph) % 16] += v
        for t, v in ev['snare']: q = int(round((t - g['t0']) / st)); s[(q - ph) % 16] += v
        k /= max(k.sum(), 1e-9); s /= max(s.sum(), 1e-9)
        sc[ph] = 2 * k[0] + .5 * k[8] + s[8] + .7 * (s[4] + s[12]) - .8 * (k[4] + k[12])
    ph = int(np.argmax(sc)); return ph, sc


def analyze(name, novox, vox, bpm_hint=None):
    y, _ = librosa.load(novox, sr=SR); dur = len(y) / SR; ev = bands_onsets(y)
    bpm0 = bpm_hint or float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=SR, hop_length=HOP)[0])[0])
    while bpm0 < 120: bpm0 *= 2
    while bpm0 > 180: bpm0 /= 2
    g = fit_grid(ev, bpm0, dur); ph, sc = downbeat(ev, g); g['bar_ph'] = ph; g['bar0'] = g['t0'] + ph * g['step']
    sn, g['snare_slots'], g['snare_en'] = snare_backbeat(ev.pop('_snd'), g, ph); ev['snare'] = sn
    # дрейф: фаза резонанса по третям
    dr = []
    for a in range(3):
        t0_, t1_ = dur * a / 3, dur * (a + 1) / 3; ts = np.array([t for k in ('kick', 'snare') for t, v in ev[k] if t0_ <= t < t1_]); 
        z = np.exp(2j * np.pi * ts / g['step']).mean() if len(ts) else 0; dr.append(round(float(np.angle(z) / (2 * np.pi) * g['step'] * 1000), 1))
    g['phase_thirds_ms'] = dr
    x, _ = librosa.load(vox, sr=VG.SR, mono=True); nuc = VG.vowel_onsets(x)
    # энергия секций (инструментал) по 2 тактам
    bar = g['step'] * 16; nb = int((dur - g['bar0']) // bar); rms = []; voxrms = []
    for b in range(nb):
        a = int((g['bar0'] + b * bar) * SR); z = y[a:a + int(bar * SR)]; rms.append(float(np.sqrt((z ** 2).mean() + 1e-12)))
        a2 = int((g['bar0'] + b * bar) * VG.SR); zz = x[a2:a2 + int(bar * VG.SR)]; voxrms.append(float(np.sqrt((zz ** 2).mean() + 1e-12)))
    chroma = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=512); fr = 512 / SR; ch = []
    for b in range(nb):
        i0 = int((g['bar0'] + b * bar) / fr); i1 = int((g['bar0'] + (b + 1) * bar) / fr); v = chroma[:, i0:i1].mean(1); ch.append((v / (np.linalg.norm(v) + 1e-9)).tolist())
    return dict(name=name, dur=dur, grid=g, ev=ev, syl=[dict(t=q['t'], p=q['p'], e=q['e'], score=q['score'], dur=q['dur']) for q in nuc], bar_rms=rms, vox_rms=voxrms, chroma=ch, nbars=nb, drift_ms=dr)


def analyze_events(name, beat_dir, vox_files, sec_names=('verse', 'hook')):
    """источник с ИЗВЕСТНЫМИ событиями бита (local_beat.py): сетка и кик/снейр из beat_events.json (скорость > .3), хэт — детектором; секции из события sections"""
    ev0 = json.load(open(os.path.join(beat_dir, 'beat_events.json'))); bpm = float(ev0['bpm']); st = 240. / bpm / 16; y, _ = librosa.load(os.path.join(beat_dir, 'beat.wav'), sr=SR); dur = len(y) / SR
    det = bands_onsets(y); ev = {'kick': [[e[0], float(e[1])] for e in ev0['kick'] if e[1] > .3], 'snare': [[e[0], float(e[1])] for e in ev0['snare'] if e[1] > .3], 'hat': det['hat']}
    g = dict(bpm=bpm, step=st, t0=0., res=1., bar_ph=0, bar0=0., snare_slots=[8], snare_en={}, phase_thirds_ms=[0, 0, 0]); bar = st * 16; nb = int(dur // bar); syl = []
    for vf in vox_files:
        x, _ = librosa.load(vf, sr=VG.SR, mono=True); nuc = VG.vowel_onsets(x); syl.append([dict(t=q['t'], p=q['p'], e=q['e'], score=q['score'], dur=q['dur']) for q in nuc])
    secs = [dict(name=s['name'], t0=s['t0'], t1=s['t1']) for s in ev0['sections']]
    return dict(name=name, dur=dur, grid=g, ev=ev, syl=syl[0], syl_extra=syl[1:], bar_rms=[1.] * nb, vox_rms=[0.] * nb, chroma=[], nbars=nb, drift_ms=[0, 0, 0], secs=secs)


if __name__ == '__main__':
    if sys.argv[1] == 'analyze_ev':
        name, bd, out = sys.argv[2:5]; r = analyze_events(name, bd, sys.argv[5:]); json.dump(r, open(out, 'w')); print(name, 'syl', len(r['syl']), [len(x) for x in r['syl_extra']], 'bars', r['nbars']); sys.exit()
if True:
    if sys.argv[1] == 'analyze':
        name, nv, vx, out = sys.argv[2:6]; bh = float(sys.argv[6]) if len(sys.argv) > 6 else None
        r = analyze(name, nv, vx, bh); json.dump(r, open(out, 'w')); g = r['grid']
        print(name, g['snare_slots'], g['snare_en'], 'bpm %.2f res %.2f bar_ph %d drift %s syl %d bars %d kick %d snare %d hat %d' % (g['bpm'], g['res'], g['bar_ph'], g['phase_thirds_ms'], len(r['syl']), r['nbars'], len(r['ev']['kick']), len(r['ev']['snare']), len(r['ev']['hat'])))
