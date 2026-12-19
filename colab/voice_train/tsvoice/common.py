"""Пути, конфиг, лог. Все долгоживущие данные — на Google Drive (ROOT), временные — на локальном диске Colab (LOCAL)."""
import os, json, time, subprocess, shutil

ROOT = os.environ.get('TSV_ROOT', '/content/drive/MyDrive/ts_voice')
LOCAL = os.environ.get('TSV_LOCAL', '/content/tsv_local')

DEFAULT_CFG = {
    'version': 1,
    'sr': 24000, 'hop': 256, 'n_mels': 100, 'n_fft': 1024,           # = Vocos mel-24khz
    # --- данные ---
    'cv_ru_id': 'cmj8u3prj00o9nxxbg5pbn88l',       # Common Voice Scripted Speech 24.0 - Russian (CC0)
    'ru_speakers': 250, 'ru_min_per_spk': 8.0,     # минут на диктора
    'ru_cand_factor': 1.7, 'ru_pool_speakers': 420,
    'en_min_per_spk': 10.0, 'en_max_speakers': 247,
    'ru_dur': [1.6, 11.0], 'en_dur': [2.0, 14.0],
    'ru_cps': [7.0, 22.0], 'en_cps': [8.0, 22.0],  # символов в секунду (скорость речи)
    'ru_snr_min': 20.0, 'en_snr_min': 18.0, 'clip_max': 0.0005,
    'seed': 1234, 'min_spk_sec': 150,
    # --- модель ---
    'spk_emb_dim': 64, 'out_size': 188, 'n_steps_export': 6,
    # --- обучение ---
    'batch': 24, 'lr': 1.5e-4, 'warmup': 1000, 'total_steps': 120000,
    'ckpt_minutes': 15, 'val_every': 2000, 'grad_clip': 5.0,
}


def ensure_dirs():
    for d in ('data', 'ckpt', 'export', 'logs'):
        os.makedirs(os.path.join(ROOT, d), exist_ok=True)
    os.makedirs(LOCAL, exist_ok=True)


def P(*a):
    return os.path.join(ROOT, *a)


def L(*a):
    return os.path.join(LOCAL, *a)


def log(*a):
    s = time.strftime('%H:%M:%S ') + ' '.join(str(x) for x in a)
    print(s, flush=True)
    try:
        os.makedirs(P('logs'), exist_ok=True)
        with open(P('logs', 'train.log'), 'a', encoding='utf-8') as f:
            f.write(s + '\n')
    except OSError:
        pass


def load_cfg(overrides=None):
    """Первый запуск пишет config.json на Drive; дальше читаем его (чтобы данные/модель не разъезжались между сессиями).
    Параметры обучения (batch, lr, total_steps, ckpt_minutes) можно менять через overrides на лету."""
    ensure_dirs()
    path = P('config.json')
    cfg = dict(DEFAULT_CFG)
    if os.path.exists(path):
        cfg.update(json.load(open(path, encoding='utf-8')))
    else:
        if overrides:
            cfg.update({k: v for k, v in overrides.items() if k in DEFAULT_CFG})
        json.dump(cfg, open(path, 'w', encoding='utf-8'), indent=1)
    live = ('batch', 'lr', 'warmup', 'total_steps', 'ckpt_minutes', 'val_every', 'grad_clip', 'n_steps_export')
    for k, v in (overrides or {}).items():
        if k in live and v is not None:
            cfg[k] = v
    return cfg


def sh(cmd, check=True, **kw):
    log('$', cmd if isinstance(cmd, str) else ' '.join(cmd))
    return subprocess.run(cmd, shell=isinstance(cmd, str), check=check, **kw)


def free_gb(path='/'):
    return shutil.disk_usage(path).free / 1e9
