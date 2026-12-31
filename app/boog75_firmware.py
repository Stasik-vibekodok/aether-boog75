"""Which firmware the keyboard has, what a HEX file is, and what a firmware update has changed in the settings.

R139 and R140 share a CAL1 reply. Keep them grouped until the user identifies the installed firmware. An update puts Press, Release, modes and assignments back to those of the maker.
A snapshot taken before shows afterwards what is different. Everything goes back only after a click in the window.
"""
import base64
import copy
import hashlib
import json
import logging
from datetime import datetime
from pathlib import Path

import boog75_light
from boog75_bindings import Bindings
from boog75_full_profiles import FullProfiles, atomic, portable, unhex
from boog75_layers import good_entries
from apv1_codec import decode
from boog75_points import ADAPTIVE, BOTTOM, FN, KEYS, good_fine
from drivers.boog75 import NORMAL_MODES, can_remap, validate, validate_keymap, validate_rgb

log = logging.getLogger('aether.boog75.firmware')

# SHA-256 -> name and what to say about it. The same list as in docs/SAFETY.md, a test compares the two.
# new: made and checked on the model, never on the keyboard. good: may stay on the keyboard. old: was on it, newer ones are better. odd: never was on it, or only for a measurement.
# 2mm, nolight, replaced: must not be installed, and why.
KNOWN = {
    'a04883e3c2c4bf8a7ce3dfd9d2b81f65e7a5ab109892efbfad893a39a267e463': ('R140', 'new'),
    '0df7c0aeb78821a0d40a9ce57545fb7740a6aa95391b9321e815442ac191414b': ('R139', 'new'),
    '5e851e3073d02daa4baf21d1f8b74d5862efddc6ac4f5ea8b05d516612293c27': ('R138', 'good'),
    '1c12a58e9473cfc20c7df79f0515dff69d6306450aef807d0de695c4d40489df': ('R137', 'good'),
    'd04505074d4ecbfd0bca1e36674491244be3acac98456350c1cdf10a7102b05b': ('R136', 'good'),
    '6c1609bb2e31fa3a34d3e385c198cc0870634679f8aab025851e8f6d056f3058': ('R135', 'good'),
    'a075002e233560d1ac73c2e1fc2f0b5da84a79c6097406b8ac1cc238b8d26da7': ('R134', 'good'),
    '4ac11008865c5c195314ac9e1bd7c9185cc66d3d140dc64ab00636b607d82666': ('R133', 'odd'),
    'f69c143ac6bb74d5a29e045fce8c5edc01087e9acd3dd4500332cf244e7bd497': ('R132', '2mm'),
    'ffbdc62be9f8f7162dab79a3459643d214d8b26bb9d65572a2ab426c08078eb7': ('R131', '2mm'),
    'fff101c8415477157b5987d8e90c6a3e9eb53eef54f7f116d3dd0c1ce7ae4883': ('R130', '2mm'),
    '83aaefe6c9bf9fabdcc19e62509617a0b9dabc516b5d079ad62afe3c8a491fa0': ('R129', 'odd'),
    '5367b64c56d03b48994d4c1699181a7b517b41d07afdda24c11d13f0ad30a4e9': ('R128', 'old'),
    '5c8475c9aa544c41dd5311f182ee5c1a1e37e2158dffdb6deba75f4334d34a36': ('R127', 'nolight'),
    'c6d48099bfcd0fa2fed1f6cdd7ad35a80797542dc82e73d40c943d5a0c08351a': ('N126', 'odd'),
    '9ea48721540370260341f200254bad50925ee591dfb60c86b8aaa298f1f6bcf9': ('R126', 'old'),
    '2899b749a190d297eb4bfdfe41b1aa2f76d96c0113990b0e4cb6fe49654c39d7': ('R125', 'old'),
    'd871f0e26d36f5894a9c4e8c032c2a203c6002bf7a2706aa27d428906d7dd669': ('R124', 'replaced'),
    '9b48b267bf9f93e2551fa162e0a27a0aab930e66bf31eb2c70560474d3d602b8': ('R123', 'odd'),
    '69d6501118849d5c8f48e98695f7637b8bc892100dcd8e8fed038e7dcb8595cc': ('R122', 'old'),
    'ee2d1acf07c59671571c4cd0f4c69b5f01124c0c863acd69f4d470c2ea9a26e6': ('R104', 'old'),
    'f8fa24db601fc8d4f7ef68873b4608ed820a57016aee3ded9483a75650d2b079': ('DW01', 'old'),
}
NEVER = ('2mm', 'nolight', 'replaced')
SHARED = 'R139 / R140'
NAMES = tuple(n for n, _ in KNOWN.values()) + (SHARED, 'other')
UNKNOWN = 'unknown'
HEX_BYTES = 4_000_000


def check_file(name, data):
    """`data` is the file as base64. Nothing is stored or sent anywhere, only the fingerprint is compared."""
    if not isinstance(name, str) or not isinstance(data, str) or len(data) > HEX_BYTES * 4 // 3 + 4:
        raise ValueError('This is no firmware file')
    raw = base64.b64decode(data, validate=True)
    sha = hashlib.sha256(raw).hexdigest()
    known, verdict = KNOWN.get(sha, (None, 'unknown' if raw[:1] == b':' else 'nohex'))
    return dict(file=Path(name.replace('\\', '/')).name[:120], sha=sha, size=len(raw), name=known, verdict=verdict,
                stop=verdict in NEVER or verdict == 'nohex')


def _load(path):
    try:
        d = json.loads(path.read_text(encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _now():
    return datetime.now().isoformat(timespec='seconds')


class Firmware:
    """The name the person gave, and whether to ask for it now."""

    def __init__(self, path=None):
        self.path = Path(path) if path else boog75_light.default_folder() / 'firmware.json'
        d = _load(self.path)
        self.name = d['name'] if d.get('name') in NAMES else UNKNOWN
        # Old builds also persisted their implicit R138 when only a file was checked.
        if self.name == 'R138' and not d.get('at') and not d.get('source'):
            self.name = UNKNOWN
        self.source = d.get('source') if d.get('source') in ('manual', 'device') else 'legacy'
        if self.name == UNKNOWN:
            self.source = 'unknown'
        self.unsaved = False
        self.uncertain = self.name != UNKNOWN
        self._connection = None
        # Older builds could have silently replaced a manual R140 label with R139.
        self.confirmed = d.get('confirmed') is True and self.name in ('R139', 'R140')
        self.at = d['at'] if isinstance(d.get('at'), str) else None
        self.ask = d.get('ask') is True
        self.told = d.get('told') is True           # this reset is known, do not ask again for it
        self.picked = d['picked'] if d.get('picked') in NAMES else None     # the file checked last, a guess for the answer
        self._covered = False                       # an update was seen, the reset it leaves needs no second question
        self._noted = self._link = None

    def _save(self):
        try:
            atomic(self.path, dict(schema=1, name=self.name, source=self.source, at=self.at, ask=self.ask, told=self.told, picked=self.picked, confirmed=self.confirmed))
            self.unsaved = False
        except OSError as e:
            self.unsaved = True
            log.warning('firmware name not saved: %s', e)

    def retry_save(self):
        if self.unsaved:
            self._save()

    def connected(self, token):
        if token != self._connection:
            first = self._connection is None
            self._connection = token
            if first and not self.uncertain:
                return
            if self.source == 'device':
                self.name, self.source, self.at = UNKNOWN, 'unknown', None
            self.uncertain = self.name != UNKNOWN

    @property
    def current(self):
        """Only attribute new samples to a version known for this connection."""
        return UNKNOWN if self.uncertain else self.name

    def say(self, name):
        if name not in NAMES:
            raise ValueError('Unknown firmware')
        self.confirmed = name in ('R139', 'R140')
        self.source, self.uncertain = 'manual', False
        self.name, self.at, self.ask, self.picked = name, _now(), False, None
        self._save()

    def heard(self, number):
        """R139 and R140 both report 139 for CAL1. Checking a HEX is not an installation."""
        if number == 139 and self.confirmed and not self.ask:
            self.uncertain = False
            return
        name = SHARED if number == 139 else f'R{number}'
        if name in NAMES and (self.ask or self.name != name or self.uncertain):
            self.name, self.at, self.ask, self.picked = name, _now(), False, None
            self.source, self.confirmed, self.uncertain = 'device', False, False
            self._save()

    def pick(self, name):
        if name in NAMES and name != self.picked:
            self.picked = name
            self._save()

    def updated(self):
        """The boot loader was there and the keyboard is back."""
        self.name, self.source, self.at, self.uncertain = UNKNOWN, 'unknown', None, False
        self.confirmed = False
        self.ask = self._covered = True
        self._save()

    def note(self, seen, reset):
        """The last table that was read (table, connection), and whether it is that of a reset keyboard.
        A reset without the keyboard having been away is Fn at work, not an update. True: a reset nobody has heard of yet."""
        if seen is None or seen is self._noted:
            return False
        fresh = reset and not self.told and not self._covered
        self._noted, before = seen, (self.ask, self.told)
        if not reset:
            self._link, self.told = seen[1], False
        else:
            if not self.told and not self._covered and seen[1] != self._link:
                self.ask = True
            self.told = True
        self._covered = False
        if before != (self.ask, self.told):
            self._save()
        return fresh

    def status(self):
        return dict(name=self.name, at=self.at, ask=self.ask, guess=self.picked or self.name, names=list(NAMES),
                    source=self.source, uncertain=self.uncertain, unsaved=self.unsaved)


# ---- the snapshot -----------------------------------------------------------
class Snapshot:
    """All settings that can be read from the keyboard, and the files with those that only the PC knows."""
    PARTS = ('triggers', 'keymap', 'points', 'light', 'layers')

    def __init__(self, driver, points, path=None, layers=None):
        self.driver, self.points, self.layers = driver, points, layers
        self.path = Path(path) if path else boog75_light.default_folder() / 'snapshot.json'

    def load(self):
        """The saved one, checked, or None."""
        try:
            d = json.loads(self.path.read_text(encoding='utf-8'))
            validate(unhex(d['table'], 324)); validate_keymap(unhex(d['map'], 162))
            if d['rgb'] is not None:
                validate_rgb(unhex(d['rgb'], 26))
            live = d['points']['live']
            if live is not None:
                if len(live) != KEYS or any(type(v) is not int or not 0 <= v <= 255 for v in live):
                    raise ValueError('points')
                if live[FN]:
                    raise ValueError('Fn cannot have a first press point')
                good_fine(d['points']['fine'])
            good_entries(d.get('layers', []))           # up to 2.15.0 there were none: then they are not compared
            if d['schema'] != 1 or not isinstance(d['bindings'], list) or not isinstance(d['at'], str) or not isinstance(d['firmware'], str):
                raise ValueError('snapshot')
            return d
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _read(self):
        """What the keyboard holds now. Only reads that the screens use anyway."""
        d = self.driver
        points = self.points.read()                 # reads the table and the assignments too
        with d.transaction():
            version = d.read_version()
            table, keymap = d._read_table(), d._read_keymap_raw()
            try:
                rgb = d._read_rgb()
            except IOError as e:
                log.info('snapshot without the built-in light: %s', e)
                rgb = None
        live = list(self.points.live) if points['state'] == 'ready' else None
        return dict(version=version, table=table, map=keymap, rgb=rgb, live=live, fine=points['fine'])

    def take(self, program, firmware):
        FullProfiles(self.driver).guard()
        now = self._read(); managed = Bindings(self.driver).status()
        # _read itself can be the first request for the firmware number.
        firmware.connected(self.driver._connection_token())
        firmware.heard(self.points.number)
        source = 'unknown' if firmware.uncertain else firmware.source
        firmware = firmware.current
        files, folder = {}, self.path.parent
        for p in (folder / 'effects.json', folder / 'points.json', folder / 'distances.json', folder / 'macros.json', folder / 'layers.json', Path(managed['journal']), Path(managed['journal']).with_name('advanced-off.json')):
            try:
                files[p.name] = p.read_text(encoding='utf-8')
            except (OSError, ValueError):
                pass
        fine = {k: v for k, v in now['fine'].items() if k != 'state'}
        atomic(self.path, dict(schema=1, at=_now(), program=program, firmware=firmware, firmware_source=source, version=now['version'], table=now['table'].hex(), map=now['map'].hex(),
                               rgb=now['rgb'] and now['rgb'].hex(), points=dict(live=now['live'], fine=fine), bindings=portable(managed['records']), files=files,
                               **(dict(layers=self.layers.entries()) if self.layers else {})))
        log.info('snapshot of all settings, firmware %s', firmware)

    def summary(self):
        d = self.load()
        if d is None:
            return None
        table, live = bytes.fromhex(d['table']), d['points']['live']
        return dict(at=d['at'], firmware=d['firmware'], program=d.get('program'), light=d['rgb'] is not None, bindings=len(d['bindings']),
                    points=None if live is None else sum(1 for v in live if decode(v)[0]),
                    own=sum(1 for i in range(KEYS) if table[4*i+1:4*i+4] != bytes((2, 10, 10))))

    def compare(self):
        """Every difference between the snapshot and the keyboard as it is now."""
        old = self.load()
        if old is None:
            raise ValueError('There is no snapshot to compare with')
        now = self._read()
        a, b = bytes.fromhex(old['table']), now['table']
        m, n = bytes.fromhex(old['map']), now['map']

        def record(t, i):
            return dict(mode=t[4*i+1], make=t[4*i+2]/10, release=t[4*i+3]/10)
        triggers = [dict(index=i, before=record(a, i), after=record(b, i), back=a[4*i+1] in NORMAL_MODES and b[4*i+1] in NORMAL_MODES)
                    for i in range(KEYS) if a[4*i:4*i+4] != b[4*i:4*i+4]]
        keymap = [dict(index=i, before=m[2*i], after=n[2*i], special=[m[2*i+1], n[2*i+1]], back=can_remap(i, n[2*i:2*i+2], m[2*i:2*i+2]))
                  for i in range(KEYS) if m[2*i:2*i+2] != n[2*i:2*i+2]]
        was, live = old['points']['live'], now['live']
        points, fine, choice = [], dict(adaptive=[], bottom=[], numbers=False, usual=[]), bool(self.points.choice)
        if was is not None and live is not None:
            pairs = [(i, decode(x), decode(y)) for i, (x, y) in enumerate(zip(was, live))]
            points = [dict(index=i, before=x[0], after=y[0]) for i, x, y in pairs if x[0] != y[0]]
            fine = dict(adaptive=[i for i, x, y in pairs if (x[1] ^ y[1]) & ADAPTIVE], bottom=[i for i, x, y in pairs if (x[1] ^ y[1]) & BOTTOM],
                        numbers=good_fine(old['points']['fine']) != good_fine(now['fine']), usual=[i for i, x, y in pairs if x[2] != y[2]])
        managed = Bindings(self.driver).status()
        here = portable(managed['records'])
        gone = [r for r in old['bindings'] if r not in here or managed['pair_unknown'] and r['kind'] in ('socd', 'rs')]
        rgb_silent = old['rgb'] is not None and now['rgb'] is None
        light = old['rgb'] is not None and now['rgb'] is not None and old['rgb'] != now['rgb'].hex()
        layers = self.layers.toward(old['layers']) if self.layers and 'layers' in old else []
        return dict(at=old['at'], firmware=old['firmware'], triggers=triggers, keymap=keymap, points=points, fine=fine, light=light, bindings=copy.deepcopy(gone), layers=self.layers.named(layers) if layers else [],
                    rgb_silent=rgb_silent, points_silent=was is not None and live is None, usual_silent=bool(fine['usual']) and not choice,
                    parts=[p for p, on in zip(self.PARTS, (any(x['back'] for x in triggers), any(x['back'] for x in keymap),
                                                           bool(points or fine['adaptive'] or fine['bottom'] or fine['numbers'] or fine['usual'] and choice), light, bool(layers))) if on],
                    same=not (rgb_silent or was is not None and live is None or triggers or keymap or points or fine['adaptive'] or fine['bottom'] or fine['numbers'] or fine['usual'] or light or gone or layers))

    # -- back to the keyboard, one part at a time and only after a click
    def table(self, now):
        """This table with the ordinary keys as in the snapshot."""
        old, new = bytes.fromhex(self.load()['table']), bytearray(now)
        for i in range(KEYS):
            if old[4*i+1] in NORMAL_MODES and new[4*i+1] in NORMAL_MODES:
                new[4*i:4*i+4] = old[4*i:4*i+4]
        return bytes(new)

    def points_back(self):
        old = self.load()['points']
        if old['live'] is None:
            return
        eligible = self.points.read()['eligible']
        if self.points.live is None:
            raise IOError('This firmware has no own points. Firmware R125 or newer is needed.')
        want = {}
        for i, (x, y) in enumerate(zip(old['live'], self.points.live)):
            if decode(x)[0] != decode(y)[0]:
                want.setdefault(decode(x)[0], []).append(i)
        for value, keys in sorted(want.items()):
            self.points.set(keys, value)
        fine = good_fine(old['fine'])
        if fine != good_fine(self.points.fine) or any(decode(x)[1] != decode(y)[1] for x, y in zip(old['live'], self.points.live)):
            self.points.set_fine(fine)
        for on in (True, False) if self.points.choice else ():
            keys = [i for i in eligible if decode(old['live'][i])[2] != decode(self.points.live[i])[2] and decode(old['live'][i])[2] is not on]
            if keys:
                self.points.set_continuous(keys, on)
