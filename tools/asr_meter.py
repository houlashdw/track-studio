#!/usr/bin/env python3
"""ASR-метр ясности голоса (только инструмент, в приложение не входит). Офлайн: sherpa-onnx + Whisper (мультиязычный, en/ru).
Установка (один раз):  pip install sherpa-onnx numpy soundfile scipy
  модели с GitHub-релизов (другие хосты в песочнице закрыты):
  https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-base.tar.bz2   (и -small)  → распаковать в $ASR_MODELS (по умолчанию /root/asr_models)
  контроль: apt install espeak-ng (формантный TTS с настоящей фонетикой)
Использование:
  python3 tools/asr_meter.py файл.wav|mp3 [--lang en|ru|both] [--model base|small] [--syl "ka ni mo ..."]
     → расшифровка по языкам, символьное сходство с ожидаемыми слогами (если дан --syl), доля речи/слогов в секунду
  python3 tools/asr_meter.py --control      → контроль метра: речь espeak-ng должна распознаваться ~100 %
Модуль: transcribe(x, sr, lang, model) , wer(ref, hyp), cer_sim(ref, hyp), words_score(...).
Честно о пределах: Whisper — языковая модель, а не фонетический детектор: на слогах без слов он «додумывает» слова (галлюцинации), а на хорошо
произнесённых словах — угадывает по контексту. Поэтому метрика = доля УЗНАННЫХ ТЕСТ-СЛОВ (известный текст, одно слово/фраза на кусок) и символьное
сходство с ожидаемыми слогами; это сравнительный показатель (до/после), не «оценка пения»."""
import sys, os, re, subprocess, difflib, argparse
import numpy as np, soundfile as sf
MODELS = os.environ.get('ASR_MODELS', '/root/asr_models')
_REC = {}
def _load(model, lang):
    k = (model, lang)
    if k in _REC: return _REC[k]
    import sherpa_onnx
    d = f'{MODELS}/sherpa-onnx-whisper-{model}'
    r = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=f'{d}/{model}-encoder.int8.onnx', decoder=f'{d}/{model}-decoder.int8.onnx', tokens=f'{d}/{model}-tokens.txt', language=lang, task='transcribe', num_threads=2, decoding_method='greedy_search')
    _REC[k] = r; return r
def to16k(x, sr):
    if x.ndim > 1: x = x.mean(1)
    x = x.astype(np.float32)
    if sr != 16000:
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(16000, int(sr)); x = resample_poly(x, 16000 // g, int(sr) // g).astype(np.float32)
    return x
def transcribe(x, sr, lang='en', model='base', pad=.4, norm=True):
    """→ (текст, символ-уверенность не доступна у whisper-greedy; возвращаем текст и длительность речи)"""
    x = to16k(x, sr)
    if norm:
        m = np.abs(x).max(); x = x / m * .7 if m > 1e-6 else x
    x = np.concatenate([np.zeros(int(pad * 16000), np.float32), x, np.zeros(int(pad * 16000), np.float32)])
    rec = _load(model, lang); s = rec.create_stream(); s.accept_waveform(16000, x); rec.decode_stream(s); return s.result.text.strip()
def load_any(path):
    if path.lower().endswith('.wav'):
        try: return sf.read(path)
        except Exception: pass
    out = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '1', '-ar', '16000', '-'], capture_output=True).stdout
    return np.frombuffer(out, np.float32), 16000
def norm_txt(t, lang):
    t = t.lower().replace('ё', 'е'); t = re.sub(r'[^a-zа-я0-9 ]', ' ', t); t = re.sub(r'\b(один|два|три|one|two|three)\b', lambda m: m.group(1), t); return ' '.join(t.split())
NUM = {'1': 'one', '2': 'two', '3': 'three', '1,': 'one'}
NUMRU = {'1': 'один', '2': 'два', '3': 'три'}
def canon(t, lang):
    t = norm_txt(t, lang); m = NUMRU if lang == 'ru' else NUM; return ' '.join(m.get(w, w) for w in t.split())
def wer(ref, hyp, lang='en'):
    r, h = canon(ref, lang).split(), canon(hyp, lang).split(); d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        p = d[:]; d[0] = i
        for j in range(1, len(h) + 1): d[j] = min(p[j] + 1, d[j - 1] + 1, p[j - 1] + (r[i - 1] != h[j - 1]))
    return d[len(h)] / max(1, len(r))
def cer_sim(ref, hyp):
    a, b = re.sub(r'[^a-zа-я]', '', norm_txt(ref, 'en')), re.sub(r'[^a-zа-я]', '', norm_txt(hyp, 'en'))
    return difflib.SequenceMatcher(None, a, b).ratio() if a or b else 0.0
def words_score(items, lang, model='base'):
    """items: [(ref_text, x, sr)] → (доля точных совпадений, средний WER, средний символьный ratio, список (ref, hyp))"""
    rows = []
    for ref, x, sr in items:
        hyp = transcribe(x, sr, lang, model); rows.append((ref, hyp, canon(ref, lang) == canon(hyp, lang), wer(ref, hyp, lang), cer_sim(ref, hyp)))
    n = max(1, len(rows)); return sum(r[2] for r in rows) / n, sum(r[3] for r in rows) / n, sum(r[4] for r in rows) / n, rows

# ---------- закрытый набор: Whisper-декодер с принудительным текстом (teacher forcing) ----------
# Свободная расшифровка Whisper на синтетике/пении почти всегда «(Bell)», «(поёт)», «[Music]» → шкала упирается в 0. Поэтому основная метрика — ОПОЗНАНИЕ
# в закрытом наборе: для клипа считаем log P(текст | аудио) для каждого слова набора (по 3–4 написаниям) и берём лучшее. Шанс = 1/N (5 слов → 20 %).
LANGID = {'en': 50259, 'ru': 50263}; SOT, EOT, TRANSCRIBE, NOTS = 50258, 50257, 50359, 50363
VARS = {'en': lambda w: [' ' + w, ' ' + w.capitalize(), ' ' + w.capitalize() + '.', ' ' + w.replace('one two three', '1, 2, 3').replace('one two three', '1 2 3')],
        'ru': lambda w: [' ' + w, ' ' + w.capitalize(), ' ' + w.capitalize() + '.', ' ' + w.replace('один два три', '1, 2, 3')]}
def _variants(w, lang):
    v = {' ' + w, ' ' + w.capitalize() + '.'}
    if w in ('one two three', 'один два три'): v = {' 1, 2, 3', ' ' + w}
    return sorted(v)
class WScorer:
    def __init__(self, model='base'):
        import onnxruntime as ort, base64, librosa
        d = f'{MODELS}/sherpa-onnx-whisper-{model}'; o = ort.SessionOptions(); o.intra_op_num_threads = 2; o.log_severity_level = 3
        self.enc = ort.InferenceSession(f'{d}/{model}-encoder.int8.onnx', o, providers=['CPUExecutionProvider']); self.dec = ort.InferenceSession(f'{d}/{model}-decoder.int8.onnx', o, providers=['CPUExecutionProvider'])
        sh = self.dec.get_inputs()[1].shape; self.nl, self.ctx, self.st = sh[0], sh[2], sh[3]
        self.tok = {}; self.maxl = 1
        for i, ln in enumerate(open(f'{d}/{model}-tokens.txt')):
            b = base64.b64decode(ln.split()[0]) if ln.split() else b''; self.tok.setdefault(b, i); self.maxl = max(self.maxl, len(b))
        self.mel = librosa.filters.mel(sr=16000, n_fft=400, n_mels=80); self.cache = {}
    def encode_txt(self, t):
        b = t.encode('utf-8'); out = []; i = 0
        while i < len(b):
            for L in range(min(self.maxl, len(b) - i), 0, -1):
                k = self.tok.get(b[i:i + L])
                if k is not None: out.append(k); i += L; break
            else: i += 1
        return out
    def mel_of(self, x16):
        n = 480000; x = np.zeros(n, np.float32); m = min(n, len(x16)); x[:m] = x16[:m]; w = np.hanning(401)[:-1].astype(np.float32)
        fr = np.lib.stride_tricks.sliding_window_view(np.pad(x, (200, 200), mode='reflect'), 400)[::160][:3001]; S = np.abs(np.fft.rfft(fr * w, axis=1)) ** 2
        mel = np.log10(np.maximum(self.mel @ S.T[:, :3000], 1e-10)); mel = np.maximum(mel, mel.max() - 8); return ((mel + 4) / 4).astype(np.float32)[None]
    def scores(self, x, sr, lang, cands, norm=True, pad=.3):
        x = to16k(x, sr)
        if norm: m = np.abs(x).max(); x = x / m * .7 if m > 1e-6 else x
        x = np.concatenate([np.zeros(int(pad * 16000), np.float32), x]); ck, cv = self.enc.run(None, {'mel': self.mel_of(x)})
        res = {}
        for w in cands:
            best = -1e9
            for v in _variants(w, lang):
                ids = self.encode_txt(v); tk = np.array([[SOT, LANGID[lang], TRANSCRIBE, NOTS] + ids + [EOT]], np.int64); z = np.zeros((self.nl, 1, self.ctx, self.st), np.float32)
                lg = self.dec.run(None, {'tokens': tk, 'in_n_layer_self_k_cache': z, 'in_n_layer_self_v_cache': z, 'n_layer_cross_k': ck, 'n_layer_cross_v': cv, 'offset': np.array([0], np.int64)})[0][0].astype(np.float64)
                lg -= lg.max(1, keepdims=True); lp = lg - np.log(np.exp(lg).sum(1, keepdims=True)); tgt = tk[0, 4:]; ll = float(np.mean([lp[3 + j, t] for j, t in enumerate(tgt)])); best = max(best, ll)
            res[w] = best
        return res
_WS = {}
def closed_set(items, lang, cands, model='base'):
    """items: [(ref, x, sr)] → (top1-доля, средняя апостериорная вероятность истинного слова, средняя маржа, [(ref, лучший, {слово: logP})])"""
    ws = _WS.get(model) or _WS.setdefault(model, WScorer(model)); scs = [ws.scores(x, sr, lang, cands) for ref, x, sr in items]
    mu = {c: float(np.mean([sc[c] for sc in scs])) for c in cands}   # центрирование по столбцам: убирает априорную «любимость» слов у Whisper (длина, частота)
    rows = []
    for (ref, x, sr), sc in zip(items, scs):
        v = np.array([sc[c] - mu[c] for c in cands]); pz = np.exp((v - v.max()) * 3.0); pz /= pz.sum(); ti = cands.index(ref); oth = max(sc[c] - mu[c] for c in cands if c != ref)
        rows.append((ref, cands[int(np.argmax(v))], float(pz[ti]), float(v[ti] - oth), sc))
    n = max(1, len(rows)); return sum(r[0] == r[1] for r in rows) / n, sum(r[2] for r in rows) / n, sum(r[3] for r in rows) / n, rows
CTRL = {'en': ['hello', 'one two three', 'music', 'light', 'night'], 'ru': ['привет', 'один два три', 'музыка', 'свет', 'ночь']}
def control(model='base'):
    """контроль метра: espeak-ng (формантный TTS, apt install espeak-ng) — тоже синтез, но с настоящей фонетикой; должен узнаваться ~100 %"""
    out = {}
    for lang, vo in (('en', 'en-us'), ('ru', 'ru')):
        items = []
        for w in CTRL[lang]:
            r = subprocess.run(['espeak-ng', '-v', vo, '-s', '120', '--stdout', w], capture_output=True).stdout; open('/tmp/_ctl.wav', 'wb').write(r); x, sr = sf.read('/tmp/_ctl.wav'); items.append((w, x.astype(np.float32), sr))
        out[lang] = words_score(items, lang, model) + (closed_set(items, lang, CTRL[lang], model),)
    return out
if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('file', nargs='?'); ap.add_argument('--lang', default='both'); ap.add_argument('--model', default='base'); ap.add_argument('--syl', default=''); ap.add_argument('--control', action='store_true'); ap.add_argument('--seg', type=float, default=0, help='резать на куски по N с (для длинных файлов)')
    a = ap.parse_args()
    if a.control:
        for lang, (rate, w, c, rows, cs) in control(a.model).items():
            print(f'контроль espeak {lang}: свободная расшифровка {rate*100:.0f} %, WER {w:.2f}; закрытый набор (5 слов, шанс 20 %): {cs[0]*100:.0f} %, P(истина) {cs[1]:.2f}, маржа {cs[2]:.2f}')
            for r in rows: print(f'   {r[0]!r} -> {r[1]!r} {"ok" if r[2] else "--"}')
        sys.exit(0)
    x, sr = load_any(a.file); dur = len(x) / sr; langs = ['en', 'ru'] if a.lang == 'both' else [a.lang]
    chunks = [x] if not a.seg else [x[int(i * a.seg * sr):int((i + 1) * a.seg * sr)] for i in range(int(np.ceil(dur / a.seg)))]
    for lang in langs:
        txt = ' | '.join(transcribe(c, sr, lang, a.model) for c in chunks); print(f'[{lang}] {txt}')
        if a.syl: print(f'   сходство с ожидаемыми слогами: {cer_sim(a.syl, txt):.2f}  (слогов/с речи: {len(a.syl.split())/max(dur,1e-6):.1f})')
