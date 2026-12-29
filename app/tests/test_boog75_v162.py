"""The experiments of the time when this program was made are out of it since 2.14.0 (the owner, 26.12.2026), the log of USB stays."""
import importlib.util
import json
import pytest
from boog75_web import Boog75Api
from test_boog75_v161 import rig


def test_the_window_cannot_ask_for_an_experiment():
    for name in ('dks_lab_catalog','bindings_lab_apply','dks_lab_passive','ack_format_check','research_inventory','import_snapshot'): assert not hasattr(Boog75Api,name),name
    for name in ('boog75_dks_lab','boog75_research','boog75_snapshot'): assert importlib.util.find_spec(name) is None,name


def test_the_log_of_usb(rig):
    f,d,a,b=rig;doc=json.loads(a.usb_trace_report()['usb_text']);assert doc['app']=='BOOG75 2.19.0-r140.1' and not f.writes
    assert not {'ack_probe','lab_samples'}&set(doc)


@pytest.mark.parametrize('method',['lab_apply','ack_probe'])
def test_no_write_is_left_without_a_button(rig,method): assert not hasattr(rig[3],method)
