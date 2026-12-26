"""What a key of the BOOG75 can be set to. Only data, no imports from the program.

Every code was pressed and released in the model of firmware R137 with parameter 0 (firmware/R104/codes137.py):
it sends exactly what is written here, lets go of it, writes no Flash and leaves nothing on.
Not offered, on purpose: codes that change the settings in Flash (94, 95, 9B, C7, CD-CF, FA) or talk to the second chip
(F2, FA), Fn (F5) and references (98, DA). The firmware has no codes for power, sleep and Japanese keys.
The layers of Fn have a list of their own at the end, not longer than that of the maker.
"""
FN = 77                             # physical index of Fn. It stays Fn, docs/SAFETY.md
OFF = 0x00                          # the key does nothing

# code -> set 1 scan code, 0xE0xx for extended keys: what Windows sees and what a macro sends.
SCAN = {0x1B: 0x01, 0xBD: 0x0C, 0xBB: 0x0D, 0x08: 0x0E, 0x09: 0x0F, 0xDB: 0x1A, 0xDD: 0x1B, 0x0D: 0x1C, 0xA2: 0x1D,
        0xBA: 0x27, 0xDE: 0x28, 0xC0: 0x29, 0xA0: 0x2A, 0xDC: 0x2B, 0xBC: 0x33, 0xBE: 0x34, 0xBF: 0x35, 0xA1: 0x36,
        0x6A: 0x37, 0xA4: 0x38, 0x20: 0x39, 0x14: 0x3A, 0x90: 0x45, 0x91: 0x46, 0x67: 0x47, 0x68: 0x48, 0x69: 0x49, 0x6D: 0x4A,
        0x64: 0x4B, 0x65: 0x4C, 0x66: 0x4D, 0x6B: 0x4E, 0x61: 0x4F, 0x62: 0x50, 0x63: 0x51, 0x60: 0x52, 0x6E: 0x53,
        0x7A: 0x57, 0x7B: 0x58, 0x87: 0x76, 0x6C: 0xE01C, 0xA3: 0xE01D, 0x6F: 0xE035, 0x2A: 0xE037, 0xA5: 0xE038, 0x24: 0xE047,
        0x26: 0xE048, 0x21: 0xE049, 0x25: 0xE04B, 0x27: 0xE04D, 0x23: 0xE04F, 0x28: 0xE050, 0x22: 0xE051, 0x2D: 0xE052, 0x2E: 0xE053,
        0x5B: 0xE05B, 0x5C: 0xE05C, 0x5D: 0xE05D,
        **{ord(c): 0x02 + i for i, c in enumerate('1234567890')}, **{ord(c): 0x10 + i for i, c in enumerate('QWERTYUIOP')},
        **{ord(c): 0x1E + i for i, c in enumerate('ASDFGHJKL')}, **{ord(c): 0x2C + i for i, c in enumerate('ZXCVBNM')},
        **{0x70 + i: 0x3B + i for i in range(10)}, **{0x7C + i: 0x64 + i for i in range(11)}}
CODE = {scan: code for code, scan in SCAN.items()}

# id, codes in the order of the window. The titles are in the page.
GROUPS = (
    ('basic', (*b'ABCDEFGHIJKLMNOPQRSTUVWXYZ', *b'1234567890', 0xBD, 0xBB, 0xDB, 0xDD, 0xDC, 0xBA, 0xDE, 0xC0, 0xBC, 0xBE, 0xBF)),
    ('extended', (0x1B, 0x09, 0x14, 0x08, 0x0D, 0x20, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C, 0x5D, 0x26, 0x28, 0x25, 0x27,
                  0x2A, 0x91, 0x13, 0x2D, 0x2E, 0x24, 0x23, 0x21, 0x22)),
    ('function', tuple(range(0x70, 0x88))),
    ('numpad', (0x90, *range(0x60, 0x6A), 0x6E, 0x6F, 0x6A, 0x6D, 0x6B, 0x6C)),
    ('media', (0xB1, 0xB3, 0xB2, 0xB0, 0xAD, 0xAE, 0xAF)),
    ('apps', (0xB5, 0xB4, 0xB9, 0xB8, 0xAA, 0xAC, 0xA6, 0xA7, 0xA8, 0xAB)),
    ('mouse', (0x01, 0x02, 0x04, 0x05, 0x06, 0x07, 0x0A, 0x0B, 0x0C)),
    ('off', (OFF,)),
)
TARGETS = frozenset(c for _, codes in GROUPS for c in codes)
# What DKS and Mod Tap can send: everything but the mouse, for which the firmware has no way from there (BCC4 knows keys, media and
# programs only). Checked on the model of R138, firmware/R104/codes138.py.
ADVANCED = TARGETS - {OFF} - frozenset(dict(GROUPS)['mouse'])
# These leave DKS and Mod Tap with report number 0 instead of 5, and Windows ignores them (R138, found 26.12.2026 on the model after the owner
# saw nothing happen; codes138.py, part number). From Remap they are right. So DKS and Mod Tap get the sign of a macro that presses them: Macros.stand_in.
LOST = frozenset(dict(GROUPS)['media'] + dict(GROUPS)['apps'])
LOUDER = frozenset((0xAE, 0xAF))    # volume: goes on while the key is held

# (English, Russian) and, if the full name does not fit on a keycap, a short one.
_NAMES = {
    0x00: ('Off', 'Ничего', '—'), 0x08: ('Backspace', 'Backspace', 'Back'), 0x13: ('Pause', 'Pause'), 0x14: ('Caps Lock', 'Caps Lock', 'Caps'), 0x20: ('Space', 'Пробел'),
    0x21: ('Page Up', 'Page Up', 'PgUp'), 0x22: ('Page Down', 'Page Down', 'PgDn'), 0x25: ('Left arrow', 'Стрелка влево', '←'), 0x26: ('Up arrow', 'Стрелка вверх', '↑'),
    0x27: ('Right arrow', 'Стрелка вправо', '→'), 0x28: ('Down arrow', 'Стрелка вниз', '↓'), 0x2A: ('Print Screen', 'Print Screen', 'PrtSc'),
    0x5B: ('Left Win', 'Левая Win', 'Win'), 0x5C: ('Right Win', 'Правая Win', 'R Win'), 0x5D: ('Menu', 'Меню'),
    0xA0: ('Left Shift', 'Левый Shift', 'L Shft'), 0xA1: ('Right Shift', 'Правый Shift', 'R Shft'), 0xA2: ('Left Ctrl', 'Левый Ctrl', 'L Ctrl'), 0xA3: ('Right Ctrl', 'Правый Ctrl', 'R Ctrl'),
    0xA4: ('Left Alt', 'Левый Alt', 'L Alt'), 0xA5: ('Right Alt', 'Правый Alt', 'R Alt'), 0x90: ('Num Lock', 'Num Lock', 'NumLk'), 0x91: ('Scroll Lock', 'Scroll Lock', 'ScrLk'),
    **{0x60 + i: (f'Num {i}', f'Num {i}') for i in range(10)}, 0x6E: ('Num .', 'Num .'), 0x6F: ('Num /', 'Num /'), 0x6A: ('Num *', 'Num *'), 0x6D: ('Num −', 'Num −'),
    0x6B: ('Num +', 'Num +'), 0x6C: ('Num Enter', 'Num Enter', 'N Ent'),
    0xB1: ('Previous track', 'Предыдущий трек', '⏮'), 0xB3: ('Play / Pause', 'Пуск / пауза', '⏯'), 0xB2: ('Stop playing', 'Стоп', '⏹'), 0xB0: ('Next track', 'Следующий трек', '⏭'),
    0xAD: ('Mute', 'Без звука', 'Mute'), 0xAE: ('Volume −', 'Громкость −', 'Vol −'), 0xAF: ('Volume +', 'Громкость +', 'Vol +'),
    0xB5: ('Media player', 'Плеер', 'Player'), 0xB4: ('Mail', 'Почта'), 0xB9: ('Calculator', 'Калькулятор', 'Calc'), 0xB8: ('This PC', 'Этот компьютер', 'PC'),
    0xAA: ('Browser: search', 'Браузер: поиск', 'WSrch'), 0xAC: ('Browser: home', 'Браузер: домой', 'WHm'), 0xA6: ('Browser: back', 'Браузер: назад', 'WBack'),
    0xA7: ('Browser: forward', 'Браузер: вперёд', 'WFwd'), 0xA8: ('Browser: refresh', 'Браузер: обновить', 'WRld'), 0xAB: ('Browser: favourites', 'Браузер: избранное', 'WFav'),
    0x01: ('Left button', 'Левая кнопка', 'LMB'), 0x02: ('Right button', 'Правая кнопка', 'RMB'), 0x04: ('Middle button', 'Средняя кнопка', 'MMB'),
    0x05: ('Mouse: back', 'Мышь: назад', 'MB 4'), 0x06: ('Mouse: forward', 'Мышь: вперёд', 'MB 5'), 0x07: ('Wheel up', 'Колесо вверх', 'Whl ↑'),
    0x0A: ('Wheel down', 'Колесо вниз', 'Whl ↓'), 0x0B: ('Wheel left', 'Колесо влево', 'Whl ←'), 0x0C: ('Wheel right', 'Колесо вправо', 'Whl →'),
}
_PLAIN = {0x1B: 'Esc', 0x09: 'Tab', 0x0D: 'Enter', 0x23: 'End', 0x24: 'Home', 0x2D: 'Ins', 0x2E: 'Del', 0xBD: '-', 0xBB: '=', 0xDB: '[', 0xDD: ']', 0xDC: '\\', 0xBA: ';',
          0xDE: "'", 0xC0: '`', 0xBC: ',', 0xBE: '.', 0xBF: '/', **{c: chr(c) for c in b'ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890'}, **{0x70 + i: f'F{i + 1}' for i in range(24)}}
NAMES = {**{c: (n, n, n) for c, n in _PLAIN.items()}, **{c: (n[0], n[1], n[-1] if len(n) > 2 else n[0]) for c, n in _NAMES.items()}}


def options(allowed=TARGETS, groups=GROUPS):
    """For the window: every assignment with its group and names."""
    return [dict(code=c, group=g, label=NAMES[c][0], ru=NAMES[c][1], cap=NAMES[c][2]) for g, codes in groups for c in codes if c in allowed]


# ---- the layers of Fn: 1 is Fn, 2 is Fn + Shift, 3 is Fn + Shift + Alt. Model of R138, firmware/R104/fnlayers138.py.
EMPTY = 0xE6                        # nothing, as the maker writes it in the layers 2 and 3
# The codes of the maker for the 81 keys, from V30 and the same in R138: ED00, F62C, F6CE. The keyboard cannot tell what is in its layers now.
LAYERS = {
    1: bytes.fromhex('1bf37172adb1b3b0b2acb8b9aa7c23c031323334353637383930bdbb082d0951574552545955494f509594c721144153444647484a4b4cbade0d22f65a584356424e4dbcbebff6cca2faa4f2a5f5cecdcf'),
    2: bytes(dict.fromkeys((59, 70), 0xF6).get(i, dict.fromkeys((74, 76), 0xF7).get(i, EMPTY)) for i in range(81)),
    3: bytes(dict.fromkeys((74, 76), 0xF7).get(i, EMPTY) for i in range(81))}
# Crossed out by the maker: Esc is the reset, F2 and F3 are taken by the firmware. And the keys that hold the layer.
_HELD = frozenset((2, 3, 59, 70, FN))
LAYER_HELD = {1: _HELD | {0}, 2: _HELD | {74, 76}, 3: _HELD | {74, 76}}
# The list of the maker for the layers (the owner's screenshots, 26.12.2026). Left out of it, because nothing happens or not what the name says:
# Call Mute (Windows does not know what it sends), RT (the firmware does nothing), effect, colour and speed of the stock light (with ours it is white).
LAYER_GROUPS = (*GROUPS[:-1], ('keyboard', (0xC7, 0xCC, 0xCD, 0xFA)), GROUPS[-1])
LAYER_TARGETS = TARGETS - {0x5D, 0xB4, 0xB5, 0xA8, 0xAB, 0x07, 0x0A, 0x0B, 0x0C} | {0xC7, 0xCC, 0xCD, 0xFA}
NAMES.update({
    0xC7: ('Light on / off', 'Подсветка вкл. / выкл.', 'RGB'), 0xCC: ('Light brighter', 'Подсветка ярче', 'RGB +'), 0xCD: ('Light dimmer', 'Подсветка тусклее', 'RGB −'),
    0xFA: ('Win lock', 'Блокировка Win', 'WinLk'),
    # Only as assignments of the maker, to be put back.
    EMPTY: ('Nothing', 'Ничего', '—'), 0x94: ('Stock light: effect', 'Штатная подсветка: эффект', 'RGB fx'), 0x95: ('Stock light: colour', 'Штатная подсветка: цвет', 'Color'),
    0xCE: ('Stock light: slower', 'Штатная подсветка: медленнее', 'Spd −'), 0xCF: ('Stock light: faster', 'Штатная подсветка: быстрее', 'Spd +'),
    0xF2: ('F row as media keys', 'Ряд F как мультимедиа', 'F row'), 0xF3: ('Call Mute', 'Call Mute', 'Call'),
    0xF5: ('Fn', 'Fn', 'Fn'), 0xF6: ('Layer Fn + Shift', 'Слой Fn + Shift', 'Shift'), 0xF7: ('Layer Fn + Shift + Alt', 'Слой Fn + Shift + Alt', 'Alt')})


def layer_ok(layer, key, code):
    """May Aether write this? What the maker has on that very key may always go back."""
    return (type(layer) is type(key) is type(code) is int and layer in LAYERS and 0 <= key < 81 and key not in LAYER_HELD[layer]
            and (code in LAYER_TARGETS or code == LAYERS[layer][key]))
