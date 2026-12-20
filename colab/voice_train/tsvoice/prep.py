"""Данные: LibriTTS-R train-clean-100 (CC BY 4.0, en) + Common Voice ru (CC0) -> отфильтрованный «пак» (ogg + manifest) на Drive.

Пак собирается ОДИН раз (≈1 ч). В следующих сессиях пак берётся с Drive (decode_pack), скачивать корпуса заново не нужно.
"""
import os, re, json, glob, math, random, shutil, hashlib, subprocess, tarfile, time
import numpy as np
from multiprocessing import Pool

from . import common as C
from . import textproc as T
from . import acoustics as A

OPENSLR = ['https://openslr.elda.org/resources/141/', 'https://openslr.org/resources/141/',
           'https://openslr.trmal.net/resources/141/', 'https://us.openslr.org/resources/141/']   # порядок по скорости с Colab (elda ~11 МБ/с, trmal ~2)
CMU_URL = 'https://raw.githubusercontent.com/cmusphinx/cmudict/master/cmudict.dict'
CMU_LIC = 'https://raw.githubusercontent.com/cmusphinx/cmudict/master/LICENSE'
PACK_TAR = 'pack_v1.tar'

_W = {}   # состояние воркера


def _winit(cfg, cmu_path):
    _W['cfg'] = cfg
    T.load_cmudict(cmu_path)


# ---------------- общая обработка одного диктора ----------------
def process_speaker(task):
    """task = dict(spk, lang, items=[(uid, path, text)], out_dir, cap_min, loader). Возвращает (speaker_record|None, [utt])."""
    cfg = _W['cfg']
    lang, spk, items, out_dir = task['lang'], task['spk'], task['items'], task['out_dir']
    dmin, dmax = cfg[lang + '_dur']
    cmin, cmax = cfg[lang + '_cps']
    snr_min = cfg[lang + '_snr_min']
    cands = []
    for uid, path, text in items:
        ids = T.encode(text, lang)
        if ids is None:
            continue
        norm = T.norm_ru(text) if lang == 'ru' else T.norm_en_text(text)
        try:
            x = A.decode_ffmpeg(path) if task['loader'] == 'ffmpeg' else _load_wav(path)
        except Exception:
            x = None
        if x is None or len(x) < A.SR:
            continue
        x = A.trim_silence(x)
        d = len(x) / A.SR
        if not (dmin <= d <= dmax):
            continue
        nch = len(re.sub(r'[^a-zа-яё]', '', norm))
        if not (cmin <= nch / d <= cmax):
            continue
        m = A.metrics(x)
        if m['snr'] < snr_min or m['clip'] > cfg['clip_max']:
            continue
        cands.append((m['snr'], uid, x, norm, m))
    if not cands:
        return None, []
    cands.sort(key=lambda c: -c[0])
    cap = task['cap_min'] * 60.0
    got, tot, utts = [], 0.0, []
    for snr, uid, x, norm, m in cands:
        if tot >= cap:
            break
        y = A.normalize(x)
        fn = os.path.join(out_dir, uid + '.ogg')
        A.encode_ogg(y, fn)
        utts.append({'id': uid, 'spk': spk, 'lang': lang, 'text': norm, 'dur': round(len(y) / A.SR, 3),
                     'snr': round(m['snr'], 1), 'hf': round(m['hf'], 1)})
        got.append(y)
        tot += len(y) / A.SR
    if tot < cfg['min_spk_sec']:   # меньше 2,5 минут — диктор не нужен
        for u in utts:
            os.remove(os.path.join(out_dir, u['id'] + '.ogg'))
        return None, []
    st = A.voice_stats(got[:6]) or {'f0': 0.0, 'centroid': 0.0, 'hnr': 0.0}
    rec = {'name': spk, 'lang': lang, 'gender': task.get('gender', '?'), 'f0': st['f0'], 'centroid': st['centroid'],
           'hnr': st['hnr'], 'snr': float(np.median([u['snr'] for u in utts])), 'hf': float(np.median([u['hf'] for u in utts])),
           'minutes': round(tot / 60, 2), 'n': len(utts)}
    return rec, utts


def _load_wav(path):
    import soundfile as sf
    x, sr = sf.read(path, dtype='float32', always_2d=False)
    if x.ndim > 1:
        x = x.mean(1)
    if sr != A.SR:
        from scipy.signal import resample_poly
        g = math.gcd(sr, A.SR)
        x = resample_poly(x, A.SR // g, sr // g).astype(np.float32)
    return x


# ---------------- загрузки ----------------
def ensure_cmudict():
    p = C.P('data', 'cmudict.dict')
    if not os.path.exists(p):
        C.sh(['curl', '-sSL', '--retry', '3', '-o', p, CMU_URL])
        C.sh(['curl', '-sSL', '--retry', '3', '-o', C.P('data', 'CMUDICT_LICENSE.txt'), CMU_LIC])
    return p


def download_libritts(dest_dir):
    os.makedirs(dest_dir, exist_ok=True)
    out = os.path.join(dest_dir, 'train_clean_100.tar.gz')
    ok = False
    for base in OPENSLR:
        r = subprocess.run(['curl', '-L', '-C', '-', '--retry', '5', '--retry-delay', '5', '--fail', '-o', out,
                            base + 'train_clean_100.tar.gz'])
        if r.returncode == 0:
            ok = True
            try:
                md = subprocess.run(['curl', '-sSL', '--fail', base + 'md5sum.txt'], capture_output=True, text=True).stdout
                want = [l.split()[0] for l in md.splitlines() if 'train_clean_100' in l]
                if want:
                    got = hashlib.md5()
                    with open(out, 'rb') as f:
                        for ch in iter(lambda: f.read(1 << 24), b''):
                            got.update(ch)
                    if got.hexdigest() != want[0]:
                        C.log('md5 не сошёлся, пробую другое зеркало')
                        os.remove(out)
                        ok = False
                        continue
            except Exception as e:
                C.log('md5 не проверен:', e)
            break
    if not ok:
        raise RuntimeError('LibriTTS-R: не скачалось ни с одного зеркала')
    # speakers.tsv из doc.tar.gz (пол дикторов)
    for base in OPENSLR:
        r = subprocess.run(['curl', '-sSL', '--fail', '-o', os.path.join(dest_dir, 'doc.tar.gz'), base + 'doc.tar.gz'])
        if r.returncode == 0:
            break
    return out


def download_cv(cfg, api_key, dest_dir):
    """Common Voice ru через Mozilla Data Collective. Возвращает путь к архиву. Ключ только в окружении сессии."""
    os.environ['MDC_API_KEY'] = api_key
    from datacollective import get_dataset_details, download_dataset
    d = get_dataset_details(cfg['cv_ru_id'])
    s = str(d).lower()
    C.log('набор:', getattr(d, 'filename', None), '| размер ГБ:', (getattr(d, 'sizeBytes', 0) or 0) / 1e9)
    if 'cc0' not in s and 'cc-0' not in s and 'creative commons zero' not in s:
        raise RuntimeError('В описании набора не видно CC0 — остановка (проверьте cv_ru_id). Описание: ' + s[:400])
    size = (getattr(d, 'sizeBytes', 0) or 0) / 1e9
    if size and C.free_gb(dest_dir) < size * 1.1 + 12:
        raise RuntimeError('Мало места на диске Colab: нужно ~%.0f ГБ, свободно %.0f ГБ' % (size * 1.1 + 12, C.free_gb(dest_dir)))
    os.makedirs(dest_dir, exist_ok=True)
    path = download_dataset(cfg['cv_ru_id'], download_directory=dest_dir, show_progress=True, max_download_attempts=6)
    return str(path)


# ---------------- LibriTTS-R ----------------
def prep_en(cfg, tar_path, work, out_dir, speakers_tsv=None):
    cmu = ensure_cmudict()
    ex = os.path.join(work, 'en_x')
    if not os.path.isdir(ex) or not os.listdir(ex):
        os.makedirs(ex, exist_ok=True)
        C.sh(['tar', '-xzf', tar_path, '-C', ex, '--wildcards', '*.wav', '*.normalized.txt'])
    gender = _read_libri_gender(os.path.join(os.path.dirname(tar_path), 'doc.tar.gz'), work)
    spk_dirs = sorted(glob.glob(os.path.join(ex, '**', '[0-9]*'), recursive=True))
    spk_dirs = [d for d in spk_dirs if os.path.isdir(d) and re.fullmatch(r'\d+', os.path.basename(d)) and
                glob.glob(os.path.join(d, '*', '*.wav'))]
    rnd = random.Random(cfg['seed'])
    rnd.shuffle(spk_dirs)
    tasks = []
    for d in spk_dirs[: cfg['en_max_speakers']]:
        sid = os.path.basename(d)
        items = []
        for w in sorted(glob.glob(os.path.join(d, '*', '*.wav'))):
            tp = w[:-4] + '.normalized.txt'
            if not os.path.exists(tp):
                continue
            items.append(('en_' + os.path.basename(w)[:-4], w, open(tp, encoding='utf-8').read().strip()))
        rnd.shuffle(items)
        tasks.append({'spk': 'en_' + sid, 'lang': 'en', 'items': items[:200], 'out_dir': out_dir, 'cap_min': cfg['en_min_per_spk'],
                      'loader': 'wav', 'gender': gender.get(sid, '?')})
    return _run(tasks, cfg, cmu, 'en')


def _read_libri_gender(doc_tar, work):
    g = {}
    try:
        d = os.path.join(work, 'en_doc')
        os.makedirs(d, exist_ok=True)
        with tarfile.open(doc_tar) as t:
            t.extractall(d, filter='data') if hasattr(tarfile, 'data_filter') else t.extractall(d)
        for f in glob.glob(os.path.join(d, '**', 'speakers.tsv'), recursive=True) + glob.glob(os.path.join(d, '**', 'SPEAKERS.txt'), recursive=True):
            for line in open(f, encoding='utf-8', errors='ignore'):
                p = re.split(r'[\t|]\s*|\s+', line.strip())
                if len(p) >= 2 and p[0].isdigit() and p[1] in ('F', 'M'):
                    g[p[0]] = 'female' if p[1] == 'F' else 'male'
    except Exception as e:
        C.log('пол дикторов LibriTTS не прочитан:', e)
    return g


# ---------------- Common Voice ru ----------------
def prep_ru(cfg, archive, work, out_dir):
    import pandas as pd
    cmu = ensure_cmudict()
    ex = os.path.join(work, 'cv_x')
    os.makedirs(ex, exist_ok=True)
    tsv = glob.glob(os.path.join(ex, '**', 'validated.tsv'), recursive=True)
    if not tsv:
        C.sh(['tar', '-xzf', archive, '-C', ex, '--wildcards', '*/validated.tsv', 'validated.tsv'], check=False)
        tsv = glob.glob(os.path.join(ex, '**', 'validated.tsv'), recursive=True)
    if not tsv:
        raise RuntimeError('в архиве не найден validated.tsv')
    tsv = tsv[0]
    prefix = os.path.relpath(os.path.dirname(tsv), ex)
    prefix = '' if prefix == '.' else prefix
    df = pd.read_csv(tsv, sep='\t', quoting=3, dtype=str, on_bad_lines='skip')
    C.log('validated.tsv:', len(df), 'строк')
    df = df[df['sentence'].notna() & df['client_id'].notna() & df['path'].notna()]
    if 'down_votes' in df:
        df = df[df['down_votes'].fillna('0').astype(float) == 0]
    df['norm'] = df['sentence'].map(lambda s: T.norm_ru(s))
    df = df[df['norm'].notna()]
    df = df[df['norm'].str.len().between(15, 200)]
    cnt = df.groupby('client_id').size().sort_values(ascending=False)
    need = int(cfg['ru_min_per_spk'] * 60 / 4.5 * cfg['ru_cand_factor'])
    pool = cnt[cnt >= max(60, need // 2)].index[: cfg['ru_pool_speakers']]
    C.log('дикторов-кандидатов:', len(pool), 'нужно клипов на диктора ~', need)
    rnd = random.Random(cfg['seed'])
    sel = {}
    for cid in pool:
        rows = df[df['client_id'] == cid]
        idx = list(rows.index)
        rnd.shuffle(idx)
        sel[cid] = rows.loc[idx[:need]]
    names = {}
    members = []
    for cid, rows in sel.items():
        nm = 'ru_' + hashlib.sha1(cid.encode()).hexdigest()[:10]       # исходный client_id нигде не хранится
        names[cid] = nm
        for p in rows['path']:
            members.append((prefix + '/clips/' + p) if prefix else ('clips/' + p))
    lst = os.path.join(work, 'cv_members.txt')
    open(lst, 'w').write('\n'.join(members) + '\n')
    C.log('извлекаю клипов:', len(members))
    C.sh(['tar', '-xzf', archive, '-C', ex, '-T', lst])
    tasks = []
    for cid, rows in sel.items():
        g = rows['gender'].dropna().map(lambda v: 'female' if str(v).startswith('female') else ('male' if str(v).startswith('male') else '?')) \
            if 'gender' in rows else []
        gm = '?'
        if len(g):
            vc = g[g != '?'].value_counts()
            gm = vc.index[0] if len(vc) else '?'
        items = [('%s_%s' % (names[cid], os.path.splitext(r.path)[0][-12:]),
                  os.path.join(ex, prefix, 'clips', r.path), r.sentence) for r in rows.itertuples()]
        tasks.append({'spk': names[cid], 'lang': 'ru', 'items': items, 'out_dir': out_dir, 'cap_min': cfg['ru_min_per_spk'] * 1.0,
                      'loader': 'ffmpeg', 'gender': gm})
    recs, utts = _run(tasks, cfg, cmu, 'ru')
    # оставить лучших по SNR/верхам
    recs_sorted = sorted(recs, key=lambda r: -(r['snr'] + 0.3 * r['hf']))
    keep = {r['name'] for r in recs_sorted[: cfg['ru_speakers']]}
    for u in utts:
        if u['spk'] not in keep:
            try:
                os.remove(os.path.join(out_dir, u['id'] + '.ogg'))
            except OSError:
                pass
    return [r for r in recs if r['name'] in keep], [u for u in utts if u['spk'] in keep]


def _child(task, conn):
    try:
        conn.send(process_speaker(task))
    except BaseException as e:
        conn.send(('err', repr(e)[:200]))
    conn.close()


def _run(tasks, cfg, cmu, lang, nproc=2, timeout=600):
    """Каждый диктор — отдельный процесс (fork): крэш/зависание (segfault в C-библиотеке на одном файле) теряют только этого диктора."""
    import multiprocessing as mp
    ctx = mp.get_context('fork')
    _winit(cfg, cmu)
    recs, utts, running = [], [], []
    t0 = time.time()
    todo = list(tasks)
    done_n = bad = 0

    def reap(block):
        nonlocal done_n, bad
        for item in list(running):
            pr, conn, t, ts = item
            res = None
            if conn.poll(0.2 if block else 0):
                try:
                    res = conn.recv()
                except Exception:
                    res = ('err', 'recv')
            elif not pr.is_alive():
                res = ('err', 'exit %s' % pr.exitcode)
            elif time.time() - ts > timeout:
                pr.kill()
                res = ('err', 'timeout')
            if res is None:
                continue
            pr.join(5)
            running.remove(item)
            done_n += 1
            if res[0] == 'err':
                bad += 1
                C.log('%s: диктор %s пропущен (%s)' % (lang, t['spk'], res[1]))
            elif res[0]:
                recs.append(res[0])
                utts.extend(res[1])
            if done_n % 10 == 0:
                C.log('%s: дикторов обработано %d/%d, принято %d, сбоев %d, часов %.1f, %.0f с' % (
                    lang, done_n, len(tasks), len(recs), bad, sum(x['dur'] for x in utts) / 3600, time.time() - t0))

    while todo or running:
        while todo and len(running) < nproc:
            t = todo.pop(0)
            rc, wc = ctx.Pipe(False)
            pr = ctx.Process(target=_child, args=(t, wc))
            pr.start()
            wc.close()
            running.append((pr, rc, t, time.time()))
        reap(True)
    return recs, utts


# ---------------- пак ----------------
def build_pack(cfg, en_tar, ru_archive, work=None):
    work = work or C.L('prep')
    out = os.path.join(work, 'pack')
    ad = os.path.join(out, 'audio')
    os.makedirs(ad, exist_ok=True)
    er, eu = prep_en(cfg, en_tar, work, ad)
    if ru_archive:
        rr, ru_ = prep_ru(cfg, ru_archive, work, ad)
    else:   # режим «только английский»: без Mozilla Data Collective / ключа MDC
        C.log('русский корпус пропущен (ru_archive=None) — пак только en')
        rr, ru_ = [], []
    return finish_pack(cfg, out, rr + er, ru_ + eu)


def finish_pack(cfg, out, recs, utts):
    if not recs:
        raise RuntimeError('пак пуст (0 дикторов): сырьё не трогаю')
    # gender по f0, если нет метки
    for r in recs:
        if r['gender'] not in ('male', 'female'):
            r['gender'] = 'female' if r['f0'] > 165 else 'male'
            r['gender_src'] = 'f0'
    recs.sort(key=lambda r: (r['lang'] != 'ru', r['name']))
    idx = {r['name']: i for i, r in enumerate(recs)}
    for u in utts:
        u['spk'] = idx[u['spk']]
    random.Random(cfg['seed']).shuffle(utts)
    with open(os.path.join(out, 'manifest.jsonl'), 'w', encoding='utf-8') as f:
        for u in utts:
            f.write(json.dumps(u, ensure_ascii=False) + '\n')
    json.dump(recs, open(os.path.join(out, 'speakers.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    stats = {l: {'speakers': sum(1 for r in recs if r['lang'] == l),
                 'hours': round(sum(u['dur'] for u in utts if u['lang'] == l) / 3600, 2),
                 'utts': sum(1 for u in utts if u['lang'] == l)} for l in ('ru', 'en')}
    json.dump(stats, open(os.path.join(out, 'stats.json'), 'w'), indent=1)
    C.log('пак:', stats)
    tmp = C.P('data', PACK_TAR + '.part')
    C.sh(['tar', '-cf', tmp, '-C', out, '.'])
    os.replace(tmp, C.P('data', PACK_TAR))
    json.dump(stats, open(C.P('data', 'pack_stats.json'), 'w'))
    return stats


def have_pack():
    return os.path.exists(C.P('data', PACK_TAR))


def decode_pack(cfg):
    """Drive -> локальный диск: распаковать пак и собрать один int16-файл с индексом. Возвращает dict путей/метаданных."""
    pk = C.L('pack')
    if not os.path.exists(os.path.join(pk, 'manifest.jsonl')):
        os.makedirs(pk, exist_ok=True)
        loc = C.L(PACK_TAR)
        if not os.path.exists(loc):
            shutil.copy(C.P('data', PACK_TAR), loc)
        C.sh(['tar', '-xf', loc, '-C', pk])
        os.remove(loc)
    man = [json.loads(l) for l in open(os.path.join(pk, 'manifest.jsonl'), encoding='utf-8')]
    f_audio, f_idx = C.L('audio.i16'), C.L('index.npy')
    if os.path.exists(f_idx) and os.path.exists(f_audio):
        return _meta(cfg, pk, man, f_audio, f_idx)
    C.log('декодирую', len(man), 'клипов')
    ids = [os.path.join(pk, 'audio', m['id'] + '.ogg') for m in man]
    offs, pos = [], 0
    t0 = time.time()
    with open(f_audio + '.part', 'wb') as fo, Pool(2) as pool:
        for i, x in enumerate(pool.imap(_dec, ids, chunksize=16)):
            offs.append((pos, len(x)))
            fo.write(x.tobytes())
            pos += len(x)
            if (i + 1) % 5000 == 0:
                C.log('декодировано %d/%d, %.0f с' % (i + 1, len(ids), time.time() - t0))
    os.replace(f_audio + '.part', f_audio)
    np.save(f_idx, np.array(offs, dtype=np.int64))
    return _meta(cfg, pk, man, f_audio, f_idx)


def _dec(p):
    x = None
    try:   # быстрее, чем процесс ffmpeg на каждый клип (15 тыс. клипов: ~25 мин -> ~3 мин)
        import soundfile as sf
        x, sr_ = sf.read(p, dtype='float32', always_2d=False)
        if x.ndim > 1:
            x = x.mean(1)
        if sr_ != A.SR:
            x = None
    except Exception:
        x = None
    if x is None:
        x = A.decode_ffmpeg(p)
    if x is None:
        x = np.zeros(A.SR, np.float32)
    return (np.clip(x, -1, 1) * 32767).astype('<i2')


def _meta(cfg, pk, man, f_audio, f_idx):
    spk = json.load(open(os.path.join(pk, 'speakers.json'), encoding='utf-8'))
    return {'man': man, 'speakers': spk, 'audio': f_audio, 'index': f_idx, 'pack_dir': pk}
