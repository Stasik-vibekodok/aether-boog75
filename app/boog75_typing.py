"""Mistakes in the typing field of the key test, as numbers and nothing else, for every firmware on its own.

What was typed never gets here: the window sends only how many. A mark from a few lines is chance, so the window says
that a comparison of two firmwares takes thousands of characters.
"""
import json
import logging
from datetime import date
from pathlib import Path

import boog75_light
from boog75_full_profiles import atomic

log = logging.getLogger('aether.boog75.typing')
# typed characters, extra, missed, wrong, the same letter twice, extra letter right after a key whose movement pulls it
FIELDS = ('chars', 'extra', 'missed', 'wrong', 'twice', 'after')
MOST = 20_000                       # more than this at once is no typing


class Typing:
    def __init__(self, path=None):
        self.path = Path(path) if path else boog75_light.default_folder() / 'typing.json'
        self.by = {}
        try:
            for name, d in json.loads(self.path.read_text(encoding='utf-8'))['by'].items():
                if isinstance(name, str) and all(type(d[f]) is int and d[f] >= 0 for f in FIELDS):
                    self.by[name] = {**{f: d[f] for f in FIELDS}, 'since': str(d['since'])[:10]}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            self.by = {}

    def _save(self):
        try:
            atomic(self.path, dict(schema=1, by=self.by))
        except OSError as e:
            log.warning('typing numbers not saved: %s', e)

    def add(self, name, numbers):
        if not isinstance(numbers, dict) or set(numbers) != set(FIELDS) or any(type(v) is not int or not 0 <= v <= MOST for v in numbers.values()):
            raise ValueError('Invalid typing numbers')
        if not any(numbers.values()):
            return
        d = self.by.setdefault(name, {**dict.fromkeys(FIELDS, 0), 'since': date.today().isoformat()})
        for f in FIELDS:
            d[f] += numbers[f]
        self._save()

    def clear(self, name):
        """One firmware, or all of them with None."""
        if name is None:
            self.by = {}
        elif name in self.by:
            del self.by[name]
        else:
            raise ValueError('Nothing to clear')
        self._save()

    def status(self, name):
        rows = [dict(name=n, **d) for n, d in self.by.items()]
        return dict(name=name, rows=sorted(rows, key=lambda r: (r['name'] != name, r['name'])))
