#!/usr/bin/env python3
"""v57: проверка автопополняемого банка app/lib/auto (tools/bank/grow.py) и его подключения к движку.
  python3 tools/test_bankgrow.py --check-only [--auto app/lib/auto]      # только индекс/файлы/лицензии (без браузера; запускается в workflow)
  python3 tools/test_bankgrow.py [OUT=/home/claude/bankgrow/out_t] [--auto app/lib/auto] [--base СТАРЫЙ_index.html] [--new НОВЫЙ_index.html]
Проверки движка (playwright, Chrome — /usr/bin/google-chrome или $CHROME):
  1) без auto/ (404) — звук побитово как у базовой версии index.html (--base; по умолчанию git HEAD);
  2) слово-тег в подсказке -> звук с этим тегом в треке (3 примера + русское слово), LUFS/клипы/истинный пик в норме, трек отличается от «без auto»;
  3) ударные au в палитре роли <= 25 %; доля треков, где au вообще встретился;
  4) CC-BY: кредит источника печатается в строке трека (источник chip временно помечается CC-BY — только в тесте)."""
import sys, os, json, re, hashlib, subprocess, threading, http.server, functools, tempfile, shutil, base64, copy
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..'))
args = [a for a in sys.argv[1:] if not a.startswith('--')]
def opt(name, d=None):
    for i, a in enumerate(sys.argv):
        if a == name and i + 1 < len(sys.argv): return sys.argv[i + 1]
    return d
AUTO = os.path.abspath(opt('--auto', os.path.join(REPO, 'app', 'lib', 'auto'))); CHECK = '--check-only' in sys.argv
OUT = args[0] if args else '/home/claude/bankgrow/out_t'
bad = []; ok_n = 0
def chk(c, msg):
    global ok_n
    if c: ok_n += 1
    else: bad.append(msg); print('  ПРОВАЛ:', msg)

# ---------------------------------------------------------------- индекс/файлы/лицензии
ALLOWED = {'CC0', 'CC-BY-3.0', 'CC-BY-4.0'}; ROLES = {'kick', 'snare', 'clap', 'hat', 'ohat', 'perc', 'crash', '808', 'bass', 'lead', 'pad', 'inst', 'fx'}
def check_index():
    ip = os.path.join(AUTO, 'index.json'); chk(os.path.exists(ip), 'нет index.json')
    if not os.path.exists(ip): return None
    idx = json.load(open(ip)); sn = idx['sounds']; src = idx['src']; cr_txt = open(os.path.join(AUTO, 'CREDITS.txt'), encoding='utf-8').read() if os.path.exists(os.path.join(AUTO, 'CREDITS.txt')) else ''
    chk(len(sn) > 0, 'банк пуст'); chk(bool(cr_txt), 'нет CREDITS.txt')
    reg = json.load(open(os.path.join(AUTO, 'registry.json'))); chk(len(reg['seen']) >= len(sn) * 0.5, 'registry.seen слишком мал')
    fs = [s['f'] for s in sn]; chk(len(fs) == len(set(fs)), 'дубли имён файлов'); tot = 0
    for s in sn:
        p = os.path.join(AUTO, s['f']); chk(os.path.exists(p), 'нет файла ' + s['f'])
        if os.path.exists(p): tot += os.path.getsize(p)
        chk(s['r'] in ROLES, 'роль %s у %s' % (s['r'], s['f'])); chk(s['s'] in src, 'нет источника у ' + s['f'])
        sm = src.get(s['s'], {}); chk(sm.get('lic') in ALLOWED, 'лицензия %s у %s' % (sm.get('lic'), s['f']))
        chk(bool(sm.get('url')) and bool(sm.get('n')), 'нет url/имени источника у ' + s['f'])
        if (sm.get('lic') or '').startswith('CC-BY'):
            chk(bool(sm.get('cr')), 'CC-BY без кредита: ' + s['s']); chk(bool(sm.get('cr')) and sm['cr'] in cr_txt, 'кредит CC-BY не в CREDITS.txt: ' + s['s'])
        chk(isinstance(s.get('t'), list) and len(s['t']) > 0, 'нет тегов у ' + s['f']); chk(s['len'] > .01 and s['ct'] >= 0, 'странные признаки у ' + s['f'])
        if s['r'] in ('bass', '808', 'lead', 'pad', 'inst') : chk(s.get('hz', 0) > 0, 'нет hz у тонального ' + s['f'])
    chk(tot / 1048576 <= 150, 'банк > 150 МБ: %.1f' % (tot / 1048576))
    # реестр источников: только разрешённые лицензии
    sj = json.load(open(os.path.join(HERE, 'bank', 'sources.json')))
    for sc in sj['sources']:
        chk(sc['license'] in ALLOWED, 'в sources.json запрещённая лицензия: ' + sc['id']); chk(sc['license'] == 'CC0' or bool(sc.get('credit')), 'sources.json: CC-BY без credit ' + sc['id']); chk(len(sc['commit']) == 40, 'не закреплён коммит ' + sc['id'])
    # аудио: декодируется, пик <= 0.98, не тишина
    import soundfile as sf, numpy as np
    for s in sn[:: max(1, len(sn) // 60)]:
        p = os.path.join(AUTO, s['f'])
        try: x, sr = sf.read(p); pk = float(np.abs(x).max())
        except Exception as e: chk(False, 'не декодируется ' + s['f']); continue
        chk(0.02 < pk <= .985 and sr == 44100, 'уровень/частота %s pk=%.3f sr=%d' % (s['f'], pk, sr))
    by = {}
    for s in sn: by[s['r']] = by.get(s['r'], 0) + 1
    print('индекс: %d звуков, %.1f МБ; роли %s; источники %s' % (len(sn), tot / 1048576, json.dumps(by), json.dumps({k: v['lic'] for k, v in src.items()})))
    return idx

idx = check_index()
if CHECK or not idx:
    print('ИТОГ: %d проверок OK, %d провалов' % (ok_n, len(bad))); sys.exit(1 if bad else 0)

# ---------------------------------------------------------------- движок
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
os.makedirs(OUT, exist_ok=True); TMP = tempfile.mkdtemp(prefix='bg_', dir='/home/claude/bankgrow')
BASE = opt('--base')
# базовая версия index.html: --base или git HEAD
old_html = os.path.join(TMP, 'old_index.html')
if BASE: shutil.copy(BASE, old_html)
else: open(old_html, 'wb').write(subprocess.run(['git', '-C', REPO, 'show', 'HEAD:app/index.html'], check=True, capture_output=True).stdout)
def mkroot(name, html):
    r = os.path.join(TMP, name); os.makedirs(r)
    for f in os.listdir(os.path.join(REPO, 'app')):
        if f != 'index.html': os.symlink(os.path.join(REPO, 'app', f), os.path.join(r, f))
    shutil.copy(html, os.path.join(r, 'index.html')); return r
R_OLD = mkroot('old', old_html); R_NEW = mkroot('new', opt('--new', os.path.join(REPO, 'app', 'index.html')))
AUTO_TEST = os.path.join(TMP, 'auto_ccby'); shutil.copytree(AUTO, AUTO_TEST)
ji = json.load(open(os.path.join(AUTO_TEST, 'index.json')))
if 'chip' in ji['src']: ji['src']['chip'].update({'lic': 'CC-BY-4.0', 'cr': 'TESTCREDIT chip by Tester (CC BY 4.0)'})
json.dump(ji, open(os.path.join(AUTO_TEST, 'index.json'), 'w'))
class H(http.server.SimpleHTTPRequestHandler):
    auto = None
    def log_message(self, *a, **k): pass
    def translate_path(self, path):
        p = path.split('?')[0]
        if p.startswith('/lib/auto/'):
            if self.auto is None: return '/nonexistent/x'
            return os.path.join(self.auto, p[len('/lib/auto/'):])
        return super().translate_path(path)
def serve(root, auto):
    h = type('H2', (H,), {'auto': auto}); srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(h, directory=root)); threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv
JS_GEN = """async([pr,seed])=>{const r=await TSL.generate(pr,{seed,noStore:true});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 const a=r.info.au;return{b64:btoa(s),line:r.info.line,samples:r.info.samples||[],au:a,ms:r.info.ms,tags:(window.TSL.AUS&&window.TSL.AUS.byTag)?window.TSL.AUS.byTag.size:-1}}"""
JS_PAL = """async([prs,n])=>{await TSL.generate('trap',{seed:1,noStore:true});const o=[];for(let i=0;i<n;i++){const pr=prs[i%prs.length],S=TSL.plan(TSL.parsePrompt(pr),i*7+3),E=TSL.compose(S);TSL.assign(E,S);
 const pal={};for(const c of Object.keys(S.pal)){pal[c]=[S.pal[c].length,S.pal[c].filter(x=>x.au).length]}o.push({pal,au:S.packs.filter(q=>q.startsWith('au_')).length})}return o}"""
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
def run(root, auto, jobs, pal=None):
    srv = serve(root, auto); res = []; pr = None
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); base = f'http://127.0.0.1:{srv.server_port}'
        ctx.add_init_script(f"window.TS_LIB_BASE='{base}/lib/'"); pg = ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)[:160]))
        pg.goto(base + '/index.html'); pg.wait_for_function('window.TSL')
        for j in jobs: res.append(pg.evaluate(JS_GEN, j))
        if pal: pr = pg.evaluate(JS_PAL, pal)
        b.close()
    srv.shutdown(); return res, pr, errs
h64 = lambda b64: hashlib.sha1(base64.b64decode(b64)).hexdigest()
def save(b64, name):
    p = os.path.join(OUT, name + '.wav'); open(p, 'wb').write(base64.b64decode(b64)); return p

PRS = [('dark trap', 11), ('lofi chill', 12), ('', 13)]
print('1) без auto/ = базовая версия побитово'); old, _, e0 = run(R_OLD, None, PRS); new0, _, e1 = run(R_NEW, None, PRS)
for (pr, sd), a, b in zip(PRS, old, new0):
    chk(h64(a['b64']) == h64(b['b64']), 'без auto звук отличается от базы: «%s» seed %d' % (pr, sd)); chk(b['au'] is None, 'info.au при отсутствии auto')
chk(not e0 and not e1, 'ошибки страницы: %s %s' % (e0, e1))

print('2) слово-тег -> звук в треке'); tagsets = {}
for s in idx['sounds']:
    for t in s['t']: tagsets.setdefault(t.lower(), []).append(s)
wanted = [t for t in ('cowbell', 'chiptune', 'guitar', 'harp', 'saxophone', 'organ', 'conga', 'kalimba', 'harmonica', 'tambourine', 'gong', 'marimba', 'vibraphone') if t in tagsets]
print('   теги в банке (для тестов):', wanted[:8], 'всего тегов-триггеров:', len({t for t in tagsets}))
EX = []
for t in wanted[:3]: EX.append(('dark trap ' + t, 21 + len(EX), t))
if 'guitar' in tagsets: EX.append(('мрачный бит гитара', 31, 'guitar'))
elif 'cowbell' in tagsets: EX.append(('мрачный бит ковбелл', 31, 'cowbell'))
jobs = [(p, s) for p, s, _ in EX]; res, _, e2 = run(R_NEW, AUTO, jobs + [('dark trap', 21)])
chk(not e2, 'ошибки страницы с auto: %s' % e2)
base_au = res[-1]; res = res[:-1]
for (pr, sd, tg), r in zip(EX, res):
    au = r['au'] or {}; fo = [q for q in au.get('forced', []) if q['tag'] == tg or tg in q['tag'] or q['tag'] in tg]
    chk(bool(fo), 'тег «%s» не сработал (%s)' % (tg, pr))
    if fo:
        fl = set(fo[0]['f']); got = fl & set(r['samples'])
        chk(bool(got), 'звук тега «%s» не попал в сэмплы трека' % tg); chk(fo[0]['n'] >= 2, 'мало событий тега «%s»: %s' % (tg, fo[0]['n']))
        it = [s for s in tagsets[tg] if 'auto/' + s['f'] in fl]; chk(bool(it) and tg in [x.lower() for x in it[0]['t']], 'у звука нет тега ' + tg)
    wav = save(r['b64'], re.sub(r'\W+', '_', pr)[:30] + '_%d' % sd); I, tp = ff_loud(wav); x, sr = sf.read(wav)
    chk(-13.5 < I < -8.5, 'LUFS %.1f (%s)' % (I, pr)); chk(tp <= -.3, 'истинный пик %.2f (%s)' % (tp, pr)); chk(int((np.abs(x) >= .999).sum()) == 0, 'клиппинг (%s)' % pr)
    print('   «%s»: LUFS %.1f TP %.2f; au=%s; %s' % (pr, I, tp, json.dumps({k: au.get(k) for k in ('n', 'by', 'forced')}, ensure_ascii=False)[:230], r['line'][-150:]))
# слово-тег меняет трек (тот же сид без тега)
if res and EX[0][0].startswith('dark trap'):
    chk(h64(res[0]['b64']) != h64(base_au['b64']), 'тег не изменил звук')

print('3) палитра: au <= 25 % роли'); PAL = ['', 'trap', 'drill', 'phonk', 'lofi', 'rage', 'ambient soft', 'glitch hyperpop', 'dnb', 'experimental']
srv = serve(R_NEW, AUTO)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); base = f'http://127.0.0.1:{srv.server_port}'
    ctx.add_init_script(f"window.TS_LIB_BASE='{base}/lib/'"); pg = ctx.new_page(); pg.goto(base + '/index.html'); pg.wait_for_function('window.TSL'); pr = pg.evaluate(JS_PAL, [PAL, 60]); b.close()
srv.shutdown(); mx = {}; withau = 0
for o in pr:
    withau += 1 if o['au'] else 0
    for c, (n, k) in o['pal'].items():
        if n: mx[c] = max(mx.get(c, 0), k / n)
        chk(k <= max(1, int(.25 * n)) + 0, 'au в палитре %s: %d из %d' % (c, k, n))
print('   треков с au-паком в палитре: %d/%d; макс доля по ролям: %s' % (withau, len(pr), {c: round(v, 2) for c, v in mx.items()}))

print('4) CC-BY: кредит в строке трека')
res4, _, e4 = run(R_NEW, AUTO_TEST, [('dark trap chiptune', 41)]); r4 = res4[0]
if 'chiptune' in tagsets:
    chk('TESTCREDIT' in r4['line'], 'кредит CC-BY не напечатан в строке трека'); print('   ', r4['line'][-170:])
res5, _, _ = run(R_NEW, AUTO_TEST, [('dark trap', 42)])
chk(('TESTCREDIT' in res5[0]['line']) == ('chip' in ((res5[0]['au'] or {}).get('by') or {})), 'кредит CC-BY не соответствует использованию источника')
shutil.rmtree(TMP, ignore_errors=True)
print('ИТОГ: %d проверок OK, %d провалов' % (ok_n, len(bad)))
for m in bad: print(' -', m)
sys.exit(1 if bad else 0)
