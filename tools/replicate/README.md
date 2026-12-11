# Replicate: тест русского вокала (minimax music)
- Секрет `REPLICATE_API_TOKEN` (GitHub Secrets; в чат/логи не печатать). Пока его нет — workflow завершится с «нет REPLICATE_API_TOKEN».
- Текст: `python3 tools/enc_lyr.py lyr.txt /tmp/in_pub.pem` -> строка в input `lyr` (как у eleven music.yml). Теги `[Verse]`/`[Chorus]`.
- Запуск: `bash tools/run_wf.sh repmusic "<lyr>" [model] [dur]`. Результат — зашифрованная ветка `rep-out`: `bash tools/dec_out.sh rep-out <папка>` -> song.mp3, vocals.mp3, no_vocals.mp3, replicate.json, run.log.
- music-2.5: lyrics 1..3500, prompt <=2000, mp3 44.1 кГц 256 кбит. music-1.5: lyrics 10..600, prompt 10..300 (короткие песни). Длительность задать нельзя, зависит от текста.
- Цена: на странице Replicate не указана; ориентир WaveSpeed $0.075/песня (проверить в биллинге после 1-го запуска).
- Демукс: `split.py` (htdemucs, 2 стема); если pip/torch не встал — шаг пропускается, song.mp3 остаётся.
