"""Local performance profiles; no device profile-slot commands."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from drivers.boog75 import validate, validate_rgb, NORMAL_MODES, validate_trigger_record
from boog75_full_profiles import atomic, parse, validate_state, MAX_BYTES
from boog75_profile_pc import clean

META=('schema','device','name')
def hardware(data): return {k:v for k,v in data.items() if k not in (*META,'pc')}

class Profiles:
    def __init__(self, folder=None):
        self.folder=Path(folder) if folder is not None else Path.home()/'BOOG75-profiles'
    def path(self,name):
        if not isinstance(name,str) or not name.strip() or name!=name.strip() or len(name)>60 or any(ord(c)<32 for c in name):
            raise ValueError('Profile name must be 1–60 printable characters')
        return self.folder/(hashlib.sha256(name.encode()).hexdigest()+'.json')
    def save(self,name,raw,rgb=None):
        path=self.path(name); validate(raw);
        if rgb is not None: validate_rgb(rgb)
        self.folder.mkdir(parents=True,exist_ok=True)
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.folder,delete=False) as f:
                tmp=f.name
                data=dict(schema=1 if rgb is None else 2,device='36B5:2F8F',name=name,table=raw.hex())
                if rgb is not None: data['rgb']=rgb.hex()
                json.dump(data,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,path)
        finally:
            if tmp and os.path.exists(tmp): os.unlink(tmp)
    def save_full(self,name,state,pc=None):
        """3: settings of the keyboard only, as up to 2.9.1, whose programs do not list a 4. 4: with `pc`, see boog75_profile_pc.py."""
        path=self.path(name);state=validate_state(state)
        atomic(path,dict(schema=3 if pc is None else 4,device='36B5:2F8F',name=name,**state,**({} if pc is None else {'pc':clean(pc)})))
    def document(self,name):
        p=self.path(name)
        if p.stat().st_size>MAX_BYTES:raise ValueError('Profile too large')
        data=parse(p.read_text(encoding='utf-8'))
        if not isinstance(data,dict) or data.get('device')!='36B5:2F8F' or data.get('name')!=name:raise ValueError('Invalid profile metadata')
        if data.get('schema') in (3,4):
            validate_state(hardware(data))
            if ('pc' in data)!=(data['schema']==4):raise ValueError('Invalid full profile fields')
            if 'pc' in data:clean(data['pc'])
        else:self.load_combined(name)
        return data
    def full(self,name):
        return self.full_parts(name)[0]
    def full_parts(self,name):
        """Keep the keyboard and PC settings from the same validated document."""
        data=self.document(name)
        if data['schema'] not in (3,4):raise ValueError('Not a full profile')
        return hardware(data),clean(data['pc']) if 'pc' in data else None
    def pc(self,name):
        """The part that lives on the PC, None in a profile of 2.9.1 and older."""
        data=self.document(name)
        return clean(data['pc']) if 'pc' in data else None
    def copy_profile(self,name,new,rename=False):
        data=self.document(name);p=self.path(new)
        if p.exists():raise ValueError('Profile name already exists')
        data['name']=new;atomic(p,data)
        if rename:self.path(name).unlink()
    def delete(self,name):
        self.document(name);self.path(name).unlink()
    def load(self,name):
        return self.load_combined(name)[0]
    def load_combined(self,name):
        p=self.path(name)
        if p.stat().st_size>8192: raise ValueError('Profile too large')
        data=json.loads(p.read_text(encoding='utf-8'))
        if data.get('schema') not in (1,2) or data.get('device')!='36B5:2F8F' or data.get('name')!=name: raise ValueError('Invalid profile metadata')
        return validate(bytes.fromhex(data['table'])), (validate_rgb(bytes.fromhex(data['rgb'])) if data['schema']==2 else None)
    def names(self):
        result=[]
        for p in self.folder.glob('*.json'):
            try:
                if p.stat().st_size>MAX_BYTES: continue
                name=json.loads(p.read_text(encoding='utf-8'))['name']
                if p==self.path(name): self.document(name); result.append(name)
            except (ValueError,TypeError,KeyError,OSError,AttributeError): continue
        return sorted(result,key=str.casefold)

    def details(self):
        return [({'name':n,'rgb':'rgb' in d}|({'full':True,'whole':'pc' in d,'bindings':len(d['bindings']),'off':len(d.get('pc',{}).get('off',()))} if d['schema'] in (3,4) else {})) for n in self.names() for d in [self.document(n)]]

    def export_text(self,name):
        return json.dumps(self.document(name),ensure_ascii=False,indent=2)

    def import_text(self,text):
        """Import local profile only. Never overwrite or touch HID."""
        data=parse(text)
        if isinstance(data,dict) and type(data.get('schema')) is int and data['schema'] in (3,4):
            if data.get('device')!='36B5:2F8F':raise ValueError('Unsupported device')
            name=data['name'];p=self.path(name)
            if p.exists():raise ValueError('Profile name already exists')
            if ('pc' in data)!=(data['schema']==4):raise ValueError('Invalid full profile fields')
            self.save_full(name,hardware(data),data.get('pc'));return name
        if not isinstance(text,str) or len(text)>8192 or len(text.encode('utf-8'))>8192:
            raise ValueError('Profile must be JSON under 8 KiB')
        def unique(pairs):
            result={}
            for k,v in pairs:
                if k in result: raise ValueError('Duplicate JSON field')
                result[k]=v
            return result
        data=json.loads(text,object_pairs_hook=unique)
        if not isinstance(data,dict) or type(data.get('schema')) is not int or data['schema'] not in (1,2) or data.get('device')!='36B5:2F8F':
            raise ValueError('Unsupported profile schema or device')
        expected={'schema','device','name','table'}|({'rgb'} if data['schema']==2 else set())
        if set(data)!=expected: raise ValueError('Unexpected or missing profile fields')
        name=data['name']; path=self.path(name)
        if path.exists(): raise ValueError('Profile name already exists; choose another name in JSON before importing')
        import re
        def unhex(value,size):
            if not isinstance(value,str) or not re.fullmatch(r'[0-9a-fA-F]{'+str(size*2)+'}',value):
                raise ValueError('Invalid profile hex payload')
            return bytes.fromhex(value)
        raw=validate(unhex(data['table'],324))
        for i in range(81):
            if raw[4*i+1] in NORMAL_MODES: validate_trigger_record(*raw[4*i+1:4*i+4])
        rgb=validate_rgb(unhex(data['rgb'],26)) if data['schema']==2 else None
        self.save(name,raw,rgb)
        return name
