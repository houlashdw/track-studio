#!/usr/bin/env python3
"""Замеры рэп-прототипа: ASR-WER (Whisper) по сухому стему против текста, ритм (слоги на сетке/кик-снейр), высота (pyin), HNR, клики, время сборки.
python3 measure.py [имена...] -> OUT/measures_rap.json"""
import sys, os, json, time, numpy as np, soundfile as sf
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..')); sys.path.insert(0, os.path.join(HERE, '..', '..'))
import nv, asr_meter as AM
from scipy.ndimage import uniform_filter1d
OUT = '/home/claude/out_rap'; SR = 44100
def wer_chunks(y, info, model='base'):
    bl = info['bar']; off = info['t_vs']; res = []
    groups = {}
    for L in info['lines']:
        key = ('verse', 0 if L['bar'] < 4 else 1) if L['role'] == 'verse' else ('hook', L['bar'] // 4)
        groups.setdefault(key, []).append(L)
    for key, ls in groups.items():
        t0 = ls[0]['t'] - off - .25; t1 = ls[-1]['t'] - off + bl + .35; seg = y[int(max(0, t0) * SR):int(t1 * SR)]
        if len(seg) < SR: continue
        hyp = AM.transcribe(seg, SR, 'en', model); ref = ' '.join(l['text'] for l in ls); res.append(dict(key=f'{key[0]}{key[1]}', ref=ref, hyp=hyp, wer=AM.wer(ref, hyp, 'en'), dur=len(seg) / SR))
    return res
def natural_wer(info, model='base'):
    """потолок TTS: строки целиком обычным Piper без сетки (тот же текст)"""
    out = []
    for key in ('verse0', 'hook0'):
        ls = [l for l in info['lines'] if (l['role'] == 'verse' and l['bar'] < 4 and key == 'verse0') or (l['role'] == 'hook' and l['bar'] < 4 and key == 'hook0')]
        txt = ', '.join(l['text'] for l in ls); x, sr, dt = nv.tts('en', txt); hyp = AM.transcribe(x, sr, 'en', model); out.append(dict(key=key, wer=AM.wer(' '.join(l['text'] for l in ls), hyp, 'en'), hyp=hyp))
    return out
def rhythm(info, ev):
    meta = info['meta']; st = info['step']; off = info['t_vs']; res = {}
    lead = [m for m in meta]
    # привязка к сетке: расстояние слота до ближайшего 1/16 (и триоли) минус карман
    pk = info['style']['pocket']; bar0 = lambda t: ((t + off) // info['bar']) * info['bar']
    d16 = []; 
    for m in lead:
        rel = (m['t_slot'] - pk) / st; d16.append(abs(rel - round(rel)) * st * 1000)
    # триольные позиции тоже на сетке: берём min по сетке 1/16 и 1/12 такта
    st3 = info['bar'] / 12; d3 = [min(abs(x - round(x)) * st for x in [((m['t_slot'] - pk) / st)]) * 1000 for m in lead]
    dd = []
    for m in lead:
        r16 = (m['t_slot'] - pk) / st; r12 = (m['t_slot'] - pk) / st3; dd.append(min(abs(r16 - round(r16)) * st, abs(r12 - round(r12)) * st3) * 1000)
    res['grid_err_ms_med'] = float(np.median(dd)); res['grid_err_ms_p90'] = float(np.percentile(dd, 90))
    # кик/снейр движка (смещение окна)
    ks = np.array([x[0] - off for x in ev['kick']] + [x[0] - off for x in ev['snare']]); ks = ks[ks > 0]
    stress = [m for m in meta if m['stress']]
    dk = [np.min(np.abs(ks - m['t_slot'])) * 1000 for m in stress]
    res['stressed_n'] = len(stress); res['stressed_within_1step_pct'] = float(100 * np.mean([d < st * 1000 for d in dk])); res['stressed_to_kicksnare_ms_med'] = float(np.median(dk))
    ru = [m for m in meta if not m['stress'] and not m['func']]; du = [np.min(np.abs(ks - m['t_slot'])) * 1000 for m in ru]
    res['unstressed_to_kicksnare_ms_med'] = float(np.median(du)) if du else None
    # слогов на такт (только строки)
    per = {}
    for m in meta: per.setdefault((m['role'], m['bar']), 0); per[(m['role'], m['bar'])] += 1
    c = [v for k, v in per.items()]; res['syl_per_bar'] = [int(min(c)), float(np.mean(c)), int(max(c))]
    # средняя длительность слога и пауз
    ts = sorted(m['t_slot'] for m in meta); gaps = np.diff(ts); res['syl_ioi_ms_med'] = float(np.median(gaps) * 1000); res['gap_gt_300ms_pct'] = float(100 * np.mean(gaps > .3))
    return res
def detect_onsets(y, info):
    """детектор на сухом стеме: энергия 300–3000 Гц с шагом 5 мс, пики роста; доля слогов с обнаруженным началом (согласный старт ±30 мс или гласная ±30 мс)"""
    import librosa
    y22 = librosa.resample(y.astype(np.float32), orig_sr=SR, target_sr=22050)
    on = librosa.onset.onset_detect(y=y22, sr=22050, hop_length=110, units='time', backtrack=False, delta=.06, wait=2)
    hit = []; err = []
    for m in info['meta']:
        t_c = m['t0'] - m['ons']; cands = [abs(on - t_c), abs(on - m['t0'])]
        if len(on) == 0: break
        e = min(np.min(c) for c in cands); hit.append(e < .035); err.append(e * 1000)
    return dict(onset_hit_pct=float(100 * np.mean(hit)) if hit else None, onset_err_ms_med=float(np.median(err)) if err else None, n_detected=int(len(on)), n_syl=len(info['meta']))
def pitch_stats(y, info):
    import librosa
    y22 = librosa.resample(y.astype(np.float32), orig_sr=SR, target_sr=22050); f, v, _ = librosa.pyin(y22, fmin=70, fmax=500, sr=22050, frame_length=2048, hop_length=441); t = np.arange(len(f)) * 441 / 22050
    ok = v & ~np.isnan(f); midi = 69 + 12 * np.log2(np.where(ok, f, 440) / 440); res = {}
    off = info['t_vs']; th = info['t_hk'] - off
    vm = midi[ok & (t < th)]; hm = midi[ok & (t >= th)]
    res['verse_range_p5_p95_st'] = float(np.percentile(vm, 95) - np.percentile(vm, 5)) if len(vm) > 20 else None; res['verse_median_midi'] = float(np.median(vm)) if len(vm) else None
    res['hook_range_p5_p95_st'] = float(np.percentile(hm, 95) - np.percentile(hm, 5)) if len(hm) > 20 else None; res['center_target_midi'] = info['center']
    pcs = info['scale']; cents = lambda m: np.array([min(abs(((x - p) + 6) % 12 - 6) for p in pcs) for x in m]) * 100
    if len(hm) > 20: res['hook_in_scale_pct_40c'] = float(100 * np.mean(cents(hm) < 40)); res['verse_in_scale_pct_40c'] = float(100 * np.mean(cents(vm) < 40))
    jumps = np.abs(np.diff(midi[ok])) ; res['jump_gt_6st_per_min'] = float(np.sum(jumps > 6) / (len(y) / SR / 60)); res['voiced_pct'] = float(100 * ok.mean())
    return res
def hnr_clicks(y, info):
    h = []
    for m in info['meta']:
        if m['D'] < .14: continue
        a = int((m['t0'] + .04) * SR); seg = y[a:a + int(.12 * SR)]; f0 = 440 * 2 ** ((m['m'] - 69) / 12); seg = seg - seg.mean()
        if len(seg) < 4000: continue
        ac = np.correlate(seg, seg, 'full')[len(seg) - 1:]; lo, hi = int(SR / (f0 * 1.5)), int(SR / (f0 / 1.5)); r = ac[lo:hi].max() / (ac[0] + 1e-12); r = min(r, .999)
        if r > 0: h.append(10 * np.log10(r / (1 - r)))
    d = np.abs(np.diff(y)); loc = uniform_filter1d(d, 441) + 1e-5; act = uniform_filter1d(np.abs(y), 441) > .01; cl = (d / loc > 25) & act[1:]
    # склейка в события (по 3 мс)
    idx = np.where(cl)[0]; ev = int(np.sum(np.diff(idx) > 130) + (len(idx) > 0)) if len(idx) else 0
    return dict(hnr_db_med=float(np.median(h)) if h else None, hnr_n=len(h), clicks_per_min=float(ev / (len(y) / SR / 60)))
def loud(path):
    import subprocess, re
    r = subprocess.run(['ffmpeg', '-v', 'info', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    I = re.findall(r'I:\s+(-?[\d.]+) LUFS', r); P = re.findall(r'Peak:\s+(-?[\d.]+) dBFS', r); return dict(lufs=float(I[-1]) if I else None, tp=float(P[-1]) if P else None)
if __name__ == '__main__':
    names = sys.argv[1:] or ['phonk', 'rage', 'drill', 'cloud']; allr = {}
    for n in names:
        info = json.load(open(f'{OUT}/{n}_rap.json')); ev = json.load(open(f'/tmp/rap/{n}.json')); y, sr = sf.read(f'/tmp/rap/{n}_dry.wav'); assert sr == SR
        r = dict(lyrics=[(l['role'], l['bar'], l['flow'], l['n'], l['text']) for l in info['lines']]); t = time.time()
        r['asr'] = wer_chunks(y, info); r['asr_wer_mean'] = float(np.mean([c['wer'] for c in r['asr']])); r['asr_small_wer_mean'] = float(np.mean([c['wer'] for c in wer_chunks(y, info, 'small')]))
        r['natural_line_wer'] = natural_wer(info); r['rhythm'] = rhythm(info, ev); r['onsets'] = detect_onsets(y, info); r['pitch'] = pitch_stats(y, info); r['hnr_clicks'] = hnr_clicks(y, info); r['loud'] = loud(f'{OUT}/rap_{n}.mp3')
        r['times'] = info['times']; r['win_s'] = info['win']; r['rtf_build_cached'] = info['times']['total_s'] / info['win']; r['measure_s'] = time.time() - t
        allr[n] = r; print(n, json.dumps({k: v for k, v in r.items() if k not in ('lyrics', 'asr', 'times')}, ensure_ascii=False, default=float)[:1800], flush=True)
        for c in r['asr']: print('   ', c['key'], round(c['wer'], 2), '|', c['ref'][:90], '|', c['hyp'][:90])
    json.dump(allr, open(f'{OUT}/measures_rap.json', 'w'), ensure_ascii=False, indent=1, default=float)
