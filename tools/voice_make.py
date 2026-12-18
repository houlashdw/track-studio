#!/usr/bin/env python3
"""Голос -> на бит локалки: сетка попадания (voice_grid) + адаптация цепочки к звучанию трека (voice_adapt) + сведение (ext_track.finish_mix).
python3 tools/voice_make.py --beat DIR --vox FILE --out DIR [--color auto|clean|mid|dirty] [--name X] [--bars-pre 2] [--dur 38]
DIR = как пишет tools/local_beat.py (beat.wav, beat_info.json, beat_events.json). FILE — сухой голос (любой формат ffmpeg). Содержимое речи не печатается и не сохраняется (только метрики)."""
import os, sys, json, argparse, shutil, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'server'))
import numpy as np, soundfile as sf, librosa
import voice_grid as VG, voice_adapt as VA
SR = VG.SR


class Win: pass


def load_beat(beat_dir, bars_pre=2, dur=38., first_v=0):
    """окно бита: от (куплет − bars_pre тактов) на dur с, по границе такта. События сдвинуты в окно"""
    w = Win(); w.dir = beat_dir; w.info = json.load(open(os.path.join(beat_dir, 'beat_info.json'))); ev = json.load(open(os.path.join(beat_dir, 'beat_events.json'))); w.bpm = float(ev['bpm']); w.bar = 240. / w.bpm
    vs = [s for s in ev['sections'] if s['name'] == 'verse'][first_v]; w.ta = max(0., vs['t0'] - bars_pre * w.bar); nb = int(dur // w.bar); w.n_bars = nb; w.tb = w.ta + nb * w.bar
    x, sr = sf.read(os.path.join(beat_dir, 'beat.wav'), always_2d=True); assert sr == SR; a = int(round(w.ta * SR)); b = min(len(x), int(round(w.tb * SR))); w.beat = x[a:b].astype(np.float32); w.tb = w.ta + len(w.beat) / SR
    f = int(.02 * SR); w.beat[:f] *= np.linspace(0, 1, f)[:, None]; f = int(1.5 * SR); w.beat[-f:] *= (np.linspace(1, 0, f) ** 1.3)[:, None]
    w.ev = {k: ([[e[0] - w.ta] + list(e[1:]) for e in v if w.ta - .05 <= e[0] <= w.tb] if k in ('kick', 'snare', 'hat', 'perc', 'lead', 'b808', 'arp', 'stab') else v) for k, v in ev.items() if k != 'fx'}
    w.sec = [(s['name'], s['t0'] - w.ta, s['t1'] - w.ta) for s in ev['sections'] if s['t1'] > w.ta and s['t0'] < w.tb]; w.t_verse = vs['t0'] - w.ta
    hk = [s for s in w.sec if s[0] == 'hook']; w.hook = (hk[0][1], min(hk[0][2], w.tb - w.ta)) if hk else None; w.n = len(w.beat)
    from ext_track import key_from_info; import rapmel as RM
    w.k0, w.md, w.mname = key_from_info(w.info); w.scale = RM.scale_for(w.mname) if w.k0 is not None else None
    return w


def fit_voice(w, x, starts=(0, 1, 2, 3), iters=0, log=print, flow=None, flow_alpha=.5, flow_pen=None, flow_wb=1.):
    """голос -> по сетке бита: -> (вокал в окне, отчёт). Старты — такты после начала куплета (выбор по DP-стоимости); отсекаем те, где голос (r<=1.3) не влезает до конца окна"""
    G = VG.slot_map(w.ev, w.bpm, 0., w.n / SR); dur = len(x) / SR; ok = [k for k in starts if w.t_verse + k * w.bar + dur * 1.3 + .5 <= w.n / SR] or [0]
    fl = None
    if flow:   # шаблоны флоу: блоки по 2 такта от начала куплета / хука (такты окна)
        fl = dict(spec=flow, alpha=flow_alpha, pen=flow_pen, wb=flow_wb, regions=dict(vb=int(round(w.t_verse / w.bar)), hook_bar=int(round(w.hook[0] / w.bar)) if w.hook else None, n_bars=int(w.n / SR // w.bar)))
    y, rep, _ = VG.run(x, G, [w.t_verse + k * w.bar for k in ok], w.n, log=log, iters=iters, flow=fl); rep['starts_bars'] = ok; return y, rep, G


def mix(w, vox, out, name, vox_mid=4.4, dip=5.0, target=-9.5, cap=3.0, **kw):   # target — LUFS микса
    import vocal_styles as VS
    os.makedirs(out, exist_ok=True); c = VS.C(); c.beat = w.beat; c.bpm = w.bpm; m = VS.mixdown(c, vox, out, name, vox_mid, dip, target, cap=cap, **kw); return m


def stage(w, y, cmode, name, out, log=print, tag='', target=-9.5, vox_mid=4.4, dip=5.0, cap=3.0, vox_peak=None, glue=False):
    """цвет -> параметры -> цепочка -> сведение. cmode: auto | clean | mid | dirty -> (отчёт)"""
    t0 = time.time(); col = VA.beat_color(w.beat, w.info, w.ev, w.bpm); c = col['c'] if cmode == 'auto' else VA.PRESETS[cmode]
    P = VA.chain_params(c, w.bpm, col['dist'], (w.info.get('dist') or {}).get('crushBits', [None])[0] if (w.info.get('dist') or {}).get('crushBits') else None)
    R = VA.apply_chain(y, P, w.bpm, w.k0, w.scale, getattr(w, 'hooks', None) or w.hook, clean_chain=glue)
    d = os.path.join(out, '_w_' + name); m = mix(w, R['vox'], d, name, vox_mid=vox_mid, dip=dip, target=target, cap=cap, vox_peak=vox_peak, glue=glue)
    shutil.copy(os.path.join(d, 'mix.mp3'), os.path.join(out, name + '.mp3')); shutil.copy(os.path.join(d, 'vox_fx.mp3'), os.path.join(out, name + '_voxstem.mp3')); shutil.copy(os.path.join(d, 'beat.mp3'), os.path.join(out, name + '_beatstem.mp3'))
    rep = dict(mode=cmode, beat_color=col['c'], used_color={k: round(v, 3) for k, v in c.items()}, raw=col['raw'], dist=col['dist'], mix=m, secs=round(time.time() - t0, 1),
               voice=VA.voice_metrics(R['dry']), voice_thd=VA.thd_proxy(R['dry'], y), params={k: (round(v, 3) if isinstance(v, float) else v) for k, v in P.items() if k != 'c'})
    np.save(os.path.join(d, 'dry.npy'), R['dry']); rep['_dir'] = d; return rep


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--beat', required=True); ap.add_argument('--vox', required=True); ap.add_argument('--out', required=True); ap.add_argument('--color', default='auto', choices=['auto', 'clean', 'mid', 'dirty'])
    ap.add_argument('--name', default='mix'); ap.add_argument('--bars-pre', type=int, default=2); ap.add_argument('--dur', type=float, default=38.); ap.add_argument('--no-fit', action='store_true')
    ap.add_argument('--flow-template', default=None, help='ID | ID1,ID2 | auto | auto:ace (пул по источнику) (tools/flow_templates.json)'); ap.add_argument('--flow-alpha', type=float, default=.5); ap.add_argument('--flow-pen', type=float, default=None); ap.add_argument('--flow-wb', type=float, default=1.); ap.add_argument('--denoise', type=float, default=7., help='постчистка после подгонки (0 = выкл)'); ap.add_argument('--fade-ms', type=float, default=12.); ap.add_argument('--save-fit', action='store_true'); a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True); w = load_beat(a.beat, a.bars_pre, a.dur); x = librosa.load(a.vox, sr=SR, mono=True)[0]; x = x / (np.abs(x).max() + 1e-9) * .8; t0 = time.time()
    y, grid, G = fit_voice(w, x, log=lambda *q: None, flow=a.flow_template, flow_alpha=a.flow_alpha); pc = None
    if a.denoise > 0:
        from auto_track import postclean; y, pc = postclean(y, SR, a.denoise, a.fade_ms)
    if a.save_fit: sf.write(os.path.join(a.out, a.name + '_fitdry.wav'), y, SR)
    rep = stage(w, y, a.color, a.name, a.out); rep['postclean'] = pc; rep['grid'] = grid; rep['total_s'] = round(time.time() - t0, 1)
    shutil.rmtree(rep.pop('_dir'), ignore_errors=True); json.dump(rep, open(os.path.join(a.out, a.name + '_report.json'), 'w'), indent=1, default=str)
    print(json.dumps(dict(flow=grid.get('flow_template'), mix=rep['mix'], color=rep['used_color'], on20_stressed=grid['planned_realized']['on20'], indep_B=grid['after']['B']['on20'], before_B=grid['before']['B']['on20'], secs=rep['total_s'])))


if __name__ == '__main__': main()
