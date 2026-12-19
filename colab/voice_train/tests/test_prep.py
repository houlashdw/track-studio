"""Локальный тест данных без GPU/сети: синтетические «LibriTTS-R» и «Common Voice» -> пак -> декодирование. python3 test_prep.py [/tmp/vt_t]"""
import os, sys, json, subprocess, tarfile, shutil, random
import numpy as np
base = sys.argv[1] if len(sys.argv) > 1 else '/tmp/vt_t'
shutil.rmtree(base, ignore_errors=True)
os.environ['TSV_ROOT'] = base + '/drive'; os.environ['TSV_LOCAL'] = base + '/local'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from tsvoice import common as C, textproc as T, prep as PR, acoustics as A
import soundfile as sf
C.ensure_dirs()
cfg = C.load_cfg({})
cfg.update({'ru_speakers': 2, 'ru_min_per_spk': 3.0, 'ru_pool_speakers': 3, 'en_min_per_spk': 2.0, 'en_max_speakers': 3, 'min_spk_sec': 20})
rnd = random.Random(1)

def speech(dur, f0, seed):
    r = np.random.RandomState(seed); n = int(dur * 24000); t = np.arange(n) / 24000
    env = np.clip(np.sin(2 * np.pi * 4 * t + r.rand()) , 0, 1) ** 0.5
    x = sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, 12)) * env * 0.25
    pad = int(0.5 * 24000); x = np.concatenate([np.zeros(pad), x, np.zeros(pad)])
    return (x + r.randn(len(x)) * 3e-4).astype(np.float32)

# --- en
cmu = PR.ensure_cmudict(); d = T.load_cmudict(cmu)
words = [w for w in d if w.isalpha() and 3 <= len(w) <= 7][:3000]
en = base + '/mk/en/LibriTTS_R/train-clean-100'
for s, f0 in (('1001', 120), ('1002', 210), ('1003', 160)):
    for k in range(30):
        dur = rnd.uniform(3, 5); nch = int(dur * 12); txt = []
        while len(' '.join(txt)) < nch: txt.append(rnd.choice(words))
        dd = f'{en}/{s}/9{s}'; os.makedirs(dd, exist_ok=True)
        sf.write(f'{dd}/{s}_9{s}_{k:06d}_000000.wav', speech(dur, f0, k), 24000)
        open(f'{dd}/{s}_9{s}_{k:06d}_000000.normalized.txt', 'w').write(' '.join(txt).capitalize() + '.')
    os.makedirs(base + '/mk/en', exist_ok=True)
subprocess.run(['tar', '-czf', base + '/en.tar.gz', '-C', base + '/mk/en', 'LibriTTS_R'], check=True)
os.makedirs(base + '/mk/doc', exist_ok=True)
open(base + '/mk/doc/speakers.tsv', 'w').write('READER\tGENDER\tSUBSET\tNAME\n1001\tM\ttrain-clean-100\tx\n1002\tF\ttrain-clean-100\ty\n')
subprocess.run(['tar', '-czf', base + '/doc.tar.gz', '-C', base + '/mk/doc', 'speakers.tsv'], check=True)
# --- ru (CV-подобный архив)
syl = ['ма', 'ла', 'ро', 'ки', 'ту', 'не', 'во', 'да', 'сы', 'бе', 'го', 'ря', 'шу', 'ча']
cv = base + '/mk/cv/cv-corpus-24.0/ru'; os.makedirs(cv + '/clips', exist_ok=True)
rows = ['client_id\tpath\tsentence_id\tsentence\tup_votes\tdown_votes\tgender']
for ci, f0 in enumerate((110, 200, 230)):
    for k in range(95):
        dur = rnd.uniform(3, 4.5); nch = int(dur * 12); t = ''
        while len(t) < nch: t += ''.join(rnd.choice(syl) for _ in range(rnd.randint(2, 4))) + ' '
        t = t.strip().capitalize() + '.'
        fn = f'common_voice_ru_{ci}{k:05d}'
        sf.write(base + '/mk/tmp.wav', speech(dur, f0, k + 100 * ci), 24000)
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', base + '/mk/tmp.wav', '-ar', '48000', '-b:a', '64k', f'{cv}/clips/{fn}.mp3'], check=True)
        rows.append(f'client{ci}\t{fn}.mp3\ts{k}\t{t}\t2\t0\t' + ('male_masculine' if ci == 0 else 'female_feminine'))
open(cv + '/validated.tsv', 'w', encoding='utf-8').write('\n'.join(rows) + '\n')
subprocess.run(['tar', '-czf', base + '/cv.tar.gz', '-C', base + '/mk/cv', 'cv-corpus-24.0'], check=True)

# --- тексты
assert T.norm_ru('Привет, «мир»! 5') is None and T.norm_ru('Привет, «мир»!') == 'привет, мир!'
assert T.encode('Hello world', 'en')[0] == T.SYM2ID['<en>'] and T.encode('Zzxqv blorp', 'en') is None
assert len(T.encode('zzxqv', 'en', allow_oov=True)) > 3
assert max(T.intersperse(T.encode('Привет.', 'ru'))) < T.N_VOCAB
print('textproc OK, n_vocab', T.N_VOCAB)

st = PR.build_pack(cfg, base + '/en.tar.gz', base + '/cv.tar.gz')
print('stats', st)
assert st['ru']['speakers'] == 2 and st['en']['speakers'] == 3, st
assert PR.have_pack()
m = PR.decode_pack(cfg)
idx = np.load(m['index']); aud = np.memmap(m['audio'], dtype='<i2', mode='r')
assert len(idx) == len(m['man']) and idx[:, 1].min() > 24000 and idx[-1].sum() == len(aud)
sp = m['speakers']; print([(s['name'], s['gender'], round(s['f0']), s['minutes']) for s in sp])
assert all(s['f0'] > 60 for s in sp)
assert all('client' not in json.dumps(s) for s in sp)
# повторный запуск не пересобирает
m2 = PR.decode_pack(cfg); assert m2['audio'] == m['audio']
print('PREP TEST OK', 'utts', len(m['man']), 'ogg MB', round(os.path.getsize(C.P('data', PR.PACK_TAR)) / 1e6, 1))
