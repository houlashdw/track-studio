"""Трек без Modal: бит и сведение — здесь (раннер GitHub, Reaper на CPU), голос ACE — на бесплатной видеокарте Kaggle.
python3 tools/ktrack.py <pack_dir> <out_dir> <seed> [genre] [lyrics.txt]
Окружение: KAGGLE_USERNAME/KAGGLE_KEY (секреты), PUSH_URL — адрес git для ветки с зашифрованным заданием."""
import os, sys, json, base64, time, subprocess, tempfile, secrets, glob, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server')); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'tools'))
import modal_ace, track

KU = os.environ['KAGGLE_USERNAME']; REPO = 'houlashdw/track-studio'


def run(c, **kw): return subprocess.run(c, shell=isinstance(c, str), check=True, text=True, capture_output=True, **kw).stdout


def kaggle_lego_many(qs):
    """все дубли голоса — одним запуском ноутбука Kaggle (по очереди на одной T4)"""
    t0 = time.time(); d = tempfile.mkdtemp()
    slug = 'tsv-' + secrets.token_hex(3); KREF = KU + '/' + slug   # каждый раз новый ноутбук: новая версия старого висела в очереди
    fl = ['job.json']
    if os.environ.get('TS_REFAB'):   # A/B внутри запуска: нечётные дубли (TS_REFAB=all — все) с референсом тембра (сгенерированный голос P2 или другие сгенерированные вокалы, не реальный человек), чётные — без
        RF = [f for f in (os.environ.get('TS_REF_FILE') or '').split(',') if f] or [os.path.join(ROOT, 'tools', 'eleven', 'p2_ref.mp3')]   # TS_REF_FILE: список через запятую, дубль i берёт RF[i % n]
        RB = [base64.b64encode(open(f, 'rb').read()).decode() for f in RF]
        qs = [dict(q, ref_b64=RB[i % len(RB)]) if (os.environ['TS_REFAB'] == 'all' or i % 2) else q for i, q in enumerate(qs)]
    if qs[0].get('beat_b64'): open(d + '/beat.mp3', 'wb').write(base64.b64decode(qs[0]['beat_b64'])); fl.insert(0, 'beat.mp3')
    json.dump([{k: v for k, v in q.items() if k != 'beat_b64'} for q in qs], open(d + '/job.json', 'w'), ensure_ascii=False)
    if os.path.exists('/tmp/adapters.tar'): shutil.copy('/tmp/adapters.tar', d); fl.append('adapters.tar')   # адаптер голоса едет внутри задания (датасет к ноутбуку подвешивал очередь)
    run(['tar', '-czf', d + '/job.tgz', '-C', d] + fl)
    P = secrets.token_hex(24)   # пароль задания живёт только в коде приватного ноутбука и в памяти этого процесса
    run(['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-salt', '-in', d + '/job.tgz', '-out', d + '/job.enc', '-pass', 'pass:' + P])
    g = d + '/git'; os.makedirs(g); shutil.copy(d + '/job.enc', g)
    run('git init -q -b kjob && git config user.name gha && git config user.email gha@users.noreply.github.com && git add -A && git commit -q -m job', cwd=g)
    run(['git', 'push', '-q', '-f', os.environ['PUSH_URL'], 'kjob'], cwd=g); sha = run('git rev-parse HEAD', cwd=g).strip()
    url = f'https://raw.githubusercontent.com/{REPO}/{sha}/job.enc'
    k = d + '/k'; os.makedirs(k)
    open(k + '/main.py', 'w').write('import os; os.environ.update(JOB_URL=%r, JOB_PASS=%r)\n' % (url, P) + open(os.path.join(ROOT, 'colab', 'kaggle_voice_job.py')).read())
    json.dump({'id': KREF, 'title': slug, 'code_file': 'main.py', 'language': 'python', 'kernel_type': 'script', 'is_private': True,
               'enable_gpu': True, 'enable_internet': True, 'dataset_sources': [],
               'competition_sources': [], 'kernel_sources': []}, open(k + '/kernel-metadata.json', 'w'))
    def push():
        print(run(['kaggle', 'kernels', 'push', '-p', k])[-300:], flush=True)   # GPU по умолчанию (явный тип T4 висел в очереди)
    push(); time.sleep(30); st = ''
    while time.time() - t0 < float(os.environ.get('TS_KWAIT') or 55) * 60:
        try: st = run(['kaggle', 'kernels', 'status', KREF]).strip().splitlines()[-1]
        except subprocess.CalledProcessError as e: st = 'status? ' + (e.stdout or '')[-100:]
        if st != getattr(kaggle_lego_many, '_st', None) or int(time.time() - t0) % 600 < 20: print('KST %4.0f с  %s' % (time.time() - t0, st), flush=True)
        kaggle_lego_many._st = st
        if any(x in st.lower() for x in ('complete', 'error', 'cancel')): break
        time.sleep(20)
    o = d + '/out'; os.makedirs(o); subprocess.run(['kaggle', 'kernels', 'output', KREF, '-p', o], capture_output=True, text=True)
    for lg in glob.glob(o + '/*.log'): print(open(lg, errors='replace').read()[-2500:], flush=True)
    takes = [open(f, 'rb').read() for f in sorted(glob.glob(o + '/take*.mp3'))]
    subprocess.run(['kaggle', 'kernels', 'delete', KREF, '-y'], capture_output=True)   # убрать ноутбук: не копить сессии и не занимать слоты GPU
    print('Kaggle: дублей %d за %.0f с' % (len(takes), time.time() - t0), flush=True)
    return takes


if __name__ == '__main__':
    pack, out, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]); os.makedirs(out, exist_ok=True)
    q = dict(seed=seed, genre=sys.argv[4] if len(sys.argv) > 4 else 'auto', lang='auto')
    if len(sys.argv) > 5 and os.path.exists(sys.argv[5]): q['lyrics'] = open(sys.argv[5]).read()
    if len(sys.argv) > 6 and sys.argv[6].strip(): q['style'] = sys.argv[6].strip()
    if os.environ.get('MODE') == 'instr': q['instrumental'] = True   # только бит и сведение в Reaper на раннере, без голоса (Kaggle не нужен)
    if os.environ.get('MODE') == 'song':   # целая песня от ACE: без бита и Reaper, 2 дубля с разными сидами одним запуском Kaggle
        g = q['genre']; g = 'rage' if g == 'auto' else g
        cap = g + ' song, female vocal, ' + q.get('style', '') + ', anime vocaloid tint'
        takes = kaggle_lego_many([dict(task='song', seed=seed + 7919 * i, caption=cap, lyrics=q.get('lyrics', ''), lang='unknown', duration=75, steps=40) for i in range(2)])
        for i, t in enumerate(takes):
            open('/tmp/raw.mp3', 'wb').write(t)
            run(['ffmpeg', '-v', 'error', '-y', '-i', '/tmp/raw.mp3', '-af', 'loudnorm=I=-10:TP=-1:LRA=11', '-ar', '44100', '-b:a', '192k', f'{out}/track_s{seed}_{i + 1}.mp3'])
        print('готово song:', len(takes), flush=True); sys.exit(0 if takes else 1)
    work = tempfile.mkdtemp(prefix='trk')
    if os.environ.get('MODE') == 'localbeat':   # бит — из локального движка (headless Chrome), BEAT_PROMPT/BEAT_SEED; сведение ffmpeg, Reaper не нужен
        import local_beat; q['ext_render'] = lambda sh: local_beat.render(work + '/lb', os.environ.get('BEAT_PROMPT', 'phonk dark 808'), int(os.environ.get('BEAT_SEED') or seed), sh, 'beat_s%+d' % sh)
        q['lang'] = os.environ.get('TS_LANG') or ('ru' if q.get('lyrics') else q['lang'])
    mp3, info, V, seed = modal_ace.build_track(q, kaggle_lego_many, pack, os.path.join(ROOT, 'app', 'smp'), work, track)
    tag = os.environ.get('TS_TAG', ''); open(f'{out}/track_s{seed}{tag}.mp3', 'wb').write(mp3)
    os.makedirs(out + '/st', exist_ok=True)
    for n in ('beat.mp3', 'vox_raw.mp3', 'vox_fx.mp3', 'mix.log') + tuple(os.path.basename(f) for f in glob.glob(work + '/vox_raw[0-9]*.mp3')):   # все дубли голоса — для сравнения
        if os.path.exists(os.path.join(work, n)): shutil.copy(os.path.join(work, n), f'{out}/st/s{seed}{tag}_{n}')
    json.dump(dict(info, voice=V['timbre'], lang=V['lang'], voice_preset=V['preset']), open(f'{out}/st/s{seed}{tag}_info.json', 'w'), ensure_ascii=False, indent=1, default=float)
    print('готово:', f'{out}/track_s{seed}{tag}.mp3', flush=True)
