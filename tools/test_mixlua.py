#!/usr/bin/env python3
"""Проверка server/reaper/mix.lua без Reaper: подставной API `reaper` (lupa), прогон всего сценария, разбор лога (FXCHAIN, автоматизация, рендеры).
python3 tools/test_mixlua.py [--missing 'Dragonfly,ts/ts_deess']   (нужен pip install lupa)"""
import os, sys, tempfile, json
from lupa import LuaRuntime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'server', 'daw'))
import reapermix
MOCK = r'''
local M = {}; local missing = MISSING; local calls = {}
local NAMES = {'Threshold','Ratio','Attack','Release','Wet','Dry','1: Length (time)','1: Feedback','freq-low shelf','gain-low shelf','bw-low shelf','freq-band 2','gain-band 2','bw-band 2','freq-band 3','gain-band 3','bw-band 3','freq-high shelf 4','gain-high shelf 4','bw-high shelf 4','Room size','Dampening','Adjustment (dB)','Limit (dB)','Dry Level','Early Level','Late Level','Size','Decay','Predelay','High Cut','Wet Level','Amount'}
local fxn = {}; local envs = {}
reaper = {}
function reaper.Main_OnCommand(c) calls[#calls+1] = 'cmd'..c end
function reaper.SetCurrentBPM() end
function reaper.InsertTrackAtIndex() end
local trs = {}; local ntr = 0
function reaper.InsertTrackAtIndex(i) ntr = ntr + 1; trs[i] = {n=0, name=''}; end
function reaper.GetTrack(_, i) return trs[i] end
function reaper.GetSetMediaTrackInfo_String(tr, k, v) if k == 'P_NAME' then tr.name = v end return true, v end
function reaper.SetMediaTrackInfo_Value() end
function reaper.GetMasterTrack() return {n=0, name='MASTER'} end
function reaper.TrackFX_AddByName(tr, nm) for m in missing:gmatch('[^,]+') do if nm:find(m, 1, true) then return -1 end end; tr.n = tr.n + 1; return tr.n - 1 end
function reaper.TrackFX_GetNumParams() return #NAMES end
function reaper.TrackFX_GetParamName(tr, fx, i) return true, NAMES[i + 1] end
function reaper.TrackFX_FormatParamValueNormalized(tr, fx, i, x) return true, string.format('%.2f', -60 + x * 66) end
local _pn = 0.5
function reaper.TrackFX_SetParamNormalized(tr, fx, i, x) _pn = x end
function reaper.TrackFX_GetParamNormalized() return _pn end
function reaper.TrackFX_GetParam() return _pn * 0.5 end
function reaper.TrackFX_SetParam() end
function reaper.TrackFX_GetFormattedParamValue() return true, '0.0' end
function reaper.TrackFX_GetCount(tr) return tr.n end
function reaper.TrackFX_Delete(tr) tr.n = tr.n - 1 end
function reaper.TrackFX_SetEnabled() end
function reaper.TrackFX_GetParamEx() return 0, 0, 1, 0.5 end
function reaper.GetFXEnvelope(tr, fx, pi, c) local e = {pts = 0}; envs[#envs+1] = e; return e end
function reaper.DeleteEnvelopePointRange() end
function reaper.InsertEnvelopePoint(e, t, v) e.pts = e.pts + 1; assert(t >= 0 and v >= 0 and v <= 1.0001, 'bad point '..t..' '..v) end
function reaper.Envelope_SortPoints() end
function reaper.PCM_Source_CreateFromFile(f) return {f = f} end
function reaper.GetMediaSourceLength() return 40.0 end
function reaper.AddMediaItemToTrack() return {} end
function reaper.SetMediaItemInfo_Value() end
function reaper.AddTakeToMediaItem() return {} end
function reaper.SetMediaItemTake_Source() end
function reaper.CreateTrackSend() return 0 end
function reaper.SetTrackSendInfo_Value() end
function reaper.GetSetProjectInfo() end
function reaper.GetSetProjectInfo_String() end
function reaper.Main_SaveProjectEx() end
function mock_summary() local t = {}; for i, e in ipairs(envs) do t[#t+1] = e.pts end; return table.concat(t, ',') end
'''
if __name__ == '__main__':
    miss = sys.argv[sys.argv.index('--missing') + 1] if '--missing' in sys.argv else ''
    d = tempfile.mkdtemp(); log = d + '/t.log'
    pts = [[round(i * .02, 3), min(1.0, abs(((i * .02) % 4) - 2) / 2)] for i in range(0, 1800)]
    cfg = dict(bpm=142, total=40, out=d + '/mix.wav', preset=dict(reapermix.PRESETS['dirty'], name='dirty'), beat=dict(file='b.wav', db=-3), vox=dict(file='v.wav', db=2, wet=False, th1=-24, th2=-28, dth=-40, pres=4, pres2=2.5, air=2.5),
               dbl=dict(file='d.wav', db=-8, pan=.3), duck=dict(depth=6, pts=pts, f1=1500, bw1=1, f2=3200, bw2=1, k1=.85, k2=.85), throw=[[0, -60], [5, -60], [5.02, -2], [6, -2], [6.3, -60], [40, -60]], master=dict(glue_th=-16, lim_th=-2.5, ceil=-1.2))
    open(d + '/p.lua', 'w').write('return ' + reapermix.lua_ser(cfg))
    os.environ.update(TS_PROJ=d + '/p.lua', TS_LOG=log, TS_STEMS='1', TS_MGAIN='2.5')
    lua = LuaRuntime(unpack_returned_tuples=True); lua.execute(MOCK.replace('MISSING', '"%s"' % miss)); lua.execute(open(os.path.join(ROOT, 'server', 'reaper', 'mix.lua')).read())
    t = open(log).read(); print(t[-1500:]); print('envelopes points:', lua.eval('mock_summary()'))
    assert 'РЕНДЕР ГОТОВ' in t and 'ошибка' not in t.split('РЕНДЕР')[0], 'есть ошибки'
    print('OK')
