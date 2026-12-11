-- Сведение и мастеринг в Reaper (headless): готовые стемы (бит, голос, опц. дубли) -> дорожки BEAT/VOX/VOX_DBL, возвраты (ревер, темпо-дилей), цепочка голоса,
-- дакинг бита под голос (огибающая считана в Python и записана точками автоматизации ReaEQ), броски дилея на концах фраз (автоматизация Wet), мастер-цепочка, рендер.
-- TS_PROJ=<project.lua> TS_LOG=<log> [TS_MGAIN=дБ запас перед лимитером] [TS_STEMS=1 — ещё стемы <имя>_vox.wav и <имя>_beat.wav]  reaper -nosplash -newinst mix.lua
-- Каждый элемент в pcall: нет плагина -> запасной или пропуск, рендер не падает; в лог идут строки «FXCHAIN дорожка тип статус» (их читает track.fx_report).
local P = dofile(os.getenv('TS_PROJ'))
local logf = io.open(os.getenv('TS_LOG') or '/tmp/mix.log', 'w')
local function L(...) local t = {} for i = 1, select('#', ...) do t[#t + 1] = tostring(select(i, ...)) end logf:write(table.concat(t, ' ') .. '\n'); logf:flush() end
local MG = tonumber(os.getenv('TS_MGAIN') or '0')
local STEMS = os.getenv('TS_STEMS') == '1'
local function db(x) return 10 ^ (x / 20) end
local seen = {}
local function fxrec(trn, id, status) L('FXCHAIN', trn, id, status) end

-- ===== хелперы параметров (как в build.lua) =====
local function numval(tr, fx, i, x)
  local _, s = reaper.TrackFX_FormatParamValueNormalized(tr, fx, i, x, '')
  local v = tonumber((s:gsub(',', '.')):match('[-+]?%d*%.?%d+')); if s:lower():find('inf') then v = (s:find('-') and -1e9 or 1e9) end
  return v, s
end
local function pidx(tr, fx, name, exact)
  local n = reaper.TrackFX_GetNumParams(tr, fx); name = name:lower()
  if exact then for i = 0, n - 1 do local _, nm = reaper.TrackFX_GetParamName(tr, fx, i, ''); if nm:lower() == name then return i end end end
  for i = 0, n - 1 do local _, nm = reaper.TrackFX_GetParamName(tr, fx, i, ''); if nm:lower():find(name, 1, true) then return i end end
  return nil
end
local function setv(tr, fx, name, target)   -- параметр так, чтобы его показанное значение стало target (бисекция)
  local i = pidx(tr, fx, name); if not i then L('  нет параметра', name); return end
  local a, b = 0.0, 1.0; local va, vb = numval(tr, fx, i, a), numval(tr, fx, i, b)
  if not va or not vb then L('  не число', name); return end
  local up = vb > va
  for _ = 1, 40 do local m = (a + b) / 2; local vm = numval(tr, fx, i, m); if not vm then break end; if (vm < target) == up then a = m else b = m end end
  reaper.TrackFX_SetParamNormalized(tr, fx, i, (a + b) / 2)
  local _, s = reaper.TrackFX_GetFormattedParamValue(tr, fx, i, ''); L('  ', name, '=', s)
end
local function setenum(tr, fx, name, text)
  local i = pidx(tr, fx, name); if not i then L('  нет параметра', name); return end
  for k = 0, 100 do local x = k / 100; local _, s = reaper.TrackFX_FormatParamValueNormalized(tr, fx, i, x, ''); if s:lower():find(text:lower(), 1, true) then reaper.TrackFX_SetParamNormalized(tr, fx, i, x); L('  ', name, '=', s); return end end
  L('  вариант не найден', name, text)
end
local function sp(tr, fx, i, v) reaper.TrackFX_SetParam(tr, fx, i, v) end
local function addfx(tr, nm)
  local fx = reaper.TrackFX_AddByName(tr, nm, false, -1)
  if fx < 0 then L('НЕТ ПЛАГИНА', nm); return nil end
  if not seen[nm] then seen[nm] = true; local n = reaper.TrackFX_GetNumParams(tr, fx); local t = {}
    for i = 0, math.min(n, 40) - 1 do local _, p = reaper.TrackFX_GetParamName(tr, fx, i, ''); t[#t + 1] = p end; L('параметры', nm, ':', table.concat(t, ' | ')) end
  return fx
end
local function addany(tr, names)
  for _, n in ipairs(names) do local fx = addfx(tr, n); if fx then return fx, n end end
  return nil
end
local function eq(tr, bands)   -- {{тип, частота, дБ, ширина}}; ReaEQ: low shelf, band 2, band 3, high shelf 4. Возвращает индекс эффекта
  local fx = addfx(tr, 'ReaEQ (Cockos)'); if not fx then return nil end
  local SUF = {'low shelf', 'band 2', 'band 3', 'high shelf 4'}
  for i, b in ipairs(bands) do
    setv(tr, fx, 'freq-' .. SUF[i], b[2]); setv(tr, fx, 'gain-' .. SUF[i], b[3]); if b[4] then setv(tr, fx, 'bw-' .. SUF[i], b[4]) end
  end
  return fx
end
local function comp(tr, th, ratio, att, rel)
  local fx = addfx(tr, 'ReaComp (Cockos)'); if not fx then return nil end
  setv(tr, fx, 'Threshold', th); setv(tr, fx, 'Ratio', ratio); setv(tr, fx, 'Attack', att); setv(tr, fx, 'Release', rel)
  return fx
end
local function guard(trn, id, f) local ok, r = pcall(f); fxrec(trn, id, ok and (r or 'ok') or ('ошибка:' .. tostring(r))); return ok and r or nil end

-- ===== автоматизация параметра Cockos-плагина (нормализованное 0..1): таблица «показанное значение (дБ) -> x» + точки =====
local function db_table(tr, fx, pi)   -- {сырое значение параметра (его же принимает огибающая), показанные дБ}; нормализованное 0..1 ≠ сырое (у ReaEQ 0 дБ = 0.25 сырого, 0.5 нормализованного)
  local T = {}; local keep = reaper.TrackFX_GetParamNormalized(tr, fx, pi)
  for k = 0, 160 do
    local xn = k / 160; local v = numval(tr, fx, pi, xn)
    if v then reaper.TrackFX_SetParamNormalized(tr, fx, pi, xn); local raw = reaper.TrackFX_GetParam(tr, fx, pi); T[#T + 1] = {raw, math.max(-150, math.min(150, v))} end
  end
  reaper.TrackFX_SetParamNormalized(tr, fx, pi, keep); return T
end
local function x_of(T, d)   -- интерполяция по таблице (монотонной в любую сторону)
  local best, bd = T[1][1], math.abs(T[1][2] - d)
  for i = 1, #T - 1 do
    local a, b = T[i], T[i + 1]
    if (a[2] <= d and d <= b[2]) or (b[2] <= d and d <= a[2]) then
      if a[2] == b[2] then return a[1] end
      return a[1] + (b[1] - a[1]) * (d - a[2]) / (b[2] - a[2])
    end
    local dd = math.abs(b[2] - d); if dd < bd then best, bd = b[1], dd end
  end
  return best
end
local function automate(tr, fx, pname, pts, label, raw)   -- pts: {{t, дБ}} (raw: {{t, x}} — значения огибающей как есть, для диагностики); пишет точки в огибающую параметра
  local pi = pidx(tr, fx, pname, true) or pidx(tr, fx, pname); if not pi then L('  автоматизация: нет параметра', pname); return false end
  pcall(function() local v, mn, mx, mid = reaper.TrackFX_GetParamEx(tr, fx, pi); L('  параметр', pname, 'GetParamEx знач/мин/макс/сред', tostring(v), tostring(mn), tostring(mx), tostring(mid)) end)
  if raw then
    local env = reaper.GetFXEnvelope(tr, fx, pi, true); if not env then return false end
    reaper.DeleteEnvelopePointRange(env, -1, 1e9); for _, p in ipairs(pts) do reaper.InsertEnvelopePoint(env, p[1], p[2], 0, 0, false, true) end; reaper.Envelope_SortPoints(env); L('  автоматизация (raw)', label or pname, #pts); return true
  end
  local env = reaper.GetFXEnvelope(tr, fx, pi, true); if not env then L('  автоматизация: нет огибающей', pname); return false end
  local T = db_table(tr, fx, pi); if #T < 3 then L('  автоматизация: пустая таблица', pname); return false end
  reaper.DeleteEnvelopePointRange(env, -1, 1e9)
  for _, p in ipairs(pts) do reaper.InsertEnvelopePoint(env, p[1], x_of(T, p[2]), 0, 0, false, true) end
  reaper.Envelope_SortPoints(env)
  L('  автоматизация', label or pname, 'точек', #pts, 'x(0дБ)=', string.format('%.3f', x_of(T, 0)), 'x(-6дБ)=', string.format('%.3f', x_of(T, -6)))
  return true
end

-- ===== свои/комплектные обработчики =====
local JSN = {tsdist = {'JS: ts/ts_bright_dist', 'JS:ts/ts_bright_dist'}, deess = {'JS: ts/ts_deess', 'JS:ts/ts_deess'}}
local function sat(tr, amt) local fx = addany(tr, {'JS: loser/Saturation', 'JS: Saturation'}); if not fx then return 'нет' end; sp(tr, fx, 0, amt); return 'ok:JS Saturation' end
local function tsdist(tr, it)
  local fx, nm = addany(tr, JSN.tsdist)
  if not fx then return sat(tr, math.min(100, (it.drive or 10) * 3)) end
  sp(tr, fx, 0, it.mode); sp(tr, fx, 1, it.drive); sp(tr, fx, 2, it.low); sp(tr, fx, 3, it.pre); sp(tr, fx, 4, it.pres); sp(tr, fx, 5, it.air); sp(tr, fx, 6, it.mix); sp(tr, fx, 7, it.trim or 0); sp(tr, fx, 8, it.bite or 0)
  return 'ok:' .. nm
end
local function deess(tr, it)
  local fx, nm = addany(tr, JSN.deess); if not fx then return 'нет' end
  sp(tr, fx, 0, it.f); sp(tr, fx, 1, it.th); sp(tr, fx, 2, it.ratio); sp(tr, fx, 3, it.max); return 'ok:' .. nm
end
local function width(tr, d) local fx = addany(tr, {'JS: sstillwell/stereowidth', 'JS: Stereo Width'}); if not fx then return 'нет' end; sp(tr, fx, 0, d); return 'ok:JS Stereo Width' end

-- ревер-возврат: Dragonfly (Hall/Room/Plate) или ReaVerbate
local function setvx(tr, fx, name, target) setv(tr, fx, name, target) end
local function build_reverb(rev, kind)
  local fx
  local ok, err = pcall(function()
    if kind == 'hall' then fx = addany(rev, {'VST3: Dragonfly Hall Reverb', 'Dragonfly Hall Reverb'})
      if fx then setvx(rev, fx, 'Dry Level', 0); setvx(rev, fx, 'Early Level', 10); setvx(rev, fx, 'Late Level', 22); setvx(rev, fx, 'Size', 30); setvx(rev, fx, 'Decay', 2.4); setvx(rev, fx, 'Predelay', 14); setvx(rev, fx, 'High Cut', 9000) end
    elseif kind == 'room' then fx = addany(rev, {'VST3: Dragonfly Room Reverb', 'Dragonfly Room Reverb'})
      if fx then setvx(rev, fx, 'Dry Level', 0); setvx(rev, fx, 'Early Level', 12); setvx(rev, fx, 'Late Level', 24); setvx(rev, fx, 'Size', 16); setvx(rev, fx, 'Decay', 1.1); setvx(rev, fx, 'Predelay', 6); setvx(rev, fx, 'High Cut', 8000) end
    elseif kind == 'plate' then fx = addany(rev, {'VST3: Dragonfly Plate Reverb', 'Dragonfly Plate Reverb'})
      if fx then setvx(rev, fx, 'Dry Level', 0); setvx(rev, fx, 'Wet Level', 30); setvx(rev, fx, 'Decay', 1.5); setvx(rev, fx, 'Predelay', 8); setvx(rev, fx, 'High Cut', 9000) end
    end
  end)
  if kind ~= 'rea' and fx and ok then reaper.SetMediaTrackInfo_Value(rev, 'D_VOL', db(({hall = 0, room = 3, plate = 6})[kind] or 0)); fxrec('REVERB', kind, 'ok'); return end
  fxrec('REVERB', kind, kind == 'rea' and 'ok' or (ok and 'нет плагина -> ReaVerbate' or ('ошибка:' .. tostring(err))))
  while fx and reaper.TrackFX_GetCount(rev) > 0 do reaper.TrackFX_Delete(rev, 0) end
  local f = addfx(rev, 'ReaVerbate (Cockos)'); if f then setv(rev, f, 'Room size', 70); setv(rev, f, 'Dampening', 50); setv(rev, f, 'Wet', 0); setv(rev, f, 'Dry', -150) end
end

-- ===== проект =====
reaper.Main_OnCommand(40859, 0)   -- новый проект
reaper.SetCurrentBPM(0, P.bpm, false)
local idx = 0
local function newtrack(name)
  reaper.InsertTrackAtIndex(idx, true); local tr = reaper.GetTrack(0, idx); idx = idx + 1
  reaper.GetSetMediaTrackInfo_String(tr, 'P_NAME', name, true); return tr
end
local function put_audio(tr, file, len)
  local src = reaper.PCM_Source_CreateFromFile(file); if not src then L('НЕТ ФАЙЛА', file); return false end
  local sl = reaper.GetMediaSourceLength(src); local d = math.min(len, sl)
  local item = reaper.AddMediaItemToTrack(tr); reaper.SetMediaItemInfo_Value(item, 'D_POSITION', 0); reaper.SetMediaItemInfo_Value(item, 'D_LENGTH', d)
  reaper.SetMediaItemInfo_Value(item, 'D_FADEINLEN', 0.002); reaper.SetMediaItemInfo_Value(item, 'D_FADEOUTLEN', 0.05)
  local tk = reaper.AddTakeToMediaItem(item); reaper.SetMediaItemTake_Source(tk, src); L('файл', file, 'длина', sl); return true
end
local function send(src, dst, dbv, pre) local s = reaper.CreateTrackSend(src, dst); reaper.SetTrackSendInfo_Value(src, 0, s, 'D_VOL', db(dbv)); if pre then reaper.SetTrackSendInfo_Value(src, 0, s, 'I_SENDMODE', 3) end; return s end

local R = P.preset
local q = 60 / P.bpm
-- возвраты
local rev = newtrack('REVERB'); build_reverb(rev, R.rv or 'rea')
eq(rev, {{0, 300, -6}, {0, 1000, 0}, {0, 4000, 0}, {0, 9000, R.rv_hc or -4}})
local dly = newtrack('DELAY')
local fxd = addfx(dly, 'ReaDelay (Cockos)')
if fxd then setv(dly, fxd, 'Dry', -150); setv(dly, fxd, 'Wet', 0); setv(dly, fxd, '1: Length (time)', q * 750); setv(dly, fxd, '1: Feedback', R.dl_fb or -11) end
eq(dly, {{0, 300, -6}, {0, 1500, 0}, {0, 4000, -2}, {0, 6000, -8}})
-- броски дилея: Wet по умолчанию закрыт (−60), открывается на концах фраз (точки из Python)
local dly_ok = false
if fxd and P.throw and #P.throw > 0 then
  dly_ok = guard('DELAY', 'throw_env', function() local o = automate(dly, fxd, 'Wet', P.throw, 'броски дилея'); return o and 'ok' or 'нет' end)
end
if fxd and not dly_ok then setv(dly, fxd, 'Wet', -22); fxrec('DELAY', 'throw_env', 'нет -> постоянный возврат -22') end

-- BEAT
local tb = newtrack('BEAT'); put_audio(tb, P.beat.file, P.total)
reaper.SetMediaTrackInfo_Value(tb, 'D_VOL', db(P.beat.db or 0))
local eqb1 = eq(tb, {{0, 28, -9}, {0, 250, 0, 2}, {0, 3000, 0, 2}, {0, 14000, 0}})   -- убрать инфразвук
local eqd = eq(tb, {{0, 60, 0}, {0, P.duck.f1 or 1500, 0, P.duck.bw1 or 1.0}, {0, P.duck.f2 or 3200, 0, P.duck.bw2 or 1.0}, {0, 14000, 0}})   -- дакинг 1–4 кГц: gain-band 2/3 автоматизируются
local duck_ok = false
if eqd and P.duck and #P.duck.pts > 0 then
  duck_ok = guard('BEAT', 'duck_env', function()
    local p2, p3 = {}, {}
    for _, p in ipairs(P.duck.pts) do p2[#p2 + 1] = {p[1], -P.duck.depth * (P.duck.k1 or .85) * p[2]}; p3[#p3 + 1] = {p[1], -P.duck.depth * (P.duck.k2 or .85) * p[2]} end
    local rw = P.duck.raw; if rw then p2, p3 = P.duck.pts, P.duck.pts end
    local a = automate(tb, eqd, 'gain-band 2', p2, 'дакинг band 2', rw); local b = automate(tb, eqd, 'gain-band 3', p3, 'дакинг band 3', rw); return (a and b) and 'ok' or 'нет'
  end)
end
if eqd and not duck_ok then   -- запас: статичный лёгкий провал
  setv(tb, eqd, 'gain-band 2', -(P.duck.depth or 6) * .25); setv(tb, eqd, 'gain-band 3', -(P.duck.depth or 6) * .25); fxrec('BEAT', 'duck_env', 'нет -> статичный провал')
end

-- VOX
local tv = newtrack('VOX'); put_audio(tv, P.vox.file, P.total)
reaper.SetMediaTrackInfo_Value(tv, 'D_VOL', db(P.vox.db or 0))
local V = P.vox
if V.wet then   -- голос уже обработан (vox_fx): только ФВЧ, лёгкий де-эссер, воздух
  guard('VOX', 'eq_hp', function() eq(tv, {{0, 110, -14}, {0, 400, 0, 1}, {0, 3000, 0, 1}, {0, 10000, 0}}); return 'ok' end)
  guard('VOX', 'deess', function() return deess(tv, {f = 6500, th = -30, ratio = 3, max = 5}) end)
else
  guard('VOX', 'eq_pre', function() eq(tv, {{0, 135, -22}, {0, 330, -4.5, 1.1}, {0, 650, -3, 1}, {0, 10000, 0}}); return 'ok' end)   -- ФВЧ-полка 135, чистка мути
  guard('VOX', 'comp1', function() local c = comp(tv, V.th1 or -26, V.r1 or 3.5, 4, 70); return c and 'ok' or 'нет' end)
  guard('VOX', 'deess', function() return deess(tv, {f = 6200, th = V.dth or -30, ratio = 4, max = 9}) end)
  guard('VOX', 'sat', function() return sat(tv, R.vsat or 18) end)
  if R.vdist then guard('VOX', 'tsdist', function() return tsdist(tv, R.vdist) end) end
  guard('VOX', 'comp2', function() local c = comp(tv, V.th2 or -20, V.r2 or 2.2, 12, 160); return c and 'ok' or 'нет' end)
  guard('VOX', 'eq_post', function() eq(tv, {{0, 100, 0}, {0, 2800, V.pres or 6, .9}, {0, 4500, V.pres2 or 4, 1}, {0, 9000, V.air or 3}}); return 'ok' end)   -- присутствие и воздух
end
send(tv, rev, R.v_rev or -19)
send(tv, dly, R.v_dly or -9)

-- VOX_DBL (ад-либы/дубли хука): без низа, шире, плотнее сжат, больше эффектов
local tdbl
if P.dbl and P.dbl.file then
  tdbl = newtrack('VOX_DBL'); put_audio(tdbl, P.dbl.file, P.total); reaper.SetMediaTrackInfo_Value(tdbl, 'D_VOL', db(P.dbl.db or -8)); reaper.SetMediaTrackInfo_Value(tdbl, 'D_PAN', P.dbl.pan or 0.35)
  guard('VOX_DBL', 'eq', function() eq(tdbl, {{0, 260, -14}, {0, 800, -2, 1}, {0, 2800, -2, 1.2}, {0, 9000, 2.5}}); return 'ok' end)
  guard('VOX_DBL', 'comp', function() local c = comp(tdbl, -26, 4, 8, 100); return c and 'ok' or 'нет' end)
  guard('VOX_DBL', 'deess', function() return deess(tdbl, {f = 6200, th = -30, ratio = 4, max = 9}) end)
  send(tdbl, rev, (R.v_rev or -19) + 4); send(tdbl, dly, (R.v_dly or -9) - 3)
end

-- MASTER
local M = reaper.GetMasterTrack(0)
reaper.SetMediaTrackInfo_Value(M, 'D_VOL', 1)
guard('MASTER', 'eq', function() eq(M, {{0, 28, -6}, {0, 250, -0.8, 2}, {0, 3200, 0.4, 2}, {0, 12000, R.m_air or 1.2}}); return 'ok' end)
guard('MASTER', 'glue', function() local c = comp(M, P.master.glue_th or -16, R.m_ratio or 1.8, 28, 160); return c and 'ok' or 'нет' end)
if (R.m_sat or 0) > 0 then guard('MASTER', 'sat', function() return sat(M, R.m_sat) end) end
if (R.width or 0) ~= 0 then guard('MASTER', 'width', function() return width(M, R.width) end) end
guard('MASTER', 'trim', function()   -- запас громкости перед лимитером (две проходки: измеряем -> добавляем)
  local fx = addany(M, {'JS: utility/volume', 'JS: Volume Adjustment', 'JS: volume'})
  if fx then setv(M, fx, 'adjustment', MG); return 'ok:JS Volume' end
  reaper.SetMediaTrackInfo_Value(M, 'D_VOL', db(MG)); return 'master D_VOL'
end)
guard('MASTER', 'limiter', function()
  local fx = addany(M, {'JS: Master Limiter', 'JS: loser/master_limiter', 'JS: Master Limiter (loser)'})
  if fx then setv(M, fx, 'Threshold', P.master.lim_th or -1.2); setv(M, fx, 'Limit', P.master.ceil or -1.2); return 'ok:JS Master Limiter' end
  local l = addfx(M, 'ReaLimit (Cockos)'); if l then setv(M, l, 'Threshold', P.master.lim_th or -1.2); setv(M, l, 'Ceiling', P.master.ceil or -1.2); return 'fallback:ReaLimit' end
  return 'нет'
end)
guard('MASTER', 'ceiling', function()   -- страховка потолка после JS-лимитера
  local l = addfx(M, 'ReaLimit (Cockos)'); if not l then return 'нет' end
  setv(M, l, 'Threshold', P.master.ceil or -1.2); setv(M, l, 'Ceiling', P.master.ceil or -1.2); return 'ok:ReaLimit'
end)

-- рендер
reaper.GetSetProjectInfo(0, 'RENDER_SETTINGS', 0, true); reaper.GetSetProjectInfo(0, 'RENDER_BOUNDSFLAG', 0, true)
reaper.GetSetProjectInfo(0, 'RENDER_STARTPOS', 0, true); reaper.GetSetProjectInfo(0, 'RENDER_ENDPOS', P.total, true)
reaper.GetSetProjectInfo(0, 'RENDER_SRATE', 44100, true); reaper.GetSetProjectInfo(0, 'RENDER_CHANNELS', 2, true)
local dir, fn = P.out:match('^(.*)/([^/]+)%.wav$')
reaper.GetSetProjectInfo_String(0, 'RENDER_FILE', dir, true); reaper.GetSetProjectInfo_String(0, 'RENDER_PATTERN', fn, true)
reaper.GetSetProjectInfo_String(0, 'RENDER_FORMAT', 'ZXZhdxgAAQ==', true)   -- WAV 24 бит
reaper.Main_SaveProjectEx(0, dir .. '/' .. fn .. '.rpp', 0)
L('рендер микса…'); reaper.Main_OnCommand(42230, 0); L('микс готов')
if STEMS then   -- стемы (без мастер-цепочки): голос+возвраты, бит с дакингом
  local function setmute(tr, m) if tr then reaper.SetMediaTrackInfo_Value(tr, 'B_MUTE', m) end end
  for i = 0, reaper.TrackFX_GetCount(M) - 1 do reaper.TrackFX_SetEnabled(M, i, false) end   -- стемы без мастера (линейно: замер баланса голос/бит; уровень к миксу выравнивается в Python)
  setmute(tb, 1); reaper.GetSetProjectInfo_String(0, 'RENDER_PATTERN', fn .. '_vox', true); L('рендер стема голоса…'); reaper.Main_OnCommand(42230, 0); setmute(tb, 0)
  setmute(tv, 1); setmute(tdbl, 1); reaper.GetSetProjectInfo_String(0, 'RENDER_PATTERN', fn .. '_beat', true); L('рендер стема бита…'); reaper.Main_OnCommand(42230, 0)
end
L('РЕНДЕР ГОТОВ')
reaper.Main_OnCommand(40004, 0)
