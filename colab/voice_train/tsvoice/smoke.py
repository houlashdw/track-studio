"""Быстрая проверка перед долгим обучением: 2 шага на случайных данных + экспорт ONNX + запуск через onnxruntime.
Ловит несовместимость версий (Matcha/diffusers/torch/onnx) за 1-2 минуты, а не после 3 часов обучения."""
import os, time
import numpy as np
from . import common as C
from . import textproc as T


def run(cfg):
    import torch
    from . import train as TR
    from . import export as EX
    t0 = time.time()
    from . import prep as PR
    T.load_cmudict(PR.ensure_cmudict())
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    rnd = np.random.RandomState(0)
    n_spk = 4
    batch = []
    for i in range(4):
        n = int(24000 * (1.2 + 0.3 * i))
        t = np.arange(n) / 24000.0
        w = (0.2 * np.sin(2 * np.pi * (120 + 30 * i) * t) + 0.02 * rnd.randn(n)).astype(np.float32)
        ids = T.intersperse(T.encode('привет мир' if i % 2 == 0 else 'hello world', 'ru' if i % 2 == 0 else 'en', allow_oov=True))
        batch.append({'x': ids, 'wav': w, 'spk': i % n_spk})
    b = TR.collate(batch)
    mel_fn, voc = TR.get_mel_fn(cfg, dev)
    mel, yl = TR.to_mel(mel_fn, b, dev, cfg, -5.5, 2.5)
    model = TR.build_model(cfg, n_spk).to(dev)
    opt = torch.optim.Adam(model.parameters(), lr=1e-4)
    model.train()
    for k in range(2):
        d, p, f, _ = model(x=b['x'].to(dev), x_lengths=b['x_len'].to(dev), y=mel, y_lengths=yl, spks=b['spk'].to(dev), out_size=cfg['out_size'])
        loss = d + p + f
        assert torch.isfinite(loss), 'loss не конечен'
        opt.zero_grad()
        loss.backward()
        opt.step()
    C.log('смоук: 2 шага обучения OK (loss %.2f)' % float(loss))
    model.eval().cpu()
    tmp = C.L('smoke')
    os.makedirs(tmp, exist_ok=True)
    mp = os.path.join(tmp, 'm.onnx')
    EX.export_matcha(model, mp, n_steps=2)
    mh = EX.half_store(mp, os.path.join(tmp, 'm16.onnx'))
    ids = T.encode('привет', 'ru')
    x = torch.tensor([T.intersperse(ids)])
    with torch.no_grad():
        o = model.synthesise(x, torch.tensor([x.shape[1]]), 2, 0.0, torch.tensor([1]), 1.0)
    import onnxruntime as ort
    s = ort.InferenceSession(mh, providers=['CPUExecutionProvider'])
    E = model.spk_emb.weight.detach().numpy()
    mel_o = s.run(None, {'x': x.numpy(), 'x_lengths': np.array([x.shape[1]], np.int64), 'scales': np.array([0.0, 1.0], np.float32),
                         'spks': E[1:2]})[0]
    L = min(mel_o.shape[-1], o['mel'].shape[-1])
    diff = float(np.abs(mel_o[..., :L] - o['mel'].numpy()[..., :L]).max())
    C.log('смоук: Matcha ONNX против torch: макс. разница %.4f (длины %d/%d)' % (diff, mel_o.shape[-1], o['mel'].shape[-1]))
    assert diff < 0.5, 'ONNX Matcha расходится с torch'
    if voc is not None:
        vp = os.path.join(tmp, 'v.onnx')
        EX.export_vocos(voc, vp)
        vh = EX.half_store(vp, os.path.join(tmp, 'v16.onnx'))
        tts = EX.OnnxTTS(mh, vh)
        y = tts.wav(mel_o)
        assert np.isfinite(y).all() and len(y) > 1000, 'Vocos ONNX дал мусор'
        C.log('смоук: Vocos ONNX + ISTFT OK, %.2f с звука' % (len(y) / 24000))
    else:
        C.log('смоук: Vocos недоступен (нет HF) — вокодер не проверен')
    C.log('СМОУК-ТЕСТ ПРОЙДЕН за %.0f с' % (time.time() - t0))
    return True
