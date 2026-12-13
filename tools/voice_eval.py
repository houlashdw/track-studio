#!/usr/bin/env python3
"""Проверка адаптации и сетки на нескольких битах одним голосом: python3 tools/voice_eval.py --vox FILE --out DIR --beats lofi=DIR,phonk=DIR,... [--presets phonk]
Для каждого бита: сетка (до/после, независимо), микс auto, контрольный микс «mid» (одна и та же цепочка на всех), listen.py по каждому, затем корреляции бит<->голос по битам."""
import os, sys, json, argparse, subprocess, shutil, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'server'))
import numpy as np, librosa, voice_make as VM, voice_adapt as VA, ext_track
SR = VM.SR


def listen(out, name):
    j = os.path.join(out, name + '_listen.json')
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'listen.py'), os.path.join(out, name + '.mp3'), '--voice', os.path.join(out, name + '_voxstem.mp3'), '--music', os.path.join(out, name + '_beatstem.mp3'), '--no-asr', '--json', j], capture_output=True)
    d = json.load(open(j)); return dict(lufs=d['loudness']['lufs'], tp=d['loudness']['true_peak'], clip=d['loudness']['clip_samples'], clicks=d['defects']['clicks'], v_m_1_4k=d['voice_vs_music']['voice_minus_music_1_4k_db'], tp_mp3=round(ext_track.true_peak(os.path.join(out, name + '.mp3')), 2))


def corr(a, b):
    a, b = np.array(a, float), np.array(b, float)
    if len(a) < 3 or a.std() < 1e-9 or b.std() < 1e-9: return None, None
    from scipy.stats import spearmanr
    return round(float(np.corrcoef(a, b)[0, 1]), 2), round(float(spearmanr(a, b)[0]), 2)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--vox', required=True); ap.add_argument('--out', required=True); ap.add_argument('--beats', required=True); ap.add_argument('--presets', default=''); ap.add_argument('--flow-template', default=None); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True); x = librosa.load(a.vox, sr=SR, mono=True)[0]; x = x / (np.abs(x).max() + 1e-9) * .8; R = {}
    for item in a.beats.split(','):
        nm, d = item.split('='); t0 = time.time(); w = VM.load_beat(d); y, grid, G = VM.fit_voice(w, x, log=lambda *q: None, flow=a.flow_template); r = dict(grid=grid)
        for mode, name in (('auto', nm), ('mid', nm + '_ctrl_mid')):
            rep = VM.stage(w, y, mode, name, a.out); shutil.rmtree(rep.pop('_dir'), ignore_errors=True); rep['listen'] = listen(a.out, name); r[mode] = rep
        if a.presets and (a.presets == 'all' or nm in a.presets.split(',')):
            for p in ('clean', 'mid', 'dirty'):
                name = nm + '_p_' + p; rep = VM.stage(w, y, p, name, a.out); shutil.rmtree(rep.pop('_dir'), ignore_errors=True); rep['listen'] = listen(a.out, name); r['p_' + p] = rep
        R[nm] = r; print(nm, 'ok %.0f s' % (time.time() - t0), flush=True)
    names = list(R); S = {}
    for mode in ('auto', 'mid'):
        bm = lambda k: [R[n][mode]['raw'][k] for n in names]; vm = lambda k: [R[n][mode]['voice'][k] for n in names]
        S[mode] = dict(centroid=corr(np.log2(bm('centroid')), np.log2(vm('centroid'))), tilt=corr(bm('tilt'), vm('tilt')), hf5_10=corr(bm('hf5_10'), vm('hf5_10')), hf3_10=corr(bm('hf3_10'), vm('hf3_10')), crest=corr(bm('crest'), vm('crest')),
                       dirt_proxy=corr(bm('dirt_proxy'), vm('dirt_proxy')), dirt_color_vs_added_hf=corr([R[n][mode]['beat_color']['dirt'] for n in names], [R[n][mode]['voice_thd']['d_hf3_10'] for n in names]),
                       dirt_color_vs_crest_drop=corr([R[n][mode]['beat_color']['dirt'] for n in names], [R[n][mode]['voice_thd']['d_crest'] for n in names]),
                       bright_vs_voice_centroid=corr([R[n][mode]['beat_color']['bright'] for n in names], np.log2(vm('centroid'))),
                       mean_abs_centroid_oct=round(float(np.mean([abs(np.log2(R[n][mode]['voice']['centroid'] / R[n][mode]['raw']['centroid'])) for n in names])), 2), mean_abs_tilt_db=round(float(np.mean([abs(R[n][mode]['voice']['tilt'] - R[n][mode]['raw']['tilt']) for n in names])), 2),
                       mean_abs_hf5_10_db=round(float(np.mean([abs(R[n][mode]['voice']['hf5_10'] - R[n][mode]['raw']['hf5_10']) for n in names])), 2),
                       values={n: dict(beat=dict(centroid=R[n][mode]['raw']['centroid'], tilt=R[n][mode]['raw']['tilt'], hf5_10=R[n][mode]['raw']['hf5_10'], crest=R[n][mode]['raw']['crest'], dirt=R[n][mode]['beat_color']['dirt']),
                                           voice=dict(centroid=R[n][mode]['voice']['centroid'], tilt=R[n][mode]['voice']['tilt'], hf5_10=R[n][mode]['voice']['hf5_10'], crest=R[n][mode]['voice']['crest'], thd=R[n][mode]['voice_thd'])) for n in names})
    out = dict(beats=names, summary=S, per=R); json.dump(out, open(os.path.join(a.out, 'eval.json'), 'w'), indent=1, default=str)
    print(json.dumps({m: {k: v for k, v in S[m].items() if k != 'values'} for m in S}, indent=0))
    for n in names:
        g = R[n]['grid']; print(n, 'r', g['r'], 'flow', g['flow'], 'до B on20', g['before']['B']['on20'], '-> после', g['after']['B']['on20'], '/ планн.ударные', g['planned_realized']['on20'], '| растяжка', g['stretch']['word_max'], g['stretch']['run_max'], g['stretch']['phrase_max'], '| HNR', g['quality_before']['hnr_db'], g['quality_after']['hnr_db'], '| listen', R[n]['auto']['listen'])


if __name__ == '__main__': main()
