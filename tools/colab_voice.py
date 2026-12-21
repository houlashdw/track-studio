#!/usr/bin/env python3
"""Обучение своего TTS-голоса (colab/voice_train) на Colab через официальный `colab` CLI.
Подкоманды:
  status  [-s tsv]            жива ли сессия, шаг, loss, шаг/с, возраст чекпойнта
  start   [-s tsv]            залить код на УЖЕ созданную сессию, поставить зависимости, собрать en-пак, запустить обучение (nohup)
  pull    [-s tsv]            скачать свежий чекпойнт (модель+оптимизатор+шаг) в /home/claude/voice_ckpt/ (заменяет прежний)
  resume  [-s tsv]            новая сессия (colab new --gpu T4) -> код + чекпойнт -> пак -> обучение дальше
  export  [-s tsv]            экспорт на рантайме (ONNX+int8, axes.json, образцы, Whisper) и скачивание в /home/claude/voice_export/
  keepalive [-s tsv]          держать ядро «занятым» (иначе Colab гасит простаивающую сессию, обучение теряется) — запускать в фоне
  stop    [-s tsv]            остановить сессию
Ключи/токены не нужны (английский режим: Common Voice/MDC не используется). Данные и чекпойнты на диске рантайма (TSV_ROOT=/content/ts_voice).
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
CODE = os.path.join(os.path.dirname(HERE), 'colab', 'voice_train')
CKPT_DIR = os.environ.get('TSV_LOCAL_CKPT', '/home/claude/voice_ckpt')
EXP_DIR = os.environ.get('TSV_LOCAL_EXPORT', '/home/claude/voice_export')
ENV = 'export TSV_ROOT=/content/ts_voice TSV_LOCAL=/content/tsv_local PYTHONPATH=/content/code'
R = '/content/ts_voice'


def colab(*a, check=False, timeout=None):
    return subprocess.run(['colab', *a], capture_output=True, text=True, timeout=timeout, check=check)


def rsh(sess, cmd, timeout=900):
    """выполнить shell-команду на рантайме, вернуть stdout+stderr"""
    code = ('import subprocess\nr=subprocess.run(%s,shell=True,capture_output=True,text=True,executable="/bin/bash")\n'
            'print(r.stdout[-20000:]+r.stderr[-4000:])' % json.dumps(cmd))
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False) as f:
        f.write(code)
    try:
        r = colab('exec', '-s', sess, '-f', f.name, '--timeout', '0', timeout=timeout)
    finally:
        os.unlink(f.name)
    return (r.stdout + r.stderr).strip()


def alive(sess):
    r = colab('sessions')
    return ('[%s]' % sess) in r.stdout


def tar_code():
    p = tempfile.mktemp(suffix='.tgz')
    subprocess.run(['tar', 'czf', p, '-C', CODE, 'tsvoice'], check=True)
    return p


def push_code(sess):
    p = tar_code()
    colab('upload', '-s', sess, p, '/content/tsvoice.tgz', check=True)
    os.unlink(p)
    out = rsh(sess, 'mkdir -p /content/code %s && tar xzf /content/tsvoice.tgz -C /content/code && echo ok' % R)
    return 'ok' in out


def parse_log(txt):
    steps = re.findall(r'шаг (\d+) \| dur ([\d.]+) prior ([\d.]+) flow ([\d.]+) \| ([\d.]+) шаг/с', txt)
    vals = re.findall(r'val: (dur [\d. a-z]+)', txt)
    d = {}
    if steps:
        s = steps[-1]
        d.update(step=int(s[0]), dur=float(s[1]), prior=float(s[2]), flow=float(s[3]), sps=float(s[4]),
                 loss=round(float(s[1]) + float(s[2]) + float(s[3]), 3))
        d['loss_first'] = round(sum(map(float, steps[0][1:4])), 3)
    if vals:
        d['val'] = vals[-1]
    return d


def remote_status(sess):
    out = rsh(sess, 'tail -n 400 %s/logs/train.log 2>/dev/null; echo ==; ls -la --time-style=+%%H:%%M:%%S %s/ckpt 2>/dev/null; date +%%H:%%M:%%S; '
                    'pgrep -f "[t]svoice.cli train" >/dev/null && echo TRAIN_PROC=yes || echo TRAIN_PROC=no; nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader' % (R, R))
    return out


def cmd_status(a):
    if not alive(a.s):
        print('сессия %s: НЕТ (не в списке colab sessions)' % a.s)
        lp = os.path.join(CKPT_DIR, 'last.pt')
        print('локальный чекпойнт:', lp, '%.0f МБ' % (os.path.getsize(lp) / 1e6) if os.path.exists(lp) else 'нет',
              open(os.path.join(CKPT_DIR, 'step.txt')).read() if os.path.exists(os.path.join(CKPT_DIR, 'step.txt')) else '')
        return 1
    out = remote_status(a.s)
    d = parse_log(out)
    print('сессия %s: жива' % a.s)
    print(json.dumps(d, ensure_ascii=False))
    m = re.search(r'TRAIN_PROC=(\w+)', out)
    print('процесс обучения:', m.group(1) if m else '?')
    tail = out.split('==')[0].strip().splitlines()[-3:]
    print('\n'.join(tail))
    print(out.split('==')[-1].strip())
    return 0


BOOT = r'''
%s
cd /content
pip install -q librosa soundfile scipy pandas onnx onnxruntime sherpa-onnx > /content/pip.log 2>&1
python -m tsvoice.cli prep_en > /content/prep.log 2>&1 || exit 1
python -m tsvoice.cli train --minutes %d %s > /content/train.out 2>&1
'''


def cmd_start(a):
    if not push_code(a.s):
        print('код не залился')
        return 1
    extra = ('--steps %d ' % a.steps) if a.steps else ''
    extra += '--speakers %d ' % a.speakers if a.speakers else ''
    boot = BOOT % (ENV, a.minutes, extra)
    out = rsh(a.s, 'cat > /content/boot.sh <<"EOF"\n%s\nEOF\nnohup bash /content/boot.sh > /content/boot.log 2>&1 &\nsleep 2; echo launched' % boot)
    print(out)
    return 0


def cmd_pull(a):
    os.makedirs(CKPT_DIR, exist_ok=True)
    if not alive(a.s):
        print('сессии нет — тянуть нечего')
        return 1
    out = rsh(a.s, 'cd %s/ckpt && ls last.pt >/dev/null 2>&1 && cp -f last.pt pull.pt && python3 -c "import torch;c=torch.load(\'pull.pt\',map_location=\'cpu\',weights_only=False);print(\'STEP\',c[\'step\'])"' % R)
    m = re.search(r'STEP (\d+)', out)
    if not m:
        print('чекпойнта ещё нет:', out[-300:])
        return 1
    step = int(m.group(1))
    part = os.path.join(CKPT_DIR, 'last.pt.part')
    r = colab('download', '-s', a.s, R + '/ckpt/pull.pt', part)
    if not os.path.exists(part):
        print('скачивание не удалось:', (r.stdout + r.stderr)[-300:])
        return 1
    os.replace(part, os.path.join(CKPT_DIR, 'last.pt'))      # заменяет прежний (один чекпойнт на диске)
    for n in ('stats.json',):
        colab('download', '-s', a.s, R + '/ckpt/' + n, os.path.join(CKPT_DIR, n))
    colab('download', '-s', a.s, R + '/config.json', os.path.join(CKPT_DIR, 'config.json'))
    pk = os.path.join(CKPT_DIR, 'pack_v1.tar')
    if not os.path.exists(pk) and shutil.disk_usage(CKPT_DIR).free > 900e6:
        colab('download', '-s', a.s, R + '/data/pack_v1.tar', pk)
        colab('download', '-s', a.s, R + '/data/pack_stats.json', os.path.join(CKPT_DIR, 'pack_stats.json'))
    open(os.path.join(CKPT_DIR, 'step.txt'), 'w').write('step %d, %s\n' % (step, time.strftime('%Y-%m-%d %H:%M')))
    rsh(a.s, 'rm -f %s/ckpt/pull.pt' % R)
    print('чекпойнт: шаг %d, %.0f МБ -> %s/last.pt' % (step, os.path.getsize(os.path.join(CKPT_DIR, 'last.pt')) / 1e6, CKPT_DIR))
    return 0


def cmd_resume(a):
    lp = os.path.join(CKPT_DIR, 'last.pt')
    if alive(a.s):
        print('сессия %s ещё жива: resume не нужен (или сначала stop)' % a.s)
        return 1
    r = colab('new', '-s', a.s, '--gpu', 'T4')
    print((r.stdout + r.stderr)[-300:])
    if not alive(a.s):
        print('colab new не удалось')
        return 1
    rsh(a.s, 'mkdir -p %s/ckpt %s/data' % (R, R))
    if os.path.exists(lp):
        colab('upload', '-s', a.s, lp, R + '/ckpt/last.pt', check=True)
    pk = os.path.join(CKPT_DIR, 'pack_v1.tar')      # готовый пак (~370 МБ) — экономит ~45 мин подготовки данных
    if os.path.exists(pk):
        colab('upload', '-s', a.s, pk, R + '/data/pack_v1.tar', check=True)
        colab('upload', '-s', a.s, os.path.join(CKPT_DIR, 'pack_stats.json'), R + '/data/pack_stats.json')
    # keepalive внутри ядра (поток): не зависит от этой машины
    colab('exec', '-s', a.s, '-f', os.path.join(HERE, 'colab_kernel_keepalive.py'), '--timeout', '60')
    for n, rp in (('stats.json', R + '/ckpt/stats.json'), ('config.json', R + '/config.json')):
        p = os.path.join(CKPT_DIR, n)
        if os.path.exists(p):
            colab('upload', '-s', a.s, p, rp)
    return cmd_start(a)


def cmd_export(a):
    if not alive(a.s):
        print('сессии нет')
        return 1
    push_code(a.s)
    out = rsh(a.s, '%s; cd /content; python -m tsvoice.cli export > /content/export.log 2>&1; tail -n 40 /content/export.log | cut -c1-300; ls %s/export' % (ENV, R), timeout=3000)
    print(out[-5000:])
    z = re.findall(r'(ts_voice_step\d+)', out)
    if not z:
        return 1
    name = sorted(set(z))[-1]
    os.makedirs(EXP_DIR, exist_ok=True)
    zp = os.path.join(EXP_DIR, name + '.zip')
    colab('download', '-s', a.s, '%s/export/%s.zip' % (R, name), zp)
    if os.path.exists(zp):
        d = os.path.join(EXP_DIR, name)
        shutil.rmtree(d, ignore_errors=True)
        subprocess.run(['unzip', '-q', '-o', zp, '-d', d])
        print('экспорт: %s (%.1f МБ)' % (zp, os.path.getsize(zp) / 1e6))
    return 0


def cmd_keepalive(a):
    """Colab гасит сессию, если ядро простаивает (nohup-процесс активностью не считается): каждые N с тривиальный exec.
    Запускать в фоне на всё время обучения: python3 tools/colab_voice.py keepalive &"""
    while True:
        with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False) as f:
            f.write('import time\nprint("alive", time.strftime("%H:%M:%S"))\n')
        r = colab('exec', '-s', a.s, '-f', f.name, '--timeout', '60')
        os.unlink(f.name)
        if 'alive' not in (r.stdout + r.stderr):
            print(time.strftime('%H:%M:%S'), 'сессия не отвечает:', (r.stdout + r.stderr)[-150:], flush=True)
            if not alive(a.s):
                return 1
        time.sleep(a.every)


def cmd_stop(a):
    r = colab('stop', '-s', a.s)
    print((r.stdout + r.stderr)[-200:])
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['status', 'start', 'pull', 'resume', 'export', 'stop', 'keepalive'])
    ap.add_argument('-s', default='tsv')
    ap.add_argument('--minutes', type=int, default=230, help='длина сессии обучения')
    ap.add_argument('--every', type=int, default=150, help='keepalive: период, с')
    ap.add_argument('--steps', type=int, default=None)
    ap.add_argument('--speakers', type=int, default=None)
    a = ap.parse_args()
    sys.exit(globals()['cmd_' + a.cmd](a) or 0)


if __name__ == '__main__':
    main()
