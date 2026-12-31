"""Host-rendered lighting effects for BOOG75 with the R104 firmware.

The PC computes every frame. The keyboard only keeps the current one in RAM,
so nothing here writes Flash or stored settings. When frames stop, for any
reason, the firmware lease runs out and the stock wave comes back.

LightSession  one identified, verified streaming session over the open device
LightService  background thread: start, pause for settings, resume, stop
"""
import json
import logging
import math
import os
from pathlib import Path
import random
import re
import secrets
import struct
import tempfile
import threading
import time
import zlib
from collections import deque
from functools import lru_cache, partial

import boog75_shows as shows
from boog75_screen import AREAS, Plan, Screen
import boog75_stock as stock
from boog75_keys import KeyWatch, OTHER
from boog75_update import KeyboardAway
from boog75_socd import BASE_CODES, PLAIN_CODES  # noqa: F401  BASE_CODES for the tests

log = logging.getLogger("aether.light")

KEYS, FRAME = 81, 243
REACTIVE = ('flash', 'ripple', 'reveal', 'trail', *shows.PRESSED)        # drawn from key presses
DEPTH = ('pressure', 'heat', 'surge', 'trigger', 'magnet', 'mixing')     # drawn from key depth, asked once per frame
FIELDS = ('flow', 'pulse', 'noise', 'spiral')            # backgrounds in a palette or two own colours (24.12.2026, as in Wootility)
SCENES = ('comet', 'tide', 'orbit', 'contour', 'scan', *REACTIVE, *DEPTH, *stock.NAMES, *FIELDS, *shows.BASES, *shows.MOVING)
PERIOD = {'comet': 24, 'tide': 24, 'orbit': 24, 'contour': 32}
# Several effects at once (owner, 22.12.2026). Drawn in this order, backgrounds first,
# whatever the order of choice: what a key does is never hidden by a background.
BOARD = ('cycle', 'solid', 'wave', 'breath', 'spin', *FIELDS, *shows.BASES)      # the base: these light every key, so only one of them can be seen
# The trail lies above the lights by depth: below them its key was hidden while it was pressed (owner, 25.12.2026).
ORDER = (*BOARD, 'tide', 'contour', *shows.MOVING, 'comet', 'orbit', 'snake', 'scan', 'reveal', 'heatmap', 'pressure', 'heat', 'mixing', 'magnet',
         'trail', 'cross', 'ripple', 'splash', 'surge', 'lightning', 'flash', 'trigger')
TOGETHER = 4                # the base and three effects on it. Up to 2.0.13 it was 3 in all
TWINS = ('reveal', 'pressure')                  # of these two only one at once: they would look like one
# The base "My colours" and its page are gone (owner, 26.12.2026). Old settings may still name it: a rainbow that runs is "Wave".
GONE = dict(layers='flow')
# Lights at the key that can take their colour from the base (owner, 25.12.2026). Not those whose colours tell something.
BASED = ('scan', 'reveal', 'pressure', 'magnet', 'trail', 'cross', 'ripple', 'splash', 'surge', 'lightning', 'flash')
LOCAL = ('flash', 'ripple', 'surge', 'trigger', 'magnet', 'mixing', *shows.PRESSED)  # dark at rest unless changed in TUNE, light starts at the key
# Rainbow speed -> frames per full turn: 16.2, 12, 9, 6, 4.5 and 3 s. The colour
# moves on every frame (5 packets per 75 ms), as the owner chose on 22.12.2026: at half
# that rate fast turns looked jerky. Faster means a larger colour step, not more USB.
SPECTRUM = {1: 216, 2: 160, 3: 120, 4: 80, 5: 60, 6: 40}
SPEED = 4
# 48 screen colours at equal visible distances, always with one LED channel at full power.
# The same circle at every speed: the owner rejected both paler colours and a different
# set of colours for fast turns.
RAINBOW = [[int(c[i:i+2], 16) for i in (0, 2, 4)] for c in (
    'ff0000 ff3b00 ff5600 ff6d00 ff8300 ff9700 ffab00 ffbf00 ffd400 ffe800 fffd00 ddff00'
    ' b4ff00 84ff00 43ff00 00ff47 00ff78 00ff9f 00ffc4 00ffe9 00f8ff 00e6ff 00d4ff 00c2ff'
    ' 00b0ff 009fff 008eff 007cff 006aff 0057ff 0042ff 0027ff 1d00ff 3c00ff 5400ff 6a00ff'
    ' 8100ff 9800ff b000ff c800ff e200ff fc00ff ff00e1 ff00c0 ff00a0 ff0080 ff0061 ff0040').split()]
# Every effect can be shown in the person's own colours (owner, 22.12.2026). These are the first
# suggestions. Two colours: heat at rest and at the bottom, trigger on and off, the others flow
# from one to the other and back. FIXED have no other look than these colours.
FIXED = (*stock.COLOURED, *shows.FIXED)
PAINT = {**dict.fromkeys([k for k in SCENES if k != 'ambient'], ('#36cfc9',)), 'heat': ('#0027ff', '#ff0000'), 'trigger': ('#00ff00', '#ff0000'),
         **dict.fromkeys(('cycle', 'wave', 'spin'), ('#36cfc9', '#ff00c0')), 'mixing': ('#ff0000', '#0000ff'), 'scan': ('#ff0000',), 'trail': ('#ffffff',),
         'flow': ('#ff00a0', '#0057ff'), 'pulse': ('#ff00a0', '#0057ff'), 'noise': ('#0000ff', '#00ff00'), 'spiral': ('#ff00ff', '#00ffff'), **shows.PAINT}
# What else can be changed (owner's screenshots of 22.12.2026): usual value and what is allowed.
# The usual values are the look the owner has already approved; a test compares them with recorded pictures.
#   base      brightness of the board where no key is pressed, %
#   fade      how long the light of a press stays, spread: how fast a wave runs, both % of the usual
#   feel      above 100 a light touch already gives much light, below 100 only a deep press does
#   inverted  the board shines and a press makes it dark, down to `base`
#   hold      the light stays while the key is down and goes out with it (owner, 25.12.2026)
#   low       darkest moment of the breath, %; width in keys, rate in keys per second
_BASE, _FADE, _HALF = range(0, 101), range(50, 301), range(50, 201)
TUNE = dict(flash=dict(hold=(False, None), fade=(100, _FADE), base=(0, _BASE), inverted=(False, None)),
            ripple=dict(hold=(False, None), spread=(100, _HALF), fade=(100, _FADE), base=(0, _BASE), inverted=(False, None)),
            reveal=dict(hold=(False, None), fade=(100, _FADE), base=(12, _BASE)),
            trail=dict(hold=(False, None), fade=(100, _FADE), base=(12, _BASE), random=(False, None), inverted=(False, None)),
            pressure=dict(feel=(100, _HALF), fade=(100, _FADE), base=(12, _BASE)),
            heat=dict(feel=(100, _HALF), fade=(100, _FADE), base=(12, _BASE)),
            mixing=dict(feel=(100, _HALF), fade=(100, _FADE), base=(0, _BASE)),
            surge=dict(spread=(100, _HALF), base=(0, _BASE)), trigger=dict(base=(0, _BASE)), magnet=dict(base=(0, _BASE)),
            breath=dict(low=(0, range(0, 91))),
            scan=dict(width=(1, range(1, 7)), rate=(15, range(5, 41)), base=(12, _BASE), vertical=(False, None)),
            # look: number of a palette in LOOKS; turn: tenths of a second for one turn of colours; way: left, right, up, down;
            # span, grain: size of the pattern; drift, spin: speed, 0 stands still; twist: how tightly the arms are wound
            flow=dict(look=(0, range(6)), turn=(40, range(10, 301)), way=(1, range(4)), span=(100, range(25, 201))),
            pulse=dict(look=(0, range(6)), turn=(60, range(10, 301))),
            noise=dict(look=(0, range(6)), drift=(20, _BASE), grain=(25, range(1, 101))),
            spiral=dict(look=(0, range(6)), spin=(39, _BASE), twist=(55, _BASE), arms=(2, range(1, 6)), clockwise=(False, None), wound=(True, None)), **shows.TUNE)
GAINS = range(5, 101)       # brightness of one effect, %. 'paint' are the keys painted by hand
KEY_PITCH = 38              # layout units from one key to the next
SLEEP_MINUTES = (0, .25, 1, 3, 5, 10, 30)
# The choice .25 means 16 s, not 15: the firmware is careful after 14 s without a key, and counts them slower while
# the light runs, up to 15.3 s (24.12.2026). The number in the file stays, so that program 2.0.12 can still read it.
def sleep_seconds(choice): return 16.0 if choice == .25 else choice * 60.0
LEVELS = range(10, 101, 5)
FRAME_S = 0.075             # the only cadence tried on the real keyboard
VERIFY_EVERY = 40           # frames between checks of the stock settings
TIMEOUT_S = 1.0
DEPTH_WAIT_S = 0.04         # replies take 3..5 ms; the rest of the frame is needed for the picture
RELEASE_TAG = 0x36354752    # "RG56"


# ---- effects (same integer output as the R114 page) -----------------------
_CONTOUR = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 29, 44, 58, 71, 80,
            79, 78, 77, 76, 75, 74, 73, 72, 59, 45, 30, 15)
_CONTOUR_TAIL = ((16, 16, 16), (3, 14, 16), (0, 5, 15), (4, 1, 10), (3, 0, 5), (1, 0, 2))
_COMET = _CONTOUR[:24]
_COMET_TAIL = ((2, 16, 6), (0, 9, 9), (0, 3, 10), (1, 0, 6), (1, 0, 2))
_ROWS = (range(0, 15), range(15, 30), range(30, 45), range(45, 59), range(59, 72), range(72, 81))
_RING_TAIL = ((19, 5, 0), (14, 1, 2), (7, 0, 4), (3, 0, 2))


def _round(num, den):
    # JavaScript Math.round for non-negative values (halves go up).
    return (2 * num + den) // (2 * den)


# Sum of the three channels at the head of each effect: full brightness in an own colour.
_FULL = dict(contour=48, comet=24, tide=20, orbit=24)


def _strip(key):
    """Left and right edge of a key, in layout units."""
    x, extra = LayerArt._centres[key][0], LayerArt._extra[key]
    return x - 17.5 - extra, x + 17.5 + extra


def _seat(key):
    """Row of a key and its number there. Alt counts as the one below Z and Space as the one below X, which they touch."""
    row = next(i for i, keys in enumerate(_ROWS) if key in keys)
    return row, {74: 1, 75: 2}.get(key, key - _ROWS[row][0])


def _touching(row, strip, seat):
    """The keys of a row that lie above or below a strip of the board. A strip as wide as one key has one of them: the key it covers
    most, and of two that it covers equally the one with the same number in its row. So E and 3 are above D, and C is below it, the
    column of one finger. A long key has all that it covers by two fifths."""
    lo, hi = strip
    if not 0 <= row < len(_ROWS):
        return []
    over = {k: min(hi, b) - max(lo, a) for k in _ROWS[row] for a, b in [_strip(k)]}
    if hi - lo > 1.3 * 35:
        return [k for k, v in over.items() if v >= .4 * min(hi - lo, _strip(k)[1] - _strip(k)[0])]
    most = max(over.values())
    return [min((k for k, v in over.items() if v > most - 1), key=lambda k: abs(_seat(k)[1] - seat))] if most > 0 else []


@lru_cache(KEYS)
def column(key):
    """All keys above and below this one, up to both edges of the board: key by key, not along a ruler. The rows are shifted, so a
    straight line would take two keys in one row and none in another (owner, 26.12.2026: a crooked cross)."""
    LayerArt.load()
    row, seat = _seat(key)
    found = set()
    for way in (-1, 1):
        strands, i = [(_strip(key), seat)], row + way
        while 0 <= i < len(_ROWS):
            after, here = [], set()
            for strip, at in strands:
                keys = _touching(i, strip, at)
                here.update(keys)
                for k in keys:
                    a, b = _strip(k)            # an ordinary key leads on, a long one lets the strip through
                    after.append(((a, b) if LayerArt._extra[k] < 1 else (max(a, strip[0]), min(b, strip[1])), _seat(k)[1]))
                if not keys:                    # nothing below PgDn until the arrow
                    after.append((strip, at))
            found.update(range(min(here), max(here) + 1) if here else ())       # a long key leaves no holes in a row
            strands, i = after, i + way
    return frozenset(found)


@lru_cache(KEYS)
def around(key):
    """The keys around this one, clockwise from the upper left, in the eight steps of "Orbit". A step holds several keys beside
    a long key like Space, and none beyond the edge of the keyboard: there the light goes out of sight and comes back."""
    LayerArt.load()
    (row, seat), (lo, hi) = _seat(key), _strip(key)

    def near(k, keys):
        """The key as a tuple if it is in this row and a corner of ours, less than a key away."""
        return (k,) if k in keys and max(lo - _strip(k)[1], _strip(k)[0] - hi) < 30 else ()

    def beside(i):
        """Left, middle and right of the row above or below."""
        if not 0 <= i < len(_ROWS):
            return (), (), ()
        keys = _touching(i, (lo, hi), seat)
        if len(keys) > 2:                       # Space: all that lie on it, in three even parts
            third = round(len(keys) / 3)
            return tuple(keys[:third]), tuple(keys[third:-third]), tuple(keys[-third:])
        if not keys:
            return tuple(k for k in _ROWS[i] if _strip(k)[1] <= lo and near(k, _ROWS[i])), (), ()
        return near(keys[0] - 1, _ROWS[i]), tuple(keys), near(keys[-1] + 1, _ROWS[i])

    (a, b, c), (g, f, e) = beside(row - 1), beside(row + 1)
    return a, b, c, near(key + 1, _ROWS[row]), e, f, g, near(key - 1, _ROWS[row])


def render(scene, n, level, colour=None, places=(47,)):
    """One frame, 81 RGB triples in physical key order. `colour` is one LED colour instead of the usual ones,
    `places` the keys that "Orbit" circles around."""
    if scene not in PERIOD or not 0 <= n < PERIOD[scene]:
        raise ValueError('frame')
    if level not in LEVELS:
        raise ValueError('level')
    rgb = [0] * FRAME

    def dot(key, colour):
        rgb[3 * key:3 * key + 3] = colour
    if scene == 'contour':
        for i, c in enumerate(_CONTOUR_TAIL):
            dot(_CONTOUR[(n - i) % 32], c)
    elif scene == 'comet':
        for i, c in enumerate(_COMET_TAIL):
            if i <= n:
                dot(_COMET[n - i], c)
    elif scene == 'tide':
        for i, row in enumerate(_ROWS):
            dot(row[_round((len(row) - 1) * (n + 5 - i), 28)], (1 + n % 2, 3 + i * 2, 16 - i * 2))
    else:
        for place in places:
            lights = [((place,), (4 + n % 8, 1 + n // 8 * 3, 3)), *((around(place)[(n - i) % 8], c) for i, c in enumerate(_RING_TAIL))]
            for key, c in ((k, c) for keys, c in lights for k in keys):
                dot(key, map(max, rgb[3 * key:3 * key + 3], c))         # circles may meet
    if colour:
        gains = [min(1, sum(rgb[i:i+3]) / _FULL[scene]) for i in range(0, FRAME, 3)]
        return bytes(int(v * gain * level / 100 + .5) for gain in gains for v in colour)
    peak = 19 if scene == 'orbit' else 16
    return bytes(_round(v * 255 * level, 100 * peak) for v in rgb)


# ---- backgrounds in a palette ---------------------------------------------
# Wootility has bases of the same names, but nothing describes their pictures. The motion here is our own.
def _look(text):
    return [[int(c[i:i+2], 16) ** 2 / 255 for i in (0, 2, 4)] for c in text.split()]        # LED colours, as led()


LOOKS = ([[v * v / 255 for v in c] for c in RAINBOW],
         _look('0018ff 0057ff 00a0ff 00ffe0 00ff9f 00c8ff 0070ff'),         # ocean
         _look('ff0000 ff3000 ff7000 ffc800 ff8000 ff2000 e00030'),         # inferno
         _look('ff40a0 ff7000 ffd000 a0ff00 30ff50 a0ff00 ffd000 ff7000'),  # spring
         _look('ff0080 ff40c0 ff00ff c000ff ff00c0'),                       # pink
         _look('0000ff 0060ff 00c0ff 00ffff 4060ff 6000ff'))                # blue
_DICE = random.Random(75).sample(range(256), 256)


def _pick(colours, at):
    """Colour at this share of the turn. The last one flows into the first."""
    at = at % 1 * len(colours); k = int(at) % len(colours)
    a, b, part = colours[k], colours[(k + 1) % len(colours)], at % 1
    return [v + (w - v) * part for v, w in zip(a, b)]


def _soft(x):
    return x * x * (3 - 2 * x)


@lru_cache(8)
def _cells(grain):
    """For every key the four corners of its square of the noise and how much each of them weighs."""
    size, out = 45 + 4 * grain, []
    for key in range(KEYS):
        x, y = (v / size for v in LayerArt._centres[key]); i, j = int(x), int(y); a, b = _soft(x - i), _soft(y - j)
        out.append([(i, j, (1 - a) * (1 - b)), (i + 1, j, a * (1 - b)), (i, j + 1, (1 - a) * b), (i + 1, j + 1, a * b)])
    return out


def _still(drift):
    """Frames from one picture of the noise to the next, and how many of them there are before it repeats."""
    step = round(80 * .1 ** (drift / 100))
    return step, max(4, min(12, round(256 / step)))


def field_period(name, art):
    """Frames until the picture repeats."""
    t = art.tune[name]
    if name in ('flow', 'pulse'):
        return round(t['turn'] / 10 / FRAME_S)
    if name == 'noise':
        return math.prod(_still(t['drift'])) if t['drift'] else 1
    return round(160 * .1 ** (t['spin'] / 100)) if t['spin'] else 1


def field_frame(name, art, n, level):
    """flow: the palette runs across the board. pulse: the whole board goes through it. noise: soft spots that
    slowly change. spiral: arms turn around the middle of the board."""
    t, own = art.tune[name], art.paint.get(name)
    colours, period = own or LOOKS[t['look']], field_period(name, art)
    at, centres = n % period / period, LayerArt._centres
    if name == 'pulse':
        shown = [_pick(colours, at)] * KEYS
    elif name == 'flow':
        up, forth = t['way'] > 1, 1 if t['way'] % 2 else -1
        size = (267 if up else 628) * t['span'] / 100
        shown = [_pick(colours, centres[i][up] / size - forth * at) for i in range(KEYS)]
    elif name == 'noise':
        step, turns = _still(t['drift'])
        k, part = divmod(n % period, step) if t['drift'] else (0, 0)
        part, shown = _soft(part / step), []
        for corners in _cells(t['grain']):
            v = sum(w * (_DICE[(_DICE[(_DICE[i % 256] + j) % 256] + z) % 256] / 255) * share
                    for i, j, w in corners for z, share in ((k, 1 - part), ((k + 1) % turns, part)))
            v = _soft(min(1, max(0, (v - .5) * 1.9 + .5)))              # sums of dice gather in the middle
            shown.append([a + (b - a) * v for a, b in zip(*own)] if own else _pick(colours, v * (1 - 1 / len(colours))))
    else:
        turned, shown = at if t['clockwise'] else -at, []
        for i in range(KEYS):
            x, y = centres[i][0] - 314, centres[i][1] - 133.5
            far = math.hypot(x, y) / 314 * t['twist'] / 80              # at most a turn and a quarter from the middle to the edge
            place = t['arms'] * (math.atan2(y, x) / math.tau - turned) + (far if t['wound'] else -far)
            if own:                                                     # mostly the two colours themselves: halfway bright ones turn pale
                v = _soft(_soft(abs(1 - 2 * (place % 1))))
                shown.append([b + (a - b) * v for a, b in zip(*own)])
            else:
                shown.append(_pick(colours, place))
    return bytes(int(v * level / 100 + .5) for c in shown for v in c)


_HEX = re.compile(r'#[0-9a-fA-F]{6}')


def _triple(text):
    return [int(text[i:i+2], 16) for i in (1, 3, 5)]


def led(rgb):
    """LED colour of a screen colour. LEDs are linear."""
    return [v * v / 255 for v in rgb]


def press_colour(count):
    """Random-looking LED colour of a press."""
    # Neighbouring presses get clearly different colours of the same rainbow.
    return led(RAINBOW[count * 11 % len(RAINBOW)])


def default_paint():
    # The trail and the scanner in the colours of a rainbow would not be seen on top of a rainbow.
    return {k: dict(own=k in (*FIXED, 'trail', 'scan', 'noise', 'spiral'), colours=list(v)) for k, v in PAINT.items()}


MASK = dict(on=True, keys={})


def check_mask(doc):
    """Keys painted by hand, on top of any base (owner, 24.12.2026). Returns a clean copy or raises ValueError."""
    if not (isinstance(doc, dict) and set(doc) == {'on', 'keys'} and type(doc['on']) is bool and isinstance(doc['keys'], dict)
            and all(isinstance(k, str) and k.isascii() and k.isdigit() and str(int(k)) == k and int(k) < KEYS
                    and isinstance(c, str) and _HEX.fullmatch(c) for k, c in doc['keys'].items())):
        raise ValueError('Invalid painted keys')
    return dict(on=doc['on'], keys={k: c.lower() for k, c in doc['keys'].items()})


ORBITS = [47]                           # "Orbit" used to circle around W, A, S and D only: S is their middle


def check_orbits(keys):
    """Up to ten keys that "Orbit" circles around (owner, 25.12.2026). Returns a copy or raises ValueError."""
    if not (isinstance(keys, list) and len(keys) <= 10 and all(type(k) is int and 0 <= k < KEYS for k in keys) and len(set(keys)) == len(keys)):
        raise ValueError('Invalid places of Orbit')
    return list(keys)


FROM_BASE = dict(rest=12, list=[])       # which effects shine in the colours of the base, and how bright it is without them, %
DONORS = {}                              # effect -> the base that gives it the colours. Not named: the base that is on now


def check_based(doc):
    """Returns a clean copy or raises ValueError."""
    if not (isinstance(doc, dict) and set(doc) == set(FROM_BASE) and type(doc['rest']) is int and doc['rest'] in _BASE
            and isinstance(doc['list'], list) and all(isinstance(k, str) and k in BASED for k in doc['list'])):
        raise ValueError('Invalid colours from the base')
    return dict(rest=doc['rest'], list=[k for k in BASED if k in doc['list']])


def check_donors(doc):
    """Any base may give its colours to an effect, also one that is not on (owner, 25.12.2026). Apart from `based`, because
    program 2.7.0 refuses anything new in there. Returns a clean copy or raises ValueError."""
    if not (isinstance(doc, dict) and all(isinstance(v, str) and k in BASED and v in BOARD for k, v in doc.items())):
        raise ValueError('Invalid base for the colours')
    return {k: doc[k] for k in BASED if k in doc}


SCREEN = dict(on=False, rest=True, list=[])


def check_areas(doc):
    """Areas of the screen with keys of their own, for "Screen colours" (owner, 25.12.2026). `box` holds the edges as shares
    of the screen, None until it is chosen; `one`: all keys show one colour; `rest`: the other keys show the whole screen.
    Returns a clean copy or raises ValueError."""
    def number(v): return type(v) in (int, float) and 0 <= v <= 1
    if not (isinstance(doc, dict) and set(doc) == set(SCREEN) and type(doc['on']) is bool and type(doc['rest']) is bool
            and isinstance(doc['list'], list) and len(doc['list']) <= AREAS):
        raise ValueError('Invalid areas of the screen')
    out, seen = [], set()
    for a in doc['list']:
        if not (isinstance(a, dict) and set(a) == {'name', 'keys', 'box', 'one'} and isinstance(a['name'], str) and len(a['name']) <= 16
                and type(a['one']) is bool and isinstance(a['keys'], list) and all(type(k) is int and 0 <= k < KEYS for k in a['keys'])
                and len(set(a['keys'])) == len(a['keys']) and not seen & set(a['keys'])
                and (a['box'] is None or isinstance(a['box'], list) and len(a['box']) == 4 and all(map(number, a['box']))
                     and a['box'][2] - a['box'][0] >= .001 and a['box'][3] - a['box'][1] >= .001)):
            raise ValueError('Invalid areas of the screen')
        seen |= set(a['keys'])
        out.append(dict(name=a['name'], keys=sorted(a['keys']), box=a['box'] and [round(float(v), 5) for v in a['box']], one=a['one']))
    return dict(on=doc['on'], rest=doc['rest'], list=out)


CAPS_KEY = 45
CAPS = dict(on=True, colour='#ff2a2a')   # not white: the white key of the maker spoiled the picture (owner, 22.12.2026)


def check_caps(doc):
    """Caps Lock on its key, over any effect (owner, 26.12.2026). Returns a clean copy or raises ValueError."""
    if not (isinstance(doc, dict) and set(doc) == set(CAPS) and type(doc['on']) is bool and isinstance(doc['colour'], str) and _HEX.fullmatch(doc['colour'])):
        raise ValueError('Invalid light of Caps Lock')
    return dict(on=doc['on'], colour=doc['colour'].lower())


def check_paint(doc):
    """Own colours of some effects. Returns a clean copy or raises ValueError."""
    out = {}
    if not isinstance(doc, dict):
        raise ValueError('Invalid paint')
    for k, v in doc.items():
        if not (k in PAINT and isinstance(v, dict) and set(v) == {'own', 'colours'} and type(v['own']) is bool
                and (v['own'] or k not in FIXED) and isinstance(v['colours'], list) and len(v['colours']) == len(PAINT[k])
                and all(isinstance(c, str) and _HEX.fullmatch(c) for c in v['colours'])):
            raise ValueError('Invalid paint')
        out[k] = dict(own=v['own'], colours=[c.lower() for c in v['colours']])
    return out


def check_gains(doc):
    """Brightness of some effects. Returns a clean copy or raises ValueError."""
    if not (isinstance(doc, dict) and all((k in SCENES or k == 'paint') and type(v) is int and v in GAINS for k, v in doc.items())):
        raise ValueError('Invalid brightness of an effect')
    return dict(doc)


def scaled(frame, gain):
    return frame if gain == 1 else bytes(int(v * gain + .5) for v in frame)


def default_tune():
    return {k: {p: usual for p, (usual, _) in v.items()} for k, v in TUNE.items()}


def check_tune(doc):
    """Some parameters of some effects. Returns a clean copy or raises ValueError."""
    if not (isinstance(doc, dict) and doc and all(k in TUNE and isinstance(v, dict) and v and set(v) <= set(TUNE[k]) for k, v in doc.items())):
        raise ValueError('Invalid effect parameter')
    for k, v in doc.items():
        for p, x in v.items():
            allowed = TUNE[k][p][1]
            if type(x) is not bool if allowed is None else type(x) is not int or x not in allowed:
                raise ValueError('Invalid effect parameter')
    return {k: dict(v) for k, v in doc.items()}


def tuned(old, change):
    """`change` names only some parameters, the others stay."""
    return {k: {**v, **change.get(k, {})} for k, v in old.items()}


class LayerArt:
    """The running rainbow, and all that the settings say about the look of the effects: own colours, parameters, brightness."""
    _centres = None
    _extra = None                           # half of the width beyond an ordinary key
    ambient = None                          # Screen.colours of the running light. Without it an example is drawn

    def __init__(self, speed=SPEED, paint=None, pace=stock.PACE, tune=None, mask=None, gains=None, orbits=ORBITS, based=FROM_BASE, donors=DONORS):
        self.gains = {k: v / 100 for k, v in (gains or {}).items()}
        self.orbits, self.based, self.donors = orbits, based, donors
        self.mask = {int(k): [v * self.gains.get('paint', 1) for v in led(_triple(c))] for k, c in mask['keys'].items()} if mask and mask['on'] else {}
        self.pace, self.tune = pace, tuned(default_tune(), tune or {})
        paint = {**default_paint(), **(paint or {})}
        self.screens = {k: [_triple(c) for c in v['colours']] for k, v in paint.items() if v['own']}
        self.paint = {k: [led(c) for c in v] for k, v in self.screens.items()}      # LED colours, only of effects that use their own
        self.period = SPECTRUM[speed]
        self.load()

    @staticmethod
    def load():
        """Where the keys are."""
        if LayerArt._centres is None:
            keys = json.loads((Path(__file__).resolve().parent / 'ui/layouts/boog75.json').read_text(encoding='utf-8'))['keys']
            LayerArt._centres = {int(k['index']): (float(k['x']) + float(k['width']) / 2,
                                                  float(k['y']) + float(k['height']) / 2) for k in keys}
            LayerArt._extra = {int(k['index']): (float(k['width']) - 35) / 2 for k in keys}
            # The owner wants \ to shine as far as Enter below it. Its own width is too small for that.
            LayerArt._extra[43] = LayerArt._extra[57]
            shows.place(LayerArt._centres, LOOKS[0])

    def turn(self, name):
        """Frames until the picture in the own colours of this effect repeats."""
        return 1 if name in self.paint else self.period

    def screen(self, n, name=None):
        """81 screen colours of the rainbow. An own colour of the effect `name` takes its place."""
        own = self.screens.get(name)
        if own:
            return [own[0]] * KEYS
        out = []
        for x, y in (self._centres[i] for i in range(KEYS)):
            at = (x / 628 * 360 + y / 267 * 85 + n * 360 / self.period) % 360 / 360 * len(RAINBOW); k = int(at)
            a, b = (RAINBOW[j % len(RAINBOW)] for j in (k, k + 1))
            out.append([math.floor(v + (w - v) * (at - k) + .5) for v, w in zip(a, b)])
        return out

    def frame(self, n, level, name=None):
        # LEDs are linear, screen colours are not. Squaring matches the
        # square root used when LED values are drawn on screen.
        return bytes(math.floor(v * v / 255 * level / 100 + .5) for c in self.screen(n, name) for v in c)


@lru_cache(KEYS)
def distances(key):
    """From the whole length of this key to the middle of every key, in layout units."""
    x, y = LayerArt._centres[key]
    extra = LayerArt._extra[key]
    far = [math.hypot(max(0, abs(x - a) - extra), y - b) for a, b in (LayerArt._centres[i] for i in range(KEYS))]
    far[key] = 0
    return far


class Reactive:
    """Light from key presses. One step is one frame (75 ms).

    A wide key shines along its whole length, not from its middle.

    flash   the key and a little of its neighbours, then a fade. The wider the
            key, the stronger and further its glow, moving outwards
    ripple  a ring that runs over the whole board
    reveal  the rainbow or an own colour, dim, bright around pressed keys
    trail   only the pressed key, in the rainbow, an own colour or a random one, with an even fade
    """
    LIMIT = 12                              # newest presses that are drawn
    FLASH = (1, 1, .82, .62, .44, .29, .17, .08, .03)
    RING, WIDTH = 50, 54                    # layout units per frame; one key is 38
    RIPPLE = (1, 1, .95, .88, .8, .72, .64, .56, .48, .4, .32, .24, .16, .08)
    REST, SPOT = .12, 125
    TRAIL = tuple(1 - i / 14 for i in range(14))        # about 1 s
    REVEAL = (1, 1, 1, 1, .94, .86, .77, .68, .59, .5, .41, .33, .25, .18, .12, .06)
    AGAIN = 6                               # frames from ring to ring of a held key: 0.45 s
    ABOVE = False                           # a newer wave hides the older ones instead of mixing with them

    def __init__(self, scene, art):
        self.scene, self.art = scene, art
        self.fade = dict(flash=self.FLASH, ripple=self.RIPPLE, reveal=self.REVEAL, trail=self.TRAIL).get(scene, self.RIPPLE)
        self.waves = []                     # [age, distance to each key, LED colour, extra width, its key if it lasts until the release]
        self.count = 0
        self.rest = self.REST               # 0 over another effect, see Mix
        self.cover = None                   # how much of the effect below each key hides, 0..1

    def _left(self, age):
        """Share of the light after this many frames. 0 when it is over."""
        at = age * 100 / self.art.tune[self.scene]['fade']
        k = int(at)
        if k >= len(self.fade):
            return 0
        after = self.fade[k + 1] if k + 1 < len(self.fade) else 0
        return self.fade[k] + (after - self.fade[k]) * (at - k) if at > k else self.fade[k]

    def press(self, *keys):
        """One press. Several keys if it is not known which of them it was."""
        chosen_ = None if self.art.tune[self.scene].get('random') else self.art.paint.get(self.scene, [None])[0]
        colour = chosen_ or press_colour(self.count)
        self.count += 1
        hold = self.art.tune[self.scene]['hold']
        old = [w for w in self.waves if w[4] is None or w[4] not in keys]       # a held key has one light
        self.waves = [*old, *([0, distances(k), colour, LayerArt._extra[k], k if hold else None] for k in keys)][-self.LIMIT:]

    def _gain(self, age, far, extra, held=False):
        if self.scene == 'flash':
            if far < 1:
                near = 1
            elif far < 50:
                near = .16 + .0026 * extra
            elif far < 50 + extra / 2 and age:
                near, age = .09 + .0012 * extra, age - 1        # second ring, one step later
            else:
                near = 0
        elif self.scene == 'ripple':
            step = self.RING * self.art.tune['ripple']['spread'] / 100
            off = abs(far - age * step)
            if held and far < 1:
                off = 0
            elif held and far < age * step:             # one ring after another while the key is down
                off = min(off % (self.AGAIN * step), -off % (self.AGAIN * step))
            near = max(0, 1 - off / self.WIDTH)
        elif self.scene == 'trail':
            near = far < 1
        else:
            near = min(1, max(0, 1.35 * (1 - far / self.SPOT)))
        return near if held else near * self._left(age)

    def _tint(self, colour, age, far):
        """Colour of a wave at this distance from its key."""
        return colour

    def frame(self, n, level):
        """Draw the current state and move it one step on."""
        if self.scene == 'reveal' or self.scene == 'trail' and not self.art.tune['trail']['random']:
            own = self.art.frame(n % self.art.turn(self.scene), level, self.scene)
            gain = [max([self.rest] + [self._gain(a, far[i], extra, key is not None) for a, far, _, extra, key in self.waves]) for i in range(KEYS)]
            out = bytes(int(v * gain[i // 3] + .5) for i, v in enumerate(own))
        else:
            light, gain = [0.0] * FRAME, [0.0] * KEYS
            for age, far, colour, extra, key in self.waves:
                for i in range(KEYS):
                    g = self._gain(age, far[i], extra, key is not None)
                    if g > 0:
                        tint = self._tint(colour, age, far[i])
                        gain[i] = gain[i] + (1 - gain[i]) * g if self.ABOVE else max(gain[i], g)
                        for c in range(3):
                            light[3*i+c] = light[3*i+c] * (1 - g) + tint[c] * g if self.ABOVE else max(light[3*i+c], tint[c] * g)
            out = bytes(int(v * level / 100 + .5) for v in light)
        self.waves = [[w[0] + 1, *w[1:]] for w in self.waves if w[4] is not None or self._left(w[0] + 1) > 0]
        self.cover = gain
        return out

    def hold(self, down):
        """`down` are the keys pressed now. The light of the others goes out, but even the shortest tap is seen for one frame."""
        self.waves = [w for w in self.waves if w[4] is None or w[4] in down or not w[0]]


class Cross(Reactive):
    """Light runs away from the key along its row and its column, see column()."""
    TAIL = 200                              # layout units behind the front

    def press(self, *keys):
        super().press(*keys)
        for wave, key in zip(self.waves[-len(keys):], keys):
            (x, y), extra, line = LayerArt._centres[key], LayerArt._extra[key], column(key)
            wave[1] = [max(0, abs(x - a) - extra) if abs(y - b) < 1 else abs(y - b) if i in line else math.inf
                       for i, (a, b) in ((i, LayerArt._centres[i]) for i in range(KEYS))]

    def _gain(self, age, far, extra, held=False):
        behind = (age + .5) * self.RING * self.art.tune['cross']['spread'] / 100 - far
        if held:                            # the whole row and column stay lit
            return min(1, max(0, 1 + behind / 40))
        return (max(0, 1 + behind / 40) if behind < 0 else min(1, max(0, 1.2 - behind / self.TAIL))) * self._left(age)


class Splash(Reactive):
    """A wide ring of rainbow runs away from the key. Every press starts at another place of the rainbow."""
    BAND, ABOVE = 150, True                 # mixed, rings of different colours turn white on quick taps

    def press(self, *keys):
        start = self.count * 11 / len(RAINBOW) % 1      # the place of press_colour
        super().press(*keys)
        for wave in self.waves[-len(keys):]:
            wave[2] = wave[2], start

    def _gain(self, age, far, extra, held=False):
        front = (age + 1) * self.RING * self.art.tune['splash']['spread'] / 100
        if held:                            # the rainbow keeps flowing away from the key
            return max(0, min(1, (front - far) / 30))
        return max(0, min(1, (front - far) / 30, (far - front + self.BAND) / 60 if front > self.BAND else 1)) * self._left(age)

    def _tint(self, colour, age, far):
        colour, start = colour
        return colour if 'splash' in self.art.paint else _pick(LOOKS[0], start + far / 330 - age * .045)


class Lightning(Reactive):
    """A flash strikes from the top edge into the key. The way is another one every time."""
    FLICKER = (1, .3, 1, .7, .45, .28, .15, .07)

    def __init__(self, scene, art):
        super().__init__(scene, art)
        self.fade = self.FLICKER

    def press(self, *keys):
        super().press(*keys)
        for wave, key in zip(self.waves[-len(keys):], keys):
            wave[1] = shows.bolt(key, self.count)

    def _gain(self, age, far, extra, held=False):
        return far * (self._left(age) if not held else self.FLICKER[age] if age < 2 else 1)       # held: it strikes and stays


class Heatmap:
    """Keys pressed often get warmer: blue, green, yellow, red. Without presses they cool down."""
    PRESS, NEAR, GLOW = .22, .07, 5         # one press, the keys beside it, how soon the light is full

    def __init__(self, scene, art):
        self.art, self.warm = art, [0.0] * KEYS
        self.rest = self.cover = None

    def hold(self, down):
        pass                                # it counts presses, however long they are

    def press(self, *keys):
        for key in keys:
            for i, far in enumerate(distances(key)):
                if far < 50:
                    self.warm[i] = min(1, self.warm[i] + (self.PRESS if far < 1 else self.NEAR) / len(keys))

    def frame(self, n, level):
        scale, out = self.art.paint.get('heatmap', Heat.SCALE), []
        last = len(scale) - 1
        self.cover = [min(1, x * self.GLOW) for x in self.warm]
        for x, bright in zip(self.warm, self.cover):
            k = min(int(x * last), last - 1)
            out += (int((a + (b - a) * (x * last - k)) * bright * level / 100 + .5) for a, b in zip(scale[k], scale[k + 1]))
        slower = FRAME_S / self.art.tune['heatmap']['cool']
        self.warm = [max(0.0, x - slower) for x in self.warm]
        return bytes(out)


def reactive(scene, art):
    return dict(cross=Cross, splash=Splash, lightning=Lightning, heatmap=Heatmap).get(scene, Reactive)(scene, art)


class Pressure:
    """The person's own colours, dim, with a pool of light under every pressed key.
    The deeper the key, the brighter and wider the pool. One step is one frame."""
    REST = Reactive.REST
    IDLE, FULL = 1, 34                      # depth units of about 0.1 mm; up to IDLE is noise
    DOWN = 5                                # a real press, not a finger resting on the key
    NEAR, WIDE = 40, 110                    # reach in layout units; one key is 38
    FALL = .2                               # at most this much is lost per frame: 0.4 s from the bottom
    # A quick tap lasts about one frame, so its depth is often missed. Windows reports every
    # one. Such a tap is one full flash that fades faster, and the next tap is separated from
    # it by one dark frame. Otherwise fast tapping looks like a steady light.
    QUICK_S, QUICK_FALL = .15, .45
    SEEN, LIT, GAP = .9, .5, .15            # flash not needed above; gap needed above; light in the gap

    def __init__(self):
        self.levels = [0.0] * KEYS
        self.now = [0] * KEYS
        self.peak = [0.0] * KEYS            # deepest sample of the present tap
        self.quick = [False] * KEYS
        self.owed = set()                   # flashes put off by one frame for the gap
        self.held = {}                      # keys of a Windows press -> its time
        self.rest, self.cover = self.REST, None     # as in Reactive
        self.tune = dict(fade=100, feel=100)

    def reach(self, x):
        """How strong the light of a key is at this share of its travel."""
        return x if self.tune['feel'] == 100 else x ** (100 / self.tune['feel'])

    def feel(self, depths, events=()):
        """New sample, None if depth is unavailable. Returns the keys that went down.

        `events` come from Windows: (time, pressed, keys it could have been).
        """
        before, self.now = self.now, [d if d <= 40 else 0 for d in depths or [254] * KEYS]
        last, goal = self.levels, [min(1.0, max(0, d - self.IDLE) / (self.FULL - self.IDLE)) for d in self.now]
        self.peak = [max(p, g) for p, g in zip(self.peak, goal)]
        slow = 100 / self.tune.get('fade', 100)
        self.levels = [max(0.0, g, v - (self.QUICK_FALL if q else self.FALL) * slow) for v, g, q in zip(last, goal, self.quick)]
        flash, gap, owed = set(), set(), self.owed
        for at, pressed, keys in events:
            who = [k for k in keys if goal[k]] or [k for k in keys if last[k] or k in owed] or keys
            if pressed:
                self.held[tuple(keys)] = at
                gap |= {k for k in who if self.quick[k] and last[k] > self.LIT}
                for k in who:
                    self.peak[k] = goal[k]
                if depths is None:
                    flash |= set(who)
            elif tuple(keys) in self.held:
                short = at - self.held.pop(tuple(keys)) < self.QUICK_S
                for k in who:
                    self.quick[k] = short
                    if short and self.peak[k] < self.SEEN:
                        flash.add(k)
        self.owed = gap - owed
        for k in range(KEYS):
            if k in owed or k in flash and k not in gap:
                self.levels[k] = self.peak[k] = 1.0
            elif k in gap:
                self.levels[k] = self.GAP
            elif not self.levels[k]:
                self.quick[k], self.peak[k] = False, 0.0
        return [i for i in range(KEYS) if before[i] < self.DOWN <= self.now[i] or i in flash]

    def gains(self):
        out = [self.rest] * KEYS
        for key, x in enumerate(self.levels):
            if x > 0:
                x = self.reach(x)
                reach = self.NEAR + self.WIDE * x
                for i, far in enumerate(distances(key)):
                    if far < reach:
                        out[i] = max(out[i], self.rest + (1 - self.rest) * x * min(1, 1.35 * (1 - far / reach)))
        return out

    def draw(self, own):
        gain = self.cover = self.gains()
        return bytes(int(v * gain[i // 3] + .5) for i, v in enumerate(own))

    def picture(self, art, n, level):
        return self.draw(art.frame(n % art.turn('pressure'), level, 'pressure'))


class Heat(Pressure):
    """Colour by depth: a cold blue board, and pressed keys warm up through green and
    yellow to red at the bottom. Neighbours get a cooler colour of the same scale.
    Own colours: one at rest, one at the bottom, and a mix of them in between."""
    COLD = 31                               # this colour of RAINBOW is blue, 0 is red
    SCALE = [[v * v / 255 for v in RAINBOW[i]] for i in range(COLD, -1, -1)]
    GLOW = 1.6                              # neighbours reach full brightness before full heat

    def warmth(self):
        out = [0.0] * KEYS
        for key, x in enumerate(self.levels):
            if x > 0:
                x = self.reach(x)
                reach = self.NEAR + self.WIDE * x
                for i, far in enumerate(distances(key)):
                    if far < reach:
                        out[i] = max(out[i], x * (1 - far / reach))
        return out

    def picture(self, art, n, level):
        out, warmth = [], self.warmth()
        scale = art.paint.get('heat', self.SCALE)
        last = len(scale) - 1
        self.cover = [self.rest + (1 - self.rest) * min(1, x * self.GLOW) for x in warmth]
        for x, bright in zip(warmth, self.cover):
            at = x * last
            k = min(int(at), last - 1)
            gain = bright * level / 100
            out += (int((a + (b - a) * (at - k)) * gain + .5) for a, b in zip(scale[k], scale[k + 1]))
        return bytes(out)


class Strokes:
    """Finds a new press of a key whose light of the press before still fades. Quick taps on one key come
    before the light is out, and without this all of them had one colour (owner, 25.12.2026).

    Depth shows a press when the key has gone up and down by RISE. Windows tells about taps between two
    samples and about small Rapid Trigger movements. One press seen both ways counts once."""
    RISE = .15                              # share of the travel, a smaller movement is a trembling finger

    def __init__(self):
        self.down, self.told = [False] * KEYS, [True] * KEYS        # pressed; no press seen by depth waits for word from Windows
        self.turn = [0.0] * KEYS            # the last turning point of the key
        self.used = [False] * KEYS          # the present light belongs to a press already

    def feel(self, goal, events, light):
        """`goal` is the travel of every key now, `light` its light one frame ago. Returns the keys that need the next colour."""
        new = set()
        for k, x in enumerate(goal):
            self.turn[k] = (max if self.down[k] else min)(self.turn[k], x)
            if abs(x - self.turn[k]) >= self.RISE:
                self.down[k], self.turn[k] = not self.down[k], x
                if self.down[k]:
                    self.told[k] = False
                    new.add(k)
        for _, pressed, keys in events:
            for k in [k for k in keys if goal[k] or self.down[k]] or keys:
                if pressed and self.told[k]:
                    new.add(k)
                    self.down[k], self.turn[k] = True, goal[k]
                elif pressed:               # depth has shown this press already, maybe all of it
                    self.told[k] = True
                elif self.told[k]:          # else it is the end of an earlier press, told late
                    self.down[k], self.turn[k] = False, goal[k]
        again = [k for k in new if self.used[k] and light[k]]
        self.used = [k in new or u and light[k] > 0 for k, u in enumerate(self.used)]
        return again


class Mixing(Pressure):
    """Coloured lamps under the keys: every press gets the next colour, red, green or blue, or one of the two
    own ones. The deeper the key, the stronger its lamp. Where two of them meet, their light adds up: red and
    green give yellow. Wooting names an effect "Mixing" without a description, so this is our own reading."""
    LAMPS = ((255, 0, 0), (0, 255, 0), (0, 0, 255))

    def __init__(self):
        super().__init__()
        self.count, self.lamp = 0, [None] * KEYS
        self.strokes = Strokes()

    def feel(self, depths, events=()):
        before = self.levels
        woke = super().feel(depths, events)
        for k in self.strokes.feel([min(1.0, max(0, d - self.IDLE) / (self.FULL - self.IDLE)) for d in self.now], events, before):
            self.lamp[k] = None
        return woke

    def picture(self, art, n, level):
        lamps = art.paint.get('mixing', self.LAMPS)
        light, self.cover = [0.0] * FRAME, [0.0] * KEYS
        for key, x in enumerate(self.levels):
            if not x:
                self.lamp[key] = None
                continue
            if self.lamp[key] is None:
                self.lamp[key] = self.count
                self.count += 1
            x = self.reach(x)
            reach, colour = self.NEAR + self.WIDE * x, lamps[self.lamp[key] % len(lamps)]
            for i, far in enumerate(distances(key)):
                if far < reach:
                    gain = x * min(1, 1.35 * (1 - far / reach))
                    self.cover[i] = max(self.cover[i], gain)
                    for c in range(3):
                        light[3*i+c] += colour[c] * gain
        return bytes(int(min(255, v) * level / 100 + .5) for v in light)


class Surge:
    """Wave by strength. A light touch gives a small ring, a press to the bottom a wave over
    the whole board. The wave starts when the key stops going down, because only then its
    strength is known. Until then the key itself shows its depth. One step is one frame."""
    RISE = .15                              # a smaller movement is a resting finger
    QUICK_S, QUICK = Pressure.QUICK_S, .6   # a tap between two samples: at least a medium wave
    FALL = Pressure.FALL
    RING, WIDTH = Reactive.RING, Reactive.WIDTH
    NEAR, WIDE = 40, 680                    # reach in layout units; the board is 628 wide
    CURVE = 1.5                             # light touches stay small
    WEAK = .35                              # brightness of the weakest wave

    def __init__(self):
        self.n = self.count = 0
        self.now = [0.0] * KEYS
        self.low = [0.0] * KEYS             # the present movement started here
        self.top = [0.0] * KEYS             # and got as deep as this
        self.levels = [0.0] * KEYS          # light of the key itself
        self.tint = None                    # own LED colour, None for random ones
        self.tune = dict(spread=100)
        self.colours = [None] * KEYS
        self.sent = [-9] * KEYS             # frame of the last wave
        self.held = {}                      # keys of a Windows press -> its time and frame
        self.waves = []                     # [age, distance to each key, LED colour, strength]
        self.rest = self.cover = None       # as in Reactive, dark at rest anyway
        self.strokes = Strokes()

    def _colour(self, key):
        if self.colours[key] is None:
            self.colours[key] = self.tint or press_colour(self.count)
            self.count += 1
        return self.colours[key]

    def _send(self, key, strength):
        self.waves = [*self.waves, [0, distances(key), self._colour(key), strength]][-Reactive.LIMIT:]
        self.low[key] = self.top[key] = self.now[key]
        self.levels[key] = max(self.levels[key], strength)
        self.sent[key] = self.n

    def feel(self, depths, events=()):
        """Same as Pressure.feel."""
        self.n += 1
        span = Pressure.FULL - Pressure.IDLE
        before, self.now = self.now, [min(1.0, max(0, d - Pressure.IDLE) / span) if d <= 40 else 0.0
                                      for d in depths or [254] * KEYS]
        for k in self.strokes.feel(self.now, events, self.levels):
            self.colours[k] = None
        for k, x in enumerate(self.now):
            self.levels[k] = max(x, self.levels[k] - self.FALL, 0.0)
            if self.levels[k]:
                self._colour(k)
            else:
                self.colours[k] = None
            deeper = x > self.top[k]
            self.top[k] = max(self.top[k], x)
            if self.top[k] - self.low[k] >= self.RISE and (not deeper or x >= 1):
                self._send(k, self.top[k])
            elif x < self.low[k]:
                self.low[k] = self.top[k] = x
        for at, pressed, keys in events:
            who = [k for k in keys if self.now[k] or before[k] or self.n - self.sent[k] < 3] or keys
            if pressed:
                self.held[tuple(keys)] = at, self.n
                quick = depths is None
            else:
                since, frame = self.held.pop(tuple(keys), (-math.inf, 0))
                quick = at - since < self.QUICK_S
            if quick:
                # Not if samples have shown this press already, maybe a frame before Windows did.
                frame = self.n if pressed else frame
                for k in who:
                    if self.sent[k] < frame - 1:
                        self._send(k, max(self.QUICK, self.top[k]))
        edge = (Pressure.DOWN - Pressure.IDLE) / span
        return [k for k in range(KEYS) if before[k] < edge <= self.now[k] or self.sent[k] == self.n]

    def picture(self, art, n, level):
        """Draw the current state and move the waves one step on."""
        light = [0.0] * FRAME
        self.cover = [0.0] * KEYS

        def add(key, colour, gain):
            self.cover[key] = max(self.cover[key], gain)
            for c in range(3):
                light[3*key+c] = max(light[3*key+c], colour[c] * gain)
        for k, x in enumerate(self.levels):
            if x:
                add(k, self.colours[k], x)
        alive, ring = [], self.RING * self.tune['spread'] / 100
        for wave in self.waves:
            age, far, colour, strength = wave
            reach, front = self.NEAR + self.WIDE * strength ** self.CURVE, age * ring
            peak = self.WEAK + (1 - self.WEAK) * strength
            for i in range(KEYS):
                near = 1 - abs(far[i] - front) / self.WIDTH
                if near > 0 and far[i] < reach:
                    add(i, colour, near * peak * (1 - (far[i] / reach) ** 2))
            if front + ring - self.WIDTH < reach:
                alive.append([age + 1, *wave[1:]])
        self.waves = alive
        return bytes(int(v * level / 100 + .5) for v in light)


class Trigger:
    """What the keyboard decided for every key: green while it is on, red after it went off,
    or the two own colours.

    On and off come from Windows, so they are the decisions of the firmware itself with the
    present Rapid Trigger, fixed or SOCD settings of the key. Nothing is guessed from distances.
    Depth only tells how long red stays: until the key is all the way up, then it fades.
    """
    ON, OFF = (0, 255, 0), (255, 0, 0)
    FADE = (1, .8, .6, .42, .28, .16, .07)
    IDLE = Pressure.IDLE
    LOST = 2                                # frames at rest after which a green key missed its release

    def __init__(self):
        self.now = [0] * KEYS
        self.on = [None] * KEYS             # True green, False red, None dark
        self.wait = [[] for _ in range(KEYS)]   # changes not shown yet: one per frame, or fast ones merge
        self.age = [0] * KEYS               # frames at rest
        self.rest = self.cover = None       # as in Reactive, dark at rest anyway

    def _last(self, key):
        return self.wait[key][-1] if self.wait[key] else self.on[key]

    def feel(self, depths, events=()):
        """Same as Pressure.feel."""
        before, self.now = self.now, [d if d <= 40 else 0 for d in depths or [254] * KEYS]
        woke = {k for k in range(KEYS) if before[k] < Pressure.DOWN <= self.now[k]}
        for _, pressed, keys in events:
            # Several keys can type the same symbol. Depth tells which of them moved.
            if pressed:
                free = [k for k in keys if self._last(k) is not True]
                who = [k for k in free if self.now[k] or before[k]] or free
                woke |= set(who)
            else:
                lit = [k for k in keys if self._last(k)]
                who = ([k for k in lit if self.now[k] < before[k]] or lit
                       or [k for k in keys if self.now[k] or before[k]] or keys)
            for k in who:
                if self._last(k) is not pressed:
                    self.wait[k].append(pressed)
        for k, wait in enumerate(self.wait):
            while len(wait) > 2:            # never more than one frame late; the last state always wins
                del wait[:2]
            if wait:
                self.on[k], self.age[k] = wait.pop(0), 0
            elif self.on[k] is not None:
                rest = depths is not None and not self.now[k] if self.on[k] else self.now[k] <= self.IDLE
                self.age[k] = self.age[k] + 1 if rest else 0
                if self.age[k] >= (self.LOST if self.on[k] else len(self.FADE)):
                    self.on[k] = None
        return sorted(woke)

    def picture(self, art, n, level):
        out, self.cover = [], []
        lit, let_go = art.paint.get('trigger', (self.ON, self.OFF))
        for on, age in zip(self.on, self.age):
            colour, gain = (lit, 1) if on else (let_go, self.FADE[age]) if on is False else (let_go, 0)
            self.cover.append(gain)
            out += (int(v * gain * level / 100 + .5) for v in colour)
        return bytes(out)


class Acts:
    """For the depth screen: which keys are on, and between which two depths the last one went on.

    On and off are the decisions of the keyboard itself, as in Trigger. Depth comes only every 75 ms, and once more
    right after a press (LightService._look_now), so the point is told as the reading before the press and the one
    after it, never as one exact number. `low` is None if the key was as deep before: then it acted no deeper than `high`.
    """
    def __init__(self):
        self.trigger = Trigger()
        self.events = deque(maxlen=64)      # time, pressed or released, key. Filled by the listener thread
        self.samples = []                   # start and end of the request, depths. The last few
        self.open = []                      # presses that wait for the reading after them
        self.gone = []                      # late releases, to tell a tap that ended before that reading
        self.count = 0
        self.view = dict(on=[], last=None)  # replaced as a whole, read by another thread

    def sample(self, depths, start, end, keymap=None):
        fresh = []
        while self.events:
            at, down, key = self.events.popleft()
            keys = sources(key, keymap)
            if keys:
                fresh.append((at, down, keys))
        self.trigger.feel(depths, fresh)
        self.samples = [*self.samples[-3:], (start, end, self.trigger.now)]
        self.open += [(at, keys) for at, down, keys in fresh if down]
        self.gone = [*self.gone, *((at, keys) for at, down, keys in fresh if not down)][-32:]
        last, wait = self.view['last'], []
        for at, keys in self.open:
            after = next(((e, d) for s, e, d in self.samples if s >= at), None)
            if after is None:
                wait.append((at, keys))
                continue
            before = next((d for s, e, d in reversed(self.samples) if e <= at), None)
            was = before or [0] * KEYS
            # Several keys can type the same symbol. The one that moved most is it.
            key = max(keys, key=lambda k: (after[1][k] - was[k], after[1][k]))
            quick = not after[1][key] or any(at <= t <= after[0] and keys == k for t, k in self.gone)      # let go before it was read
            self.count += 1
            last = dict(key=key, n=self.count, low=None if quick or before is None or after[1][key] <= was[key] else was[key], high=None if quick else after[1][key])
        self.open = wait
        self.view = dict(on=[k for k, on in enumerate(self.trigger.on) if on], last=last)


class Magnet(Pressure):
    """The stock "magnetic radiation": a key and its neighbours shine in the chosen colour as
    strongly as the key is deep, and go out with it. A tap too quick for a sample is one flash."""
    FALL = QUICK_FALL = 1.0

    def picture(self, art, n, level):
        self.cover = [0.0] * KEYS
        for key, x in enumerate(self.levels):
            if x:
                deep = self.now[key]
                full = (deep - self.IDLE) / (self.FULL - self.IDLE)      # what the present depth alone gives
                gain = stock.glow(40 if x >= 1 and full < 1 else deep if x >= min(1, full) else 0)      # flash, depth, gap
                for i in stock.AREA[key]:
                    self.cover[i] = max(self.cover[i], gain)
        return bytes(int(v * gain * level / 100 + .5) for gain in self.cover for v in art.paint['magnet'][0])


PAINTERS = dict(pressure=Pressure, heat=Heat, mixing=Mixing, surge=Surge, trigger=Trigger, magnet=Magnet)


def stock_frame(name, art, n, level):
    """Frame n of a stock effect from boog75_stock."""
    t, own = stock.tick(name, n, art.pace), art.paint.get(name)
    shown = stock.painted(name, t, own) if own else stock.picture(name, t)
    low = art.tune['breath']['low'] / 100 if name == 'breath' else 0
    if low:
        shown = [[v * (1 - low) + top * low for v, top in zip(c, own[0])] for c in shown]
    return bytes(int(v * level / 100 + .5) for c in shown for v in c)


def scan_period(art):
    """Frames of the scanner's way there and back."""
    t, turn = art.tune['scan'], art.turn('scan')
    across = [c[t['vertical']] for c in LayerArt._centres.values()]
    exact = max(4, 2 * round((max(across) - min(across)) / KEY_PITCH / (t['rate'] * FRAME_S)))      # even: the band stops at the very edge
    # With the rainbow both turns must close together soon: a frame or two more or less is not seen.
    return exact if turn == 1 else min(range(max(4, exact - 2), exact + 3), key=lambda n: (math.lcm(n, turn), abs(n - exact)))


def scan_frame(art, n, level, rest):
    """A bright band runs over the rainbow or an own colour, there and back."""
    t, period = art.tune['scan'], scan_period(art)
    across = [LayerArt._centres[i][t['vertical']] for i in range(KEYS)]
    low, way = min(across), max(across) - min(across)
    at = low + way * (1 - abs(1 - 2 * (n % period) / period))
    gains = [rest + (1 - rest) * min(1, max(0, 1 - (abs(c - at) - KEY_PITCH * t['width'] / 2) / KEY_PITCH)) for c in across]
    own = art.frame(n % art.turn('scan'), level, 'scan')
    return bytes(int(v * gains[i // 3]) for i, v in enumerate(own)), gains


def show(name, art, n, level):
    """(frame, cover) of one of the effects of boog75_shows."""
    t, own = art.tune[name], art.paint.get(name)
    if name == 'ambient' and art.ambient:
        colours = art.ambient(t)
        return bytes(int(v * level / 100 + .5) for c in colours for v in c), [1] * KEYS
    lights = [(1, c) for c in shows.looked(name, t, n, own or LOOKS[t['look']], bool(own))] if name in shows.LOOKED else shows.light(name, t, n, own)
    return bytes(int(v * g * level / 100 + .5) for g, c in lights for v in c), [g for g, _ in lights]


def background(name, art, n, level):
    """Frame n of an effect that does not follow the keys."""
    if name in shows.NAMES:
        return show(name, art, n, level)[0]
    if name == 'scan':
        return scan_frame(art, n, level, art.tune['scan']['base'] / 100)[0]
    if name in FIELDS:
        return field_frame(name, art, n, level)
    return stock_frame(name, art, n, level) if name in stock.NAMES else render(name, n % PERIOD[name], level, art.paint.get(name, [None])[0], art.orbits)


def _whose(name):
    """Whose own colour the board takes under this effect. The two colours of Rapid Trigger have a meaning, so not they."""
    return None if name == 'trigger' else name


def lit(name, art):
    """An effect that would be dark at rest, but the person wants the board to shine under it."""
    t = art.tune.get(name, {})
    return bool(t.get('inverted') or (name in LOCAL or t.get('random')) and t.get('base'))


def shows_colours(name, art):
    """Is the rainbow with its own speed seen in this effect?"""
    return _whose(name) not in art.paint and (name in (*TWINS, 'scan') or lit(name, art) or name == 'trail' and not art.tune['trail']['random'])


def from_base(name, names, art):
    """The base whose colours the light of this effect shows, or None. `names` as from in_order(). It is the chosen one or the
    base that is on; a painting of all 81 keys is a base too, called 'paint'."""
    now = 'paint' if len(art.mask) == KEYS else names[0] if names[0] in BOARD else None
    return art.donors.get(name) or now if name in art.based['list'] and not art.tune.get(name, {}).get('inverted') else None


def lenders(names, art):
    """Bases that are not on the keyboard themselves and only give their colours to an effect. Each has a step of its own."""
    given = {from_base(k, names, art) for k in names}
    return tuple(k for k in BOARD if k in given and k not in names)


def turn(name, art):
    """Frames until the background repeats, 1 for effects that only follow the keys."""
    if name == 'scan':
        return math.lcm(scan_period(art), art.turn(name))
    if name in FIELDS:
        return field_period(name, art)
    if name in (*shows.BASES, *shows.MOVING):
        return shows.period(name, art.tune[name])
    return art.turn(_whose(name)) if name in (*TWINS, 'trail') or lit(name, art) else stock.period(name, art.pace) if name in stock.NAMES else PERIOD.get(name, 1)


# ---- several effects at once ----------------------------------------------
def check_mix(names):
    """One to four different effects. Of those that would hide or repeat each other only one: so one base."""
    if not (isinstance(names, (list, tuple)) and 1 <= len(names) <= TOGETHER and all(isinstance(k, str) and k in SCENES for k in names)
            and len(set(names)) == len(names) and all(sum(k in group for k in names) <= 1 for group in (TWINS, BOARD))):
        raise ValueError('Invalid effects')
    return list(names)


def chosen(data):
    """Effects of the saved settings, in the order of choice. An unsuitable extra one is left out."""
    out = [data['scene']]
    for k in data['extra']:
        try:
            out = check_mix([*out, k])
        except ValueError:
            pass
    return out


def in_order(names):
    return tuple(sorted(names, key=ORDER.index))


def over(below, frame, cover):
    """`frame` on top of `below`. Where it is dark, `below` stays as it is."""
    return bytes(min(255, int(b * (1 - cover[i // 3]) + v + .5)) for i, (b, v) in enumerate(zip(below, frame)))


def on_mask(art, frame, level, cover=None, rest=0, gain=1):
    """The keys painted by hand. Over a base they hide it. An effect without a base below it is seen on
    them by its light alone, without its dim board at rest. `gain` is the brightness the frame has already."""
    out = bytearray(frame)
    for key, colour in art.mask.items():
        light = share = 0
        if cover and cover[key] and rest < 1:
            light = max(0, cover[key] - rest) / (1 - rest); share = light / cover[key]
        for c, v in enumerate(colour, 3 * key):
            out[c] = min(255, int(v * level / 100 * (1 - light * gain) + frame[c] * share + .5))
    return bytes(out)


class Mix:
    """Draws one or more effects into one frame. The lowest one looks as it does alone. The others
    cover it only where they shine: their own dim board at rest is not drawn. An effect of half brightness
    also covers by half, so it never leaves a dark hole in the one below."""

    def __init__(self):
        self.painters = {}                  # name -> Reactive or one of PAINTERS

    def draw(self, names, art, steps, level, depths=None, events=(), fresh=None, down=()):
        """(frame, keys that went down as depth shows it). `names` as from in_order().

        `fresh` are the events new enough to be drawn; Trigger needs all of them. `down` are the keys pressed now.
        `steps` holds a step for every effect and for every one of lenders().
        """
        fresh = events if fresh is None else fresh
        self.painters = {k: p for k, p in self.painters.items() if k in names}
        out, woke = None, set()
        given = {k: g for k in names if (g := from_base(k, names, art))}
        bare = {g: background(g, art, steps[g], level) for g in {*given.values()} - {'paint'}}      # these bases at full brightness
        if 'paint' in given.values():
            bright = level / 100 / art.gains.get('paint', 1)
            bare['paint'] = bytes(min(255, int(v * bright + .5)) for i in range(KEYS) for v in art.mask[i])
            out = scaled(on_mask(art, bytes(FRAME), level), art.based['rest'] / 100)
            names = [k for k in names if k not in BOARD]
        for name in names:
            n = steps[name]
            tune, rest, gain = art.tune.get(name, {}), 0, art.gains.get(name, 1)
            if name in given and not out:           # no base below: the board at rest is dim in the same colours
                out = on_mask(art, scaled(bare[given[name]], gain * tune.get('base', 0) / 100), level)
            if name in bare:
                frame, cover = bare[name], None
            elif name == 'scan':
                rest = 0 if out else tune['base'] / 100
                frame, cover = scan_frame(art, n, level, rest)
            elif name in (*shows.BASES, *shows.MOVING):
                frame, cover = show(name, art, n, level)
                if name in BOARD:
                    cover = None
            elif name not in (*REACTIVE, *DEPTH):
                frame = background(name, art, n, level)
                full = max(art.paint[name][0]) or 255 if name in art.paint else 255     # a dark own colour covers like a bright one
                cover = [min(1, max(frame[i:i+3]) * 100 / (full * level)) for i in range(0, FRAME, 3)] if out or art.mask and name not in BOARD else None
            else:
                p = self.painters.get(name)
                if p is None:
                    p = self.painters[name] = PAINTERS[name]() if name in PAINTERS else reactive(name, art)
                p.rest = rest = 0 if out or tune.get('inverted') else tune['base'] / 100
                if name in DEPTH:
                    p.tune = tune
                if name == 'surge':
                    p.tint = art.paint.get(name, [None])[0]
                if name in PAINTERS:
                    woke.update(p.feel(depths, events if name == 'trigger' else fresh))
                    frame = p.picture(art, n, level)
                else:
                    p.art = art
                    p.hold(down)
                    for _, pressed, keys in fresh:
                        if pressed:
                            # Next to a depth effect it is often known which of the keys it was.
                            p.press(*([k for k in keys if depths and Pressure.IDLE < depths[k] <= 40] or keys))
                    frame = p.frame(n, level)
                cover = p.cover
                if lit(name, art) and (not out or tune.get('inverted')):
                    base, whose = tune['base'] / 100, _whose(name)
                    board = out or on_mask(art, scaled(art.frame(n % art.turn(whose), level, whose), gain), level)
                    if tune.get('inverted'):
                        out = over(board, bytes(FRAME), [c * (1 - base) * (gain if out else 1) for c in cover])
                        continue
                    out = on_mask(art, bytes(int(v * base + .5) for v in board), level)
            if name in bare:                        # it goes dim, or nobody would see its colours in the light above
                gain *= art.based['rest'] / 100
            elif name in given:
                frame = bytes(int(v * cover[i // 3] + .5) for i, v in enumerate(bare[given[name]]))
            frame = scaled(frame, gain)
            out = over(out, frame, cover if gain == 1 else [c * gain for c in cover]) if out else on_mask(art, frame, level, cover, rest, gain)
        return out, sorted(woke)


def rapid(path):
    """(depth, True for on, False for off, None) as Rapid Trigger decides along this path."""
    on, turn = False, 0                     # the last turning point
    for d in path:
        turn, change = max(turn, d) if on else min(turn, d), None
        if abs(d - turn) >= 4:
            on, turn = not on, d
            change = on
        yield d, change


RAPID = (0, 12, 26, 38, 38, 30, 24, 24, 32, 38, 38, 30, 30, 38, 38, 24, 10, *[0] * 8)


def mix_demo(names, art, level):
    """Frames for the window: the background alone, then a key now and then."""
    names = in_order(names)
    every = *names, *lenders(names, art)
    periods = [min(240, turn(k, art)) if k in shows.NAMES else turn(k, art) for k in every]      # stars and rain repeat after minutes
    whole = math.lcm(*periods)
    if whole > 240 and len(periods) > 1:
        whole = max(periods)                # the slower one closes its turn, the other one jumps once
    total = whole * -(-120 // whole)
    mix, out, keys, moves, down = Mix(), [], (32, 47, 38, 75), [], []
    for n in range(total):
        if n % 40 == 10 and n + 30 <= total:
            key, moves = keys[n // 40 % len(keys)], list(rapid(RAPID))
        depths, events = [254] * KEYS, []
        if moves:
            d, change = moves.pop(0)
            depths[key] = d or 254
            events = [] if change is None else [(n * FRAME_S, change, [key])]
            down = down if change is None else [key] if change else []
        out.append(mix.draw(names, art, dict.fromkeys(every, n), level, depths, events, down=down)[0])
    return out


def depth_demo(scene, art, level):
    """Frames for the picture in the window: slow presses of a few keys."""
    if scene == 'trigger':
        return trigger_demo(art, level)
    p, keys, out = PAINTERS[scene](), (32, 75, 38, 57), []
    p.tune, p.rest = art.tune[scene], art.tune[scene]['base'] / 100
    if scene == 'surge':
        p.tint = art.paint.get(scene, [None])[0]
    deep = (24, 40, 16, 9) if scene == 'surge' else (40,) * 4
    total = art.turn(scene) if scene == 'pressure' and art.turn(scene) > 1 else 80
    for n in range(total):
        t, i = n % 20, n // 20 % len(keys)
        depths = [254] * KEYS
        if n - t + 20 <= total:
            depths[keys[i]] = min(deep[i], 4 * t) if t < 12 else max(0, deep[i] - 8 * (t - 11))
            if scene == 'mixing' and t > 2:
                depths[keys[i] + 2] = min(depths[keys[i]], 4 * t - 8) or 254         # a second key: their colours meet
        p.feel(depths)
        out.append(p.picture(art, n, level))
    return out


def trigger_demo(art, level):
    """Frames for the window: a key goes down, moves up and down a little, and is let go."""
    p, out = Trigger(), []
    for key in (32, 47, 38):
        for d, change in rapid(RAPID):
            depths = [254] * KEYS
            depths[key] = d or 254
            p.feel(depths, [] if change is None else [(0, change, [key])])
            out.append(p.picture(art, 0, level))
    return out


def reactive_demo(scene, art, level):
    """Frames for the picture in the window, as if somebody typed."""
    r = reactive(scene, art)
    r.rest = art.tune[scene]['base'] / 100
    total = turn(scene, art) if turn(scene, art) > 1 else 64
    keys, out, hold = (32, 52, 47, 38, 75, 18), [], art.tune[scene].get('hold')
    every = 20 if hold else 8               # held keys one after another, each for a second
    for n in range(total):
        key = keys[n // every % len(keys)]
        if n % every == 2 and n + (every if hold else 16) <= total:
            r.press(key)
        if hold:
            r.hold([key] if 2 <= n % every < 15 else [])
        out.append(r.frame(n, level))
    return out


def sources(key, keymap=None):
    """Keys that could have sent what Windows reports as `key`.

    Raw Input tells the symbol, not the physical key. If two keys are set to the same
    symbol, a press of either one looks the same and both are returned.
    `keymap` is the last one read from the keyboard. Until then nothing is taken for reassigned.
    """
    raw = keymap or bytes(v for c in PLAIN_CODES for v in (c, 0))
    code = key - OTHER if key >= OTHER else PLAIN_CODES[key]
    same = [i for i in range(KEYS) if raw[2*i] == code and not raw[2*i+1]]
    if key >= OTHER:
        return same             # a symbol without a usual place, like Print Screen: only where Remap has put it, or nowhere
    if raw[2*key] in (0xDA, 0x98) and key not in same:      # DKS, Mod Tap, macro: output unknown here
        same.append(key)
    return same or [key]


def dim(frame, glow):
    """`glow` is 0..1 for each key."""
    return frame if min(glow) >= 1 else bytes(int(v * glow[i // 3] + .5) for i, v in enumerate(frame))


class Glow:
    """Brightness of each key for sleep: all fade out together, then light comes
    back as a wave from the pressed key. One step is one frame (75 ms)."""
    FADE_OUT = 1 / 27                       # about 2 s
    SPEED, SOFT = 30, 240                   # wave front and its soft edge, layout units; one key is 38
    EVEN = 1 / 16                           # 1.2 s, when it is not known which key woke the light

    def __init__(self):
        self.keys = [1.0] * KEYS
        self.waves = []                     # [age, distance to each key]

    def dark(self):
        return max(self.keys) <= 0

    def step(self, sleepy, pressed, instant=False):
        if sleepy:
            self.waves = []
            self.keys = [max(0.0, g - self.FADE_OUT) for g in self.keys]
        elif instant:
            self.__init__()
        elif min(self.keys) < 1:
            self.waves = [*self.waves, *([0, distances(k)] for k in pressed)][-Reactive.LIMIT:]
            if self.waves:
                for i, g in enumerate(self.keys):
                    # Squared: LEDs are linear, and a linear rise looks like a jump.
                    self.keys[i] = max(g, *(min(1, max(0, ((age + 2) * self.SPEED - far[i]) / self.SOFT)) ** 2
                                            for age, far in self.waves))
                self.waves = [[age + 1, far] for age, far in self.waves]
            else:
                self.keys = [min(1.0, g + self.EVEN) for g in self.keys]
        else:
            self.waves = []
        return self.keys


def idle_seconds():
    """Time since the last keyboard or mouse input in Windows. Only if key events are unavailable."""
    if os.name != 'nt':
        return 0.0
    import ctypes

    class Info(ctypes.Structure):
        _fields_ = [('size', ctypes.c_uint), ('time', ctypes.c_uint)]
    info = Info(ctypes.sizeof(Info), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return ((ctypes.windll.kernel32.GetTickCount() - info.time) & 0xFFFFFFFF) / 1000


def caps_lock():
    """Is Caps Lock on in Windows? Asks about nothing else and changes nothing."""
    if os.name != 'nt':
        return False
    import ctypes
    return bool(ctypes.windll.user32.GetKeyState(0x14) & 1)


# ---- wire format ----------------------------------------------------------
def seal(p):
    p = bytearray(p)
    p[63] = 0
    p[63] = (0x55 - sum(p)) & 255
    return bytes(p)


def _rgb_header(part, kind, crc, seq):
    p = bytearray(64)
    p[:8] = bytes((0, 0x60, 0, 0x3C, 0xA7, 4, part, kind))
    struct.pack_into('<IH', p, 8, crc, seq)
    return p


def encode(previous, frame, seq):
    """Reports for one frame: a delta when at most 48 keys changed."""
    if not 1 <= seq <= 65535 or len(frame) != FRAME:
        raise ValueError('frame')
    crc = zlib.crc32(frame)
    changes = None
    if previous is not None:
        changes = [bytes([i]) + frame[3*i:3*i+3] for i in range(KEYS)
                   if previous[3*i:3*i+3] != frame[3*i:3*i+3]]
    out = []
    if changes is None or len(changes) > 48:
        for i in range(5):
            p = _rgb_header(i, 0x23, crc, seq)
            chunk = frame[49*i:49*i+49]
            p[14:14+len(chunk)] = chunk
            out.append(seal(p))
    else:
        for start in range(0, len(changes), 12):
            block = changes[start:start+12]
            p = _rgb_header(start // 12, 0x25, crc, seq)
            p[14:62] = b''.join(block + [block[-1]] * (12 - len(block)))
            p[62] = int(start + 12 >= len(changes))
            out.append(seal(p))
    return out


def control(part, seq):
    """part 5 releases the light, part 6 keeps an unchanged frame alive."""
    return seal(_rgb_header(part, 0x23, RELEASE_TAG, seq))


def probe():
    p = bytearray(64)
    p[:8] = bytes((0, 0x60, 0, 0x3C, 0xA7, 4, 0xFF, 0x42))
    p[8:24] = secrets.token_bytes(16)
    return seal(p)


def identity_query():
    p = bytearray(64)
    p[1], p[12] = 2, 0xA4
    p[16:32] = secrets.token_bytes(16)
    return seal(p)


def settings_query():
    p = bytearray(64)
    p[1] = 0x19
    p[30:46] = secrets.token_bytes(16)
    return seal(p)


def depth_query(token):
    return seal(b'\0\x36\0\0DW46\0\x51\0' + struct.pack('<I', token) + bytes(49))


def depths(token, r):
    """81 key depths, 0..40 and 254 or 255 at rest. None if the keyboard was busy."""
    if r[2] == 0xA2:
        want = bytearray(depth_query(token))
        want[2] = 0xA2
        if r == seal(want):
            return None
    elif r[2] == 0xA1 and r[3:7] == struct.pack('<I', token):
        bits, out = int.from_bytes(r[7:62], 'little'), []
        for _ in range(40):
            second, first = divmod(bits & 2047, 43)
            out += first, second
            bits >>= 11
        out.append(r[62])
        if max(out) <= 42:
            return [v if v <= 40 else v + 213 for v in out]
    raise LightError('link', 'bad depth reply ' + bytes(r[:16]).hex())


def validate_light(q):
    """Fail closed. Only volatile RGB, and the three tagged read requests."""
    q = bytes(q)
    if len(q) != 64 or sum(q) % 256 != 0x55 or q[0] or q[2]:
        raise ValueError('Invalid effect report')
    if q[1] == 2:
        ok = q[12] == 0xA4 and not any(q[3:12] + q[13:16] + q[32:63])
    elif q[1] == 0x19:
        ok = not any(q[2:30] + q[46:63])
    elif q[1] == 0x36:
        ok = q[2:11] == b'\0\0DW46\0\x51\0' and not any(q[15:63])
    elif q[1] == 0x60:
        ok = q[3:6] == b'\x3c\xa7\x04' and (
            (q[7] == 0x23 and q[6] <= 6) or (q[7] == 0x25 and q[6] <= 3) or
            (q[6:8] == b'\xff\x42' and not any(q[24:63])))
    else:
        ok = False
    if not ok:
        raise ValueError('Report is not allowed for effects')
    return q


def is_notice(r):
    """The keyboard tells that Fn and a key changed its mode, colour, brightness or speed.

    Firmware 5C92 sends 04, 94..97, 01, the new value and zeros, at any moment and
    without the usual checksum. It is not a reply to anything.
    """
    return len(r) == 64 and r[0] == 4 and 0x94 <= r[1] <= 0x97 and r[2] == 1 and not any(r[4:])


class LightError(IOError):
    """`kind` is a stable key the UI translates."""
    def __init__(self, kind, detail=''):
        self.kind = kind
        super().__init__(f'{kind}: {detail}' if detail else kind)


class Refused(LightError):
    """The keyboard explicitly declined a frame (Fn layer, mode change, busy)."""
    def __init__(self, detail=''):
        super().__init__('refused', detail)


FN_LEVELS = [bytes(int(v * n / 9 + .5) for v in range(256)) for n in range(10)]      # Fn + Down and Fn + Up: 9 is full, 0 is dark


class LightSession:
    """Every method must run inside driver.transaction()."""
    FN_S = .3                           # so long after a notice the keyboard may still draw its answer to the key

    def __init__(self, driver, sleep=time.sleep, clock=time.monotonic):
        self.driver, self.sleep, self.clock = driver, sleep, clock
        self.active = False
        self.settings = None
        self.brightness = None              # 0..9, the keyboard's own: Fn + Down and Fn + Up
        self._told = -math.inf              # when the keyboard last told about Fn and a light key
        self.last = None
        self.seq = self._tried = secrets.randbelow(65535) + 1        # of the frame shown last, of the one sent last

    # -- transport
    def drain(self):
        for _ in range(64):
            if not self.driver.dev.read_soft(65, 1):
                return
        raise LightError('link', 'unexpected report flood')

    def ask(self, q, wait=TIMEOUT_S, mine=lambda r: True):
        """`mine` tells the reply from a late one to an earlier request of the same kind."""
        q = validate_light(q)
        dev = self.driver.dev
        if dev.write(b'\0' + q) != 65:
            raise LightError('link', 'short write')
        end = self.clock() + wait
        while self.clock() < end:
            r = bytes(dev.read_soft(65, int(min(wait, .1) * 1000)) or b'')
            if len(r) == 65 and r[0] == 0:
                r = r[1:]
            if not r:
                continue
            if is_notice(r):
                # The firmware builds it in the buffer that also receives requests, so our
                # reply can be lost. That ends as a timeout; the request is not sent again.
                log.info('keyboard notice %02x, value %d', r[1], r[3])
                self._told = self.clock()
                if r[1] == 0x96 and r[3] <= 9:
                    self.brightness = r[3]
                continue
            if len(r) != 64 or sum(r) % 256 != 0x55:
                # Nothing else is expected here. Say what arrived.
                differs = [i for i, (a, b) in enumerate(zip(r, q)) if a != b]
                raise LightError('link', f'invalid reply: length {len(r)}, sum {sum(r) % 256:#x}, request '
                                         f'{q[:8].hex()}, reply {r[:14].hex()}, differs at {differs}')
            if r[1] == q[1] and mine(r):
                return r
        raise LightError('timeout')

    def ack(self, q):
        """True if accepted, False if explicitly declined."""
        r = self.ask(q)
        want = bytearray(q)
        want[2] = 0x31
        if r == seal(want):
            return True
        if r[:3] == b'\x00\x60\x06' and not any(r[3:63]):
            return False
        raise LightError('link', 'reply does not match the request')

    # -- checks
    def identify(self):
        """Only R104 answers this tagged version request in its own way."""
        for _ in range(2):
            q = identity_query()
            want = bytearray(q)
            want[3:12] = bytes((8, 0x30, 0, 0x44, 0, 0, 0x11, 8, 1))
            legacy = seal(want)
            for i in range(16, 20):
                want[i] ^= 255
            r = self.ask(q)
            if r != seal(want):
                raise LightError('firmware', 'legacy' if r == legacy else 'unknown')

    def read_settings(self):
        prior = None
        for _ in range(4):
            q = settings_query()
            r = self.ask(q)
            if r[:4] != b'\x00\x19\x00\x1a' or r[30:63] != q[30:63]:
                raise LightError('link', 'untagged settings reply')
            now = r[4:30]
            if now == prior:
                return now
            prior = now
        raise Refused('settings are changing')

    def check_settings(self):
        s = self.read_settings()
        if s[0] != 1:
            raise LightError('lights_off')
        if s[1] != 2 or s[2] > 9 or s[3] > 3 or s[4] > 6:
            raise LightError('mode')
        self.settings, self.brightness = s, s[2]        # 0 is no reason to go: our picture is dark then, and Fn + Up brings it back
        return s

    def wait_idle(self, pauses):
        for pause in (*pauses, None):
            if self.ack(probe()):
                return True
            if pause is not None:
                self.sleep(pause)
        return False

    # -- lifecycle
    def begin(self, frame):
        """Identify, check, then show the first full frame."""
        self.drain()
        self.identify()
        for pause in (.011, .029, .053, None):
            self.check_settings()
            if not self.wait_idle((.005, .009, .014, .020, .027, .035)):
                raise Refused('busy')
            if self._send(None, self._keyed(frame)):
                self.active = True
                return
            if pause is None:
                raise Refused('first frame')
            self.sleep(pause)

    def _keyed(self, frame):
        """The frame as bright as the keyboard is set by Fn + Down and Fn + Up."""
        return frame if self.brightness is None else frame.translate(FN_LEVELS[self.brightness])

    def _send(self, previous, frame):
        self._tried = self._tried % 65535 + 1
        for q in encode(previous, frame, self._tried):
            if not self.ack(q):
                return False
        self.last, self.seq = frame, self._tried
        return True

    def show(self, frame):
        if not self.active:
            raise LightError('link', 'no session')
        # After Fn and a light key the firmware sends the picture to the LEDs once more and declines a frame that ends
        # meanwhile. It still holds our picture (seen on its code), so the frame is sent again. Giving up here showed the
        # stock white for a second or more at every Fn + Down. Again means whole: the declined changes stay in its buffer.
        now = self._keyed(frame)
        ok = self.ack(control(6, self.seq)) if now == self.last else self._send(self.last, now)
        for pause in (.003, .006, .012):
            if ok or self.clock() - self._told > self.FN_S:
                break
            self.sleep(pause)
            self.check_settings()           # Fn also changes the mode and turns the light off: then it is not ours
            ok = self._send(None, self._keyed(frame))
        if not ok:
            self.active = False
            raise Refused('frame')

    def depth(self):
        """How deep every key is pressed now, None if the keyboard cannot tell at this moment.

        The firmware is silent on purpose when the request meets a sensor update
        (fail_pack in packed.s), about once in 500 frames on the real keyboard. Nothing
        is lost then: this request changes nothing, and the picture goes on.
        """
        token = secrets.randbelow(1 << 32)
        tag = struct.pack('<I', token)
        try:
            return depths(token, self.ask(depth_query(token), DEPTH_WAIT_S, lambda r: tag in (r[3:7], r[11:15])))
        except LightError as e:
            if e.kind != 'timeout':
                raise

    def close(self):
        """Give the light back. True once the keyboard confirms it is idle."""
        if not self.active:
            return True
        self.active = False
        if not self.ack(control(5, self.seq)):
            # Declined means the lease is already gone.
            pass
        return self.wait_idle((.005,) * 11)


# ---- preferences ----------------------------------------------------------
def default_folder():
    base = os.environ.get('LOCALAPPDATA') if os.name == 'nt' else None
    return Path(base or Path.home()) / 'AetherHE-BOOG75'


class Prefs:
    # Program 1.30.0 throws away all own colours if it meets an effect it does not know there, and all settings
    # if it meets one in `extra`. So these are kept beside them in the file, and the owner can go back without losing anything.
    NEW = ('scan', 'trail', 'mixing')
    DEFAULT = dict(enabled=False, scene='contour', extra=[], level=60, lang='ru',
                   sleep=0, speed=SPEED,
                   paint=default_paint(), pace=stock.PACE, tune=default_tune(), mask=MASK, gains={}, areas=SCREEN, orbits=ORBITS, based=FROM_BASE, donors=DONORS, caps=CAPS)
    # What 2.0.13 and older do not know goes into the field `v21`, with something similar in the old ones: such
    # a program drops the whole `paint`, `tune` or list of effects if it meets an unknown name there.
    OLD = dict(flow='wave', pulse='cycle', noise='cycle', spiral='spin')
    # The same for programs 2.1.0 to 2.2.0, which read `v21`. What they do not know is in `v23`.

    def __init__(self, path=None):
        self.path = Path(path) if path else default_folder() / 'effects.json'
        self.data = dict(self.DEFAULT)
        self.off_unsaved = False
        self._kept = {}                     # for older programs, in case the owner goes back to one
        self._lock = threading.Lock()       # the window and the tray menu change it from their own threads
        try:
            raw = json.loads(self.path.read_text(encoding='utf-8'))
            self._without_gone(raw)
            self._kept = {k: raw[k] for k in GONE if k in raw}
            if isinstance(raw.get('paint'), dict) and isinstance(raw.get('paint_new'), dict):
                raw['paint'] = {**raw['paint'], **raw['paint_new']}
            raw['extra'] = raw.get('extra_new', raw.get('extra', []))
            self._newer(raw)
            for k, v in raw.items():
                if self.valid(k, v):
                    self.data[k] = {**self.data[k], **check_paint(v)} if k == 'paint' else tuned(self.data[k], check_tune(v)) if k == 'tune' else v
            if 'paint' not in raw:
                self._paint_before_1_30(raw)
        except (OSError, ValueError, AttributeError):
            pass

    @staticmethod
    def _without_gone(raw):
        """An unknown name would spoil a whole list of effects, and all own colours or all brightnesses with it."""
        def now(v): return GONE.get(v, v) if isinstance(v, str) else v
        for d in (raw, *(v for v in raw.values() if isinstance(v, dict))):
            if 'scene' in d:
                d['scene'] = now(d['scene'])
            for k in ('extra', 'extra_new', 'scenes'):
                if isinstance(d.get(k), list):
                    d[k] = [now(v) for v in d[k]]
            for k in ('paint', 'gains', 'donors'):
                if isinstance(d.get(k), dict):
                    d[k] = {e: now(v) for e, v in d[k].items() if e not in GONE}

    def _newer(self, raw):
        """Put back what _save kept apart for older programs. A damaged part leaves the older one."""
        for new in (raw.get('v21'), raw.get('v23'), raw.get('v24'), raw.get('v25'), raw.get('v26'), raw.get('v27')):
            if not isinstance(new, dict):
                continue
            try:
                if 'scenes' in new:
                    raw['scene'], *raw['extra'] = check_mix(new['scenes'])
            except ValueError:
                pass
            for part, check in (('paint', check_paint), ('tune', check_tune), ('gains', check_gains)):
                if part not in new:
                    continue
                try:
                    more, old = check(new.get(part)), raw[part] if isinstance(raw.get(part), dict) else {}
                    if part == 'tune':              # an effect may have got new parameters
                        more = {k: {**(old[k] if isinstance(old.get(k), dict) else {}), **v} for k, v in more.items()}
                    raw[part] = {**old, **more}
                except ValueError:
                    pass

    def _paint_before_1_30(self, raw):
        """One colour used to serve all effects that had a choice."""
        tint = raw.get('tint')
        if isinstance(tint, str) and _HEX.fullmatch(tint):
            old = {k: dict(own=k in stock.COLOURED or raw.get('random') is False, colours=[tint.lower()])
                   for k in ('flash', 'ripple', 'surge', *stock.COLOURED)}
            self.data['paint'] = {**self.data['paint'], **old}

    @staticmethod
    def valid(key, value):
        def paint_ok():
            try:
                return bool(check_paint(value))
            except ValueError:
                return False
        def tune_ok():
            try:
                return bool(check_tune(value))
            except ValueError:
                return False
        def extra_ok():
            try:
                return value == [] or bool(check_mix(value)) and len(value) < TOGETHER
            except ValueError:
                return False
        def mask_ok():
            try:
                return check_mask(value) == value
            except ValueError:
                return False
        def areas_ok():
            try:
                return check_areas(value) == value
            except ValueError:
                return False
        def orbits_ok():
            try:
                return check_orbits(value) == value
            except ValueError:
                return False
        def based_ok():
            try:
                return check_based(value) == value
            except ValueError:
                return False
        def donors_ok():
            try:
                return check_donors(value) == value
            except ValueError:
                return False
        def caps_ok():
            try:
                return check_caps(value) == value
            except ValueError:
                return False
        def gains_ok():
            try:
                return check_gains(value) == value
            except ValueError:
                return False
        return {'enabled': lambda: type(value) is bool,
                'mask': mask_ok,
                'gains': gains_ok,
                'areas': areas_ok,
                'orbits': orbits_ok,
                'based': based_ok,
                'donors': donors_ok,
                'caps': caps_ok,
                'scene': lambda: value in SCENES,
                'extra': extra_ok,
                'level': lambda: type(value) is int and value in LEVELS,
                'sleep': lambda: type(value) in (int, float) and value in SLEEP_MINUTES,
                'speed': lambda: type(value) is int and value in SPECTRUM,
                'pace': lambda: type(value) is int and value in stock.PACES,
                'paint': paint_ok,
                'tune': tune_ok,
                'lang': lambda: value in ('ru', 'en')}.get(key, lambda: False)()

    def update(self, *, _expected=None, **changes):
        if 'mask' in changes:
            changes['mask'] = check_mask(changes['mask'])
        if 'areas' in changes:
            changes['areas'] = check_areas(changes['areas'])
        if 'orbits' in changes:
            changes['orbits'] = check_orbits(changes['orbits'])
        if 'based' in changes:
            changes['based'] = check_based(changes['based'])
        if 'donors' in changes:
            changes['donors'] = check_donors(changes['donors'])
        if 'caps' in changes:
            changes['caps'] = check_caps(changes['caps'])
        for k, v in changes.items():
            if not self.valid(k, v):
                raise ValueError(f'Invalid {k}')
        with self._lock:
            # A tray or window edit can arrive while the profile writes the keyboard.
            if _expected is not None and any(self.data[k] != _expected[k] for k in changes):
                raise ValueError('Light settings changed during profile application. Review again.')
            if 'paint' in changes:                  # only some effects are named, the others keep theirs
                changes['paint'] = {**self.data['paint'], **check_paint(changes['paint'])}
            if 'tune' in changes:
                changes['tune'] = tuned(self.data['tune'], check_tune(changes['tune']))
            if 'gains' in changes:                  # full brightness is not written down
                changes['gains'] = {k: v for k, v in {**self.data['gains'], **changes['gains']}.items() if v != 100}
            if not self.off_unsaved and all(self.data[k] == v for k, v in changes.items()):
                return
            candidate = {**self.data, **changes}
            try:
                self._save(candidate)
            except OSError:
                if changes.get('enabled') is False:
                    self.data = {**self.data, 'enabled': False}
                    self.off_unsaved = True
                raise
            self.data = candidate
            self.off_unsaved = False

    def _save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix='.tmp')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                paint, scenes = data['paint'], [data['scene'], *data['extra']]
                tune = {k: {p: v for p, v in t.items() if p != 'hold'} for k, t in data['tune'].items()}       # 2.5.3 and older do not know it
                late = shows.SINCE_2_4              # for 2.3.0 the same trick once more
                before = ['plasma' if k in late else k for k in scenes]
                known = [shows.STAND_IN.get(k) if k in shows.NAMES else k for k in scenes]
                known = [k for k in known if k] or ['comet']
                known = chosen(dict(scene=known[0], extra=known[1:]))
                first, *more = [self.OLD.get(k, k) for k in known]
                more = chosen(dict(scene=first, extra=more))[1:][:2]
                def only(d, names): return {k: d[k] for k in names if k in d}
                old = [k for k in SCENES if k not in (*FIELDS, *shows.NAMES)]
                json.dump({**self._kept, **data, 'scene': first, 'extra': [k for k in more if k not in self.NEW], 'extra_new': more, 'gains': {k: v for k, v in data['gains'].items() if k not in late},
                           'paint': only(paint, [k for k in old if k not in self.NEW]), 'paint_new': only(paint, self.NEW), 'tune': only(tune, old),
                           'v21': dict(scenes=known, paint=only(paint, FIELDS), tune=only(tune, FIELDS)),
                           'v23': dict(scenes=before, paint=only(paint, shows.NAMES), tune=only(tune, [k for k in shows.NAMES if k not in late])),
                           'v24': dict(scenes=scenes, tune={k: {p: v for p, v in tune[k].items() if p not in shows.SINCE_2_5} for k in late}, gains=only(data['gains'], late)),
                           'v25': dict(tune={k: only(tune[k], shows.SINCE_2_5) for k in late}),
                           'v26': dict(tune={k: dict(hold=t['hold']) for k, t in data['tune'].items() if 'hold' in t}),
                           'v27': dict(scenes=scenes)}, f)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)


# ---- service --------------------------------------------------------------
# Goes in steps of 15.6 ms on Windows, too coarse to tell whether a press came before a reading or after it: LightService.exact.
MONOTONIC = time.monotonic


class LightService:
    """Owns the effect thread.

    Lock order everywhere: `gate` (the Api lock), then driver.transaction().
    A settings command arriving through the driver first gives the light back
    (`before_command`), so both never talk to the keyboard at the same time.
    """
    SETTLE_S = 1.0                      # quiet time after a settings command
    RESUME = (1.0, 2.0, 4.0, 8.0)       # after the keyboard took the light (Fn)
    STABLE_S = 10.0                     # uninterrupted run that resets RESUME
    OFFLINE = (2.0, 3.0, 5.0)
    FAULT = (1.0, 6.0, 12.0, 30.0)
    PACE_FRAMES = 400                   # about 30 s, then one line in the log
    # Waiting for the person to change something. Checked rarely.
    WAIT_S = 5.0
    DEPTH_MISSES = 40                   # in a row, about 3 s: then the effect goes on without depth
    DEPTH_BAD = 3                       # damaged replies in a row, then the depth screen opens the link anew
    STALE_S = 0.5                       # an older sample is not shown as the present depth
    WATCH_S = 1.0                       # depth is read this long after the window last asked for it
    FRESH_S = 0.3                       # older presses are not drawn, e.g. after a pause

    def __init__(self, driver, gate, prefs=None, clock=time.monotonic, screen=None, caps=lambda: False):
        self.driver, self.gate, self.clock = driver, gate, clock
        self.exact = time.perf_counter if clock is MONOTONIC else clock
        self.screen = Screen(screen)        # opens the real one only if it is told how
        self.caps = caps                    # the same for the state of Caps Lock
        self.prefs = prefs or Prefs()
        self.session = None
        self.state, self.detail = 'off', ''
        self.frames = self.interruptions = 0
        self.brightness = None
        self._shown = 0, None, ()           # number, frame (before Fn + Down) and effects the keyboard confirmed last
        self._news = threading.Condition()  # taken last, never while waiting for the keyboard
        self.on_change = None
        self.idle = self._keyboard_idle
        self._glow = Glow()
        self._art = (None, None)
        self._mix = Mix()
        self._steps, self._periods = {}, {}         # place of every effect in its own turn
        self._names = ()                            # the effects of this frame, without the bases that only give their colours
        self._depths, self._asked = None, 0.0
        self._depth_faults = self._missed = 0
        self._watch_until = -math.inf       # the depth screen is open
        self._depth_paused = False          # only an explicit disconnect suspends discovery
        self._reader, self._read_at = None, -math.inf   # its own session while no effect runs
        self._reader_link = None            # the connection it has identified
        self._read_error = None
        self._read_bad = 0
        self._depth_at, self._stale = -math.inf, False      # time of the last sample
        self._reason = None                 # why the keyboard refused the light, as last logged
        self._touched = -math.inf           # last press seen by depth, Fn included, or change in the window
        self._presses = deque(maxlen=4 * Reactive.LIMIT)    # time, pressed or released, key
        self._aside = False                     # switched off only by “Disconnect”
        self.keys = KeyWatch(self._pressed, on_release=self._released)
        self._keys_ok = True
        self._keys_lock = threading.Lock()  # taken last, never while waiting for the keyboard
        self._wanted = set()                # who listens to keys: 'effect', 'screen', 'lonely', 'macros'
        self.watcher = None                 # boog75_lonely gets every press and release while it listens
        self._ender = None                  # beside the open depth screen: reads at a press, stops listening after the screen was closed
        self._hit = threading.Event()       # a key was pressed while the depth screen is open
        self._owed = 0                      # 2 and 1: of the next two readings the second is left out, for the one at a press
        self._screen_keys = False
        self._acts = Acts()
        self._interrupted = self._faults = self._offline = 0
        self._not_before = 0.0
        self._started = None
        self._pace = (0, 0.0, 0.0)          # frames, seconds in USB exchange, slowest
        self._wake = threading.Event()
        self._quit = False
        self._thread = None
        driver._before_command = self.before_command

    # -- public API (any thread)
    def start_thread(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name='boog75-light', daemon=True)
            self._thread.start()

    def set(self, scenes=None, **changes):
        """`scenes` chooses up to four effects, `scene` exactly one."""
        if scenes is not None:
            changes['scene'], *changes['extra'] = check_mix(scenes)
        elif 'scene' in changes:
            changes['extra'] = []
        was_on = self.prefs.data['enabled']
        try:
            self.prefs.update(**changes)
        except OSError:
            if changes.get('enabled') is False:
                self._aside = False
                self._pause('off')
                self._wake.set()
                self._notify()
            raise
        if 'enabled' in changes: self._aside = False
        if set(changes) - {'lang'}:
            self._touched = self.clock()    # somebody sits at the window and wants to see it (owner, 25.12.2026)
        if changes.get('enabled') is True or 'scene' in changes:
            self._depth_faults = 0
        if changes.get('enabled') is True:
            # An explicit start is also the way out of a halted state.
            if self.state != 'running':
                self._interrupted = self._faults = self._offline = 0
                self._not_before = 0.0
                self._set('starting')
            self.start_thread()
        elif was_on and changes.get('enabled') is False:
            self._pause('off')
        self._wake.set()
        self._notify()

    def step_aside(self):
        """“Disconnect”: no light until “Connect / Read”, and then again as it was. Before 2.15.0 it stayed off for good (the owner, 26.12.2026)."""
        with self.gate:
            self._depth_paused = True
            self._watch_until = self._read_at = -math.inf
            self._reader = self._reader_link = self._read_error = self._depths = None
            self._read_bad = 0
            self._hit.clear()
            self._listen(False, 'screen')
        on = self.prefs.data['enabled'] or self._aside
        try:
            self.set(enabled=False)
        except OSError:
            log.warning('Effects stopped, but the preference could not be saved')
        self._aside = on
        self._listen(False)

    def come_back(self):
        self._depth_paused = False
        if self._aside: self.set(enabled=True)

    def shutdown(self):
        """Give the light back and end the thread. The preference is kept."""
        self._quit = True
        if self._aside:
            try:
                self.prefs.update(enabled=True)
            except OSError:
                log.warning('Could not restore the saved effects preference on exit')
        self._wake.set()
        self._pause('off')
        self._listen(False, 'screen')
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(3)
        self.screen.close()

    def status(self):
        d = self.prefs.data
        scenes, art = chosen(d), self._own_art()
        order = in_order(scenes)
        given = {k: g for k in order if (g := from_base(k, order, art))}
        every = *scenes, *lenders(order, art)               # with the bases that only give their colours: the window sets them up too
        factory = default_paint()
        return dict(enabled=d['enabled'], off_unsaved=self.prefs.off_unsaved and not self._aside, scene=d['scene'], scenes=scenes, order=list(order), level=d['level'], lang=d['lang'],
                    speed=d['speed'], turn=round(SPECTRUM[d['speed']] * FRAME_S, 1),
                    rainbow=any(shows_colours(k, art) and k not in given for k in every),
                    paint=[dict(scene=k, fixed=k in FIXED, **d['paint'][k]) for k in every if k in PAINT], pace=d['pace'],
                    usual_paint={k: factory[k] for k in every if k in factory},
                    tune={k: d['tune'][k] for k in every if k in TUNE}, usual={k: v for k, v in default_tune().items() if k in every}, paced=any(k in stock.MS for k in every),
                    reactive=any(k in REACTIVE for k in scenes), keys=self._keys_ok, mask=d['mask'],
                    gains={k: d['gains'].get(k, 100) for k in (*scenes, 'paint')},
                    depth=self._depth_faults < self.DEPTH_MISSES, screen=self.screen.state, areas=d['areas'], orbits=d['orbits'], based=d['based'], donors=d['donors'], caps=d['caps'], given=given,
                    sleep=d['sleep'], asleep=self.state == 'running' and self._glow.dark(),
                    state=self.state, detail=self.detail, frames=self.frames,
                    interruptions=self.interruptions, brightness=self.brightness)

    def shown(self, after=0, wait=.3):
        """(number, frame, effects) that is on the keyboard now, or None while it shows its own light.

        Waits a little for a frame newer than number `after`, so the window draws it when the
        keyboard does. Only memory is read: no USB traffic and no waiting for `gate`.
        """
        with self._news:
            if self.session is not None:
                self._news.wait_for(lambda: self._shown[0] != after, wait)
            now = self._shown
        return now if self.session is not None and now[1] is not None else None

    def watch_depth(self):
        """Depth of 81 keys for the window: 0..40, about 0.1 mm each, 0 at rest.

        One request per frame at most, like the depth effects, and only while the window
        keeps asking. A running effect reads it between its frames. Without one this
        method asks itself. Raises LightError or OSError if the keyboard cannot tell.
        """
        if self._depth_paused:
            raise LightError('offline')
        now = self.clock()
        if now >= self._watch_until:
            self._depth_faults = 0
            self._acts = Acts()
            self._owed = 0
        self._watch_until = now + self.WATCH_S
        self._screen_keys = self._listen(True, 'screen')
        if self.session is None and now - self._read_at >= FRAME_S:
            self._read_depth()
        if self._depth_paused:
            raise LightError('offline')
        if self.session is None and self._read_error:
            raise self._read_error
        if self._depth_faults >= self.DEPTH_MISSES:
            raise LightError('depth')
        stale = self._depths is not None and self.clock() - self._depth_at > self.STALE_S
        if stale != self._stale:
            self._stale = stale
            log.info('depth screen: %s', f'no new sample for {self.STALE_S} s' if stale else 'samples again')
        if stale:
            raise LightError('stale')
        return [v if v <= 40 else 0 for v in self._depths or [0] * KEYS]

    def watch_acts(self):
        """Next to watch_depth: keys that are on now, the last press, and whether presses arrive at all."""
        return dict(self._acts.view, keys=self._screen_keys)

    def _look_now(self):
        """Depth a few ms after a press and not up to 75 ms later, when a short tap is over (owner, 26.12.2026: "too fast").
        One of the next readings is left out for it, so there are as many requests as before, never more than one ahead."""
        self._hit.clear()
        if self.session is None:
            if self._reader is not None and self._read_error is None:       # a doubtful link is opened by watch_depth() only
                self._read_depth(at_press=True)
            return
        if not self.gate.acquire(timeout=.02):
            return
        try:
            with self.driver.transaction():
                if self.session is not None and not (self._owed or self._quit or self._depth_paused) and self._depth_faults < self.DEPTH_MISSES:
                    self._owed = 2
                    self._ask_depth()
        finally:
            self.gate.release()

    def _paid(self):
        """Is this reading the one to leave out? With the gate held."""
        owed, self._owed = self._owed, max(0, self._owed - 1)
        return owed == 1

    def _sampled(self, depths, start):
        """A good reading of all keys, asked for at `start` of the exact clock."""
        self._depths, self._depth_faults, self._depth_at = depths, 0, self.clock()
        if self._depth_at < self._watch_until:
            self._acts.sample(depths, start, self.exact(), getattr(self.driver, 'keymap_seen', None))

    def _read_depth(self, at_press=False):
        # Reading or writing settings can take long. The last sample is shown meanwhile.
        if not self.gate.acquire(timeout=.05):
            return
        try:
            with self.driver.transaction():
                # A poll or a press may have been waiting for the gate during Disconnect.
                if self._depth_paused or self.session is not None or self._quit or at_press and self._owed:
                    return
                if at_press:
                    self._owed = 2
                else:
                    self._read_at = self.clock()
                    if self._paid():
                        return
                try:
                    if not self.driver.is_open():
                        self._reader = None
                        self.driver.connect()
                    if self._reader is None or self._reader_link != self.driver._connection_token():
                        reader = LightSession(self.driver, clock=self.clock)
                        reader.drain()
                        reader.identify()
                        self._reader, self._reader_link = reader, self.driver._connection_token()
                    start = self.exact()
                    try:
                        got = self._reader.depth()
                        self._read_bad = 0
                    except LightError as e:
                        # The request changes nothing, so one damaged reply is only a missed sample.
                        self._read_bad += 1
                        if self._read_bad >= self.DEPTH_BAD:
                            raise
                        log.info('depth screen: %s, sample skipped', e)
                        return
                except Exception as e:
                    if str(e) != str(self._read_error) and not isinstance(e, KeyboardAway):     # the driver has logged that one
                        log.warning('depth screen: %s', e)
                    self._read_bad = 0
                    self._reader = self._depths = None
                    self._read_error = e
                    self._read_at = self.clock() + self.WATCH_S     # do not hammer a silent keyboard
                    if getattr(e, 'kind', 'link') != 'firmware':
                        # As in _link_lost: nothing is sent again over a doubtful link.
                        try:
                            self.driver.disconnect()
                        except Exception:
                            pass
                    return
                self._read_error = None
                if got:
                    self._sampled(got, start)
                else:
                    self._depth_faults += 1
        finally:
            self.gate.release()

    # -- driver hook, called with driver.transaction() held
    def before_command(self, is_write):
        s = self.session
        released = True
        if s is not None:
            try:
                released = s.close()
            except Exception as e:
                released = False
                log.warning('release before a settings command failed: %s', e)
                self._drain_quietly(s)
            self.session = None
            self._set('settings')
        self._not_before = max(self._not_before, self.clock() + self.SETTLE_S)
        if is_write:
            self._touched = self.clock()    # a change of settings wakes the light as well
        if is_write and not released:
            raise IOError('Effects did not confirm release. Settings were not written; try again.')

    # -- internals
    def _set(self, state, detail=''):
        if (state, detail) != (self.state, self.detail):
            log.info('state %s %s', state, detail)
            self.state, self.detail = state, detail
            self._notify()

    def _notify(self):
        cb = self.on_change
        if cb:
            try:
                cb()
            except Exception:
                log.debug('listener failed', exc_info=True)

    def _drain_quietly(self, session):
        try:
            session.drain()
        except Exception:
            pass

    def _pause(self, state):
        with self.gate, self.driver.transaction():
            s, self.session = self.session, None
            if s is not None:
                try:
                    if not s.close():
                        log.warning('release not confirmed; the firmware lease will expire')
                except Exception as e:
                    log.warning('release failed: %s', e)
                    self._drain_quietly(s)
            self._set(state)

    def let_go(self):
        """Before a firmware update: the light goes back. It returns by itself when the keyboard may be used again."""
        self._pause('prepared' if self.prefs.data['enabled'] else 'off')

    def away(self, why):
        """From boog75_update: why the keyboard must not be touched now, or None."""
        if why in ('update', 'prepared'):
            if self.prefs.data['enabled']:
                self._set(why)
        elif self.state in ('update', 'prepared'):
            self._again('offline' if why else 'starting')

    def updated(self):
        """The keyboard is back with another firmware: what was wrong before does not count."""
        if self.prefs.data['enabled'] and self.session is None:
            self._again('starting')

    def _again(self, state):
        self._interrupted = self._faults = self._offline = 0
        self._not_before = 0.0
        self._set(state)
        self._wake.set()

    def _pressed(self, key):
        """From the listener thread. Kept in memory until the next frame."""
        self._note(True, key)

    def _released(self, key):
        self._note(False, key)

    def _note(self, pressed, key):
        event = self.clock(), pressed, key
        self._presses.append(event)
        self._acts.events.append((self.exact(), pressed, key))
        if pressed and event[0] < self._watch_until:
            self._hit.set()
        if self.watcher is not None:
            if key >= OTHER:
                key = next(iter(sources(key, getattr(self.driver, 'keymap_seen', None))), None)
            if key is not None:
                self.watcher(pressed, key)

    def _listen(self, on, who='effect'):
        """Listen to keys only while an effect or the depth screen needs them. True unless Windows refuses."""
        with self._keys_lock:
            if who == 'screen' and on and self._depth_paused:
                self._watch_until = -math.inf
                raise LightError('offline')
            if who == 'effect' and self._depth_paused:
                on = False
            on = on and not (self._quit and who != 'effect')
            if who == 'effect' and not (on and who in self._wanted):
                self._presses.clear()               # the screen may have listened before, that was not for the effect
            (self._wanted.add if on else self._wanted.discard)(who)
            ok = self.keys.start() if on else True
            if not self._wanted:
                self.keys.stop()
            if on and who == 'screen' and self._ender is None:
                self._ender = threading.Thread(target=self._end_watch, name='boog75-watch', daemon=True)
                self._ender.start()
        if who == 'effect' and ok != self._keys_ok:
            self._keys_ok = ok
            self._notify()
        return ok

    def _end_watch(self):
        """Beside the open depth screen. At a press it reads the depth at once. The window just stops asking, and then nobody
        listens to keys for it any longer."""
        while True:
            if self._hit.wait(.25):
                self._look_now()
            with self._keys_lock:
                if self._quit or self.clock() >= self._watch_until:
                    self._ender = None
                    self._wanted.discard('screen')
                    if not self._wanted:
                        self.keys.stop()
                    return

    def _keyboard_idle(self):
        """How long this keyboard was not used. The mouse does not count: with it
        the light of a keyboard nobody touches would never go out."""
        quiet = self.keys.quiet()
        return idle_seconds() if quiet is None else quiet

    def _own_art(self):
        d = self.prefs.data
        look, art = self._art
        now = tuple(d[k] for k in ('speed', 'paint', 'pace', 'tune', 'mask', 'gains', 'orbits', 'based', 'donors', 'areas'))
        if look != now:
            look = now
            art = LayerArt(*look[:-1])
            art.ambient = partial(self.screen.colours, plan=Plan(d['areas']) if d['areas']['on'] else None)
            self._art = look, art
        return art

    def _picture(self, scene, n):
        """(frame, period) for this step, dimmed for sleep.

        `scene` is one effect and `n` its step, or a tuple as from in_order() and a step for each.
        """
        d = self.prefs.data
        names, steps = ((scene,), {scene: n}) if isinstance(scene, str) else (scene, n)
        art = self._own_art()                           # once: the window may change the settings meanwhile
        steps = {**dict.fromkeys(lenders(names, art), 0), **steps}
        # Idle first: a press that arrives in between still counts as the one that woke the light.
        sleepy = bool(d['sleep'] and min(self.idle(), self.clock() - self._touched) >= sleep_seconds(d['sleep']))
        events, fresh = [], []
        while self._presses:
            at, down, key = self._presses.popleft()
            keys = sources(key, getattr(self.driver, 'keymap_seen', None))
            if not keys:
                continue
            events.append((at, down, keys))
            if self.clock() - at < self.FRESH_S:
                fresh.append(events[-1])
        # A lost release would leave a key green, so Trigger gets the old ones too.
        pressed = [keys for _, down, keys in (events if 'trigger' in names else fresh) if down]
        down = set()
        if any(d['tune'].get(k, {}).get('hold') for k in names):
            down = {k for key in self.keys.held() for k in sources(key, getattr(self.driver, 'keymap_seen', None))}
        frame, woke = self._mix.draw(names, art, steps, d['level'], self._depths, events, fresh, down)
        if any(k in DEPTH for k in names):
            if woke:
                self._touched = self.clock()
            sleepy = sleepy and not pressed
        else:
            woke = [k for keys in pressed for k in keys]
        before = self.screen.resting = self._glow.dark()
        # These are dark at rest and start at the key by themselves.
        glow = self._glow.step(sleepy and not woke, woke, instant=not art.mask and all(k in LOCAL and not lit(k, art) for k in names))
        if before != self._glow.dark():
            log.info('light %s', 'awake' if before else 'asleep')
            self._notify()
        return dim(self._with_caps(frame, d), glow), self._period(names[0])

    def _with_caps(self, frame, d):
        """While Caps Lock is on, the key that switches it shows it. It sleeps with the rest of the light."""
        if not (d['caps']['on'] and self.caps()):
            return frame
        out, colour = bytearray(frame), bytes(int(v * d['level'] / 100 + .5) for v in led(_triple(d['caps']['colour'])))
        for k in sources(CAPS_KEY, getattr(self.driver, 'keymap_seen', None)):
            out[3*k:3*k+3] = colour
        return bytes(out)

    def _period(self, scene):
        return turn(scene, self._own_art())

    @staticmethod
    def _same_colour(n, old, new):
        """Step at the same place in the turn after the speed changed."""
        return n if old == new else n * new // old

    def _place(self, names):
        """Step of every effect. A new one starts from its beginning, the others go on."""
        old = {} if self.session is None else self._steps
        self._names = tuple(names)
        now = {k: self._period(k) for k in (*names, *lenders(names, self._own_art()))}
        self._steps = {k: self._same_colour(old[k], self._periods[k], p) if k in old else 0 for k, p in now.items()}
        self._periods = now
        return self._steps

    def _advance(self):
        self._steps = {k: (n + 1) % self._periods[k] for k, n in self._steps.items()}

    def _run(self):
        try:
            self._loop()
        finally:
            self._listen(False)

    def _loop(self):
        due = self.clock()
        while not self._quit:
            d = self.prefs.data
            names = in_order(chosen(d))
            now = self.clock()
            on = d['enabled'] and self.state != 'halted'
            self._listen(on and (any(k in (*REACTIVE, *DEPTH) for k in names) or d['sleep'] > 0))
            if not on:
                self._wake.wait()
                self._wake.clear()
                continue
            if self.session is None and now < self._not_before:
                self._wake.wait(self._not_before - now)
                self._wake.clear()
                continue
            steps = self._place(names)
            self._feel(names)
            if self._tick(self._picture(names, steps)[0]):
                self._advance()
            # Fixed cadence without bursts after a pause.
            due = max(due + FRAME_S, self.clock() + FRAME_S / 2)
            time.sleep(max(0.0, min(FRAME_S, due - self.clock())))

    def _feel(self, scene):
        """Ask for key depth before the frame is drawn, only for effects and the screen that need it.
        Once per frame, however many effects are on."""
        names = (scene,) if isinstance(scene, str) else scene
        self._asked = 0.0
        if self.session is None:
            self._forget_depth()
            return
        if not any(k in DEPTH for k in names) and self.clock() >= self._watch_until or self._depth_faults >= self.DEPTH_MISSES:
            self._depths = None
            return
        if not self.gate.acquire(timeout=.05):
            return
        try:
            with self.driver.transaction():
                if self.session is None or self._quit or not self.prefs.data['enabled']:
                    self._forget_depth()
                    return
                if not self._paid():
                    self._ask_depth()
        finally:
            self.gate.release()

    def _ask_depth(self):
        """With the gate and the session."""
        start = self.exact()
        try:
            now = self.session.depth()
            self._asked = self.exact() - start
            if now:
                self._sampled(now, start)
                return
            self._missed += 1               # keep the last sample, the next frame asks again
            self._depth_faults += 1
        except Exception as e:
            self._link_lost(e)
            if self.state == 'offline':
                return
            self._depths = None
            self._depth_faults += self.DEPTH_MISSES // 2
        if self._depth_faults >= self.DEPTH_MISSES:
            self._depths = None
            log.warning('key depth is unavailable, effects use key presses only')

    def _forget_depth(self):
        # Without a session the open depth screen reads for itself. Its sample is not ours to
        # erase: the screen would show a held key as released until its next request.
        if self.clock() >= self._watch_until:
            self._depths = None

    def _tick(self, frame):
        """One frame or one start attempt. True when the frame was shown."""
        # A long settings operation holds the gate. Skip frames, never queue.
        if not self.gate.acquire(timeout=.05):
            return False
        try:
            with self.driver.transaction():
                if self._quit or not self.prefs.data['enabled']:
                    return False
                if self.session is None and self.clock() < self._not_before:
                    return False
                try:
                    if self.session is None:
                        self._begin(frame)
                    else:
                        if self.frames % VERIFY_EVERY == 0:
                            self.session.check_settings()
                        start = self.clock()
                        self.session.show(frame)
                        self._measure(self.clock() - start + self._asked)
                    self.frames += 1
                    self.brightness = self.session.brightness
                    with self._news:
                        self._shown = self.frames, bytes(frame), self._names
                        self._news.notify_all()
                    if self.clock() - self._started >= self.STABLE_S:
                        self._interrupted = self._faults = 0
                    self._reason = None
                    self._set('running')
                    return True
                except Refused as e:
                    self._yielded(e)
                except LightError as e:
                    self._failed(e)
                except Exception as e:
                    self._link_lost(e)
                return False
        finally:
            self.gate.release()

    def _measure(self, took):
        """Log once per session how much of the 75 ms the USB exchange takes."""
        n, total, slowest = self._pace
        n, total, slowest = self._pace = n + 1, total + took, max(slowest, took)
        if n == self.PACE_FRAMES:
            log.info('pace: %d frames, exchange %.1f ms on average, %.1f ms at most, depth missed %d',
                     n, total / n * 1000, slowest * 1000, self._missed)

    def _begin(self, frame):
        if self.driver.rgb_write_fault:
            raise LightError('locked')
        if not self.driver.is_open():
            self.driver.connect()
        self._offline = 0
        s = LightSession(self.driver, clock=self.clock)
        s.begin(frame)
        self.session = s
        self._pace, self._missed = (0, 0.0, 0.0), 0
        self._started = self.clock()

    def _drop(self):
        s, self.session = self.session, None
        return s

    def _later(self, table, step):
        self._not_before = self.clock() + table[min(step, len(table) - 1)]

    def _yielded(self, e):
        # The stock light is already back. Return once, then wait longer each
        # time it happens again soon, instead of flickering.
        if str(e) != self._reason:
            self._reason = str(e)
            log.info('light %s', e)
        s = self._drop()
        if s is not None:
            self.interruptions += 1
            if s.active:
                try:
                    s.close()
                except Exception as x:
                    return self._link_lost(x)
        self._later(self.RESUME, self._interrupted)
        self._interrupted += 1
        self._set('yielded')

    def _failed(self, e):
        s = self._drop()
        if e.kind in ('link', 'timeout'):
            return self._link_lost(e)
        if s is not None and s.active:
            try:
                s.close()
            except Exception as x:
                log.warning('release failed: %s', x)
        if e.kind in ('firmware', 'locked'):
            self._set('halted', e.kind)
        else:
            self._not_before = self.clock() + self.WAIT_S
            self._set('waiting', e.kind)

    def _link_lost(self, e):
        # Outcome of the last report is unknown. It is never sent again: the
        # handle is closed and a new session identifies the keyboard afresh.
        self._drop()
        if isinstance(e, KeyboardAway):     # nothing was opened or sent, and the driver has logged it once
            self._later(self.OFFLINE, self._offline)
            self._offline += 1
            self._set('offline' if e.why == 'missing' else e.why)
            return
        log.warning('link: %s', e)
        try:
            present = self.driver.present()
        except Exception:
            present = False
        try:
            self.driver.disconnect()
        except Exception:
            pass
        if not present:
            self._later(self.OFFLINE, self._offline)
            self._offline += 1
            self._set('offline')
            return
        self._later(self.FAULT, self._faults)
        self._faults += 1
        if self._faults >= 6:
            self._set('halted', 'link')
        else:
            self._set('reconnecting')
