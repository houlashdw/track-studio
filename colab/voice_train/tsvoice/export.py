"""Экспорт в ONNX (Matcha fp16-веса + Vocos int8/fp16), эмбеддинги дикторов, оси ползунков, пресеты голосов, самопроверка."""
import os, io, re, json, math, time, shutil, subprocess, zipfile
import numpy as np

from . import common as C
from . import textproc as T
from . import acoustics as A

SR, HOP, NFFT = 24000, 256, 1024
CREDITS = """Ts-voice export — лицензии составляющих
- Код модели: Matcha-TTS (MIT, Shivam Mehta) https://github.com/shivammehta25/Matcha-TTS
- Вокодер: Vocos mel-24khz (MIT, Charactr Inc.; веса обучены на LibriTTS, CC BY 4.0) https://github.com/gemelo-ai/vocos
- Данные обучения: Mozilla Common Voice, русский (CC0 1.0); LibriTTS-R train-clean-100 (CC BY 4.0, Koizumi et al., 2023;
  источник — LibriVox, общественное достояние) https://openslr.org/141/
- Словарь произношений английского: CMUdict (BSD-2-Clause, Carnegie Mellon University), текст лицензии — CMUDICT_LICENSE.txt
- Итоговые голоса — смеси эмбеддингов дикторов (не копия одного человека); отдельные дикторы обучения не публикуются.
"""

ISTFT_PY = '''import numpy as np
def istft(mag, c, s, hop=256, n_fft=1024):
    """mag, c, s: (n_fft//2+1, T) выходы Vocos ONNX. center=True, окно Ханна (как torch.istft в Vocos mel-24khz)."""
    import librosa
    S = mag * (c + 1j * s)
    return librosa.istft(S, hop_length=hop, win_length=n_fft, window="hann", center=True)
'''


# ---------------- ONNX ----------------
def _torch_export(mod, args, path, **kw):
    import torch
    try:
        torch.onnx.export(mod, args, path, dynamo=False, **kw)
    except TypeError:
        torch.onnx.export(mod, args, path, **kw)


def export_matcha(model, path, n_steps=6, opset=15):
    """ONNX: вход x, x_lengths, scales=[температура, length_scale], spks=ВЕКТОР эмбеддинга (не id) -> mel, mel_lengths."""
    import torch
    from matcha.utils.model import denormalize, fix_len_compatibility, generate_path, sequence_mask

    class W(torch.nn.Module):
        def __init__(s, m, n):
            super().__init__()
            s.m, s.n = m, n

        def forward(s, x, x_lengths, scales, spks):
            temperature, length_scale = scales[0], scales[1]
            mu_x, logw, x_mask = s.m.encoder(x, x_lengths, spks)
            w = torch.exp(logw) * x_mask
            w_ceil = torch.ceil(w) * length_scale
            y_lengths = torch.clamp_min(torch.sum(w_ceil, [1, 2]), 1).long()
            y_max = y_lengths.max()
            y_max_ = fix_len_compatibility(y_max)
            y_mask = sequence_mask(y_lengths, y_max_).unsqueeze(1).to(x_mask.dtype)
            attn_mask = x_mask.unsqueeze(-1) * y_mask.unsqueeze(2)
            attn = generate_path(w_ceil.squeeze(1), attn_mask.squeeze(1)).unsqueeze(1)
            mu_y = torch.matmul(attn.squeeze(1).transpose(1, 2), mu_x.transpose(1, 2)).transpose(1, 2)
            dec = s.m.decoder(mu_y, y_mask, s.n, temperature, spks)
            dec = dec[:, :, :y_max]
            return denormalize(dec, s.m.mel_mean, s.m.mel_std), y_lengths

    model = model.eval().cpu()
    w = W(model, n_steps).eval()
    sd = model.spk_emb.weight.shape[1]
    x = torch.randint(1, T.N_VOCAB, (1, 50))
    args = (x, torch.LongTensor([50]), torch.tensor([0.667, 1.0]), torch.randn(1, sd))
    with torch.no_grad():
        _torch_export(w, args, path, input_names=['x', 'x_lengths', 'scales', 'spks'], output_names=['mel', 'mel_lengths'],
                      dynamic_axes={'x': {0: 'b', 1: 't'}, 'x_lengths': {0: 'b'}, 'spks': {0: 'b'}, 'mel': {0: 'b', 2: 't'},
                                    'mel_lengths': {0: 'b'}},
                      opset_version=opset, do_constant_folding=True)
    return path


def export_vocos(vocos, path, opset=17):
    """mel (1,100,T) -> mag, cos, sin (ISTFT делается вне ONNX: torch.istft не экспортируется)."""
    import torch

    class V(torch.nn.Module):
        def __init__(s, v):
            super().__init__()
            s.bb, s.out = v.backbone, v.head.out

        def forward(s, mel):
            h = s.bb(mel)
            x = s.out(h).transpose(1, 2)
            mag, p = x.chunk(2, dim=1)
            return torch.exp(mag).clamp(max=1e2), torch.cos(p), torch.sin(p)

    v = V(vocos.cpu().eval()).eval()
    with torch.no_grad():
        _torch_export(v, (torch.randn(1, 100, 80),), path, input_names=['mel'], output_names=['mag', 'cos', 'sin'],
                      dynamic_axes={'mel': {0: 'b', 2: 't'}, 'mag': {0: 'b', 2: 't'}, 'cos': {0: 'b', 2: 't'}, 'sin': {0: 'b', 2: 't'}},
                      opset_version=opset, do_constant_folding=True)
    return path


def half_store(src, dst, min_size=1024):
    """веса float32 -> float16 в файле (считается в float32 через Cast): размер вдвое меньше."""
    import onnx
    from onnx import numpy_helper, helper, TensorProto
    m = onnx.load(src)
    g = m.graph
    new_init, casts = [], []
    for t in list(g.initializer):
        if t.data_type == TensorProto.FLOAT and int(np.prod(t.dims)) >= min_size:
            a = numpy_helper.to_array(t).astype(np.float16)
            new_init.append(numpy_helper.from_array(a, t.name + '__h'))
            casts.append(helper.make_node('Cast', [t.name + '__h'], [t.name], to=TensorProto.FLOAT, name=t.name + '__cast'))
            g.initializer.remove(t)
    g.initializer.extend(new_init)
    for i, n in enumerate(casts):
        g.node.insert(i, n)
    onnx.save(m, dst)
    return dst


def quant_int8(src, dst):
    from onnxruntime.quantization import quantize_dynamic, QuantType
    quantize_dynamic(src, dst, weight_type=QuantType.QInt8, op_types_to_quantize=['MatMul'])
    return dst


def istft_np(mag, c, s):
    import librosa
    S = (mag * (c + 1j * s))[0]
    return librosa.istft(S, hop_length=HOP, win_length=NFFT, window='hann', center=True).astype(np.float32)


class OnnxTTS:
    """То, что потом повторит приложение: Matcha ONNX + Vocos ONNX + numpy ISTFT."""

    def __init__(self, matcha_path, vocos_path, providers=None):
        import onnxruntime as ort
        pr = providers or ['CPUExecutionProvider']
        so = ort.SessionOptions()
        so.intra_op_num_threads = 2
        self.m = ort.InferenceSession(matcha_path, so, providers=pr)
        self.v = ort.InferenceSession(vocos_path, so, providers=pr)

    def mel(self, ids, spk, length_scale=1.0, temp=0.667):
        x = np.array([T.intersperse(ids)], dtype=np.int64)
        out = self.m.run(None, {'x': x, 'x_lengths': np.array([x.shape[1]], np.int64),
                                'scales': np.array([temp, length_scale], np.float32),
                                'spks': np.asarray(spk, np.float32).reshape(1, -1)})
        return out[0]

    def wav(self, mel):
        mag, c, s = self.v.run(None, {'mel': mel.astype(np.float32)})
        y = istft_np(mag, c, s)
        m = np.abs(y).max()
        return y / m * 0.9 if m > 0 else y

    def say(self, text, lang, spk, length_scale=1.0, temp=0.667):
        ids = T.encode(text, lang, allow_oov=True)
        return self.wav(self.mel(ids, spk, length_scale, temp))


# ---------------- голоса ----------------
def blend(E, weights, renorm=True):
    """weights: {индекс_диктора: вес}; результат — вектор эмбеддинга (опционально с возвратом нормы к уровню обычных)."""
    idx = list(weights)
    w = np.array([weights[i] for i in idx], dtype=np.float64)
    w = w / w.sum()
    e = (E[idx] * w[:, None]).sum(0)
    if renorm:
        tn = float((np.linalg.norm(E[idx], axis=1) * w).sum())
        e = e * (tn / max(np.linalg.norm(e), 1e-6))
    return e.astype(np.float32)


def compute_axes(E, speakers):
    """Линейные направления в пространстве эмбеддингов: pitch (f0), bright (центроид), breath (hnr, знак «меньше = дышащий»), gender.
    Внутриязыковые (убираем средние по языкам). Единица оси = 1 стандартное отклонение свойства."""
    langs = np.array([s['lang'] for s in speakers])
    props = {'pitch': np.log2([max(s['f0'], 60) for s in speakers]),
             'bright': np.log([max(s['centroid'], 300) for s in speakers]),
             'breath': -np.array([s['hnr'] for s in speakers], dtype=float),
             'gender': np.array([1.0 if s['gender'] == 'female' else -1.0 for s in speakers])}
    ok = np.array([s['f0'] > 0 for s in speakers])
    out = {}
    X = E.astype(np.float64).copy()
    for l in set(langs):
        mk = langs == l
        X[mk] -= X[mk].mean(0)
    for name, p in props.items():
        p = p.astype(np.float64).copy()
        for l in set(langs):
            mk = (langs == l)
            p[mk] -= p[mk & ok].mean() if (mk & ok).any() else 0
        mk = ok
        Xa, pa = X[mk], p[mk]
        lam = 5.0 * Xa.shape[1]
        w = np.linalg.solve(Xa.T @ Xa + lam * np.eye(Xa.shape[1]), Xa.T @ pa)
        pred = Xa @ w
        r = float(np.corrcoef(pred, pa)[0, 1]) if pa.std() > 0 else 0.0
        std = float(pa.std())
        d = w / max(float(w @ w), 1e-9) * std      # сдвиг на d меняет предсказание свойства на 1 std
        out[name] = {'dir': d.astype(np.float32).tolist(), 'std': std, 'r_train': r,
                     'unit': {'pitch': 'log2 Hz', 'bright': 'ln Hz', 'breath': '-dB HNR', 'gender': '±1'}[name]}
    return out


def make_presets(E, speakers, seed=1234):
    rnd = np.random.RandomState(seed)

    def pick(lang, gender, k):
        pool = [i for i, s in enumerate(speakers) if s['lang'] == lang and s['gender'] == gender and s['f0'] > 0]
        pool = sorted(pool, key=lambda i: -speakers[i]['snr'])[: max(k * 4, 12)]
        return list(rnd.choice(pool, k, replace=False))

    out = []
    have = {s['lang'] for s in speakers}
    plan = [('ru_f', 'ru', 'female'), ('ru_m', 'ru', 'male'), ('en_f', 'en', 'female')]
    if 'ru' not in have:   # только английский: три разные смеси
        plan = [('en_f', 'en', 'female'), ('en_m', 'en', 'male'), ('en_f2', 'en', 'female')]
    for name, lang, g in plan:
        if lang not in have:
            continue
        ids = pick(lang, g, 4)
        w = rnd.dirichlet([2.0] * 4)
        w = np.clip(w, 0.1, 0.4)
        w = w / w.sum()
        out.append({'name': name, 'lang': lang, 'weights': {int(i): float(x) for i, x in zip(ids, w)}})
    return out


# ---------------- самопроверка ----------------
TEST = {'ru': ['Привет, как у тебя дела сегодня?', 'Ночью город не спит, огни горят над рекой.', 'Я иду вперёд и не смотрю назад.',
                'Музыка играет всё громче и громче.'],
        'en': ['Hello, how are you doing today?', 'The city never sleeps, and the lights burn over the river.',
               'I keep walking forward and never look back.', 'The music is getting louder and louder.']}


def _wnorm(t):
    t = t.lower().replace('ё', 'е')
    return [w for w in re.sub(r"[^a-zа-я' ]", ' ', t).split() if len(w) > 1]


def recall(ref, hyp):
    r, h = _wnorm(ref), _wnorm(hyp)
    if not r:
        return 0.0
    from collections import Counter
    c = Counter(h)
    hit = 0
    for w in r:
        if c[w] > 0:
            c[w] -= 1
            hit += 1
    return hit / len(r)


def whisper_recall(items, model='openai/whisper-small'):
    """items: [(wav24k, ref, lang)] -> список recall. Whisper (MIT) через transformers."""
    import torch
    from transformers import pipeline
    from scipy.signal import resample_poly
    asr = pipeline('automatic-speech-recognition', model=model, device=0 if torch.cuda.is_available() else -1)
    res = []
    for wav, ref, lang in items:
        w16 = resample_poly(wav, 2, 3).astype(np.float32)
        o = asr({'raw': w16, 'sampling_rate': 16000}, generate_kwargs={'language': {'ru': 'russian', 'en': 'english'}[lang], 'task': 'transcribe'})
        res.append((recall(ref, o['text']), o['text']))
    return res


REL = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/wespeaker_en_voxceleb_resnet34.onnx'


class SpkEmb:
    """Эмбеддинг диктора (wespeaker через sherpa-onnx): только измерительный инструмент, в экспорт не входит."""

    def __init__(self):
        import sherpa_onnx
        p = C.L('wespeaker.onnx')
        if not os.path.exists(p):
            subprocess.run(['curl', '-sfL', '-m', '300', '-o', p, REL], check=True)
        self.e = sherpa_onnx.SpeakerEmbeddingExtractor(sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=p, num_threads=2))

    def __call__(self, wav, sr=SR):
        s = self.e.create_stream()
        s.accept_waveform(sample_rate=sr, waveform=wav.astype(np.float32))
        s.input_finished()
        v = np.array(self.e.compute(s), dtype=np.float32)
        return v / (np.linalg.norm(v) + 1e-9)


def real_centroids(meta, n_per=3):
    """центроиды реальных дикторов обучения (для проверки «не похоже ни на одного»)."""
    idx = np.load(meta['index'])
    aud = np.memmap(meta['audio'], dtype='<i2', mode='r')
    by = {}
    for i, m in enumerate(meta['man']):
        if idx[i][1] > SR * 2:
            by.setdefault(m['spk'], []).append(i)
    se = SpkEmb()
    cents = np.zeros((len(meta['speakers']), 256), np.float32)
    dim = None
    out = {}
    for s, lst in by.items():
        embs = []
        for i in lst[:n_per]:
            st, ln = idx[i]
            embs.append(se(aud[st:st + ln].astype(np.float32) / 32768.0))
        c = np.mean(embs, 0)
        out[s] = c / (np.linalg.norm(c) + 1e-9)
    return se, out


def selfcheck(tts, E, speakers, presets, axes, meta=None, renorm=True, n_copy=12, seed=7):
    """Печатает и возвращает числа: слова (Whisper), «похожесть на реального» у смесей против копий, действие осей."""
    rep = {}
    rnd = np.random.RandomState(seed)
    # 1) Whisper recall: смеси
    items, tags = [], []
    for p in presets:
        e = blend(E, p['weights'], renorm)
        for t in TEST[p['lang']][:3]:
            items.append((tts.say(t, p['lang'], e), t, p['lang']))
            tags.append(p['name'])
    rr = whisper_recall(items)
    rep['recall_blend'] = {n: float(np.mean([r[0] for r, tg in zip(rr, tags) if tg == n])) for n in set(tags)}
    # то же с чистыми реальными дикторами (верхняя граница)
    items2, tags2 = [], []
    for lang in ('ru', 'en'):
        ids = [i for i, s in enumerate(speakers) if s['lang'] == lang]
        if not ids:
            continue
        for i in rnd.choice(ids, 3, replace=False):
            t = TEST[lang][0]
            items2.append((tts.say(t, lang, E[i]), t, lang))
            tags2.append(lang)
    r2 = whisper_recall(items2)
    rep['recall_single'] = {l: float(np.mean([r[0] for r, tg in zip(r2, tags2) if tg == l])) for l in set(tags2)}
    # 2) разный голос: f0/центроид у смесей
    rep['blend_voice'] = {}
    for p in presets:
        e = blend(E, p['weights'], renorm)
        st = A.voice_stats([tts.say(t, p['lang'], e) for t in TEST[p['lang']][:2]])
        rep['blend_voice'][p['name']] = st
    # 3) оси: сдвиг на ±2 std
    rep['axes'] = {}
    p0 = presets[0]
    e0 = blend(E, p0['weights'], renorm)
    for name, ax in axes.items():
        d = np.array(ax['dir'], np.float32)
        row = {}
        for a in (-2, 0, 2):
            ws = [tts.say(t, p0['lang'], e0 + a * d) for t in TEST[p0['lang']][:2]]
            st = A.voice_stats(ws)
            row[str(a)] = st
        rep['axes'][name] = row
    # 4) похожесть на реальных
    if meta is not None:
        try:
            se, cents = real_centroids(meta)
            keys = list(cents)
            M = np.stack([cents[k] for k in keys])
            rep['nearest_real_blend'] = {}
            for p in presets:
                e = blend(E, p['weights'], renorm)
                v = se(tts.say(TEST[p['lang']][1], p['lang'], e))
                cs = M @ v
                rep['nearest_real_blend'][p['name']] = float(cs.max())
            cp = []
            for i in rnd.choice(keys, min(n_copy, len(keys)), replace=False):
                lang = speakers[i]['lang']
                v = se(tts.say(TEST[lang][1], lang, E[i]))
                cs = M @ v
                cp.append(float(cs[keys.index(i)]))
            rep['own_copy_sim'] = float(np.mean(cp))
        except Exception as ex:
            rep['spk_check_error'] = str(ex)[:200]
    return rep


def print_report(rep):
    C.log('=== самопроверка ===')
    C.log('Whisper recall, смеси дикторов:', {k: round(v, 2) for k, v in rep['recall_blend'].items()})
    C.log('Whisper recall, одиночные дикторы (потолок):', {k: round(v, 2) for k, v in rep['recall_single'].items()})
    for k, v in rep['blend_voice'].items():
        if v:
            C.log('  голос %s: f0 %.0f Гц, центроид %.0f Гц, HNR %.1f дБ' % (k, v['f0'], v['centroid'], v['hnr']))
    for n, row in rep['axes'].items():
        try:
            key = {'pitch': 'f0', 'bright': 'centroid', 'breath': 'hnr', 'gender': 'f0'}[n]
            C.log('  ось %s (−2/0/+2): %s' % (n, ' / '.join('%.1f' % row[a][key] for a in ('-2', '0', '2'))), key)
        except Exception:
            C.log('  ось', n, 'не измерилась')
    if 'nearest_real_blend' in rep:
        C.log('похожесть смеси на ближайшего реального диктора (wespeaker cos):', {k: round(v, 2) for k, v in rep['nearest_real_blend'].items()},
              '| для сравнения копия реального:', round(rep.get('own_copy_sim', 0), 2))


# ---------------- сборка экспорта ----------------
def build_export(cfg, meta, ckpt_path=None, out_name=None, do_check=True, quant=True):
    import torch
    from . import train as TR
    dev = 'cpu'
    ck = torch.load(ckpt_path or C.P('ckpt', 'last.pt'), map_location=dev, weights_only=False)
    n_spks = ck['n_spks']
    model = TR.build_model(cfg, n_spks, ck['stats']['mel_mean'], ck['stats']['mel_std'])
    model.load_state_dict(ck['model'])
    model.eval()
    step = ck['step']
    out = C.P('export', out_name or ('ts_voice_step%d' % step))
    os.makedirs(out, exist_ok=True)
    tmp = C.L('exp_tmp')
    os.makedirs(tmp, exist_ok=True)
    E = model.spk_emb.weight.detach().cpu().numpy().astype(np.float32)
    speakers = meta['speakers']
    assert len(speakers) == len(E)
    # Matcha
    mp32 = os.path.join(tmp, 'matcha32.onnx')
    export_matcha(model, mp32, cfg['n_steps_export'])
    half_store(mp32, os.path.join(out, 'matcha_fp16w.onnx'))
    # Vocos
    from vocos import Vocos
    voc = Vocos.from_pretrained('charactr/vocos-mel-24khz')
    vp32 = os.path.join(tmp, 'vocos32.onnx')
    export_vocos(voc, vp32)
    vp16 = os.path.join(out, 'vocos_fp16w.onnx')
    half_store(vp32, vp16)
    vfinal = vp16
    rep = {'step': step, 'sizes_mb': {}}
    # проверка: ONNX-Matcha против torch при температуре 0 (детерминированно)
    _l0 = 'ru' if any(s['lang'] == 'ru' for s in speakers) else 'en'
    ids = T.encode(TEST[_l0][0], _l0)
    x = torch.tensor([T.intersperse(ids)])
    with torch.no_grad():
        o = model.synthesise(x, torch.tensor([x.shape[1]]), cfg['n_steps_export'], 0.0, torch.tensor([0]), 1.0)
    tts32 = OnnxTTS(os.path.join(out, 'matcha_fp16w.onnx'), vp16)
    mel = tts32.mel(ids, E[0], 1.0, 0.0)
    L = min(mel.shape[-1], o['mel'].shape[-1])
    rep['onnx_vs_torch_mel_maxabs'] = float(np.abs(mel[..., :L] - o['mel'].numpy()[..., :L]).max())
    rep['onnx_vs_torch_len'] = [int(mel.shape[-1]), int(o['mel'].shape[-1])]
    C.log('ONNX против torch (mel, T=0): макс. разница %.4f, длины %s' % (rep['onnx_vs_torch_mel_maxabs'], rep['onnx_vs_torch_len']))
    # int8 для Vocos (если звук почти не меняется)
    if quant:
        try:
            vq = os.path.join(tmp, 'vocos_int8.onnx')
            quant_int8(vp32, vq)
            vq_h = os.path.join(tmp, 'vocos_int8.onnx')
            a = OnnxTTS(os.path.join(out, 'matcha_fp16w.onnx'), vp16).wav(mel)
            b = OnnxTTS(os.path.join(out, 'matcha_fp16w.onnx'), vq).wav(mel)
            n = min(len(a), len(b))
            snr = 10 * np.log10((a[:n] ** 2).sum() / (((a[:n] - b[:n]) ** 2).sum() + 1e-12))
            rep['vocos_int8_snr_db'] = float(snr)
            C.log('Vocos int8: SNR к fp16 = %.1f дБ' % snr)
            if snr > 18:
                shutil.copy(vq, os.path.join(out, 'vocos_int8.onnx'))
                os.remove(vp16)
                vfinal = os.path.join(out, 'vocos_int8.onnx')
        except Exception as ex:
            C.log('int8 не получилось, остаётся fp16:', str(ex)[:150])
    for f in os.listdir(out):
        rep['sizes_mb'][f] = round(os.path.getsize(os.path.join(out, f)) / 1e6, 1)
    rep['total_onnx_mb'] = round(sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out) if f.endswith('.onnx')) / 1e6, 1)
    C.log('размер ONNX итого %.1f МБ' % rep['total_onnx_mb'], rep['sizes_mb'])
    tts = OnnxTTS(os.path.join(out, 'matcha_fp16w.onnx'), vfinal)
    # данные для приложения
    axes = compute_axes(E, speakers)
    presets = make_presets(E, speakers, cfg['seed'])
    np.save(os.path.join(out, 'spk_table.npy'), E)
    json.dump({'dim': int(E.shape[1]), 'speakers': [{'i': i, 'lang': s['lang'], 'gender': s['gender'], 'f0': round(s['f0']),
                                                      'centroid': round(s['centroid']), 'hnr': round(s['hnr'], 1)} for i, s in enumerate(speakers)],
               'table': np.round(E, 4).tolist()}, open(os.path.join(out, 'spk_table.json'), 'w'), separators=(',', ':'))
    json.dump(axes, open(os.path.join(out, 'axes.json'), 'w'), separators=(',', ':'))
    json.dump(presets, open(os.path.join(out, 'voices.json'), 'w'), indent=1)
    json.dump(T.symbols_json(), open(os.path.join(out, 'symbols.json'), 'w'), ensure_ascii=False)
    T.dump_cmudict_json(os.path.join(out, 'cmudict_min.json'), T.load_cmudict(os.path.join(C.P('data'), 'cmudict.dict')))
    shutil.copy(C.P('data', 'CMUDICT_LICENSE.txt'), os.path.join(out, 'CMUDICT_LICENSE.txt'))
    open(os.path.join(out, 'istft_ref.py'), 'w').write(ISTFT_PY)
    open(os.path.join(out, 'LICENSES.txt'), 'w', encoding='utf-8').write(CREDITS)
    json.dump({'sr': SR, 'hop': HOP, 'n_fft': NFFT, 'n_mels': cfg['n_mels'], 'spk_emb_dim': int(E.shape[1]), 'n_steps': cfg['n_steps_export'],
               'matcha': 'matcha_fp16w.onnx', 'vocos': os.path.basename(vfinal),
               'inputs': {'x': 'int64 [1,T] (intersperse blank 0)', 'x_lengths': 'int64 [1]', 'scales': 'float32 [temperature, length_scale]',
                          'spks': 'float32 [1,%d] эмбеддинг (смесь строк spk_table + оси)' % E.shape[1]},
               'blend_renorm': True, 'default_temperature': 0.667, 'step': step}, open(os.path.join(out, 'config.json'), 'w'), indent=1)
    # самопроверка
    if do_check:
        try:
            r = selfcheck(tts, E, speakers, presets, axes, meta)
            rep['selfcheck'] = r
            print_report(r)
        except Exception as ex:
            C.log('самопроверка упала:', repr(ex)[:300])
            rep['selfcheck_error'] = repr(ex)[:300]
    # образцы
    sd = os.path.join(out, 'samples')
    os.makedirs(sd, exist_ok=True)
    for p in presets:
        e = blend(E, p['weights'], True)
        for k, t in enumerate(TEST[p['lang']][:2]):
            A.encode_mp3(tts.say(t, p['lang'], e), os.path.join(sd, '%s_%d.mp3' % (p['name'], k)))
        A.encode_mp3(tts.say(TEST[p['lang']][2], p['lang'], e, length_scale=1.35), os.path.join(sd, '%s_slow.mp3' % p['name']))
    json.dump(rep, open(os.path.join(out, 'report.json'), 'w'), indent=1, ensure_ascii=False)
    zp = out + '.zip'
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
        for root, _, fs in os.walk(out):
            for f in fs:
                p = os.path.join(root, f)
                z.write(p, os.path.relpath(p, out))
    C.log('ГОТОВО:', zp, '(%.1f МБ)' % (os.path.getsize(zp) / 1e6))
    return zp, rep
