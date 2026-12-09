# ElevenLabs: банк русских реп-строк (Voice Design)
1. `make_bank.py` проектирует голос с нуля (Voice Design, превью → `TS-RU-A`, не клон), читает `lines_ru.txt`, озвучивает блоки через `/with-timestamps` (mp3_44100_128 + alignment) и пишет manifest.json; ключ только в env `ELEVENLABS_API_KEY` (секрет GitHub).
2. Запуск: `bash tools/run_wf.sh eleven ru 2 1` (lang, limit, dry; сначала dry=1, потом limit=2 без dry, потом limit=0). Результат шифруется и уходит в ветку `eleven-out`: `bash tools/dec_out.sh eleven-out <папка>`.
3. Кредиты: ru ≈ 3,8 тыс. символов = ≈ 3,8 тыс. кредитов на multilingual_v2 (flash/turbo ×0,5); защита: отказ, если осталось < нужного×1,3 (+1000 на дизайн) или в файле >12000 символов; готовые файлы пропускаются; стоимость превью дизайна в доках не указана.
4. Лицензия: коммерческая лицензия Starter действует на аудио, созданное во время подписки; на выходах не обучать модели; голос спроектирован, не клонирован. Модель по умолчанию multilingual_v2 (language_code у неё не поддерживается), другие — `EL_MODEL`.
5. Starter: PCM/WAV 44,1 кГц только с Pro, поэтому mp3_44100_128.
