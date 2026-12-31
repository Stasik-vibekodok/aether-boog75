"""A06. Run the preview's actual connection handlers with deterministic timers."""
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.skipif(not shutil.which('node'), reason='UI handlers require Node.js')
@pytest.mark.parametrize('scenario', [
    'disconnect', 'manual', 'new_update', 'away', 'unmount', 'late_failure',
    'ordinary', 'success', 'next_update', 'disconnected_update',
])
def test_update_retry(scenario):
    src = Path(__file__).resolve().parents[1] / 'ui/runtime_src/src/app.jsx'
    text = src.read_text(encoding='utf-8')
    start = text.index('// A manual action', text.index('function Boog75Preview'))
    handlers = text[start:text.index('const toggle = i', start)]
    script = """
const assert = require('node:assert/strict');
const scenario = process.argv[2];
const refs = [], hooks = [], timers = [], calls = [];
let retryPending=false;
const setRetryPending=value=>{retryPending=value};
let slot, release, fail = scenario !== 'success';
const useRef = value => refs[slot++] ??= {current:value};
const useEffect = (effect, deps) => {
  const i = slot++, prev = hooks[i];
  if (prev && deps.every((v,j) => v === prev.deps[j])) return;
  prev?.cleanup?.();
  hooks[i] = {deps, cleanup:effect()};
};
const setTimeout = (run, delay) => {
  assert.equal(delay,3000);
  const timer = {run, cancelled:false};
  timers.push(timer);
  return timer;
};
const clearTimeout = timer => {if(timer)timer.cancelled=true};
const noop = () => {}, setInterval = noop, clearInterval = noop;
const setConnected=noop, setActiveProfile=noop, forget=noop, setStatus=noop, setDepthPaused=noop;
const autoConnect=false, autoCancelled={current:false};
async function invoke(name){
  calls.push(name);
  if(name==='read' && fail){
    fail=false;
    if(scenario==='late_failure')await new Promise(resolve=>{release=resolve});
    return false;
  }
  return true;
}
function render(count,state=null){
  slot=0;
  const update={times:count,state};
""" + handlers + """
  return call;
}
async function check(){
  render(0);
  const call=render(1);
  await Promise.resolve();
  assert.deepEqual(calls,['read']);
  if(scenario==='success')return assert.equal(timers.length,0);
  if(scenario==='late_failure'){
    render(2,'away');
    release();
    await Promise.resolve();await Promise.resolve();
    return assert.equal(timers.length,0);
  }
  assert.equal(timers.length,1);
  assert.equal(retryPending,true);
  const old=timers[0];
  if(scenario==='ordinary'){
    assert.equal(old.cancelled,false);
    old.run();
    assert.equal(retryPending,false);
    return assert.deepEqual(calls,['read','read']);
  }
  if(scenario==='manual'||scenario==='disconnect'||scenario==='next_update')await call('read');
  if(scenario==='disconnect'||scenario==='disconnected_update')await call('disconnect');
  if(scenario==='away')render(1,'away');
  if(scenario==='new_update')render(2);
  if(scenario==='unmount')hooks.forEach(h=>h.cleanup?.());
  const before=calls.slice();
  old.run(); // A callback already queued must be harmless even after clearTimeout.
  assert.deepEqual(calls,before);
  assert.equal(old.cancelled,true);
  assert.equal(retryPending,false);
  if(scenario==='disconnected_update'){
    render(0); render(2); render(2,'away'); render(3);
    assert.deepEqual(calls,before);
    await call('read');render(4);
    assert.deepEqual(calls.slice(before.length),['read','read']);
  }
  if(scenario==='next_update'){
    fail=true;
    render(2,'away');render(3);
    await Promise.resolve();
    assert.equal(timers.length,2);
    timers[1].run();
    assert.deepEqual(calls.slice(before.length),['read','read']);
  }
}
check().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run(['node', '-', scenario], input=script.encode(), check=True, timeout=10)
