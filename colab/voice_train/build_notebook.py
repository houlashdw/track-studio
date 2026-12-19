"""Собирает train_voice.ipynb (запуск: python3 build_notebook.py). Ноутбук тонкий: вся логика в tsvoice/."""
import json, nbformat
from nbformat.v4 import new_notebook, new_markdown_cell, new_code_cell

MD0 = """# Свой голос для «Трек Студии»: обучение TTS (ru + en) на лицензионно чистых данных

**Что это.** Мы учим собственную многодикторную модель речи (Matcha-TTS, MIT) на данных **Common Voice (CC0, русский)** и **LibriTTS-R (CC BY 4.0, английский)**.
Результат — ONNX-модель (≈50–65 МБ) и таблица «эмбеддингов дикторов». Голос приложения = **смесь** эмбеддингов (ползунки: тембр, высота, «дыхание», яркость, муж/жен), а не копия одного человека. Пение и ритм потом делает наш движок.

**Что нажимать (обычный путь).**
1. Меню «Среда выполнения» -> «Сменить тип среды выполнения» -> **T4 GPU**.
2. Нажмите **«Среда выполнения» -> «Выполнить все»** (Ctrl+F9). Разрешите доступ к Google Drive.
3. **Один раз** (только если на Диске ещё нет данных) ноутбук попросит **токен Mozilla Data Collective** в скрытом поле: 
   зайдите на mozilladatacollective.com, войдите, откройте набор «Common Voice Scripted Speech 24.0 - Russian», примите условия, затем «Аккаунт -> Credentials -> создать API key» и вставьте его в поле. Токен нигде не сохраняется (только в памяти сессии). Можно заранее положить его в «Секреты» Colab (значок ключа слева) с именем `MDC_API_KEY`, тогда спрашивать не будет.
4. Дальше всё само: скачивание и подготовка данных (~1–2 ч, один раз), быстрый тест (1–2 мин), обучение.

**Сколько ждать.** Одна сессия обучения — **~3,3 часа** (ячейка сама останавливается и сохраняет). Всего нужно примерно **3–4 сессии** (около 120 000 шагов). Colab может отключить раньше — это не страшно: чекпойнт пишется каждые 15 минут на Диск.

**Как продолжить.** Откройте этот же ноутбук в новой сессии (T4) и снова «Выполнить все»: данные и чекпойнт подхватятся с Диска, обучение пойдёт с последнего шага. Когда в логе «ГОТОВО — запускайте экспорт» (или хотите проверить промежуточный результат раньше — подойдёт любой шаг после ~30 000), экспорт сделает последняя ячейка автоматически.

**Что прислать обратно.** Файл `MyDrive/ts_voice/export/ts_voice_step*.zip` (модель, конфиг, таблица дикторов, оси ползунков, mp3-образцы) и текст вывода последней ячейки (числа самопроверки).

**Всё хранится здесь:** `MyDrive/ts_voice/` (данные ~2–3 ГБ, чекпойнты ~0,5 ГБ, экспорт). Сырые корпуса на Диск не копируются. Нужно ~5 ГБ свободного места на Диске.

Если что-то упало — перечитайте красное сообщение, поправьте параметр в ячейке 1 и запустите снова: все шаги идемпотентны.
"""

C1 = '''#@title 1. Параметры, Google Drive, код
#@markdown Минуты одной сессии обучения (T4 бесплатно живёт ~4 ч, оставляем запас на экспорт):
SESSION_MINUTES = 200 #@param {type:"integer"}
#@markdown Всего шагов обучения (120000 — основной режим; можно поставить 60000 для пробы):
TOTAL_STEPS = 120000 #@param {type:"integer"}
#@markdown Сколько дикторов брать (русский / английский, только при первой сборке данных):
RU_SPEAKERS = 250 #@param {type:"integer"}
EN_SPEAKERS = 247 #@param {type:"integer"}
#@markdown Сборку данных можно ограничить для быстрой пробы (0 = полная):
PROBE_SPEAKERS = 0 #@param {type:"integer"}

import os, sys, subprocess, getpass
from google.colab import drive
drive.mount('/content/drive')
os.makedirs('/content/drive/MyDrive/ts_voice', exist_ok=True)
REPO = '/content/track-studio'
if os.path.isdir(REPO + '/.git'):
    subprocess.run(['git', '-C', REPO, 'pull', '--ff-only'], check=False)
else:
    subprocess.run(['git', 'clone', '--depth', '1', 'https://github.com/houlashdw/track-studio', REPO], check=True)
sys.path.insert(0, REPO + '/colab/voice_train')
subprocess.run('apt-get -qq install -y ffmpeg > /dev/null 2>&1', shell=True)
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'librosa', 'soundfile', 'scipy', 'pandas', 'onnx', 'onnxruntime', 'datacollective', 'transformers', 'sherpa-onnx'], check=False)
from tsvoice import common as C
ov = {'total_steps': TOTAL_STEPS}
if PROBE_SPEAKERS:
    ov_first = {'ru_speakers': PROBE_SPEAKERS, 'en_max_speakers': PROBE_SPEAKERS}
else:
    ov_first = {'ru_speakers': RU_SPEAKERS, 'en_max_speakers': EN_SPEAKERS}
ov.update(ov_first)
cfg = C.load_cfg(ov)
C.log('конфиг:', {k: cfg[k] for k in ('ru_speakers', 'en_max_speakers', 'total_steps', 'batch')})
'''

C2 = '''#@title 2. Установка Matcha-TTS + быстрый тест (1-2 мин)
from tsvoice import train as TR, smoke
TR.install_matcha()
smoke.run(cfg)
'''

C3 = '''#@title 3. Данные (один раз; пропускается, если пак уже на Диске)
from tsvoice import prep as PR
if PR.have_pack():
    C.log('пак данных уже на Диске:', open(C.P('data', 'pack_stats.json')).read())
else:
    key = ''
    try:
        from google.colab import userdata
        key = userdata.get('MDC_API_KEY') or ''
    except Exception:
        pass
    if not key:
        key = getpass.getpass('Вставьте токен Mozilla Data Collective (скрытое поле, нигде не сохраняется): ').strip()
    assert key, 'Нужен токен MDC (см. инструкцию вверху)'
    work = C.L('prep'); os.makedirs(work, exist_ok=True)
    en_tar = PR.download_libritts(os.path.join(work, 'dl_en'))
    ru_arc = PR.download_cv(cfg, key, os.path.join(work, 'dl_ru'))
    del key
    PR.build_pack(cfg, en_tar, ru_arc, work)
    import shutil
    shutil.rmtree(work, ignore_errors=True)   # сырые корпуса не нужны, место на диске Colab освобождаем
meta = PR.decode_pack(cfg)
C.log('дикторов:', len(meta['speakers']), '| клипов:', len(meta['man']))
'''

C4 = '''#@title 4. Обучение (запускайте снова в новой сессии, пока не будет «ГОТОВО»)
step = TR.train(cfg, meta, session_minutes=SESSION_MINUTES)
'''

C5 = '''#@title 5. Экспорт ONNX + самопроверка (запускать, когда хватит шагов)
from tsvoice import export as EX
zp, rep = EX.build_export(cfg, meta)
'''

C6 = '''#@title 6. Готовый архив
import os
print('Архив лежит на Диске:', zp, '(%.1f МБ)' % (os.path.getsize(zp) / 1e6))
print('Пришлите его и текст вывода ячейки 5 (числа самопроверки).')
try:
    from google.colab import files
    if os.path.getsize(zp) < 120e6:
        files.download(zp)
except Exception as e:
    print('скачать из браузера не вышло, возьмите файл с Диска:', e)
'''

nb = new_notebook(cells=[new_markdown_cell(MD0), new_code_cell(C1), new_code_cell(C2), new_code_cell(C3), new_code_cell(C4),
                         new_code_cell(C5), new_code_cell(C6)])
nb.metadata = {'accelerator': 'GPU', 'colab': {'name': 'train_voice.ipynb', 'provenance': [], 'gpuType': 'T4'},
               'kernelspec': {'display_name': 'Python 3', 'name': 'python3'}, 'language_info': {'name': 'python'}}
for c in nb.cells:
    if c.cell_type == 'code':
        c.metadata = {'cellView': 'form'}
nbformat.validate(nb)
nbformat.write(nb, 'train_voice.ipynb')
print('OK')
