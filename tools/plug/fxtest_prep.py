"""подготовка проверки каталога FX: тестовый сигнал in.wav и список элементов items.lua. python3 fxtest_prep.py <папка>"""
import sys, numpy as np, soundfile as sf
d = sys.argv[1]; sr = 44100; n = sr * 6; t = np.arange(n) / sr; rng = np.random.default_rng(1)
x = np.zeros(n)
for k in range(24):   # хэт-шум, кик 55 Гц, пила-аккорд
    a = int(k * .25 * sr); env = np.exp(-np.arange(min(n - a, sr // 5)) / (sr * .02)); x[a:a + len(env)] += .25 * rng.standard_normal(len(env)) * env * (1 if k % 2 else .6)
for k in range(12):
    a = int(k * .5 * sr); m = min(n - a, sr // 3); env = np.exp(-np.arange(m) / (sr * .09)); x[a:a + m] += .7 * np.sin(2 * np.pi * (55 + 90 * np.exp(-np.arange(m) / (sr * .02))) * np.arange(m) / sr) * env
for f in (220, 277, 330): x += .12 * (2 * ((t * f) % 1) - 1)
x = x / np.abs(x).max() * .7; sf.write(d + '/in.wav', np.stack([x, x * .98], 1), sr, subtype='PCM_16')
I = []
def it(i, fx, set=None, setn=None): I.append((i, fx, set or [], setn or []))
for k, nm in enumerate(['soft', 'hard', 'tube', 'fold', 'fuzz']): it('dist_%s' % nm, 'JS: ts/ts_bright_dist', [(0, k), (1, 16), (2, 160), (3, 3), (4, 5), (5, 4), (6, 80), (7, 0), (8, 2)])
it('dist_nameB', 'JS:ts/ts_bright_dist', [(0, 1), (1, 16), (2, 160), (3, 3), (4, 5), (5, 4), (6, 80)]); it('dist_nameC', 'JS: TS Bright Distortion', [(0, 1), (1, 16), (2, 160), (3, 3), (4, 5), (5, 4), (6, 80)])
it('dist_clean', 'JS: ts/ts_bright_dist', [(0, 0), (1, 0), (2, 160), (3, 0), (4, 0), (5, 0), (6, 100)])
it('crush_8b_r4', 'JS: ts/ts_crush', [(0, 8), (1, 4), (2, 100), (3, 0), (4, 50), (5, 0), (6, 0), (7, 16000), (8, 0)])
it('crush_5b_r8', 'JS: ts/ts_crush', [(0, 5), (1, 8), (2, 100), (3, 0), (4, 50), (5, 0), (6, 0), (7, 16000), (8, 0)])
it('crush_glitch', 'JS: ts/ts_crush', [(0, 9), (1, 2), (2, 100), (3, 2), (4, 60), (5, 20), (6, 0), (7, 12000), (8, 0)])
it('crush_off', 'JS: ts/ts_crush', [(0, 16), (1, 1), (2, 0)])
it('sweep_lp', 'JS: ts/ts_sweep', [(0, 0), (1, 250), (2, 7000), (3, 4), (4, 1.2), (5, 100), (6, 0)])
it('sweep_bp', 'JS: ts/ts_sweep', [(0, 2), (1, 300), (2, 6000), (3, 8), (4, 2), (5, 100), (6, 1)])
it('trans', 'JS: ts/ts_trans', [(0, 6), (1, -4)])
it('js_sat', 'JS: loser/Saturation', [(0, 40)]); it('js_width', 'JS: sstillwell/stereowidth', [(0, 5)]); it('js_exc', 'JS: sstillwell/exciter', [(0, 20), (1, 30), (2, 5000)]); it('js_ring', 'JS: Liteon/ringmodulator', [(2, 40), (5, 15)])
it('js_chorus', 'JS: guitar/chorus', [(0, 15), (1, 2), (2, .5), (4, -8), (5, -6)]); it('js_flanger', 'JS: guitar/flanger', [(0, 4), (1, -12), (2, -6), (3, -6), (4, .4)]); it('js_phaser', 'JS: guitar/phaser', [(0, .5), (4, -3)])
it('lsp_chorus', 'CLAP: Chorus Stereo (LSP CLAP)||Chorus Stereo (LSP CLAP)', None, [('dry/wet balance', .5)]); it('lsp_flanger', 'CLAP: Flanger Stereo (LSP CLAP)', None, [('dry/wet balance', .5)]); it('lsp_phaser', 'CLAP: Phaser Stereo (LSP CLAP)', None, [('dry/wet balance', .5)])
it('df_hall', 'VST3: Dragonfly Hall Reverb', None, [('dry level', 0), ('early level', .1), ('late level', .22), ('decay', .3)]); it('df_room', 'VST3: Dragonfly Room Reverb', None, [('dry level', 0), ('early level', .12), ('late level', .24)]); it('df_plate', 'VST3: Dragonfly Plate Reverb', None, [('dry level', 0), ('wet level', .3)]); it('aw_galactic', 'VST3: Airwindows Consolidated', None, [('replace', .45), ('brightness', .55), ('detune', .3), ('bigness', .6), ('dry/wet', 1)])
lua = 'return {\n' + '\n'.join('  {id=%r, fx=%r, set={%s}, setn={%s}},' % (i, f, ','.join('{%d,%s}' % kv for kv in s), ','.join('{%r,%s}' % kv for kv in sn)) for i, f, s, sn in I) + '\n}\n'
open(d + '/items.lua', 'w').write(lua); print('элементов', len(I))
