"""BOOG75 V11: verified table transport; independent Make/Break preview."""
import os
import json
import logging
import re
from decimal import Decimal, InvalidOperation
import time
from pathlib import Path
import tempfile
from .base import BoardDriver
from boog75_codes import FN, TARGETS as KEY_CODES, layer_ok
from boog75_update import KeyboardAway
from boog75_usb import UsbTrace, ack_counter, forward

log = logging.getLogger('aether.boog75.link')
READ_COMMANDS = frozenset((0x02, 0x19, 0x71, 0x5B))
WRITE_COMMANDS = frozenset((0x18, 0x70, 0x5A, 0x34, 0x60, 0x1C))
SUPPORTED_VERSION = dict(firmware="V30", protocol="V11", mcu2="V18")


def packets(cmd, raw):
    if len(raw) != 324: raise ValueError('Invalid table size')
    for i in range(6):
        chunk = raw[i*58:(i+1)*58]
        p = bytearray(65)
        p[2], p[4], p[5] = cmd, len(chunk)+1, 0x60+i
        p[6:6+len(chunk)] = chunk
        p[-1] = (0x55-sum(p[1:-1])) & 255
        yield bytes(p)


def validate(raw):
    if len(raw)!=324 or raw[::4]!=bytes(range(81)):
        raise IOError('Invalid BOOG75 table')
    return raw


def is_reset(raw):
    """All keys at 1.0/1.0: the table of the maker, as after a reset or a firmware update."""
    return set(raw[2::4]+raw[3::4])=={10}


def raw_mm(value, maximum=40):
    try:
        if isinstance(value, str) and ',' in value:
            if not re.fullmatch(r'[0-9],[0-9]', value):
                raise ValueError()
            value = value.replace(',', '.')
        v = Decimal(str(value)) * 10
        if not v.is_finite() or v != v.to_integral_value() or not 1 <= v <= maximum:
            raise ValueError()
        return int(v)
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f'Use 0.1–{maximum/10:.1f} mm in 0.1 mm steps') from None


def decode_table(raw):
    raw = validate(raw)
    return [{'index': i, 'mode': raw[4*i+1], 'make': raw[4*i+2]/10,
             'break': raw[4*i+3]/10} for i in range(81)]


NORMAL_MODES = (1, 2)


def validate_trigger_record(mode, make, release):
    if mode == 1:
        if not (2 <= make <= 34 and 1 <= release < make):
            raise ValueError('Fixed mode: Press 0.2–3.4 mm; Release 0.1 mm or higher and below Press')
    elif mode == 2:
        if not all(1 <= v <= 40 for v in (make, release)):
            raise ValueError('Rapid Trigger: use 0.1–4.0 mm')
    else:
        raise ValueError('Unsupported trigger mode')


def edit_table(raw, indices, make_mm=None, break_mm=None, maximum=40, *, mode=None):
    """Explicit fixed/dynamic mode changes only; preserve all unselected records."""
    validate(raw)
    indices = list(indices)
    if not indices or any(type(i) is not int or not 0 <= i < 81 for i in indices):
        raise ValueError('Select valid key indices')
    if mode is not None and (type(mode) is not int or mode not in NORMAL_MODES):
        raise ValueError('Unsupported trigger mode')
    if make_mm is None and break_mm is None:
        raise ValueError('Choose at least one value')
    make = None if make_mm is None else raw_mm(make_mm, maximum)
    brk = None if break_mm is None else raw_mm(break_mm, maximum)
    changed = bytearray(raw)
    for i in indices:
        old_mode = raw[4*i+1]
        if old_mode not in NORMAL_MODES:
            raise IOError(f'Key {i}: unsupported existing mode; no write')
        new_mode = old_mode if mode is None else mode
        if new_mode != old_mode and (make is None or brk is None):
            raise ValueError('Changing trigger mode requires both distances')
        changed[4*i+1] = new_mode
        if make is not None: changed[4*i+2] = make
        if brk is not None: changed[4*i+3] = brk
        validate_trigger_record(*changed[4*i+1:4*i+4])
    return bytes(changed)


class Boog75Driver(BoardDriver):
    FEATURES = frozenset({'actuation', 'actuation_read'})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.usb_trace = UsbTrace()
        self.rgb_write_fault = False  # compatibility alias for the global write lock
        self.write_lock_reason = None
        self._version_proof = None
        self._links = 0             # closed connections: a new handle can get the id of the old one
        # Set by boog75_light.LightService. Called before every settings command
        # so streamed effects give the keyboard back first.
        self._before_command = None
        self.keymap_seen = None     # last map read for any reason; effects only look at it
        self.table_seen = None      # last table read for any reason, and the connection it came over
        self.table_write_outcome = 'not_started'  # reset for each Apply under the API lock
        self._after_table = None    # set by boog75_distances: the tables before and after a confirmed write
        self._broken_table = None   # set by boog75_distances: the tables of a write that broke off and could not be taken back
        self._updates = None        # set by the program: boog75_update.Updates, says when the keyboard must be left alone
        self._away = None           # while no keyboard is found: since when, and how many attempts

    def _lock_writes(self, reason):
        self.rgb_write_fault = True
        self.write_lock_reason = str(reason)
        self.usb_trace.proof = None

    def safety_status(self):
        return dict(locked=self.rgb_write_fault, reason=self.write_lock_reason,
                    firmware_verified=self.dev.is_open() and self._version_proof==self._connection_token())

    def _connection_token(self):
        return (self._links, getattr(self.dev, "dead_events", 0), id(getattr(self.dev, "_dev", self.dev)))

    def disconnect(self):
        self.usb_trace.proof = None
        self._version_proof = None
        self._links += 1
        return super().disconnect()

    def present(self):
        """Is the keyboard connected and may it be used? Opens nothing if Windows tells."""
        seen = self._updates.present() if self._updates is not None else None
        return self.dev.present() if seen is None else seen

    def _gate(self):
        """Before anything is opened: not during an update, and not if it is not there."""
        why = self._updates.why() if self._updates is not None else None
        if why: self._not_there(why)

    def _not_there(self, why):
        # Asked again every few seconds. One line at the start and one with the sum at the end are enough for the log.
        if self._away is None:
            self._away = [time.monotonic(), 0]
            log.warning('%s', KeyboardAway(why))
        self._away[1] += 1
        raise KeyboardAway(why)

    def _found(self):
        if self._away is not None:
            since, tries = self._away; self._away = None
            log.info('the keyboard is there again after %.0f s and %d attempts', time.monotonic() - since, tries)

    def connect(self):
        self._gate()
        import hid
        # Revalidate firmware on the first mutation following each explicit connect.
        self._version_proof = None
        if not self.dev.is_open():
            self.usb_trace.proof = None
            self._version_proof = None
        matches = [x for x in hid.enumerate(0x36B5,0x2F8F) if x.get('usage_page')==0xFF01 and x.get('usage')==1]
        if len(matches)!=1: self._not_there('missing')
        info = self.dev.open()
        if info.get('path') != matches[0]['path']:
            self._version_proof = None
            self.dev.close(); raise IOError('Wrong HID interface')
        self._found()
        return info

    def _write(self, payload):
        # Do not inherit BoardDriver's unchecked auto-open/write helper.
        self._send(payload)

    def _send(self,p):
        with self.transaction():
            if not self.dev.is_open():
                self.usb_trace.proof=None
                self._version_proof=None
                raise IOError('BOOG75 not connected')
            if self.rgb_write_fault and (len(p)<3 or p[2] not in READ_COMMANDS):
                raise IOError('Write Lock: communication fault; check keyboard in stock configurator before restarting')
            p=validate_outgoing(p)
            if self._before_command is not None: self._before_command(p[2] in WRITE_COMMANDS)
            if p[2] in WRITE_COMMANDS: self._require_write_version()
            self.usb_trace.record('TX',p)
            try:
                # A failed transport call can still have delivered the entire block.
                if p[2] == 0x70: self.table_write_outcome = 'unknown'
                if self.dev.write(p)!=65: raise IOError('Short HID write')
            except BaseException as exc:
                self.usb_trace.proof=None
                self._version_proof=None
                if p[2] in WRITE_COMMANDS: self._lock_writes(f'HID write failed: {exc}')
                raise

    def _verify_transition(self, original, changed, current, label):
        if current==changed: return
        if current!=original:
            self._lock_writes(f'{label}: unknown third state; no rollback write')
        raise IOError(f'{label} verification mismatch')

    def _guarded_restore(self, original, changed, read, write, label):
        # A rollback is another mutation, not an unconditional error handler.
        if self.rgb_write_fault: raise IOError(self.write_lock_reason or 'Write Lock already active')
        current=read()
        if current==original: return
        if current!=changed: raise IOError(f'{label}: unknown third state; no rollback write')
        write(original)
        if read()!=original: raise IOError(f'{label}: restore mismatch')

    def _read_soft(self, length, timeout):
        try:
            r=self.dev.read_soft(length,timeout)
        except Exception:
            self.usb_trace.proof=None
            self._version_proof=None
            raise
        if r: self.usb_trace.record('RX',r)
        return r

    def _read_table(self):
        raw=bytearray()
        for p in packets(0x71,bytes(v for i in range(81) for v in (i,0,0,0))):
            self._send(p)
            end=time.monotonic()+3
            while time.monotonic()<end:
                r=bytes(self._read_soft(65,200) or [])
                if len(r)==65 and r[0]==0: r=r[1:]
                if len(r)==64 and r[:3]==b'\x00\x71\x00' and r[4]==p[5]:
                    if r[3]!=p[4] or sum(r)%256!=0x55: raise IOError('Invalid BOOG75 response')
                    raw.extend(r[5:4+r[3]]); break
            else: raise IOError('BOOG75 read timeout')
        raw=validate(bytes(raw))
        self.table_seen=raw,self._connection_token()
        return raw

    def read_actuation(self,keymap):
        with self.transaction(): raw=self._read_table()
        return {k['name']:raw[4*int(k['index'])+2]/10 for k in keymap.keys if raw[4*int(k['index'])+1]==2}

    def _write_table(self,raw):
        for p in packets(0x70,validate(raw)):
            self._send(p); time.sleep(.15)
        time.sleep(.5)

    def read_make_break(self):
        with self.transaction():
            return decode_table(self._read_table())

    def _write_verified(self, original, changed):
        if changed == original:
            return None
        self._require_write_version()
        folder = Path.home() / 'BOOG75-backups'
        folder.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder, prefix='trigger-', suffix='.bin', delete=False) as f:
            f.write(original); f.flush(); os.fsync(f.fileno()); backup = f.name
        try:
            self._write_table(changed)
            self._verify_transition(original, changed, self._read_table(), 'Trigger')
        except BaseException as exc:
            try:
                self._guarded_restore(original, changed, self._read_table, self._write_table, "Trigger")
            except BaseException as restore:
                self._lock_writes(restore)
                if self._broken_table is not None: self._broken_table(original, changed)
                raise IOError(f'Restore failed; Write Lock; backup: {backup}; {restore}') from exc
            if self.table_write_outcome == 'unknown':
                self.table_write_outcome = 'restored'
            raise IOError(f'Write failed; original restored; backup: {backup}') from exc
        self.table_write_outcome = 'verified'
        if self._after_table is not None: self._after_table(original, changed)
        return backup

    def set_make_break(self, indices, make_mm=None, break_mm=None, *, maximum=40, mode=None):
        if os.environ.get('BOOG75_ENABLE_WRITE') != '1':
            raise IOError('BOOG75 preview is read-only')
        with self.transaction():
            self.ensure_write_unlocked()
            original = self._read_table()
            changed = edit_table(original, indices, make_mm, break_mm, maximum, mode=mode)
            if 1 in original[1::4] or 1 in changed[1::4]:
                self._guard_plain_trigger_map(original, changed)
            backup = self._write_verified(original, changed)
            return {'keys': decode_table(changed), 'backup': backup}

    def _guard_plain_trigger_map(self, original, changed):
        # Fixed mode is only physically tested without advanced bindings.
        if any(m not in NORMAL_MODES for m in original[1::4]+changed[1::4]):
            raise IOError('Fixed mode requires an ordinary key table; remove advanced assignments first')
        self._check_remap_version()
        keymap = self._read_keymap_raw()
        if any(v in (0xda,0x98) for v in keymap[::2]):
            raise IOError('Fixed mode cannot be combined with advanced/macro references')
        if self._read_table()!=original or self._read_keymap_raw()!=keymap:
            raise IOError('Map/table changed before write; read again')

    def set_actuation(self, indices, mode, travel_mm, rt_press_mm=None, rt_release_mm=None):
        # Upstream Aether has a different trigger model (three distances).
        # Do not translate its RT toggle into undocumented BOOG75 mode bytes.
        if mode != 0:
            self._unsupported('rapid_trigger')
        return self.set_make_break(indices, travel_mm, maximum=34)

    def snapshot(self):
        with self.transaction():
            return self._read_table()

    def restore_profile(self, saved):
        return self.restore_combined(saved)

    def snapshot_combined(self):
        with self.transaction():
            return self._read_table(), self._read_rgb()

    def restore_combined(self, saved, rgb=None):
        validate(saved)
        if rgb is not None: validate_rgb(rgb)
        with self.transaction():
            self.ensure_write_unlocked()
            original = self._read_table()
            changed = bytearray(original)
            for i in range(81):
                a, b = original[4*i:4*i+4], saved[4*i:4*i+4]
                if a[1] in NORMAL_MODES and b[1] in NORMAL_MODES:
                    validate_trigger_record(*b[1:])
                    changed[4*i:4*i+4] = b
                elif a[1] != b[1]:
                    raise ValueError(f'Profile mode differs at key {i}; nothing written')
            changed = bytes(changed)
            if 1 in original[1::4] or 1 in changed[1::4]:
                self._guard_plain_trigger_map(original, changed)
            # Preflight both tables before making any change.
            old_rgb = self._read_rgb() if rgb is not None else None
            if rgb is not None and old_rgb != rgb:
                validate_rgb_write(old_rgb); validate_rgb_write(rgb)
            backup = self._write_verified(original, changed)
            result = {'keys': decode_table(changed), 'backup': backup}
            if rgb is not None:
                try:
                    light = self._set_rgb_raw(old_rgb, rgb)
                except Exception as exc:
                    if backup:
                        try:
                            self._guarded_restore(original, changed, self._read_table, self._write_table, 'Profile trigger')
                            if self._after_table is not None: self._after_table(changed, original)
                        except Exception as restore:
                            self._lock_writes(restore)
                            raise IOError(f'Profile rollback failed; Write Lock; trigger backup: {backup}; {restore}; RGB: {exc}') from exc
                    raise IOError(f'Profile failed; trigger settings unchanged or restored; RGB: {exc}') from exc
                result.update(rgb=light['rgb'], rgb_backup=light['backup'])
            return result

    def _read_command(self, cmd, payload, length, sequence=None):
        self._send(command_packet(cmd,payload))
        end=time.monotonic()+3
        while time.monotonic()<end:
            r=bytes(self._read_soft(65,200) or [])
            if len(r)==65 and r[0]==0: r=r[1:]
            if len(r)==64 and r[:2]==bytes([0,cmd]):
                if r[2] or r[3]!=length or sum(r)%256!=0x55 or (sequence is not None and r[4]!=sequence):
                    raise IOError(f'Unexpected 0x{cmd:02X} response: {r.hex(" ")}')
                return r[4:4+length]
        raise IOError(f'Command 0x{cmd:02X} read timeout')

    def read_version(self):
        with self.transaction():
            self._version_proof=None
            p=self._read_command(0x02,b'',8)
            version=dict(firmware=f'V{p[0] | p[1]<<4:02X}', protocol=f'V{p[5]:02X}', mcu2=f'V{p[6] | p[7]<<4:02X}')
            self._version_proof=self._connection_token() if version==SUPPORTED_VERSION else None
            return version

    def _read_keymap_raw(self):
        raw=b''.join(self._read_command(0x5B,bytes([seq]),length,seq)[1:]
                     for seq,length in [(0x30,59),(0x31,59),(0x32,47)])
        self.keymap_seen = validate_keymap(raw)
        return self.keymap_seen

    def read_keymap(self):
        with self.transaction():
            return decode_keymap(self._read_keymap_raw())

    def ensure_write_unlocked(self):
        if self.rgb_write_fault: raise IOError('Write Lock: communication fault; '+str(self.write_lock_reason or 'check keyboard in stock configurator'))

    def _require_write_version(self):
        self.ensure_write_unlocked()
        if self._version_proof != self._connection_token(): self._check_remap_version()

    def _check_remap_version(self):
        self._version_proof=None
        if self.read_version() != SUPPORTED_VERSION:
            raise IOError('Write blocked: only V30 / V11 / V18 is supported')

    def _write_keymap(self, raw):
        for p in keymap_packets(raw):
            self._send(p); time.sleep(.15)
        time.sleep(.5)

    def _verified_keymap(self, original, changed, backup):
        self._require_write_version()
        try:
            start=self.usb_trace.seq
            self._write_keymap(changed)
            self._verify_transition(original, changed, self._read_keymap_raw(), 'Keymap')
            if self.usb_trace.proof is not None:
                try:
                    for counter in self.usb_trace.counters(0x5a,start):
                        if not forward(self.usb_trace.proof,counter): raise IOError('Counter discontinuity')
                        self.usb_trace.proof=counter
                except IOError:
                    self.usb_trace.proof=None
        except BaseException as exc:
            try:
                self._guarded_restore(original, changed, self._read_keymap_raw, self._write_keymap, 'Keymap')
            except BaseException as restore:
                self._lock_writes(restore)
                raise IOError(f'Keymap restore failed; Write Lock; backup: {backup}; {restore}') from exc
            raise IOError(f'Keymap write failed; original restored; backup: {backup}') from exc

    def remap_key(self, index, expected, code):
        return self.remap_keys([(index,expected,code)])

    def remap_keys(self, changes):
        """Several keys in one checked write: (index, the code it has now, the new one)."""
        with self.transaction():
            self.ensure_write_unlocked()
            self._check_remap_version()
            original=self._read_keymap_raw(); changed=edit_keys(original,changes)
            if changed==original: return dict(keymap=decode_keymap(original),backup=None)
            backup=self._map_backup(original,changed,3)
            self._verified_keymap(original,changed,backup)
            return dict(keymap=decode_keymap(changed),backup=backup)

    @staticmethod
    def _map_backup(before, after, schema=2):
        # 3: a change by the person, Undo takes it back. 2: assignments that were put back, Undo passes them by. 1: one key, up to 2.0.13.
        folder=Path.home()/'BOOG75-backups'; folder.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder,prefix='keymap-',suffix='.json',delete=False,mode='w',encoding='utf-8') as f:
            json.dump(dict(schema=schema,before=before.hex(),after=after.hex()),f)
            f.flush(); os.fsync(f.fileno()); return f.name

    @staticmethod
    def last_remap(current):
        """(map before, file) of the newest change that made exactly this map, or None. Never anything of another configurator."""
        def age(p):
            try: return p.stat().st_mtime_ns
            except OSError: return 0
        for path in sorted((Path.home()/'BOOG75-backups').glob('keymap-*.json'),key=age,reverse=True):
            try:
                rec=json.loads(path.read_text(encoding='utf-8'))
                if rec['schema'] not in (1,3): continue
                before=validate_keymap(bytes.fromhex(rec['before'])); after=validate_keymap(bytes.fromhex(rec['after']))
                if after!=current or before==after or not all(can_remap(i,before[2*i:2*i+2],after[2*i:2*i+2]) for i in range(81) if before[2*i:2*i+2]!=after[2*i:2*i+2]): continue
            except (ValueError,TypeError,KeyError,OSError,IndexError): continue
            return before,path

    def restore_keymap(self, saved):
        """Ordinary assignments as in `saved`, in one checked write. Keys that are protected or special stay. (keymap, backup, keys left alone)"""
        saved=validate_keymap(saved)
        with self.transaction():
            self.ensure_write_unlocked()
            self._check_remap_version()
            original=self._read_keymap_raw(); changed=bytearray(original); left=[]
            for i in range(81):
                a,b=original[2*i:2*i+2],saved[2*i:2*i+2]
                if a==b: continue
                if can_remap(i,a,b): changed[2*i:2*i+2]=b
                else: left.append(i)
            changed=bytes(changed)
            if changed==original: return dict(keymap=decode_keymap(original),backup=None,left=left)
            backup=self._map_backup(original,changed)
            self._verified_keymap(original,changed,backup)
            return dict(keymap=decode_keymap(changed),backup=backup,left=left)

    def undo_remap(self):
        with self.transaction():
            self.ensure_write_unlocked()
            self._check_remap_version()
            current=self._read_keymap_raw(); found=self.last_remap(current)
            if found is None: raise IOError('No matching remap backup. Nothing written.')
            before,path=found
            self._verified_keymap(current,before,str(path))
            return dict(keymap=decode_keymap(before),backup=str(path))

    def write_layers(self, entries, step=lambda entry, confirmed: None):
        """Keys of the Fn layers: (layer, key, code), one command each. The keyboard only confirms that it came: it cannot read a layer back.
        step(entry, False) right before a command, step(entry, True) when it is confirmed. A lost answer ends the series, nothing is sent twice."""
        entries=list(entries); frames=[layer_packet(*e) for e in entries]        # all are checked before the first goes out
        with self.transaction():
            self.ensure_write_unlocked()
            self._check_remap_version()
            base=self._read_keymap_raw(); marks=False
            try:
                for e,p in zip(entries,frames):
                    step(e,False); marks=marks or base[2*e[1]]==0xDA
                    self._send(p); self._layer_answer(); step(e,True); time.sleep(.15)
            finally:
                # The command also takes the mark of DKS, Mod Tap or Toggle Key off the same key without Fn. The same map once more puts it back.
                if marks and not self.rgb_write_fault: self._verified_keymap(base,base,'none, the map stays the same')

    def _layer_answer(self):
        end=time.monotonic()+3
        while time.monotonic()<end:
            r=bytes(self._read_soft(65,200) or [])
            if len(r)==65 and r[0]==0: r=r[1:]
            if len(r)==64 and r[:2]==b'\x00\x1c':
                counter,proof=ack_counter(r,0x1c),self.usb_trace.proof
                if proof is not None: self.usb_trace.proof=counter if forward(proof,counter) else None
                return
        raise IOError('The keyboard did not confirm a key of the Fn layer')

    def _read_rgb(self):
        self._send(rgb_packet(0x19))
        end = time.monotonic()+3
        while time.monotonic()<end:
            r=bytes(self._read_soft(65,200) or [])
            if len(r)==65 and r[0]==0: r=r[1:]
            if len(r)==64 and r[:2]==b'\x00\x19':
                if r[2] or r[3]!=26 or sum(r)%256!=0x55:
                    raise IOError(f'Unexpected RGB response; writes disabled. Frame: {r.hex(" " )}')
                return validate_rgb(r[4:30])
        raise IOError('RGB read timeout; writes disabled')

    def read_rgb(self):
        with self.transaction(): return decode_rgb(self._read_rgb())

    def set_rgb(self, changes):
        with self.transaction():
            self.ensure_write_unlocked()
            original=self._read_rgb()
            return self._set_rgb_raw(original, edit_rgb(original, changes))

    def _set_rgb_raw(self, original, changed):
        original=validate_rgb(original); changed=validate_rgb(changed)
        if changed==original: return {'rgb':decode_rgb(original),'backup':None}
        validate_rgb_write(original); validate_rgb_write(changed)
        self._require_write_version()
        folder=Path.home()/'BOOG75-backups'; folder.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder,prefix='rgb-',suffix='.bin',delete=False) as f:
            f.write(original); f.flush(); os.fsync(f.fileno()); backup=f.name
        def write(raw):
            self._send(rgb_packet(0x18,raw)); time.sleep(.6)
        try:
            write(changed)
            self._verify_transition(original, changed, self._read_rgb(), 'RGB')
        except BaseException as exc:
            try:
                self._guarded_restore(original, changed, lambda: validate_rgb_write(self._read_rgb()), write, 'RGB')
            except BaseException as restore:
                self._lock_writes(restore)
                raise IOError(f'RGB restore failed; Write Lock; backup: {backup}; {restore}') from exc
            raise IOError(f'RGB write failed; original restored; backup: {backup}') from exc
        return {'rgb':decode_rgb(changed),'backup':backup}


def command_packet(cmd,payload=b''):
    # Only the two read-only diagnostic commands used in this release.
    if not ((cmd==0x02 and not payload) or (cmd==0x5B and payload in (b'0',b'1',b'2'))):
        raise ValueError('Invalid diagnostic request')
    p=bytearray(65); p[2]=cmd; p[4]=len(payload); p[5:5+len(payload)]=payload
    p[-1]=(0x55-sum(p[1:-1]))&255
    return bytes(p)


def validate_rgb(raw):
    if len(raw)!=26 or raw[0]>1 or raw[1]>15 or raw[2]>9 or raw[3]>3 or raw[4]>6:
        raise IOError('Unsupported RGB settings; writes disabled')
    return bytes(raw)


def validate_rgb_write(raw):
    raw=validate_rgb(raw)
    if raw[1] not in range(7):
        raise ValueError("Unsupported RGB effect: only 0–6 may be written. Use stock configurator to change unknown effects.")
    return raw


def rgb_packet(cmd, raw=b''):
    if cmd==0x19 and not raw: pass
    elif cmd==0x18: raw=validate_rgb_write(raw)
    else: raise ValueError('Invalid RGB command')
    p=bytearray(65); p[2]=cmd; p[4]=len(raw); p[5:5+len(raw)]=raw
    p[-1]=(0x55-sum(p[1:-1]))&255
    return bytes(p)


def decode_rgb(raw):
    raw=validate_rgb(raw)
    return dict(on=raw[0],effect=raw[1],brightness=raw[2],speed=3-raw[3],index=raw[4],
                colors=['#'+raw[i:i+3].hex() for i in range(5,26,3)])


def edit_rgb(raw,changes):
    import re
    out=bytearray(validate_rgb(raw))
    if not isinstance(changes,dict) or not changes or set(changes)-{'on','effect','brightness','speed','index','colors'}:
        raise ValueError('Invalid RGB fields')
    for i,(name,maximum) in enumerate([('on',1),('effect',6),('brightness',9),('speed',3),('index',6)]):
        if name in changes:
            v=changes[name]
            if type(v) is not int or not 0<=v<=maximum: raise ValueError(f'Invalid {name}')
            out[i]=3-v if name=='speed' else v
    if 'colors' in changes:
        colors=changes['colors']
        if not isinstance(colors,list) or len(colors)!=7 or any(not isinstance(c,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',c) for c in colors):
            raise ValueError('Expected seven RGB colors')
        out[5:]=bytes.fromhex(''.join(c[1:] for c in colors))
    return validate_rgb(out)

def can_remap(index, before, after):
    """Two entries (code, parameter) of a map: is this an ordinary change of an ordinary key?"""
    return index!=FN and not before[1] and not after[1] and before[0] in KEY_CODES and after[0] in KEY_CODES

def validate_keymap(raw):
    if len(raw)!=162: raise ValueError('Invalid keymap size')
    return bytes(raw)

def decode_keymap(raw):
    raw=validate_keymap(raw)
    return [dict(index=i,code=raw[2*i],parameter=raw[2*i+1]) for i in range(81)]

def edit_keymap(raw,index,expected,code):
    raw=validate_keymap(raw)
    if type(index) is not int or not 0<=index<81 or index==FN: raise ValueError('Protected or invalid physical key')
    if type(expected) is not int or type(code) is not int or expected not in KEY_CODES or code not in KEY_CODES: raise ValueError('Only ordinary assignments are supported')
    if raw[2*index]!=expected or raw[2*index+1]!=0: raise ValueError('Assignment changed or has a special parameter; read again')
    out=bytearray(raw); out[2*index]=code
    return bytes(out)

def edit_keys(raw,changes):
    changes=list(changes)
    if not 1<=len(changes)<=80 or len({c[0] for c in changes})!=len(changes): raise ValueError('Choose the keys to change, each of them once')
    for c in changes: raw=edit_keymap(raw,*c)
    return raw

def keymap_packets(raw):
    raw=validate_keymap(raw)
    for i in range(3):
        chunk=raw[i*58:(i+1)*58]; p=bytearray(65)
        p[2],p[4],p[5]=0x5a,len(chunk)+1,0x30+i
        p[6:6+len(chunk)]=chunk; p[-1]=(0x55-sum(p[1:-1]))&255
        yield bytes(p)


def layer_packet(layer,key,code):
    if not layer_ok(layer,key,code): raise ValueError('This key or assignment is not possible in the Fn layer')
    p=bytearray(65); p[2],p[4],p[5],p[6],p[7]=0x1c,4,layer,key,code
    p[-1]=(0x55-sum(p[1:-1]))&255
    return bytes(p)


def validate_outgoing(p):
    """Fail closed on unknown opcode, frame shape, checksum and command layout."""
    if not isinstance(p, (bytes, bytearray, memoryview)):
        raise ValueError('HID frame must be bytes')
    p=bytes(p)
    if len(p)!=65 or p[0]!=0 or p[1]!=0 or p[3]!=0 or sum(p[1:])%256!=0x55:
        raise ValueError('Invalid HID frame header, size or checksum')
    cmd,n=p[2],p[4]
    if cmd not in READ_COMMANDS | WRITE_COMMANDS: raise ValueError('Unknown BOOG75 command')
    if cmd in (0x02,0x19):
        if n!=0 or any(p[5:-1]): raise ValueError('Invalid read request')
    elif cmd==0x18:
        if n!=26 or any(p[31:-1]): raise ValueError('Invalid RGB packet length/padding')
        validate_rgb_write(p[5:31])
    elif cmd in (0x70,0x71,0x5A,0x5B):
        if cmd==0x5B:
            if n!=1 or p[5] not in (0x30,0x31,0x32) or any(p[6:-1]): raise ValueError('Invalid keymap read page')
        else:
            trigger=cmd in (0x70,0x71)
            page=p[5]-(0x60 if trigger else 0x30)
            size=324 if trigger else 162
            if not 0<=page<(6 if trigger else 3) or n!=min(58,size-page*58)+1 or any(p[5+n:-1]):
                raise ValueError('Invalid table page length/address/padding')
            if trigger:
                for i,v in enumerate(p[6:5+n],page*58):
                    if i%4==0 and v!=i//4: raise ValueError('Invalid trigger index')
                    if cmd==0x71 and i%4 and v: raise ValueError('Invalid trigger read payload')
    elif cmd==0x1C:
        if n!=4 or any(p[8:-1]) or not layer_ok(*p[5:8]): raise ValueError('Invalid Fn layer packet')
    elif cmd==0x34:
        from boog75_socd import packet
        pair=tuple(p[11:13]); clear=pair==(255,255)
        mode='socd' if p[8]==(2 if clear else 1) else 'rs'
        expected=packet(p[10]&3,bool(p[10]&128),clear=clear,pair=(46,48) if clear else pair,mode=mode)
        if p!=expected: raise ValueError('Invalid SOCD/Rappy Snappy packet')
    elif cmd==0x60:
        if n!=22 or not 0<=p[7]<(320//21): raise ValueError('Invalid advanced slot packet')
        if p[5]==0x10:
            from boog75_extra import mt_packet
            expected=bytearray(mt_packet(0,p[9],p[10],p[11]|p[12]<<8,p[13],p[15]))
            expected[7]=p[7]; expected[-1]=(0x55-sum(expected[1:-1]))&255
            if p!=bytes(expected): raise ValueError('Invalid Mod Tap packet')
        else:
            from boog75_dks import OUTPUTS, MASKS
            # DKS stock length byte is 0x16 despite four action rows through offset 28.
            if p[5:7]!=b'\x00\x04' or p[8]!=3 or not (1<=p[9]<p[10]<=36 and 1<=p[12]<p[11]<=36) or any(p[29:-1]):
                raise ValueError('Invalid DKS header/depths/padding')
            def masks(start=0):
                yield 0
                for a in range(start,4):
                    for b in range(a,4):
                        for tail in masks(b+1): yield MASKS[a][b-a] | tail
            allowed=set(masks()); used=set()
            for i in range(13,29,4):
                mask=p[i]|p[i+1]<<8; code=p[i+2]
                if p[i+3] or mask not in allowed or bool(code)!=bool(mask) or (code and (code not in OUTPUTS or code in used)):
                    raise ValueError('Invalid DKS action')
                if code: used.add(code)
            if not used: raise ValueError('Empty DKS action list')
    return p
