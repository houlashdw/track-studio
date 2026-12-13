#!/usr/bin/env python3
"""Полностью автоматический трек «текст -> mp3»: бит локалки + голос ElevenLabs TTS (P2) + подгонка под бит (voice_grid + flow-шаблоны) + цвет бита (voice_adapt) + сведение.
python3 tools/auto_track.py --text файл.txt --beat "rage trap" --seed 7 --out DIR [--translit words.json] [--variants 3] [--max-credits 200] [--dry]
Текст: секции [verse] / [hook] (любой регистр, также [куплет]/[припев]), по строке; секции берутся в порядке бита (куплет, хук, куплет, хук ...), строки циклятся.
Озвучка: eleven.yml (идемпотентно: кэш по sha1(голос|модель|stab|style|строка|вариант) в --cache); строки с латиницей озвучиваются и в оригинале, и в транслите кириллицей
(слова — из --translit json {слово: транскрипция}, иначе мини-словарь/правила). Выбор варианта: Whisper-small ru, WER к ИСХОДНОЙ строке + размах F0 + длительность.
Кредиты: перед запуском оценка, отказ если > --max-credits или суммарно по задаче > --total-cap (файл spent.json в кэше); печатает остаток до/после.
Секреты только в GitHub (ELEVENLABS_API_KEY); тексты живут в /tmp, в репо не попадают."""
import os, sys, re, json, time, hashlib, argparse, subprocess, shutil, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw')); sys.path.insert(0, os.path.join(ROOT, 'server'))
VOICE = 'UsB6SB5T6JH4QPSHMco6'; MODEL = 'eleven_multilingual_v2'; STAB, STYLE = .5, .3; CPC = .45   # кредитов на символ (по заголовкам ~0,4)
BASIC = {'the': 'зе', 'and': 'энд', 'you': 'ю', 'me': 'ми', 'my': 'май', 'love': 'лав', 'baby': 'бейби', 'girl': 'гёрл', 'boy': 'бой', 'night': 'найт', 'fire': 'файр', 'heart': 'харт', 'money': 'мани', 'party': 'пати',
         'dance': 'дэнс', 'light': 'лайт', 'dark': 'дарк', 'blood': 'блад', 'red': 'рэд', 'blue': 'блю', 'black': 'блэк', 'white': 'вайт', 'one': 'ван', 'two': 'ту', 'three': 'сри', 'wine': 'вайн', 'can': 'кэн', 'life': 'лайф', 'dead': 'дэд'}
DIG = [('sch', 'ск'), ('tch', 'ч'), ('ph', 'ф'), ('sh', 'ш'), ('ch', 'ч'), ('th', 'з'), ('ck', 'к'), ('qu', 'кв'), ('oo', 'у'), ('ee', 'и'), ('ea', 'и'), ('ai', 'эй'), ('ay', 'эй'), ('ou', 'ау'), ('ow', 'оу'), ('igh', 'ай'), ('ng', 'нг'), ('wh', 'в'), ('oy', 'ой')]
LET = dict(a='э', b='б', c='к', d='д', e='е', f='ф', g='г', h='х', i='и', j='дж', k='к', l='л', m='м', n='н', o='о', p='п', q='к', r='р', s='с', t='т', u='а', v='в', w='в', x='кс', y='и', z='з')


def log(*a): print(*a, flush=True)


def translit_word(w, extra):
    lw = w.lower()
    if lw in extra: return extra[lw]
    if lw in BASIC: return BASIC[lw]
    s = lw; out = ''; i = 0
    while i < len(s):
        for g, c in DIG:
            if s.startswith(g, i): out += c; i += len(g); break
        else: out += LET.get(s[i], s[i]); i += 1
    return out


def translit_line(t, extra):
    """строка с латиницей -> строка с кириллической транскрипцией (None, если латиницы нет)"""
    if not re.search(r'[A-Za-z]', t): return None
    return re.sub(r"[A-Za-z']+", lambda m: translit_word(m.group(0), extra), t)


def parse_text(path):
    """-> {'verse': [строки], 'hook': [строки]}"""
    sec = {'verse': [], 'hook': []}; cur = 'verse'
    for l in open(path, encoding='utf8').read().splitlines():
        l = l.strip()
        if not l: continue
        m = re.match(r'^\[(.+?)\]$', l)
        if m:
            k = m.group(1).lower(); cur = 'hook' if k in ('hook', 'chorus', 'припев', 'хук') else 'verse'; continue
        sec[cur].append(l)
    return sec


# ---------------- ElevenLabs: кэш + workflow ----------------
def ckey(text, k): return hashlib.sha1(f'{VOICE}|{MODEL}|{STAB}|{STYLE}|{text}|{k}'.encode()).hexdigest()[:20]


def cpath(cache, text, k, ext='mp3'): return os.path.join(cache, ckey(text, k) + '.' + ext)


def ingest(cache, d, texts_by_id=None):
    """результат eleven-out (manifest.json + id.mp3) -> кэш; -> (сумма кредитов по заголовкам, число файлов)"""
    man = json.load(open(os.path.join(d, 'manifest.json'))); spent = 0; n = 0
    for bid, b in man['blocks'].items():
        m = re.match(r'(.+)_v(\d+)$', bid); k = int(m.group(2)) if m else 0; f = os.path.join(d, bid + '.mp3')
        if os.path.exists(f):
            shutil.copy(f, cpath(cache, b['text'], k)); n += 1
        try: spent += float(b.get('credits_header') or 0)
        except ValueError: pass
    return spent, n


def run(cmd, **k): return subprocess.run(cmd, capture_output=True, text=True, **k)


def eleven_generate(texts, a, cache):
    """озвучить недостающие (text,k) через eleven.yml; -> (кредитов потрачено по заголовкам, остаток до, остаток после)"""
    miss = [t for t in texts if any(not os.path.exists(cpath(cache, t, k)) for k in range(a.variants))]
    sp_f = os.path.join(cache, 'spent.json'); spent_tot = json.load(open(sp_f))['spent'] if os.path.exists(sp_f) else 0.
    if not miss: log('озвучка: всё в кэше, кредиты не тратятся'); return 0., None, None
    chars = sum(len(t) for t in miss) * a.variants; est = chars * CPC
    log(f'озвучка: недостаёт {len(miss)} строк × {a.variants} вар., {chars} симв., оценка ≈{est:.0f} кредитов; потрачено по задаче {spent_tot:.0f}')
    if est > a.max_credits: raise SystemExit(f'оценка {est:.0f} > --max-credits {a.max_credits}')
    if spent_tot + est > a.total_cap: raise SystemExit(f'суммарно по задаче {spent_tot + est:.0f} > --total-cap {a.total_cap}')
    if a.dry: log('dry: workflow не запускается'); return 0., None, None
    tmp = tempfile.mkdtemp(prefix='at_'); lf = os.path.join(tmp, 'l.txt'); open(lf, 'w', encoding='utf8').write('=== ADLIB ===\n' + '\n'.join(miss) + '\n')
    pub = os.path.join(tmp, 'in_pub.pem'); open(pub, 'w').write(run(['git', '-C', ROOT, 'show', 'origin/in-key:in_pub.pem']).stdout)
    enc = run([sys.executable, os.path.join(ROOT, 'tools', 'enc_lyr.py'), lf, pub]).stdout.strip(); assert enc, 'шифрование не вышло'
    r = run(['bash', os.path.join(ROOT, 'tools', 'run_wf.sh'), 'eleven', 'ru', '0', '0', '', '', VOICE, f'{STAB},{STYLE}', MODEL, str(a.variants), enc]); log(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:])
    out = os.path.join(tmp, 'out'); r = run(['bash', os.path.join(ROOT, 'tools', 'dec_out.sh'), 'eleven-out', out])
    man = json.load(open(os.path.join(out, 'manifest.json'))); bt = {}
    for bid, b in man['blocks'].items(): bt[bid] = b
    # id adlibNN_vK -> NN = порядковый номер в miss; проверяем текст
    for i, t in enumerate(miss, 1):
        for k in range(a.variants):
            b = bt.get(f'adlib{i:02d}_v{k}')
            if b and b['text'] == t: shutil.copy(os.path.join(out, f'adlib{i:02d}_v{k}.mp3'), cpath(cache, t, k))
    spent = sum(float(b.get('credits_header') or 0) for b in bt.values() if str(b.get('credits_header') or '').replace('.', '').isdigit())
    lg = open(os.path.join(out, 'run.log'), encoding='utf8').read(); left = [int(x) for x in re.findall(r'осталось (\d+)', lg)]
    json.dump({'spent': spent_tot + spent}, open(sp_f, 'w')); shutil.rmtree(tmp, ignore_errors=True)
    return spent, (left[0] if left else None), (left[-1] if left else None)


def credits_left():
    """остаток кредитов: dry-run workflow (трат нет)"""
    r = run(['bash', os.path.join(ROOT, 'tools', 'run_wf.sh'), 'eleven', 'ru', '1', '1']); tmp = tempfile.mkdtemp(prefix='at_'); run(['bash', os.path.join(ROOT, 'tools', 'dec_out.sh'), 'eleven-out', tmp])
    try: m = re.findall(r'осталось (\d+)', open(os.path.join(tmp, 'run.log'), encoding='utf8').read()); return int(m[0]) if m else None
    except OSError: return None
    finally: shutil.rmtree(tmp, ignore_errors=True)


# ---------------- выбор вариантов ----------------
def load_line(path, SR, lvl=-22.):
    """озвучка строки -> моно SR: обрезка, уровень (деноиз/фейды — позже, postclean по подогнанному голосу: подгонка по сетке идёт по тем же сигналам, что и раньше)"""
    import librosa, numpy as np
    x = librosa.load(path, sr=SR, mono=True)[0]; x, _ = librosa.effects.trim(x, top_db=38); pad = int(.03 * SR); x = np.pad(x, (pad, pad)); e = x[np.abs(x) > .02 * np.abs(x).max()]
    g = 10 ** (lvl / 20) / (np.sqrt((e ** 2).mean()) + 1e-9); x = (x * g).astype(np.float32); f = int(.006 * SR); x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f); return x


def postclean(y, SR, denoise_db=7., fade_ms=12.):
    """чистка подогнанного голоса секции (после подгонки по сетке, до цепочки): мягкий деноиз по профилю из пауз (ElevenLabs mp3 128: шипение пауз/«электронные» хвосты), де-клик,
    косинусные фейды 10–30 мс на границах кусков речи (стыки строк/секций). -> (y, {noise_floor_db до/после, clicks, phrases})"""
    import numpy as np, voice_clean as VC, voice_qa as QA
    f0 = VC.noise_floor_db(y, SR)
    if denoise_db > 0: y = VC.denoise(y, SR, max_db=denoise_db)
    y, nc = VC.declick(y); n = 0
    for a, b in QA.phrases(y, SR, gap=.12):
        i0 = max(0, a - int(.03 * SR)); i1 = min(len(y), b + int(.03 * SR))   # граница — чуть шире найденной (порог −38 дБ режет начало/хвост)
        y[i0:i1] = VC.fade_edges(y[i0:i1], SR, fade_ms); n += 1
    return y.astype(np.float32), dict(floor_before=round(f0, 1), floor_after=round(VC.noise_floor_db(y, SR), 1), clicks=nc, phrases=n)


def rank_variants(cache, orig, spoken_list, a):
    """все кандидаты строки (оригинал + транслит × варианты): WER Whisper-small ru к ИСХОДНОЙ строке, размах F0 -> список по возрастанию штрафа"""
    import numpy as np, librosa, asr_meter as M, rapfit as R
    wf = os.path.join(cache, 'wer.json'); W = json.load(open(wf)) if os.path.exists(wf) else {}; res = []
    for sp in spoken_list:
        for k in range(a.variants):
            f = cpath(cache, sp, k)
            if not os.path.exists(f): continue
            kk = ckey(sp, k) + '|' + hashlib.sha1(orig.encode()).hexdigest()[:8]
            if kk not in W:
                x, sr = M.load_any(f); h = M.transcribe(x, sr, 'ru', 'small'); w = R.wer_translit(orig, h); w2 = R.wer_translit(sp, h)
                y = librosa.resample(x.astype(np.float32), orig_sr=sr, target_sr=16000) if sr != 16000 else x.astype(np.float32); f0 = librosa.pyin(y, fmin=80, fmax=600, sr=16000, frame_length=1024)[0]; f0 = f0[~np.isnan(f0)]
                rng = float(12 * np.log2(np.percentile(f0, 95) / np.percentile(f0, 5))) if len(f0) > 20 else 0.
                W[kk] = dict(wer=round(w, 3), wer_spoken=round(w2, 3), rng=round(rng, 1), dur=round(len(x) / sr, 2), hyp=h); json.dump(W, open(wf, 'w'), ensure_ascii=False)
            v = W[kk]; res.append(dict(file=f, spoken=sp, k=k, wer=v['wer'], wer_spoken=v['wer_spoken'], rng=v['rng'], dur=v['dur'], score=v['wer'] + .02 * v['dur'] - .015 * min(v['rng'], 14)))
    return sorted(res, key=lambda c: c['score'])


# ---------------- голос: светлее ----------------
def chunks(y, SR, gap=.45, maxlen=8.):
    """сухой стем -> куски речи (разрез по паузам > gap, длина <= maxlen) для Whisper"""
    import numpy as np
    H = int(.02 * SR); k = len(y) // H; e = np.sqrt((y[:k * H].reshape(k, H) ** 2).mean(1)); act = e > e.max() * .02; out = []; i = 0
    while i < k:
        if not act[i]: i += 1; continue
        j = i; last = i
        while j < k and (j - last) * .02 < gap and (j - i) * .02 < maxlen:
            if act[j]: last = j
            j += 1
        out.append(y[max(0, i * H - 2000):(last + 1) * H + 2000]); i = j
    return out


def anime(x, SR, st=None, fs=1.10, target_hz=265.):
    """WORLD: питч выше (медиана к ~265 Гц, не больше +4 п/т) и формант-сдвиг fs — светлее, моложе; без «резины» (шаг f0 глобальный)"""
    import numpy as np, voxstyle as V
    W = V.WorldStem(x, SR, floor=80, ceil=900); f0 = W.f0; v = f0 > 0
    if st is None: st = float(np.clip(12 * np.log2(target_hz / max(np.median(f0[v]), 80.)), 0, 4)) if v.sum() > 20 else 0.
    y = W.synth(f0=np.where(v, f0 * 2 ** (st / 12), 0.), fshift=fs); y = np.pad(y, (0, max(0, len(x) - len(y))))[:len(x)]; return y.astype(np.float32), st


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--text', required=True); ap.add_argument('--beat', required=True); ap.add_argument('--seed', type=int, required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--cache', default=os.path.expanduser('~/.cache/ts_auto')); ap.add_argument('--translit', default=None); ap.add_argument('--variants', type=int, default=3)
    ap.add_argument('--max-credits', type=float, default=200.); ap.add_argument('--total-cap', type=float, default=400.); ap.add_argument('--dry', action='store_true', help='только план/оценка кредитов, без ElevenLabs и рендера')
    ap.add_argument('--color', default='auto', choices=['auto', 'clean', 'mid', 'dirty']); ap.add_argument('--flow-template', default='auto'); ap.add_argument('--flow-alpha', type=float, default=.5)
    ap.add_argument('--lufs', type=float, default=-11.5); ap.add_argument('--no-anime', action='store_true'); ap.add_argument('--anime-st', type=float, default=None); ap.add_argument('--anime-fs', type=float, default=1.10)
    ap.add_argument('--line-bars', default='auto', choices=['auto', '2'], help='auto: короткая строка (<1 такта) занимает 1 такт, иначе блоки по 2'); ap.add_argument('--vox-mid', type=float, default=6.0); ap.add_argument('--dip', type=float, default=6.0); ap.add_argument('--cap', type=float, default=6.0, help='голос может быть громче broadband-fader на столько дБ'); ap.add_argument('--name', default='auto'); ap.add_argument('--beat-dir', default=None, help='готовый каталог local_beat (иначе рендерится в OUT/beat)'); ap.add_argument('--no-listen', action='store_true'); ap.add_argument('--denoise', type=float, default=7., help='макс. подавление шума озвучки, дБ (0 = выкл)'); ap.add_argument('--fade-ms', type=float, default=12., help='косинусные фейды краёв кусков голоса, мс'); ap.add_argument('--vox-peak', type=float, default=-4.5, help='пик голоса перед мастер-лимитером, dBFS (голосовой лимитер; 99 = выкл)'); ap.add_argument('--glue', type=int, default=1, help='лёгкий мастер: ФВЧ 25 Гц + склейка 1.5:1 до замера громкости'); ap.add_argument('--no-qa', action='store_true'); ap.add_argument('--credits', action='store_true', help='напечатать остаток кредитов')
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True); os.makedirs(a.cache, exist_ok=True); t00 = time.time()
    extra = json.load(open(a.translit, encoding='utf8')) if a.translit else {}; extra = {k.lower(): v for k, v in extra.items()}
    sec = parse_text(a.text); lines = sec['verse'] + sec['hook']; tr = {l: translit_line(l, extra) for l in lines}; texts = []
    for l in lines:
        for t in (l, tr[l]):
            if t and t not in texts: texts.append(t)
    log(f'строк {len(lines)} (куплет {len(sec["verse"])}, хук {len(sec["hook"])}), озвучек-текстов {len(texts)}')
    spent, before, after = eleven_generate(texts, a, a.cache)
    if a.dry: return
    if spent: after = credits_left() or after
    log(f'кредиты: потрачено по заголовкам {spent:.0f}, остаток до {before}, после {after}')
    # ---- бит ----
    import numpy as np, soundfile as sf, librosa
    bd = a.beat_dir or os.path.join(a.out, 'beat')
    if not os.path.exists(os.path.join(bd, 'beat.wav')): r = run([sys.executable, os.path.join(ROOT, 'tools', 'local_beat.py'), bd, a.beat, str(a.seed)]); assert os.path.exists(os.path.join(bd, 'beat.wav')), r.stderr[-400:]
    import voice_grid as VG, voice_make as VM, voice_adapt as VA, voice_clean as VC, voice_qa as QA
    SR = VG.SR; binfo = json.load(open(os.path.join(bd, 'beat_info.json'))); ev0 = json.load(open(os.path.join(bd, 'beat_events.json'))); bar = 240. / float(ev0['bpm']); vs0 = [s for s in ev0['sections'] if s['name'] == 'verse'][0]
    w = VM.load_beat(bd, int(round(vs0['t0'] / bar)), float(binfo['dur']) + .1); w.hooks = [(s[1], s[2]) for s in w.sec if s[0] == 'hook']; n = w.n; log(f'бит: {w.bpm:.0f} bpm, {w.mname}, секции {[(s[0], round(s[1], 1)) for s in w.sec]}')
    # ---- выбор вариантов (по строке; повторы одной строки берут следующий по рангу) ----
    ranks = {l: rank_variants(a.cache, l, [t for t in (l, tr[l]) if t], a) for l in set(lines)}; used = {}
    for l, R_ in ranks.items(): log('  вариант %-34s лучший WER %.2f (%s, v%d); все: %s' % (l[:34] if False else '#' + str(sorted(ranks).index(l)), R_[0]['wer'], 'транслит' if R_[0]['spoken'] != l else 'оригинал', R_[0]['k'], [(c['spoken'] != l and 't' or 'o', c['k'], c['wer']) for c in R_]))

    def take(l):
        i = used.get(l, 0); used[l] = i + 1; R_ = ranks[l]; good = [c for c in R_ if c['wer'] <= max(.45, R_[0]['wer'] + .15)] or R_[:1]; return good[i % len(good)]
    # ---- сборка по секциям + подгонка ----
    G = VG.slot_map(w.ev, w.bpm, 0., n / SR); y_all = np.zeros(n, np.float32); y_raw = np.zeros(n, np.float32); cleanrep = []; secrep = []; picks = []; nb_total = int(n / SR // w.bar)
    for si, (nm, t0, t1) in enumerate(w.sec):
        if nm not in ('verse', 'hook') or not sec[nm]: continue
        bars = int(round((t1 - t0) / w.bar)); seq = []; used_bars = 0; i = 0
        while used_bars < bars:
            l = sec[nm][i % len(sec[nm])]; c = take(l); x = load_line(c['file'], SR); need = len(x) / SR + .2
            q = 1 if (need <= w.bar * .95 and a.line_bars == 'auto') else int(np.ceil(need / (2 * w.bar))) * 2
            if used_bars + q > bars:
                if not seq: q = bars
                else: break
            seq.append((l, c, x, q)); used_bars += q; i += 1
        xs = []
        for l, c, x, q in seq:
            if not a.no_anime: x, st = anime(x, SR, a.anime_st, a.anime_fs)
            else: st = 0.
            xs.append(np.pad(x, (0, max(0, int(q * w.bar * SR) - len(x))))); picks.append(dict(sec=si, name=nm, line=lines.index(l), spoken='translit' if c['spoken'] != l else 'orig', k=c['k'], wer=c['wer'], bars=q, anime_st=round(st, 2)))
        xsec = np.concatenate(xs); b0 = int(round(t0 / w.bar)); b1 = b0 + used_bars
        reg = dict(vb=b0, hook_bar=(b0 if nm == 'hook' else None), n_bars=b1)
        y, rep, _ = VG.run(xsec, G, [t0], n, log=lambda *q: None, iters=0, flow=dict(spec=a.flow_template, alpha=a.flow_alpha, regions=reg)); y_raw[:len(y)] += y[:n]; y, pc = postclean(y, SR, a.denoise, a.fade_ms); y_all[:len(y)] += y[:n]; cleanrep.append(pc)
        st_ = rep['stretch']; secrep.append(dict(sec=si, name=nm, bars=used_bars, syl=rep['syl'], r=rep['r'], word_max=st_['word_max'], phrase_max=st_['phrase_max'], ref=' '.join(l for l, _, _, _ in seq), flow=rep.get('flow_template', {}).get('ids') or rep.get('flow_template', {}).get('verse') or rep.get('flow_template', {}).get('hook'),
                                                  planned_on20=rep['planned_realized']['on20'], indep_B_on20=rep['after']['B'].get('on20'), hnr_after=rep['quality_after']['hnr_db'], hnr_before=rep['quality_before']['hnr_db'], y=y))
        log(f'  секция {si} {nm}: {used_bars} тактов, слогов {rep["syl"]}, r {rep["r"]}, растяжка слово/фраза {st_["word_max"]}/{st_["phrase_max"]}, ударные на кик/снейр ±20 мс (независимо) {rep["after"]["B"].get("on20")}')
    y_raw = y_raw / max(1., float(np.abs(y_raw).max()) / .9); y_all = y_all / max(1., float(np.abs(y_all).max()) / .9)
    # ---- цвет, цепочка, сведение ----
    rep = VM.stage(w, y_all, a.color, a.name, a.out, target=a.lufs, vox_mid=a.vox_mid, dip=a.dip, cap=a.cap, vox_peak=(None if a.vox_peak > 50 else a.vox_peak), glue=bool(a.glue)); d = rep.pop('_dir'); dry = np.load(os.path.join(d, 'dry.npy')); shutil.rmtree(d, ignore_errors=True)
    ind = VG.measure(y_raw, G, alt_bias=0.); ind_clean = VG.measure(y_all, G, alt_bias=0.)  # независимая проверка по всему голосу: до чистки (= подгонка) и после чистки
    # WER по секциям на подогнанном сухом голосе (куски по 7 с)
    import asr_meter as M, rapfit as R
    wers = []; pairs = []
    for s in secrep:
        y = s.pop('y'); ref = s.pop('ref'); hyp = ' '.join(M.transcribe(c, SR, 'ru', 'small') for c in chunks(y, SR))
        ww = R.wer_translit(ref, hyp); s['wer_fit'] = round(ww, 3); wers.append(ww); pairs.append(dict(ref=ref, hyp=hyp, sec=s['name']))
    rep.update(dict(picks=picks, sections=secrep, indep_all=ind, indep_all_clean=ind_clean, clean=cleanrep, wer_fit_mean=round(float(np.mean(wers)), 3) if wers else None, credits=dict(spent=spent, before=before, after=after), beat=dict(prompt=a.beat, seed=a.seed, bpm=w.bpm, key=w.mname), secs=round(time.time() - t00, 1)))
    if not a.no_qa:
        bref = os.path.join(a.out, '_beat_ref.wav'); sf.write(bref, (w.beat * 10 ** (rep['mix']['gain'] / 20)).astype(np.float32), SR)
        rep['qa'] = QA.qa(os.path.join(a.out, a.name + '_voxstem.mp3'), os.path.join(a.out, a.name + '_beatstem.mp3'), os.path.join(a.out, a.name + '.mp3'), pairs, bref); os.remove(bref); rep['qa']['hyps'] = pairs
    json.dump(rep, open(os.path.join(a.out, a.name + '_report.json'), 'w'), indent=1, default=str, ensure_ascii=False)
    m = rep['mix']; log(f'ИТОГ {a.name}: LUFS {m["lufs"]}, голос-бит fader {m["fader"]} дБ; ударные ±20 мс (независимо, по всему голосу) {ind.get("B", {}).get("on20")}, ±40 {ind.get("B", {}).get("on40")} (после чистки {ind_clean.get("B", {}).get("on20")}); WER после подгонки {rep["wer_fit_mean"]}; {rep["secs"]} с')
    if not a.no_listen:
        lj = os.path.join(a.out, a.name + '_listen.json'); r = run([sys.executable, os.path.join(ROOT, 'tools', 'listen.py'), os.path.join(a.out, a.name + '.mp3'), '--voice', os.path.join(a.out, a.name + '_voxstem.mp3'), '--music', os.path.join(a.out, a.name + '_beatstem.mp3'), '--no-asr', '--json', lj]); open(os.path.join(a.out, a.name + '_listen.txt'), 'w').write(r.stdout)
        keep = [l for l in r.stdout.splitlines() if re.search(r'LUFS|пик|голос|1–4|бас|моно', l, re.I)]; log('\n'.join(keep[:14]))


if __name__ == '__main__': main()
