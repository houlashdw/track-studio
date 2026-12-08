#!/bin/bash
# Свободные плагины для Reaper (Linux VST3/CLAP). Ничего не коммитится: качаем при сборке, версии закреплены, sha256 проверяется.
# Лицензии (проверены по LICENSE репозиториев): Dragonfly Reverb 3.2.10 — GPL-3.0; Airwindows Consolidated (baconpaul/airwin2rack) — MIT (Airwindows), сборка GPL-3.0;
# LSP Plugins (apt lsp-plugins-clap) — LGPL-3.0+. Zam-plugins (GPL-2.0) проверены — моно-плагины, не используются.
# Использование: bash tools/plug/install_plugins.sh   (кэш: $TS_PLUG_CACHE, по умолчанию /tmp/ts_plug)
set -u
CACHE=${TS_PLUG_CACHE:-/tmp/ts_plug}; mkdir -p "$CACHE" ~/.vst3 ~/.clap
SUDO=""; [ "$(id -u)" != 0 ] && SUDO="sudo"
get() {   # имя url sha256
  local f="$CACHE/$1"
  if [ ! -f "$f" ] || ! echo "$3  $f" | sha256sum -c --status 2>/dev/null; then curl -fsSL --retry 3 "$2" -o "$f" || { echo "PLUG: не скачался $1"; return 1; }; fi
  echo "$3  $f" | sha256sum -c --status 2>/dev/null || { echo "PLUG: sha256 не сошёлся для $1: получен $(sha256sum "$f" | cut -c1-64), ждали $3, размер $(stat -c %s "$f") (пропускаю)"; rm -f "$f"; return 1; }
}
put() {   # распаковать каталог $1 в ~/.vst3 и ~/.clap
  find "$1" -maxdepth 4 -type d -name '*.vst3' -exec cp -r {} ~/.vst3/ \;
  find "$1" -maxdepth 4 -name '*.clap' -exec cp -r {} ~/.clap/ \;
}
D=https://github.com/michaelwillis/dragonfly-reverb/releases/download/3.2.10
if get dragonfly-3.2.10.tar.xz $D/dragonfly-reverb-3.2.10-linux-x86_64.tar.xz 59f1593120de82e31dd194e2ab1536af14fec2b3ec6ec45abf6d9c8ac02ef430; then
  rm -rf "$CACHE/df" && mkdir "$CACHE/df" && tar xf "$CACHE/dragonfly-3.2.10.tar.xz" -C "$CACHE/df" && put "$CACHE/df" && echo "PLUG: Dragonfly Reverb 3.2.10 (GPL-3.0) установлен"
fi
A=https://github.com/baconpaul/airwin2rack/releases/download/DAWPlugin
if get airwindows-2026-12-06.zip $A/AirwindowsConsolidated-2026-12-06-d5f0b93-Linux.zip 0c139844cdae89a614e27dca6fd573a33f8c91bbc3829ad775e968530177f203; then
  rm -rf "$CACHE/aw" && mkdir "$CACHE/aw" && (cd "$CACHE/aw" && unzip -q "$CACHE/airwindows-2026-12-06.zip") && put "$CACHE/aw" && echo "PLUG: Airwindows Consolidated d5f0b93 (MIT/GPL-3.0) установлен"
fi
$SUDO apt-get update -qq >/dev/null 2>&1
if $SUDO apt-get install -y -qq lsp-plugins-clap >/dev/null 2>&1; then echo "PLUG: LSP Plugins CLAP (LGPL-3.0+) из apt: $(dpkg -s lsp-plugins-clap | grep ^Version)"; else echo "PLUG: lsp-plugins-clap из apt не встал (LSP-модуляторы заменятся JSFX)"; fi
# прогрев скана Reaper: кэш VST3/CLAP строится один раз, рендеры потом стартуют быстро
if [ -x /opt/REAPER/reaper ] && command -v xvfb-run >/dev/null; then
  cat > "$CACHE/warm.lua" <<'LUA'
local t0 = reaper.time_precise()
local function w() if reaper.time_precise() - t0 < 25 then reaper.defer(w) else reaper.Main_OnCommand(40004, 0) end end
w()
LUA
  mkdir -p ~/.config/REAPER; [ -f ~/.config/REAPER/reaper.ini ] || printf '[REAPER]\nsplashwnd=0\nverchk=0\n' > ~/.config/REAPER/reaper.ini
  timeout 90 xvfb-run -a /opt/REAPER/reaper -nosplash -newinst "$CACHE/warm.lua" >/dev/null 2>&1 || true
  echo "PLUG: скан Reaper прогрет: $(ls ~/.config/REAPER/*vst*.ini ~/.config/REAPER/*clap*.ini 2>/dev/null | wc -l) файлов кэша"
fi
