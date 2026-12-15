#!/usr/bin/env python3
"""revoice (v34): вокал из Suno -> разбор на ноты -> пересборка ДРУГИМ голосом из «базы юнитов» (WORLD) -> под наш бит.
  python3 tools/revoice.py units  --bank /tmp/bank_ru --out units.npz             # нарезка юнитов (гласные + начала слогов) из банка озвучки с таймингами символов
  python3 tools/revoice.py analyze VOCALS.mp3 --out an.json [--bpm 99.27 --phase 1.1671]   # f0 (pyin), чистка, ноты, динамика, паузы/дыхание, посадка на сетку
  python3 tools/revoice.py build an.json units.npz --out voice_only.wav [--seed 1 --reg -12 --fs 1.0 --snap 1 --quant 0 --micro 1 --clean 1]
  python3 tools/revoice.py mix voice_only.wav BEAT.mp3 --out DIR [--bpm 99.27 --target -11]   # цепочка + сведение (ext_track.finish_mix)
Мелодия и фразировка = оригинал (ноты, контур высоты: вибрато/слайды сохраняются как отклонения от ноты), тембр = юниты банка (синтетический голос P2, не клон человека);
не вокалоид и не формантный синтез: спектральные огибающие настоящей озвучки, пережатые WORLD на высоту оригинала. Аудио в репо не кладём (только код)."""
import sys, os, json, argparse, glob, subprocess, shutil
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server'))

SR = 44100          # частота синтеза/банка
FP = 5.0            # период кадра WORLD, мс (= hop 110 на 22,05 кГц у pyin)
GMIN = [0, 2, 3, 5, 7, 8, 10]   # натуральный минор; тоника — из аргумента
VOW = {'а': 'a', 'я': 'a', 'о': 'o', 'ё': 'o', 'у': 'u', 'ю': 'u', 'э': 'e', 'е': 'e', 'и': 'i', 'ы': 'i'}
VOWELS = 'aoueiy'


def _mono(x): return x.mean(1) if x.ndim > 1 else x


# ------------------------------------------------------------------ юниты
def _lgrp(sp, n=64):
    """лог-спектр по 64 группам (для сравнения кадров)"""
    k = sp.shape[1] // n; return np.log(sp[:, :k * n].reshape(len(sp), n, k).mean(2) + 1e-12)


def _vowel_f12(spl):
    """грубые F1/F2 по сглаженной лог-огибающей среднего кадра ядра (спектр 0..SR/2)"""
    fr = np.linspace(0, SR / 2, spl.shape[-1]); s = np.convolve(spl, np.ones(9) / 9, 'same')
    a = (fr > 250) & (fr < 1000); b = (fr > 900) & (fr < 3000)
    return float(fr[a][np.argmax(s[a])]), float(fr[b][np.argmax(s[b])])


def build_units(bank, out, log=print, limit=None):
    import pyworld as pw, soundfile as sf
    man = json.load(open(os.path.join(bank, 'manifest.json'))); U = []; on = 0
    for b in (man['blocks'][:limit] if limit else man['blocks']):
        mp = os.path.join(bank, b['id'] + '.mp3'); jp = os.path.join(bank, b['id'] + '.json')
        if not (os.path.exists(mp) and os.path.exists(jp)): continue
        al = json.load(open(jp)).get('alignment') or {}; ch = al.get('characters') or []
        if not ch: continue
        t0s = np.array(al['character_start_times_seconds']); t1s = np.array(al['character_end_times_seconds'])
        x, sr = sf.read(mp); x = _mono(x).astype(np.float64)
        if sr != SR: import librosa; x = librosa.resample(x, orig_sr=sr, target_sr=SR)
        f0, t = pw.harvest(x, SR, f0_floor=110., f0_ceil=520., frame_period=FP); f0 = pw.stonemask(x, f0, t, SR)
        sp = pw.cheaptrick(x, f0, t, SR); ap = pw.d4c(x, f0, t, SR); nf = len(f0)
        rm = np.array([np.sqrt(np.mean(x[int(i * SR * FP / 1000):int((i + 4) * SR * FP / 1000)] ** 2) + 1e-12) for i in range(nf)]); rdb = 20 * np.log10(rm + 1e-9); rmax = np.percentile(rdb, 98)
        lg = _lgrp(sp); flux = np.r_[0, np.sqrt(((lg[1:] - lg[:-1]) ** 2).mean(1))]
        for ci, c in enumerate(ch):
            v = VOW.get(c.lower())
            if not v: continue
            a = int(t0s[ci] * 1000 / FP); z = int(t1s[ci] * 1000 / FP) + 1; z = min(z, nf)
            idx = [i for i in range(a, z) if f0[i] > 0 and rdb[i] > rmax - 22]
            if len(idx) < 5: continue
            lo, hi = idx[0], idx[-1] + 1; m = int(len(idx) * .12); lo += m; hi -= m          # края гласной — переходы
            if hi - lo < 5: continue
            fl = flux[lo:hi]; thr = max(np.median(fl) * 1.4, 1e-3); ok = np.where(fl <= thr)[0]
            if len(ok) < 5: continue
            # самое длинное непрерывное устойчивое окно
            runs = np.split(ok, np.where(np.diff(ok) > 1)[0] + 1); r = max(runs, key=len)
            if len(r) < 5: continue
            c0, c1 = lo + r[0], lo + r[-1] + 1
            # начало слога: кадры предыдущих символов (согласная) до 70 мс перед гласной, только если они не пауза
            pa = max(0, int(t0s[ci - 1] * 1000 / FP) if ci > 0 else a); pa = max(pa, a - 14); osp = None
            if ci > 0 and ch[ci - 1] not in ' ,.!?-—' and a - pa >= 2 and rdb[pa:a].mean() > rmax - 30:
                osp = (sp[pa:c0].astype(np.float32), ap[pa:c0].astype(np.float32), f0[pa:c0].astype(np.float32), ch[ci - 1].lower())
            core = f0[c0:c1]; spl = np.log(sp[c0:c1].mean(0) + 1e-12); w = np.exp(spl)
            fr = np.linspace(0, SR / 2, sp.shape[1]); cen = float((fr * w).sum() / w.sum()); F1, F2 = _vowel_f12(spl)
            U.append(dict(id=len(U), src=b['id'], ch=c.lower(), v=v, sp=sp[c0:c1].astype(np.float32), ap=ap[c0:c1].astype(np.float32), f0=float(np.median(core[core > 0])), n=int(c1 - c0),
                          cen=cen, hnr=float(-10 * np.log10(np.mean(ap[c0:c1, :200]) ** 2 + 1e-6)), f1=F1, f2=F2, rdb=float(rdb[c0:c1].mean() - rmax), onset=osp))
    # сериализация: объединяем в один npz
    arr = {'meta': np.array(json.dumps([{k: v for k, v in u.items() if k not in ('sp', 'ap', 'onset')} | {'on': (u['onset'][3] if u['onset'] else None), 'non': (len(u['onset'][0]) if u['onset'] else 0)} for u in U]))}
    for u in U:
        arr['sp%d' % u['id']] = u['sp']; arr['ap%d' % u['id']] = u['ap']
        if u['onset']: arr['osp%d' % u['id']] = u['onset'][0]; arr['oap%d' % u['id']] = u['onset'][1]; arr['of%d' % u['id']] = u['onset'][2]
    np.savez_compressed(out, **arr)
    cnt = {v: sum(1 for u in U if u['v'] == v) for v in sorted(set(u['v'] for u in U))}
    log('юнитов %d: %s; медиана длины ядра %.0f мс, f0 %.0f Гц; со слогом-началом %d' % (len(U), cnt, np.median([u['n'] for u in U]) * FP, np.median([u['f0'] for u in U]), sum(1 for u in U if u['onset'])))
    return U


def load_units(path):
    z = np.load(path, allow_pickle=False); meta = json.loads(str(z['meta'])); U = []
    for m in meta:
        i = m['id']; u = dict(m); u['sp'] = z['sp%d' % i]; u['ap'] = z['ap%d' % i]
        u['onset'] = (z['osp%d' % i], z['oap%d' % i], z['of%d' % i], m['on']) if m.get('on') and ('osp%d' % i) in z else None; U.append(u)
    return U


# ------------------------------------------------------------------ анализ вокала
def hz2m(f): return 69 + 12 * np.log2(np.maximum(f, 1e-6) / 440.)
def m2hz(m): return 440. * 2 ** ((np.asarray(m) - 69) / 12.)


def analyze(path, bpm=99.27, phase=1.1671, tonic=7, log=print, fmin=140., fmax=800.):
    import librosa
    from scipy.ndimage import median_filter
    y, sr = librosa.load(path, sr=22050, mono=True); hop = 110
    f0, vf, vp = librosa.pyin(y, fmin=fmin, fmax=fmax, sr=sr, frame_length=2048, hop_length=hop, fill_na=np.nan)
    n = len(f0); rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=hop, center=True)[0][:n]; edb = 20 * np.log10(rms + 1e-6)
    f0 = np.where(np.isnan(f0), 0., f0); vp = np.nan_to_num(vp)
    # --- чистка высоты
    v = f0 > 0; thrdb = np.percentile(edb[v], 5) - 3 if v.any() else -60
    v &= edb > thrdb                                                             # тише порога = шум/утечка
    m = np.where(v, hz2m(f0), np.nan)
    # октавные скачки: относительно скользящей медианы по голосовым кадрам
    idx = np.where(v)[0]; mm = m[idx].copy(); med = median_filter(mm, 41, mode='nearest')
    for _ in range(2):
        d = mm - med; k = np.round(d / 12.); sel = (np.abs(d - 12 * k) < 2.2) & (k != 0); mm[sel] -= 12 * k[sel]; med = median_filter(mm, 41, mode='nearest')
    m[idx] = mm
    # короткие острова (<50 мс) и малая уверенность — сомнительные
    v = ~np.isnan(m); doubt = np.zeros(n, bool)
    runs = np.split(np.arange(n), np.where(np.diff(v.astype(int)) != 0)[0] + 1)
    for r in runs:
        if not v[r[0]]: continue
        if len(r) < 10: v[r] = False; doubt[r] = True
        elif vp[r].mean() < .25: doubt[r] = True
    # дыры <60 мс внутри озвончённого — склеиваем линейно
    for r in runs:
        if v[r[0]] or len(r) > 12 or r[0] == 0 or r[-1] >= n - 1: continue
        if v[r[0] - 1] and v[min(n - 1, r[-1] + 1)]:
            m[r] = np.interp(r, [r[0] - 1, r[-1] + 1], [m[r[0] - 1], m[r[-1] + 1]]); v[r] = True
    m[~v] = np.nan
    mf = m.copy(); ok = ~np.isnan(m); mf[ok] = median_filter(np.where(ok, m, 0)[ok], 3, mode='nearest')    # лёгкий медианный
    # --- ноты: плато по высоте/энергии внутри озвончённых серий
    notes = []; tfr = hop / sr
    runs = np.split(np.arange(n), np.where(np.diff(ok.astype(int)) != 0)[0] + 1)
    for r in runs:
        if not ok[r[0]] or len(r) < 8: continue
        s = r[0]; cur = [s]; i = s + 1; pend = 0
        def close(a, b):
            if b - a < 6: return False
            notes.append((a, b)); return True
        segs = []; st = s; cmed = mf[s]; dev = 0
        for i in range(s + 1, r[-1] + 1):
            seg = mf[st:i]; cmed = np.median(seg[-30:]) if len(seg) > 0 else mf[i]
            dev = dev + 1 if abs(mf[i] - cmed) > .8 else 0                       # > 80 цент подряд
            e_drop = edb[i] < edb[max(st, i - 6):i].max() - 9 and edb[i] < edb[i - 1] - 1.5 and i - st > 10
            if dev >= 6:
                cut = i - dev + 1; segs.append((st, cut)); st = cut; dev = 0
            elif e_drop and False: pass
        segs.append((st, r[-1] + 1))
        # склейка слишком коротких кусков в соседей
        out = []
        for a, b in segs:
            if out and b - a < 8: out[-1] = (out[-1][0], b)
            else: out.append((a, b))
        if len(out) > 1 and out[0][1] - out[0][0] < 8: out[1] = (out[0][0], out[1][1]); out = out[1:]
        notes += out
    # attack: рост энергии >= 5 дБ за 30 мс перед нотой или пауза перед ней
    spb = 60. / bpm; g16 = spb / 4; N = []
    for (a, b) in notes:
        seg = mf[a:b]; mid = float(np.median(seg)); t0 = a * tfr; t1 = b * tfr
        pre = edb[max(0, a - 8):a + 1]; gap = (a == 0) or (not ok[a - 1]) or (not ok[max(0, a - 3):a].all() if a > 0 else True)
        atk = bool(gap or (edb[min(n - 1, a + 6)] - (pre.min() if len(pre) else edb[a]) >= 5))
        e = (t0 - phase) / g16; grid_err = (e - round(e)) * g16
        dpl = float(np.std((seg - mid)) * 100); vib = float(np.percentile(np.abs(np.diff(seg)), 90) * 100)
        N.append(dict(a=int(a), b=int(b), t0=round(t0, 4), t1=round(t1, 4), midi=round(mid, 3), cents_sd=round(dpl, 1), lvl=round(float(edb[a:b].mean()), 1), attack=atk, grid_err_ms=round(grid_err * 1000, 1),
                      grid_slot=int(round(e)), vp=round(float(vp[a:b].mean()), 3), doubt=bool(doubt[a:b].any() or vp[a:b].mean() < .25)))
    # --- дыхание/шипящее: неозвончённые участки >= 120 мс с заметной энергией и «верхом»
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop)); fr = librosa.fft_frequencies(sr=sr, n_fft=1024); nS = min(S.shape[1], n)
    hf = (S[fr > 3000, :nS].sum(0) / (S[:, :nS].sum(0) + 1e-9)); br = []
    nv = ~ok[:nS]; runs = np.split(np.arange(nS), np.where(np.diff(nv.astype(int)) != 0)[0] + 1)
    for r in runs:
        if nv[r[0]] and len(r) >= 24 and edb[r].mean() > thrdb - 6 and hf[r].mean() > .35: br.append(dict(t0=round(r[0] * tfr, 3), t1=round((r[-1] + 1) * tfr, 3), db=round(float(edb[r].mean()), 1), hf=round(float(hf[r].mean()), 2)))
    scale = sorted(set((tonic + k) % 12 for k in GMIN))
    A = dict(src=os.path.basename(path), dur=round(len(y) / sr, 3), fp=tfr * 1000, bpm=bpm, phase=phase, tonic=tonic, n=n, f0m=[None if np.isnan(a) else round(float(a), 3) for a in mf], edb=[round(float(a), 2) for a in edb],
             vp=[round(float(a), 2) for a in vp], notes=N, breaths=br, scale=scale)
    vv = np.array([a for a in mf if not np.isnan(a)]); inb = np.mean([min(abs((x - p + 6) % 12 - 6) for p in scale) < .5 for x in vv])
    A['stats'] = dict(voiced=round(float(ok.mean()), 3), f0_hz=[round(float(a), 1) for a in np.percentile(m2hz(vv), [5, 50, 95])], notes=len(N), doubtful=int(sum(x['doubt'] for x in N)), breaths=len(br),
                      in_scale_orig=round(float(inb), 3), grid_err_med_ms=round(float(np.median([x['grid_err_ms'] for x in N])), 1), grid_err_p90_ms=round(float(np.percentile(np.abs([x['grid_err_ms'] for x in N]), 90)), 1),
                      note_dur_ms=[round(float(a * 1000)) for a in np.percentile([x['t1'] - x['t0'] for x in N], [10, 50, 90])])
    log('анализ: %s' % json.dumps(A['stats'], ensure_ascii=False)); return A


# ------------------------------------------------------------------ сборка
def snap_scale(m, scale):
    """ближайшая нота лада (float midi -> int midi)"""
    c = [round(m) + d for d in range(-3, 4) if (round(m) + d) % 12 in scale]; return min(c, key=lambda x: abs(x - m))


def _warp_freq(sp, fs):
    if abs(fs - 1) < 1e-3: return sp
    n = sp.shape[-1]; src = np.arange(n) / fs; out = np.empty_like(sp)
    for i in range(len(sp)): out[i] = np.exp(np.interp(src, np.arange(n), np.log(sp[i] + 1e-12)))
    return out


def _pp(k, L, period):
    """плавный ход «вперёд-назад» по индексам ядра длины L (без жёстких разворотов)"""
    ph = (k / max(period, 1.)) * 2 * np.pi; return (L - 1) * (.5 - .5 * np.cos(ph))


def _frames(u, idx, fs):
    """интерполяция кадров ядра юнита (лог-спектр, ap) в дробных индексах"""
    L = u['n']; i0 = np.clip(np.floor(idx).astype(int), 0, L - 1); i1 = np.clip(i0 + 1, 0, L - 1); w = (idx - i0)[:, None]
    ls = (1 - w) * np.log(u['sp'][i0] + 1e-12) + w * np.log(u['sp'][i1] + 1e-12); ap = (1 - w) * u['ap'][i0] + w * u['ap'][i1]; return ls, ap


def pick_vowels(notes, rng, units, vow_mode='auto'):
    """гласная по длине и положению: длинные — открытые (a, o, e, u), короткие — любые; подряд не больше двух одинаковых; фраза начинается с «закрытого» старта"""
    pool_long = ['a', 'o', 'e', 'u', 'a', 'o']; pool_any = ['a', 'o', 'e', 'i', 'u']; prev = []; out = []
    have = {u['v'] for u in units}
    for k, n in enumerate(notes):
        d = n['t1'] - n['t0']; pool = [v for v in (pool_long if d > .35 else pool_any) if v in have]
        c = [v for v in pool if not (len(prev) >= 2 and prev[-1] == prev[-2] == v)]
        if prev and len(c) > 1: c = [v for v in c if v != prev[-1]] or c
        v = c[int(rng.integers(len(c)))]; out.append(v); prev.append(v)
    return out


def _pick_unit(units, v, note_f0, need, rng, used, onset):
    """юнит нужной гласной: близкая по f0 к целевой (меньше сдвиг), длинное ядро и чистота; меньше повторов подряд"""
    C = [u for u in units if u['v'] == v and (u['onset'] is not None or not onset)] or [u for u in units if u['v'] == v]
    sc = []
    for u in C:
        s = -abs(np.log2(u['f0'] / note_f0)) * 1.2 + min(u['n'], need) / max(need, 1) * .6 + u['hnr'] * .02 - used.get(u['id'], 0) * .5 + rng.random() * .45
        sc.append(s)
    j = int(np.argmax(sc)); used[C[j]['id']] = used.get(C[j]['id'], 0) + 1; return C[j]


def build(A, units, seed=1, reg=-12, fs=1.0, snap=1.0, micro=1.0, quant=0.0, clean=1.0, breath=1.0, log=print):
    import pyworld as pw
    from scipy.ndimage import uniform_filter1d, gaussian_filter1d
    rng = np.random.default_rng(seed); n = A['n']; fp = A['fp']; tonic = A['tonic']; scale = A['scale']
    mf = np.array([np.nan if a is None else a for a in A['f0m']]); edb = np.array(A['edb']); N = A['notes']
    # --- тайм-варп квантования: узлы = старты нот; сдвиг к ближайшей 1/16 на долю q (только при |ошибке| < 45 мс)
    kn_old = [0.]; kn_new = [0.]
    if quant > 0:
        for x in N:
            sh = -quant * x['grid_err_ms'] / 1000. if abs(x['grid_err_ms']) < 45 else 0.; kn_old.append(x['t0']); kn_new.append(x['t0'] + sh)
        kn_old.append(A['dur']); kn_new.append(A['dur']); kn_new = list(np.maximum.accumulate(np.array(kn_new) + np.arange(len(kn_new)) * 1e-6))
    # --- целевой контур: ноты в ладу + микроинтонация оригинала
    tgt = np.full(n, np.nan); off = np.zeros(n); base = np.zeros(n)
    for x in N:
        a, b = x['a'], x['b']; s = snap_scale(x['midi'], scale) if snap > 0 else x['midi']; d = (s - x['midi']) * snap
        base[a:b] = x['midi']; off[a:b] = d
    ok = ~np.isnan(mf); off_s = gaussian_filter1d(np.where(ok, off, 0.), 4) if True else off                     # переходы между нотами — слайд ~40 мс
    cont = np.where(ok, mf, np.nan); micro_c = np.where(ok, mf - base, 0.) * micro
    m_new = np.where(ok, base + micro_c + off_s + reg, np.nan)          # float midi; reg — целые октавы
    # октавная свёртка в 48–69 (после общего сдвига) — нотам, вышедшим за диапазон, целая октава
    lo, hi = 48, 69
    for x in N:
        a, b = x['a'], x['b']; mdn = np.nanmedian(m_new[a:b])
        while mdn > hi + .5: m_new[a:b] -= 12; mdn -= 12
        while mdn < lo - .5: m_new[a:b] += 12; mdn += 12
    # --- вспомогательные кадровые массивы, затем (опционально) тайм-варп
    def warp(arr, fill):
        if quant <= 0: return arr
        tn = np.arange(n) * fp / 1000.; to = np.interp(tn, kn_new, kn_old); return np.interp(to / (fp / 1000.), np.arange(n), arr)
    # --- траектории спектра по нотам (кадр = 5 мс)
    nfft = units[0]['sp'].shape[1]; SP = np.full((n, nfft), 1e-12); AP = np.ones((n, nfft)); F0 = np.zeros(n); used = {}
    vows = pick_vowels(N, rng, units); plan = []
    prev_end = -99
    for k, x in enumerate(N):
        a, b = x['a'], x['b']; L = b - a; fm = float(m2hz(np.nanmedian(m_new[a:b])))
        gap = x['attack'] or a - prev_end > 3; v = vows[k]
        u = _pick_unit(units, v, fm, L, rng, used, onset=gap and L > 14)
        u2 = _pick_unit(units, v, fm, L, rng, used, onset=False) if L > 60 else None
        # начало слога: кадры согласной (<= 10 кадров, не больше трети ноты)
        nl = 0; osp = None
        if gap and u['onset'] is not None and L > 14:
            osp, oap, _, _ = u['onset']; nl = min(len(osp), 10, L // 3); osp = osp[-nl:]; oap = oap[-nl:]
        Lc = L - nl; idx = np.arange(Lc)
        per = max(u['n'] * 2.2, 18) if L < 90 else max(u['n'] * 3.0, 40)
        p1 = _pp(idx + rng.integers(0, 8), u['n'], per); ls1, ap1 = _frames(u, p1, fs)
        if u2 is not None:
            p2 = _pp(idx + rng.integers(0, 8), u2['n'], max(u2['n'] * 3.2, 40)); ls2, ap2 = _frames(u2, p2, fs)
            w = (.5 - .5 * np.cos(2 * np.pi * idx / max(56., Lc / 2.5)))[:, None] * (np.minimum(1, idx / 20.)[:, None]) ; ls = (1 - w) * ls1 + w * ls2; apx = (1 - w) * ap1 + w * ap2
        else: ls, apx = ls1, ap1
        lsx = np.exp(ls)
        if nl: lsx = np.vstack([osp, lsx]); apx = np.vstack([oap, apx])
        SP[a:b] = _warp_freq(lsx, fs); AP[a:b] = apx; plan.append(dict(note=k, v=v, src=u['src'], ch=u['ch'], f0u=round(u['f0']), onset=nl, morph=u2 is not None)); prev_end = b
    # стыки легато: сглаживание лог-спектра ±3 кадра вокруг границ нот в пределах одной серии
    LS = np.log(SP)
    for x in N[1:]:
        a = x['a']
        if a > 3 and ok[a - 1] and a + 3 < n:
            seg = LS[a - 3:a + 4].copy(); LS[a - 3:a + 4] = uniform_filter1d(seg, 5, axis=0, mode='nearest')
    SP = np.exp(LS); AP = np.clip(AP * (1 - .35 * clean), 0.001, 1.)                               # чище: меньше апериодичности
    F0 = np.where(ok, m2hz(np.where(ok, m_new, 69)), 0.)
    # --- тайм-варп (квантизация) применяется к f0/спектру/ap/огибающей единообразно
    if quant > 0:
        tn = np.arange(n) * fp / 1000.; to = np.interp(tn, kn_new, kn_old); ix = np.clip(to / (fp / 1000.), 0, n - 1); i0 = np.floor(ix).astype(int); i1 = np.minimum(i0 + 1, n - 1); w = (ix - i0)[:, None]
        SP = np.exp((1 - w) * np.log(SP[i0]) + w * np.log(SP[i1])); AP = (1 - w) * AP[i0] + w * AP[i1]; ev = (1 - w[:, 0]) * (F0[i0] > 0) + w[:, 0] * (F0[i1] > 0)
        F0 = np.where(ev > .5, np.interp(ix, np.arange(n), F0), 0.); edb = np.interp(ix, np.arange(n), edb)
    # --- синтез
    wav = pw.synthesize(np.ascontiguousarray(F0), np.ascontiguousarray(SP), np.ascontiguousarray(AP), SR, fp).astype(np.float64)
    # --- огибающая по оригиналу: громкость фразы = оригинал, но выровнена по нотам (юниты разной громкости)
    H = int(fp / 1000 * SR); nfr = len(wav) // H
    oe = 20 * np.log10(np.sqrt(np.convolve(wav ** 2, np.ones(4 * H) / (4 * H), 'same'))[:nfr * H:H] + 1e-9)
    ref = np.where(F0[:nfr] > 0, edb[:nfr], np.nan); r0 = np.nanmedian(ref); o0 = np.nanmedian(np.where(F0[:nfr] > 0, oe, np.nan))
    gdb = np.where(F0[:nfr] > 0, np.clip((ref - r0) - (oe - o0), -10., 10.), 0.); gdb = gaussian_filter1d(np.nan_to_num(gdb), 5)
    gl = np.interp(np.arange(len(wav)) / H, np.arange(nfr), gdb); wav = wav * 10 ** (gl / 20)
    # --- дыхание (опц.): шум 600–6500 Гц по огибающей оригинальных неозвончённых участков, тихо
    if breath > 0:
        from scipy.signal import butter, sosfilt
        sos = butter(2, [600, 6500], 'bandpass', fs=SR, output='sos'); r = np.random.default_rng(seed + 7); nz = sosfilt(sos, r.standard_normal(len(wav))); lvl = 10 ** ((np.median(oe[F0[:nfr] > 0]) - 22) / 20) if (F0[:nfr] > 0).any() else 0
        for b in A['breaths']:
            s, e = int(b['t0'] * SR), int(b['t1'] * SR); L = e - s
            if L < 1000 or e > len(wav): continue
            wv = np.hanning(L) ** 1.5; wav[s:e] += nz[s:e] * wv * lvl * breath * (1.0 if b['db'] > -40 else .5)
    wav = np.nan_to_num(wav); pk = np.abs(wav).max() + 1e-9; wav = wav / pk * .8
    ge = [(x['grid_err_ms'] - (quant * x['grid_err_ms'] if abs(x['grid_err_ms']) < 45 else 0)) for x in N] if quant > 0 else [x['grid_err_ms'] for x in N]
    info = dict(grid_err_med_abs_ms=round(float(np.median(np.abs(ge))), 1), grid_err_p90_abs_ms=round(float(np.percentile(np.abs(ge), 90)), 1), seed=seed, reg=reg, fs=fs, snap=snap, micro=micro, quant=quant, plan=plan, n_units=len(set(p['src'] + p['ch'] for p in plan)))
    return wav.astype(np.float32), info


def postclean(w, sr=SR, denoise_db=6.):
    """чистка: деноиз (мягкий), деклик, фейды краёв, мягкий де-эссер 5–9 кГц, ФВЧ 70 Гц"""
    import voice_clean as VC
    from scipy.signal import butter, sosfilt, sosfiltfilt
    x = w.astype(np.float32)
    if denoise_db > 0: x = VC.denoise(x, sr, max_db=denoise_db)
    x, nclk = VC.declick(x); x = sosfilt(butter(2, 70, 'highpass', fs=sr, output='sos'), x)
    # де-эссер: огибающая полосы 5–9 кГц, снижение, если шипящие > порога относительно основной полосы
    sib = sosfiltfilt(butter(2, [5000, 9000], 'bandpass', fs=sr, output='sos'), x); body = sosfiltfilt(butter(2, [300, 3000], 'bandpass', fs=sr, output='sos'), x)
    H = int(.01 * sr); k = len(x) // H; es = np.sqrt((sib[:k * H].reshape(k, H) ** 2).mean(1) + 1e-12); eb = np.sqrt((body[:k * H].reshape(k, H) ** 2).mean(1) + 1e-12)
    r = es / eb; thr = np.percentile(r[eb > np.percentile(eb, 40)], 85) if (eb > np.percentile(eb, 40)).any() else 1; red = np.clip(thr / np.maximum(r, 1e-9), .35, 1.)
    from scipy.ndimage import gaussian_filter1d
    g = np.interp(np.arange(len(x)) / H, np.arange(k) + .5, gaussian_filter1d(red, 1.5)); x = x - (sib * (1 - g)).astype(np.float32)
    x = VC.fade_edges(x, sr, 12.)
    return x.astype(np.float32), nclk


# ------------------------------------------------------------------ метрики
def metrics(A, voice, sr=SR, log=print, reg=-12):
    """согласие мелодии: pyin нового голоса против оригинала (сдвиг reg), DTW в центах, доля в ладу, p95 f0, HNR, разброс центроида по нотам, NaN"""
    import librosa
    x = librosa.resample(voice.astype(np.float32), orig_sr=sr, target_sr=22050)
    f0, vf, vp = librosa.pyin(x, fmin=80, fmax=700, sr=22050, frame_length=2048, hop_length=110, fill_na=np.nan)
    n = min(len(f0), A['n']); mo = np.array([np.nan if a is None else a for a in A['f0m']])[:n]; mn = hz2m(f0[:n]); res = {}
    # ошибка по кадрам при совпадении времён и DTW
    both = ~np.isnan(mo) & ~np.isnan(mn); d = (mn - (mo + reg))
    # октавные ошибки pyin на новой voice: сворачиваем разность в ±6
    dd = ((d + 6) % 12) - 6; res['frame_med_abs_cents'] = round(float(np.nanmedian(np.abs(dd[both]))) * 100, 1); res['frame_p90_abs_cents'] = round(float(np.nanpercentile(np.abs(dd[both]), 90)) * 100, 1)
    a = (mo[~np.isnan(mo)] + reg); b = mn[~np.isnan(mn)]
    if len(a) > 20 and len(b) > 20:
        D, wp = librosa.sequence.dtw(a[None], b[None], metric='euclidean'); e = np.array([((a[i] - b[j] + 6) % 12 - 6) for i, j in wp]) * 100
        res['dtw_med_abs_cents'] = round(float(np.median(np.abs(e))), 1); res['dtw_p90_abs_cents'] = round(float(np.percentile(np.abs(e), 90)), 1)
    # интервалы между соседними нотами: оригинал vs новый (по средним высотам нот в интервале нот)
    nb = []; ni = []
    for x_ in A['notes']:
        a0, a1 = x_['a'], min(x_['b'], n); seg = mn[a0:a1]; seg = seg[~np.isnan(seg)]
        if len(seg) >= 4: nb.append(float(np.median(seg))); ni.append(x_['midi'] + reg)
    nb = np.array(nb); ni = np.array(ni)
    if len(nb) > 3:
        dn = ((nb - ni + 6) % 12) - 6; res['note_med_abs_cents'] = round(float(np.median(np.abs(dn))) * 100, 1); res['note_within50'] = round(float(np.mean(np.abs(dn) < .5)), 3)
        di = np.diff(nb) - np.diff(ni); di = ((di + 6) % 12) - 6; res['interval_within50'] = round(float(np.mean(np.abs(di) < .5)), 3)
    vv = mn[~np.isnan(mn)]; scale = A['scale']
    res['in_scale_new'] = round(float(np.mean([min(abs((p - q + 6) % 12 - 6) for q in scale) < .5 for p in vv])), 3); res['in_scale_orig'] = A['stats']['in_scale_orig']
    res['f0_hz_p5_50_95'] = [round(float(a), 1) for a in np.nanpercentile(f0[:n], [5, 50, 95])]; res['p95_f0_ok'] = bool(res['f0_hz_p5_50_95'][2] <= 440)
    res['dur_ratio'] = round(len(voice) / sr / A['dur'], 3)
    # длительности нот: доля озвончённого времени (новое vs оригинал)
    res['voiced_new'] = round(float(np.mean(~np.isnan(f0[:n]))), 3); res['voiced_orig'] = A['stats']['voiced']
    # HNR (автокорреляция по озвончённым кадрам)
    h = []
    for i in np.where(~np.isnan(f0[:n]))[0][::6]:
        s0 = i * 110; fr = x[s0:s0 + 1024]
        if len(fr) < 1024: continue
        fr = fr - fr.mean(); ac = np.correlate(fr, fr, 'full')[1023:]; ac /= ac[0] + 1e-12; lag = int(22050 / f0[i]); w = ac[max(1, lag - 3):lag + 4].max()
        if 0 < w < 1: h.append(10 * np.log10(w / (1 - w + 1e-9)))
    res['hnr_db_med'] = round(float(np.median(h)), 1) if h else None
    # центроид по нотам (разброс между юнитами)
    cens = []
    for x_ in A['notes']:
        s0, s1 = int(x_['t0'] * 22050), int(x_['t1'] * 22050)
        if s1 - s0 > 2048: S = np.abs(librosa.stft(x[s0:s1], n_fft=1024, hop_length=256)).mean(1); fr_ = librosa.fft_frequencies(sr=22050, n_fft=1024); cens.append(float((fr_ * S).sum() / (S.sum() + 1e-9)))
    cens = np.array(cens); res['centroid_note_med_hz'] = round(float(np.median(cens))); res['centroid_note_cv'] = round(float(cens.std() / cens.mean()), 3)
    res['nan'] = int(np.isnan(voice).sum()); res['peak'] = round(float(np.abs(voice).max()), 3)
    # отличие тембра от оригинала (косинус средних MFCC; ниже = дальше)
    return res


def timbre_gap(orig_path, voice, sr=SR):
    import librosa
    a, _ = librosa.load(orig_path, sr=22050, mono=True); b = librosa.resample(voice.astype(np.float32), orig_sr=sr, target_sr=22050)
    def mf(y):
        S = librosa.feature.melspectrogram(y=y, sr=22050, n_fft=1024, hop_length=256, n_mels=40); e = S.sum(0); S = S[:, e > np.percentile(e, 50)]
        return np.log(S.mean(1) + 1e-9)
    ma, mb = mf(a), mf(b); ma -= ma.mean(); mb -= mb.mean(); return round(float(np.linalg.norm(ma - mb) / np.sqrt(len(ma))), 2)


# ------------------------------------------------------------------ сведение
def mix(voice_wav, beat_path, out, bpm=99.27, target=-11.0, vox_mid=9.0, log=print, dip=6.0, cap=6.0):
    import soundfile as sf, librosa
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server', 'daw')); import ext_track, track
    os.makedirs(out, exist_ok=True); W = lambda n: os.path.join(out, n)
    b, _ = librosa.load(beat_path, sr=SR, mono=False); b = np.atleast_2d(b).T if b.ndim == 1 else b.T
    v, _ = sf.read(voice_wav); v = _mono(v); n = max(len(b), len(v)); b = np.pad(b, ((0, n - len(b)), (0, 0))); v = np.pad(v, (0, n - len(v)))
    f = np.ones(len(b)); fo = int(.8 * SR); f[-fo:] = np.linspace(1, 0, fo); b = b * f[:, None]
    sf.write(W('beat.wav'), b.astype(np.float32), SR, subtype='PCM_24'); sf.write(W('vox.wav'), v.astype(np.float32), SR, subtype='PCM_24')
    vv, g = ext_track.finish_mix(W, bpm, n / SR, target, -3.0, vox_mid=vox_mid, log=log, chain=lambda i, o, bpm_: _vox_chain(i, o, bpm_), dip=dip, dip_stem=True, cap=cap, tp_max=-1.0)
    rep = dict(fader=round(vv, 1), master_gain=round(g, 1), lufs=round(track.lufs(W('mix.mp3')), 1), dur=round(n / SR, 1)); json.dump(rep, open(W('report.json'), 'w'), indent=1); return rep


def _vox_chain(i, o, bpm):
    """лёгкая сухая цепочка (голос уже синтезирован чисто): ФВЧ, присутствие, мягкий компрессор, короткая комната + эхо 3/16 тихо"""
    d = 60. / bpm * .75
    af = ('highpass=f=110,equalizer=f=300:t=q:w=1.2:g=-2,equalizer=f=1800:t=q:w=1.0:g=3,equalizer=f=3200:t=q:w=1.0:g=4,equalizer=f=7000:t=h:w=0.7:g=3,acompressor=threshold=-22dB:ratio=2.2:attack=15:release=120:makeup=3,'
          'asplit=2[d][w];[w]aecho=0.8:0.35:%d|%d:0.18|0.12,lowpass=f=6500,volume=0.55[e];[d][e]amix=inputs=2:normalize=0' % (int(d * 1000), int(d * 2000)))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', i, '-filter_complex', af.replace('asplit=2[d][w];', '[0:a]asplit=2[d][w];', 1) if False else '[0:a]' + af, '-ar', str(SR), o], check=True)


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('units'); p.add_argument('--bank', default='/tmp/bank_ru'); p.add_argument('--out', required=True)
    p = sub.add_parser('analyze'); p.add_argument('vocals'); p.add_argument('--out', required=True); p.add_argument('--bpm', type=float, default=99.27); p.add_argument('--phase', type=float, default=1.1671); p.add_argument('--tonic', type=int, default=7)
    p = sub.add_parser('build'); p.add_argument('an'); p.add_argument('units'); p.add_argument('--out', required=True); p.add_argument('--seed', type=int, default=1); p.add_argument('--reg', type=int, default=-12)
    p.add_argument('--fs', type=float, default=1.0); p.add_argument('--snap', type=float, default=1.0); p.add_argument('--micro', type=float, default=1.0); p.add_argument('--quant', type=float, default=0.0); p.add_argument('--clean', type=float, default=1.0)
    p.add_argument('--breath', type=float, default=1.0); p.add_argument('--orig', default=None, help='оригинал вокала для сравнения тембра'); p.add_argument('--metrics', action='store_true')
    p = sub.add_parser('mix'); p.add_argument('voice'); p.add_argument('beat'); p.add_argument('--out', required=True); p.add_argument('--bpm', type=float, default=99.27); p.add_argument('--target', type=float, default=-11.0); p.add_argument('--vox-mid', type=float, default=9.0); p.add_argument('--cap', type=float, default=6.0); p.add_argument('--dip', type=float, default=6.0)
    a = ap.parse_args()
    if a.cmd == 'units': build_units(a.bank, a.out)
    elif a.cmd == 'analyze': A = analyze(a.vocals, a.bpm, a.phase, a.tonic); json.dump(A, open(a.out, 'w')); print('->', a.out)
    elif a.cmd == 'build':
        import soundfile as sf
        A = json.load(open(a.an)); U = load_units(a.units); w, info = build(A, U, a.seed, a.reg, a.fs, a.snap, a.micro, a.quant, a.clean, a.breath); w, nclk = postclean(w); info['declick'] = nclk
        sf.write(a.out, w, SR, subtype='PCM_24'); json.dump(info, open(os.path.splitext(a.out)[0] + '.info.json', 'w'), default=str)
        if a.metrics:
            m = metrics(A, w, reg=a.reg)
            if a.orig: m['timbre_gap_logmel_rms'] = timbre_gap(a.orig, w)
            print(json.dumps(m, ensure_ascii=False)); json.dump(m, open(os.path.splitext(a.out)[0] + '.metrics.json', 'w'), indent=1)
    elif a.cmd == 'mix': print(json.dumps(mix(a.voice, a.beat, a.out, a.bpm, a.target, a.vox_mid, dip=a.dip, cap=a.cap)))


if __name__ == '__main__': main()
