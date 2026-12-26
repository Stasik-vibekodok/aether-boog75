"""Guard unverified trigger modes, not a claim about their firmware semantics."""
import pytest
from drivers.boog75 import edit_table
from test_boog75_preview import ORIGINAL

@pytest.mark.parametrize('mode',[0,3,4,5,6,255])
def test_unknown_mode_stays_read_only(mode):
    raw=bytearray(ORIGINAL); raw[32*4+1]=mode
    with pytest.raises(IOError): edit_table(bytes(raw),[32],1.0,0.2)
    changed=edit_table(bytes(raw),[33],1.5,0.2)
    assert changed[32*4:33*4]==raw[32*4:33*4]
    assert {i for i,(a,b) in enumerate(zip(raw,changed)) if a!=b}=={33*4+2,33*4+3}
