"""Текст -> id символов для Matcha-TTS (ru: буквы, en: фонемы CMUdict). Только чистый Python.

Лицензии: CMUdict — BSD-2 (CMU, текст LICENSE кладётся в экспорт). Пакет cmudict с PyPI — GPL-3 (обёртка), НЕ используем,
берём сам словарь с github.com/cmusphinx/cmudict. Правила ru — наши.
Блок 0 = пауза/пад/бланк Matcha (add_blank), реальные символы начинаются с 1.
"""
import json, re, os

RU_LETTERS = list('абвгдеёжзийклмнопрстуфхцчшщъыьэюя')
PUNCT = [',', '.', '?', '!', '-']
ARPA_CONS = ['B', 'CH', 'D', 'DH', 'F', 'G', 'HH', 'JH', 'K', 'L', 'M', 'N', 'NG', 'P', 'R', 'S', 'SH', 'T', 'TH', 'V', 'W', 'Y', 'Z', 'ZH']
ARPA_VOW = ['AA', 'AE', 'AH', 'AO', 'AW', 'AY', 'EH', 'ER', 'EY', 'IH', 'IY', 'OW', 'OY', 'UH', 'UW']
ARPA = ARPA_CONS + [v + s for v in ARPA_VOW for s in '012']
SYMBOLS = ['_'] + ['<ru>', '<en>', '<sp>'] + ['r:' + c for c in RU_LETTERS] + ['p:' + p for p in PUNCT] + ['e:' + a for a in ARPA]
SYM2ID = {s: i for i, s in enumerate(SYMBOLS)}
N_VOCAB = len(SYMBOLS)

_RU_OK = re.compile(r'^[а-яё ,.?!\-]+$')


def norm_ru(text):
    """Нормализация русского текста; возвращает строку или None, если есть цифры/латиница/мусор."""
    t = text.lower().strip()
    for a, b in (('«', ''), ('»', ''), ('"', ''), ("'", ''), ('“', ''), ('”', ''), ('„', ''), ('(', ''), (')', ''),
                 ('—', '-'), ('–', '-'), ('−', '-'), ('…', '.'), (':', ','), (';', ','), ('\u0301', '')):
        t = t.replace(a, b)
    t = re.sub(r'\s+', ' ', t).strip()
    if not t or not _RU_OK.match(t):
        return None
    t = re.sub(r'\s*([,.?!])', r'\1', t)       # пробел перед знаком убрать
    t = re.sub(r'([,.?!])(?=[а-яё])', r'\1 ', t)
    t = re.sub(r'(?<![а-яё])-+(?![а-яё])', ' ', t)  # одиночное тире вокруг пробелов -> пробел
    t = re.sub(r'\s+', ' ', t).strip(' -')
    if not t or not re.search(r'[а-яё]', t):
        return None
    if t[-1] not in '.?!':
        t += '.'
    return t


def enc_ru(t):
    """t — уже нормализованный ru-текст -> список id (без бланков)."""
    ids = [SYM2ID['<ru>']]
    for ch in t:
        if ch == ' ':
            ids.append(SYM2ID['<sp>'])
        elif ch in RU_LETTERS:
            ids.append(SYM2ID['r:' + ch])
        elif ch in PUNCT:
            ids.append(SYM2ID['p:' + ch])
    return ids


# ---------------- english ----------------
_CMU = None


def load_cmudict(path):
    """cmudict.dict (cmusphinx) -> {слово: [фонемы первого варианта]}."""
    global _CMU
    d = {}
    with open(path, encoding='utf-8', errors='ignore') as f:
        for line in f:
            p = line.split('#')[0].strip().split()
            if len(p) < 2 or any(('e:' + q) not in SYM2ID for q in p[1:]):
                continue
            w = p[0]
            if '(' in w:  # варианты (2),(3) берём только первый
                continue
            d[w] = p[1:]
    _CMU = d
    return d


def _en_words(text):
    t = text.lower()
    for a, b in (('“', ''), ('”', ''), ('"', ''), ('’', "'"), ('‘', "'"), ('—', ' - '), ('–', ' - '), ('…', '.'),
                 (':', ','), (';', ','), ('(', ''), (')', '')):
        t = t.replace(a, b)
    toks = re.findall(r"[a-z]+(?:'[a-z]+)*|[,.?!]|-", t)
    return toks


def oov_arpa(word):
    """Грубые правила для слов вне словаря (только для вывода; в обучении такие тексты отбрасываются)."""
    w = word.lower()
    tbl = [('tch', ['CH']), ('sh', ['SH']), ('ch', ['CH']), ('th', ['TH']), ('ph', ['F']), ('ng', ['NG']), ('ck', ['K']),
           ('qu', ['K', 'W']), ('ee', ['IY1']), ('oo', ['UW1']), ('ea', ['IY1']), ('ai', ['EY1']), ('ay', ['EY1']),
           ('oa', ['OW1']), ('ou', ['AW1']), ('ow', ['OW1']), ('oi', ['OY1']), ('oy', ['OY1']), ('ie', ['IY1']),
           ('a', ['AE1']), ('e', ['EH1']), ('i', ['IH1']), ('o', ['AA1']), ('u', ['AH1']), ('y', ['IY0']),
           ('b', ['B']), ('c', ['K']), ('d', ['D']), ('f', ['F']), ('g', ['G']), ('h', ['HH']), ('j', ['JH']),
           ('k', ['K']), ('l', ['L']), ('m', ['M']), ('n', ['N']), ('p', ['P']), ('r', ['R']), ('s', ['S']),
           ('t', ['T']), ('v', ['V']), ('w', ['W']), ('x', ['K', 'S']), ('z', ['Z']), ("'", [])]
    out, i = [], 0
    while i < len(w):
        for k, v in tbl:
            if w.startswith(k, i):
                out += v
                i += len(k)
                break
        else:
            i += 1
    return out


def enc_en(text, allow_oov=False):
    """Английский текст -> список id; None, если есть слова вне CMUdict (при allow_oov=False)."""
    assert _CMU is not None, 'load_cmudict() не вызывали'
    ids = [SYM2ID['<en>']]
    first = True
    pending_sp = False
    for tok in _en_words(text):
        if tok in PUNCT:
            ids.append(SYM2ID['p:' + tok])
            pending_sp = tok != '-' or True
            continue
        ph = _CMU.get(tok)
        if ph is None:
            if not allow_oov:
                return None
            ph = oov_arpa(tok)
        if not first and ids[-1] != SYM2ID['<sp>']:
            ids.append(SYM2ID['<sp>'])
        first = False
        for p in ph:
            ids.append(SYM2ID['e:' + p])
    if len(ids) < 3:
        return None
    if ids[-1] not in (SYM2ID['p:.'], SYM2ID['p:?'], SYM2ID['p:!']):
        ids.append(SYM2ID['p:.'])
    return ids


def norm_en_text(text):
    """Для manifest: текст в нижнем регистре, как его видит энкодер (слова+пунктуация через пробел)."""
    return ' '.join(_en_words(text))


def intersperse(ids, blank=0):
    out = [blank] * (len(ids) * 2 + 1)
    out[1::2] = ids
    return out


def encode(text, lang, allow_oov=False):
    """Единая точка входа: текст + язык ('ru'|'en') -> id или None."""
    if lang == 'ru':
        t = norm_ru(text)
        return enc_ru(t) if t else None
    return enc_en(text, allow_oov=allow_oov)


def symbols_json():
    return {'symbols': SYMBOLS, 'blank_id': 0, 'add_blank': True, 'n_vocab': N_VOCAB,
            'lang_tokens': {'ru': SYM2ID['<ru>'], 'en': SYM2ID['<en>']}, 'space': SYM2ID['<sp>']}


def dump_cmudict_json(path_out, cmu=None):
    """Минимальный словарь для браузера: слово -> фонемы через пробел (первый вариант)."""
    d = cmu or _CMU
    with open(path_out, 'w', encoding='utf-8') as f:
        json.dump({w: ' '.join(p) for w, p in d.items()}, f, ensure_ascii=False, separators=(',', ':'))
