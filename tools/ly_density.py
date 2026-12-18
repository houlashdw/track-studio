#!/usr/bin/env python3
"""Плотность голоса и бита: слоги/с, слоги/такт, доли 1/4-1/8-1/16, паузы; у бита: онсеты/такт (хэт/808/перк/кик/арп), доля 1/32, роллы.
python3 tools/ly_density.py voice.wav --beat DIR [--json f]   (DIR = local_beat: beat_events.json; голос в координатах окна beat, окно от 0 с)
Библиотека: voice_metrics(x, bpm, t0), beat_metrics(ev, bpm, t0, t1), target_from_voice(vm) -> подсказка и опции бита."""
import os, sys, json, argparse
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in ('tools', 'server/daw', 'server'): sys.path.insert(0, os.path.join(ROOT, p))
import numpy as np, soundfile as sf, librosa
import voice_grid as VG
SR = VG.SR


def voice_metrics(x, bpm, g0=0.):
    """x: голос (моно) в окне бита, g0 — время начала такта (сетка). -> dict"""
    N = VG.vowel_onsets(x, SR); t = np.array(sorted(n['t'] for n in N)); beat = 60. / bpm; bar = 4 * beat
    if len(t) < 4: return dict(n=len(t))
    a, b = t[0], t[-1]; span = b - a; ph = ((t - g0) / (beat / 4)) % 16; ph = np.round(ph) % 16; off = np.abs(((t - g0) / (beat / 4)) - np.round((t - g0) / (beat / 4)))
    q = lambda s: float(np.mean([int(p) % s == 0 for p in ph]))
    ioi = np.diff(t); nb = max(1, span / bar)
    pause = float(np.sum(ioi[ioi > .45]) / span)
    return dict(n=int(len(t)), span=round(span, 1), syl_s=round(len(t) / span, 2), syl_bar=round(len(t) / nb, 1),
                on_beat=round(q(4), 2), on_8th=round(q(2), 2), on_16only=round(1 - q(2), 2), ioi_med_beats=round(float(np.median(ioi)) / beat, 2), ioi_p25_beats=round(float(np.percentile(ioi, 25)) / beat, 2),
                pause_share=round(pause, 2), a=round(float(a), 2), b=round(float(b), 2))


def beat_metrics(ev, bpm, t0, t1, g0=0.):
    beat = 60. / bpm; st = beat / 4; bar = 4 * beat; nb = max(1e-9, (t1 - t0) / bar); o = {}
    def sel(k): return np.array(sorted(e[0] for e in ev.get(k, []) if t0 <= e[0] < t1))
    for k in ('kick', 'snare', 'hat', 'perc', 'b808', 'arp', 'stab'): o[k + '_bar'] = round(len(sel(k)) / nb, 1)
    h = sel('hat'); ioi = np.diff(h) if len(h) > 1 else np.array([])
    o['hat_32_share'] = round(float(np.mean(ioi < .75 * st)) if len(ioi) else 0., 2)          # интервалы короче 1/16 (1/32, триоли)
    # роллы: серии >= 4 хэтов с интервалом <= 1.1*st (быстрее/равно 1/16 подряд) — только короче 1/16 считаем роллом
    runs = 0; c = 1
    for d in ioi:
        if d < .8 * st: c += 1
        else:
            runs += c >= 3; c = 1
    runs += c >= 3; o['rolls_bar'] = round(runs / nb, 2)
    allp = np.concatenate([sel(k) for k in ('kick', 'snare', 'hat', 'perc', 'b808')]) if True else []
    o['drum_bar'] = round(len(allp) / nb, 1); o['slots16_bar'] = round(len(set(np.round((allp - g0) / st).astype(int))) / nb, 1)
    sn = sel('snare'); ph = ((sn - g0) / st) % 16 if len(sn) else np.array([]); o['snare_on_3rd'] = round(float(np.mean(np.round(ph) % 16 == 8)), 2) if len(ph) else 0.
    o['snare_on_2_4'] = round(float(np.mean((np.round(ph) % 16 == 4) | (np.round(ph) % 16 == 12))), 2) if len(ph) else 0.
    b8 = sel('b808'); o['b808_med_len'] = round(float(np.median([e[1] for e in ev.get('b808', []) if t0 <= e[0] < t1]) / beat), 2) if len(b8) else 0.
    o['rate_s'] = round(len(allp) / max(1e-9, t1 - t0), 1); o['pulse_hat_s'] = round(len(h) / max(1e-9, t1 - t0), 1)
    return o


def voice_vs_ks(x, ev, vm, tol=.020):
    """слоги голоса (независимый детектор) в ±20 мс от кика/снейра; случайный базис — сдвиг голоса на +.13..+.5 с"""
    t = np.array(sorted(n['t'] for n in VG.vowel_onsets(x, SR))); ks = np.array(sorted(e[0] for k in ('kick', 'snare') for e in ev.get(k, []) if vm['a'] - .2 <= e[0] <= vm['b'] + .2))
    hit = lambda tt: float(np.mean([np.abs(ks - u).min() <= tol for u in tt])) if len(ks) and len(tt) else 0.
    rnd = float(np.mean([hit(t + d) for d in np.linspace(.13, .5, 12)]))
    return dict(syl_on_ks20=round(hit(t), 2), syl_on_ks20_rand=round(rnd, 2))


def den_for(vm, genre=''):
    """метрики голоса (естественный темп речи) -> (опция den движка, добавка к подсказке). Ощущаемый темп = слоги/с и медианный интервал в долях.
    Медленный/редкий голос (< 3,2 слога/с или IOI >= .45 доли): хэты 1/8 без роллов, снейр на 3-ю долю, кик <= 4, перкуссия редкая, 808 редкий и длинный;
    энергия остаётся тембром/грязью/808 (слова distort/heavy 808), а не частотой ударов. Быстрый (> 4,5 слога/с): хэты 1/16 с редкими роллами."""
    s, io = vm['syl_s'], vm['ioi_med_beats']
    if s < 3.2 or io >= .45:
        den = dict(hb=4, rollBase=.0, rollK=['t8'], hatSkip=.32, ghostP=.04, snExtra=.0, sn=[8], percK=.25, ohK=.35, noKroll=True, noRollFill=True, kmax=4, noPed=True,
                   bass=dict(style={'rage trap': 'bounce', 'drill': 'drill'}.get(genre, 'sub'), nmin=2, nmax=3, mx=10, ghP=0., rlP=0., psP=.15, kl2=.1, varP=.15, sus=.4))
    elif s < 4.5:
        den = dict(hb=4, rollBase=.05, rollK=['t8', 't16'], hatSkip=.2, ghostP=.1, snExtra=.1, percK=.5, kmax=5, noRollFill=True, bass=dict(nmin=3, nmax=4, rlP=.1, ghP=.05))
    else: den = dict(hb=2, rollBase=.12, rollK=['t16', '32'], percK=.8)
    extra = {'rage trap': ' distort heavy 808', 'dark phonk': ' dirty distort heavy 808', 'drill': ' crunch heavy 808'}.get(genre, ' distort')
    return den, extra


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('voice'); ap.add_argument('--beat', required=True); ap.add_argument('--json'); a = ap.parse_args()
    x, sr = sf.read(a.voice, always_2d=True); x = x.mean(1).astype(np.float32); ev = json.load(open(os.path.join(a.beat, 'beat_events.json'))); bpm = float(ev['bpm'])
    vs = [s for s in ev['sections'] if s['name'] == 'verse'][0]; bar = 240. / bpm; ta = max(0., vs['t0'] - 2 * bar); g0 = vs['t0'] - ta
    ev = {k: ([[e[0] - ta] + list(e[1:]) for e in v] if k in ('kick', 'snare', 'hat', 'perc', 'lead', 'b808', 'arp', 'stab') else v) for k, v in ev.items()}
    vm = voice_metrics(x, bpm, g0); bm = beat_metrics(ev, bpm, vm['a'], vm['b'], g0); bm.update(voice_vs_ks(x, ev, vm)); r = dict(voice=vm, beat=bm); print(json.dumps(r, indent=1))
    if a.json: json.dump(r, open(a.json, 'w'), indent=1)
