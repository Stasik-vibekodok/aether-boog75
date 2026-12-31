"""Restricted BOOG75 entry point using Aether's bundled offline React UI."""
import base64
import io
import os
import threading
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import boards
from aula_device import AulaDevice
from drivers import get_driver
from boog75_profiles import Profiles
from boog75_points import Points
from boog75_distances import Distances
from boog75_firmware import Firmware, Snapshot, check_file
from boog75_lonely import Lonely
from boog75_macros import Macros, SIGNS
from boog75_once import OnePerPc
from boog75_typing import Typing
from boog75_screen import Desktop
from boog75_update import Updates, usb_ids
from boog75_full_profiles import FullProfiles
import boog75_profile_pc as profile_pc
from boog75_socd import SocdController, ELIGIBLE, PLAIN_CODES
from boog75_dks import DksController, TARGETS
from boog75_extra import ExtraController, IDLE
from boog75_bindings import Bindings, BindingsDiffer, indices as binding_keys
from boog75_codes import ADVANCED, LOST, NAMES, options as key_options
from boog75_layers import Layers
from boog75_usb import shareable, slot_read_preview
from drivers.boog75 import can_remap
from boog75_light import LightService, LayerArt, DEPTH, REACTIVE, background, caps_lock, check_mix, depth_demo, from_base, lit, mix_demo, reactive_demo, scaled, turn
import boog75_tray
from boog75_sight import Sight

VERSION = '2.19.4'
log = logging.getLogger('aether.boog75')

ROOT = Path(__file__).resolve().parent

class ManagedBindingsBlocked(IOError):
    pass

class Boog75Api:
    def __init__(self, driver=None):
        self._lock = threading.RLock()
        self._profiles = Profiles()
        profile = boards.load_registry().by_ids(0x36B5, 0x2F8F)
        if profile is None and driver is None: raise RuntimeError("BOOG75 registry entry missing")
        # Underscore everywhere: pywebview publishes public attributes to the page, with everything inside them.
        self._driver = driver if driver is not None else get_driver(profile, AulaDevice(profile))
        # What is connected is asked from Windows only for the real keyboard.
        self._updates = self._driver._updates = Updates(usb_ids if driver is None else None)
        # The same for the colours of the screen and the state of Caps Lock.
        self._light = LightService(self._driver, self._lock, screen=Desktop if driver is None else None, **({'caps': caps_lock} if driver is None else {}))
        self._points = Points(self._driver, self._lock, streaming=lambda: self._light.session is not None)
        from boog75_calibration import Calibration
        self._cal = Calibration(self._points)
        self._points.calibration_poll = self._cal.poll
        self._distances = Distances(self._driver)
        self._layers = Layers(self._driver)
        self._firmware = Firmware()
        self._typing = Typing()
        self._lonely = Lonely(self._light)
        self._macros = Macros(self._light)
        self._updates.on_change, self._updates.on_done = self._keyboard_away, self._keyboard_updated
        self._layout = json.loads((ROOT / 'ui/layouts/boog75.json').read_text(encoding='utf-8'))['keys']
        # The names of the maker leave out what is what: 96 is just "0" there, and 42, Print Screen, is "Print".
        self._key_names = {**json.loads((ROOT / 'ui/layouts/boog75-vk.json').read_text(encoding='utf-8')), **{str(c): n[0] for c, n in NAMES.items()}}

    # Own depth of the first press, in tenths of a millimetre. Kept in keyboard RAM only.
    def _points_call(self, method, *args):
        with self._lock:
            try:
                r = getattr(self._points, method)(*args)
                if method != 'set_auto': self._heard()      # that one sends nothing, so the number may be of an earlier firmware
                return {'ok': True, 'points': r, **self._save_warning()}
            except Exception as e:
                log.warning('own points: %s', e)
                return {'ok': False, 'error': str(e)}

    def _heard(self):
        self._firmware.connected(self._driver._connection_token())
        if self._points.number: self._firmware.heard(self._points.number)

    def calibration(self, action, key=None, auto=False):
        if action not in ('open', 'start', 'sample', 'save', 'reset', 'cancel'):
            return {'stage': 'error'}
        result = self._cal.run(action, key, auto)
        result['names'] = [k['name'] for k in sorted(self._layout, key=lambda k: int(k['index']))]
        return result

    def points_read(self): return self._points_call('read')
    def points_set(self, indices, value): return self._points_call('set', indices, value)
    def fine_set(self, settings): return self._points_call('set_fine', settings)
    def crt_set(self, indices, on): return self._points_call('set_continuous', indices, on)
    def points_auto(self, on):
        r = self._points_call('set_auto', on)
        return {'ok': True, 'auto': r['points']} if r['ok'] else r

    def points_recover_file(self, confirmed):
        with self._lock:
            try:
                return {'ok': True, 'backup': self._points.recover_file(confirmed)}
            except (ValueError, OSError) as e:
                return {'ok': False, 'error': str(e)}

    # Effects. No self._lock here: the service takes it itself, and status must
    # stay readable while a long settings operation is running.
    def light_status(self, lang=None):
        try:
            if lang is not None and lang != self._light.prefs.data['lang']: self._light.set(lang=lang)
            return {'ok': True, 'light': {**self._light.status(), 'autostart': boog75_tray.get_autostart()}}
        except Exception as e: return {'ok': False, 'error': str(e)}

    def light_preview(self, scene, level):
        # Same renderer as the keyboard stream, so the picture cannot differ.
        try:
            d = self._light.prefs.data
            art = LayerArt(d['speed'], d['paint'], d['pace'], d['tune'], d['mask'], d['gains'], d['orbits'], d['based'], d['donors'])
            if isinstance(scene, list) or art.mask:
                scene = scene if isinstance(scene, list) else [scene]
                if len(check_mix(scene)) > 1 or art.mask:
                    return {'ok': True, 'step': 75, 'frames': [f.hex() for f in mix_demo(scene, art, level)]}
                scene = scene[0]
            if lit(scene, art) or from_base(scene, (scene,), art):
                return {'ok': True, 'step': 75, 'frames': [f.hex() for f in mix_demo([scene], art, level)]}
            gain = art.gains.get(scene, 1)
            if scene in DEPTH:
                return {'ok': True, 'step': 75, 'frames': [scaled(f, gain).hex() for f in depth_demo(scene, art, level)]}
            if scene in REACTIVE:
                return {'ok': True, 'step': 75, 'frames': [scaled(f, gain).hex() for f in reactive_demo(scene, art, level)]}
            whole = turn(scene, art)
            whole = whole if whole <= 480 else 240      # the stars repeat after minutes, the window needs only a part of it
            return {'ok': True, 'step': 75, 'frames': [scaled(background(scene, art, n, level), gain).hex() for n in range(whole)]}
        except (ValueError, KeyError): return {'ok': False, 'error': 'Invalid effect'}

    def light_frame(self, after=0):
        # What the keyboard itself shows now. Waits for a frame newer than `after`, sends nothing.
        now = self._light.shown(after)
        if now is None: return {'ok': True, 'live': False}
        return {'ok': True, 'live': True, 'number': now[0], 'frame': now[1].hex(), 'scenes': list(now[2])}

    def light_set(self, changes):
        try:
            if not isinstance(changes, dict) or not changes or set(changes)-{'enabled','scene','scenes','level','sleep','speed','paint','pace','tune','mask','gains','areas','orbits','based','donors','caps'}:
                raise ValueError('Invalid effect change')
            self._light.set(**changes)
            return self.light_status()
        except Exception as e: return {'ok': False, 'error': str(e)}

    def light_screen(self, delay=5):
        # One picture of the main screen, on which the areas are chosen. It goes to our own page and is not written anywhere.
        try:
            if delay not in (0, 5): raise ValueError('Invalid delay')
            got = self._light.screen.picture(delay)
            if got is None: return {'ok': False, 'error': 'No picture of the screen'}
            from PIL import Image
            w, h, row, dots = got
            out = io.BytesIO(); Image.frombuffer('RGB', (w, h), dots, 'raw', 'BGRX', row, 1).save(out, 'JPEG', quality=90, subsampling=0)     # the colour of every dot is its own
            return {'ok': True, 'width': w, 'height': h, 'picture': 'data:image/jpeg;base64,'+base64.b64encode(out.getvalue()).decode()}
        except Exception as e: return {'ok': False, 'error': str(e)}

    def key_depth(self):
        # Only while the depth screen is open. Nothing is stored or logged.
        try: return {'ok': True, 'depths': self._light.watch_depth(), **self._light.watch_acts()}
        except Exception as e: return {'ok': False, 'error': str(e), 'kind': getattr(e, 'kind', 'offline')}

    def first_press(self):
        # Is firmware R134 or newer careful after a pause just now? From the time of the last key, the keyboard is not asked.
        try: return {'ok': True, 'careful': self._light.keys.careful()}
        except Exception as e: return {'ok': False, 'error': str(e)}

    def caps_lock(self):
        # Only the state in Windows, for the sign at the top of the window. No keyboard and no key events.
        try: return {'ok': True, 'on': bool(self._light.caps())}
        except Exception as e: return {'ok': False, 'error': str(e)}

    def light_autostart(self, on):
        try:
            boog75_tray.set_autostart(on is True)
            self._light._notify()       # the check mark in the menu of the tray icon
            return self.light_status()
        except Exception as e: return {'ok': False, 'error': str(e)}

    def safety_status(self):
        # Local state only; never opens HID or sends a request.
        with self._lock:
            table = self._distances.report()
            if self._firmware.note(getattr(self._driver, 'table_seen', None), table['reset']): self._layers.was_reset()       # Fn + Esc for five seconds
            return {'ok':True, **self._driver.safety_status(), 'table':table, 'update':self._updates.status(), 'firmware':self._firmware.status(),
                    'points_damaged':self._points.damaged, 'points_refresh':self._points.cached(),
                    'points_unsaved':self._points.unsaved, 'points_incomplete':self._points.incomplete}

    def _back(self, name, work):
        """Something the keyboard has lost goes back. Only after a click in the window."""
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                FullProfiles(self._driver).guard()
                self._driver.connect()
                return {'ok': True, **(work() or {})}
            except (ManagedBindingsBlocked, BindingsDiffer) as e:
                self._driver.usb_trace.event(name,str(e))
                return {'ok':False,'error':str(e),'local_guard':True}
            except Exception as e:
                self._driver.usb_trace.event(name,str(e))
                return {'ok':False,'error':str(e)}
            finally: self._save_usb_trace()

    def _beside(self):
        """The journal of Advanced Keys if it still has any, without those that a reset has removed."""
        b = Bindings(self._driver); state = b.status() if b.path.exists() else None
        if not state or not state['records'] or state['pending']: return None
        b.forget_gone()
        return b if b.status()['records'] else None

    def _table_back(self, wish):
        """The ordinary keys of the table as `wish(table)` has them, beside a pair or other Advanced Keys too."""
        b = self._beside()
        if b: return {**b.table_back(wish), **(dict(forgotten=b.forgotten) if b.forgotten else {})}
        self._guard_dks()
        with self._driver.transaction():
            return self._driver.restore_combined(wish(self._driver._read_table()))

    def distances_restore(self):
        """Press and Release that the keyboard has lost, as they were set."""
        return self._back('distances_restore', lambda: self._table_back(self._distances.back))

    # ---- firmware update: Aether steps aside and never starts one (boog75_update.py, boog75_firmware.py)
    def _snapshot(self): return Snapshot(self._driver, self._points, layers=self._layers)

    def _keyboard_away(self, why):
        # From the thread that looks for the keyboard. An old handle must not outlive the device.
        self._light.away(why)
        if why:
            with self._lock, self._driver.transaction():
                if self._driver.is_open(): self._driver.disconnect()

    def _keyboard_updated(self):
        with self._lock:
            self._firmware.updated(); self._layers.was_reset()
            try: Bindings(self._driver).doubt_pair()
            except Exception as e: log.warning('advanced keys: %s', e)
        self._light.updated()

    def update_status(self):
        with self._lock:
            return {'ok':True, 'update':self._updates.status(), 'firmware':self._firmware.status(), 'snapshot':self._snapshot().summary(), 'program':VERSION}

    def update_file(self, name, data):
        """Only the fingerprint of the chosen file. It is not kept, sent or installed."""
        try: file = check_file(name, data)
        except ValueError: return {'ok':False,'error':'This is no firmware file'}
        with self._lock:
            if file['name'] and not file['stop']: self._firmware.pick(file['name'])
        return {'ok':True,'file':file}

    def _take_snapshot(self):
        # A snapshot of a reset keyboard would take the place of the good one.
        s = self._snapshot(); self._driver.connect()
        if s.load() is not None:
            self._driver.read_make_break()
            if self._distances.report()['reset']: raise IOError('Press and Release are reset now. Put them back or leave them, then take a snapshot.')
        s.take(VERSION, self._firmware)

    def update_snapshot(self):
        with self._lock:
            try: self._take_snapshot()
            except Exception as e: return {'ok':False,'error':str(e)}
            return self.update_status()

    def update_prepare(self):
        """After a click: snapshot, the light goes back, USB is closed, and nothing touches the keyboard until it was updated or `update_release`."""
        with self._lock:
            try:
                if self._driver.rgb_write_fault: self._light.let_go()       # nothing can be read for sure, but stepping aside is always allowed
                else: self._take_snapshot()
                self._light.let_go()
                self._updates.hold()
                with self._driver.transaction(): self._driver.disconnect()
                return self.update_status()
            except Exception as e: return {'ok':False,'error':str(e)}

    def update_release(self):
        with self._lock:
            self._updates.release()
            return self.update_status()

    def update_compare(self):
        with self._lock:
            try:
                self._driver.connect(); s = self._snapshot()
                Bindings(self._driver).forget_gone()
                changes = s.compare(); self._heard()
                macros = {m['sign']: m['name'] for m in self._macros.status()['macros']}
                for k in changes['keymap']:
                    for f in ('before','after'):
                        k[f+'_label'] = self._key_names.get(str(k[f]),f"0x{k[f]:02X}")
                        if k[f] in macros and not k['special'][f == 'after']: k[f+'_macro'] = macros[k[f]]        # its key sends F22, that says nothing to a person
                return {'ok':True,'changes':changes}
            except Exception as e: return {'ok':False,'error':str(e)}

    def update_restore(self, part):
        """One part of the snapshot back into the keyboard."""
        s = self._snapshot(); saved = s.load()
        if part not in Snapshot.PARTS or saved is None: return {'ok':False,'error':'There is no snapshot to compare with'}
        def light():
            if saved['rgb'] is None: return None
            with self._driver.transaction(): self._driver._set_rgb_raw(self._driver._read_rgb(), bytes.fromhex(saved['rgb']))
        def keymap():
            b = self._beside()
            if b: b.map_back(bytes.fromhex(saved['map'])); return
            self._guard_remap()
            self._driver.restore_keymap(bytes.fromhex(saved['map']))
        def points():
            self._driver.ensure_write_unlocked(); s.points_back()
        work = dict(triggers=lambda: self._table_back(s.table) and None, keymap=keymap, points=points, light=light, layers=lambda: self._layers.put(self._layers.toward(saved.get('layers', []))))[part]
        r = self._back('update_restore:' + part, work)
        if not r['ok']: return r
        if part == 'triggers': self._distances.keep()
        return self.update_compare()

    def firmware_say(self, name):
        with self._lock:
            self._firmware.connected(self._driver._connection_token())
            try: self._firmware.say(name)
            except ValueError as e: return {'ok':False,'error':str(e)}
            return {'ok':True,'firmware':self._firmware.status(),'typing':self._typing.status(self._firmware.current), **self._save_warning()}

    def _save_warning(self):
        missing = [name for name, data in (('Press/Release', self._distances), ('firmware label', self._firmware),
                                         ('first press settings', self._points)) if data.unsaved]
        return {'warning': 'Not saved on this PC: ' + ', '.join(missing)} if missing else {}

    def retry_local_save(self):
        """Retry the pending local files only, without reading or writing the keyboard."""
        with self._lock:
            self._distances.retry_save()
            self._firmware.retry_save()
            self._points.retry_save()
            return {'ok':True, **self._save_warning()}

    # ---- numbers of the typing field and lonely presses. Only counts, never what was typed.
    def typing_stats(self):
        with self._lock: return {'ok':True,'typing':self._typing.status(self._firmware.current)}

    def typing_add(self, numbers):
        with self._lock:
            try: self._typing.add(self._firmware.current, numbers)
            except ValueError as e: return {'ok':False,'error':str(e)}
            return self.typing_stats()

    def typing_clear(self, name):
        with self._lock:
            try: self._typing.clear(name)
            except ValueError as e: return {'ok':False,'error':str(e)}
            return self.typing_stats()

    def lonely_status(self): return {'ok':True,'lonely':self._lonely.status()}
    def lonely_clear(self):
        self._lonely.clear()
        return self.lonely_status()
    def lonely_set(self, on):
        if type(on) is not bool: return {'ok':False,'error':'Invalid choice'}
        with self._lock:
            self._lonely.set(on)
            return self.lonely_status()

    def distances_keep(self):
        # Local file only: what the keyboard holds now is right.
        with self._lock:
            self._distances.keep()
            return {'ok':True, **self._save_warning()}

    def bindings_status(self):
        with self._lock:
            try:
                return {'ok':True,'managed':Bindings(self._driver).status(), 'binding_indices':list(ELIGIBLE), 'dks_targets':list(TARGETS), 'dks_outputs':key_options(ADVANCED)}
            except Exception as e: return {'ok':False,'error':str(e)}

    def _usb_report(self):
        report=self._driver.usb_trace.export()
        report['safety']=self._driver.safety_status()
        try: report['bindings']=Bindings(self._driver).status(); report['profile_recovery']=FullProfiles(self._driver).status()
        except Exception as e: report['bindings_error']=str(e)
        return shareable(report)

    def _save_usb_trace(self, report=None):
        try:
            if report is None: report=self._usb_report()
            return self._driver.usb_trace.save(Path.home()/'BOOG75-backups',report)
        except Exception: return None

    def usb_trace_report(self):
        # No device open or commands. Read existing local diagnostic buffer.
        with self._lock:
            try:
                report=self._usb_report()
                report['slot_read_0x75']={'enabled':False,'source_packets':slot_read_preview(),'note':'Source send disabled and no receive handler. Offline preview only.'}
                path=self._save_usb_trace(report)
                return {'ok':True,'usb_text':json.dumps(report,ensure_ascii=False,indent=2),'usb_path':path}
            except Exception as e: return {'ok':False,'error':str(e)}

    def _managed_operation(self,method,*args,normal=False):
        with self._lock:
            try:
                if method not in ('migrate','resync_after_firmware'): self._driver.ensure_write_unlocked()
                self._driver.connect()
                FullProfiles(self._driver).guard()
                b=Bindings(self._driver,normal=normal); managed=getattr(b,method)(*args)
                self._driver.usb_trace.event(method)
                gone=dict(forgotten=b.forgotten) if b.forgotten else {}
                try: keys=self._driver.read_make_break()
                except Exception as e:
                    self._driver.usb_trace.event('post_commit_refresh',str(e))
                    return {'ok':True,'managed':managed,'warning':'Operation committed; trigger refresh failed. Read again: '+str(e)}
                return {'ok':True,'managed':managed,'keys':keys,**gone}
            except Exception as e:
                if hasattr(self._driver,'usb_trace'): self._driver.usb_trace.event(method,str(e))
                result={'ok':False,'error':str(e)}
                try: result['managed']=Bindings(self._driver).status()
                except Exception: pass
                return result
            finally: self._save_usb_trace()

    def bindings_apply(self,kind,options,edit_id,confirmed,normal=False):
        made=[]
        try:
            if confirmed is True: options=self._through_macros(kind,options,made)
        except Exception as e:
            # The window forgets its list if the answer has none, and then nothing can be saved.
            result=dict(self.bindings_status(),ok=False,error=str(e)); written=False
        else:
            result=self._managed_operation('apply_binding',kind,options,edit_id,confirmed,normal=normal is True)
            # After an interrupted write, or if the journal cannot tell, the keyboard may have the signs already: then the macros stay.
            written=result['ok'] or 'managed' not in result or result['managed']['pending']
        if not written:
            for number in made: self._macro_call('drop',number)
        return result

    def _through_macros(self,kind,options,made):
        """Sound and program keys of DKS and Mod Tap as macros: the firmware loses them on that way. `made` gets the numbers of new macros."""
        held={'hold':True,'tap':False} if kind=='mt' else {}
        lost=lambda c: type(c) is int and c in LOST
        if not isinstance(options,dict): return options
        rows=options.get('actions') if kind=='dks' else None
        rows=rows if isinstance(rows,list) and all(isinstance(r,dict) for r in rows) else []
        if not any(lost(options.get(k)) for k in held) and not any(lost(r.get('code')) for r in rows): return options
        if not self._macros.on: raise ValueError('Sound and program keys of DKS and Mod Tap are pressed by a macro, and macros are off. Turn on “Macros work” on the Macros screen, then save again.')
        def sign(code,on):
            if not lost(code): return code
            s,new=self._macros.stand_in(code,on,self._signs_taken())
            if new is not None: made.append(new)
            return s
        long=lambda r: any(isinstance(s,(list,tuple)) and len(s)==2 and s[0]!=s[1] for s in r.get('spans') or ())
        return dict(options,**{k:sign(options.get(k),on) for k,on in held.items()},**({'actions':[dict(r,code=sign(r.get('code'),long(r))) for r in rows]} if rows else {}))

    def bindings_remove(self,binding_id,confirmed,normal=False):
        return self._managed_operation('remove_binding',binding_id,confirmed,normal=normal is True)

    def bindings_switch(self,number,on,confirmed):
        """Off: the assignment leaves the keyboard and stays in the list. On: it goes back. `number` is of the list it is in now."""
        return self._managed_operation('switch',number,on,confirmed,normal=True)

    def _off_operation(self,method,*args):
        """For assignments that are off: one local file, no USB."""
        with self._lock:
            b=Bindings(self._driver)
            try: FullProfiles(self._driver).guard(); return {'ok':True,'managed':getattr(b,method)(*args)}
            except Exception as e:
                out={'ok':False,'error':str(e)}
                try: out['managed']=b.status()
                except Exception: pass
                return out

    def bindings_off_save(self,kind,options,number,confirmed):
        made=[]
        try:
            if confirmed is True: options=self._through_macros(kind,options,made)
        except Exception as e: return dict(self.bindings_status(),ok=False,error=str(e))
        r=self._off_operation('park_edit',kind,options,number,confirmed)
        if not r['ok']:
            for number in made: self._macro_call('drop',number)
        return r

    def bindings_off_remove(self,number,confirmed): return self._off_operation('park_drop',number,confirmed)

    def bindings_recover(self,confirmed,normal=False):
        return self._managed_operation('recover',confirmed,normal=normal is True)

    def bindings_migrate(self,confirmed):
        return self._managed_operation('migrate',confirmed)

    def bindings_resync(self,confirmed):
        return self._managed_operation('resync_after_firmware',confirmed)

    def _legacy_only(self):
        FullProfiles(self._driver).guard()
        if Bindings(self._driver).path.exists():
            raise IOError('Use Current Bindings in 1.9; old journals are archival.')

    def _managed_guard(self):
        FullProfiles(self._driver).guard()
        b=Bindings(self._driver)
        if not b.path.exists(): return False
        state=b.status()
        if state['records'] and not state['pending']:
            self._driver.connect(); b.forget_gone(); state=b.status()
        if state['records'] or state['pending']:
            raise ManagedBindingsBlocked('Remove or recover managed Advanced Bindings before changing performance or keymap. After a firmware reset, use Resync after firmware in Advanced Keys.')
        return True

    def socd_status(self):
        with self._lock:
            try: return {'ok': True, 'socd': SocdController(self._driver).status(), 'binding_indices': list(ELIGIBLE), **self._dks_info()}
            except Exception as e: return {'ok': False, 'error': str(e)}

    def socd_apply(self, priority, alternative, confirmed, pair=(46,48), mode="socd"):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                self._legacy_only()
                self._guard_dks()
                self._driver.connect()
                return {'ok': True, 'socd': SocdController(self._driver).apply(priority, alternative, confirmed, pair, mode)}
            except Exception as e: return {'ok': False, 'error': str(e)}

    def socd_clear(self, confirmed):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                self._legacy_only()
                self._guard_extra()
                self._driver.connect()
                return {'ok': True, 'socd': SocdController(self._driver).clear(confirmed)}
            except Exception as e: return {'ok': False, 'error': str(e)}

    def _dks_info(self):
        return dict(dks=DksController(self._driver).status(), dks_targets=list(TARGETS),
                    dks_outputs=key_options(ADVANCED), **self._extra_info())

    def dks_status(self):
        with self._lock:
            try: return {'ok':True, **self._dks_info(), 'socd':SocdController(self._driver).status()}
            except Exception as e: return {'ok':False,'error':str(e)}

    def dks_apply(self,target,shallow,deep,actions,extended,confirmed):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                self._legacy_only()
                self._guard_extra()
                self._driver.connect()
                DksController(self._driver).apply_dks(target,shallow,deep,actions,extended,confirmed)
                return {'ok':True, **self._dks_info()}
            except Exception as e: return {'ok':False,'error':str(e)}

    def dks_clear(self,confirmed):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                self._legacy_only()
                self._guard_extra()
                self._driver.connect()
                DksController(self._driver).clear_dks(confirmed)
                return {'ok':True, **self._dks_info()}
            except Exception as e: return {'ok':False,'error':str(e)}

    def _extra_info(self):
        return {k:ExtraController(self._driver,k).status() for k in ('mt','toggle')}

    def _guard_extra(self):
        if any(r['state'] not in IDLE for r in self._extra_info().values()):
            raise IOError('Remove or recover Mod Tap / Toggle Key first.')

    def mt_apply(self,target,hold,tap,duration,confirmed):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                self._legacy_only()
                self._driver.connect()
                ExtraController(self._driver,'mt').apply_mt(target,hold,tap,duration,confirmed)
                return {'ok':True,**self._extra_info()}
            except Exception as e: return {'ok':False,'error':str(e)}

    def toggle_apply(self,target,confirmed):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                self._legacy_only()
                self._driver.connect()
                ExtraController(self._driver,'toggle').apply_toggle(target,confirmed)
                return {'ok':True,**self._extra_info(),'keys':self._driver.read_make_break()}
            except Exception as e: return {'ok':False,'error':str(e)}

    def extra_clear(self,kind,confirmed):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                self._legacy_only()
                self._driver.connect()
                ExtraController(self._driver,kind).clear_extra(confirmed)
                return {'ok':True,**self._extra_info(),'keys':self._driver.read_make_break()}
            except Exception as e: return {'ok':False,'error':str(e)}

    def _guard_dks(self):
        if self._managed_guard(): return
        self._guard_extra()
        if DksController(self._driver).status()['state'] not in ('unknown','cleared'):
            raise IOError('Remove or recover DKS before changing other bindings.')

    def _guard_remap(self):
        if self._managed_guard(): return
        self._guard_dks()
        if SocdController(self._driver).status()['state'] not in ('unknown', 'cleared'):
            raise IOError('Clear the locally managed SOCD operation before remapping.')

    def read(self):
        with self._lock:
            try:
                self._driver.connect()
                keys = self._driver.read_make_break(); self._distances.start()
                self._firmware.connected(self._driver._connection_token())
                try: Bindings(self._driver).look(self._driver.table_seen[0])
                except Exception as e: log.info('advanced keys: %s', e)     # their own screen tells what is wrong with the journal
                try: self._light.come_back()
                except Exception as e: log.warning('effects: %s', e)
                self._macros.resume()
                self._lonely.resume()
                return {'ok': True, 'keys': keys, 'layout': self._layout, **self._save_warning()}
            except Exception as e:
                return {'ok': False, 'error': str(e)}

    def apply(self, indices, make, release, mode=None, confirmed=False):
        with self._lock:
            self._driver.table_write_outcome = 'not_started'
            try:
                self._driver.ensure_write_unlocked()
                FullProfiles(self._driver).guard()
                b = Bindings(self._driver); state = b.status() if b.path.exists() else None
                if state and state['records'] and not state['pending']:
                    self._driver.connect(); b.forget_gone(); state = b.status()
                    if state['records'] and mode is None:
                        result = b.set_distances(indices, make, release); self._distances.keep(indices)
                        return {'ok': True, **result, **self._save_warning(), **(dict(forgotten=b.forgotten) if b.forgotten else {})}
                self._guard_dks()
                self._driver.connect()
                old = os.environ.get('BOOG75_ENABLE_WRITE')
                os.environ['BOOG75_ENABLE_WRITE'] = '1'
                try:
                    if mode is not None:
                        if confirmed is not True: raise ValueError('Confirm trigger mode change explicitly')
                        state=Bindings(self._driver).status()
                        if not state['initialized'] or state['records'] or state['pending'] or state['legacy']:
                            raise ManagedBindingsBlocked('Mode changes require an initialized empty Advanced Keys journal')
                        result = self._driver.set_make_break(indices, make, release, mode=mode)
                    else:
                        result = self._driver.set_make_break(indices, make, release)
                finally:
                    if old is None: os.environ.pop('BOOG75_ENABLE_WRITE', None)
                    else: os.environ['BOOG75_ENABLE_WRITE'] = old
                self._distances.keep(indices)
                return {'ok': True, **result, **self._save_warning(), **(dict(forgotten=b.forgotten) if b.forgotten else {})}
            except (ManagedBindingsBlocked, BindingsDiffer) as e:
                self._driver.usb_trace.event('apply_blocked',str(e))
                return {'ok':False,'error':str(e),'local_guard':True,'outcome':self._driver.table_write_outcome}
            except Exception as e:
                self._driver.usb_trace.event('apply',str(e))
                return {'ok': False, 'error': str(e), 'outcome': self._driver.table_write_outcome}
            finally: self._save_usb_trace()

    def list_profiles(self):
        with self._lock:
            try: return {'ok': True, 'profiles': self._profiles.names(), 'profile_details': self._profiles.details(), 'profile_recovery':FullProfiles(self._driver).status()}
            except Exception as e: return {'ok': False, 'error': str(e)}

    def save_profile(self, name, include_rgb=False):
        with self._lock:
            try:
                self._driver.connect()
                FullProfiles(self._driver).guard()
                if type(include_rgb) is not bool: raise ValueError("Invalid RGB option")
                if include_rgb:
                    table, rgb = self._driver.snapshot_combined()
                    self._profiles.save(name, table, rgb)
                else: self._profiles.save(name, self._driver.snapshot())
                return {'ok': True, 'profiles': self._profiles.names(), 'profile_details': self._profiles.details()}
            except Exception as e: return {'ok': False, 'error': str(e)}

    def load_profile(self, name):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                FullProfiles(self._driver).guard()
                saved, rgb = self._profiles.load_combined(name)
                self._driver.connect(); b = self._beside()
                if b:
                    # Beside Advanced Keys: they have no such settings in this profile, so they and their keys stay.
                    with self._driver.transaction():
                        result = b.table_back(lambda now: saved); self._distances.keep()
                        if rgb is not None:
                            light = self._driver._set_rgb_raw(self._driver._read_rgb(), rgb); result.update(rgb=light['rgb'], rgb_backup=light['backup'])
                    return {'ok': True, **result}
                self._guard_dks()
                result = self._driver.restore_combined(saved, rgb); self._distances.keep()
                return {'ok': True, **result}
            except Exception as e: return {'ok': False, 'error': str(e)}

    # A full profile is everything (owner, 26.12.2026): the settings of the keyboard, and what lives on this PC, see boog75_profile_pc.py.
    def _pc_now(self):
        p=self._points
        if p.state=='unknown' or p.seen!=self._driver._connection_token(): p.read()
        if p.state=='unknown': raise IOError('The keyboard did not answer about its first press points. Try again.')
        return dict(points=profile_pc.points_now(p),off=profile_pc.portable(Bindings(self._driver).parked()),layers=self._layers.entries())

    def _whole(self,name):
        """Resolve one profile document into keyboard state, PC settings and a macro plan."""
        state,pc=self._profiles.full_parts(name)
        if pc is None: return state,None,None
        own={m['sign'] for m in pc['macros']}
        layer_codes = {c for _, _, c in pc.get('layers', ())}
        sent = layer_codes | self._layers.codes() | profile_pc.signs(state, pc['off'])
        plan = self._macros.plan(pc['macros'], sent - own)
        if (layer_codes - own) & {m['sign'] for m in plan.previous}:
            raise ValueError('Fn layer conflicts with a local macro. Resolve the assignment before applying.')
        if 'layers' in pc:
            pc['layers'] = [[layer, key, plan.signs.get(code, code)] for layer, key, code in pc['layers']]
        state,pc['off']=profile_pc.with_signs(state,pc['off'],plan.signs)
        return state,pc,plan

    def _layers_of(self,pc): return self._layers.toward(pc['layers']) if 'layers' in pc else []

    def _profile_preview(self,name,light_before=None):
        """Only the preview is public. Keep macro steps in the local plan."""
        state,pc,plan=self._whole(name); preview=FullProfiles(self._driver).preview(state); preview['pc']=None
        if pc is not None:
            if light_before is None: light_before=self._light.prefs.data
            now,light=self._pc_now(),profile_pc.light_changes(light_before,pc['light'])
            before={k:v for k,v in profile_pc.light_now(light_before).items() if k in light}
            layers=self._layers_of(pc)
            restore=self._points.restore_target()
            preview['pc']=diff=profile_pc.differences(now,pc,light,plan.names,self._layers.named(layers),restore)
            # Shared macros keep local edits, but a change since review needs a fresh token.
            used = profile_pc.signs(state, pc['off']) | {code for _, _, code in pc.get('layers', ())}
            local = [m for m in plan.previous if m['sign'] in used]
            preview['token']+=':'+profile_pc.digest(now,pc['points'],pc['off'],before,light,plan.additions,layers,restore,local)
            preview['unchanged']=preview['unchanged'] and profile_pc.nothing(diff)
        return preview,state,pc,plan

    def save_full_profile(self,name,confirmed):
        with self._lock:
            try:
                if confirmed is not True:raise ValueError('Explicit confirmation required')
                self._profiles.path(name);self._driver.connect()
                state,pc=FullProfiles(self._driver).capture(),self._pc_now()
                sent = profile_pc.signs(state, pc['off']) | {code for _, _, code in pc['layers']}
                macros=[{k:v for k,v in m.items() if k!='id'} for m in self._macros.status()['macros'] if m['sign'] in sent]
                self._profiles.save_full(name,state,dict(pc,macros=macros,light=profile_pc.light_now(self._light.prefs.data)))
                return {**self.list_profiles(), 'before_restore': self._points._pending}
            except Exception as e:return {'ok':False,'error':str(e)}

    def match_full_profiles(self):
        """Read live base configuration and acknowledged local binding journal. No HID writes."""
        with self._lock:
            try:
                self._driver.connect()
                current,now=FullProfiles(self._driver).capture(),self._pc_now()
                names=[p['name'] for p in self._profiles.details() if p.get('full')]
                def same(name):
                    try: state,pc,plan=self._whole(name)
                    except ValueError: return False         # no room for its macros
                    return state==current and (pc is None or profile_pc.nothing(profile_pc.differences(now,pc,profile_pc.light_changes(self._light.prefs.data,pc['light']),plan.names,self._layers_of(pc),self._points.restore_target())))
                return {'ok':True,'matching_profiles':[n for n in names if same(n)], 'full_profile_count':len(names)}
            except Exception as e:return {'ok':False,'error':str(e)}

    def preview_full_profile(self,name):
        with self._lock:
            try:
                self._driver.connect()
                preview,_,_,_=self._profile_preview(name)
                preview['key_labels']=self._key_names
                return {'ok':True,'profile_preview':preview,'preview_name':name}
            except Exception as e:return {'ok':False,'error':str(e)}

    def _profile_result(self,warning=None):
        # A committed switch must not be reported as failed by a refresh error.
        out={'ok':True,'profile_recovery':FullProfiles(self._driver).status(), **self._save_warning()}
        if self._points.incomplete:
            out['points_incomplete'] = True
        if warning:out['warning']=warning
        try:
            out.update(self._keymap_result(self._driver.read_keymap()),keys=self._driver.read_make_break(),rgb=self._driver.read_rgb(),managed=Bindings(self._driver).status(),layers=self._layers.status())
            if self._points.live is not None: out['points']=self._points._result(self._points._eligible())
        except Exception as e:out['warning']='Profile operation committed; refresh failed: '+str(e)
        return out

    def _profile_error(self,e):
        out={'ok':False,'error':str(e)}
        try:out['profile_recovery']=FullProfiles(self._driver).status()
        except Exception:pass
        return out

    def apply_full_profile(self,name,token,confirmed):
        with self._lock:
            try:
                if confirmed is not True: raise ValueError('Explicit confirmation required')
                self._driver.ensure_write_unlocked()
                self._driver.connect()
                light_before=self._light.prefs.data
                preview,state,pc,plan=self._profile_preview(name,light_before)
                if token!=preview['token']: raise IOError('Profile or keyboard changed; review again')
                if pc is not None and pc['points'] is not None:
                    self._points.require_settings()
                made=self._macros.bring(plan) if plan is not None else []
                try: FullProfiles(self._driver).apply(name,state,token.partition(':')[0],confirmed)
                except Exception:
                    if not FullProfiles(self._driver).status()['pending']:
                        for number in made: self._macro_call('drop',number)
                    raise
                self._distances.keep()
                self._driver.usb_trace.event('apply_full_profile')
                return self._profile_result(self._pc_apply(pc,preview['pc'],light_before))
            except Exception as e:
                self._driver.usb_trace.event('apply_full_profile',str(e));return self._profile_error(e)
            finally:self._save_usb_trace()

    def _pc_apply(self,pc,diff,light_before):
        """The keyboard has the rest already. Returns what could not be done, in words, or None."""
        if pc is None: return None
        wrong=[]
        def one(what,needed,work):
            if not needed: return
            try: work()
            except Exception as e:
                log.warning('profile, %s: %s',what,e); wrong.append(f'{what}: {e}')
        p=pc['points']
        one('First press points and fine tuning',diff['points'] or diff['continuous'] or diff['fine'] or diff.get('replace_saved'),lambda: self._points.put(p['values'],p['usual'],p['fine']))
        one('Advanced Keys that are off',diff['off_before']!=diff['off_after'],lambda: Bindings(self._driver).park_all(pc['off']))
        one('Fn layers',diff['layers'],lambda: self._layers.put(self._layers_of(pc)))
        def light():
            changes=profile_pc.light_changes(light_before,pc['light'])
            if changes: self._light.set(_expected=light_before,**changes)
        one('Light',diff['light'],light)
        if diff['no_points']: wrong.append('First press points and fine tuning: unavailable or no reply')
        return 'The profile is written, except: '+'; '.join(wrong) if wrong else None

    def recover_full_profile(self,confirmed):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                self._driver.connect();FullProfiles(self._driver).recover(confirmed); self._distances.keep()
                self._driver.usb_trace.event('recover_full_profile');return self._profile_result()
            except Exception as e:
                self._driver.usb_trace.event('recover_full_profile',str(e));return self._profile_error(e)
            finally:self._save_usb_trace()

    def manage_profile(self,action,name,new,confirmed):
        with self._lock:
            try:
                if confirmed is not True:raise ValueError('Explicit confirmation required')
                if action in ('duplicate','rename'):self._profiles.copy_profile(name,new,action=='rename')
                elif action=='delete':self._profiles.delete(name)
                else:raise ValueError('Unknown profile action')
                return self.list_profiles()
            except Exception as e:return {'ok':False,'error':str(e)}

    def read_rgb(self):
        with self._lock:
            try:
                self._driver.connect()
                return {'ok': True, 'rgb': self._driver.read_rgb()}
            except Exception as e: return {'ok': False, 'error': str(e)}

    def apply_rgb(self, changes):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                self._driver.connect()
                FullProfiles(self._driver).guard()
                return {'ok': True, **self._driver.set_rgb(changes)}
            except Exception as e: return {'ok': False, 'error': str(e)}

    def diagnostics(self):
        with self._lock:
            try:
                self._driver.connect()
                return {"ok":True,"version":self._driver.read_version()}
            except Exception as e: return {"ok":False,"error":str(e)}

    def _keymap_result(self, keys, **extra):
        for k in keys:
            k['label'] = self._key_names.get(str(k['code']),f"0x{k['code']:02X}")
            k['cap'] = NAMES[k['code']][2] if k['code'] in NAMES else k['label']
            k['plain'] = PLAIN_CODES[k['index']]
            k['changed'] = k['code'] != k['plain'] or k['parameter'] != 0
        raw = bytes(v for k in keys for v in (k['code'],k['parameter']))
        try: taken = {i:r['kind'] for r in Bindings(self._driver).status()['records'] for i in binding_keys(r)}
        except Exception: taken = {}         # their own screen tells what is wrong with the journal, and every write checks again
        return dict(ok=True,keymap=keys,layout=self._layout,remap_options=key_options(),remap_taken=taken,
                    remap_indices=[i for i in range(len(keys)) if i not in taken and can_remap(i,raw[2*i:2*i+2],raw[2*i:2*i+2])],
                    remap_undo=self._driver.last_remap(raw) is not None,**extra)

    def read_keymap(self):
        with self._lock:
            try:
                self._driver.connect()
                return self._keymap_result(self._driver.read_keymap())
            except Exception as e: return {"ok":False,"error":str(e)}

    def _with_bindings(self):
        """The journal, if there are Advanced Keys: then assignments are written through it. None if there are none."""
        FullProfiles(self._driver).guard()
        b=Bindings(self._driver)
        if b.path.exists():
            state=b.status()
            if state['records'] and not state['pending']:
                b.forget_gone(); state=b.status()
            if state['records'] and not state['pending']: return b
        self._guard_remap()

    def remap_key(self,index,expected,code): return self.remap_keys([[index,expected,code]])

    def remap_keys(self,changes):
        """[index, the code it has now, the new one] of every key to change, in one checked write."""
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                if not isinstance(changes,list) or any(not isinstance(c,(list,tuple)) or len(c)!=3 or any(type(v) is not int for v in c) for c in changes): raise ValueError('Invalid assignments')
                self._driver.connect()
                b=self._with_bindings()
                if b is None:
                    r=self._driver.remap_keys(changes)
                    return self._keymap_result(r['keymap'],backup=r['backup'])
                r=b.remap(changes)
                return self._keymap_result(self._driver.read_keymap(),backup=r['backup'])
            except Exception as e: return {"ok":False,"error":str(e)}

    def undo_remap(self):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                self._driver.connect()
                b=self._with_bindings()
                if b is not None:
                    r=b.undo_remap()
                    return self._keymap_result(self._driver.read_keymap(),backup=r['backup'])
                r=self._driver.undo_remap()
                return self._keymap_result(r['keymap'],backup=r['backup'])
            except Exception as e: return {"ok":False,"error":str(e)}

    # The keys with Fn, Fn + Shift and Fn + Shift + Alt, see boog75_layers.py. Reading asks nobody: the keyboard cannot tell.
    def _layers_call(self,work):
        with self._lock:
            try:
                self._driver.ensure_write_unlocked()
                FullProfiles(self._driver).guard()
                if Bindings(self._driver).status()['pending']: raise IOError('An operation of Advanced Keys was interrupted. Finish it on its screen first.')
                self._driver.connect(); work()
                return {'ok':True,'layers':self._layers.status()}
            except Exception as e:
                log.warning('Fn layers: %s',e)
                self._driver.usb_trace.event('layers',str(e))
                return {'ok':False,'error':str(e),'layers':self._layers.status()}
            finally: self._save_usb_trace()

    def layers_read(self):
        with self._lock: return {'ok':True,'layers':self._layers.status()}
    def layers_write(self,changes): return self._layers_call(lambda: self._layers.put(changes))
    def layers_undo(self): return self._layers_call(self._layers.undo)
    def layers_back(self,wish):
        """Keys that a reset has taken away: True puts them back, False leaves the layers as they are."""
        if wish is True: return self._layers_call(lambda: self._layers.back(True))
        with self._lock:
            self._layers.back(False); return self.layers_read()

    # Macro edits share the profile and disconnect lock. Playback stays on the PC.
    def _macro_call(self, method, *args):
        try:
            r = getattr(self._macros, method)(*args)
            return {'ok': True, **({'number': r} if method == 'put' else {}), 'macros': self._macros.status()}
        except Exception as e: return {'ok': False, 'error': str(e)}

    def key_options(self): return {'ok': True, 'options': key_options()}
    def macros_status(self): return self._macro_call('status')
    def _signs_taken(self):
        """Signs that keys send for themselves, also from DKS and Mod Tap."""
        sent = set((getattr(self._driver, 'keymap_seen', None) or b'')[::2]) | self._layers.codes()
        try:
            state = Bindings(self._driver).status()
            for r in (*state['records'], *state['off']):
                sent |= {a['code'] for a in r.get('actions', ())} | {r.get('hold'), r.get('tap')}
        except Exception: pass          # what is wrong with that journal is said on the Advanced Keys screen
        mine = {m['sign'] for m in self._macros.list}
        return [c for c in SIGNS if c in sent and c not in mine]
    def macros_put(self, macro, number=None):
        with self._lock:
            return self._macro_call('put', macro, number, self._signs_taken())
    def macros_export(self, number=None):
        try: return {'ok': True, 'text': self._macros.export_text(number), 'macros': self._macros.status()}
        except Exception as e: return {'ok': False, 'error': str(e)}
    def macros_import(self, text):
        with self._lock:
            try: return {'ok': True, **self._macros.import_text(text, self._signs_taken()), 'macros': self._macros.status()}
            except Exception as e: return {'ok': False, 'error': str(e)}
    def macros_drop(self, number):
        with self._lock:
            return self._macro_call('drop', number)
    def macros_switch(self, on):
        with self._lock:
            return self._macro_call('switch', on)
    def macros_test(self, number): return self._macro_call('test', number)
    def macros_quiet(self): return self._macro_call('quiet')

    def export_profile(self,name):
        with self._lock:
            try: return {'ok':True,'profile_text':self._profiles.export_text(name)}
            except Exception as e: return {'ok':False,'error':str(e)}

    def import_profile(self,text):
        with self._lock:
            try:
                name=self._profiles.import_text(text)
                return {'ok':True,'imported_name':name,'profiles':self._profiles.names(),'profile_details':self._profiles.details()}
            except Exception as e: return {'ok':False,'error':str(e)}

    def diagnostic_snapshot(self):
        """Only previously verified reads. Not a complete hardware backup."""
        with self._lock:
            report={'schema':1,'app':f'BOOG75 {VERSION}','device':'36B5:2F8F',
                    'utc':datetime.now(timezone.utc).isoformat(), 'reads':{},
                    'unavailable':['SOCD','Rappy Snappy','DKS slots','calibration','analog travel']}
            try: self._driver.connect()
            except Exception as e: return {'ok':False,'error':str(e)}
            for name,read in [('version',self._driver.read_version),('trigger_table',self._driver.read_make_break),('rgb',self._driver.read_rgb),('keymap',self._driver.read_keymap)]:
                try: report['reads'][name]={'ok':True,'data':read()}
                except Exception as e: report['reads'][name]={'ok':False,'error':str(e)}
            trace=getattr(self._driver,'usb_trace',None)
            path=None
            if trace is not None:
                report['usb_ack_counter_authorization']=trace.proof
                path=self._save_usb_trace()
            return {'ok':True,'diagnostic_text':json.dumps(shareable(report),ensure_ascii=False,indent=2),'usb_path':path,
                    'diagnostic_complete':all(v['ok'] for v in report['reads'].values())}

    def disconnect(self):
        with self._lock:
            self._points.paused = True
            self._macros.pause()
            self._lonely.pause()
            try: self._light.step_aside()
            except Exception as e: log.warning('effects: %s', e)
            return self._close_link()

    def _shutdown(self):
        # Program exit: the light goes back, the saved on/off choice stays.
        self._updates.stop()
        self._macros.stop()
        self._lonely.stop()
        self._points.stop()
        try:
            self._light.shutdown()
        finally:
            self._close_link()

    def _close_link(self):
        with self._lock:
            self._driver.disconnect()
        return {'ok': True}


def main():
    if '--self-test' in sys.argv[1:]:
        # Packaging smoke test: no HID enumeration/open, no window or writes.
        import hid, webview
        assert callable(hid.enumerate)
        assert callable(webview.create_window)
        from validate_keymap import load_keymap, KeymapValidationError
        assert callable(load_keymap) and issubclass(KeymapValidationError, ValueError)
        assert boards.load_registry().by_ids(0x36B5, 0x2F8F) is not None
        api=Boog75Api(driver=SimpleNamespace())
        assert len(api._layout)==81 and len(api._key_names)>0
        assert (ROOT/'ui/index_runtime.html').stat().st_size>100000
        import pystray, PIL.Image
        assert callable(pystray.Icon) and (ROOT/'ui/assets/logo.png').is_file()
        if os.name == 'nt':
            icon = boog75_tray._icon_class(pystray)('aether-icon-test')
            try:
                icon._assert_icon_handle()
                assert icon._icon_handle
            finally:
                icon._release_icon()
        print('BOOG75 2.19.4 package self-test passed (no hardware accessed).')
        return
    _start_log()
    import webview
    import single_instance
    # Separate names: this edition may run next to the general Aether HE.
    single_instance.MUTEX_NAME = 'Local\\AetherHE.BOOG75.Instance'
    single_instance.EVENT_NAME = 'Local\\AetherHE.BOOG75.Show'
    single_instance.ACK_NAME = 'Local\\AetherHE.BOOG75.Shown'
    inst = single_instance.SingleInstance()
    if os.name == 'nt' and not inst.acquire():
        if inst.poke_existing() != single_instance.SHOWN:
            inst.notify_unresponsive('Aether HE BOOG75')
        return
    # Two programs on one keyboard would disturb each other, also from two Windows sessions of one PC.
    pc = OnePerPc()
    if not pc.acquire():
        inst.release()
        pc.tell()
        return
    if os.name == 'nt':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('AetherHE.BOOG75')
    hidden = boog75_tray.AUTOSTART_FLAG in sys.argv[1:]
    api = Boog75Api()
    tray = boog75_tray.Tray(api._light, api._shutdown)
    webview.settings['ALLOW_DOWNLOADS'] = True      # the page is our own file; without this every «save to a file» ends silently
    url = (ROOT / 'ui/index_runtime.html').as_uri() + '#boog75-preview'
    window = webview.create_window(f'Aether HE | BOOG75 {VERSION}', url, js_api=api,
                                   width=1320, height=860, min_size=(1000, 650), hidden=hidden)
    tray.window = window
    Sight(window)                                   # the browser rests while nobody can see it
    window.events.closing += tray.on_closing
    window.events.minimized += tray.on_minimized
    window.events.restored += tray.on_restored
    window.events.maximized += tray.on_restored

    def started():
        # Without a tray icon a hidden window could never be opened again.
        if not tray.start() and hidden: tray.show()
        api._updates.start()                    # first: a boot loader must be known before anything looks for the keyboard
        if api._light.prefs.data['enabled']: api._light.set(enabled=True)
        api._points.start()
        api._lonely.start()
        api._macros.listen()
    if os.name == 'nt': inst.listen(tray.show)
    try:
        # Dedicated persistent WebView2 storage for interface preferences.
        # No hardware settings are written by this storage.
        if os.name == 'nt':
            storage = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'AetherHE-BOOG75' / 'webview'
            storage.mkdir(parents=True, exist_ok=True)
            webview.start(started, icon=str(ROOT / 'ui/assets/logo.ico'), gui='edgechromium', debug=False, private_mode=False, storage_path=str(storage))
        else:
            webview.start(started, icon=str(ROOT / 'ui/assets/logo.ico'), debug=False)
    finally:
        tray.exit()
        pc.release()
        inst.release()

def _start_log():
    from logging.handlers import RotatingFileHandler
    from boog75_light import default_folder
    try:
        folder = default_folder(); folder.mkdir(parents=True, exist_ok=True)
        h = RotatingFileHandler(folder/'aether.log', maxBytes=500_000, backupCount=1, encoding='utf-8')
        h.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s %(message)s'))
        root = logging.getLogger(); root.addHandler(h); root.setLevel(logging.INFO)
        log.info('start %s', VERSION)
    except OSError: pass

def _run():
    try: main()
    except Exception as e:
        # pythonw has no console, so an error would otherwise be invisible.
        log.exception('fatal')
        if os.name != 'nt' or '--self-test' in sys.argv[1:]: raise
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, f'Aether HE BOOG75 could not start.\n\n{e}\n\nLog: %LOCALAPPDATA%\\AetherHE-BOOG75\\aether.log', 'Aether HE BOOG75', 0x10)
        raise SystemExit(1)

if __name__ == '__main__':
    _run()
