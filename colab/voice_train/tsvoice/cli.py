"""Запуск без блокнота (colab CLI / ssh / nohup): python -m tsvoice.cli <setup|smoke|prep_en|train|export> [опции].
TSV_ROOT (данные/чекпойнты) по умолчанию лучше задать на локальный диск рантайма: TSV_ROOT=/content/ts_voice.
Режим «только английский»: MDC/Common Voice не нужны."""
import os, sys, json, argparse, shutil

from . import common as C


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['setup', 'smoke', 'prep_en', 'train', 'export', 'status'])
    ap.add_argument('--steps', type=int, default=None, help='total_steps')
    ap.add_argument('--minutes', type=int, default=200, help='длина сессии обучения, мин')
    ap.add_argument('--speakers', type=int, default=None, help='en_max_speakers (только при первой сборке)')
    ap.add_argument('--ckpt-min', type=float, default=None)
    ap.add_argument('--batch', type=int, default=None)
    a = ap.parse_args(argv)
    ov = {'total_steps': a.steps, 'ckpt_minutes': a.ckpt_min, 'batch': a.batch}
    ov = {k: v for k, v in ov.items() if v is not None}
    if a.speakers:
        ov['en_max_speakers'] = a.speakers
        ov['ru_speakers'] = 0
    cfg = C.load_cfg(ov)
    from . import train as TR
    if a.cmd == 'setup':
        TR.install_matcha()
    elif a.cmd == 'smoke':
        TR.install_matcha()
        from . import smoke
        smoke.run(cfg)
    elif a.cmd == 'prep_en':
        from . import prep as PR
        if PR.have_pack():
            C.log('пак уже есть:', open(C.P('data', 'pack_stats.json')).read())
            return
        work = C.L('prep')
        os.makedirs(work, exist_ok=True)
        tar = os.path.join(work, 'dl_en', 'train_clean_100.tar.gz')
        if not (os.path.exists(tar) and os.path.getsize(tar) > 7.5e9):
            tar = PR.download_libritts(os.path.join(work, 'dl_en'))
        PR.build_pack(cfg, tar, None, work)
        shutil.rmtree(work, ignore_errors=True)
    elif a.cmd == 'train':
        from . import prep as PR
        TR.install_matcha()
        meta = PR.decode_pack(cfg)
        C.log('дикторов:', len(meta['speakers']), '| клипов:', len(meta['man']))
        TR.train(cfg, meta, session_minutes=a.minutes)
    elif a.cmd == 'export':
        from . import prep as PR, export as EX
        TR.install_matcha()
        from . import textproc as T
        T.load_cmudict(PR.ensure_cmudict())
        meta = PR.decode_pack(cfg)
        zp, rep = EX.build_export(cfg, meta)
        print('ZIP', zp)


if __name__ == '__main__':
    main()
