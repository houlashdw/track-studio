-- Проверка каталога FX в Reaper: каждый элемент плана на тестовом сигнале; пишет лог FX-статусов и рендерит WAV на элемент.
-- TS_TESTDIR=<папка> (внутри in.wav — вход). Запуск: reaper -nosplash -newinst fxtest.lua
local dir = os.getenv('TS_TESTDIR')
local lf = io.open(dir .. '/fxtest.log', 'w')
local function L(...) local t = {} for i = 1, select('#', ...) do t[#t + 1] = tostring(select(i, ...)) end lf:write(table.concat(t, ' ') .. '\n'); lf:flush() end
local P = dofile(dir .. '/items.lua')
-- ждём прогрев скана VST3/CLAP
local t0 = reaper.time_precise()
local idx = 0
local function run()
  if reaper.time_precise() - t0 < (tonumber(os.getenv('TS_WAIT') or '12')) then reaper.defer(run) return end
  reaper.Main_OnCommand(40859, 0); reaper.SetCurrentBPM(0, 120, false)
  for k, it in ipairs(P) do
    reaper.InsertTrackAtIndex(0, true); local tr = reaper.GetTrack(0, 0)
    reaper.GetSetMediaTrackInfo_String(tr, 'P_NAME', it.id, true)
    local src = reaper.PCM_Source_CreateFromFile(dir .. '/in.wav'); local item = reaper.AddMediaItemToTrack(tr)
    reaper.SetMediaItemInfo_Value(item, 'D_POSITION', 0); reaper.SetMediaItemInfo_Value(item, 'D_LENGTH', 6)
    local tk = reaper.AddTakeToMediaItem(item); reaper.SetMediaItemTake_Source(tk, src)
    -- имя плагина: полные варианты через '||'
    local cnt0 = reaper.TrackFX_GetCount(tr)
    for nm in (it.fx .. '||'):gmatch('(.-)||') do
      if nm ~= '' then
        local fx = reaper.TrackFX_AddByName(tr, nm, false, -1)
        L('ADD', it.id, nm, '->', fx)
        if fx >= 0 then
          local _, n = reaper.TrackFX_GetFXName(tr, fx, ''); L('   имя:', n, 'параметров', reaper.TrackFX_GetNumParams(tr, fx))
          for _, kv in ipairs(it.set or {}) do reaper.TrackFX_SetParam(tr, fx, kv[1], kv[2]) end
          for _, kv in ipairs(it.setn or {}) do
            local n2 = reaper.TrackFX_GetNumParams(tr, fx)
            for i = 0, n2 - 1 do local _, pn = reaper.TrackFX_GetParamName(tr, fx, i, ''); if pn:lower() == kv[1]:lower() then reaper.TrackFX_SetParamNormalized(tr, fx, i, kv[2]); local _, s = reaper.TrackFX_GetFormattedParamValue(tr, fx, i, ''); L('   ', pn, '=', s) end end
          end
        end
      end
    end
    reaper.SetMediaTrackInfo_Value(tr, 'I_SOLO', 0)
  end
  -- рендер каждой дорожки отдельно (соло)
  local n = reaper.CountTracks(0)
  for i = 0, n - 1 do
    for j = 0, n - 1 do reaper.SetMediaTrackInfo_Value(reaper.GetTrack(0, j), 'B_MUTE', j == i and 0 or 1) end
    local _, nm = reaper.GetSetMediaTrackInfo_String(reaper.GetTrack(0, i), 'P_NAME', '', false)
    reaper.GetSetProjectInfo(0, 'RENDER_SETTINGS', 0, true); reaper.GetSetProjectInfo(0, 'RENDER_BOUNDSFLAG', 0, true)
    reaper.GetSetProjectInfo(0, 'RENDER_STARTPOS', 0, true); reaper.GetSetProjectInfo(0, 'RENDER_ENDPOS', 5, true)
    reaper.GetSetProjectInfo(0, 'RENDER_SRATE', 44100, true); reaper.GetSetProjectInfo(0, 'RENDER_CHANNELS', 2, true)
    reaper.GetSetProjectInfo_String(0, 'RENDER_FILE', dir, true); reaper.GetSetProjectInfo_String(0, 'RENDER_PATTERN', 'out_' .. nm, true)
    reaper.GetSetProjectInfo_String(0, 'RENDER_FORMAT', 'ZXZhdxgAAQ==', true)
    reaper.Main_OnCommand(42230, 0); L('RENDER', nm)
  end
  L('ГОТОВО'); lf:close(); reaper.Main_OnCommand(40004, 0)
end
run()
