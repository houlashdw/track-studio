"""Выбор лучшего дубля голоса ACE: похож ли на «P2» (сгенерированный голос ElevenLabs Voice Design), разборчив ли, нет ли «призрака».
Опционально: нужны sherpa-onnx + модели (качаются с GitHub-релизов k2-fsa в $TS_VOXPICK_DIR). Нет пакета/моделей → score() вернёт None, конвейер идёт как раньше.
Потолок: эмбеддинг диктора обучен на речи, у пения (особенно в музыке после Demucs) косинус к речи P2 низкий (~0.1–0.3 против 0.9 у речи P2 с P2);
это сравнительный показатель между дублями, не «оценка клона». Клонирования реального человека нет: референс — только сгенерированный голос P2 (вектор лежит в p2_ref.json)."""
import os, json, re, subprocess, difflib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.environ.get('TS_VOXPICK_DIR', '/tmp/ts_voxpick')
REL = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/'
SPK = 'wespeaker_en_voxceleb_resnet34.onnx'
WH = 'sherpa-onnx-whisper-base'
_S = {}


def ensure():
    """скачать модели один раз (идемпотентно); → True, если всё есть"""
    os.makedirs(DIR, exist_ok=True)
    try:
        if not os.path.exists(f'{DIR}/{SPK}'):
            subprocess.run(['curl', '-sfL', '-m', '240', '-o', f'{DIR}/{SPK}', REL + 'speaker-recongition-models/' + SPK], check=True)
        if not os.path.exists(f'{DIR}/{WH}/base-tokens.txt'):
            subprocess.run(f'curl -sfL -m 300 {REL}asr-models/{WH}.tar.bz2 | tar xj -C {DIR}', shell=True, check=True)
        return os.path.exists(f'{DIR}/{WH}/base-tokens.txt') and os.path.getsize(f'{DIR}/{SPK}') > 1e6
    except Exception as e:
        print('voxpick: модели недоступны:', str(e)[:100], flush=True); return False


def _load():
    if 'ok' in _S: return _S['ok']
    try:
        import sherpa_onnx
        if not ensure(): raise RuntimeError('нет моделей')
        _S['ext'] = sherpa_onnx.SpeakerEmbeddingExtractor(sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=f'{DIR}/{SPK}', num_threads=4))
        _S['asr'] = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=f'{DIR}/{WH}/base-encoder.int8.onnx', decoder=f'{DIR}/{WH}/base-decoder.int8.onnx',
                                                               tokens=f'{DIR}/{WH}/base-tokens.txt', language='en', task='transcribe', num_threads=4)
        _S['ref'] = np.array(json.load(open(os.path.join(HERE, 'p2_ref.json')))['centroid'], np.float32); _S['ok'] = True
    except Exception as e:
        print('voxpick: выключен:', str(e)[:120], flush=True); _S['ok'] = False
    return _S['ok']


def _words(t): return [w for w in re.sub(r"[^a-z' ]", ' ', (t or '').lower()).split() if len(w) > 2]


def recall(expected, hyp):
    """доля ожидаемых слов (длиннее 2 букв), найденных в расшифровке (с учётом кратности)"""
    e, h = _words(expected), _words(hyp)
    if not e: return 0.0
    pool = list(h); ok = 0
    for w in e:
        m = difflib.get_close_matches(w, pool, 1, .8)
        if m: ok += 1; pool.remove(m[0])
    return ok / len(e)


def metrics(x, sr=16000):
    """x — моно float32 16 кГц → (hnr_дБ, доля озвонч., F0 p5/p50/p95, плоскостность верха, доля тишины-мусора)"""
    import librosa
    y = x.astype(np.float32); rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0]; loud = rms > max(rms.max() * .1, 1e-4)
    f0, vf, vp = librosa.pyin(y, fmin=70, fmax=700, sr=sr, frame_length=1024, hop_length=256)
    n = min(len(f0), len(loud)); f0, vf, vp, loud = f0[:n], vf[:n], vp[:n], loud[:n]
    vfrac = float(vf[loud].mean()) if loud.any() else 0.0
    ff = f0[vf & ~np.isnan(f0)]
    # HNR по автокорреляции на озвонченных кадрах
    hn = []
    for i in np.where(vf & loud)[0][::3]:
        s = y[i * 256:i * 256 + 1024]
        if len(s) < 1024 or not np.isfinite(f0[i]): continue
        s = s - s.mean(); c = np.correlate(s, s, 'full')[1023:]
        if c[0] <= 0: continue
        k = int(sr / f0[i]); lo, hi = max(1, int(k * .85)), min(len(c) - 1, int(k * 1.15) + 1); r = c[lo:hi].max() / c[0]; r = min(max(r, 1e-3), .999); hn.append(10 * np.log10(r / (1 - r)))
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=256)) ** 2
    hf = float(S[(librosa.fft_frequencies(sr=sr, n_fft=1024) > 4000)][:, :n][:, loud].sum() / (S[:, :n][:, loud].sum() + 1e-12)) if loud.any() else 0.0
    return dict(hnr=float(np.median(hn)) if hn else 0.0, vfrac=vfrac, f0=[float(v) for v in np.percentile(ff, [5, 50, 95])] if len(ff) > 10 else [0, 0, 0], hf=hf)


def score(path, lyrics='', lang='en', max_s=60):
    """дубль голоса (mp3/wav, сухой голос) → dict(sim, asr, hnr, vfrac, f0, hf, ghost, total) или None (инструмент недоступен)"""
    if not _load(): return None
    import librosa
    x, _ = librosa.load(path, sr=16000, mono=True)
    iv = librosa.effects.split(x, top_db=35); y = np.concatenate([x[a:b] for a, b in iv]) if len(iv) else x
    y = y[:max_s * 16000]
    if len(y) < 3 * 16000: return dict(total=-9.0, sim=0, asr=0, short=True)
    E = []
    for i in range(0, len(y) - 3 * 16000 + 1, 4 * 16000):
        s = _S['ext'].create_stream(); s.accept_waveform(16000, y[i:i + 6 * 16000]); s.input_finished(); v = np.array(_S['ext'].compute(s), np.float32); E.append(v / (np.linalg.norm(v) + 1e-9))
    sim = float(np.mean([e @ _S['ref'] for e in E])); selfc = float(np.mean(np.array(E) @ np.array(E).T)) if len(E) > 1 else 1.0   # selfc — устойчивость тембра внутри дубля
    hyp = []
    for i in range(0, len(y), 25 * 16000):
        z = y[i:i + 25 * 16000]; z = z / (np.abs(z).max() + 1e-9) * .7; z = np.concatenate([np.zeros(6400, np.float32), z, np.zeros(6400, np.float32)])
        st = _S['asr'].create_stream(); st.accept_waveform(16000, z); _S['asr'].decode_stream(st); hyp.append(st.result.text)
    asr = recall(lyrics, ' '.join(hyp)) if lyrics and lang == 'en' else 0.0
    m = metrics(y)
    # «призрак»: шумно/бесстолбово — низкая гармоничность, мало озвонченных кадров, много верха (дыхание/шипение)
    ghost = float(np.clip((9 - m['hnr']) / 9, 0, 1) * .5 + np.clip((.6 - m['vfrac']) / .6, 0, 1) * .3 + np.clip((m['hf'] - .25) / .35, 0, 1) * .2)
    total = 2.0 * sim + .8 * asr + .3 * selfc - 1.0 * ghost
    return dict(total=round(total, 3), sim=round(sim, 3), asr=round(asr, 3), selfc=round(selfc, 3), ghost=round(ghost, 3), hnr=round(m['hnr'], 1), vfrac=round(m['vfrac'], 2),
                f0=[round(v) for v in m['f0']], hf=round(m['hf'], 3), hyp=' '.join(hyp)[:160])
