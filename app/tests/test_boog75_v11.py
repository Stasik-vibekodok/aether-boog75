import pytest
from test_boog75_v9 import trace_frame
from tools.boog75_analyze_trace import analyze

def test_trace_stage_and_actions():
    f=trace_frame(0x60);f['stage']='dks-set'
    doc=dict(schema=1,device='36B5:2F8F',dropped=0,frames=[f])
    r=analyze(doc);assert r['stages']=={'dks-set':1} and len(r['observations'][0]['action_groups'])==4
    f['stage']='invalid'
    with pytest.raises(ValueError): analyze(doc)
