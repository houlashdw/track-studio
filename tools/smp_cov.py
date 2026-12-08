#!/usr/bin/env python3
"""Покрытие банка сэмплов планировщиком локального режима (без аудио): N треков = подсказки × сиды, plan → compose → assign.
Считает: файлов на трек, долю файлов smp/ и зон app/lib, выбранных хоть раз (цель ≥95 %), разброс частот (файлов с частотой >3× ожидаемой), время plan+compose+assign.
python3 tools/smp_cov.py [N=300]"""
import sys, os, json, collections, threading, http.server, functools, time
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app'); N = int(sys.argv[1]) if len(sys.argv) > 1 else 300
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
PR = ['', 'trap', 'drill', 'phonk', 'plugg', 'rage', 'lofi', 'jumpstyle', 'hardstyle', 'breakbeat', 'dnb', 'dark piano']
JS = """async([prs,n])=>{await TSL.libInit();await TSL.smpInit();const o=[];const zones=(ty,m,acc)=>{const p=TSL.PRE[ty];if(!p)return;if(p.eng==='lib'&&TSL.LIB.idx&&TSL.LIB.idx.inst[p.lib]){const pz=TSL.pickZone(TSL.LIB.idx.inst[p.lib].zones,m);if(pz)acc.add(pz.z.f)}if(p.mix)zones(p.mix.n,m,acc)};
const t0=performance.now();for(let i=0;i<n;i++){const pr=prs[i%prs.length],seed=i*7+3,S=TSL.plan(TSL.parsePrompt(pr),seed),E=TSL.compose(S);const used=TSL.assign(E,S);const z=new Set();for(const e of E.inst)zones(e.ty,e.m,z);if(S.bassL)for(const e of E.bl)zones(S.bassL,e.m,z);o.push({pr,f:used,z:[...z],g:S.genre,np:S.packs.length,w:S.wild})}return{o,ms:performance.now()-t0}}"""
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox']); ctx = b.new_context(); ctx.add_init_script(f"window.TS_LIB_BASE='http://127.0.0.1:{srv.server_port}/lib/'")
    pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(f'http://127.0.0.1:{srv.server_port}/index.html'); pg.wait_for_function('window.TSL')
    r = pg.evaluate(JS, [PR, N]); b.close()
o = r['o']; ix = json.load(open(os.path.join(ROOT, 'smp', 'index.json'))); allf = {it['f']: c for c, v in ix.items() if c != '_credits' for it in v}
cnt = collections.Counter(f for t in o for f in t['f'])
print(f'треков {len(o)}; plan+compose+assign {r["ms"]/len(o):.0f} мс/трек; файлов на трек: среднее {sum(len(t["f"]) for t in o)/len(o):.1f}, мин {min(len(t["f"]) for t in o)}, макс {max(len(t["f"]) for t in o)}; паков на трек {sum(t["np"] for t in o)/len(o):.1f}')
print(f'покрытие smp/: {len(cnt)} из {len(allf)} = {100*len(cnt)/len(allf):.1f}%')
byc = collections.defaultdict(list)
for f, c in allf.items(): byc[c].append(f)
tot_over = 0
for c, fs in byc.items():
    t = sum(cnt[f] for f in fs); exp = t / len(fs); over = [f for f in fs if cnt[f] > 3 * exp]; tot_over += len(over)
    print(f'  {c:6s} файлов {len(fs):3d} выбрано {sum(1 for f in fs if cnt[f]):3d} ({100*sum(1 for f in fs if cnt[f])/len(fs):.0f}%) макс/ожид {max(cnt[f] for f in fs)/max(exp,1e-9):.1f} файлов >3× ожид.: {len(over)}')
print('всего файлов с частотой >3× ожидаемой:', tot_over)
lib = json.load(open(os.path.join(ROOT, 'lib', 'index.json')))['inst']; zall = {z['f']: k for k, v in lib.items() for z in v['zones']}; zc = collections.Counter(f for t in o for f in t['z'])
print(f'зон lib: {len(zc)} из {len(zall)} = {100*len(zc)/len(zall):.0f}%; инструментов lib выбрано: {len({zall[f] for f in zc if f in zall})} из {len(lib)}; не выбраны: {sorted(f for f in zall if f not in zc)[:40]}')
print('wild-доля среднее:', round(sum(t['w'] for t in o) / len(o), 2))
