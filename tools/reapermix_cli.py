#!/usr/bin/env python3
"""Сведение и мастеринг в Reaper одной командой (нужен Reaper: раннер ktrack.yml mode=reapermix, xvfb-run + /opt/REAPER/reaper).
python3 tools/reapermix_cli.py --beat DIR|FILE --vox FILE [--dbl FILE] --out DIR [--preset clean|dirty|wide] [--info beat_info.json] [--target -9.5] [--dur 40] [--wet|--dry] [--passes 6] [--no-listen]
--beat: папка с beat.wav/beat.mp3 и beat_info.json (как пишет tools/local_beat.py) или файл бита (тогда --info или --bpm). --vox: сухой стем (vox.wav / vox_dry) или готовый vox_fx (определяется по имени, либо --wet/--dry).
Выход в --out: mix.mp3, vox_stem.mp3, beat_stem.mp3 (бит с дакингом), report.json (проходы, LUFS/TP, fx_loaded, дакинг), mix_reaper.log, mix_project.rpp, listen.json/listen.txt."""
import os, sys, json, argparse, glob
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw'))
import reapermix

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--beat', required=True); ap.add_argument('--vox', required=True); ap.add_argument('--dbl'); ap.add_argument('--out', required=True)
    ap.add_argument('--preset', default='clean', choices=sorted(reapermix.PRESETS)); ap.add_argument('--info'); ap.add_argument('--bpm', type=float)
    ap.add_argument('--target', type=float, default=-9.5); ap.add_argument('--dur', type=float); ap.add_argument('--passes', type=int, default=6); ap.add_argument('--mid', type=float)
    g = ap.add_mutually_exclusive_group(); g.add_argument('--wet', action='store_true', help='голос уже обработан (vox_fx)'); g.add_argument('--dry', action='store_true')
    ap.add_argument('--diag', action='store_true', help='диагностика: соответствие значения огибающей ReaEQ и провала в дБ'); ap.add_argument('--no-listen', action='store_true'); ap.add_argument('--lang', default='ru')
    a = ap.parse_args(); b = a.beat; info = a.info
    if os.path.isdir(b):
        info = info or next(iter(glob.glob(os.path.join(b, '*info.json'))), None)
        b = next(p for p in (os.path.join(b, n) for n in ('beat.wav', 'beat.mp3', 'beat_dip.wav')) if os.path.exists(p))
    inf = json.load(open(info)) if info else {}
    if a.diag: reapermix.diag_duck_map(b, a.vox, a.out, inf); sys.exit(0)
    if a.bpm: inf['bpm'] = a.bpm
    rep = reapermix.reapermix(b, a.vox, a.out, dbl=a.dbl, info=inf, preset=a.preset, target=a.target, dur=a.dur, wet=True if a.wet else False if a.dry else None, want_mid=a.mid, passes=a.passes, listen=not a.no_listen, lang=a.lang)
    print(json.dumps({k: rep[k] for k in ('preset', 'lufs', 'tp', 'passes', 'ffmpeg_fix', 't')}, ensure_ascii=False))
