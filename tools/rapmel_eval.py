#!/usr/bin/env python3
"""Оценка прогона rapfit/rapmel по РЕАЛЬНОМУ аудио: онсеты гласных (find_nuclei) стема голоса vs слоты/кик/снейр + listen.py (WER-транслит, F0, голос−музыка, LUFS).
python3 tools/rapmel_eval.py <out_dir> <beat_dir> <spoken_ref.txt>   -> одна JSON-строка; out_dir/eval.json"""
import sys, os, json, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw'))
import rapfit as R, rapmel as RM
d, bd, ref = sys.argv[1], sys.argv[2], sys.argv[3]
ev = json.load(open(os.path.join(bd, 'beat_events.json'))); grid = R.Grid(ev)
plan = [tuple(e) for e in json.load(open(d + '/events_syl.json'))['ev']]
dry = d + '/vox_main.wav' if os.path.exists(d + '/vox_main.wav') else d + '/vox_fit.wav'
m = RM.measure_onsets(dry, grid, plan) if os.path.exists(dry) else {}     # сухой стем после warp/питча (до цепочки)
m2 = RM.measure_onsets(d + '/vox_fx.mp3', grid, plan)   # финальный стем голоса (с дублями/цепочкой)
import numpy as np, soundfile as sf, librosa
def lib_onsets(path):   # тот же детектор, что у listen.py voice_rhythm (200–5000 Гц, flux), но допуск ±20 мс
    y, sr0 = sf.read(path, always_2d=True); y = librosa.resample(y.mean(1).astype(np.float32), orig_sr=sr0, target_sr=22050); sr = 22050; hop = 256
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop)) ** 2; fr = librosa.fft_frequencies(sr=sr, n_fft=1024); m = (fr > 200) & (fr < 5000)
    env = librosa.onset.onset_strength(S=librosa.power_to_db(S[m] + 1e-10), sr=sr, hop_length=hop)
    return librosa.onset.onset_detect(onset_envelope=env, sr=sr, hop_length=hop, units='time', wait=int(.07 * sr / hop), delta=.15)
ons = lib_onsets(d + '/vox_fx.mp3'); st_ = grid.step; sw = grid.swing * st_
gp = np.array([k * st_ + (sw if k % 2 else 0.) for k in range(int(ons.max() / st_) + 3)]); dg = np.abs(ons[:, None] - gp[None]).min(1)
hits = np.array(sorted(list(grid.ktime.values()) + list(grid.stime.values()))); dh = np.abs(ons[:, None] - hits[None]).min(1)
lib = dict(n=len(ons), grid_pm20=round(float((dg <= .02).mean()), 3), grid_pm40=round(float((dg <= .04).mean()), 3), chance_pm20=round(.04 / st_, 2), hit_pm20=round(float((dh <= .02).mean()), 3), hit_pm40=round(float((dh <= .04).mean()), 3))
subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'listen.py'), d + '/mix.mp3', '--voice', d + '/vox_fx.mp3', '--music', d + '/beat.mp3', '--text', ref, '--lang', 'ru', '--model', 'small', '--json', d + '/listen.json'], capture_output=True)
L = json.load(open(d + '/listen.json')); a = L['asr']; em = L['emotion']; vm = L['voice_vs_music']; vr = L['voice_rhythm']; lo = L['loudness']
w = R.wer_translit(open(ref, encoding='utf8').read().replace('\n', ' '), a['hyp'])
row = dict(librosa_onsets=lib, dry=m, final=m2, wer_translit=round(w, 3), wer_listen=round(a['wer'], 3), f0_range_st=em['f0_range_st'], f0_std_st=round(em['f0_std_st'], 2), loud_dyn_db=round(em['loud_dyn_db'], 1), f0_median=round(em['f0_median_hz']),
           vox_minus_music_1_4k=round(vm['voice_minus_music_1_4k_db'], 1), listen_on_grid_40=round(vr.get('on_grid_40ms', 0), 3), listen_near_hit_40=round(vr.get('near_kick_snare_40ms', 0), 3), lufs=lo['lufs'], tp=lo['true_peak'], clip=lo['clip_samples'],
           defects=L.get('defects'))
json.dump(row, open(d + '/eval.json', 'w'), ensure_ascii=False, indent=1, default=float); print(json.dumps(row, ensure_ascii=False, default=float))
