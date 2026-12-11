#!/usr/bin/env python3
"""rapfit CLI: озвученные строки -> посадка слогов на сетку бита -> сведение (ext_track.finish_mix) -> mp3 + стемы.
python3 tools/rapfit_cli.py --beat <dir с beat.wav, beat_info.json, beat_events.json> --pick pick.json --song song.json --out <dir> [--tune .35] [--double -10] [--no-double]
pick.json: {"L1": {"file": "...mp3|wav", "text": "что произнесено", "align": "путь к json ElevenLabs (или нет)"}, ...}
song.json: {"verse": ["L1",...], "hook": ["L6","L6","L7","L7"]}   (секции verse/hook в порядке бита; вторая секция того же имени = повтор раскладки первой)
Тексты песни в репозиторий не кладём: pick/song/lines живут только в /tmp."""
import os, sys, json, shutil, argparse, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'server'))
import numpy as np, soundfile as sf
import rapfit as R, ext_track, track, rapmel as RM


def fit(a, log=print):
    out = a.out; os.makedirs(out, exist_ok=True); W = lambda n: os.path.join(out, n)
    ev = json.load(open(os.path.join(a.beat, 'beat_events.json'))); bi = json.load(open(os.path.join(a.beat, 'beat_info.json')))
    grid = R.Grid(ev); song = json.load(open(a.song)); pick = json.load(open(a.pick)); bpm = grid.bpm
    shutil.copy(os.path.join(a.beat, 'beat.wav'), W('beat.wav')); bdur = track.wav_dur(W('beat.wav'))
    an = {}
    for lid, p in pick.items():
        al = json.load(open(p['align']))['alignment'] if p.get('align') else None
        an[lid] = R.analyze(p['file'], p['text'], al)
        log('  %s: слогов %d, пиков %d, синтетических %d, %.2f с' % (lid, an[lid]['n_text'], an[lid]['n_peaks'], an[lid]['n_synth'], an[lid]['dur']))
    sty = dict(RM.STYLES[a.style]) if a.style else {}
    for kv in filter(None, a.set.split(';')):   # переопределение полей стиля для опытов: --set 'dbl_db=-9;dist=0'
        k_, v_ = kv.split('='); sty[k_] = json.loads(v_)
    if a.tune_verse is None: a.tune_verse = sty.get('tune_verse', .25)
    if a.tune_hook is None: a.tune_hook = sty.get('tune_hook', .35)
    plan = []; first = {}; cache = {}; flows = RM.flow_for(bi.get('line', '')) if a.mel else None
    if a.mel and sty.get('flow'): flows = tuple(sty['flow'])
    if a.mel and a.flow: flows = tuple(a.flow.split(','))
    if a.mel: R.SWING_ON = True; log('  поток: куплет %s, хук %s, swing бита %.2f шага' % (flows[0], flows[1], grid.swing))
    for name, t0, t1 in grid.sections:
        if name not in song: continue
        if name in first:   # повтор секции: та же раскладка со сдвигом по тактам
            d = int(round((t0 - first[name][1]) / grid.bar))
            items = [dict(it, bar=it['bar'] + d, slots=[s + 16 * d for s in it['slots']]) for it in first[name][0]]
        else:
            lines = [(i, an[i]['syl']) for i in song[name]]
            if a.mel and name != 'hook' and sty.get('flow_cycle'):   # V3: свой поток на каждую строку куплета
                fl = [sty['flow_cycle'][k % len(sty['flow_cycle'])] for k in range(len(lines))]; pf = [RM.make_pref(f) for f in fl]
            else:
                fl = [sty.get('hook_flow', flows[1]) if name == 'hook' else flows[0]] * len(lines) if a.mel else [None] * len(lines)
                pf = RM.make_pref(fl[0]) if a.mel else None
            items = R.plan_fixed(lines, grid, t0, pref=pf) if name == 'hook' else R.plan_section(lines, grid, t0, t1, cache, pref=pf, gap_pen=sty.get('gap_pen', .8))
            for k, it in enumerate(items): it['flow'] = fl[k]
            if a.mel and sty.get('offshift') and name != 'hook':   # оффбит: нечётные строки сдвигаются на 8-ю, если не налезают на следующую
                lim = int(round(t1 / grid.step))
                for k, it in enumerate(items):
                    nx = items[k + 1]['slots'][0] if k + 1 < len(items) else lim
                    if k % 2 == 1 and max(it['slots']) + 2 < nx - 1: it['slots'] = [s_ + 2 for s_ in it['slots']]
            if a.mel and sty.get('flow_cycle') and name != 'hook':   # триоли: дробные слоты (+⅓/−⅓ шага)
                for it in items:
                    if it.get('flow') == 'triplet': it['slots'] = RM.triplet_slots(it['slots'])
            first[name] = (items, t0)
        plan.append(dict(name=name, t0=t0, items=items))
        log('  секция %s @%.1f: %s' % (name, t0, [(i['id'], i['bar'], i['B'], round(i['cost'], 1)) for i in items]))
    dbl_on = a.double is not None and not a.no_double
    k0, md, mname = ext_track.key_from_info(bi)
    if a.mel:
        vox, evs, minfo = RM.build_vox_mel(plan, an, grid, bdur, out, k0, RM.scale_for(mname), bpm, a.tune_verse, a.tune_hook, seed=a.seed, dbl_hook=not a.no_double, log=log, throws=not a.no_throws, style=sty); log('  ад-либов: %d' % minfo.get('adlibs', 0)); dbl = np.zeros(1); rat = [1.0]
        json.dump(dict(ev=evs), open(W('events_syl.json'), 'w'))
    else:
        vox, dbl, evs, rat = R.build_vox(plan, an, grid, bdur, out, double=(lambda s: s) if dbl_on else None)
        json.dump(dict(ev=evs), open(W('events_syl.json'), 'w'))
    sf.write(W('vox_fit.wav'), vox, R.SR, subtype='PCM_24')
    m = R.hit_metrics(evs, grid); log('  попадание: %s' % json.dumps({k: round(v, 3) if isinstance(v, float) else v for k, v in m.items()}))
    v = vox
    if a.mel:
        a.tune = 0; dbl_on = False
    if a.tune > 0 and k0 is not None:
        r = track.autotune(W('vox_fit.wav'), W('vox_t.wav'), k0, md, a.tune)
        if r: v, _ = sf.read(W('vox_t.wav')); log('  автотюн %s %s силой %.2f: %s' % (track.NOTE[k0], md, a.tune, r))
        else: log('  автотюн: мало нот — пропущен')
    if dbl_on and dbl.any():
        sf.write(W('dbl_raw.wav'), dbl, R.SR, subtype='PCM_24')
        subprocess.run(['rubberband', '-q', '-p', '-12', '-F', W('dbl_raw.wav'), W('dbl.wav')], check=True, capture_output=True)
        d, _ = sf.read(W('dbl.wav')); n = min(len(v), len(d)); v = v[:n] + d[:n] * 10 ** (a.double / 20)
        log('  дубль хука: октава ниже, %+.0f дБ' % a.double)
    sf.write(W('vox.wav'), np.asarray(v, np.float32), R.SR, subtype='PCM_24')
    if a.mel and sty.get('stopbeat'):   # стоп бита перед хуком: тишина stopbeat секунд до первой доли хука (голос и его эхо-бросок звучат поверх)
        bx, bsr = sf.read(W('beat.wav'), always_2d=True); bx = bx.copy()
        for nm, t0_, t1_ in grid.sections:
            if nm == 'hook':
                i1 = int(t0_ * bsr); i0 = i1 - int(sty['stopbeat'] * bsr); f = int(.006 * bsr); g_ = np.ones(len(bx)); g_[i0:i1] = 0.; g_[i0 - f:i0] = np.linspace(1, 0, f); g_[i1 - f:i1] = np.minimum(g_[i1 - f:i1], 0.); g_[i1:i1 + f] = np.linspace(0, 1, f); bx *= g_[:, None]
        sf.write(W('beat.wav'), bx, bsr, subtype='PCM_24'); log('  стоп бита перед хуком: %.2f с' % sty['stopbeat'])
    vv, g = ext_track.finish_mix(W, bpm, bdur, a.target, a.want, vox_mid=a.mid, log=log, chain=((lambda i_, o_, b_: RM.rap_chain(i_, o_, b_, style=sty, line=bi.get('line'))) if a.mel else ext_track.speech_chain), dip=a.dip, dip_stem=True, cap=a.cap, tp_max=-1.0)
    rep = dict(beat=dict(bpm=bpm, line=bi.get('line')), hit=m, stretch_median=float(np.median(rat)), stretch_p10_p90=[float(np.percentile(rat, 10)), float(np.percentile(rat, 90))], fader=round(vv, 1), master_gain=round(g, 1),
               loud=round(track.lufs(W('mix.mp3')), 1), plan=[dict(name=s['name'], items=[dict(id=i['id'], bar=i['bar'], B=i['B'], rb=i['rb'], cost=i['cost']) for i in s['items']]) for s in plan],
               synth={k: v_['n_synth'] for k, v_ in an.items()})
    json.dump(rep, open(W('report.json'), 'w'), ensure_ascii=False, indent=1); return rep


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', required=True); ap.add_argument('--pick', required=True); ap.add_argument('--song', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--tune', type=float, default=.35); ap.add_argument('--double', type=float, default=None, help='дубль хука на октаву ниже, дБ (по умолчанию выключен: Whisper хуже читает хуки с дублем)'); ap.add_argument('--no-double', action='store_true')
    ap.add_argument('--mel', action='store_true', help='мелодичный рэп: гласные на слоты, нота на слог (WORLD), дубли, броски'); ap.add_argument('--tune-verse', type=float, default=None); ap.add_argument('--tune-hook', type=float, default=None); ap.add_argument('--set', default=''); ap.add_argument('--style', default='', help='версия rapmel: v1 напев / v2 агрессия / v3 флоу / v4 чище'); ap.add_argument('--flow', default=''); ap.add_argument('--no-throws', action='store_true'); ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--target', type=float, default=-9.3); ap.add_argument('--want', type=float, default=-3.0); ap.add_argument('--mid', type=float, default=None); ap.add_argument('--dip', type=float, default=7.0); ap.add_argument('--cap', type=float, default=3.0)
    a = ap.parse_args(); rep = fit(a); print(json.dumps({k: rep[k] for k in ('hit', 'stretch_median', 'stretch_p10_p90', 'fader', 'loud')}, ensure_ascii=False))
