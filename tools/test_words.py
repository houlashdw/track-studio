#!/usr/bin/env python3
"""v56: ЗВУКОВЫЕ ЭСТЕТИКИ (pixel/opium/gore/hyper/cowbell/dariacore/cloud/vapor/synthwave) и жёсткие слова инструментов.
Для каждой эстетики 3 сида: признаки (по info.aes/info.instReq/lastEvents и по аудио), LUFS/TP/клипы/хук>остального, время сборки против контроля (тот же сид, нейтральная подсказка);
образцы mp3 по 30 с вокруг первого хука. Плюс часть A: слова инструментов (electric guitar, электрогитара, acoustic, piano, 808, bass guitar...) реально дают инструмент в лиде.
Запуск: python3 tools/test_words.py [папка_вывода=/home/claude/words] [seeds=101,202,303]   (playwright, numpy, soundfile, ffmpeg; Chrome — /usr/bin/google-chrome или $CHROME)"""
import sys, os, json, base64, re, subprocess, threading, http.server, functools
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
OUT = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/words'; os.makedirs(OUT, exist_ok=True)
SEEDS = [int(x) for x in (sys.argv[2] if len(sys.argv) > 2 else '101,202,303').split(',')]
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async([pr,seed])=>{const r=await TSL.generate(pr,{seed,noStore:true});const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 const i=r.info,E=TSL.lastEvents;return{info:{aes:i.aes,instReq:i.instReq,bpm:i.bpm,secs:i.secs,ms:i.ms,bass:i.bass,dist:i.dist,key:i.key,line:i.line,und:i.und},ev:{bpm:E.bpm,sections:E.sections,kick:E.kick,snare:E.snare,hat:E.hat,b808:E.b808,lead:E.lead,arp:E.arp,pad:E.pad,stab:E.stab},b64:btoa(s)}}"""
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
def feats(path, inf):
    x, sr = sf.read(path); m = x.mean(1) if x.ndim > 1 else x; I, tp = ff_loud(path); secs = []
    for s_ in inf['secs']:
        sf.write(f'{OUT}/_seg.wav', x[int(s_['t0'] * sr):int(s_['t1'] * sr)], sr); secs.append((s_['name'], ff_loud(f'{OUT}/_seg.wav')[0]))
    hk = [l for n, l in secs if n == 'hook']; lo = [l for n, l in secs if n in ('intro', 'verse', 'break', 'outro')]
    n = min(len(m), sr * 60); sp = np.abs(np.fft.rfft(m[:n] * np.hanning(n))) ** 2; fr = np.fft.rfftfreq(n, 1 / sr); tot = sp.sum() + 1e-18
    band = lambda a, b: 10 * np.log10(sp[(fr >= a) & (fr < b)].sum() / tot + 1e-18)
    crest = 20 * np.log10(np.abs(m).max() / (np.sqrt((m ** 2).mean()) + 1e-12))
    return dict(I=I, tp=tp, clip=int((np.abs(x) >= .999).sum()), hook_gt=bool(hk and lo and np.mean(hk) > np.mean(lo)), hf12=band(12000, 22050), mid=band(2000, 8000), crest=crest, sr=sr, dur=len(x) / sr)
def hook_bars(ev):
    sp = 240 / ev['bpm']; return [(s['t0'], s['t1']) for s in ev['sections'] if s['name'] == 'hook'], sp
def per_bar(arr, ev):
    hk, sp = hook_bars(ev); n = 0; bars = 0
    for a, b in hk:
        bars += max(1, round((b - a) / sp)); n += sum(1 for e in arr if a <= e[0] < b)
    return n / max(1, bars)
def pcs_dis(ev):   # доля аккордов пэда, где есть интервал 1 или 6 полутонов между нотами
    ok = tot = 0
    for t, d, ms in ev['pad']:
        tot += 1; pc = sorted(set(int(m) % 12 for m in ms)); ok += any(((b - a) % 12) in (1, 6, 11) for a in pc for b in pc if a != b)
    return ok / max(1, tot)
def sample(path, inf, name):
    x, sr = sf.read(path); hk = [s for s in inf['secs'] if s['name'] == 'hook']; t0 = max(0, (hk[0]['t0'] - 2 * 240 / inf['bpm']) if hk else 0)
    sf.write(f'{OUT}/_cut.wav', x[int(t0 * sr):int((t0 + 30) * sr)], sr); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', f'{OUT}/_cut.wav', '-b:a', '192k', f'{OUT}/{name}.mp3'])
def run(pg, pr, sd, name, keep=True):
    r = pg.evaluate(JS, [pr, sd]); path = f'{OUT}/{name}.wav'; open(path, 'wb').write(base64.b64decode(r['b64'])); i = r['info']; f = feats(path, i)
    if keep: sample(path, i, name)
    os.remove(path); return i, r['ev'], f
bad = []; rows = []; CTL = {}; MS = []
AES_P = {
 'pixel': ['pixel', 'пиксельный трек', '8-bit trap'], 'opium': ['opium', 'опиум'], 'gore': ['gore', 'горе', 'horrorcore'], 'hyper': ['hyperpop'], 'cowbell': ['drift phonk'], 'dariacore': ['dariacore'],
 'cloud': ['cloud rap'], 'vapor': ['vaporwave'], 'synthwave': ['synthwave']}
INST = [('electric guitar', 'egtr', 'ik_egtr'), ('электрогитара', 'egtr', 'ik_egtr'), ('electric guitar', 'egtr', 'ik_egtr'), ('acoustic guitar', 'agtr', 'ik_agtr'), ('акустическая гитара', 'agtr', 'ik_agtr'), ('acoustic', 'agtr', 'ik_agtr'), ('piano', 'pian', 'ik_pian'),
        ('пианино', 'pian', 'ik_pian'), ('bass guitar', 'bassg', 'ik_bassg'), ('бас гитара', 'bassg', 'ik_bassg'), ('бас-гитара', 'bassg', 'ik_bassg'), ('violin', 'vln', 'ik_vln'), ('organ', 'orgn', 'ik_orgn'), ('rhodes', 'rhod', 'ik_rhod'), ('distorted guitar', 'dgtr', 'ik_dgtr')]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=60000)
    pg.evaluate(JS, ['', 1])   # прогрев
    print('A. слова инструментов → инструмент в лиде (info.instReq.got.lead/hook/brk/counter)')
    for pr, key, root in INST:
        for sd, suf in ((SEEDS[0], ''), (SEEDS[-1], ' dark trap')):
            r = pg.evaluate(JS, [pr + suf, sd]); g = r['info']['instReq']['got']; ok = all(str(g[k]).startswith(root) or str(g[k]) == root for k in ('lead', 'hook', 'brk'))
            if key == 'bassg': ok = str(g['bass']).startswith(root)
            print(f'  {pr:22s} s{sd}: lead={g["lead"]} hook={g["hook"]} bass={g["bass"]} {"OK" if ok else "FAIL"}')
            if not ok: bad.append(f'инструмент «{pr}» s{sd}: {g}')
    print('B. слово «808» → режим 808 не синтез (sample/layer) на 8 сидах')
    for pr in ['808 trap', 'trap']:
        ms = [pg.evaluate("async([pr,seed])=>{const r=await TSL.generate(pr,{seed,noStore:true});return r.info.b8mode}", [pr, sd]) for sd in range(1, 9)]; print(f'  {pr:10s}: {ms}')
        if pr == '808 trap' and 'synth' in ms: bad.append(f'808: режим synth при слове 808: {ms}')
    print('C. эстетики')
    for aid, prs in AES_P.items():
        for pr in prs:
            for sd in SEEDS if pr == prs[0] else SEEDS[:1]:
                nm = f'{aid}_{sd}' + ('' if pr == prs[0] else '_' + re.sub(r'\W+', '', pr)[:8]); i, ev, f = run(pg, pr, sd, nm, keep=(pr == prs[0]))
                if sd not in CTL: CTL[sd] = run(pg, 'dark trap', sd, f'ctl_{sd}', keep=False)
                ci, cev, cf = CTL[sd]
                a = i['aes']; chk = []
                if not a or a['id'] != aid: bad.append(f'{nm}: эстетика не распознана ({a and a["id"]})'); continue
                rng = a['bpmRange']; chk.append(('bpm', rng[0] - 1 <= i['bpm'] <= rng[1] + 1))
                chk.append(('понял «Звук:»', any(str(l).startswith('Звук:') for l in (i.get('und') or []))))
                chk.append(('LUFS', -13 <= f['I'] <= -8)); chk.append(('TP', f['tp'] <= -.5)); chk.append(('клипы', f['clip'] == 0)); chk.append(('хук>', f['hook_gt']))
                V = a['voices']
                if aid == 'pixel':
                    allw = [w for r_ in V.values() for w in r_['w']]; share = np.mean([w in ('p125', 'p25', 'p50', 'tri') for w in allw])
                    chk.append(('голоса пульс/tri', share >= .95)); chk.append(('нет fm/lib/karp', not any(w in ('fm', 'lib', 'karp', 'piano') for w in allw)))
                    chk.append(('ударные чип', a['drums'] == 'chip')); chk.append(('биткраш', bool(a['dist']['mc']) and a['dist']['mc'][0] in ('dmp3', 'crush', 'crushn')))
                    arp = per_bar(ev['arp'], ev); chk.append((f'арп {arp:.1f}/такт≥8', arp >= 8)); chk.append((f'HF>12к {f["hf12"]:.0f} дБ ≤ −45 и ≥10 дБ ниже контроля ({cf["hf12"]:.0f})', f['hf12'] <= -45 and f['hf12'] <= cf['hf12'] - 10))
                if aid == 'opium':
                    nsaw = max(sum(1 for w in V[k]['w'] if w == 'saw') for k in ('L', 'H')); chk.append((f'supersaw {nsaw} пил≥5', nsaw >= 5)); chk.append((f'глайды 808 {i["bass"]["glide"]}≥.3', i['bass']['glide'] >= .3))
                    chk.append(('808 фузз+драйв', a['dist']['b8'] is not None and a['dist']['b8'][0] == 'fuzz' and a['b8'] in ('layer', 'sample'))); hv = per_bar(ev['hat'], ev); chk.append((f'хэты {hv:.0f}/такт≥12', hv >= 12))
                    chk.append((f'bpm 140–165', 139 <= i['bpm'] <= 166))
                if aid == 'gore':
                    dis = pcs_dis(ev); chk.append((f'диссонанс пэда {dis:.2f}≥.8', dis >= .8)); chk.append(('фузз 808+ударные', a['dist']['b8'][0] == 'fuzz' and a['dist']['bd'][0] == 'fuzz'))
                    med = np.median([e[1] for e in ev['b808']]) / (60 / i['bpm'] / 4) if ev['b808'] else 9; chk.append((f'стаккато 808 {med:.1f} шага≤3', med <= 3))
                    chk.append((f'грязнее контроля (верх 2–8к {f["mid"]:.0f} vs {cf["mid"]:.0f} дБ)', f['mid'] > cf['mid'] - .5)); chk.append(('тритон и м.2 в ладу', 6 in a['scale'] and 1 in a['scale']))
                MS.append((i['ms'], ci['ms'])); chk.append((f'сборка {i["ms"]/1000:.1f} с ≤ 8,5 (средний контроль + 2)', i['ms'] <= 8500))
                fails = [k for k, v in chk if not v]
                print(f'  {nm:18s} {i["bpm"]:>3} bpm  LUFS {f["I"]:.1f} TP {f["tp"]:.1f} крест {f["crest"]:.1f} HF12 {f["hf12"]:.0f} дБ  сборка {i["ms"]/1000:.1f} с' + f' (контроль {ci["ms"]/1000:.1f})' + ('  FAIL: ' + ', '.join(fails) if fails else '  OK'))
                bad += [f'{nm}: {k}' for k in fails]
    b.close()
print(f'сборка: эстетики в среднем {np.mean([a for a, _ in MS])/1000:.1f} с, контроль (нейтральная подсказка) {np.mean([c for _, c in CTL.values()] if False else [v[0]["ms"] for v in CTL.values()])/1000:.1f} с')
print('FAIL:' if bad else 'OK', *bad, sep='\n  ' if bad else ' ')
sys.exit(1 if bad else 0)
