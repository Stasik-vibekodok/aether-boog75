"""Press and Release as the person set them, so that a reset of the keyboard is noticed.

A firmware update puts all 81 keys back to 1.0/1.0 without a word. The program sends the own first
press points again by itself, so it looks as if everything had stayed. This file remembers the last
confirmed table and compares it with what the keyboard holds.

No USB traffic: the table comes from reads that happen anyway (`driver.table_seen`). The old values
go back only after a click in the window. Keys with DKS, Mod Tap or Toggle Key are left out, their
distances belong to the journal of Advanced Keys.
"""
import json
import logging
import os
import tempfile
from datetime import datetime
from pathlib import Path

import boog75_light
from drivers.boog75 import NORMAL_MODES, is_reset, validate

log = logging.getLogger('aether.boog75.distances')
KEYS = 81


class Distances:
    def __init__(self, driver, path=None):
        self.driver = driver
        self.path = Path(path) if path else boog75_light.default_folder() / 'distances.json'
        self.want = None                    # the table as set, None before the first reading
        self.unsaved = False
        self._writes = []                   # writes of the running operation and what was wanted before each
        self.broken = None                  # when a write of ours broke off and could not be taken back
        self._then = None                   # the table that was read last before that
        try:
            d = json.loads(self.path.read_text(encoding='utf-8'))
            self.want = validate(bytes.fromhex(d['table']))
            self.broken = d['broken'] if isinstance(d.get('broken'), str) else None
        except (OSError, ValueError, KeyError, TypeError):
            pass
        driver._after_table = self.wrote
        driver._broken_table = self.broke

    def _save(self, want, broken=None):
        if not self.unsaved and (want, broken) == (self.want, self.broken):
            return
        self.want, self.broken = want, broken
        if want is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix='.tmp')
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    json.dump({'schema': 1, 'table': want.hex(), **({'broken': broken} if broken else {})}, f)     # 2.0.12 reads only the table
                os.replace(tmp, self.path)
                self.unsaved = False
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        except OSError as e:                # the keyboard has the values already, so this is no failed write
            self.unsaved = True
            log.warning('distances not saved: %s', e)

    def retry_save(self):
        if self.unsaved:
            self._save(self.want, self.broken)

    def _merge(self, table, keys):
        """What is wanted, with `keys` taken from `table`."""
        want = bytearray(self.want or table)
        for i in keys:
            want[4*i:4*i+4] = table[4*i:4*i+4]
        return bytes(want)

    def wrote(self, before, after):
        """The keyboard confirmed a write. Only the changed keys are news: after a reset the others still wait for a decision."""
        if self._writes and self._writes[-1][:2] == (after, before):
            want = self._writes.pop()[2] or after       # that write was taken back
        else:
            self._writes = [*self._writes[-9:], (before, after, self.want)]
            want = self._merge(after, [i for i in range(KEYS) if after[4*i:4*i+4] != before[4*i:4*i+4]])
        self._save(want)

    def broke(self, before, after):
        """A write broke off, and the old table could not be put back: some keys may hold the new values."""
        self._then = getattr(self.driver, 'table_seen', None)
        self._save(self.want or before, datetime.now().isoformat(timespec='seconds'))

    def keep(self, keys=None):
        """What the keyboard holds now is right, for all keys or for these."""
        self._writes = []
        if self.driver.table_seen is not None:
            table = self.driver.table_seen[0]
            self._save(table if keys is None else self._merge(table, keys))
        elif self.broken:
            self._save(self.want)

    def start(self):
        """The first reading ever: there is nothing to compare with yet."""
        if self.want is None:
            self.keep()

    def _lost(self, table):
        if self.want is None:
            return []
        return [i for i in range(KEYS) if self.want[4*i:4*i+4] != table[4*i:4*i+4]
                and self.want[4*i+1] in NORMAL_MODES and table[4*i+1] in NORMAL_MODES]

    def back(self, table):
        """This table with the lost keys as they were set."""
        new = bytearray(table)
        for i in self._lost(table):
            new[4*i:4*i+4] = self.want[4*i:4*i+4]
        return bytes(new)

    def report(self):
        """For the window, from memory only. `lost`: keys that hold something else, with the values that were set.
        `old`: the keyboard was away since its table was read, so the window may show what is no longer there."""
        seen = getattr(self.driver, 'table_seen', None)
        if seen is None:
            return dict(lost=[], reset=False, old=False, broken=self.broken, unsaved=self.unsaved)
        table, link = seen
        lost = [dict(index=i, mode=self.want[4*i+1], make=self.want[4*i+2]/10, release=self.want[4*i+3]/10) for i in self._lost(table)]
        if self.broken and not lost and seen is not self._then:
            self._save(self.want)               # read again since: everything is as it was set
        return dict(lost=lost, reset=bool(lost) and is_reset(table), old=link != self.driver._connection_token(), broken=self.broken, unsaved=self.unsaved)
