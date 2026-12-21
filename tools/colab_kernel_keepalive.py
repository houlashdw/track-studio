# Запускается внутри ядра Colab (colab exec -f): фоновый поток, периодически трогает ядро и сеть.
# Гипотеза: простой ядра без активности — причина отключения; поток не зависит от машины, где запущен colab CLI.
import threading, time, urllib.request
if not globals().get('_TS_KA'):
    def _loop():
        while True:
            try:
                open('/content/.hb', 'w').write(time.strftime('%H:%M:%S'))
                urllib.request.urlopen('https://www.google.com', timeout=10).read(1)
            except Exception:
                pass
            time.sleep(120)
    _TS_KA = threading.Thread(target=_loop, daemon=True)
    _TS_KA.start()
print('kernel keepalive ok')
