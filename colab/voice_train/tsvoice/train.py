"""Обучение Matcha-TTS (MIT, github.com/shivammehta25/Matcha-TTS) с нуля на нашем паке. Мел — как у Vocos mel-24khz (MIT).

Возобновляется с Drive (ckpt/last.pt, запасной prev.pt). Сессия останавливается сама через session_minutes.
"""
import os, sys, json, math, time, shutil, subprocess, random
import numpy as np

from . import common as C
from . import textproc as T

MATCHA_COMMIT = 'bd4d90d93214b37f7a159cf205ae85762c2c10aa'
MATCHA_DIR = os.environ.get('TSV_MATCHA', '/content/Matcha-TTS')
DIFFUSERS_TRY = ['0.31.0', '0.30.3', '0.29.2', '0.27.2']


# ---------------- установка ----------------
def _pip(*pk):
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', *pk], check=True)


def _can_import():
    r = subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0, %r); from matcha.models.matcha_tts import MatchaTTS' % MATCHA_DIR],
                       capture_output=True, text=True)
    return r.returncode == 0, (r.stderr or '')[-600:]


def install_matcha():
    """Ставит зависимости, клонирует Matcha-TTS на закреплённый коммит, собирает cython monotonic_align, подбирает diffusers."""
    _pip('lightning', 'hydra-core', 'omegaconf', 'rich', 'gdown', 'wget', 'einops', 'conformer==0.3.2', 'Cython', 'vocos',
         'onnx', 'onnxruntime', 'soundfile', 'pandas', 'datacollective', 'transformers', 'accelerate')
    if not os.path.isdir(MATCHA_DIR):
        subprocess.run(['git', 'clone', '-q', 'https://github.com/shivammehta25/Matcha-TTS', MATCHA_DIR], check=True)
        subprocess.run(['git', '-C', MATCHA_DIR, 'checkout', '-q', MATCHA_COMMIT], check=True)
    if not any(f.startswith('core') and f.endswith('.so') for f in os.listdir(os.path.join(MATCHA_DIR, 'matcha/utils/monotonic_align'))):
        subprocess.run([sys.executable, 'setup.py', 'build_ext', '--inplace'], cwd=MATCHA_DIR, check=True)
    ok, err = _can_import()
    for v in DIFFUSERS_TRY:
        if ok:
            break
        C.log('импорт Matcha не вышел, пробую diffusers==' + v, err[-200:])
        _pip('diffusers==' + v)
        ok, err = _can_import()
    if not ok:
        raise RuntimeError('Matcha-TTS не импортируется:\n' + err)
    if MATCHA_DIR not in sys.path:
        sys.path.insert(0, MATCHA_DIR)
    C.log('Matcha-TTS готов')


# ---------------- модель ----------------
def build_model(cfg, n_spks, mel_mean=-5.5, mel_std=2.5):
    from omegaconf import OmegaConf
    from matcha.models.matcha_tts import MatchaTTS
    nf, sd = cfg['n_mels'], cfg['spk_emb_dim']
    encoder = OmegaConf.create({
        'encoder_type': 'RoPE Encoder',
        'encoder_params': {'n_feats': nf, 'n_channels': 192, 'filter_channels': 768, 'filter_channels_dp': 256, 'n_heads': 2,
                           'n_layers': 6, 'kernel_size': 3, 'p_dropout': 0.1, 'spk_emb_dim': sd, 'n_spks': 1, 'prenet': True},
        'duration_predictor_params': {'filter_channels_dp': 256, 'kernel_size': 3, 'p_dropout': 0.1}})
    decoder = OmegaConf.create({'channels': [256, 256], 'dropout': 0.05, 'attention_head_dim': 64, 'n_blocks': 1,
                                'num_mid_blocks': 2, 'num_heads': 2, 'act_fn': 'snakebeta'})
    cfm = OmegaConf.create({'name': 'CFM', 'solver': 'euler', 'sigma_min': 1e-4})
    return MatchaTTS(n_vocab=T.N_VOCAB, n_spks=n_spks, spk_emb_dim=sd, n_feats=nf, encoder=encoder, decoder=decoder, cfm=cfm,
                     data_statistics={'mel_mean': float(mel_mean), 'mel_std': float(mel_std)}, out_size=cfg['out_size'],
                     optimizer=None, scheduler=None, prior_loss=True, use_precomputed_durations=False)


def get_mel_fn(cfg, dev):
    """Точно та же функция признаков, что у предобученного Vocos mel-24khz (иначе вокодер не подойдёт)."""
    import torch
    try:
        from vocos import Vocos
        v = Vocos.from_pretrained('charactr/vocos-mel-24khz')
        fe = v.feature_extractor.to(dev).eval()
        return lambda w: fe(w), v
    except Exception as e:
        C.log('Vocos с HF недоступен (%s) — собственный мел (те же параметры), вокодер придётся брать позже' % str(e)[:80])
        import torchaudio
        m = torchaudio.transforms.MelSpectrogram(sample_rate=cfg['sr'], n_fft=cfg['n_fft'], hop_length=cfg['hop'],
                                                 n_mels=cfg['n_mels'], center=True, power=1).to(dev)
        return (lambda w: torch.log(torch.clip(m(w), min=1e-7))), None


# ---------------- данные ----------------
class DS:
    def __init__(self, meta, ids_list, rows):
        self.man, self.index, self.path = meta['man'], np.load(meta['index']), meta['audio']
        self.ids, self.rows, self.aud = ids_list, rows, None

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        import torch
        if self.aud is None:
            self.aud = np.memmap(self.path, dtype='<i2', mode='r')
        r = self.rows[i]
        s, l = self.index[r]
        x = np.asarray(self.aud[s:s + l], dtype=np.float32) / 32768.0
        return {'x': T.intersperse(self.ids[r]), 'wav': x, 'spk': self.man[r]['spk']}


def collate(batch):
    import torch
    B = len(batch)
    lx = max(len(b['x']) for b in batch)
    lw = max(len(b['wav']) for b in batch)
    x = torch.zeros(B, lx, dtype=torch.long)
    w = torch.zeros(B, lw)
    xl, wl = [], []
    for i, b in enumerate(batch):
        x[i, :len(b['x'])] = torch.tensor(b['x'])
        w[i, :len(b['wav'])] = torch.from_numpy(b['wav'])
        xl.append(len(b['x']))
        wl.append(len(b['wav']))
    return {'x': x, 'x_len': torch.tensor(xl), 'wav': w, 'wav_len': torch.tensor(wl), 'spk': torch.tensor([b['spk'] for b in batch])}


def prepare_data(cfg, meta):
    """Токены для всех клипов, разбиение train/val (96 клипов в val, по одному-два на диктора)."""
    from . import prep as PR
    T.load_cmudict(PR.ensure_cmudict())
    ids, ok = [], []
    for i, m in enumerate(meta['man']):
        t = T.encode(m['text'], m['lang'], allow_oov=True)
        ids.append(t)
        ok.append(t is not None and len(t) >= 4)
    rnd = random.Random(cfg['seed'])
    order = list(range(len(ids)))
    rnd.shuffle(order)
    val, seen = [], {}
    for i in order:
        if ok[i] and seen.get(meta['man'][i]['spk'], 0) < 1 and len(val) < 96:
            val.append(i)
            seen[meta['man'][i]['spk']] = 1
    vs = set(val)
    tr = [i for i in range(len(ids)) if ok[i] and i not in vs]
    return ids, tr, val


def to_mel(mel_fn, batch, dev, cfg, mean, std):
    import torch
    w, wl = batch['wav'].to(dev, non_blocking=True), batch['wav_len'].to(dev)
    with torch.no_grad():
        mel = mel_fn(w)                                   # (B, n_mels, T)
        yl = torch.clamp(wl // cfg['hop'] + 1, max=mel.shape[-1])
        mel = (mel - mean) / std
        T_ = mel.shape[-1]
        T4 = (T_ + 3) // 4 * 4
        if T4 != T_:
            mel = torch.nn.functional.pad(mel, (0, T4 - T_))
        mask = torch.arange(T4, device=dev)[None, :] < yl[:, None]
        mel = mel * mask[:, None, :]
    return mel, yl


def compute_stats(cfg, meta, ids, tr, mel_fn, dev, n=1200):
    import torch
    path = C.P('ckpt', 'stats.json')
    if os.path.exists(path):
        return json.load(open(path))
    ds = DS(meta, ids, tr)
    rnd = random.Random(7)
    pick = rnd.sample(range(len(ds)), min(n, len(ds)))
    s = s2 = cnt = 0.0
    for k in range(0, len(pick), 16):
        b = collate([ds[j] for j in pick[k:k + 16]])
        mel, yl = to_mel(mel_fn, b, dev, cfg, 0.0, 1.0)
        m = (torch.arange(mel.shape[-1], device=dev)[None, :] < yl[:, None]).float()[:, None, :]
        s += float((mel * m).sum()); s2 += float((mel * mel * m).sum()); cnt += float(m.sum()) * mel.shape[1]
    mean = s / cnt
    st = {'mel_mean': mean, 'mel_std': math.sqrt(max(s2 / cnt - mean * mean, 1e-6))}
    json.dump(st, open(path, 'w'))
    C.log('статистика мела:', st)
    return st


# ---------------- чекпойнты ----------------
def save_ckpt(model, opt, step, extra):
    import torch
    last, prev = C.P('ckpt', 'last.pt'), C.P('ckpt', 'prev.pt')
    tmp = C.P('ckpt', 'tmp.pt')
    torch.save({'model': model.state_dict(), 'opt': opt.state_dict(), 'step': step, **extra}, tmp)
    if os.path.exists(last):
        os.replace(last, prev)
    os.replace(tmp, last)
    try:
        os.sync()
    except Exception:
        pass


def load_ckpt(dev):
    import torch
    for n in ('last.pt', 'prev.pt'):
        p = C.P('ckpt', n)
        if os.path.exists(p):
            try:
                return torch.load(p, map_location=dev, weights_only=False), n
            except Exception as e:
                C.log('чекпойнт', n, 'не читается:', str(e)[:100])
    return None, None


def lr_at(cfg, step):
    w = min(1.0, (step + 1) / max(1, cfg['warmup']))
    f = min(1.0, step / max(1, cfg['total_steps']))
    return cfg['lr'] * w * (0.2 + 0.8 * 0.5 * (1 + math.cos(math.pi * f)))


# ---------------- цикл ----------------
def train(cfg, meta, session_minutes=200):
    import torch
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    if dev == 'cpu':
        C.log('ВНИМАНИЕ: нет GPU. Меню «Среда выполнения» -> «Сменить тип» -> T4.')
    torch.backends.cudnn.benchmark = False
    ids, tr, val = prepare_data(cfg, meta)
    mel_fn, _ = get_mel_fn(cfg, dev)
    st = compute_stats(cfg, meta, ids, tr, mel_fn, dev)
    n_spks = len(meta['speakers'])
    model = build_model(cfg, n_spks, st['mel_mean'], st['mel_std']).to(dev)
    n_par = sum(p.numel() for p in model.parameters())
    opt = torch.optim.Adam(model.parameters(), lr=cfg['lr'])
    ck, which = load_ckpt(dev)
    step = 0
    if ck is not None:
        if ck.get('n_spks') != n_spks:
            raise RuntimeError('число дикторов в чекпойнте (%s) не равно паку (%d): пак менялся — удалите ckpt/ или верните прежний пак' % (ck.get('n_spks'), n_spks))
        model.load_state_dict(ck['model'])
        opt.load_state_dict(ck['opt'])
        step = ck['step']
        C.log('возобновляю с шага', step, '(%s)' % which)
    C.log('параметров %.1f M, дикторов %d, клипов train %d / val %d, устройство %s' % (n_par / 1e6, n_spks, len(tr), len(val), dev))
    if step >= cfg['total_steps']:
        C.log('обучение уже завершено (%d шагов). Идите к экспорту.' % step)
        return step
    dl = torch.utils.data.DataLoader(DS(meta, ids, tr), batch_size=cfg['batch'], shuffle=True, num_workers=2, collate_fn=collate,
                                     drop_last=True, persistent_workers=True, pin_memory=(dev == 'cuda'))
    vdl = torch.utils.data.DataLoader(DS(meta, ids, val), batch_size=16, shuffle=False, num_workers=0, collate_fn=collate)
    model.train()
    t_end = time.time() + session_minutes * 60
    t_ck = time.time()
    t_log, s_log, acc = time.time(), step, np.zeros(3)
    n_acc, nan_cnt = 0, 0
    extra = {'n_spks': n_spks, 'stats': st, 'n_vocab': T.N_VOCAB, 'cfg': {k: cfg[k] for k in ('spk_emb_dim', 'n_mels', 'out_size')}}
    stop = False
    while not stop:
        for b in dl:
            for g in opt.param_groups:
                g['lr'] = lr_at(cfg, step)
            mel, yl = to_mel(mel_fn, b, dev, cfg, st['mel_mean'], st['mel_std'])
            x, xl, spk = b['x'].to(dev), b['x_len'].to(dev), b['spk'].to(dev)
            dur, pri, dif, _ = model(x=x, x_lengths=xl, y=mel, y_lengths=yl, spks=spk, out_size=cfg['out_size'])
            loss = dur + pri + dif
            if not torch.isfinite(loss):
                nan_cnt += 1
                opt.zero_grad(set_to_none=True)
                if nan_cnt > 50:
                    raise RuntimeError('слишком много NaN в loss — остановка (проверьте данные/lr)')
                continue
            opt.zero_grad(set_to_none=True)
            loss.backward()
            gn = torch.nn.utils.clip_grad_norm_(model.parameters(), cfg['grad_clip'])
            if not torch.isfinite(gn):
                opt.zero_grad(set_to_none=True)
                nan_cnt += 1
                continue
            opt.step()
            step += 1
            acc += np.array([float(dur), float(pri), float(dif)])
            n_acc += 1
            if step % 100 == 0:
                dt = time.time() - t_log
                sps = (step - s_log) / max(dt, 1e-6)
                a = acc / max(n_acc, 1)
                rem = (cfg['total_steps'] - step) / max(sps, 1e-6) / 3600
                C.log('шаг %d | dur %.3f prior %.3f flow %.3f | %.2f шаг/с | lr %.2e | до конца ~%.1f ч' % (
                    step, a[0], a[1], a[2], sps, lr_at(cfg, step), rem))
                acc[:] = 0; n_acc = 0; t_log = time.time(); s_log = step
            if step % cfg['val_every'] == 0:
                C.log('val:', validate(model, vdl, mel_fn, dev, cfg, st))
                model.train()
            now = time.time()
            if now - t_ck > cfg['ckpt_minutes'] * 60:
                save_ckpt(model, opt, step, extra)
                t_ck = now
                C.log('чекпойнт сохранён, шаг', step)
            if now > t_end or step >= cfg['total_steps']:
                stop = True
                break
    save_ckpt(model, opt, step, extra)
    C.log('сессия закончена на шаге %d из %d. %s' % (step, cfg['total_steps'],
          'ГОТОВО — запускайте экспорт.' if step >= cfg['total_steps'] else 'Запустите эту ячейку снова в новой сессии.'))
    return step


def validate(model, vdl, mel_fn, dev, cfg, st):
    import torch
    model.eval()
    tot, n = np.zeros(3), 0
    with torch.no_grad():
        for b in vdl:
            mel, yl = to_mel(mel_fn, b, dev, cfg, st['mel_mean'], st['mel_std'])
            d, p, f, _ = model(x=b['x'].to(dev), x_lengths=b['x_len'].to(dev), y=mel, y_lengths=yl, spks=b['spk'].to(dev), out_size=None)
            tot += np.array([float(d), float(p), float(f)]) * len(b['x'])
            n += len(b['x'])
    t = tot / max(n, 1)
    return 'dur %.3f prior %.3f flow %.3f' % tuple(t)
