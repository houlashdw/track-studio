"""Проверка «живого голоса» (банк слов app/lib/vw) в headless Chrome: python3 tools/test_live.py OUT [--seed 12] [--prompt "phonk dark 808"]
Пишет mix.wav/mp3, vox.wav (стем), info.json; печатает info.vox.live и время сборки."""
import sys, os, json, base64, threading, http.server, functools, argparse, subprocess
from playwright.sync_api import sync_playwright
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
TXT = """[verse]
Ночь на проводах, город не спит
Неон по лужам тихо бежит
Я иду сквозь дым и холодный свет
Мне до рассвета дела нет
[hook]
Гори, гори, моя звезда
Не отпускай меня никогда"""


def main():
    a = argparse.ArgumentParser(); a.add_argument('out'); a.add_argument('--seed', type=int, default=12); a.add_argument('--prompt', default='phonk dark 808 distort'); a.add_argument('--txt'); a.add_argument('--style', default='auto')
    A = a.parse_args(); os.makedirs(A.out, exist_ok=True); txt = open(A.txt).read() if A.txt else TXT
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a, **k): pass
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=ROOT)); threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = 'http://127.0.0.1:%d/index.html' % srv.server_port; lib = 'http://127.0.0.1:%d/lib/' % srv.server_port
    JS = """async([pr,seed,txt,st])=>{const t0=performance.now();const r=await TSL.generate(pr+' vocaloid',{seed,noStore:true,txt,wb:true,keepStems:true,vstyle:st});const ms=performance.now()-t0;
      const enc=(L,R)=>{const b=TSL.wavBlob(L,R);return b.arrayBuffer().then(x=>{const u=new Uint8Array(x);let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)})};
      const vx=TSL.stems&&TSL.stems.vx;return{mix:await enc(r.L,r.R),vox:vx?await enc(vx.L||vx,vx.R||vx):null,ms,vox_info:r.info.vox,line:r.info.line}}"""
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
        ctx = b.new_context(); ctx.add_init_script("window.TS_LIB_BASE='%s'" % lib)
        ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith('http://127.0.0.1') or r.request.url.startswith('data:') or r.request.url.startswith('blob:') else r.abort())
        pg = ctx.new_page(); pg.on('pageerror', lambda e: print('PAGE ERROR', str(e)[:300])); pg.on('console', lambda m: print('console', m.text[:200]) if m.type == 'error' else None)
        pg.goto(url); pg.wait_for_function('!!window.TSL', timeout=60000)
        r = pg.evaluate(JS, [A.prompt, A.seed, txt, A.style]); b.close()
    open(A.out + '/mix.wav', 'wb').write(base64.b64decode(r['mix']))
    if r['vox']: open(A.out + '/vox.wav', 'wb').write(base64.b64decode(r['vox']))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', A.out + '/mix.wav', '-b:a', '192k', A.out + '/mix.mp3'])
    vi = r['vox_info'] or {}; json.dump(dict(ms=r['ms'], vox=vi, line=r['line']), open(A.out + '/info.json', 'w'), ensure_ascii=False, indent=1)
    print('сборка %.1f с' % (r['ms'] / 1000), 'live', json.dumps(vi.get('live'), ensure_ascii=False), 'стиль', vi.get('styleName'))


if __name__ == '__main__': main()
