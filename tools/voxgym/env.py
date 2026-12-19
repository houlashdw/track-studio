"""vox gym: среда. Один эпизод = headless Chrome (Playwright) гоняет настоящий app/index.html:
TSL.generate(подсказка, {seed, txt, wb|формантный голос, keepStems, noStore, vgp:θ}) и возвращает стемы (голос, музыка, микс) в окне ~28 с + события.
Сеть закрыта: lib отдаётся локальным сервером. Без внешних голосов/аудио.
Класс Env — один Chrome (один воркер); можно держать открытым и гонять сотни эпизодов."""
import os, sys, json, base64, threading, http.server, functools, time
import numpy as np
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.environ.get('TS_APP', os.path.join(HERE, '..', '..', 'app'))
SR = 44100
# профили: подсказка (без слов голоса — их добавляет среда) и разные жанры
PROFILES = {'phonk': 'dark phonk', 'trap': 'trap', 'lofi': 'lofi chill', 'rage': 'rage trap', 'drill': 'drill', 'hyper': 'hyperpop'}

# θ: имя -> (мин, макс, по умолчанию, кластер). Значения по умолчанию = то, что делает движок без vgp (проверено побитово).
THETA = {
 'fst':   (.4, 2.0, 1.0, 'flow'),     # вес «ударный слог не на кик/сильную долю»
 'fgap':  (.1, .9, .3, 'flow'),       # жёсткость целевого интервала между слогами
 'fge':   (.3, .9, .6, 'flow'),       # доля «ровного заполнения строки» в целевом интервале
 'rvlo':  (.45, 1.0, .6, 'stretch'),  # нижний предел сжатия гласной
 'rvhi':  (1.5, 3.5, 2.8, 'stretch'), # верхний предел растяжки
 'flatd': (-.3, .15, 0., 'pitch'),    # добавка к «выпрямлению» высоты слова к нотам (чем больше — тем ровнее)
 'limk':  (.6, 1.6, 1., 'pitch'),     # предел сдвига высоты
 'vdk':   (0., 3., 1., 'pitch'),      # вибрато
 'reg':   (52., 68., 60., 'pitch'),   # регистр (центр, MIDI)
 'fsk':   (.9, 1.12, 1., 'tone'),     # сдвиг формант (формантный синтез)
 'cons':  (.6, 2.2, 1., 'tone'),      # сила согласных (живой голос)
 'hp':    (110., 260., 150., 'bus'),
 'mud':   (-6., 0., -2.5, 'bus'),
 'pk3':   (2., 10., 7., 'bus'),
 'hs':    (-1., 7., 3., 'bus'),
 'dess':  (.3, .9, .55, 'bus'),
 'lpf':   (6500., 12000., 8500., 'bus'),
 'cr':    (1.2, 3.5, 2.2, 'bus'),
 'dwet':  (0., 2.5, 1., 'bus'),
 'rsk':   (.3, 3., 1., 'fx'),         # ревер-посылка
 'dsk':   (0., 4., 1., 'fx'),         # дилей-посылка
 'lv':    (-3., 3., 0., 'mix'),       # уровень голоса, дБ
 'dipk':  (.4, 1.6, 1., 'mix'),       # провал музыки под голосом
 'tgt':   (1., 6., 3., 'mix'),        # цель голос/музыка в 1–4 кГц на хуке
 'vg':    (.6, 1.1, .82, 'mix'),      # уровень куплета относительно хука
}
KEYS = list(THETA)
DEFAULT = {k: THETA[k][2] for k in KEYS}
def theta_from_unit(u):
    """вектор [0..1]^n (CMA-ES) -> словарь θ; 0.5 не равно умолчанию (нормализация по умолчанию: unit_of_default)"""
    out = {}
    for k, x in zip(KEYS, u):
        lo, hi, d, _ = THETA[k]; x = min(1., max(0., float(x)))
        out[k] = lo + (d - lo) * (x / .5) if x <= .5 else d + (hi - d) * ((x - .5) / .5)   # 0.5 -> умолчание, кусочно-линейно
    return out
def unit_of_default(): return [.5] * len(KEYS)

class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a, **k): pass
B64 = "(a)=>{const u=new Uint8Array(a.buffer,a.byteOffset,a.byteLength);let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)}"
JS = """async([pr,seed,txt,wb,vgp,vstyle,win])=>{const b64=%s;const o={seed,noStore:true,keepStems:true,txt,wb,vgp};if(vstyle)o.vstyle=vstyle;
 const t0=performance.now();const r=await TSL.generate(pr,o);const st=TSL.stems||{},vv=TSL.lastVox||{},ev=TSL.lastEvents||{};const SR=r.sr||st.SR||44100;
 const notes=(vv.notes||[]).filter(n=>n.txt);let a=notes.length?notes[0].t:0;const hk=notes.filter(n=>n.hook);if(hk.length){const h0=hk[0].t;if(h0+9>a+win)a=h0+9-win;}
 a=Math.max(0,a-.6);const i0=Math.floor(a*SR),i1=Math.min(r.L.length,i0+Math.floor(win*SR));
 const cut=(x)=>x?b64(x.slice(i0,i1)):null;
 return{info:r.info,t0:a,sr:SR,L:cut(r.L),R:cut(r.R),vx:cut(st.vx),mx:cut(st.mx),notes:notes.map(n=>({t:n.t,d:n.d,m:n.m,w:n.w,wi:n.wi,ph:n.ph,hook:n.hook,st:n.st,syl:n.syl})),secs:ev.secs||null,
  drums:(ev.kick||[]).length?{kick:ev.kick,snare:ev.snare}:null,ms:performance.now()-t0}}""" % B64
def f32(b): return np.frombuffer(base64.b64decode(b), dtype=np.float32).copy()

_PW = None
def _pw():
    global _PW
    if _PW is None: _PW = sync_playwright().start()
    return _PW

class Env:
    def __init__(self, app=APP, chrome=None):
        self.app = os.path.abspath(app)
        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Q, directory=self.app))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        port = self.srv.server_port; self.pw = _pw()
        self.b = self.pw.chromium.launch(executable_path=chrome or os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
        self.port = port; self.errs = []; self.n = 0; self._open()
    def _open(self):
        try: self.ctx.close()
        except Exception: pass
        self.ctx = self.b.new_context(); self.ctx.add_init_script(f"window.TS_LIB_BASE='http://127.0.0.1:{self.port}/lib/'")
        self.pg = self.ctx.new_page(); self.pg.on('pageerror', lambda e: self.errs.append(str(e)[:200]))
        self.pg.goto(f'http://127.0.0.1:{self.port}/index.html'); self.pg.wait_for_function('!!window.TSL', timeout=60000)
    def episode(self, profile, seed, text, lang, theta=None, vstyle=None, win=28.0):
        """-> dict: mix (2,n) float32, vx, mx (моно), sr, t0 (начало окна в треке), notes, info, wall (с)"""
        pr = PROFILES.get(profile, profile) + ' vocaloid'
        t = time.time()
        if self.n and self.n % 6 == 0: self._open()   # страницу пересоздаём: иначе кэши движка растут и Chrome падает по памяти
        for tr in range(3):
            try: r = self.pg.evaluate(JS, [pr, int(seed), text, lang == 'ru', theta or None, vstyle, win]); break
            except Exception as e:
                if tr == 2: raise
                time.sleep(2); self._open()
        L, R = f32(r['L']), f32(r['R'])
        out = {'mix': np.stack([L, R]), 'vx': f32(r['vx']) if r['vx'] else None, 'mx': f32(r['mx']) if r['mx'] else None, 'sr': r['sr'], 't0': r['t0'],
               'notes': r['notes'], 'info': r['info'], 'secs': r['secs'], 'wall': time.time() - t, 'js_ms': r['ms'], 'lang': lang, 'profile': profile, 'seed': seed}
        self.n += 1; return out
    def close(self):
        try: self.b.close(); self.srv.shutdown()
        except Exception: pass
