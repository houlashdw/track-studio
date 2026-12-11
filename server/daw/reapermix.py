"""Мини-конвейер «сведение и мастеринг в Reaper»: готовые стемы (бит, голос, опц. дубли) + beat_info.json -> проект Reaper (headless) -> mix.mp3.
Дорожки BEAT / VOX / VOX_DBL, возвраты (ревер Dragonfly/ReaVerbate, темпо-синхронный дилей с бросками на концах фраз), цепочка голоса (ReaEQ, ReaComp ×2, де-эссер ts_deess, насыщение,
присутствие), дакинг бита под голос (огибающая голоса считается здесь и пишется точками автоматизации ReaEQ 1–4 кГц), мастер (ReaEQ, склейка ReaComp, JS Saturation, JS Master Limiter).
Уровни не на глаз: проход 1 -> замер стемов (голос−бит в 1–4 кГц, как у listen.py) и LUFS -> поправка голоса и запаса перед лимитером -> проход 2…; в конце ffmpeg только страхует LUFS/истинный пик.
reapermix(beat, vox, out, ...) -> report (dict). Разбор готового результата — tools/listen.py. Сам Reaper нужен только на раннере (xvfb-run + /opt/REAPER/reaper)."""
import os, sys, json, subprocess, shutil, time
import numpy as np, soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import track, ext_track
MIX_LUA = os.environ.get('TS_MIX_LUA', os.path.join(HERE, '..', 'reaper', 'mix.lua'))

PRESETS = {
    'clean': dict(rv='plate', rv_hc=-4, v_rev=-19, v_dly=-9, dl_fb=-12, vsat=22, m_sat=8, m_air=1.2, m_ratio=1.5, width=0, depth=7.0, thr_hook=-1.5, thr_verse=-6.5),
    'dirty': dict(rv='room', rv_hc=-6, v_rev=-20, v_dly=-10, dl_fb=-13, vsat=32, m_sat=28, m_air=1.8, m_ratio=1.8, width=0, depth=6.5, thr_hook=-2.5, thr_verse=-7.0,
                  vdist=dict(mode=2, drive=10, low=220, pre=3, pres=4, air=3, mix=25, trim=0, bite=1.5)),
    'wide': dict(rv='hall', rv_hc=-3, v_rev=-16, v_dly=-8, dl_fb=-10, vsat=14, m_sat=8, m_air=2.0, m_ratio=1.5, width=2, depth=5.5, thr_hook=-0.5, thr_verse=-5.0),
}


def lua_ser(o):
    """Python -> литерал Lua (dict/list/str/числа/bool/None)"""
    if o is None: return 'nil'
    if isinstance(o, bool): return 'true' if o else 'false'
    if isinstance(o, (int, np.integer)): return str(int(o))
    if isinstance(o, (float, np.floating)): return '%.6g' % o if np.isfinite(o) else '0'
    if isinstance(o, str): return json.dumps(o, ensure_ascii=False)
    if isinstance(o, dict): return '{' + ','.join('%s=%s' % (k if k.isidentifier() else '[%s]' % json.dumps(k), lua_ser(v)) for k, v in o.items()) + '}'
    return '{' + ','.join(lua_ser(v) for v in o) + '}'


def to_wav(src, dst, ch=None, dur=None):
    af = ['ffmpeg', '-v', 'error', '-y', '-i', src, '-ar', '44100']
    if ch: af += ['-ac', str(ch)]
    if dur: af += ['-t', '%.3f' % dur]
    subprocess.run(af + ['-c:a', 'pcm_s24le', dst], check=True); return dst


def frames_db(x, sr, hop=0.01):
    H = int(hop * sr); k = len(x) // H
    return 20 * np.log10(np.sqrt((x[:k * H].reshape(k, H) ** 2).mean(1) + 1e-12)), H


def analyze_vox(path, bpm, log=print):
    """огибающая голоса (дакинг), фразы (броски дилея), уровни для порогов компрессоров"""
    from scipy.signal import butter, sosfilt
    x, sr = sf.read(path, always_2d=True); m = x.mean(1); lv, H = frames_db(m, sr)
    act0 = lv > lv.max() - 50; ref = float(np.percentile(lv[act0], 90)) if act0.any() else -20.0
    on = np.clip((lv - (ref - 28)) / 10, 0, 1)   # 0 при тишине (ниже ref−28), 1 при голосе (выше ref−18)
    k = len(on); env = np.zeros(k); aa, ar = 1 - np.exp(-H / sr / .012), 1 - np.exp(-H / sr / .22)
    for i in range(k): env[i] = (env[i - 1] + (aa if on[i] > env[i - 1] else ar) * (on[i] - env[i - 1])) if i else on[0]
    # точки дакинга: шаг 20 мс, оставляем изменения > .03
    t = (np.arange(k) + .5) * H / sr; step = 2; pts = []; last = None; prev = None
    for i in range(0, k, step):
        e = float(env[i])
        if last is None or abs(e - last) > .03:
            if prev is not None and (not pts or pts[-1][0] != prev[0]): pts.append(prev)
            pts.append((round(float(t[i]), 3), round(e, 3))); last = e
        prev = (round(float(t[i]), 3), round(e, 3))
    if pts and pts[0][0] > 0: pts.insert(0, (0.0, pts[0][1]))
    # фразы: звучащие кадры (on>.5), склеиваем паузы < .28 с
    voiced = on > .5; ph = []; i = 0
    while i < k:
        if voiced[i]:
            j = i
            while j < k and (voiced[j] or voiced[j:j + 28].any()): j += 1
            ph.append((float(t[i]), float(t[j - 1]))); i = j
        else: i += 1
    ph = [p for p in ph if p[1] - p[0] > .25]
    act = lv > ref - 18; lvl = {p: float(np.percentile(lv[act], p)) for p in (30, 50, 70, 90)} if act.any() else {50: -24.0, 30: -28.0, 70: -20.0, 90: -16.0}
    sos = butter(4, 6200, 'highpass', fs=sr, output='sos'); hp = sosfilt(sos, m); lh, _ = frames_db(hp, sr); hl = float(np.percentile(lh[act[:len(lh)]], 80)) if act.any() else -40.0
    log('  голос: опорный уровень %.1f дБ, фраз %d, точек дакинга %d, 1–4 кГц: p50 %.1f, верх 6,2+ кГц p80 %.1f' % (ref, len(ph), len(pts), lvl[50], hl))
    return dict(env_pts=pts, phrases=ph, lvl=lvl, hp80=hl, ref=ref)


def throw_points(phrases, bpm, total, hook_ranges, preset):
    """броски дилея: Wet закрыт (−60 дБ), на конце фразы (если после неё пауза) — открывается на 1,5 доли; в хуке громче"""
    q = 60 / bpm; pts = [(0.0, -60.0)]; tfree = 0.0; n = 0
    for i, (a, b) in enumerate(phrases):
        nxt = phrases[i + 1][0] if i + 1 < len(phrases) else total + 5
        if nxt - b < .3 or b < tfree or b > total - .15: continue
        hook = any(h0 <= b <= h1 for h0, h1 in hook_ranges); wl = preset['thr_hook'] if hook else preset['thr_verse']
        dur = min(1.5 * q, max(.3, nxt - b - .1)); t0 = b + .02
        pts += [(round(t0 - .01, 3), -60.0), (round(t0 + .01, 3), wl), (round(t0 + dur, 3), wl), (round(t0 + dur + .25, 3), -60.0)]; tfree = t0 + dur + .3; n += 1
    pts.append((round(total, 3), -60.0)); return pts, n


def sections_times(info, bpm):
    """[(имя, t0, t1)] из beat_info.json: 'sections' [{name,t0,t1}] или 'secs' [(имя, тактов)]"""
    if info.get('sections') and isinstance(info['sections'][0], dict): return [(s['name'], float(s['t0']), float(s['t1'])) for s in info['sections']]
    bar = 240 / bpm; t = 0.0; out = []
    for nm, n in info.get('secs', []): out.append((nm, t, t + n * bar)); t += n * bar
    return out


def band_db(x, sr, f1, f2, n=2048):
    import librosa
    S = np.abs(librosa.stft(x, n_fft=n, hop_length=n // 2)) ** 2; fr = librosa.fft_frequencies(sr=sr, n_fft=n); m = (fr >= f1) & (fr < f2); return 10 * np.log10(S[m].sum(0) + 1e-12)


def duck_measured(beat_in, beat_stem, vox_in, sr=22050):
    """реальный провал 1–4 кГц бита под голосом в стеме (дБ, +число = провал): (бит_вход − бит_стем) звучащие кадры минус то же в паузах голоса"""
    import librosa
    xb = librosa.load(beat_in, sr=sr, mono=True)[0]; xs = librosa.load(beat_stem, sr=sr, mono=True)[0]; xv = librosa.load(vox_in, sr=sr, mono=True)[0]; n = min(len(xb), len(xs), len(xv)); xb, xs, xv = xb[:n], xs[:n], xv[:n]
    d = band_db(xb, sr, 1000, 4000) - band_db(xs, sr, 1000, 4000); v = band_db(xv, sr, 80, 12000); k = min(len(d), len(v)); d, v = d[:k], v[:k]; act = v > v.max() - 30
    return float(np.median(d[act]) - np.median(d[~act])) if act.sum() > 20 and (~act).sum() > 20 else float('nan')


def run_reaper(cfg, W, mg, stems, log, timeout=240):
    name = 'mix'; lua = W('mix_project.lua'); wav = W(name + '.wav')
    cfg = dict(cfg, out=wav, master=dict(cfg['master']))
    open(lua, 'w').write('return ' + lua_ser(cfg) + '\n')
    for s in ('_vox', '_beat'):
        if os.path.exists(W(name + s + '.wav')): os.remove(W(name + s + '.wav'))
    old = track.BUILD; track.BUILD = os.path.abspath(MIX_LUA)
    if stems: os.environ['TS_STEMS'] = '1'
    else: os.environ.pop('TS_STEMS', None)
    try: dt = track.reaper_render(lua, wav, W('mix_reaper.log'), mg=mg, timeout=timeout * (3 if stems else 1), expect=cfg['total'])
    finally: track.BUILD = old; os.environ.pop('TS_STEMS', None)
    log('  Reaper: %.0f с (запас %+.1f дБ, стемы=%s)' % (dt, mg, bool(stems))); return dt


def reapermix(beat, vox, out, dbl=None, info=None, preset='clean', target=-9.5, dur=None, wet=None, want_mid=None, passes=6, log=print, tp_max=-1.0, listen=True, lang='ru'):
    """beat/vox/dbl — пути к файлам; info — beat_info.json (dict или путь; нужен bpm, лучше sections/secs); out — папка результата.
    wet: True — голос уже обработан (vox_fx: только ФВЧ/де-эссер); по умолчанию определяется по имени файла (vox_fx / wet). -> отчёт"""
    os.makedirs(out, exist_ok=True); W = lambda n: os.path.join(out, n); T0 = time.time(); R = dict(PRESETS[preset]); R['name'] = preset
    if isinstance(info, str): info = json.load(open(info))
    info = info or {}; bpm = float(info.get('bpm') or 0)
    if not bpm: raise ValueError('нужен bpm (beat_info.json)')
    wet = ('vox_fx' in os.path.basename(vox) or 'wet' in os.path.basename(vox)) if wet is None else wet
    if want_mid is None: want_mid = float(os.environ.get('TS_VOX_MID', '5.5'))
    d0 = min(track.wav_dur(beat), track.wav_dur(vox)); total = min(d0, dur) if dur else d0; total = float(np.floor(total * 100) / 100)
    to_wav(beat, W('beat_in.wav'), 2, total); to_wav(vox, W('vox_in.wav'), None, total)
    if dbl: to_wav(dbl, W('dbl_in.wav'), None, total)
    secs = sections_times(info, bpm); hooks = [(a, b) for n, a, b in secs if 'hook' in n.lower() or 'припев' in n.lower() or 'chorus' in n.lower()]
    va = analyze_vox(W('vox_in.wav'), bpm, log); lv = va['lvl']
    bx = sf.read(W('beat_in.wav'), always_2d=True)[0]; brms = float(20 * np.log10(np.sqrt((bx.mean(1) ** 2).mean()) + 1e-9)); del bx
    thr, nthr = throw_points(va['phrases'], bpm, total, hooks, R); log('  броски дилея: %d, секции %s' % (nthr, [(n, round(a, 1), round(b, 1)) for n, a, b in secs]))
    v0 = track.fader(W('beat_in.wav'), W('vox_in.wav'), -1.0 + (0 if wet else 12.0)); v0 = float(np.clip(v0, -24, 24))   # сухой голос без makeup цепочки: стартуем выше
    cfg = dict(bpm=bpm, total=total, preset=R, beat=dict(file=W('beat_in.wav'), db=-3.0), vox=dict(file=W('vox_in.wav'), db=v0, wet=bool(wet), th1=lv[30], th2=lv[30] - 5, dth=va['hp80'] + 3, r1=4.0, r2=3.0, pres=6.0, pres2=4.0, air=3.0),
               dbl=(dict(file=W('dbl_in.wav'), db=-8.0, pan=.35) if dbl else None), duck=dict(depth=R['depth'], pts=[list(p) for p in va['env_pts']], f1=1500, bw1=1.0, f2=3200, bw2=1.0, k1=.85, k2=.85),
               throw=[list(p) for p in thr], master=dict(glue_th=brms - 3.0 + float(os.environ.get('TS_GLUE_UP', 0)), lim_th=float(os.environ.get('TS_CEIL', -2.0)), ceil=float(os.environ.get('TS_CEIL', -2.0))), secs=[list(s) for s in secs])
    hist = []; mg = 0.0; fxr = None
    for ps in range(1, passes + 1):
        run_reaper(cfg, W, mg, True, log); wv = W('mix.wav'); L1 = track.lufs(wv)
        if not os.path.exists(W('mix_vox.wav')) or not os.path.exists(W('mix_beat.wav')): raise RuntimeError('Reaper не отрендерил стемы; лог: ' + open(W('mix_reaper.log'), errors='replace').read()[-500:])
        gb = ext_track.band_gain(W('mix_beat.wav'), W('mix_vox.wav'), want_mid); dk = duck_measured(W('beat_in.wav'), W('mix_beat.wav'), W('vox_in.wav'))
        tpk = ext_track.true_peak(wv)
        hist.append(dict(pass_=ps, lufs=round(L1, 2), tp=round(tpk, 2), vox_db=round(cfg['vox']['db'], 2), mg=round(mg, 2), vox_gain_needed=round(gb, 2), duck_db=round(dk, 2)))
        log('  проход %d: %.1f LUFS, TP %.1f, голос %+.1f дБ (нужно ещё %+.1f по 1–4 кГц), дакинг бита %.1f дБ' % (ps, L1, tpk, cfg['vox']['db'], gb, dk))
        fxr = track.fx_report(W('mix_reaper.log'))
        if ps == passes or (abs(gb) < 1.0 and abs(L1 - target) < .4): break
        cfg['vox']['db'] = float(np.clip(cfg['vox']['db'] + np.clip(gb, -14, 14), -30, 30))
        # громкость: секущая по паре (запас, LUFS) — лимитер сжимает, отклик слабее 1:1; голос поменялся → первый шаг грубее
        pts_ = [(h['mg'], h['lufs']) for h in hist if abs(h['vox_gain_needed']) < 1.5 or h is hist[-1]][-2:]
        slope = .75
        if len(pts_) == 2 and abs(pts_[1][0] - pts_[0][0]) > .2: slope = float(np.clip((pts_[1][1] - pts_[0][1]) / (pts_[1][0] - pts_[0][0]), .25, 1.2))
        mg = float(np.clip(mg + (target - L1) / slope + (max(0, np.clip(gb, -14, 14)) * .35 if abs(gb) >= 1 else 0), -12, 14))
    # финал: ffmpeg только страхует громкость/потолок (после Reaper), потом стемы с тем же усилением
    wv = W('mix.wav'); Lw = track.lufs(wv); tpw = ext_track.true_peak(wv); fix = False
    if abs(Lw - target) > .35 or tpw > tp_max - .05: fix = True; ext_track.master(wv, W('mix.mp3'), target, total, bpm, .89)
    else: subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wv, '-af', 'afade=t=in:d=0.05,afade=t=out:st=%.2f:d=2' % max(0, total - 2), '-b:a', '192k', W('mix.mp3')], check=True)
    ceil = .89
    while ext_track.true_peak(W('mix.mp3')) > tp_max and ceil > .6:   # mp3-кодек добавляет межвыборочные пики: опускаем потолок, пока истинный пик не уложится
        ceil -= .03; fix = True; ext_track.master(wv, W('mix.mp3'), target, total, bpm, ceil)
    Lf = track.lufs(W('mix.mp3'))
    a_, sr_ = sf.read(W('mix_vox.wav'), always_2d=True); b_, _ = sf.read(W('mix_beat.wav'), always_2d=True); n_ = min(len(a_), len(b_)); sf.write(W('stems_sum.wav'), a_[:n_] + b_[:n_], sr_, subtype='PCM_24')
    gf = Lf - track.lufs(W('stems_sum.wav')); os.remove(W('stems_sum.wav'))   # стемы рендерятся без мастера → приводим их к уровню итогового микса (сумма стемов ≈ микс)
    for nm in ('vox', 'beat'): subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', W('mix_%s.wav' % nm), '-af', 'volume=%.2fdB,afade=t=out:st=%.2f:d=2' % (gf, max(0, total - 2)), '-b:a', '192k', W('%s_stem.mp3' % nm)], check=True)
    rep = dict(preset=preset, wet_voice=bool(wet), bpm=bpm, total=total, passes=hist, ffmpeg_fix=fix, lufs=round(Lf, 2), tp=round(ext_track.true_peak(W('mix.mp3')), 2), fx_loaded=fxr, throws=nthr, duck_pts=len(va['env_pts']), vox_db=round(cfg['vox']['db'], 2), t=round(time.time() - T0))
    for f in ('beat_in.wav', 'vox_in.wav', 'dbl_in.wav', 'mix_vox.wav', 'mix_beat.wav'):
        if os.path.exists(W(f)): os.remove(W(f))
    if os.path.exists(W('mix.rpp')): shutil.move(W('mix.rpp'), W('mix_project.rpp'))
    if listen:
        r = subprocess.run([sys.executable, os.path.join(HERE, '..', '..', 'tools', 'listen.py'), W('mix.mp3'), '--voice', W('vox_stem.mp3'), '--music', W('beat_stem.mp3'), '--lang', lang, '--no-asr', '--json', W('listen.json')], capture_output=True, text=True)
        open(W('listen.txt'), 'w').write(r.stdout + r.stderr[-2000:])
    json.dump(rep, open(W('report.json'), 'w'), ensure_ascii=False, indent=1)
    if os.path.exists(W('mix.wav')): os.remove(W('mix.wav'))
    return rep


def diag_duck_map(beat, vox, out, info, log=print):
    """диагностика автоматизации ReaEQ: ступени значения огибающей x=0…1 (по 3,6 с) -> фактический провал 1–4 кГц в стеме бита (дБ относительно 4–8 кГц) — истинное соответствие x -> дБ"""
    import librosa
    os.makedirs(out, exist_ok=True); W = lambda n: os.path.join(out, n); bpm = float(info['bpm']); total = 39.6
    to_wav(beat, W('beat_in.wav'), 2, total); to_wav(vox, W('vox_in.wav'), None, total)
    xs = [i / 10 for i in range(11)]; seg = total / len(xs); pts = []
    for i, x in enumerate(xs): pts += [[round(i * seg + .001, 3), x], [round((i + 1) * seg - .001, 3), x]]
    cfg = dict(bpm=bpm, total=total, preset=dict(PRESETS['clean'], name='diag'), beat=dict(file=W('beat_in.wav'), db=0.0), vox=dict(file=W('vox_in.wav'), db=-60.0, wet=True), dbl=None,
               duck=dict(depth=6, pts=pts, raw=True, f1=1500, bw1=1.0, f2=3200, bw2=1.0), throw=[], master=dict(glue_th=-16, lim_th=-2, ceil=-2), secs=[])
    run_reaper(cfg, W, 0.0, True, log)
    xb = librosa.load(W('beat_in.wav'), sr=22050, mono=True)[0]; xs_ = librosa.load(W('mix_beat.wav'), sr=22050, mono=True)[0]; n = min(len(xb), len(xs_)); xb, xs_ = xb[:n], xs_[:n]; sr = 22050; res = []
    for i, x in enumerate(xs):
        a, b = int((i * seg + .4) * sr), int(((i + 1) * seg - .4) * sr)
        r1 = 10 * np.log10(np.sum(band_db_lin(xs_[a:b], sr, 1000, 4000)) / np.sum(band_db_lin(xb[a:b], sr, 1000, 4000)))
        r2 = 10 * np.log10(np.sum(band_db_lin(xs_[a:b], sr, 5000, 9000)) / np.sum(band_db_lin(xb[a:b], sr, 5000, 9000)))
        r3 = 10 * np.log10(np.sum(band_db_lin(xs_[a:b], sr, 100, 400)) / np.sum(band_db_lin(xb[a:b], sr, 100, 400)))
        res.append(dict(x=x, d_1_4k=round(float(r1 - r2), 2), d_5_9k=round(float(r2), 2), d_100_400=round(float(r3 - r2), 2)))
    json.dump(res, open(W('diag.json'), 'w'), indent=1); log(json.dumps(res)); return res


def band_db_lin(x, sr, f1, f2, n=2048):
    import librosa
    S = np.abs(librosa.stft(x, n_fft=n, hop_length=n // 2)) ** 2; fr = librosa.fft_frequencies(sr=sr, n_fft=n); return S[(fr >= f1) & (fr < f2)].sum(0)
