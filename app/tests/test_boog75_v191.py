from boog75_usb import UsbTrace
from drivers.boog75 import rgb_packet

def test_trace_capacity_and_drop_count():
    trace=UsbTrace();packet=rgb_packet(0x19)
    for _ in range(20003):trace.record('TX',packet)
    result=trace.export()
    assert result['app']=='BOOG75 2.19.0-r140.1'
    assert len(result['frames'])==20000 and result['dropped']==3
    assert result['frames'][0]['seq']==4 and result['frames'][-1]['seq']==20003
