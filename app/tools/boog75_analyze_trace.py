"""Offline WebHID trace inspection: no HID libraries or device operations."""
import argparse
import json
import re
from pathlib import Path
from collections import Counter

def analyze(doc):
    if not isinstance(doc,dict) or doc.get('schema')!=1 or doc.get('device')!='36B5:2F8F': raise ValueError('Unsupported trace format/device')
    frames=doc.get('frames'); dropped=doc.get('dropped')
    if not isinstance(frames,list) or len(frames)>512 or type(dropped) is not int or dropped<0: raise ValueError('Invalid trace length')
    counts=Counter(); stages=Counter(); observations=[]; bad=[]
    allowed_stages={'startup','idle','travel','socd-set','socd-clear','rs-set','rs-clear','dks-set','dks-clear','mt-set','mt-clear','toggle-set','toggle-clear'}
    for i,f in enumerate(frames):
        if not isinstance(f,dict) or f.get('direction') not in ('TX','RX') or type(f.get('reportId')) is not int or f['reportId']!=0 or not isinstance(f.get('hex'),str) or not re.fullmatch(r'[0-9a-fA-F]{2}( [0-9a-fA-F]{2}){63}',f['hex']): raise ValueError(f'Invalid frame {i}')
        p=bytes.fromhex(f['hex']); direction=f['direction']; cmd=p[1]
        if p[0]!=0 or cmd not in (2,0x34,0x60,0x75,0x5a,0x5b,0x70) or (direction=='TX' and cmd==0x60 and p[5]!=4): raise ValueError(f'Unexpected command at frame {i}')
        stage=f.get('stage','startup')
        if not isinstance(stage,str) or stage not in allowed_stages or (cmd==0x70 and not stage.startswith('toggle-')): raise ValueError(f'Invalid stage at frame {i}')
        counts[f'{direction} 0x{cmd:02X}']+=1
        stages[stage]+=1
        if sum(p)%256!=0x55: bad.append(i); continue
        if direction=='TX' and cmd==0x34:
            observations.append(dict(frame=i,command='0x34',subtype=p[7],flags=p[9],indices=list(p[10:12]),both_ff=p[10:12]==b'\xff\xff',stage=stage))
        if direction=='TX' and cmd==0x60:
            observations.append(dict(frame=i,command='0x60',subtype=p[5],slot=p[6],mode=p[7],stage=stage,threshold_bytes=list(p[8:12]),action_groups=[list(p[j:j+4]) for j in (12,16,20,24)]))
        if direction=='RX' and cmd in (0x34,0x60,0x75,0x5a,0x70):
            info=dict(frame=i,command=f'0x{cmd:02X}',direction='RX',status_byte=p[2],length_byte=p[3],stage=stage)
            if p[3]==4:
                info.update(payload_hex=p[4:8].hex(' '),possible_change_counter=int.from_bytes(p[4:8],'little'))
            observations.append(info)
    return dict(frames=len(frames),dropped=dropped,counts=dict(counts),stages=dict(stages),checksum_mismatches=bad,observations=observations,warning='Observed bytes only. No hardware state or reversibility inferred. Never replay this trace.')

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('trace',type=Path); args=p.parse_args()
    if args.trace.stat().st_size>262144: p.error('Trace exceeds 256 KiB')
    try: print(json.dumps(analyze(json.loads(args.trace.read_text(encoding='utf-8-sig'))),indent=2))
    except (ValueError,OSError) as e: p.error(str(e))
if __name__=='__main__': main()
