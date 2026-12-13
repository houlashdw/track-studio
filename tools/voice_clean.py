#!/usr/bin/env python3
"""Чистка озвучки ElevenLabs (mp3 128 -> нет PCM на Starter): мягкий деноиз (спектральный гейт по шумовому профилю из пауз), де-клик, косинусные фейды и кроссфейды стыков.
  denoise(x, sr, max_db=7)  -> спектральный гейт: порог по профилю шума (медиана 10 % тишайших кадров + k·σ), маска мягкая (пол −max_db), сглаживание по времени/частоте; речь выше порога не трогается
  declick(x)                -> одиночные выбросы (>14 σ над медианным фильтром 5 отсчётов) заменяются медианой
  fade_edges(x, sr, ms)     -> косинусные фейды краёв (10–30 мс)
  xfade_join(a, b, sr, ms)  -> стык двух кусков равномощным кроссфейдом (перекрытие ms)
  noise_floor_db(x, sr)     -> уровень пауз (RMS 10 % тишайших 20-мс кадров), дБFS, для замера «до/после»"""
import numpy as np
from scipy.signal import stft, istft, medfilt
from scipy.ndimage import uniform_filter1d


def noise_floor_db(x, sr=44100):
    H = int(.02 * sr); k = len(x) // H
    if k < 5: return -120.
    e = np.sqrt((x[:k * H].reshape(k, H) ** 2).mean(1)); e = e[e > 1e-5]   # цифровые нули (паддинг секций) не считаем
    if len(e) < 5: return -120.
    return float(20 * np.log10(np.sort(e)[:max(2, len(e) // 10)].mean() + 1e-9))


def declick(x, thr=14.):
    x = np.asarray(x, np.float32); m = medfilt(x, 5); d = x - m; s = np.sqrt(uniform_filter1d(d ** 2, 2205) + 1e-12); bad = np.abs(d) > thr * s + 1e-3
    if bad.any():
        bad = uniform_filter1d(bad.astype(np.float32), 3) > 0; x = np.where(bad, m, x)
    return x.astype(np.float32), int(bad.sum())


def denoise(x, sr=44100, max_db=7., k_sigma=1.6, n_fft=1024):
    """мягкий спектральный гейт; max_db — максимальное подавление. Речь (выше порога) проходит без изменений, шипение/«электронный» хвост в паузах — вниз до max_db"""
    x = np.asarray(x, np.float32); hop = n_fft // 4
    f, t, Z = stft(x, sr, nperseg=n_fft, noverlap=n_fft - hop, boundary='zeros', padded=True); mag = np.abs(Z)
    en = mag.sum(0); q = np.argsort(en)[:max(4, len(en) // 10)]; mu = mag[:, q].mean(1); sd = mag[:, q].std(1)
    thr = (mu + k_sigma * sd)[:, None]
    # мягкая маска: 0 при mag<=thr/1.6, 1 при mag>=thr*1.6 (логарифмическая интерполяция)
    r = np.log(np.maximum(mag, 1e-9) / thr) / np.log(1.6); m = np.clip((r + 1) / 2, 0, 1); floor = 10 ** (-max_db / 20); m = floor + (1 - floor) * m
    m = uniform_filter1d(m, 3, axis=0)                       # по частоте
    a = np.minimum.accumulate(m[:, ::-1], axis=1)[:, ::-1] if False else m
    # по времени: быстрая атака (маска вверх сразу), спад ~60 мс
    rel = np.exp(-hop / sr / .06); out = m.copy()
    for i in range(1, m.shape[1]): out[:, i] = np.maximum(m[:, i], out[:, i - 1] * rel + floor * (1 - rel))
    out = np.maximum(out, np.roll(m, -1, axis=1) * 0 + floor)   # lookahead: маска не отстаёт от начала слога
    for i in range(m.shape[1] - 2, -1, -1): out[:, i] = np.maximum(out[:, i], out[:, i + 1] * .85)
    _, y = istft(Z * out, sr, nperseg=n_fft, noverlap=n_fft - hop); y = y[:len(x)]; y = np.pad(y, (0, len(x) - len(y)))
    return y.astype(np.float32)


def fade_edges(x, sr=44100, ms=15.):
    x = np.array(x, np.float32); n = min(int(ms * sr / 1000), len(x) // 2)
    if n > 1:
        w = .5 - .5 * np.cos(np.pi * np.arange(n) / n); x[:n] *= w; x[-n:] *= w[::-1]
    return x


def xfade_join(a, b, sr=44100, ms=20.):
    """a + b с перекрытием ms: равномощный (cos/sin) кроссфейд; если один из кусков короче — перекрытие сокращается"""
    n = min(int(ms * sr / 1000), len(a), len(b))
    if n < 2: return np.concatenate([a, b])
    t = np.arange(n) / (n - 1) * np.pi / 2; o = a[-n:] * np.cos(t) + b[:n] * np.sin(t); return np.concatenate([a[:-n], o, b[n:]]).astype(np.float32)
