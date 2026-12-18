#!/usr/bin/env python3
"""Трек из чистого голоса (стем Lyria) + «программа»: бит, тембр, стиль обработки — всё детерминированно от сида.
python3 tools/ly_gen.py --vox vocals.mp3 --minus no_vocals.mp3 --text lines.md --out DIR --seeds 1,2,3 [--t0 10.4 --t1 46.8 --dur 50 --work DIR/w]
Сид -> (жанр-подсказка бита, тембр WORLD, стиль: hardtune | double | tape | chops). Темп бита = темп голоса (по минусу, в 85..125).
Тоника бита сдвигается (--shift у local_beat) так, чтобы высоты голоса максимально попали в лад бита; высоту голоса не двигаем (кроме тембра ±3 пт).
Конвейер: тембр (voicetune) -> бит (local_beat) -> подгонка (voice_make.fit_voice, flow auto) -> постчистка -> лёгкий тюн в лад -> стиль -> броски эха/параллельная сатурация -> pro_master.
Текст нужен только для метрики разборчивости (Whisper small ru); в вывод/репо не попадает."""
import os, sys, json, argparse, subprocess, time, difflib, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in ('tools', 'server/daw', 'server'): sys.path.insert(0, os.path.join(ROOT, p))
import numpy as np, soundfile as sf, librosa, scipy.signal as ss, pedalboard as pb
import voice_make as VM, voice_adapt as VA, voicetune as VT, local_beat as LB
SR = VM.SR
GENRES = [('rage trap', 'rage trap {b} bpm minor'), ('dark phonk', 'dark phonk {b} bpm'), ('drill', 'drill {b} bpm minor'), ('hyperpop', 'hyperpop {b} bpm minor')]
STYLES = ['hardtune', 'double', 'tape', 'chops']
LANG = ['ru']      # язык ASR/текста (--lang)
frac = lambda v: v - np.floor(v)


def pick(seed, solo=False):
    """всё от сида: жанр, стиль, тембр (низкорасходная последовательность — три соседних сида заведомо разные)"""
    u = lambda a, o=.5: frac(o + seed * a)
    g = GENRES[(seed - 1) % len(GENRES)]; st = STYLES[(seed * 3 + 1) % len(STYLES)]
    pitch = round(-3. + 5. * u(.6180339887, .13) * 2) / 2.          # -3..+2 пт, шаг .5
    form = .95 + .15 * u(.7548776662, .31)                          # .95..1.10
    while form * 2 ** (pitch / 12.) > 1.13 and pitch > -3: pitch -= .5   # «размер тракта» не уезжает в хомяка
    T = dict(pitch=pitch, formant=round(form, 3), speed=1., inton=round(.92 + .16 * u(.5698402910, .7), 2), breath=round(.1 + .35 * u(.3247179572, .2), 2),
             rasp=round(.22 * u(.8191725134, .9) ** 1.5, 2), tilt=round(-1.2 + 3. * u(.4655571, .45), 2), seed=seed)
    if solo:   # один голос: мягкий тембр, без стилей-«хора»
        pitch = round((u(.6180339887, .13) * 2 - 1) * 2) / 2. / 2.; form = round(.96 + .10 * u(.7548776662, .31), 3); st = 'solo'
        T.update(pitch=pitch, formant=form, breath=round(.1 + .2 * u(.3247179572, .2), 2), rasp=round(.1 * u(.8191725134, .9), 2))
    return dict(genre=g, style=st, timbre=T)


def load_excerpt(path, t0, t1):
    x = librosa.load(path, sr=SR, mono=True, offset=t0, duration=t1 - t0)[0]; return (x / (np.abs(x).max() + 1e-9) * .8).astype(np.float32)


def voice_bpm(minus):
    y = librosa.load(minus, sr=22050, mono=True)[0]; t = float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=22050, start_bpm=104)[0])[0])
    while t < 85: t *= 2
    while t > 125: t /= 2
    return int(round(t))


def pc_hist(x):
    f0, vf, _ = librosa.pyin(x, fmin=80, fmax=900, sr=SR, frame_length=4096, hop_length=1024); m = librosa.hz_to_midi(f0[vf]); h = np.bincount(np.round(m).astype(int) % 12, minlength=12).astype(float)
    return h / h.sum(), float(np.median(f0[vf]))


def best_shift(hist, k0, scale):
    """сдвиг тоники бита (п/т, -6..5): максимум доли высот голоса в ладу; при равенстве — тоника на сильнейшем звуке голоса"""
    best = None
    for s in range(-6, 6):
        pcs = {(k0 + s + d) % 12 for d in scale}; sc = sum(hist[p] for p in pcs) + .15 * hist[(k0 + s) % 12]
        if best is None or sc > best[0] + 1e-9: best = (sc, s)
    return best[1], best[0]


# ------------------------------------------------------------------ стили обработки (python, по мотивам v32)
def phr(y, gap=.30):
    import voice_qa as QA
    return [(a, b) for a, b in QA.phrases(y, SR, gap=gap) if b - a > int(.25 * SR)]


def fade_slice(x, f=.012):
    x = x.copy(); k = int(f * SR); k = min(k, len(x) // 2)
    if k: x[:k] *= np.linspace(0, 1, k); x[-k:] *= np.linspace(1, 0, k)
    return x


def mask(n, a, b, fade=.15):
    m = np.zeros(n, np.float32); i, j = int(a * SR), int(b * SR); m[max(i, 0):max(j, 0)] = 1.; k = int(fade * SR)
    return np.convolve(m, np.hanning(2 * k + 1) / np.hanning(2 * k + 1).sum(), 'same') if k else m


def pshift(x, st): return pb.PitchShift(semitones=st)(x[None].astype(np.float32), SR)[0]


def delayed(x, ms): k = int(ms * SR / 1000); return np.pad(x, (k, 0))[:len(x)]


def throws(y, ph, bpm, hook, level_db=-15., hook_boost=1.5):
    """эхо-броски концов фраз: последние .28 с фразы -> дилей 3/16 (только хвосты), ФВЧ 300/ФНЧ 5,5 кГц"""
    buf = np.zeros_like(y); n = len(y)
    for a, b in ph:
        k = int(.28 * SR); s = fade_slice(y[max(a, b - k):b], .02); g = hook_boost if hook and hook[0] * SR <= b <= hook[1] * SR else 1.; buf[b - len(s):b] += s * g
    x = pb.Pedalboard([pb.HighpassFilter(300), pb.LowpassFilter(5500), pb.Delay(delay_seconds=60. / bpm * .75, feedback=.38, mix=1.)])(buf[None].astype(np.float32), SR)[0]
    x = np.pad(x, (0, max(0, n - len(x))))[:n]; return x * 10 ** (level_db / 20)


def grit(y, hook, amt=.10, amt_hook=.18):
    s = pb.Pedalboard([pb.HighpassFilter(250), pb.Distortion(14)])(y[None].astype(np.float32), SR)[0]; s = s * (np.std(y) / (np.std(s) + 1e-9)); n = len(y)
    m = amt + (amt_hook - amt) * (mask(n, hook[0] - .1, hook[1], .12) if hook else 0); return s * m


def st_hardtune(y, w, seed, ph):
    z = VA.autotune_world(y, w.k0, w.scale, .95, 1.0, glide_ms=10.); det = pshift(z, .14); det2 = pshift(z, -.14)
    L = z + .22 * delayed(det, 9); R = z + .22 * delayed(det2, 13); return np.stack([L, R], 1), dict(tune=.95)


def st_double(y, w, seed, ph):
    z = VA.autotune_world(y, w.k0, w.scale, .40, 1.0); n = len(y); hk = w.hook or (0, 0); m = mask(n, hk[0] - .25, hk[1], .12)
    dbl = delayed(pshift(z, .18), 15) * 10 ** (-10 / 20) * m; dbl2 = delayed(pshift(z, -.18), 22) * 10 ** (-10 / 20) * m
    oct_ = pb.Pedalboard([pb.LowpassFilter(3800)])(pshift(z, -12)[None].astype(np.float32), SR)[0] * 10 ** (-12 / 20) * m
    return np.stack([z + dbl * 1.3 + oct_ * .7, z + dbl2 * 1.3 + oct_ * .7], 1), dict(tune=.40, dbl_db=-10, oct_db=-12)


def st_tape(y, w, seed, ph):
    z = VA.autotune_world(y, w.k0, w.scale, .35, 1.0); x = pb.Pedalboard([pb.HighpassFilter(150), pb.LowpassFilter(6200)])(z[None].astype(np.float32), SR)[0]
    d = 3; q = 2. ** 10; xl = np.round(np.clip(x[::d], -1, 1) * q) / q; x = np.interp(np.arange(len(x)) / d, np.arange(len(xl)), xl).astype(np.float32)   # ~11 кГц, 10 бит
    x = VA.wobble(x, .9, .45, .25, 5.5, seed); x = pb.Pedalboard([pb.Distortion(4), pb.LowpassFilter(6000)])(x[None], SR)[0]
    rs = np.random.RandomState(seed); hiss = ss.sosfilt(ss.butter(2, 3000, 'highpass', fs=SR, output='sos'), rs.randn(len(x))) * 10 ** (-58 / 20)
    o = .6 * x + .4 * z + hiss.astype(np.float32); return np.stack([o, o], 1), dict(tune=.35, lofi='6.2k/11bit/14.7k/wow 60%')


def st_chops(y, w, seed, ph):
    """вставки на хуке: статтер последнего слога фразы на 1/16 (октавой выше с затуханием) + реверс-свелл перед хуком"""
    z = VA.autotune_world(y, w.k0, w.scale, .45, 1.0); n = len(z); bpm = w.bpm; st16 = int(60. / bpm / 4 * SR); hk = w.hook or (0, 0); ins = np.zeros(n, np.float32); cnt = 0
    rev = np.zeros(n, np.float32)
    pre = [(a, b) for a, b in ph if b < hk[0] * SR]
    if pre and hk[0] > 0:   # свелл: реверс последней фразы до хука, подводит к первой доле хука
        a, b = pre[-1]; s = z[max(a, b - int(1.1 * SR)):b][::-1]; s = pb.Reverb(room_size=.55, damping=.5, wet_level=.5, dry_level=.5)(s[None].astype(np.float32), SR)[0]
        s = fade_slice(s * np.linspace(.2, 1, len(s)), .01); e = int(hk[0] * SR); i = max(0, e - len(s)); rev[i:e] += s[len(s) - (e - i):] * .45
    for (a, b), (a2, _) in zip(ph, ph[1:] + [(n, n)]):
        if not (hk[0] * SR <= b <= hk[1] * SR): continue
        gap = a2 - b
        if gap < st16 * 4 + int(.08 * SR): continue
        s = fade_slice(z[b - int(.17 * SR):b], .008)
        for k in range(4):
            seg = s if k % 2 == 0 else pshift(s, 12); o = b + k * st16
            if o + len(seg) < n: ins[o:o + len(seg)] += seg * 10 ** ((-6 - 3 * k) / 20)
        cnt += 1
    ins = pb.Pedalboard([pb.Reverb(room_size=.2, damping=.7, wet_level=.2, dry_level=.8)])(ins[None], SR)[0]
    return np.stack([z + ins, z + ins], 1) + rev[:, None], dict(tune=.45, chops=cnt, swell=bool(pre))


def st_solo(y, w, seed, ph):
    """один голос: лёгкий тюн в лад (.5), моно, без дублей/октав/хоруса/детюна"""
    z = VA.autotune_world(y, w.k0, w.scale, .5, 1.0, glide_ms=12.); return np.stack([z, z], 1), dict(tune=.5, solo=True)


STYLE_FN = dict(solo=st_solo, hardtune=st_hardtune, double=st_double, tape=st_tape, chops=st_chops)


# ------------------------------------------------------------------ метрики
def centroid_f0(x):
    f0, vf, _ = librosa.pyin(x, fmin=80, fmax=900, sr=SR, frame_length=4096, hop_length=1024); S = np.abs(librosa.stft(x, n_fft=2048, hop_length=1024))
    c = librosa.feature.spectral_centroid(S=S, sr=SR)[0]; k = min(len(c), len(vf)); v = vf[:k]; return float(np.median(f0[:k][v])), float(np.median(c[:k][v]))


def asr_ru(sig, sr, model='small', lang=None):
    lang = lang or LANG[0]
    import asr_meter as am
    x = librosa.resample(sig, orig_sr=sr, target_sr=SR) if sr != SR else sig; n = len(x); pos = 0; hy = []; ch = 24 * SR
    while pos < n:
        end = min(n, pos + ch)
        if n - end > 3 * SR:
            w = x[end - 5 * SR:end]; fr = np.array([np.sqrt((w[i:i + 4410] ** 2).mean()) for i in range(0, len(w) - 4410, 2205)]); end = end - 5 * SR + int(fr.argmin()) * 2205 + 2205
        seg = x[pos:end]
        if np.sqrt((seg ** 2).mean()) > 1e-4: hy.append(am.transcribe(seg, SR, lang, model))
        pos = end
    return ' '.join(h for h in hy if h)


def recall(ref, hyp):
    import asr_meter as am; lg = LANG[0]
    rw, hw = am.canon(ref, lg).split(), am.canon(hyp, lg).split(); pool = list(hw); hit = 0
    for w_ in rw:
        c = difflib.get_close_matches(w_, pool, 1, .75)
        if c: hit += 1; pool.remove(c[0])
    return hit / max(1, len(rw)), am.wer(ref, hyp, lg)


def ref_from_text(path, hyp_orig):
    """строки md (без [[..]]/[:]), непрерывный диапазон, лучше всего совпавший с расшифровкой исходного куска (F1 по словам)"""
    import asr_meter as am
    L = [re.sub(r'\[[^\]]*\]', ' ', l).strip() for l in open(path, encoding='utf-8').read().splitlines()]; L = [l for l in L if l]
    hw = am.canon(hyp_orig, LANG[0]).split(); best = (0, '', None)
    for i in range(len(L)):
        for j in range(i + 3, min(len(L), i + 40) + 1):
            rw = am.canon(' '.join(L[i:j]), LANG[0]).split(); pool = list(hw); hit = 0
            for w_ in rw:
                c = difflib.get_close_matches(w_, pool, 1, .75)
                if c: hit += 1; pool.remove(c[0])
            p, r = hit / max(1, len(hw)), hit / max(1, len(rw)); f = 2 * p * r / max(p + r, 1e-9)
            if f > best[0]: best = (f, ' '.join(L[i:j]), (i, j))
    return best


def sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--vox', required=True); ap.add_argument('--minus'); ap.add_argument('--mix', help='полный микс для сравнения «микс как голос»'); ap.add_argument('--text'); ap.add_argument('--out', required=True)
    ap.add_argument('--seeds', default='1,2,3'); ap.add_argument('--t0', type=float, default=10.4); ap.add_argument('--t1', type=float, default=46.8); ap.add_argument('--dur', type=float, default=50.)
    ap.add_argument('--bpm', type=int, default=0); ap.add_argument('--work', default=None); ap.add_argument('--no-asr', action='store_true'); ap.add_argument('--density', action='store_true', help='плотность бита из метрик голоса (den-опция движка + слова)'); ap.add_argument('--name', default='gen')
    ap.add_argument('--solo', action='store_true', help='один голос без дублей/октав/хора/хоруса/шиммера (тембр мягко от сида)'); ap.add_argument('--lang', default='ru'); ap.add_argument('--flow', default='auto', help='auto | auto:ace | ID,ID (voice_grid)'); ap.add_argument('--flow-alpha', type=float, default=.5); ap.add_argument('--flow-pen', type=float, default=None); ap.add_argument('--flow-wb', type=float, default=1.); a = ap.parse_args(); LANG[0] = a.lang
    os.makedirs(a.out, exist_ok=True); W = a.work or os.path.join(a.out, 'w'); os.makedirs(W, exist_ok=True); log = lambda *q: print(*q, flush=True)
    x0 = load_excerpt(a.vox, a.t0, a.t1); bpm = a.bpm or voice_bpm(a.minus); hist0, f0m = pc_hist(x0); log('bpm', bpm, 'f0 med', round(f0m, 1))
    ref = None
    if a.text and not a.no_asr:
        hy0 = asr_ru(x0, SR); f, ref, rng_ = ref_from_text(a.text, hy0); r0 = recall(ref, hy0); log('ref lines', rng_, 'F1 %.2f' % f, 'orig recall %.2f wer %.2f' % r0)
        json.dump(dict(rng=rng_, f1=f, orig_recall=r0), open(os.path.join(W, 'ref_info.json'), 'w'))
    allrep = []
    for seed in [int(s) for s in a.seeds.split(',')]:
        t_0 = time.time(); P = pick(seed, a.solo); T = P['timbre']; name = '%s_%d' % (a.name, seed); d = os.path.join(W, name); os.makedirs(d, exist_ok=True)
        prompt = P['genre'][1].format(b=bpm); den = None
        if a.density:
            import ly_density as LD
            vm0 = LD.voice_metrics(x0, bpm, 0.); den, extra = LD.den_for(vm0, P['genre'][0]); prompt += extra; log('voice', vm0, 'den', json.dumps(den))
        xt = VT.tune(x0, SR, **{k: T[k] for k in ('pitch', 'formant', 'speed', 'inton', 'breath', 'rasp', 'tilt', 'seed')}); xt = (xt / (np.abs(xt).max() + 1e-9) * .8).astype(np.float32)
        sf.write(os.path.join(d, 'timbre.wav'), xt, SR)
        hist = np.roll(hist0, int(round(T['pitch'])) % 12)      # высоты голоса после сдвига тембра
        LB.render(d, prompt, seed, 0, 'b0', den); i0 = json.load(open(os.path.join(d, 'b0_info.json')))
        from ext_track import key_from_info; import rapmel as RM
        k0, md, mname = key_from_info(i0); scale = RM.scale_for(mname); shift, cov = best_shift(hist, k0, scale)
        if shift: LB.render(d, prompt, seed, shift, 'beat', den)
        else: os.replace(os.path.join(d, 'b0.wav'), os.path.join(d, 'beat.wav')); os.replace(os.path.join(d, 'b0_info.json'), os.path.join(d, 'beat_info.json')); os.replace(os.path.join(d, 'b0_events.json'), os.path.join(d, 'beat_events.json'))
        info = json.load(open(os.path.join(d, 'beat_info.json'))); kk, _, mn2 = key_from_info(info)
        w = VM.load_beat(d, 2, a.dur); y, grid, G = VM.fit_voice(w, xt, log=lambda *q: None, flow=a.flow, flow_alpha=a.flow_alpha, flow_pen=a.flow_pen, flow_wb=a.flow_wb)
        from auto_track import postclean; y, pc = postclean(y, SR, 7., 12.)
        ph = phr(y); fitf0, fitc = centroid_f0(y)
        z, sinfo = STYLE_FN[P['style']](y, w, seed, ph)
        mono = z.mean(1); hk = w.hook
        extra = throws(mono, ph, w.bpm, hk) + grit(mono, hk); z = z + extra[:, None]
        z = np.pad(z, ((0, max(0, w.n - len(z))), (0, 0)))[:w.n]; vp = os.path.join(d, 'voice_styled.wav'); sf.write(vp, z, SR, subtype='PCM_24')
        out = os.path.join(a.out, name + '.mp3')
        for dip in (4.5, 7., 9.5):    # голос−бит 1–4 кГц < 4 дБ (бит со средами/хрустом) — глубже провал бита под голосом
            r = sh([sys.executable, os.path.join(ROOT, 'tools', 'pro_master.py'), '--beat', d, '--voice', vp, '--out', out, '--dur', str(a.dur), '--stems', os.path.join(d, 'stems'), '--dip', str(dip)] + (['--solo'] if a.solo else []))
            if r.returncode: log(r.stderr[-800:]); raise SystemExit(1)
            pm = json.load(open(out + '.json'))
            if pm['mid_1_4k_db'] >= 4. or not a.density: break
        pm['dip'] = dip; vst, _ = sf.read(os.path.join(d, 'stems', 'vox.wav')); vst = vst.mean(1); vf0, vc = centroid_f0(vst.astype(np.float32))
        rep = dict(seed=seed, genre=P['genre'][0], prompt=prompt, den=den, bpm=w.bpm, key=dict(beat_k0=k0, mode=mn2, shift=shift, voice_in_scale=round(cov, 3), line=info['line'][:90]), style=P['style'], style_info=sinfo, timbre=T,
                   fit=dict(r=grid.get('r'), t_first=grid.get('t_first'), syl=grid.get('syl'), flow=grid.get('flow_template') or grid.get('flow'), stretch=grid.get('stretch'),
                            on20_before=grid['before']['B']['on20'], on20_after=grid['after']['B']['on20'], on40_before=grid['before']['B']['on40'], on40_after=grid['after']['B']['on40'], planned_on20=grid['planned_realized']['on20']),
                   postclean=pc, master=pm, voice_f0_med=round(vf0, 1), voice_centroid=round(vc, 0), fit_f0_med=round(fitf0, 1), secs=round(time.time() - t_0, 1))
        if ref:
            fin, _ = sf.read(out); h = asr_ru(fin.mean(1) if fin.ndim > 1 else fin, SR); rc, wr = recall(ref, h); rep['asr_mix'] = dict(recall=round(rc, 3), wer=round(wr, 3)); rep['asr_voice_solo'] = dict(recall=round(recall(ref, asr_ru(vst.astype(np.float32), SR))[0], 3))
            if seed == int(a.seeds.split(',')[0]): rep['asr_orig'] = dict(recall=round(recall(ref, asr_ru(x0, SR))[0], 3))
        json.dump(rep, open(os.path.join(W, name + '_report.json'), 'w'), indent=1, default=str); allrep.append(rep); log(json.dumps(rep, default=str)[:1500])
    json.dump(allrep, open(os.path.join(W, 'all_report.json'), 'w'), indent=1, default=str)


if __name__ == '__main__': main()
