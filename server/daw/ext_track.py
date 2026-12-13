"""Трек с внешним битом (режим ktrack localbeat): бит рисует локальный движок (app/index.html, headless Chrome), голос поёт ACE, сведение — ffmpeg (без Reaper).
make_track_ext(render, genre, seed, work, sing, ...) → (mp3_bytes, info). render(shift) → (wav_path, info_бита); shift — транспозиция БИТА в полутонах (голос не сдвигаем: «хомяк»).
Шаги: бит → ACE поёт под него (дубли, отбор voxpick) → созвучие с аккордами (chord_fix) → бит перерисован в новой тональности → мягкий автотюн → «карман» сетки →
цепочка голоса (ffmpeg) + дип средних частот бита под голосом → громкость и потолок."""
import os, re, json, time, shutil, subprocess
import numpy as np, soundfile as sf, librosa
import track, voxprep

NOTES = {'C': 0, 'C#': 1, 'D': 2, 'D#': 3, 'E': 4, 'F': 5, 'F#': 6, 'G': 7, 'G#': 8, 'A': 9, 'A#': 10, 'B': 11}


def key_from_info(info):
    """тоника и лад из строки трека движка: «seed 12 · A# гарм. минор ±2 · …»"""
    m = re.search(r'·\s*([A-G]#?)\s+([^·]*?)\s*(?:±\d+)?\s*·', info.get('line', ''))
    k = NOTES.get(m.group(1)) if m else None; mode = m.group(2).lower() if m else ''
    md = 'major' if ('мажор' in mode and 'минор' not in mode) or 'лидий' in mode or 'миксолид' in mode else 'minor'
    return k, md, mode


def vox_chain(inp, out, bpm, bright=0.0):
    """цепочка голоса: ФВЧ, чистка низ-середины, компрессор, присутствие/воздух, короткая комната + эхо на 3/16 (хвосты)"""
    d = 60000 / bpm * .75
    af = ('highpass=f=150,equalizer=f=320:t=q:w=1.1:g=-2.5,acompressor=threshold=-24dB:ratio=3:attack=6:release=90:makeup=4,'
          'equalizer=f=3000:t=q:w=1:g=%.1f,equalizer=f=9000:t=q:w=.8:g=%.1f,lowpass=f=14000,aecho=0.9:0.85:38|%.0f:0.13|0.18,alimiter=limit=0.9:level=disabled' % (3.5 + bright, 1.5 + bright, d))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', inp, '-af', af, '-ac', '2', '-c:a', 'pcm_s24le', out], check=True)


def speech_chain(inp, out, bpm):
    """цепочка для речитатива (rapfit): речь теплее и тише в 1–4 кГц, чем пение ACE: ФВЧ, чистка 320/600 Гц, компрессор 4:1, присутствие 2,6/4,2 кГц, мягкое насыщение (гармоники в 1–4 кГц), воздух, короткая комната + эхо 3/16"""
    d = 60000 / bpm * .75
    af = ('highpass=f=150,equalizer=f=320:t=q:w=1.1:g=-3,equalizer=f=600:t=q:w=1:g=-2,acompressor=threshold=-26dB:ratio=4:attack=5:release=80:makeup=5,'
          'equalizer=f=2600:t=q:w=.9:g=4,asoftclip=type=tanh:param=1.6,equalizer=f=4200:t=q:w=1:g=3,equalizer=f=9000:t=q:w=.8:g=2,lowpass=f=15000,aecho=0.9:0.85:38|%.0f:0.12|0.16,alimiter=limit=0.9:level=disabled' % d)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', inp, '-af', af, '-ac', '2', '-c:a', 'pcm_s24le', out], check=True)


def mix_down(beat, vox, out_wav, vgain_db, dip=3.5, log=print, beat_out=None):
    """бит с провалом 1–4 кГц под голосом (огибающая голоса → усиление средней полосы бита) + голос; выход — WAV без мастера"""
    from scipy.signal import butter, sosfiltfilt
    b, sr = sf.read(beat, always_2d=True); v, sv = sf.read(vox, always_2d=True); assert sr == sv; n = min(len(b), len(v)); b, v = b[:n], v[:n] * 10 ** (vgain_db / 20)
    m = v.mean(1); H = int(.01 * sr); k = n // H; r = np.sqrt((m[:k * H].reshape(k, H) ** 2).mean(1) + 1e-12)
    on = np.clip((20 * np.log10(r) + 36) / 12, 0, 1)   # 0 при тишине (< −36 дБ), 1 при голосе (> −24 дБ)
    env = np.zeros(k); a_att, a_rel = 1 - np.exp(-H / sr / .012), 1 - np.exp(-H / sr / .22)   # атака 12 мс, спад 220 мс
    for i in range(k): env[i] = env[i - 1] + (a_att if on[i] > env[i - 1] else a_rel) * (on[i] - env[i - 1]) if i else on[0]
    g = 10 ** (-dip * env / 20); g = np.interp(np.arange(n), (np.arange(k) + .5) * H, g)
    sos = butter(2, [1000, 4000], 'bandpass', fs=sr, output='sos'); mid = sosfiltfilt(sos, b, axis=0)
    bd = b - mid + mid * g[:, None]; mixd = (bd + v).astype(np.float32); sf.write(out_wav, mixd, sr, subtype='PCM_24')
    if beat_out: sf.write(beat_out, bd.astype(np.float32), sr, subtype='PCM_24')   # бит как он стоит в миксе (с провалом под голосом)
    return float(np.mean(g))


def band_gain(beat, vox, want=4.0, lo=1000, hi=4000, sr=22050):
    """усиление голоса так, чтобы медиана (голос − бит) в 1–4 кГц по звучащим кадрам была want дБ — та же мера, что у tools/listen.py (разборчивость решает средняя полоса, не общая громкость)"""
    def band(x, f1, f2):
        S = np.abs(librosa.stft(x, n_fft=2048, hop_length=1024)) ** 2; fr = librosa.fft_frequencies(sr=sr, n_fft=2048); m = (fr >= f1) & (fr < f2); return 10 * np.log10(S[m].sum(0) + 1e-12)
    xb = librosa.load(beat, sr=sr, mono=True)[0]; xv = librosa.load(vox, sr=sr, mono=True)[0]; n = min(len(xb), len(xv)); xb, xv = xb[:n], xv[:n]
    vb, mb, vf = band(xv, lo, hi), band(xb, lo, hi), band(xv, 80, 12000); act = vf > np.percentile(vf, 95) - 35
    return float(want - np.median((vb - mb)[act]))


def _peak(p):
    x, _ = sf.read(p, always_2d=True); return float(20 * np.log10(np.abs(x).max() + 1e-9))


def true_peak(path):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    i = r.rfind('Peak:'); return float(r[i + 5:].split('dBFS')[0])


GLUE = 'highpass=f=25,acompressor=threshold=-12dB:ratio=1.4:attack=40:release=250:makeup=1,'   # лёгкая склейка мастера (до замера громкости; по умолчанию выкл)
LAST = {}


def _lufs_after_glue(inp):
    t = inp + '.glue.wav'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', inp, '-af', GLUE.rstrip(','), '-c:a', 'pcm_f32le', t], check=True); v = track.lufs(t); os.remove(t); return v


def master(inp, out_mp3, target, dur, bpm, ceil=0.89, glue=False):
    """громкость и потолок: замер, усиление, лимитер на 4× сэмплрейте (истинный пик), фейды"""
    g = target - track.lufs(inp) if not glue else target - _lufs_after_glue(inp)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', inp, '-af', (GLUE if glue else '') + 'aresample=176400,volume=%.2fdB,alimiter=limit=%.3f:attack=1:release=80:level=disabled,aresample=44100,alimiter=limit=%.3f:attack=0.5:release=50:level=disabled,afade=t=in:d=0.05,afade=t=out:st=%.2f:d=%.2f' % (g, ceil - .01, ceil, max(0, dur - 2.0), 2.0), '-b:a', '192k', out_mp3], check=True)
    return g


def finish_mix(W, bpm, bdur, target=-9.5, want=-3.0, vox_mid=None, bright=0.0, dip=3.5, log=print, chain=None, dip_stem=False, cap=3.0, tp_max=None, vox_peak=None, glue=False):
    """общее сведение (используют make_track_ext и tools/rapfit): W(имя) -> путь; нужны beat.wav и vox.wav (голос в тональности/сетке бита). Пишет vox_fx.wav, mix.wav, mix.mp3, vox_fx.mp3, beat.mp3.
    Голос: цепочка (vox_chain или chain(inp,out,bpm)), уровень по 1–4 кГц (band_gain, TS_VOX_MID/vox_mid) не шире fader. dip_stem=True: уровень меряем против бита С провалом (как в миксе),
    стем бита пишем с провалом (сумма стемов = микс), голос ≤ fader+cap дБ. -> (уровень голоса дБ, усиление мастера дБ)"""
    (chain or vox_chain)(W('vox.wav'), W('vox_fx.wav'), bpm) if chain else vox_chain(W('vox.wav'), W('vox_fx.wav'), bpm, bright); vf = track.fader(W('beat.wav'), W('vox_fx.wav'), want + 3)
    want_mid = float(os.environ.get('TS_VOX_MID', '5.5')) if vox_mid is None else vox_mid; bsrc = W('beat.wav')
    if dip_stem:
        mix_down(W('beat.wav'), W('vox_fx.wav'), W('mix.wav'), vf + cap, dip, beat_out=W('beat_dip.wav')); bsrc = W('beat_dip.wav')
    vb = band_gain(bsrc, W('vox_fx.wav'), want_mid); vv = min(vf + cap, vb) if dip_stem else min(vf, vb)
    log('  уровень голоса: широкополосно %+.1f дБ, по 1–4 кГц %+.1f дБ → %+.1f' % (vf, vb, vv))
    mix_down(W('beat.wav'), W('vox_fx.wav'), W('mix.wav'), vv, dip, beat_out=W('beat_dip.wav') if dip_stem else None); g = master(W('mix.wav'), W('mix.mp3'), target, bdur, bpm, glue=glue)
    for _ in range(3 if vox_peak is not None else 0):   # голосовой лимитер: пик голоса на входе мастер-лимитера не выше vox_peak dBFS (иначе лимитер давит и бит)
        pk = _peak(W('vox_fx.wav')) + vv + g; LAST['vox_peak'] = round(pk, 1)
        if pk <= vox_peak + .3: break
        lim = 10 ** ((vox_peak - vv - g) / 20); t = W('vox_fx.wav') + '.l.wav'; subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', W('vox_fx.wav'), '-af', 'alimiter=limit=%.4f:attack=3:release=60:level=disabled' % min(1., max(.0625, lim)), '-c:a', 'pcm_s24le', t], check=True); os.replace(t, W('vox_fx.wav'))
        vb = band_gain(bsrc, W('vox_fx.wav'), want_mid); vv = min(vf + cap, vb) if dip_stem else min(vf, vb); mix_down(W('beat.wav'), W('vox_fx.wav'), W('mix.wav'), vv, dip, beat_out=W('beat_dip.wav') if dip_stem else None); g = master(W('mix.wav'), W('mix.mp3'), target, bdur, bpm, glue=glue)
    if vox_peak is not None: LAST['vox_peak'] = round(_peak(W('vox_fx.wav')) + vv + g, 1)
    ceil = .89
    while tp_max is not None and true_peak(W('mix.mp3')) > tp_max and ceil > .7:   # mp3-кодек добавляет межвыборочные пики: опускаем потолок, пока истинный пик не уложится
        ceil -= .03; g = master(W('mix.wav'), W('mix.mp3'), target, bdur, bpm, ceil, glue=glue)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', W('vox_fx.wav'), '-af', 'volume=%.2fdB' % (vv + g), '-b:a', '160k', W('vox_fx.mp3')], check=False)   # стем голоса — с тем же усилением, что в миксе (для слушателя)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', W('beat_dip.wav') if dip_stem else W('beat.wav'), '-af', 'volume=%.2fdB' % g, '-b:a', '192k', W('beat.mp3')], check=True)
    return vv, g


def make_track_ext(render, genre, seed, work, sing, target=-9.5, log=print, vstyle=None, want=-3.0):
    VS = dict(dict(tune=.6, drive=0.0), **(vstyle or {}))
    os.makedirs(work, exist_ok=True); W = lambda n: os.path.join(work, n); T = {}; t0 = time.time()
    tick = lambda k: (T.__setitem__(k, round(time.time() - t0, 1)), log('  ⏱ %s: %.0f с' % (k, time.time() - t0)))
    wav0, bi = render(0); bpm = float(bi['bpm']); secs = [tuple(s) for s in bi['secs']]; k0, md, modeName = key_from_info(bi)
    shutil.copy(wav0, W('beat0.wav'))
    # ACE перерисовывает всё вместе с битом: тугой громкий мастер (−9,5 LUFS) глушит голос → ему отдаём бит тише и без самого верха
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', W('beat0.wav'), '-af', 'volume=%.1fdB,lowpass=f=12000' % float(os.environ.get('TS_ACE_BEAT_DB', '-9')), '-b:a', '192k', W('beat0.mp3')], check=True); tick('бит')
    key = '%s %s' % (track.NOTE[k0], md) if k0 is not None else track.key_of(track.chroma(W('beat0.wav')))[0]
    log('бит локалки: %s bpm, %s (%s), секции %s' % (bpm, key, modeName, secs))
    beat_bytes = open(W('beat0.mp3'), 'rb').read(); bdur = track.wav_dur(W('beat0.wav'))
    bp0, bR0 = track.grid_phase(W('beat0.wav'), bpm, delta=.2); gt0 = bp0 / 1000 if bR0 > .4 else 0.0
    takes, PICKS = [], []

    def add_takes(raws, base):
        for j, raw in enumerate(raws):
            i = base + j; open(W('vox_raw%d.mp3' % i), 'wb').write(raw); x, _ = librosa.load(W('vox_raw%d.mp3' % i), sr=voxprep.SR, mono=True)
            f0, m0 = voxprep.grid_fit(x, bpm, gt0)
            try: y = voxprep.hpf(voxprep.quantize(x, bpm, gt0, strength=float(os.environ.get('TS_QSTR', .5)), maxshift=float(os.environ.get('TS_QMAX', .03))))
            except Exception as e: log('  квантизация не вышла: %s' % e); y = voxprep.hpf(x)
            pk_ = np.abs(y).max(); y = y * (.9 / pk_) if pk_ > .9 else y; y = y.astype(np.float32)
            f1, m1 = voxprep.grid_fit(y, bpm, gt0); sf.write(W('vox%d.wav' % i), y, voxprep.SR, subtype='PCM_24')
            vi_ = dict(grid_before=round(f0, 2), ms_before=round(m0, 1), grid_after=round(f1, 2), ms_after=round(m1, 1), grid_t0_ms=round(gt0 * 1000))
            sh_, a_, b_ = track.chord_fix(W('beat0.wav'), W('vox%d.wav' % i))
            cov, leak = track.vox_cover(W('vox_raw%d.mp3' % i), secs, bpm); cm = float(np.mean(cov)) if cov else 1.0
            _nm = [n for n, _ in secs if n in ('verse', 'hook', 'break')]; mcv_ = min([c for c, n in zip(cov, _nm) if n != 'break'] or [1.0])   # куплет/хук пустой — дубль не годится (брейк короткий, ACE часто молчит)
            short = len(x) / voxprep.SR < .9 * bdur; vi_.update(cov=cov, leak=leak, dur=round(len(x) / voxprep.SR, 1), short=bool(short)); vp = None
            if os.environ.get('TS_VOXPICK', '1') != '0' and not short:
                try:
                    import voxpick; c_ = getattr(track, 'VOX_CTX', None) or {}; vp = voxpick.score(W('vox_raw%d.mp3' % i), c_.get('lyrics', ''), c_.get('lang', 'en'))
                    if vp: vp['take'] = i; vp['ref'] = bool(os.environ.get('TS_REFAB') == 'all' or (os.environ.get('TS_REFAB') and i % 2)); log('  голос-дубль %d: сходство P2 %.3f, ASR %.2f, призрак %.2f, HNR %s, F0 %s → %.2f' % (i, vp['sim'], vp['asr'], vp['ghost'], vp['hnr'], vp['f0'], vp['total']))
                except Exception as e: log('  voxpick не вышел: %s' % str(e)[:100])
            if vp: vi_['vox_pick'] = vp; PICKS.append(vp)
            takes.append((b_ - .006 * abs(sh_) + .5 * f1 + .6 * cm - .6 * leak - (3.0 if mcv_ < .12 else 0) - (9 if short else 0) + (1.5 * vp['total'] if vp and not vp.get('short') else 0), i, vi_, round(b_, 3), cm, min(cov) if cov else 1.0, short))

    def get_raws(attempt=0):
        try: r = sing(beat_bytes, bpm, key=key, sections=[list(s) for s in secs], takes=int(os.environ.get('TS_TAKES') or 2), **({'attempt': attempt} if attempt else {}))
        except TypeError: r = sing(beat_bytes, bpm)
        return [r] if isinstance(r, (bytes, bytearray)) else list(r)
    add_takes(get_raws(0), 0); tick('голос'); att = 1; best = max(takes, key=lambda t: t[0])
    if best[6] or best[4] < .4 or best[5] < .12:
        log('  голос не лёг в секции (покрытие %.2f, мин %.2f, короткий=%s) — пересъёмка' % (best[4], best[5], best[6]))
        try: add_takes(get_raws(1), len(takes)); att = 2; tick('голос-2')
        except Exception as e: log('  пересъёмка не вышла: %s' % str(e)[:150])
    if max(takes, key=lambda t: t[0])[6]: raise RuntimeError('голос ACE короче бита во всех дублях — отказ')
    _, bi_, vinfo, _, _, _, _ = max(takes, key=lambda t: t[0]); vinfo['takes'] = [t[3] for t in takes]; vinfo['take'] = bi_; vinfo['vox_pick'] = dict(chosen=bi_, takes=PICKS) if PICKS else None; vinfo['attempts'] = att
    shutil.copy(W('vox_raw%d.mp3' % bi_), W('vox_raw.mp3')); shutil.copy(W('vox%d.wav' % bi_), W('vox.wav')); log('  дубли голоса: %s → беру %d' % (vinfo['takes'], bi_))
    # тональность: голос не сдвигаем, бит транспонируем (движок: rootShift)
    sh, h0, h1 = track.chord_fix(W('beat0.wav'), W('vox.wav')); XS = -sh; vinfo.update(key=key, shift=sh, chord_fit=h0, chord_fit_after=h1)
    wav, bi2 = (wav0, bi) if not XS else render(XS)
    if XS:
        k0, md, modeName = key_from_info(bi2); key = '%s %s' % (track.NOTE[k0], md) if k0 is not None else key
        log('  голос мимо аккордов бита: бит транспонирован на %+d пт (%.3f → %.3f), новая тональность %s' % (XS, h0, h1, key)); vinfo['beat_xshift'] = XS
    shutil.copy(wav, W('beat.wav')); tick('транспонирование')
    ka = k0 if k0 is not None else 0; r = track.autotune(W('vox.wav'), W('vox_t.wav'), ka, md, VS['tune'])
    if r: os.replace(W('vox_t.wav'), W('vox.wav'))
    vinfo.update(tune_key='%s %s' % (track.NOTE[ka], md), tune=[r] if r else []); log('  автотюн к %s %s: %s' % (track.NOTE[ka], md, r))
    bp, bR = track.grid_phase(W('beat.wav'), bpm, delta=.2); vp_, vR = track.grid_phase(W('vox.wav'), bpm); st = 15000 / bpm; dt = ((bp - vp_ + st / 2) % st) - st / 2; vinfo.update(beat_phase=round(bp), vox_phase=round(vp_), vox_R=round(vR, 2))
    if vR > .25 and bR > .4 and 8 < abs(dt) <= 40:
        y, srv = sf.read(W('vox.wav')); n = int(round(abs(dt) / 1000 * srv)); z = np.zeros((n,) + y.shape[1:], y.dtype)
        y = np.concatenate([z, y[:-n]]) if dt > 0 else np.concatenate([y[n:], z]); sf.write(W('vox.wav'), y, srv, subtype='PCM_24'); vinfo['nudge_ms'] = round(dt); log('  голос в карман: %+.0f мс' % dt)
    tick('подгонка')
    # сведение
    vv, g = finish_mix(W, bpm, bdur, target, want, log=log)
    tick('мастер')
    info = dict(beat=dict((k, bi2.get(k)) for k in ('line', 'bpm', 'dur', 'secs', 'profile', 'prompt', 'seed', 'shift')), vox=vinfo, fader=round(vv, 1), master_gain=round(g, 1), loud=round(track.lufs(W('mix.mp3')), 1), dur_check=dict(plan=round(bdur, 1), final=round(track.wav_dur(W('mix.mp3')), 1)), t=T, mix='ext/ffmpeg')
    return open(W('mix.mp3'), 'rb').read(), info
