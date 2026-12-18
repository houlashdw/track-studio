#!/usr/bin/env python3
"""Бит из локального движка (app/index.html) для серверного конвейера: headless Chrome -> WAV + info.json (bpm, тоника, лад, секции в тактах, события).
python3 tools/local_beat.py <out_dir> "<подсказка>" <seed> [--shift N] [--name beat]   (Chrome: CHROME или /usr/bin/google-chrome; нужны playwright, numpy, soundfile)
Сеть для Chrome закрыта (кроме localhost), чтобы результат не зависел от внешнего lib/sem.json на раннере: lib берётся с локального сервера из app/lib."""
import sys, os, json, base64, threading, http.server, functools
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')


def render(out, prompt, seed, shift=0, name='beat', den=None):
    os.makedirs(out, exist_ok=True)
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k): pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % srv.server_port; lib = 'http://127.0.0.1:%d/lib/' % srv.server_port
    JS = """async([pr,seed,sh,den])=>{const o={seed,noStore:true,rootShift:sh};if(den)o.den=den;const r=await TSL.generate(pr,o);const b=TSL.wavBlob(r.L,r.R),u=new Uint8Array(await b.arrayBuffer());let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));
      const I=r.info,E=TSL.lastEvents;return{b64:btoa(s),root:I.root!=null?I.root:null,info:{line:I.line,profile:I.profile,pid:I.pid,mode:I.mode,modeRu:I.modeRu,root:I.root,bpm:I.bpm,ms:I.ms,dist:I.dist,fx:I.fx,duck:I.duck,tex:I.tex,vec:I.genome&&I.genome.v,accent:I.accent},ev:E}}"""
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
        ctx = b.new_context(); ctx.add_init_script("window.TS_LIB_BASE='%s'" % lib)
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') or r.request.url.startswith('data:') or r.request.url.startswith('blob:') else r.abort())
        pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:200])); pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=60000)
        r = pg.evaluate(JS, [prompt, seed, shift, den]); b.close()
    wav = '%s/%s.wav' % (out, name); open(wav, 'wb').write(base64.b64decode(r['b64']))
    ev = r['ev']; bar = 240 / ev['bpm']; secs = [(s['name'], int(round((s['t1'] - s['t0']) / bar))) for s in ev['sections']]
    info = dict(r['info'], seed=seed, shift=shift, prompt=prompt, bpm=ev['bpm'], dur=ev['dur'], sections=ev['sections'], secs=secs, profile_id=ev['palette']['profile'])
    json.dump(info, open('%s/%s_info.json' % (out, name), 'w'), ensure_ascii=False, indent=1)
    json.dump({k: ev[k] for k in ('kick', 'snare', 'hat', 'perc', 'lead', 'b808', 'arp', 'stab', 'fx', 'sections', 'bpm') if k in ev}, open('%s/%s_events.json' % (out, name), 'w'))
    return wav, info


if __name__ == '__main__':
    a = sys.argv; sh = int(a[a.index('--shift') + 1]) if '--shift' in a else 0; nm = a[a.index('--name') + 1] if '--name' in a else 'beat'
    dn = json.loads(a[a.index('--den') + 1]) if '--den' in a else None
    w, i = render(a[1], a[2], int(a[3]), sh, nm, dn); print(w, json.dumps({k: i[k] for k in ('bpm', 'dur', 'secs', 'root', 'mode', 'profile', 'line')}, ensure_ascii=False))
