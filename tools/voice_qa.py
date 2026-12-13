#!/usr/bin/env python3
"""Автопроверки готового трека (метрики, не вкус): голос соло (щелчки, повторы/галлюцинации Whisper, скачки тембра/уровня между фразами, пик), «малые динамики» (ФВЧ 300 / ФНЧ 8 кГц), моно-совместимость, глубина провала бита под голосом.
python3 tools/voice_qa.py --vox X_voxstem.mp3 --beat X_beatstem.mp3 [--mix X.mp3] [--hyp hyps.json] [--json out.json]
hyps.json: [{"ref": строка_исходника, "hyp": расшифровка_Whisper_подогнанного_голоса}] — без него повторы по Whisper считаются на самом стеме (--asr)."""
import os, sys, re, json, argparse
import numpy as np, librosa
from scipy.signal import butter, sosfilt, medfilt
from scipy.ndimage import uniform_filter1d
SR = 22050


def load(p, sr=SR, mono=True):
    y, _ = librosa.load(p, sr=sr, mono=mono); return y


def frames_db(x, H):
    k = len(x) // H; return 10 * np.log10((x[:k * H].reshape(k, H) ** 2).mean(1) + 1e-12)


def clicks(x, sr=SR, thr=14.):
    """щелчки в голосе соло: одиночные выбросы над медианным фильтром (как voice_clean.declick) в звучащих кадрах, число и на минуту"""
    m = medfilt(x, 5); d = x - m; s = np.sqrt(uniform_filter1d(d ** 2, int(sr * .05)) + 1e-12); bad = (np.abs(d) > thr * s + .004) & (np.abs(d) > .02)
    n = int((np.diff(np.r_[0, bad.astype(int)]) == 1).sum()); return dict(n=n, per_min=round(n / (len(x) / sr / 60), 2))


def phrases(x, sr=SR, gap=.18, floor_db=-45.):
    """фразы стема: разрез по паузам > gap (кадр 10 мс ниже floor_db относительно пика)"""
    H = int(.01 * sr); e = frames_db(x, H); act = e > e.max() + floor_db * 0 - 38; out = []; i = 0; k = len(act)
    while i < k:
        if not act[i]: i += 1; continue
        j = i; last = i
        while j < k and (j - last) * .01 < gap:
            if act[j]: last = j
            j += 1
        if (last - i) * .01 >= .25: out.append((i * H, (last + 1) * H))
        i = j
    return out


def jumps(x, sr=SR):
    """скачки между соседними фразами: центроид (Гц, по звучащим кадрам) и уровень (RMS дБ); флаг: центроид ×/÷ 1.5 или уровень > 6 дБ"""
    ph = phrases(x, sr); rows = []
    for a, b in ph:
        y = x[a:b]; S = np.abs(librosa.stft(y, n_fft=1024, hop_length=256)); fr = librosa.fft_frequencies(sr=sr, n_fft=1024); e = S.sum(0); v = e > e.max() * .3
        c = float((S[:, v] * fr[:, None]).sum() / (S[:, v].sum() + 1e-9)) if v.any() else 0.; rows.append((c, float(10 * np.log10((y ** 2).mean() + 1e-12))))
    lv0 = np.median([r[1] for r in rows]) if rows else 0.; rows = [r for r in rows if r[1] > lv0 - 15]   # хвосты ревера/дилея (≥15 дБ тише медианы) — не фразы
    if len(rows) < 2: return dict(n_phr=len(rows), cent_ratio_max=1., level_db_max=0., flags=0)
    cr = [max(a[0], b[0]) / max(min(a[0], b[0]), 1.) for a, b in zip(rows, rows[1:])]; lv = [abs(a[1] - b[1]) for a, b in zip(rows, rows[1:])]
    return dict(n_phr=len(rows), cent_ratio_max=round(max(cr), 2), cent_ratio_p90=round(float(np.percentile(cr, 90)), 2), level_db_max=round(max(lv), 1), level_db_p90=round(float(np.percentile(lv, 90)), 1), flags=int(sum((a > 1.5) or (b > 6) for a, b in zip(cr, lv))), cent_hz=[round(r[0]) for r in rows])


def norm_words(s): return re.sub(r'[^\w\s]', ' ', s.lower().replace('ё', 'е')).split()


def repeats(pairs):
    """повторы/галлюцинации по расшифровке Whisper: слово подряд ≥3 раза; лишние слова сверх длины исходника (доля)"""
    rep3 = 0; extra = 0; tot = 0
    for p in pairs:
        h = norm_words(p['hyp']); r = norm_words(p['ref']); tot += len(r)
        rep3 += sum(1 for i in range(len(h) - 2) if h[i] == h[i + 1] == h[i + 2])
        extra += max(0, len(h) - len(r) - 2)
    return dict(rep3=rep3, extra_words_frac=round(extra / max(tot, 1), 3), chunks=len(pairs))


def small_speakers(v, b, sr=SR):
    """эмуляция малых динамиков: ФВЧ 300 Гц + ФНЧ 8 кГц (4-го порядка) на обоих стемах; медиана (голос − бит) по звучащим кадрам 50 мс, дБ"""
    f = lambda x: sosfilt(butter(4, 8000, 'low', fs=sr, output='sos'), sosfilt(butter(4, 300, 'high', fs=sr, output='sos'), x)); n = min(len(v), len(b)); vf, bf = f(v[:n]), f(b[:n]); H = int(.05 * sr)
    ev, eb = frames_db(vf, H), frames_db(bf, H); act = ev > ev.max() - 30; return dict(small_spk_db=round(float(np.median((ev - eb)[act])), 2), act_frac=round(float(act.mean()), 2))


def band_diff(v, b, lo=1000, hi=4000, sr=SR):
    """голос − бит в полосе, медиана по звучащим кадрам (как listen.py)"""
    def band(x):
        S = np.abs(librosa.stft(x, n_fft=2048, hop_length=1024)) ** 2; fr = librosa.fft_frequencies(sr=sr, n_fft=2048); m = (fr >= lo) & (fr < hi); return 10 * np.log10(S[m].sum(0) + 1e-12)
    n = min(len(v), len(b)); bv, bb = band(v[:n]), band(b[:n]); act = bv > np.percentile(bv, 95) - 35; return round(float(np.median((bv - bb)[act])), 2)


def mono_check(p, sr=SR):
    """стерео -> моно: потеря мощности (дБ), корреляция L/R и потеря в 1–4 кГц (фазовые провалы: дубли/ревер/хорус)"""
    y, _ = librosa.load(p, sr=sr, mono=False)
    if y.ndim < 2: return dict(mono_loss_db=0., corr=1., mono_loss_1_4k_db=0.)
    L, R = y[0], y[1]; P = lambda a: (a ** 2).mean() + 1e-12; mono = (L + R) / 2; st = (P(L) + P(R)) / 2; bp = butter(4, [1000, 4000], 'band', fs=sr, output='sos')
    s14 = (P(sosfilt(bp, L)) + P(sosfilt(bp, R))) / 2; m14 = P(sosfilt(bp, mono))
    return dict(mono_loss_db=round(float(10 * np.log10(P(mono) / st)), 2), corr=round(float(np.corrcoef(L, R)[0, 1]), 3), mono_loss_1_4k_db=round(float(10 * np.log10(m14 / s14)), 2))


def peak_db(p):
    y, _ = librosa.load(p, sr=None, mono=False); return round(float(20 * np.log10(np.abs(y).max() + 1e-9)), 2)


def dip_depth(beat_dip, beat_ref, v, sr=SR):
    """глубина провала бита под голосом в 1–4 кГц: медиана (бит с провалом − бит без) по кадрам, где голос звучит; beat_ref = бит без провала"""
    n = min(len(beat_dip), len(beat_ref), len(v)); H = 1024
    def band(x):
        S = np.abs(librosa.stft(x[:n], n_fft=2048, hop_length=H)) ** 2; fr = librosa.fft_frequencies(sr=sr, n_fft=2048); m = (fr >= 1000) & (fr < 4000); return 10 * np.log10(S[m].sum(0) + 1e-12)
    d = band(beat_dip) - band(beat_ref); ev = frames_db(v[:n], H)[:len(d)]; d = d[:len(ev)]; act = ev > ev.max() - 25; return round(float(np.median(d[act])), 2)


def qa(vox, beat, mix=None, pairs=None, beat_ref=None):
    v = load(vox); b = load(beat); r = dict(clicks=clicks(v), jumps=jumps(v), small=small_speakers(v, b), band_1_4k_db=band_diff(v, b), vox_peak_db=peak_db(vox))
    if mix: r['mono_mix'] = mono_check(mix)
    r['mono_vox'] = mono_check(vox)
    if pairs: r['repeats'] = repeats(pairs)
    if beat_ref: r['dip_1_4k_db'] = dip_depth(b, load(beat_ref), v)
    return r


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--vox', required=True); ap.add_argument('--beat', required=True); ap.add_argument('--mix'); ap.add_argument('--hyp'); ap.add_argument('--beat-ref'); ap.add_argument('--json'); a = ap.parse_args()
    r = qa(a.vox, a.beat, a.mix, json.load(open(a.hyp, encoding='utf8')) if a.hyp else None, a.beat_ref); print(json.dumps(r, ensure_ascii=False, indent=1))
    if a.json: json.dump(r, open(a.json, 'w'), ensure_ascii=False, indent=1)


if __name__ == '__main__': main()
