"""The keys with Fn, Fn + Shift and Fn + Shift + Alt, as the person set them (owner, 26.12.2026).

The keyboard keeps these three layers in Flash and works by them without Aether, but it cannot tell what is in them: its answer to
the reading command of the maker is a counter. So this file remembers what Aether has written, on top of the layers of the maker.
Another configurator may have written something else, that stays unknown, and the window says so.

A reset puts the layers of the maker back. Then the keys of the person wait in `lost` until a click in the window.
"""
import json
import logging
import os
import tempfile
from pathlib import Path

import boog75_light
from boog75_codes import LAYER_GROUPS, LAYER_HELD, LAYER_TARGETS, LAYERS, NAMES, layer_ok, options
from boog75_socd import PLAIN_CODES

log = logging.getLogger('aether.boog75.layers')
KEYS = 81


def good_entries(rows):
    """[[layer, key, code], ...], every key once, or ValueError."""
    if not isinstance(rows, (list, tuple)):
        raise ValueError('Invalid keys of the Fn layers')
    out = {}
    for r in rows:
        if not isinstance(r, (list, tuple)) or len(r) != 3 or not layer_ok(*r) or (r[0], r[1]) in out:
            raise ValueError('Invalid keys of the Fn layers')
        out[r[0], r[1]] = r[2]
    return out


def rows(keys):
    return [[*k, c] for k, c in sorted(keys.items())]


class Layers:
    def __init__(self, driver, path=None):
        self.driver = driver
        self.path = Path(path) if path else boog75_light.default_folder() / 'layers.json'
        self.keys = {}                      # (layer, key): code, only what differs from the maker
        self.unsure = set()                 # keys whose write was not confirmed: they hold the old code or the new one
        self.last = {}                      # what the keys of the last write had before it, for Undo
        self.lost = {}                      # what a reset of the keyboard has taken away
        try:
            d = json.loads(self.path.read_text(encoding='utf-8'))
            keys, last, lost = (good_entries(d[k]) for k in ('keys', 'last', 'lost'))
            unsure = {(a, b) for a, b in d['unsure'] if layer_ok(a, b, 0)}
            self.keys, self.last, self.lost, self.unsure = {k: c for k, c in keys.items() if c != LAYERS[k[0]][k[1]]}, last, lost, unsure
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def _save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix='.tmp')
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    json.dump(dict(schema=1, keys=rows(self.keys), unsure=sorted(self.unsure), last=rows(self.last), lost=rows(self.lost)), f)
                os.replace(tmp, self.path)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        except OSError as e:                # the keyboard has the keys already, so this is no failed write
            log.warning('Fn layers not saved: %s', e)

    def code(self, layer, key):
        return self.keys.get((layer, key), LAYERS[layer][key])

    def entries(self):
        """What differs from the maker, for a profile and for the snapshot before an update."""
        return rows(self.keys)

    def codes(self):
        return set(self.keys.values()) | set(self.lost.values())

    def put(self, wish):
        """These keys into the keyboard, also those that should have the code already: after another configurator that is the only way."""
        wish = good_entries(wish)
        if not wish:
            return
        before = {}

        def step(entry, confirmed):
            k, c = tuple(entry[:2]), entry[2]
            if not confirmed:               # saved first: if the program ends now, this key is the only doubtful one
                before[k] = self.code(*k)
                self.unsure.add(k)
                self._save()
                return
            self.unsure.discard(k)
            self.lost.pop(k, None)
            if c == LAYERS[k[0]][k[1]]:
                self.keys.pop(k, None)
            else:
                self.keys[k] = c
        try:
            self.driver.write_layers([(*k, c) for k, c in sorted(wish.items())], step)
        finally:
            if before:
                self.last = {k: c for k, c in before.items() if c != wish[k] or k in self.unsure}
                self._save()
        log.info('Fn layers: %d keys written', len(wish))

    def undo(self):
        if not self.last:
            raise ValueError('There is no write to take back')
        self.put(rows(self.last))
        self.last = {}
        self._save()

    def was_reset(self):
        """The keyboard has the layers of the maker again, after an update or a reset with Fn + Esc."""
        if self.keys or self.unsure:
            self.lost = {**self.lost, **self.keys}
            self.keys, self.unsure, self.last = {}, set(), {}
            self._save()
            log.info('Fn layers of the maker again, %d keys were lost', len(self.lost))

    def back(self, wish):
        """The keys that a reset has taken: put them back, or leave it as it is."""
        if wish:
            self.put(rows(self.lost))
        self.lost, self.last = {}, {}
        self._save()

    def toward(self, saved):
        """The writes that lead to this state, for a profile or the snapshot."""
        saved = good_entries(saved)
        keys = sorted(saved.keys() | self.keys.keys() | self.unsure)
        return [[*k, saved.get(k, LAYERS[k[0]][k[1]])] for k in keys if k in self.unsure or saved.get(k, LAYERS[k[0]][k[1]]) != self.code(*k)]

    def named(self, changes):
        """`toward` for a person: what the key has now and what it gets."""
        return [dict(layer=n, index=k, before=list(NAMES[self.code(n, k)][:2]), after=list(NAMES[c][:2])) for n, k, c in changes]

    def status(self):
        """For the window, from memory only."""
        return dict(maps={n: [dict(index=k, code=self.code(n, k), plain=LAYERS[n][k], own=PLAIN_CODES[k], unsure=(n, k) in self.unsure) for k in range(KEYS)] for n in LAYERS},
                    held={n: sorted(v) for n, v in LAYER_HELD.items()}, options=options(LAYER_TARGETS, LAYER_GROUPS),
                    names={c: list(NAMES[c]) for m in LAYERS.values() for c in m}, undo=bool(self.last), lost=len(self.lost))
