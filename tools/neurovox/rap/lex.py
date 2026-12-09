"""Лексикон для рэп-генератора (оригинальный, английский, без мата; mild=True добавляет мягкие слова).
Рифмы: семьи концовок; открытые слова — по темам. Слоги/ударение — из espeak-ng IPA (build_words → words.json, это же и банк для порта)."""
import re, json, os, subprocess, unicodedata
THEMES = ['dark', 'rage', 'love', 'rain', 'city', 'fire', 'ghost', 'money', 'night']
# слова-триггеры (RU/EN) → тема
TRIG = {'dark': 'dark darkness black shadow тьма темн мрак чёрн черн', 'rage': 'rage anger hate wild angry злост ярост бес гнев', 'love': 'love heart kiss lonely любов сердц', 'rain': 'rain storm cloud water drip дожд ливен туч',
        'city': 'city street town tokyo neon urban concrete город улиц токио неон', 'fire': 'fire flame burn smoke hot огон пламя гор', 'ghost': 'ghost spirit haunt phantom ghoul призрак дух', 'money': 'money cash gold rich bank деньг золот богат', 'night': 'night midnight moon sleep dream ноч луна сон'}
# (рифма-семья) → слова "слово:поз:темы" ; поз: n сущ., a прил., v глагол (база), x наречие/конц.
FAM = {
 'ight': 'night:n:night/dark light:n:night/ghost fight:v:rage sight:n:ghost tonight:x:night midnight:n:night/dark ignite:v:fire/rage bright:a:city/fire white:a:ghost/love height:n:city',
 'ire': 'fire:n:fire desire:n:love/fire higher:a:rage wire:n:city liar:n:rage/love tired:a:dark',
 'ain': 'rain:n:rain pain:n:rage/love chain:n:money/rage lane:n:city again:x:rain/love insane:a:rage/dark train:n:city remain:v:ghost vain:a:love',
 'ame': 'flame:n:fire name:n:money game:n:money/city fame:n:money blame:n:rage same:a:city came:v:dark shame:n:rage',
 'ost': 'ghost:n:ghost most:x:money coast:n:rain host:n:ghost post:n:city toast:n:money lost:a:dark/love',
 'ust': 'dust:n:ghost/dark trust:n:love rust:n:city bust:n:money crush:v:rage must:x:rage just:x:city',
 'own': 'town:n:city crown:n:money down:x:rage/rain drown:v:rain frown:n:dark gown:n:ghost clown:n:city',
 'ound': 'sound:n:city ground:n:dark round:a:money found:v:ghost bound:a:dark crowd:n:city loud:a:rage cloud:n:rain',
 'ow': 'flow:n:money glow:n:night/city show:n:city/money slow:a:rain/love below:x:dark snow:n:rain low:a:dark grow:v:fire shadow:n:dark/ghost know:v:ghost',
 'eet': 'street:n:city beat:n:city/rage heat:n:fire feet:n:rain meet:v:love repeat:v:night concrete:n:city defeat:n:rage sweet:a:love',
 'ay': 'day:n:night way:n:city away:x:ghost stay:v:love play:v:money gray:a:rain say:v:ghost today:x:money decay:n:dark okay:a:love display:n:money',
 'old': 'gold:n:money cold:a:dark/rain old:a:ghost bold:a:rage told:v:ghost hold:v:love control:n:rage sold:v:money',
 'ine': 'mine:n:money line:n:city shine:v:night/money sign:n:city fine:a:love divine:a:love design:n:city wine:n:night spine:n:dark',
 'ace': 'face:n:ghost/love place:n:city space:n:night chase:v:rage race:n:money trace:n:ghost replace:v:dark base:n:city grace:n:love',
 'ead': 'dead:a:ghost/dark head:n:rage red:a:fire/rage said:v:love instead:x:rage thread:n:city bled:v:rage ahead:x:money',
 'ide': 'ride:v:city side:n:love hide:v:ghost pride:n:rage slide:v:rain wide:a:city tide:n:rain inside:x:dark divide:v:rage',
 'ark': 'dark:a:dark spark:n:fire mark:n:city park:n:night embark:v:night shark:n:money remark:n:love',
 'ove': 'love:n:love above:x:night glove:n:city dove:n:love shove:v:rage',
 'oon': 'moon:n:night soon:x:night tune:n:night room:n:love doom:n:dark bloom:v:rain gloom:n:dark afternoon:n:rain balloon:n:city',
 'eam': 'dream:n:night scream:v:rage team:n:money steam:n:city stream:n:rain gleam:n:night beam:n:city extreme:a:rage supreme:a:money',
 'ing': 'ring:n:money king:n:money sing:v:love swing:v:night wing:n:ghost thing:n:dark bring:v:fire spring:n:rain everything:n:love sting:n:rage',
 'ill': 'still:a:night chill:n:ghost thrill:n:city hill:n:night will:n:rage fill:v:rain until:x:night skill:n:money',
 'ack': 'back:x:rage black:a:dark track:n:city stack:n:money pack:n:money attack:n:rage crack:n:city lack:n:money',
 'ake': 'take:v:money break:v:rage make:v:money shake:v:city wake:v:night fake:a:money mistake:n:love awake:a:night lake:n:rain',
 'one': 'stone:n:ghost alone:x:night bone:n:dark phone:n:city zone:n:city tone:n:night throne:n:money known:a:money grown:a:rain',
 'ear': 'fear:n:dark here:x:city clear:a:rain near:x:love tear:n:love year:n:city gear:n:money appear:v:ghost sincere:a:love',
 'ore': 'more:x:money floor:n:city door:n:ghost score:n:money before:x:ghost core:n:fire roar:n:rage shore:n:rain ignore:v:love',
 'itty': 'city:n:city pretty:a:love gritty:a:city witty:a:money kitty:n:city',
 'orrow': 'tomorrow:x:night sorrow:n:rain borrow:v:money',
 'ame2': 'frame:n:city shame:n:rage',
 'ight2': 'flight:n:night kite:n:rain bite:n:rage',
}
MILD = 'damn:x:rage hell:n:rage devil:n:dark crazy:a:rage'
# открытый словарь по темам: N существительные, A прилагательные, V глаголы (база>прошедшее)
OPEN = {
 'dark': dict(N='shadow dark void night mask smoke storm grave eclipse silence abyss', A='dark black cold empty silent hollow heavy', V='fall>fell hide>hid fade>faded sink>sank drift>drifted'),
 'rage': dict(N='fire storm fist thunder engine war blade noise riot', A='wild loud mad burning heavy hard', V='scream>screamed run>ran crash>crashed burn>burned shake>shook push>pushed'),
 'love': dict(N='heart kiss smile star hand eyes lips sky promise', A='sweet soft warm blue tender gentle', V='hold>held miss>missed feel>felt call>called dream>dreamed stay>stayed'),
 'rain': dict(N='rain cloud window river puddle thunder drop sky mist umbrella', A='wet gray cold slow blue', V='fall>fell drip>dripped wash>washed pour>poured drown>drowned'),
 'city': dict(N='street neon tower subway traffic skyline signal corner alley bridge', A='bright loud fast busy electric', V='run>ran drive>drove glide>glided cross>crossed climb>climbed move>moved'),
 'fire': dict(N='fire flame spark ash smoke ember furnace', A='hot red burning bright wild', V='burn>burned light>lit blaze>blazed rise>rose spark>sparked'),
 'ghost': dict(N='ghost spirit whisper echo fog candle mirror door grave', A='pale lost cold strange silent', V='haunt>haunted drift>drifted fade>faded vanish>vanished wait>waited appear>appeared'),
 'money': dict(N='money gold cash bank diamond ring watch chain vault', A='rich golden loud fresh clean', V='count>counted stack>stacked spend>spent chase>chased earn>earned win>won'),
 'night': dict(N='night moon star dream city light street midnight sky', A='dark late deep quiet bright', V='fly>flew dream>dreamed sleep>slept watch>watched wake>woke ride>rode'),
}
SUBJ = ['I', 'we', 'they', 'we all', 'I just']
BE = ["I'm", "we're", "they're"]
LEAD = ['yeah', 'now', 'see', 'look', "'cause", 'and', 'so', 'now watch', 'listen', 'yeah I know', 'tell me', 'hold up', 'all night', 'right now', 'every day']
TTSALIAS = {'skrrt': 'skirt', 'brr': 'burr', 'gonna': 'gonna', "gon'": 'gon'}
ADLIB = ['yeah', 'uh', 'skrrt', 'ayy', 'what', 'okay', 'huh', 'yo', 'woo', 'brr']
FUNC = set('the a an in on of my to and for it all no just so now see i we they you i\'m we\'re cause every through with at as'.split())
def parse_fam(mild=False):
    out = {}
    for f, s in FAM.items():
        out[f] = [(w, p, set(t.split('/'))) for w, p, t in (x.split(':') for x in s.split())]
    if mild: out['mild'] = [(w, p, set(t.split('/'))) for w, p, t in (x.split(':') for x in MILD.split())]
    return out
def parse_open(): return {t: dict(N=d['N'].split(), A=d['A'].split(), V=[tuple(v.split('>')) for v in d['V'].split()]) for t, d in OPEN.items()}
def all_words(mild=False):
    ws = set(ADLIB)
    for f, l in parse_fam(mild).items(): ws |= {w for w, _, _ in l}
    for t, d in parse_open().items(): ws |= set(d['N']) | set(d['A']) | {x for v in d['V'] for x in v}
    for w in SUBJ + BE + LEAD + ['through', 'the', 'a', 'in', 'my', 'of', 'to', 'it', 'all', 'no', 'for', 'and', 'on', 'every', 'gonna', 'never', 'ready', 'watch', 'everything', 'feel', 'but', 'just', 'got', 'with', 'turned', 'gettin', 'stay', 'cold', 'as', 'whole', 'see', 'comes', 'live', 'tell', "can't", 'stop', 'nothing', 'gon', 'with', 'from', 'out']: ws |= set(w.replace("'", "'").split())
    return sorted(ws)
VOW = set('ᵻaeiouɑɐɒæɔəɛɜɪʊʌɚɝɨɵøœyɯʏ')
def ipa(w):
    o = subprocess.run(['espeak-ng', '-q', '--ipa=3', '-v', 'en-us', TTSALIAS.get(w, w)], capture_output=True, text=True).stdout
    return unicodedata.normalize('NFC', ' '.join(o.replace('\u200d', '').replace('_', '').replace('\n', ' ').split()))
def syl_info(w):
    """→ (число слогов, ударный слог (индекс), ipa). Слог = группа подряд идущих гласных (дифтонг = один), слоговые l/n считаем у слов ≥2 согл.-конца."""
    p = ipa(w); n = 0; prev = False; stress = []; k = 0
    for ch in p:
        if ch in 'ˈˌ': stress.append((k, ch)); continue
        v = ch in VOW
        if v and not prev: k += 1
        prev = v or ch in 'ːʰ̃'
    n = max(1, k); st = [i for i, c in stress if c == 'ˈ']; sidx = (st[0] - 0) if st else 0   # k на момент метки = число уже встреченных слогов → индекс ударного
    return n, min(max(sidx, 0), n - 1), p
def build_words(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'words.json'), mild=True):
    W = {}
    for w in all_words(mild):
        n, s, p = syl_info(w); W[w] = dict(n=n, s=s, ipa=p)
    json.dump(W, open(path, 'w'), ensure_ascii=False, indent=0); return W
if __name__ == '__main__':
    W = build_words(); print(len(W), 'слов; слоги:', {k: sum(1 for v in W.values() if v['n'] == k) for k in range(1, 6)})
