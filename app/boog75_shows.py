"""Lighting effects that came with 2.3.0 (the owner's wish of 25.12.2026: "stars, matrix, light falling from above, find more").

Collected from what other keyboards and programs have: QMK RGB Matrix, Razer Chroma, Corsair iCUE, ASUS Aura, uChroma
and WLED. Only the ideas are theirs: every motion here is written anew for the 81 keys of this board.

Everything is a function of the step n, so a picture never depends on what was shown before, and after period() steps
it starts again without a jump. A drawing function returns 81 pairs (share of light 0..1, LED colour 0..255). The share
is also how much of the effect below the key hides. The effects of key presses are in boog75_light, next to Reactive.
"""
import math
from functools import lru_cache

KEYS, FRAME_S, PITCH = 81, .075, 38
ROWS = (range(0, 15), range(15, 30), range(30, 45), range(45, 59), range(59, 72), range(72, 81))
ROW = [r for r, keys in enumerate(ROWS) for _ in keys]
WIDE, HIGH = 16.4, 6                    # the board in keys

# These light every key, so each of them can be the base. The first ones take their colours from a palette.
LOOKED = ('plasma', 'rings', 'beacon', 'wheels', 'kaleido', 'wipe', 'gradient')
BASES = (*LOOKED, 'fire', 'aurora', 'lava', 'water', 'heart', 'ambient')
MOVING = ('stars', 'rain', 'matrix', 'snow', 'embers', 'meteors', 'fireworks', 'fireflies', 'dna', 'life')
PRESSED = ('cross', 'splash', 'heatmap', 'lightning')
NAMES = (*BASES, *MOVING, *PRESSED)
SINCE_2_4 = ('ambient',)                # 2.3.0 does not know these
SINCE_2_5 = ('lift',)                   # and 2.4.0 not these parameters of theirs
# Always in the person's own colours: there is no other look to go back to. Some can also be random.
FIXED = ('fire', 'aurora', 'lava', 'water', 'heart', *MOVING, 'lightning')
# Similar effects of 2.2.0. An older program reads these from the file, None is left out.
STAND_IN = dict(plasma='noise', rings='flow', beacon='flow', wheels='spiral', kaleido='noise', wipe='pulse', gradient='flow', fire='noise',
                aurora='noise', lava='noise', water='noise', heart='breath', cross='ripple', splash='ripple', heatmap='flash', lightning='flash', ambient='noise')

PAINT = dict(plasma=('#ff00a0', '#0057ff'), rings=('#ff00a0', '#0057ff'), beacon=('#ff00a0', '#0057ff'), wheels=('#ff00ff', '#00ffff'),
             kaleido=('#ff00ff', '#00ffff'), wipe=('#ff0000', '#0000ff'), gradient=('#ff00a0', '#0057ff'),
             fire=('#ff1e00', '#ffd000'), aurora=('#00ff60', '#9000ff'), lava=('#ff2800', '#2a00ff'), water=('#0018ff', '#00ffe0'), heart=('#ff0020',),
             stars=('#ffffff',), rain=('#0080ff',), matrix=('#00ff20', '#ffffff'), snow=('#ffffff',), embers=('#ff2000', '#ffc000'),
             meteors=('#80c8ff',), fireworks=('#ffb000',), fireflies=('#c8ff00',), dna=('#00a0ff', '#ff0080'), life=('#40ff40',),
             cross=('#36cfc9',), splash=('#36cfc9',), heatmap=('#0027ff', '#ff0000'), lightning=('#a8c8ff',))

_SHARE, _FADE, _HALF = range(5, 101), range(50, 301), range(50, 201)
_LOOK, _TURN = (0, range(6)), range(10, 301)
TUNE = dict(
    plasma=dict(look=_LOOK, turn=(80, range(20, 301)), span=(100, _HALF)),
    rings=dict(look=_LOOK, turn=(40, _TURN), span=(100, range(25, 201)), shape=(0, range(4)), inwards=(False, None)),
    beacon=dict(look=_LOOK, turn=(60, _TURN), span=(100, range(25, 201)), clockwise=(True, None)),
    wheels=dict(look=_LOOK, turn=(50, _TURN), arms=(1, range(1, 4)), clockwise=(True, None)),
    kaleido=dict(look=_LOOK, turn=(100, range(20, 301)), span=(100, _HALF)),
    wipe=dict(look=_LOOK, turn=(15, range(5, 101)), way=(1, range(4))),
    gradient=dict(look=_LOOK, vertical=(False, None)),
    fire=dict(speed=(50, _SHARE), height=(55, _SHARE)),
    aurora=dict(speed=(30, _SHARE)), lava=dict(speed=(30, _SHARE), size=(50, _SHARE)), water=dict(speed=(40, _SHARE)),
    heart=dict(turn=(12, range(6, 41)), low=(10, range(0, 91))),
    stars=dict(amount=(35, _SHARE), speed=(40, _SHARE), random=(False, None)),
    rain=dict(amount=(45, _SHARE), speed=(50, _SHARE), random=(False, None)),
    matrix=dict(amount=(60, _SHARE), speed=(35, _SHARE), length=(5, range(2, 11))),
    snow=dict(amount=(40, _SHARE), speed=(30, _SHARE)),
    embers=dict(amount=(50, _SHARE), speed=(45, _SHARE)),
    meteors=dict(amount=(50, _SHARE), speed=(50, _SHARE), random=(False, None)),
    fireworks=dict(amount=(50, _SHARE), speed=(50, _SHARE), random=(True, None)),
    fireflies=dict(number=(4, range(1, 9)), speed=(35, _SHARE), random=(False, None)),
    dna=dict(turn=(40, _TURN), span=(100, _HALF)),
    life=dict(speed=(40, _SHARE)),
    cross=dict(hold=(False, None), spread=(100, _HALF), fade=(100, _FADE), base=(0, range(0, 101)), inverted=(False, None)),
    splash=dict(hold=(False, None), spread=(100, _HALF), fade=(100, _FADE), base=(0, range(0, 101))),
    heatmap=dict(cool=(30, range(5, 121)), base=(0, range(0, 101))),
    lightning=dict(hold=(False, None), fade=(100, _FADE), random=(False, None), base=(0, range(0, 101))),
    ambient=dict(lift=(50, range(0, 201)), vivid=(40, range(0, 101)), smooth=(30, range(0, 101))))

_X, _Y = [], []                         # middle of every key, in keys and rows; from place()
_RAINBOW = []


def place(centres, rainbow):
    """Middles of the keys in layout units and the LED colours of the rainbow, both known by boog75_light."""
    _X[:] = [centres[i][0] / PITCH for i in range(KEYS)]
    _Y[:] = [float(r) for r in ROW]
    _RAINBOW[:] = rainbow


# ---- chance that is the same every time ------------------------------------
def dice(*of):
    """0..1 out of whole numbers. The same numbers always give the same."""
    h = 2166136261
    for v in of:
        h = ((h ^ (v & 0xffffffff)) * 16777619) & 0xffffffff
        h ^= h >> 15
    h = (h * 2246822519) & 0xffffffff
    h ^= h >> 13
    return ((h * 3266489917 & 0xffffffff) ^ h >> 16) / 4294967296


def _colour(*of):
    return _RAINBOW[int(dice(*of) * len(_RAINBOW))]


def soft(x):
    return x * x * (3 - 2 * x)


def _clip(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def _mix(a, b, x):
    return [v + (w - v) * x for v, w in zip(a, b)]


def pick(colours, at):
    """Colour at this share of the turn. The last one flows into the first."""
    at = at % 1 * len(colours)
    k = int(at) % len(colours)
    return _mix(colours[k], colours[(k + 1) % len(colours)], at % 1)


_corner = lru_cache(1 << 16)(dice)


def smooth(x, y, seed, turn):
    """Soft hills 0..1. Along y they repeat after `turn` whole steps, so a moving picture can close."""
    i, j = math.floor(x), math.floor(y)
    a, b = soft(x - i), soft(y - j)
    j, k = j % turn, (j + 1) % turn
    return ((1 - a) * (1 - b) * _corner(i, j, seed) + a * (1 - b) * _corner(i + 1, j, seed)
            + (1 - a) * b * _corner(i, k, seed) + a * b * _corner(i + 1, k, seed))


# ---- how long a turn is -----------------------------------------------------
def _frames(slow, fast, speed):
    """Frames of one movement: `slow` at speed 0 down to `fast` at 100, by equal ratios."""
    return max(2, round(slow * (fast / slow) ** (speed / 100)))


_ROUNDS = dict(stars=40, rain=48, matrix=32, snow=20, embers=32, meteors=40, fireworks=24)
_FLAMES, _FOLDS = 256, 24               # hills of the moving pictures until they repeat
_AGES, _SEEDS = 18, 10                  # Game of Life: steps of one world, worlds


def _slot(name, t):
    """Frames from one star, drop or rocket to the next one at the same place."""
    s = t['speed']
    if name == 'stars':
        return _frames(70, 8, s)
    if name == 'meteors':
        return _frames(70, 14, s)
    if name == 'fireworks':
        return _frames(70, 18, s)
    way = HIGH + 2 + (t['length'] if name == 'matrix' else 2)
    return max(4, round(way / _pace(name, t)))


def _pace(name, t):
    """Rows per frame."""
    slow, fast = dict(rain=(4, 30), matrix=(3, 26), snow=(1, 8), embers=(2, 16))[name]
    return slow * (fast / slow) ** (t['speed'] / 100) * FRAME_S


def period(name, t):
    """Steps until the picture repeats."""
    if name == 'gradient':
        return 1
    if name == 'ambient':
        return 160
    if name == 'wipe':
        return 6 * max(4, round(t['turn'] / 10 / FRAME_S))
    if 'turn' in t:
        return max(6, round(t['turn'] / 10 / FRAME_S))
    if name in _ROUNDS:
        return _slot(name, t) * _ROUNDS[name]
    if name == 'fireflies':
        return _frames(2400, 240, t['speed'])
    if name == 'lava':
        return _frames(1600, 160, t['speed'])
    if name == 'water':
        return _frames(500, 50, t['speed'])
    if name == 'life':
        return _frames(30, 3, t['speed']) * _AGES * _SEEDS
    if name == 'fire':                  # 1 to 14 rows per second
        return _frames(_FLAMES / (.55 * FRAME_S), _FLAMES / (14 * .55 * FRAME_S), t['speed'])
    return _frames(3000, 240, t['speed'])


# ---- bases ------------------------------------------------------------------
def _plasma(n, t, whole):
    a, k = math.tau * n / whole, 1 / (t['span'] / 100)
    for x, y in zip(_X, _Y):
        x, y = (x - WIDE / 2) * k, (y - 2.5) * k
        yield (math.sin(x * .55 + a) + math.sin(y * .9 - a) + math.sin((x + y) * .42 + 2 * a) + math.sin(math.hypot(x, 1.6 * y) * .6 - a)) / 8 + .5 + n / whole


def _rings(n, t, whole):
    size, way = 8.2 * t['span'] / 100, -1 if t['inwards'] else 1
    for x, y in zip(_X, _Y):
        x, y = x - WIDE / 2, (y - 2.5) * 1.1
        if t['shape'] == 2:             # an arrow always flies point first
            yield (way * x + 1.2 * abs(y)) / size - n / whole
        else:
            yield (math.hypot(x, y), abs(x) + abs(y), 0, abs(x))[t['shape']] / size - way * n / whole


def _beacon(n, t, whole):
    a = math.tau * n / whole * (1 if t['clockwise'] else -1)
    size = 16 * t['span'] / 100
    for x, y in zip(_X, _Y):
        yield ((x - WIDE / 2) * math.cos(a) + (y - 2.5) * math.sin(a)) / size


def _wheels(n, t, whole):
    at = n / whole * (1 if t['clockwise'] else -1)
    for x, y in zip(_X, _Y):
        left = x < WIDE / 2
        angle = math.atan2(y - 2.5, x - (WIDE * .25 if left else WIDE * .75)) / math.tau
        yield t['arms'] * ((angle - at) if left else (.5 - angle - at))      # they turn against each other, like two gears


def _kaleido(n, t, whole):
    a, k = math.tau * n / whole, 1 / (t['span'] / 100)
    for x, y in zip(_X, _Y):
        x, y = abs(x - WIDE / 2) * k, abs(y - 2.5) * 1.7 * k                # two mirrors: left and right, top and bottom
        yield (math.sin(x * .8 - a) + math.sin(y * .9 + x * .35 + 2 * a) + math.sin((x - y) * .6 + a)) / 6 + .5 + n / whole


def _wipe(n, t, whole, colours):
    """A new colour comes over the board and stays until the next one."""
    each = whole // 6
    k, part = divmod(n % whole, each)
    many = len(colours)
    was, now = (colours[(j % 6) * many // 6 if many >= 6 else j % many] for j in (k + 5, k))
    for x, y in zip(_X, _Y):
        at = (y / 5 if t['way'] > 1 else x / WIDE)
        at = at if t['way'] % 2 else 1 - at
        yield _mix(was, now, soft(_clip(((part + 1) / each * 1.25 - at) * 5)))


def _gradient(t, colours, own):
    for x, y in zip(_X, _Y):
        at = _clip((y / 5) if t['vertical'] else (x - .7) / (15.72 - .7))
        if own:
            yield _mix(*colours, at)
        else:
            at *= len(colours) - 1
            k = min(int(at), len(colours) - 2)
            yield _mix(colours[k], colours[k + 1], at - k)


def looked(name, t, n, colours, own):
    """81 LED colours of a base that is drawn in a palette or in two own colours."""
    whole = period(name, t)
    if name == 'gradient':
        return list(_gradient(t, colours, own))
    if name == 'wipe':
        return list(_wipe(n, t, whole, colours))
    places = dict(plasma=_plasma, rings=_rings, beacon=_beacon, wheels=_wheels, kaleido=_kaleido)[name](n % whole, t, whole)
    if own:                             # mostly the two colours themselves: halfway bright ones turn pale
        return [_mix(colours[1], colours[0], soft(soft(abs(1 - 2 * (at % 1))))) for at in places]
    return [pick(colours, at) for at in places]


def _fire(n, t, whole, c):
    up, high = _FLAMES * n / whole, .35 + 1.3 * t['height'] / 100
    for x, y in zip(_X, _Y):
        flame = .62 * smooth(x * .55, y * .55 + up, 1, _FLAMES) + .38 * smooth(x * 1.1 + 40, y * .8 + 2 * up, 2, _FLAMES)
        heat = _clip((flame - .5) * 1.7 + .5 - (5 - y) * .17 / high + .25 * high)
        yield _clip(heat * 2.2) ** 1.5, _mix(c[0], c[1], soft(_clip(heat * 1.7 - .62)))


def _aurora(n, t, whole, c):
    at = _FOLDS * n / whole
    for x, y in zip(_X, _Y):
        fold = smooth(x * .5 + y * .12, at, 3, _FOLDS)                          # curtains side by side, a little slanted
        reach = smooth(x * .3 + 30, at, 4, _FOLDS)                              # how far down each of them comes
        light = _clip((fold - .28) * 2.1) * _clip(1.25 - abs(y / 5 - .25 - .5 * reach) * 1.15)
        yield .1 + .9 * soft(light), _mix(c[1], c[0], soft(soft(_clip((y / 5 * .9 + (fold - .5) * .9 - .05) * 1.5))))


def _lava(n, t, whole, c):
    a, size = math.tau * n / whole, .6 + 1.7 * t['size'] / 100
    blobs = [(WIDE * (.1 + .2 * k) + 1.2 * math.sin((k % 2 + 1) * a + 2 * k), 2.5 + 3.1 * math.sin((1 + k % 3) * a + 1.7 * k)) for k in range(5)]
    for x, y in zip(_X, _Y):
        near = sum(size / ((x - bx) ** 2 * .55 + (y - by) ** 2 + .35) for bx, by in blobs)
        v = soft(_clip((near - .55) * 1.25))
        yield .35 + .65 * v, _mix(c[1], c[0], soft(v))


def _water(n, t, whole, c):
    a = math.tau * n / whole
    for x, y in zip(_X, _Y):
        v = (math.sin(x * .62 + y * .35 - a) + math.sin(x * .35 - y * .8 + 2 * a) + math.sin(x * 1.05 + y * .2 - 2 * a + math.sin(a))) / 6 + .5
        crest = soft(_clip(v * 1.35 - .12))
        yield .28 + .72 * crest, _mix(c[0], c[1], soft(_clip(crest * 1.25 - .15)))


def _heart(n, t, whole, c):
    low = t['low'] / 100
    for x, y in zip(_X, _Y):
        at = n - math.hypot(x - WIDE / 2, y - 2.5) * .16                    # it spreads from the middle
        light = 0
        for start, strong in ((0, 1), (max(2.4, whole * .26), .72)):
            since = (at - start) % whole
            light = max(light, strong * (min(1, since / 1.2) if since < 1.2 else max(0, 1 - (since - 1.2) / max(2.5, whole * .24)) ** 1.6))
        yield low + (1 - low) * light, c[0]


# ---- running by themselves --------------------------------------------------
def _stars(n, t, whole, c):
    each, rounds = _slot('stars', t), _ROUNDS['stars']
    for k in range(KEYS):
        turn, part = divmod(n + int(dice(k, 1) * whole), each)
        turn %= rounds
        if dice(k, turn, 2) * 100 < t['amount']:
            yield math.sin(math.pi * (part + .5) / each) ** 2 * (.45 + .55 * dice(k, turn, 3) if dice(k, turn, 5) < .6 else 1), _colour(k, turn, 4) if t['random'] else c[0]
        else:
            yield 0, c[0]


def _falling(name, n, t, whole, columns, up=False):
    """Heads of what falls now: column, row, a number of its own."""
    each, pace, rounds = _slot(name, t), _pace(name, t), _ROUNDS[name]
    for col in range(columns):
        turn, part = divmod(n + int(dice(col, 11) * whole), each)
        turn %= rounds
        if dice(col, turn, 12) * 100 < t['amount']:
            row = part * pace - 1
            yield col, 5 - row if up else row, turn


def _rain(n, t, whole, c):
    out = [[0, c[0]] for _ in range(KEYS)]
    for col, row, turn in _falling('rain', n, t, whole, 32):                # two drops may share a column
        x = col % 16 + .5 + .35 * (col // 16)
        for i in range(KEYS):
            if abs(_X[i] - x) <= .62:
                behind = row - _Y[i]
                g = _clip(1 - behind / 2.4) if behind >= 0 else _clip(1 + behind * 1.6)
                if g > out[i][0]:
                    out[i] = [g, _colour(col, turn, 13) if t['random'] else c[0]]
    return out


def _matrix(n, t, whole, c):
    out, long = [[0, c[0]] for _ in range(KEYS)], t['length']
    for col, row, turn in _falling('matrix', n, t, whole, 16):
        for i in range(KEYS):
            if abs(_X[i] - col - .5) <= .55:
                behind = row - _Y[i]
                if -.5 <= behind < .7:
                    out[i] = [1, c[1]]
                elif .7 <= behind < long and out[i][0] < 1:
                    g = (1 - behind / long) * (.55 + .45 * dice(i, n // 3, 14))      # the signs of the tail flicker
                    if g > out[i][0]:
                        out[i] = [g, c[0]]
    return out


def _snow(n, t, whole, c):
    out = [[0, c[0]] for _ in range(KEYS)]
    for col, row, turn in _falling('snow', n, t, whole, 20):
        x = (col + .5) * WIDE / 20 + .55 * math.sin(row * 1.1 + 6 * dice(col, turn, 15))
        full = 1 if dice(col, turn, 16) < .5 else .55
        for i in range(KEYS):
            g = full * _clip(1.25 - 1.15 * math.hypot(_X[i] - x, _Y[i] - row))
            if g > out[i][0]:
                out[i] = [g, c[0]]
    return out


def _embers(n, t, whole, c):
    out = [[0, c[0]] for _ in range(KEYS)]
    for col, row, turn in _falling('embers', n, t, whole, 24, up=True):
        x = (col + .5) * WIDE / 24 + .7 * math.sin(row * .9 + 6 * dice(col, turn, 17))
        left = _clip((row + 1.2 + 2 * dice(col, turn, 18)) / 5.5)            # burns out on the way up
        for i in range(KEYS):
            g = left * _clip(1.3 - 1.1 * math.hypot(_X[i] - x, _Y[i] - row))
            if g > out[i][0]:
                out[i] = [g, _mix(c[0], c[1], soft(_clip(left * 1.3 - .3)))]
    return out


def _meteors(n, t, whole, c):
    out, each, rounds = [[0, c[0]] for _ in range(KEYS)], _slot('meteors', t), _ROUNDS['meteors']
    for one in range(6):
        turn, part = divmod(n + one * each // 6 + int(dice(one, 21) * rounds) * each, each)
        turn %= rounds
        if dice(one, turn, 22) * 100 >= t['amount']:
            continue
        at, start = part / each * 26, 5 + 17 * dice(one, turn, 23)          # keys along the way, to the left and down
        dx, dy = -.92, .39
        shown = _colour(one, turn, 24) if t['random'] else c[0]
        for i in range(KEYS):
            x, y = _X[i] - start, _Y[i] + 1.5
            along, side = x * dx + y * dy, abs(x * dy - y * dx)
            behind = at - along
            if side < .75 and -.6 < behind < 6:
                g = _clip(1.35 - side * 1.6) * (_clip(1 - behind / 6) ** 1.5 if behind > 0 else 1 + behind / .6)
                if g > out[i][0]:
                    out[i] = [g, shown]
    return out


def _fireworks(n, t, whole, c):
    out, each, rounds = [[0, c[0]] for _ in range(KEYS)], _slot('fireworks', t), _ROUNDS['fireworks']
    for one in range(5):
        turn, part = divmod(n + one * each // 5 + int(dice(one, 31) * rounds) * each, each)
        turn %= rounds
        if dice(one, turn, 32) * 100 >= t['amount']:
            continue
        x, y, at = 1.5 + 13.5 * dice(one, turn, 33), .6 + 2.4 * dice(one, turn, 34), part / each
        shown = _colour(one, turn, 35) if t['random'] else c[0]
        for i in range(KEYS):
            if at < .28:                                                    # the rocket goes up
                g = _clip(1.2 - 1.6 * abs(_X[i] - x)) * _clip(1.1 - .9 * abs(_Y[i] - (5.5 + (y - 5.5) * at / .28))) * .8
            else:
                since = (at - .28) / .72
                far = math.hypot(_X[i] - x, _Y[i] - y)
                reach = 4.2 * (1 - (1 - since) ** 2)
                spark = .55 + .45 * dice(i, n // 2, one, 36) if since > .25 else 1
                g = max(_clip(1.1 - abs(far - reach)) * (1 - since) ** 1.1, _clip(1 - far / 1.6) * (1 - since * 3)) * spark
            if g > out[i][0]:
                out[i] = [g, shown]
    return out


def _fireflies(n, t, whole, c):
    out, a = [[0, c[0]] for _ in range(KEYS)], math.tau * n / whole
    for one in range(t['number']):
        p, q = 2 + one % 3 + (one > 3), 3 + (one * 2) % 5
        x = WIDE / 2 + 7.6 * math.sin(p * a + 6 * dice(one, 41))
        y = 2.5 + 2.6 * math.sin(q * a + 6 * dice(one, 42))
        light = .55 + .45 * math.sin((9 + 2 * one) * a + 6 * dice(one, 43))
        shown = _RAINBOW[one * 13 % len(_RAINBOW)] if t['random'] else c[0]
        for i in range(KEYS):
            g = light * _clip(1.35 - .8 * math.hypot(_X[i] - x, _Y[i] - y))
            if g > out[i][0]:
                out[i] = [g, shown]
    return out


def _dna(n, t, whole, c):
    a, long = math.tau * n / whole, 9 * t['span'] / 100
    for x, y in zip(_X, _Y):
        turn = math.tau * x / long - a
        best = 0, c[0]
        for k, s in enumerate((1, -1)):
            front = .62 + .38 * s * math.cos(turn)                          # the strand behind is darker
            g = front * _clip(1.35 - 1.05 * abs(y - 2.5 - 2.4 * s * math.sin(turn)))
            if g > best[0]:
                best = g, c[k]
        rung = .22 if int(x) % 2 and abs(y - 2.5) < 2.4 * abs(math.sin(turn)) - .3 else 0
        yield best if best[0] >= rung else (rung, _mix(c[0], c[1], .5))


@lru_cache(1)
def _worlds():
    """Game of Life on 15 x 6 places that close to a ring. Only worlds that stay alive long enough."""
    found, seed = [], 0
    while len(found) < _SEEDS:
        seed += 1
        now = {(x, y) for x in range(15) for y in range(6) if dice(x, y, seed, 51) < .36}
        ages = []
        for _ in range(_AGES):
            ages.append(frozenset(now))
            near = {}
            for x, y in now:
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        if dx or dy:
                            at = (x + dx) % 15, (y + dy) % 6
                            near[at] = near.get(at, 0) + 1
            now = {at for at, count in near.items() if count == 3 or count == 2 and at in now}
        if len(ages[-1]) >= 6 and len(set(ages)) == _AGES:
            found.append(tuple(ages))
    return [age for world in found for age in world]


def _life(n, t, whole, c):
    each = whole // (_AGES * _SEEDS)
    k, part = divmod(n % whole, each)
    ages = _worlds()
    now, after, x = ages[k], ages[(k + 1) % len(ages)], soft((part + 1) / each)
    for i in range(KEYS):
        at = min(14, int(_X[i] * 15 / WIDE)), ROW[i]
        yield (at in now) * (1 - x) + (at in after) * x, c[0]


def _ambient(n, t, whole, c):
    """An example for the window. The colours of the real screen come from boog75_screen."""
    for x, y in zip(_X, _Y):
        yield 1, pick(_RAINBOW, .75 * smooth(x * .2, y * .25 + _FOLDS * n / whole, 71, _FOLDS) + x / WIDE * .5)


_DRAW = dict(ambient=_ambient, fire=_fire, aurora=_aurora, lava=_lava, water=_water, heart=_heart, stars=_stars, rain=_rain, matrix=_matrix, snow=_snow,
             embers=_embers, meteors=_meteors, fireworks=_fireworks, fireflies=_fireflies, dna=_dna, life=_life)


def light(name, t, n, colours):
    """81 pairs (share of light, LED colour) of an effect that is not in LOOKED."""
    whole = period(name, t)
    return list(_DRAW[name](n % whole, t, whole, colours))


# ---- light of a press, see Lightning in boog75_light ------------------------
def bolt(key, number):
    """How bright every key is in a flash from the top edge to `key`. From the two upper rows it strikes down."""
    out, row = [0.0] * KEYS, ROW[key]
    rows = range(row, HIGH) if row < 2 else range(row, -1, -1)
    x = _X[key]
    for step, r in enumerate(rows):
        if step:
            x = min(WIDE - .7, max(.7, x + (1 if dice(key, number, 61) < .5 else -1) * .45 + 2.6 * (dice(key, number, r, 62) - .5)))
        near = min(ROWS[r], key=lambda i: abs(_X[i] - x)) if step else key
        for i in ROWS[r]:
            out[i] = max(out[i], 1.0 if i == near else .22 if abs(_X[i] - x) < 1.4 else 0.0)
    return out
