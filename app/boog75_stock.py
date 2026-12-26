"""The seven stock pictures of the BOOG75 firmware V30, drawn by the PC.

R124 and later firmware shows plain white instead of them, to make room for the own first
point of a key. The tables below were recorded from the stock code itself in the emulator;
firmware/R104/stock129.py compares every frame with that code again.

One tick is one picture of the stock firmware. It lasted 12..84 ms, the PC sends a frame
every 75 ms, so some pictures are left out or repeated and the motion keeps its speed.
"""
FRAME_MS = 75
KEYS = 81

NAMES = ('cycle', 'solid', 'wave', 'breath', 'snake', 'spin')      # the seventh, magnet, follows key depth
COLOURED = ('solid', 'breath', 'magnet')        # one colour, always the person's choice
PACES = (1, 2, 3, 4)                            # the four stock speeds, 4 is the fastest
PACE = 2
TICKS = dict(cycle=510, solid=1, wave=54, breath=126, snake=470, spin=18)      # one turn
MS = dict(cycle=(70, 45, 30, 20), wave=(84, 54, 36, 24), breath=(84, 54, 36, 24),
          snake=(42, 27, 18, 12), spin=(70, 45, 30, 20))


def _wheel():
    ramp = (6, 18, 41, 73, 114, 164, 223)
    levels = (*ramp, *([255] * 20), *reversed(ramp), *([0] * 20))
    for tick in range(54):
        yield tuple(levels[(tick + 2 + phase) % 54] for phase in (-18, 18, 0))


_WAVE = tuple(_wheel())
_SPIN = tuple(_WAVE[(6 + 3 * i) % 54] for i in range(18))
# Place of every key in the turn of colours.
_WAVE_AT = (0, 53, 52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 42, 40, 39, 0, 53, 52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 42, 40, 39,
            0, 53, 52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 42, 41, 39, 0, 53, 52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 41, 39,
            0, 52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 41, 40, 0, 53, 52, 48, 44, 43, 41, 40, 39)
_SPIN_AT = (0, 0, 0, 17, 17, 17, 16, 16, 16, 15, 14, 14, 14, 14, 14, 1, 1, 1, 0, 0, 0, 17, 16, 15, 15, 14, 14, 13, 13, 13,
            2, 2, 2, 1, 1, 1, 0, 15, 14, 14, 13, 13, 12, 12, 12, 3, 3, 3, 4, 4, 4, 5, 9, 10, 10, 10, 11, 11, 11,
            4, 4, 5, 5, 5, 9, 9, 9, 9, 9, 10, 10, 10, 5, 5, 5, 9, 9, 9, 9, 9, 9)
_RISE = tuple(sum(1 + (n + 1) // 9 for n in range(1, end + 1)) for end in range(62))
_BREATH = (0, 0, *_RISE, 254, *_RISE[:0:-1])
# The snake goes round the edge and then inwards, 5 ticks for a key; a key shines for 69.
_PATH = (*range(15), 29, 44, 58, *range(80, 71, -1), 59, 45, 30, *range(15, 29), 43, 57, *range(71, 59, -1), 46, *range(31, 43), *range(56, 46, -1))
_STEP, _LONG = 5, 69


def _snake_colour(t):
    """Colour of a key t ticks after the head has reached it."""
    a, b = divmod(t + 1, 10); b *= 25
    return ((b, 0, 0), (250, b, 0), (250 - b, 250, 0), (0, 250, b), (0, 250 - b, 250), (b, 0, 250), (250 - b, 0, 250 - b))[a]


_SNAKE = tuple(_snake_colour(t) for t in range(_LONG))
# Keys lit by each key: the neighbours in the rows above and below too.
_AREA_TEXT = """
0 1 15 16|0 1 2 15 16 17|1 2 3 16 17 18|2 3 4 17 18 19|3 4 5 18 19 20|4 5 6 19 20 21|5 6 7 20 21 22|6 7 8 21 22 23|7 8 9 22 23 24
|8 9 10 23 24 25|9 10 11 24 25 26|10 11 12 25 26 27|11 12 26 27|13 14 28 29|13 14 28 29|0 1 15 16 30 31|0 1 2 15 16 17 30 31 32
|1 2 3 16 17 18 31 32 33|2 3 4 17 18 19 32 33 34|3 4 5 18 19 20 33 34 35|4 5 6 19 20 21 34 35 36|5 6 7 20 21 22 35 36 37
|6 7 8 21 22 23 36 37 38|7 8 9 22 23 24 37 38 39|8 9 10 23 24 25 38 39 40|9 10 11 24 25 26 39 40 41|10 11 12 25 26 27 40 41 42
|11 12 26 27 41 42 43|13 14 28 29 43 44|13 14 28 29 44|15 16 30 31 45 46|15 16 17 30 31 32 45 46 47|16 17 18 31 32 33 46 47 48
|17 18 19 32 33 34 47 48 49|18 19 20 33 34 35 48 49 50|19 20 21 34 35 36 49 50 51|20 21 22 35 36 37 50 51 52|21 22 23 36 37 38 51 52 53
|22 23 24 37 38 39 52 53 54|23 24 25 38 39 40 53 54 55|24 25 26 39 40 41 54 55 56|25 26 27 40 41 42 55 56|26 27 41 42 43 56 57
|27 28 42 43 57|28 29 44 58|30 31 45 46 59|30 31 32 45 46 47 59 60|31 32 33 46 47 48 60 61|32 33 34 47 48 49 60 61 62
|33 34 35 48 49 50 61 62 63|34 35 36 49 50 51 62 63 64|35 36 37 50 51 52 63 64 65|36 37 38 51 52 53 64 65 66|37 38 39 52 53 54 65 66 67
|38 39 40 53 54 55 66 67 68|39 40 41 54 55 56 67 68 69|40 41 42 55 56 68 69|42 43 57 70 71|44 58 71|45 46 59 72 73|46 47 48 60 61 73 74
|47 48 49 60 61 62 74|48 49 50 61 62 63|49 50 51 62 63 64 75|50 51 52 63 64 65 75|51 52 53 64 65 66 75|52 53 54 65 66 67|53 54 55 66 67 68 76
|54 55 56 67 68 69 76 77|55 56 68 69 76 77|57 70 71 78 79|57 58 70 71 78 79 80|59 72 73|59 60 72 73 74|60 61 73 74|63 64 65 75|67 68 69 76 77
|68 69 76 77|70 71 78 79|70 71 78 79 80|71 79 80"""
AREA = tuple(tuple(map(int, a.split())) for a in _AREA_TEXT.split('|'))


def period(name, pace):
    """Frames of 75 ms for one turn, the whole number nearest to the stock time."""
    return 1 if name == 'solid' else max(2, round(TICKS[name] * MS[name][pace - 1] / FRAME_MS))


def tick(name, n, pace):
    """Stock picture that belongs to the frame n."""
    p = period(name, pace)
    return n % p * TICKS[name] // p


def picture(name, t, colour=(255, 255, 255)):
    """81 LED colours of the stock picture t at full brightness. `colour` only for COLOURED."""
    if name == 'cycle':
        a, x = divmod(t % 510, 85); x *= 3; y = 255 - x
        return [((255, x, 0), (y, 255, 0), (0, 255, x), (0, y, 255), (x, 0, 255), (255, 0, y))[a]] * KEYS
    if name == 'solid':
        return [tuple(colour)] * KEYS
    if name == 'wave':
        return [_WAVE[(t + at) % 54] for at in _WAVE_AT]
    if name == 'spin':
        return [_SPIN[(t + at) % 18] for at in _SPIN_AT]
    if name == 'breath':
        return [tuple(c * _BREATH[t % 126] / 255 for c in colour)] * KEYS
    if name == 'snake':
        out = [(0, 0, 0)] * KEYS
        for i, key in enumerate(_PATH):
            age = t % 470 - i * _STEP
            if 0 <= age < _LONG:
                out[key] = _SNAKE[age]
        return out
    raise ValueError('stock effect')


def painted(name, t, colours):
    """The same motion in the person's own LED colours: the turn goes from the first one to the
    second and back, the snake is one colour that fades towards its tail."""
    if name in COLOURED:
        return picture(name, t, colours[0])
    if name == 'snake':
        ages = dict(zip(_PATH, (t % 470 - i * _STEP for i in range(KEYS))))
        return [tuple(c * (1 - ages[k] / _LONG if 0 <= ages[k] < _LONG else 0) for c in colours[0]) for k in range(KEYS)]
    whole, places = dict(cycle=(510, (0,) * KEYS), wave=(54, _WAVE_AT), spin=(18, _SPIN_AT))[name]
    parts = [abs(2 * ((t + at) % whole) / whole - 1) for at in places]      # 1 is the first colour
    return [tuple(a * x + b * (1 - x) for a, b in zip(*colours)) for x in parts]


def glow(depth):
    """Share of the colour at this depth, 0..40 steps of 0.1 mm, as the stock code multiplies."""
    return depth * 6 / 256
