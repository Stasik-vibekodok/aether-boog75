"""Lonely presses: a short press after a long silence, with silence again after it.

This is how the false presses of older firmware looked. Only such a press is written down: its key and its time, the
last 50. No other press is ever stored. Listening is that of boog75_keys: Windows Raw Input, no USB traffic.
Keys that people press alone on purpose are not counted: Esc, Shift, Ctrl, Alt, Win, Fn and the space bar. A key that
was pressed to wake the PC is listed too, the program cannot tell it from a false one, and the window says so.
"""
import json
import logging
import math
import threading
import time
from datetime import datetime
from pathlib import Path

import boog75_light
from boog75_full_profiles import atomic

log = logging.getLogger('aether.boog75.lonely')
BEFORE_S, AFTER_S, SHORT_S, MOST = 300.0, 60.0, 1.0, 50
NOT_COUNTED = frozenset((0, 59, 70, 72, 73, 74, 75, 76, 77))     # Esc, Shift, Shift, Ctrl, Win, Alt, Space, Alt, Fn


class Lonely:
    def __init__(self, light, path=None, clock=time.monotonic, now=datetime.now, timer=threading.Timer):
        self.light, self.clock, self.now, self._timer = light, clock, now, timer
        self.path = Path(path) if path else boog75_light.default_folder() / 'lonely.json'
        self.on, self.list = True, []
        self.listening = False
        self.paused = False
        self._last = math.inf               # last event of any key; the silence before the program started is not known
        self._down = None                   # the press after a silence that is still held: key, since when, its time
        self._wait = None                   # a short one: key, its time, when it was let go
        self._alarm = None
        self._lock = threading.Lock()
        try:
            d = json.loads(self.path.read_text(encoding='utf-8'))
            self.on = d['on'] is not False
            self.list = [[k, t] for k, t in d['list'] if type(k) is int and 0 <= k < 81 and isinstance(t, str)][-MOST:]
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def _save(self):
        try:
            atomic(self.path, dict(schema=1, on=self.on, list=self.list))
        except OSError as e:
            log.warning('lonely presses not saved: %s', e)

    # -- listening, from any thread
    def pause(self):
        with self._lock:
            self.paused = True
            self._forget(math.inf)
        self.stop()

    def resume(self):
        if self.paused:
            self.paused = False
            self.start()

    def start(self):
        if self.on and not self.paused:
            with self._lock:
                self._forget(self.clock())
            self.light.watcher = self.event
            self.listening = self.light._listen(True, 'lonely')

    def stop(self):
        self.light.watcher = None
        self.light._listen(False, 'lonely')
        self.listening = False
        with self._lock:
            self._settle(self.clock())
            self._forget(math.inf)

    def set(self, on):
        if on == self.on:
            return
        self.on = on
        (self.start if on else self.stop)()
        with self._lock:
            self._save()

    def clear(self):
        with self._lock:
            self.list = []
            self._save()

    def status(self):
        with self._lock:
            self._settle(self.clock())
            return dict(on=self.on, listening=self.listening, list=[dict(key=k, at=t) for k, t in reversed(self.list)], most=MOST)

    # -- from the thread that listens to keys
    def event(self, pressed, key):
        now = self.clock()
        with self._lock:
            if self.paused or not self.on:
                return
            self._settle(now)
            self._wait = None                       # something else came within the minute
            if self._alarm is not None:
                self._alarm.cancel()
                self._alarm = None
            if pressed:
                alone = now - self._last >= BEFORE_S and self._down is None and key not in NOT_COUNTED
                self._down = (key, now, self.now().isoformat(timespec='seconds')) if alone else None
            elif self._down is not None:
                k, since, at = self._down
                self._down = None
                if k == key and now - since < SHORT_S:
                    self._wait = k, at, now
                    self._alarm = self._timer(AFTER_S + 1, self._look)
                    self._alarm.daemon = True
                    self._alarm.start()
            self._last = now

    def _look(self):
        with self._lock:
            self._settle(self.clock())

    def _settle(self, now):
        """The minute after a short press is over and nothing followed: it was alone."""
        if self._wait is not None and now - self._wait[2] >= AFTER_S:
            self.list = [*self.list, [self._wait[0], self._wait[1]]][-MOST:]
            self._wait = None
            self._save()
            log.info('a lonely press was written down')

    def _forget(self, last):
        self._last, self._down, self._wait = last, None, None
        if self._alarm is not None:
            self._alarm.cancel()
            self._alarm = None
