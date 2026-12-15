#!/usr/bin/env python3
"""v32: проверка jump-семейства («jumpstyle», «hardstyle fast», «hardtekk», «jump») на 12 сидах без банка.
Жалоба: ассеты не под джамп, кик «двоится». Метрики (независимо по аудио стема кика, отдельно от планировщика):
  - доля ударных из паков hard-родни (hard/dnb/tsai_rage/supreme/tsk) и «чистого» hard у кика;
  - double-kick: пары пиков НЧ-огибающей кика (ФНЧ 220 Гц ×2, RMS 25 мс, шаг 2 мс) ближе 60 мс с провалом между ними (двойной удар внутри сэмпла/слой с
    сдвигом/два события), плюс события кика ближе 60 мс (вне роллов их быть не должно);
  - когерентность кик/808 (низ <150 Гц, окно 60 мс): E(k+b)/(E(k)+E(b)) — <0,6 разрушительная фаза, >1,6 конструктивная;
  - яркость/длина кика: центроид первых 46 мс, спад до −30 дБ;
  - лид: доля screech/hoover/supersaw (jlead/saw) против мягких (keys/strings/soft/pluck/air/mallet и lib);
  - LUFS −11…−9, TP ≤ −1, клипы 0, хук > остального, время сборки.
Запуск: python3 tools/test_jump.py OUT [--app app_dir] [--seeds 12] [--mp3 DIR] [--json f] [--cmp before.json] [--fast]
Для «до» — каталог app из старого коммита (git archive HEAD app | tar -x -C X): тест-патч стема кика/счётчиков применяется на лету (в копии).
"""
import sys, os, json, base64, re, subprocess, threading, http.server, functools, shutil, argparse, tempfile
import numpy as np, soundfile as sf
from playwright.sync_api import sync_playwright
ap = argparse.ArgumentParser(); ap.add_argument('out'); ap.add_argument('--app', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')); ap.add_argument('--seeds', type=int, default=12)
ap.add_argument('--mp3'); ap.add_argument('--json'); ap.add_argument('--cmp'); ap.add_argument('--fast', action='store_true'); ap.add_argument('--prompts', default='jumpstyle|hardstyle fast|hardtekk|jump')
A = ap.parse_args(); os.makedirs(A.out, exist_ok=True)
PROMPTS = A.prompts.split('|'); SEEDS = [11 + 17 * i for i in range(A.seeds)]; SOFF = {p_: 5 * i for i, p_ in enumerate(PROMPTS)}   # у каждой подсказки свои сиды (jump и jumpstyle — один разбор)
KIN = {'hard', 'dnb', 'tsai_rage', 'supreme', 'tsk'}; SOFT = re.compile(r'^g(keys|strings|soft|air|mallet|pluck|tape|str)'); HARD = {'jlead', 'saw'}
# --- копия app (старый коммит без стема кика получает тот же тест-патч) ---
root = tempfile.mkdtemp(prefix='tj_', dir='/tmp'); os.makedirs(root, exist_ok=True)
for it in os.listdir(A.app):
    src = os.path.join(A.app, it)
    if it == 'index.html': continue
    if not os.path.exists(os.path.join(root, it)):
        try: os.symlink(os.path.abspath(src), os.path.join(root, it))
        except Exception: pass
html = open(os.path.join(A.app, 'index.html'), encoding='utf-8').read()
if 'kdL = ' not in html and 'kdL=' not in html:   # старый коммит: добавить только измерительные крючки (звук не меняется)
    a = "const GAIN = { kick: .95, snare: .8, clap: .7, hat: .38, hat2: .36, ohat: .32, perc: .42, perc2: .42, crash: .5 }, kicks = [];"
    assert a in html; html = html.replace(a, a[:-1] + ", kdL = new Float32Array(N), kdR = new Float32Array(N), DKU = {};")
    a = "used.add(s.f); if (e.id === 'kick') kicks.push(e.t);"; assert a in html
    html = html.replace(a, a + " const sk0 = (KITC.by[s.f] && KITC.by[s.f].src) || '?', rr = roleOf(e.id); (DKU[rr] || (DKU[rr] = {}))[sk0] = ((DKU[rr] || {})[sk0] || 0) + 1; if (e.ly) DKU.ly = (DKU.ly || 0) + 1;")
    a = "addHit(dL, dR, s.pcm, e.t, gn * (e.g || 1), e.r, e.p || 0, e.lp);"; assert a in html
    html = html.replace(a, a + " if (e.id === 'kick') addHit(kdL, kdR, s.pcm, e.t, gn * (e.g || 1), e.r, e.p || 0, e.lp);")
    a = "if (q) { used.add(q.f); addHit(dL, dR, q.pcm, e.t, gn * e.ly.v * (e.ly.g || 1), 1, e.p || 0, e.ly.lp, Math.floor(e.ly.cap * SR)); }"; assert a in html
    html = html.replace(a, "if (q) { used.add(q.f); addHit(dL, dR, q.pcm, e.t, gn * e.ly.v * (e.ly.g || 1), 1, e.p || 0, e.ly.lp, Math.floor(e.ly.cap * SR)); if (e.id === 'kick') addHit(kdL, kdR, q.pcm, e.t, gn * e.ly.v * (e.ly.g || 1), 1, e.p || 0, e.ly.lp, Math.floor(e.ly.cap * SR)); }")
    a = "window.TSL.stems = { bs: bs.slice(), kicks: kicks.slice(), SR };"; assert a in html
    html = html.replace(a, "window.TSL.stems = { bs: bs.slice(), kicks: kicks.slice(), kk: kdL.slice(), SR };")
    a = "      dur: L.length / SR, ear:"; assert a in html; html = html.replace(a, "      dk: DKU, dur: L.length / SR, ear:")
    a = "if (opts.keepStems) window.TSL.stems"; assert a in html
open(os.path.join(root, 'index.html'), 'w', encoding='utf-8').write(html)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=root)); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f'http://127.0.0.1:{srv.server_port}/index.html'; LIBURL = f'http://127.0.0.1:{srv.server_port}/lib/'
JS = """async([pr,seed])=>{const t=Date.now();const r=await TSL.generate(pr,{seed,noStore:true,keepStems:true});const ms=Date.now()-t;
 const SR=TSL.SR,kk=TSL.stems.kk,bs=TSL.stems.bs,ks=TSL.stems.kicks.slice().sort((a,b)=>a-b);
 const hop=Math.round(.002*SR),w=Math.round(.025*SR),n=Math.floor(kk.length/hop),cs=new Float64Array(kk.length+1),a1=1-Math.exp(-2*Math.PI*220/SR);{let y1=0,y2=0;for(let i=0;i<kk.length;i++){y1+=a1*(kk[i]-y1);y2+=a1*(y1-y2);cs[i+1]=cs[i]+y2*y2}}
 const env=new Array(n);for(let i=0;i<n;i++){const a=i*hop,b=Math.min(kk.length,a+w);env[i]=+Math.sqrt((cs[b]-cs[a])/(b-a)).toFixed(5)}
 const seg=[];for(const t0 of ks.slice(0,80)){const a=Math.floor(t0*SR);seg.push(Array.from(kk.subarray(a,a+2048),v=>+v.toFixed(4)))}
 const coh=[];{const al=1-Math.exp(-2*Math.PI*150/SR);for(const t0 of ks.slice(0,200)){const a=Math.floor(t0*SR),b=a+Math.floor(.06*SR);let yk=0,yb=0,Ek=0,Eb=0,Es=0;for(let i=a;i<b&&i<kk.length;i++){yk+=al*(kk[i]-yk);yb+=al*(bs[i]-yb);Ek+=yk*yk;Eb+=yb*yb;Es+=(yk+yb)*(yk+yb)}coh.push(Es/(Ek+Eb+1e-12))}}
 const bt=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await bt.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
 return{kf:(TSL.stems.kf||[]),info:{dk:r.info.dk||null,instM:r.info.instM,secs:r.info.secs,kdrop:r.info.kdrop||0,bpm:r.info.bpm,genre:r.info.genre,kit:r.info.kit},ms,SR,env,hop,ks,seg,coh,b64:btoa(s)}}"""
def ff_loud(path):
    t = subprocess.run(['ffmpeg', '-nostats', '-i', path, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return float(re.findall(r'I:\s+(-?[\d.]+) LUFS', t)[-1]), float(re.findall(r'Peak:\s+(-?[\d.]+) dBFS', t)[-1])
def doubles(env, hop, SR):
    e = np.array(env); g = np.percentile(e, 99.5) + 1e-9; pk = [i for i in range(3, len(e) - 3) if e[i] >= e[i - 3:i + 4].max() and e[i] > .2 * g]
    d = 0; pairs = []
    for a, b in zip(pk, pk[1:]):
        if (b - a) * hop / SR < .06:
            v = e[a:b + 1].min()
            if v < .6 * min(e[a], e[b]) and e[b] > .5 * e[a]: d += 1; pairs.append(round(a * hop / SR, 3))
    return d, pairs
def kick_feat(seg, SR):
    cen = []; dec = []
    for s in seg:
        x = np.array(s)
        if len(x) < 2048 or np.abs(x).max() < 1e-3: continue
        X = np.abs(np.fft.rfft(x[:2048] * np.hanning(2048))); f = np.fft.rfftfreq(2048, 1 / SR); cen.append(float((X * f).sum() / (X.sum() + 1e-9)))
    return (float(np.median(cen)) if cen else 0), 0
def decay_ms(env, hop, SR, ks):
    e = np.array(env); out = []
    for t in ks[:60]:
        i = int(t * SR / hop); seg = e[i:i + int(.45 * SR / hop)]
        if len(seg) < 10 or seg.max() < 1e-4: continue
        p = seg.max(); j = int(np.argmax(seg)); below = np.where(seg[j:] < p * .0316)[0]; out.append((below[0] if len(below) else len(seg) - j) * hop / SR * 1000)
    return float(np.median(out)) if out else 0
RES = []
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='{LIBURL}'"); pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERR', e)); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=30000)
    for pr in PROMPTS:
        for sd0 in SEEDS:
            sd = sd0 + SOFF[pr]; r = pg.evaluate(JS, [pr, sd]); nm = f"{pr.replace(' ', '-')}_{sd}"; wp = f'{A.out}/{nm}.wav'; open(wp, 'wb').write(base64.b64decode(r['b64'])); del r['b64']
            x, sr = sf.read(wp); m = x.mean(1) if x.ndim > 1 else x; lufs, tp = ff_loud(wp); clip = int((np.abs(x) >= .999).sum())
            secs = r['info']['secs'] or []; rms = lambda a: 20 * np.log10(np.sqrt((a ** 2).mean()) + 1e-9)
            hk = [rms(m[int(s['t0'] * sr):int(s['t1'] * sr)]) for s in secs if s['name'] == 'hook']; ot = [rms(m[int(s['t0'] * sr):int(s['t1'] * sr)]) for s in secs if s['name'] in ('intro', 'verse', 'break', 'outro')]
            dk = r['info']['dk'] or {}; tot = {k: sum(v.values()) for k, v in dk.items() if isinstance(v, dict)}
            kin = sum(sum(c for s_, c in v.items() if s_ in KIN) for k, v in dk.items() if isinstance(v, dict) and k != 'kick'); allh = sum(tot.get(k, 0) for k in tot if k != 'kick')
            khard = dk.get('kick', {}).get('hard', 0) / max(1, tot.get('kick', 1))
            dbl, dpairs = doubles(r['env'], r['hop'], r['SR']); ks = r['ks']; kts = np.array(sorted(ks)); kfm = {round(a_, 3): b_ for a_, b_ in r.get('kf', [])}
            intr = 0; files = {}
            for tq in dpairs:
                near = kts[(kts > tq - .15) & (kts < tq + .1)]
                if len(near) <= 1 and len(near): intr += 1; fk = kfm.get(round(float(near[0]), 3)); files[fk] = files.get(fk, 0) + 1
            evd = int(sum(1 for a_, b_ in zip(ks, ks[1:]) if b_ - a_ < .06))
            cen, _ = kick_feat(r['seg'], r['SR']); dec = decay_ms(r['env'], r['hop'], r['SR'], ks); coh = np.array(r['coh']) if r['coh'] else np.array([1.])
            im = r['info']['instM']; fams = [str(im.get(k, '')).split('~')[0] for k in ('lead', 'hook', 'hook2', 'brk', 'counter', 'arp')]; fams = [f[1:] if f.startswith('g') else f for f in fams]
            lead_hard = np.mean([f in HARD for f in fams[:4]]); lead_soft = np.mean([bool(SOFT.match('g' + f)) or not str(im.get(k)).startswith('g') for f, k in zip(fams[:4], ('lead', 'hook', 'hook2', 'brk'))])
            row = dict(name=nm, prompt=pr, seed=sd, ms=r['ms'], lufs=lufs, tp=tp, clip=clip, hook_gt=bool(hk and ot and np.mean(hk) > np.mean(ot)), kin=kin / max(1, allh), khard=khard, nkick=len(ks), kdbl_audio=dbl, kdbl_ev=evd, kdbl_pairs=dpairs,
                       kcen=cen, kdec=dec, kdbl_intr=intr, kdbl_files=files, coh_med=float(np.median(coh)), coh_lo=float((coh < .6).mean()), coh_hi=float((coh > 1.6).mean()), nly=dk.get('ly', 0), lead_hard=float(lead_hard), lead_soft=float(lead_soft), fams=fams, kdrop=r['info'].get('kdrop', 0), bpm=r['info']['bpm'], kit=r['info']['kit'])
            RES.append(row); print(f"{nm:24s} kin {row['kin']:.2f} khard {khard:.2f} dbl_a {dbl:2d} dbl_e {evd:2d} cen {cen:5.0f} dec {dec:4.0f} coh {row['coh_med']:.2f}/{row['coh_lo']:.2f} lead_hard {lead_hard:.2f} LUFS {lufs:.1f} TP {tp:.1f} {r['ms']/1000:.1f}s", flush=True)
            if A.mp3 and sd0 == SEEDS[0]:
                os.makedirs(A.mp3, exist_ok=True); subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wp, '-t', '30', '-ss', str(max(0, (secs[1]['t0'] if len(secs) > 1 else 0))), '-b:a', '160k', f"{A.mp3}/{pr.replace(' ', '-')}.mp3"])
            os.remove(wp)
    b.close()
shutil.rmtree(root, ignore_errors=True)
def agg(rows):
    f = lambda k: float(np.mean([r[k] for r in rows])); return dict(n=len(rows), kin=f('kin'), khard=f('khard'), kdbl_audio=f('kdbl_audio'), kdbl_audio_tracks=float(np.mean([r['kdbl_audio'] > 0 for r in rows])), kdbl_ev=f('kdbl_ev'), kcen=f('kcen'), kdec=f('kdec'), coh_med=f('coh_med'), coh_lo=f('coh_lo'), nly=f('nly'),
                                                      lead_hard=f('lead_hard'), lead_soft=f('lead_soft'), lufs_min=min(r['lufs'] for r in rows), lufs_max=max(r['lufs'] for r in rows), tp_max=max(r['tp'] for r in rows), clips=sum(r['clip'] for r in rows), hook_gt=f('hook_gt'), ms=f('ms') / 1000)
S = agg(RES); print('\nИТОГО', json.dumps({k: round(v, 3) for k, v in S.items()}, ensure_ascii=False))
for pr in PROMPTS: print(' ', pr, json.dumps({k: round(v, 2) for k, v in agg([r for r in RES if r['prompt'] == pr]).items() if k in ('kin', 'khard', 'kdbl_audio', 'kdbl_ev', 'kcen', 'kdec', 'lead_hard', 'nly', 'ms')}))
ok = True
def chk(c, msg):
    global ok; print(('OK   ' if c else 'FAIL ') + msg); ok &= bool(c)
chk(S['lufs_min'] >= -12.0 and S['lufs_max'] <= -8.9, f"LUFS {S['lufs_min']:.1f}…{S['lufs_max']:.1f} (норма мастера «Мягко» −11,5…−9)"); chk(S['tp_max'] <= -1.0, f"TP ≤ −1 ({S['tp_max']:.2f})"); chk(S['clips'] == 0, f"клипов {S['clips']}"); chk(S['hook_gt'] >= .99, f"хук > остального {S['hook_gt']:.2f}")
chk(S['kin'] >= .9, f"ударные из hard-родни {S['kin']:.2f}"); chk(S['khard'] >= .99, f"кик только hard {S['khard']:.2f}"); chk(S['kdbl_ev'] == 0, f"событий кика ближе 60 мс: {S['kdbl_ev']:.2f}/трек"); chk(S['kdbl_audio_tracks'] <= .1, f"треков с double-kick по аудио {S['kdbl_audio_tracks']:.2f}"); chk(S['lead_hard'] >= .8, f"лид jlead/saw {S['lead_hard']:.2f}")
if A.cmp:
    B = json.load(open(A.cmp))['agg']; print('\nДО → ПОСЛЕ'); [print(f'  {k:18s} {B[k]:8.3f} → {S[k]:8.3f}') for k in S if k in B and isinstance(S[k], float)]
if A.json: json.dump({'agg': S, 'rows': RES}, open(A.json, 'w'), ensure_ascii=False, indent=1)
sys.exit(0 if ok else 1)
