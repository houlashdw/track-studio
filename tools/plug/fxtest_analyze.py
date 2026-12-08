"""сравнение выходов fxtest с входом: уровень, верх 3–10 кГц, центроид, крест-фактор, пик, NaN, отличие от входа. python3 fxtest_analyze.py <папка>"""
import sys, glob, os, numpy as np, soundfile as sf
d = sys.argv[1]
def feats(x, sr):
    m = x.mean(1) if x.ndim > 1 else x; S = np.abs(np.fft.rfft(m * np.hanning(len(m)))) ** 2; f = np.fft.rfftfreq(len(m), 1 / sr); tot = S.sum() + 1e-12
    rms = np.sqrt((x ** 2).mean() + 1e-20); return dict(rms=20 * np.log10(rms + 1e-12), pk=20 * np.log10(np.abs(x).max() + 1e-12), crest=20 * np.log10(np.abs(x).max() / (rms + 1e-12) + 1e-12),
        hf=10 * np.log10(S[(f > 3000) & (f < 10000)].sum() / tot + 1e-12), cen=float((S * f).sum() / tot), nan=bool(np.isnan(x).any()))
x0, sr = sf.read(d + '/in.wav', always_2d=True); x0 = x0[:sr * 5]; F0 = feats(x0, sr)
print('%-14s %7s %7s %7s %8s %8s %6s' % ('', 'rms', 'peak', 'crest', 'HF3-10k', 'centroid', 'diff'))
print('%-14s %7.1f %7.1f %7.1f %8.1f %8.0f' % ('in', F0['rms'], F0['pk'], F0['crest'], F0['hf'], F0['cen']))
for fn in sorted(glob.glob(d + '/out_*.wav')):
    y, _ = sf.read(fn, always_2d=True); n = min(len(y), len(x0)); y = y[:n]; F = feats(y, sr); df = 20 * np.log10(np.sqrt(((y - x0[:n]) ** 2).mean()) + 1e-12)
    print('%-14s %7.1f %7.1f %7.1f %8.1f %8.0f %6.1f%s' % (os.path.basename(fn)[4:-4], F['rms'], F['pk'], F['crest'], F['hf'], F['cen'], df, '  NaN!' if F['nan'] else ('  (= вход, плагин не сработал)' if df < -60 else '')))
