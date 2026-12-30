"""Persistence, firmware attribution and calibration cancellation, without USB."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from boog75_firmware import Firmware, SHARED
from test_boog75_update import bus, pad


def fail_replace(monkeypatch, path):
    replace = os.replace

    def save(src, dst):
        if Path(dst) == path:
            raise OSError('simulated full disk')
        return replace(src, dst)

    monkeypatch.setattr(os, 'replace', save)


@pytest.mark.parametrize('local', [False, True])
def test_distances_retry_does_not_rewrite_keyboard(pad, monkeypatch, local):
    a, dev = pad.api, pad.dev
    assert a.read()['ok']
    path = a._distances.path
    def saved():
        return bytes.fromhex(json.loads(path.read_text())['table'])[2]
    with monkeypatch.context() as m:
        fail_replace(m, path)
        result = a.apply([0], .7, None)
        assert result['ok'] and dev.raw[2] == a._distances.want[2] == 7 and saved() == 10
        assert result.get('warning') and a.safety_status()['table']['unsaved']
        n = len(dev.writes)
        assert a.retry_local_save().get('warning') and len(dev.writes) == n
    result = a.retry_local_save() if local else a.apply([0], .7, None)
    assert result['ok'] and not result.get('warning') and saved() == 7
    assert not a.safety_status()['table'].get('unsaved')
    assert not any(p[2] == 0x70 for p in dev.writes[n:])
    if local:
        assert len(dev.writes) == n


def test_firmware_retry_is_local(pad, monkeypatch):
    a = pad.api
    path = a._firmware.path
    n = len(pad.dev.writes)
    assert a.firmware_say('R139')['ok']
    with monkeypatch.context() as m:
        fail_replace(m, path)
        r = a.firmware_say('R140')
        assert r['ok'] and r['firmware']['name'] == 'R140' and Firmware(path).name == 'R139'
        assert r.get('warning') and r['firmware']['unsaved']
    assert not a.retry_local_save().get('warning')
    assert not a.update_status()['firmware'].get('unsaved')
    assert Firmware(path).name == 'R140' and len(pad.dev.writes) == n


def count(api):
    return api.typing_add(dict(chars=10, missed=0, wrong=0, extra=0, after=0, twice=0))['typing']


def test_silent_keyboard_has_no_invented_version(pad):
    a = pad.api
    a._firmware.pick('R140')
    assert a.update_snapshot()['snapshot']['firmware'] == 'unknown'
    assert a.update_status()['firmware']['source'] == 'unknown'
    assert count(a)['rows'][0]['name'] == 'unknown'
    assert a.firmware_say('R138')['firmware']['source'] == 'manual'
    assert a.update_snapshot()['snapshot']['firmware'] == 'R138'
    assert {r['name'] for r in count(a)['rows']} == {'unknown', 'R138'}


def test_snapshot_uses_reply_from_its_own_read(pad):
    a = pad.api
    pad.dev.firmware = 'R138'
    assert a.update_snapshot()['snapshot']['firmware'] == 'R138'
    assert a.update_status()['firmware']['source'] == 'device'
    assert count(a)['name'] == 'R138'
    pad.d.disconnect()
    pad.dev.firmware = 'R132'
    assert a.update_snapshot()['snapshot']['firmware'] == 'unknown'
    assert count(a)['name'] == 'unknown'
    assert {r['name'] for r in a.typing_stats()['typing']['rows']} == {'unknown', 'R138'}


def test_shared_reply_preserves_manual_choice_and_source(tmp_path):
    path = tmp_path / 'fw.json'
    f = Firmware(path)
    f.heard(139)
    assert f.name == SHARED and f.status()['source'] == 'device'


def test_reconnect_marks_saved_choice_as_uncertain(pad):
    a = pad.api
    assert a.read()['ok'] and a.firmware_say('R140')['ok']
    assert a.read()['ok'] and not a.update_status()['firmware'].get('uncertain')
    pad.d.disconnect()
    assert a.read()['ok']
    state = a.update_status()['firmware']
    assert state['name'] == 'R140' and state['uncertain']
    assert count(a)['name'] == 'unknown'
    assert a.firmware_say('R140')['ok'] and count(a)['name'] == 'R140'


def test_update_invalidates_choice(tmp_path):
    path = tmp_path / 'fw.json'
    f = Firmware(path)
    f.say('R140')
    f = Firmware(path)
    f.heard(139)
    assert f.name == 'R140' and f.status()['source'] == 'manual'
    f.updated()
    assert f.name == 'unknown'
    f.heard(139)
    assert f.name == SHARED and f.status()['source'] == 'device'


@pytest.mark.skipif(not shutil.which('node'), reason='Calibration UI needs Node.js')
@pytest.mark.parametrize('phase', ['start', 'between', 'sample', 'unmount', 'normal'])
def test_blur_cancels_once(phase):
    src = Path(__file__).parents[1] / 'ui/runtime_src/src/app.jsx'
    text = src.read_text(encoding='utf-8')
    start = text.index('function TravelCalibration(')
    component = text[start:text.index('  const msg=', start)]
    script = """
const assert=require('node:assert/strict'), phase=process.argv[2];
const calls=[], hooks=[], listeners=new Map(), document={hidden:false};
let timer, i, stage='loading', resume;
const window={addEventListener:(k,f)=>listeners.set(k,f),removeEventListener:k=>listeners.delete(k),
 pywebview:{api:{calibration:async action=>{
   calls.push(action);
   if(action===phase||phase==='unmount'&&action==='sample')await new Promise(r=>resume=r);
   return {stage:['start','sample'].includes(action)?'rest':'ready'};
 }}}};
const setTimeout=f=>timer=f,clearTimeout=f=>{if(f===timer)timer=null};
const React={
 useState:v=>[v.stage?{stage}:v,r=>{if(r.stage)stage=r.stage}],
 useRef:v=>hooks[i++]??={current:v},
 useEffect:(fn,deps)=>{const j=i++;if(hooks[j]&&!deps.length)return;
   hooks[j]?.cleanup?.();hooks[j]={cleanup:fn()};}
};
""" + component + """
  return run;
}
function render(){i=0;return TravelCalibration({lang:'en'})}
function blur(){listeners.get('blur')?.();listeners.get('blur')?.()}
async function test(){
  render();await Promise.resolve();
  let run=render(), started=run('start',1);
  if(phase==='start'){blur();resume()}
  await started;await Promise.resolve();render();
  if(phase==='between')blur();
  if(['sample','unmount','normal'].includes(phase)){
    timer();
    if(phase!=='normal'){
      blur();
      if(phase==='unmount')hooks.forEach(h=>h.cleanup?.());
      resume();
    }
  }
  await new Promise(r=>setImmediate(r));
  if(phase!=='unmount')render();
  const expected=['open','start'];
  if(['sample','unmount','normal'].includes(phase))expected.push('sample');
  if(phase!=='normal')expected.push('cancel');
  assert.deepEqual(calls,expected);
  assert.equal(!!timer,phase==='normal');
}
test().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run(['node', '-', phase], input=script.encode(), check=True, timeout=10)
