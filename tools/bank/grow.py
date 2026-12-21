#!/usr/bin/env python3
"""Автопополнение звукового банка (v57): берёт НОВЫЕ звуки из источников tools/bank/sources.json (только CC0 / CC-BY с кредитом),
режет/нормализует (моно OGG 44,1 кГц), размечает роль/теги по признакам, пишет app/lib/auto/{*.ogg, index.json, registry.json, CREDITS.txt}.
  python3 tools/bank/grow.py [--out app/lib/auto] [--work DIR] [--only id,id] [--run-mb 20] [--run-files 140] [--total-mb 150]
                             [--no-freesound] [--no-gen] [--dry] [--seed N]
Лицензия проверяется ПО ТЕКСТУ LICENSE закреплённого коммита (license_must + запрет NC/ND/SA) - иначе источник пропускается.
Freesound - только если задан FREESOUND_API_KEY (ключ не печатается): license == CC0, без голосов/речи, превью-OGG.
index.json - то, что читает движок (компактно); registry.json - что уже взято/отброшено (seen), источники, счётчики."""
import sys, os, re, json, hashlib, subprocess, argparse, time, shutil, urllib.request, urllib.parse, urllib.error
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'tools'))
SR = 44100
DRUM = ['kick', 'snare', 'clap', 'hat', 'ohat', 'perc', 'crash']
ROLES = DRUM + ['808', 'bass', 'lead', 'pad', 'inst', 'fx']
LENMAX = {'kick': 1.1, 'snare': 1.0, 'clap': .8, 'hat': .35, 'ohat': 1.2, 'perc': .9, 'crash': 3.2, '808': 2.2, 'bass': 2.0, 'lead': 2.0, 'pad': 3.0, 'inst': 2.2, 'fx': 2.5}
OGGQ = {'kick': 4, 'snare': 3, 'clap': 3, 'hat': 3, 'ohat': 3, 'perc': 3, 'crash': 3, '808': 4, 'bass': 4, 'lead': 4, 'pad': 3, 'inst': 4, 'fx': 3}
NOTE = {'c': 0, 'd': 2, 'e': 4, 'f': 5, 'g': 7, 'a': 9, 'b': 11}
DYN = {'pp': 1, 'p': 2, 'mp': 3, 'mf': 4, 'f': 5, 'ff': 6, 'fff': 7}

def log(*a): print(*a, flush=True)
def sh(*a, **k): return subprocess.run(a, check=True, capture_output=True, text=True, **k).stdout
def sid(*parts): return hashlib.sha1('|'.join(parts).encode()).hexdigest()[:10]

# ---------------------------------------------------------------- лицензия
def license_ok(text, readme, lic, must, deny_re, readme_deny):
    """Возвращает (ok, причина). CC0: ключевая строка есть, запретов NC/ND/SA нет. CC-BY: нужен credit в реестре (проверяется выше) и текст «Attribution»."""
    t = text or ''
    for k in must:
        if k.lower() not in t.lower(): return False, 'в LICENSE нет «%s»' % k
    if lic == 'CC0':
        if re.search(r'(?i)non-?commercial|no-?derivativ|share-?alike|noncommercial', t): return False, 'в LICENSE NC/ND/SA'
    elif lic.startswith('CC-BY'):
        if not re.search(r'(?i)attribution', t): return False, 'нет Attribution'
        if re.search(r'(?i)non-?commercial|no-?derivativ|share-?alike', t): return False, 'в LICENSE NC/ND/SA'
    else: return False, 'лицензия %s не разрешена' % lic
    if readme and re.search(readme_deny, readme, re.I): return False, 'README ограничивает использование'
    return True, ''

# ---------------------------------------------------------------- git
def git(d, *a, check=True): return subprocess.run(['git', '-C', d] + list(a), check=check, capture_output=True, text=True)

def fetch_tree(src, work):
    d = os.path.join(work, src['id']); os.makedirs(d, exist_ok=True)
    if not os.path.isdir(os.path.join(d, '.git')):
        git(d, 'init', '-q'); git(d, 'remote', 'add', 'origin', src['url'], check=False)
    git(d, 'fetch', '-q', '--depth', '1', '--filter=blob:none', 'origin', src['commit'])
    ls = subprocess.run(['git', '-C', d, 'ls-tree', '-r', '-z', '--name-only', 'FETCH_HEAD'], check=True, capture_output=True).stdout.decode('utf-8', 'replace').split('\0')
    return d, [p for p in ls if p]

def blob_text(d, path, n=200000):
    r = subprocess.run(['git', '-C', d, 'show', 'FETCH_HEAD:' + path], capture_output=True)
    return r.stdout[:n].decode('utf-8', 'replace') if r.returncode == 0 else ''

def checkout_paths(d, paths):
    if not paths: return
    pf = os.path.join(d, '.paths'); open(pf, 'wb').write(b'\0'.join(p.encode() for p in paths))
    subprocess.run(['git', '-C', d, 'checkout', 'FETCH_HEAD', '--pathspec-from-file=.paths', '--pathspec-file-nul'], check=True, capture_output=True)

# ---------------------------------------------------------------- отбор кандидатов
VEL = re.compile(r'(?:(?<=_)|(?<=^))(vl?(\d+)|pp|p|mp|mf|f|ff|fff)(?=_|\.)', re.I)
RR = re.compile(r'rr(\d+)', re.I)

def vel_pick(files):
    """по ключу (имя без velocity/rr) оставляем rr минимальный и среднюю velocity - один файл на «ноту/удар»"""
    g = {}
    for p in files:
        b = os.path.basename(p); rr = RR.search(b); rrn = int(rr.group(1)) if rr else 1
        v = VEL.search(b); vn = 0
        if v:
            tok = v.group(1).lower(); vn = int(v.group(2)) if v.group(2) else DYN.get(tok, 0)
        key = (os.path.dirname(p), RR.sub('rrX', VEL.sub('vX', b)))
        g.setdefault(key, []).append((rrn, vn, p))
    out = []
    for key, L in g.items():
        r0 = min(x[0] for x in L); L2 = [x for x in L if x[0] == r0]; vs = sorted(set(x[1] for x in L2)); vm = vs[len(vs) // 2]
        out.append(sorted([x for x in L2 if x[1] == vm])[0][2])
    return out

def enum_groups(src, paths):
    res = []
    for gi, g in enumerate(src['groups']):
        pre = g['path'].rstrip('/') + '/'; rx = re.compile(g['re']) if g.get('re') else None
        fl = [p for p in paths if p.startswith(pre) and p.lower().endswith(('.wav', '.flac', '.ogg', '.aif', '.aiff')) and (not rx or rx.search('/' + p[len(pre):]))]
        if g.get('vel'): fl = vel_pick(fl)
        fl.sort(key=lambda p: hashlib.sha1((src['id'] + p).encode()).hexdigest())
        res.append(fl)
    return res

# ---------------------------------------------------------------- аудио
def load_mono(path):
    try: x, sr = sf.read(path, dtype='float64', always_2d=True)
    except Exception:
        tmp = path + '.tmp.wav'; subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', path, '-ac', '1', tmp], check=True); x, sr = sf.read(tmp, dtype='float64', always_2d=True); os.remove(tmp)
    x = x.mean(1)
    if sr != SR: f = Fraction(SR, sr).limit_denominator(1000); x = resample_poly(x, f.numerator, f.denominator)
    return x

def prep(x, role, kind):
    """срез тишины, DC, лимит длины, фейды, нормализация пика -1,5 дБ. -> (x, None) или (None, причина)"""
    if len(x) < 64 or np.abs(x).max() < 1e-4: return None, 'тишина'
    x = x - np.median(x); x = x / (np.abs(x).max() + 1e-12)
    if (np.abs(x) > .995).mean() > (.08 if role in ('kick', '808') else .02): return None, 'клиппинг источника'
    nz = np.where(np.abs(x) > 10 ** (-50 / 20))[0]
    if not len(nz): return None, 'тишина'
    a = max(0, nz[0] - int(.001 * SR)); b = min(len(x), nz[-1] + int(.01 * SR)); x = x[a:b].copy()
    if len(x) < int(.02 * SR): return None, 'слишком короткий'
    n = int(LENMAX[role] * SR)
    if len(x) > n: x = x[:n].copy()
    k = min(int((.06 if len(x) >= n else .02) * SR), len(x) // 2); x[-k:] *= np.linspace(1, 0, k) ** 2
    ki = min(int(.0015 * SR), len(x) // 4); x[:ki] *= np.linspace(0, 1, ki)
    x = x * 10 ** (-1.5 / 20) / (np.abs(x).max() + 1e-12)
    return x, None

def feat(x):
    import build_dr
    return build_dr.feat(x, SR)

def pitch_hps(x):
    seg = x[int(.03 * SR):int(.03 * SR) + 16384]
    if len(seg) < 4096: seg = x[:16384]
    if len(seg) < 2048: return None
    n = 1 << 16; S = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), n)); fr = np.fft.rfftfreq(n, 1 / SR)
    h = S.copy()
    for k in (2, 3, 4):
        d = S[::k][:len(h)]; h[:len(d)] *= d
    lo, hi = np.searchsorted(fr, 30), np.searchsorted(fr, 2200); i = lo + int(np.argmax(h[lo:hi]))
    if S[i] < .02 * S.max(): return None
    return 69 + 12 * np.log2(fr[i] / 440.0)

def pitch_name(p):
    m = re.search(r'(?:^|[_/\-])([a-g])(b|s|#)?(\d)(?=[_.\-])', os.path.basename(p), re.I)
    if not m: return None
    v = NOTE[m.group(1).lower()] + {'b': -1, 's': 1, '#': 1, None: 0}[m.group(2).lower() if m.group(2) else None]
    return 12 * (int(m.group(3)) + 1) + v

def midi_of(x, path, pmode):
    hp = pitch_hps(x); nm = pitch_name(path) if pmode == 'name' else None
    if nm is None: return None if hp is None else float(round(hp))
    if hp is None: return float(nm)
    d = hp - nm; o = 12 * round(d / 12); res = d - o
    return float(nm + o) if abs(res) < 1.6 else float(round(hp))

def classify(hint, f, ln, name, group):
    """роль по подсказке источника + проверка признаками build_feat; провал проверки -> перепись роли"""
    for rx, r in group.get('role_by_name', []):
        if re.search(rx, name): hint = r; break
    ct, lo, br, dc, tn = f['ct'], f['lo'], f['br'], f['dc'], f['tn']
    if hint == 'hat' and ln > .4 and dc > 250: hint = 'ohat'
    gate = {'kick': lo >= .3 and ct <= 1000, 'snare': ct >= 450 and ln <= 1.1 and lo < .7, 'clap': ct >= 700 and ln <= 1.0, 'hat': (ct >= 2200 or br >= .2) and ln <= .5,
            'ohat': ct >= 2000 or br >= .2, 'crash': ct >= 1500 and ln >= .5, 'perc': True}
    if hint in DRUM:
        if gate[hint]: return hint, None
        if ln <= 1.1 and f['rm'] > -45: return 'perc', 'роль %s -> perc по признакам' % hint
        return 'fx', 'роль %s -> fx по признакам' % hint
    return hint, None

def tonal_role(hint, hz, ln, f):
    if hint in ('bass', '808', 'lead', 'pad', 'fx'): return hint
    if hz is None: return 'fx'
    if hz < 50 and f['lo'] > .7: return '808'
    if hz < 55: return 'bass'
    if ln >= 1.6 and f['dc'] > 900 and hint == 'pad': return 'pad'
    return 'inst'

def encode(x, dst, q):
    wav = dst + '.tmp.wav'; sf.write(wav, x.astype(np.float32), SR)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-ac', '1', '-ar', str(SR), '-c:a', 'libvorbis', '-q:a', str(q), dst], check=True); os.remove(wav)

def dedup_hash(x):
    s = np.round(x[:16384:16] * 12).astype(np.int16); return hashlib.sha1(s.tobytes()).hexdigest()[:12]

def fdist(a, b):
    lg = lambda p, q: np.log2(max(20, p or 20) / max(20, q or 20))
    return float(np.hypot.reduce([lg(a['ct'], b['ct']) / .5, lg(a['dc'] + 1, b['dc'] + 1) / .6, (a['lo'] - b['lo']) / .15, (a['br'] - b['br']) / .1, (a['rm'] - b['rm']) / 4, lg(a['len'] * 1000, b['len'] * 1000) / .5]))

# ---------------------------------------------------------------- Freesound
FS_API = 'https://freesound.org/apiv2/'
FS_UA = 'track-studio-bankgrow'
FS_KEEP = ('guitar', 'brass', 'cowbell', 'chiptune', '8bit', 'trumpet', 'pad', 'bell', 'phonk', 'trap', 'drill', 'break', 'amen', 'squeak', 'jersey', 'hardstyle', 'riser', 'impact', 'vinyl', 'tape', 'glitch', 'reverse', 'zap', 'siren')
class FsLimit(Exception): pass
def fs_get(url, key, kind='json', timeout=30):
    """GET к Freesound. Ключ - только в заголовке Authorization: Token <key> (не в URL, не в логах). 429 -> FsLimit (прогон Freesound останавливаем)."""
    rq = urllib.request.Request(url, headers={'User-Agent': FS_UA, 'Authorization': 'Token ' + key})
    try:
        d = urllib.request.urlopen(rq, timeout=timeout).read()
    except urllib.error.HTTPError as e:
        if e.code == 429: raise FsLimit('429 too many requests')
        if e.code in (401, 403): raise FsLimit('%d: ключ не принят' % e.code)
        raise
    return json.loads(d) if kind == 'json' else d
def fs_query_url(cfg, q, page_size):
    flt = 'license:"Creative Commons 0" duration:[0.05 TO %s]' % cfg['max_duration']
    return FS_API + 'search/text/?' + urllib.parse.urlencode({'query': q['q'], 'filter': flt, 'fields': 'id,name,tags,license,duration,previews,username,type', 'page_size': page_size, 'sort': 'rating_desc'})
def freesound_search(cfg, key, seen, limit, pause=1.1, sleep=time.sleep):
    """-> список кандидатов {id, url(preview), name, user, tags, role, kind, tg}.
    Документация APIv2: лимит 60 запросов/мин и 2000/день (429 при превышении) -> пауза >= 1,1 с между запросами и потолок cfg['max_requests'] (по умолчанию 40) за прогон;
    лицензия фильтруется на сервере (license:"Creative Commons 0") и ещё раз по полю license; превью без OAuth (preview-hq-ogg, запасной preview-hq-mp3)."""
    out = []; ex = set(cfg['exclude_tags']); exre = re.compile(r'(?i)\b(voice|vocal|speech|sing|singer|choir|talk|human|scream|whisper|vox|rap|spoken)\b'); nreq = 0; maxreq = cfg.get('max_requests', 40)
    for q in cfg['queries']:
        if len(out) >= limit or nreq >= maxreq: break
        if nreq: sleep(pause)
        nreq += 1
        try: r = fs_get(fs_query_url(cfg, q, cfg.get('page_size', 30)), key)
        except FsLimit as e: log('freesound: остановлено (%s)' % e); break
        except Exception as e: log('freesound: запрос не удался (%s)' % type(e).__name__); continue
        n = 0
        for it in r.get('results', []):
            if it.get('license') != cfg['license_url']: continue                       # строго CC0
            tg = [t.lower() for t in it.get('tags', [])]
            if ex & set(tg) or exre.search(it.get('name', '')) or exre.search(' '.join(tg)): continue
            sidv = 'fs:%s' % it['id']
            if sidv in seen: continue
            pr = it.get('previews') or {}; pv = pr.get('preview-hq-ogg') or pr.get('preview-hq-mp3')
            if not pv: continue
            out.append(dict(id=sidv, url=pv, name=it.get('name', ''), user=it.get('username', ''), fid=it['id'], tg=tg, role=q['role'], kind=q['kind'], tags=q['tags'])); n += 1
            if n >= cfg['per_query']: break
    return out

# ---------------------------------------------------------------- основной проход
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'app', 'lib', 'auto')); ap.add_argument('--work', default='/home/claude/bankgrow/work')
    ap.add_argument('--sources', default=os.path.join(HERE, 'sources.json')); ap.add_argument('--only', default='')
    ap.add_argument('--run-mb', type=float); ap.add_argument('--run-files', type=int); ap.add_argument('--total-mb', type=float)
    ap.add_argument('--no-freesound', action='store_true'); ap.add_argument('--no-gen', action='store_true'); ap.add_argument('--dry', action='store_true'); ap.add_argument('--seed', type=int)
    a = ap.parse_args()
    cfg = json.load(open(a.sources)); lim = cfg['limits']
    RUN_MB = a.run_mb or lim['run_mb']; RUN_FILES = a.run_files or lim['run_files']; TOT_MB = a.total_mb or lim['total_mb']
    os.makedirs(a.out, exist_ok=True); os.makedirs(a.work, exist_ok=True)
    ip, rp = os.path.join(a.out, 'index.json'), os.path.join(a.out, 'registry.json')
    idx = json.load(open(ip)) if os.path.exists(ip) else {'v': 1, 'u': '', 'src': {}, 'sounds': []}
    reg = json.load(open(rp)) if os.path.exists(rp) else {'v': 1, 'runs': 0, 'seen': {}, 'rej': {}, 'sources': {}}
    run_n = reg['runs'] + 1; seed = a.seed if a.seed is not None else run_n
    cur_bytes = sum(os.path.getsize(os.path.join(a.out, s['f'])) for s in idx['sounds'] if os.path.exists(os.path.join(a.out, s['f'])))
    room = min(RUN_MB, TOT_MB - cur_bytes / 1048576.0) * 1048576
    log('банк: %d звуков, %.1f МБ из %d; за прогон ≤ %.1f МБ / %d файлов' % (len(idx['sounds']), cur_bytes / 1048576, TOT_MB, room / 1048576, RUN_FILES))
    if room <= 0: log('лимит банка исчерпан - ничего не добавляем'); return 0
    only = set(x for x in a.only.split(',') if x)
    seen = set(reg['seen']); chash = {s.get('h') for s in idx['sounds'] if s.get('h')}; added = []; rejc = {}
    def rej(why): rejc[why] = rejc.get(why, 0) + 1

    spent = 0; newb = 0
    def accept(x, role, kind, tags, src_id, rel, orig, hz, extra=None):
        nonlocal spent, newb
        h = dedup_hash(x)
        if h in chash: rej('дубль по хэшу'); return False
        f = feat(x); ln = round(len(x) / SR, 3); f['len'] = ln
        dd = [s for s in idx['sounds'] + added if s['r'] == role and fdist(f, s) < (.18 if kind == 'hit' else .0)]
        if kind == 'hit' and dd: rej('дубль по признакам'); return False
        fn = '%s_%s.ogg' % (role, sid(src_id, rel)); dst = os.path.join(a.out, fn); encode(x, dst, OGGQ[role])
        for _ in range(3):   # кодек даёт перерегулирование: после декодирования пик должен быть <= 0,95
            y, _sr = sf.read(dst); pk = float(np.abs(y).max())
            if pk <= .95: break
            x = x * (.93 / pk); encode(x, dst, OGGQ[role])
        sz = os.path.getsize(dst)
        if spent + sz > room or len(added) >= RUN_FILES: os.remove(dst); return None
        spent += sz; chash.add(h)
        e = {'f': fn, 'r': role, 't': tags, 's': src_id.split(':')[0] if src_id.startswith('fs:') else src_id, 'o': orig, 'len': ln, 'ct': f['ct'], 'dc': f['dc'], 'lo': f['lo'], 'br': f['br'], 'rm': f['rm'], 'tn': f['tn'], 'h': h, 'b': sz}
        if hz is not None: e['hz'] = round(440 * 2 ** ((hz - 69) / 12), 2)
        if extra: e.update(extra)
        added.append(e); return True


    # --- 2) генератор чип-звуков (один раз)
    if not a.no_gen and not a.dry and (not only or 'chip' in only) and 'gen:chip:v1' not in seen:
        import chipgen, soundfile
        n0 = len(added)
        for s_ in chipgen.gen():
            x2, why = prep(np.asarray(s_['x'], dtype='float64'), s_['role'], s_['kind'])
            if x2 is None: rej('chip ' + str(why)); continue
            hz = s_.get('hz'); r = accept(x2, s_['role'], s_['kind'], s_['tags'], 'chip', s_['id'], s_['id'], hz)
            if r is None: break
        else: seen.add('gen:chip:v1')
        log('chip: +%d' % (len(added) - n0))


    # --- 1) источники git: лицензия, перечень, порядок
    plan = []   # (src, gi, path)
    queues = {}; ready = {}
    for src in cfg['sources']:
        if only and src['id'] not in only: continue
        if src['license'] not in ('CC0', 'CC-BY-3.0', 'CC-BY-4.0'): log('источник %s: лицензия %s не разрешена - пропуск' % (src['id'], src['license'])); continue
        if src['license'].startswith('CC-BY') and not src.get('credit'): log('источник %s: CC-BY без credit - пропуск' % src['id']); continue
        try: d, paths = fetch_tree(src, a.work)
        except Exception as e: log('источник %s: git не удался (%s) - пропуск' % (src['id'], str(e)[:80])); continue
        lt = blob_text(d, src.get('license_file', 'LICENSE')); rd = ''
        for q in ('README.md', 'readme.txt', 'README.txt', 'README'):
            if q in paths: rd = blob_text(d, q); break
        ok, why = license_ok(lt, rd, src['license'], src['license_must'], cfg['license_deny'], cfg['readme_deny'])
        if not ok: log('источник %s: ЛИЦЕНЗИЯ НЕ ПОДТВЕРЖДЕНА (%s) - пропуск' % (src['id'], why)); continue
        ready[src['id']] = (src, d)
        for gi, fl in enumerate(enum_groups(src, paths)):
            fresh = [p for p in fl if sid(src['id'], p) not in seen]
            if fresh: queues[(src['id'], gi)] = fresh
            if not fl: log('  группа без файлов: %s / %s' % (src['id'], src['groups'][gi]['path']))
    keys = sorted(queues); rnd = np.random.RandomState(seed); rnd.shuffle(keys)
    order = []; pos = {k: 0 for k in keys}; target = int(RUN_FILES * 1.6)
    while len(order) < target and any(pos[k] < len(queues[k]) for k in keys):
        for k in keys:
            if pos[k] < len(queues[k]) and len(order) < target: order.append((k[0], k[1], queues[k][pos[k]])); pos[k] += 1
    log('кандидатов в очереди: %d (групп с новым: %d)' % (len(order), len(keys)))
    if a.dry: log('--dry: прогон остановлен до загрузки'); return 0
    by_src = {}
    for sid_, gi, p in order: by_src.setdefault(sid_, []).append(p)
    for sid_, ps in by_src.items(): checkout_paths(ready[sid_][1], ps)

    for src_id, gi, p in order:
        src, d = ready[src_id]; g = src['groups'][gi]; k = sid(src_id, p)
        if len(added) >= RUN_FILES or spent >= room: break
        fp = os.path.join(d, p)
        try: x = load_mono(fp)
        except Exception as e: reg['rej'][k] = 'декодирование'; seen.add(k); rej('не декодируется'); continue
        role0 = g['role']; hz = None
        if g['kind'] == 'note' or role0 in ('bass', '808', 'lead', 'pad', 'inst'): hz = None
        x2, why = prep(x, role0 if role0 in LENMAX else 'inst', g['kind'])
        if x2 is None: seen.add(k); reg['rej'][k] = why; rej(why); continue
        f = feat(x2); f['len'] = len(x2) / SR
        if g['kind'] == 'note':
            hz = midi_of(x2, p, g.get('pitch'))
            if hz is None: seen.add(k); reg['rej'][k] = 'нет высоты'; rej('нет высоты'); continue
            role = tonal_role(role0, hz, f['len'], f)
            if role != role0: x2, why = prep(x, role, 'note'); f = feat(x2); f['len'] = len(x2) / SR
        else: role, note = classify(role0, f, f['len'], os.path.basename(p), g)
        if g['kind'] == 'hit' and role != role0: x2, why = prep(x, role, 'hit')
        if x2 is None: seen.add(k); rej('перепрепарирование'); continue
        r = accept(x2, role, g['kind'], list(g['tags']), src_id, p, os.path.basename(p), hz)
        if r is None: break
        seen.add(k)
        if r is False: reg['rej'][k] = 'дубль'

    # --- 3) Freesound (CC0), только при ключе
    fkey = os.environ.get(cfg['freesound']['needs_env'], '') if not a.no_freesound else ''
    if fkey and (not only or 'freesound' in only):
        cand = freesound_search(cfg['freesound'], fkey, seen, max(0, RUN_FILES - len(added)))
        log('freesound: кандидатов %d' % len(cand)); nfs = 0
        for c in cand:
            if len(added) >= RUN_FILES or spent >= room: break
            tmp = os.path.join(a.work, 'fs_%s.ogg' % c['fid'])
            try:
                time.sleep(.4); open(tmp, 'wb').write(urllib.request.urlopen(urllib.request.Request(c['url'], headers={'User-Agent': FS_UA}), timeout=40).read()); x = load_mono(tmp)   # превью не требуют авторизации (ключ не отправляем)
            except Exception as e: seen.add(c['id']); rej('freesound загрузка'); continue
            finally:
                if os.path.exists(tmp): os.remove(tmp)
            role0 = c['role']; x2, why = prep(x, role0, c['kind'])
            if x2 is None: seen.add(c['id']); rej('fs ' + str(why)); continue
            f = feat(x2); f['len'] = len(x2) / SR; hz = None
            if c['kind'] == 'note':
                hz = midi_of(x2, c['name'], None)
                if hz is None: seen.add(c['id']); rej('fs нет высоты'); continue
                role = tonal_role(role0, hz, f['len'], f)
            else: role, _ = classify(role0, f, f['len'], c['name'], {})
            if role != role0: x2, why = prep(x, role, c['kind'])
            if x2 is None: seen.add(c['id']); continue
            r = accept(x2, role, c['kind'], list(dict.fromkeys(c['tags'] + [t for t in c['tg'] if t in FS_KEEP])), 'freesound', c['id'], '%s (id %s, %s)' % (c['name'][:60], c['fid'], c['user']), hz, {'fid': c['fid'], 'u': c['user']})
            if r is None: break
            seen.add(c['id']); nfs += 1
        log('freesound: +%d' % nfs)
        reg['sources']['freesound'] = {'name': 'Freesound (CC0 only)', 'license': 'CC0', 'url': 'https://freesound.org', 'author': 'разные авторы (id и ник — в index.json у каждого звука)'}

    # --- 4) выравнивание громкости (g), индекс, реестр, кредиты
    snd = idx['sounds'] + added
    for rl in set(s['r'] for s in snd):
        L = [s for s in snd if s['r'] == rl]; med = float(np.median([s['rm'] for s in L]))
        for s in L: s['g'] = round(float(np.clip(10 ** ((med - s['rm']) / 20), .5, 2.0)), 2)
    srcmeta = dict(idx.get('src', {}))
    for src in cfg['sources']:
        if any(s['s'] == src['id'] for s in snd): srcmeta[src['id']] = {'n': src['name'], 'a': src['author'], 'lic': src['license'], 'url': src['url'], 'c': src['commit'], 'cr': src.get('credit')}
    for gsrc in cfg['generated']:
        if any(s['s'] == gsrc['id'] for s in snd): srcmeta[gsrc['id']] = {'n': gsrc['name'], 'a': gsrc['author'], 'lic': gsrc['license'], 'url': gsrc['url'], 'c': 'tools/bank/chipgen.py', 'cr': None}
    if any(s['s'] == 'freesound' for s in snd): srcmeta['freesound'] = {'n': 'Freesound (только CC0)', 'a': 'разные авторы', 'lic': 'CC0', 'url': 'https://freesound.org', 'c': 'api v2', 'cr': None}
    idx['src'] = srcmeta; idx['sounds'] = snd; idx['u'] = time.strftime('%Y-%m-%d', time.gmtime())
    reg['runs'] = run_n; reg['seen'] = sorted(seen); reg['last'] = {'added': len(added), 'mb': round(spent / 1048576, 2), 'rej': rejc, 'time': idx['u']}
    json.dump(idx, open(ip, 'w'), ensure_ascii=False, separators=(',', ':')); json.dump(reg, open(rp, 'w'), ensure_ascii=False, separators=(',', ':'))
    write_credits(a.out, idx)
    byr = {}; byt = {}
    for s in added:
        byr[s['r']] = byr.get(s['r'], 0) + 1
        for t in s['t']: byt[t] = byt.get(t, 0) + 1
    tot = sum(s['b'] for s in snd) / 1048576
    log('ДОБАВЛЕНО %d звуков, %.2f МБ; всего %d звуков, %.1f МБ' % (len(added), spent / 1048576, len(snd), tot))
    log('по ролям: ' + json.dumps(byr, ensure_ascii=False)); log('по тегам: ' + json.dumps(dict(sorted(byt.items(), key=lambda kv: -kv[1])[:40]), ensure_ascii=False))
    bys = {}
    for s in added: bys[s['s']] = bys.get(s['s'], 0) + 1
    log('по источникам: ' + json.dumps(bys) + '; отброшено: ' + json.dumps(rejc, ensure_ascii=False))
    return 0

def write_credits(out, idx):
    L = ['app/lib/auto/ — автопополняемый банк (tools/bank/grow.py, workflow bankgrow.yml). Формат: моно OGG 44,1 кГц, срез тишины, фейды, нормализация пика.',
         'Берутся ТОЛЬКО источники с лицензией, разрешающей коммерческое использование и распространение: CC0 1.0 (кредит не обязателен, указан для прозрачности) и CC BY (кредит обязателен).', '']
    ccby = [(k, v) for k, v in idx['src'].items() if v['lic'].startswith('CC-BY')]
    cc0 = [(k, v) for k, v in idx['src'].items() if not v['lic'].startswith('CC-BY')]
    if ccby:
        L.append('== CC BY: КРЕДИТ ОБЯЗАТЕЛЕН (приложение печатает его в строке трека, если звук из источника сыграл) ==')
        for k, v in ccby: L.append('- %s: %s; автор: %s; %s; %s (%s). Подпись: «%s». Изменения: моно, срез, нормализация, перекодирование в OGG.' % (k, v['n'], v['a'], v['lic'], v['url'], v['c'], v['cr']))
        L.append('')
    L.append('== CC0 1.0 (кредит не требуется) ==')
    cnt = {}
    for s in idx['sounds']: cnt[s['s']] = cnt.get(s['s'], 0) + 1
    for k, v in cc0: L.append('- %s: %s; автор: %s; %s; %s (%s); звуков: %d.' % (k, v['n'], v['a'], v['lic'], v['url'], v['c'], cnt.get(k, 0)))
    fs = [s for s in idx['sounds'] if s['s'] == 'freesound']
    if fs:
        L.append(''); L.append('Freesound (CC0): id/автор каждого файла: ' + '; '.join('%s — %s (id %s)' % (s['f'], s.get('u', '?'), s.get('fid', '?')) for s in fs))
    open(os.path.join(out, 'CREDITS.txt'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')

if __name__ == '__main__': sys.exit(main())
