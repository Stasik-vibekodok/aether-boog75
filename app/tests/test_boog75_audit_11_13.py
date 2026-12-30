"""Regression checks for depth polling, localized distances and shareable diagnostics."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from drivers.boog75 import raw_mm
from test_boog75_v4 import setup


SRC = Path(__file__).parents[1] / 'ui/runtime_src/src'


def run_js(code):
    if not shutil.which('node'):
        pytest.skip('UI handlers require Node.js')
    subprocess.run(['node', '-'], input=code.encode(), check=True, timeout=10)


@pytest.mark.parametrize('live', [False, True])
@pytest.mark.parametrize('reject', [False, True])
def test_depth_stops_showing_last_sample_and_recovers(live, reject):
    file = 'app.jsx' if live else 'components/boog75-depth.jsx'
    src = (SRC / file).read_text(encoding='utf-8')
    component = src.index('function Boog75Live(' if live else 'function Boog75Depth(')
    start = src.index('useEffect(()=>{', component)
    end = src.index('if(depthPaused)return <' if live else 'if(paused)return <', start)
    run_js("""
const assert=require('node:assert/strict'), on=true, api=true, depthPaused=false;
const paused=LIVE?{current:false}:false, document={hidden:false}, problems={link:true};
let cleanup, depths, acts={on:[],keys:true}, most=[0], error, timers=[], n=0;
const setTimeout=(fn,ms)=>{timers.push({fn,ms});return fn};
const clearTimeout=fn=>{timers=timers.filter(t=>t.fn!==fn)};
const useEffect=fn=>{cleanup=fn()}, tx=s=>s;
const setDepths=f=>depths=typeof f==='function'?f(depths):f;
const setMost=f=>most=f(most), setActs=f=>acts=typeof f==='function'?f(acts):f;
const setError=s=>error=s, setProblem=setError;
const window={pywebview:{api:{key_depth:async()=>{
  n++;
  if(n===2){if(REJECT)throw Error('bridge');return {ok:false,kind:'link'}}
  return {ok:true,depths:[n===1?12:4],on:[0],keys:true,last:{n}};
}}}};
""".replace('LIVE', json.dumps(live)).replace('REJECT', json.dumps(reject)) + src[start:end] + """
async function check(){
  await Promise.resolve();
  assert.deepEqual(depths,[12]);
  assert.equal(timers.length,1);
  await timers.shift().fn();
  assert.ok(error);
  assert.equal(depths,null);
  assert.deepEqual(acts?.on||[],[]);
  assert.equal(timers.length,1);
  assert.equal(timers[0].ms,1000);
  await timers.shift().fn();
  assert.ok(!error);
  assert.deepEqual(depths,[4]);
  if(typeof paused==='boolean')assert.deepEqual(most,[12]);
  assert.equal(timers.length,1);
  cleanup();
  assert.equal(timers.length,0);
}
check().catch(e=>{console.error(e);process.exitCode=1});
""")


@pytest.mark.parametrize('split', [True, False])
def test_distance_input_normalizes_before_validation(split):
    src = (SRC / 'app.jsx').read_text(encoding='utf-8')
    start = src.index('const valid = v =>', src.index('function Boog75Preview'))
    valid = src[start:src.index('const editable', start)]
    start = src.index('const setDistance=', start)
    edit = src[start:src.index('const distance=', start)]
    run_js("""
const assert=require('node:assert/strict'), split=SPLIT, fixed=false;
let make, release;
const setMake=v=>make=v, setRelease=v=>release=v, setWriteMake=()=>{}, setWriteRelease=()=>{};
const setConfirm=()=>{}, setStagedPreset=()=>{};
""".replace('SPLIT', json.dumps(split)) + valid + edit + """
for(const v of ['0.7','0,7','4,0','0,1','1']){
  setDistance(setMake,v);
  assert.ok(valid(make));
  assert.equal(make,v.replace(',','.'));
  if(!split)assert.equal(release,make);
}
for(const v of ['0,15','0.15','0,,7','0,7.0','07','1e0','0 7','4,1','0,0','-1','']){
  setDistance(setRelease,v);
  assert.ok(!valid(release),v);
}
""")


@pytest.mark.parametrize('value', ['0,7', '0.7', '4,0', '0,1'])
def test_distance_tenths(value):
    assert raw_mm(value) == {'0,7': 7, '0.7': 7, '4,0': 40, '0,1': 1}[value]


@pytest.mark.parametrize('value', ['0,15', '0,7.0', '0,,7', '1,000', '1,2e0', '4,1'])
def test_ambiguous_or_fractional_tenths_rejected(value):
    with pytest.raises(ValueError):
        raw_mm(value)


@pytest.mark.parametrize('path', [
    r'C:\Users\Example Person\Private\journal.json', 'D:/Users/Example Person/file.txt',
    r'\\server\share\Example Person\log', '/home/Example Person/log', 'file:///C:/Example Person/log',
])
def test_paths_in_reports_and_errors(setup, monkeypatch, path, tmp_path):
    dev, driver, api = setup
    driver.usb_trace.event('apply', f'failed to save "{path}"')
    driver.usb_trace.event('plain', 'read timeout')
    driver.write_lock_reason = f'backup: {path}'
    nested = {'list': [path, {'message': f'error: {path}', 'count': 4}], path: 'private key'}
    monkeypatch.setattr('boog75_web.FullProfiles.status', lambda self: nested)
    usb = api.usb_trace_report()
    assert usb['ok'] and not dev.writes
    assert Path(usb['usb_path']).is_file()
    assert 'Example Person' not in usb['usb_text'] and tmp_path.name not in usb['usb_text']
    doc = json.loads(usb['usb_text'])
    assert 'journal' not in doc['bindings']
    assert doc['profile_recovery']['list'][1]['count'] == 4
    assert doc['events'][-1]['error'] == 'read timeout' and path in driver.usb_trace.export()['events'][0]['error']
    assert 'Example Person' not in Path(usb['usb_path']).read_text()
    assert path in nested['list'][0]

    def fail():
        raise IOError(f'cannot open {path}')

    monkeypatch.setattr(driver, 'read_keymap', fail)
    snapshot = api.diagnostic_snapshot()
    assert snapshot['ok'] and not snapshot['diagnostic_complete']
    assert Path(snapshot['usb_path']).is_file()
    text = snapshot['diagnostic_text']
    assert 'Example Person' not in text and tmp_path.name not in text
    doc = json.loads(text)
    assert 'usb_trace_path' not in doc and doc['reads']['keymap']['error']
    assert len(doc['reads']['trigger_table']['data']) == 81
