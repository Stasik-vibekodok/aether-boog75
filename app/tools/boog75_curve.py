"""Measure sensor values of moving keys: how they follow the depth, and the range of many keys. Needs N126, as boog75_noise.py.

Opens the keyboard over USB, so only the owner starts it: CURVE.bat next to the firmware file. Nothing is written to the keyboard.

One run of N126 is 100 exact frames of one key. The stock depth (whole steps of 0.1 mm) is asked right before and right after
it, so a slow movement gives pairs "step, exact value" at both ends of every run. The length of a run gives the time of one turn
of the keyboard's main loop. Only numbers of the sensors are saved.
"""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / 'tools'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import boog75_noise as T

CURVE_KEYS = (32, 40, 75)           # W, P, Space
RANGE_KEYS = (*range(16, 26), *range(31, 41), *range(46, 55), *range(60, 67), 75)     # digits, letters, Space
CURVE_S, RANGE_S = 40, 180          # the second one ends by itself when all keys were pressed
TURNS = 120                         # patch_n126.TURNS: a run ends after so many turns
EDGE = 5                            # frames averaged at each end of a run
NOISE = 22                          # usual range at rest, measured on 22.12.2026
PRESSED = 2000                      # a key that moved this far was pressed


def run(noise, key, ended=None):
    """One run. Returns the decoded result and its length in seconds. ended() is called at its end, before the slow reading of the result."""
    start = noise.clock()
    noise.ask(1, key)
    while noise.read(0)[0]:
        if noise.clock() - start > 5:
            raise IOError('the measurement does not end')
        noise.sleep(.002)
    took = noise.clock() - start
    if ended:
        ended()
    got = T.decode(b''.join(noise.read(b) for b in range(T.BLOCKS))[:T.SIZE])
    if got['key'] != key:
        raise IOError('another program measures too')
    return got, took


def step_of(depth, key):
    """0..40, or None if the keyboard could not tell."""
    return None if depth is None else depth[key] if depth[key] <= 40 else 0


def follow(noise, depth, key, seconds):
    """Pairs (step, exact value, seconds since the start) while the owner moves the key slowly, and all traces."""
    begin, pairs, traces, times = noise.clock(), [], [], []
    while noise.clock() - begin < seconds:
        before = step_of(depth(), key)
        at = noise.clock() - begin
        got, took = run(noise, key)
        after = step_of(depth(), key)
        t = got['trace']
        if len(t) < 2 * EDGE:
            continue
        times.append(took)
        traces.append(t)
        for step, part, when in ((before, t[:EDGE], at), (after, t[-EDGE:], at + took)):
            if step is not None:
                pairs.append((step, round(statistics.fmean(part), 1), round(when, 3)))
    return dict(key=key, pairs=pairs, traces=traces, times=[round(t, 4) for t in times])


def ranges(noise, seconds, names, say):
    """Highest and lowest value of all keys over many runs. Ends a second after the last of RANGE_KEYS was pressed."""
    end, low, high, left = noise.clock() + seconds, [65535] * T.KEYS, [0] * T.KEYS, list(RANGE_KEYS)
    while noise.clock() < end:
        got, _ = run(noise, 0)
        if got['frames']:
            low = [min(a, b) for a, b in zip(low, got['low'])]
            high = [max(a, b) for a, b in zip(high, got['high'])]
            now = [k for k in left if high[k] - low[k] < PRESSED]
            if now != left:
                left = now
                if not left:
                    end = min(end, noise.clock() + 1)
                elif len(left) <= 5 or len(left) % 10 == 0:
                    say(f'Осталось {len(left)}: ' + ' '.join(names.get(k, str(k)) for k in left))
    return dict(low=low, high=high)


def curve(pairs):
    """Median exact value of every step that was seen."""
    by = {}
    for step, value, _ in pairs:
        by.setdefault(step, []).append(value)
    return {s: statistics.median(v) for s, v in sorted(by.items())}


def slope(c, lo, hi):
    """Units per 0.1 mm between two steps, a straight line through the medians. None with too few of them."""
    pts = [(s, v) for s, v in c.items() if lo <= s <= hi]
    if len(pts) < 3:
        return None
    ms, mv = statistics.fmean(s for s, _ in pts), statistics.fmean(v for _, v in pts)
    return -sum((s - ms) * (v - mv) for s, v in pts) / sum((s - ms) ** 2 for s, _ in pts)


def report(data, names):
    lines, good = [], True
    times = [t for k in data['keys'] for t in k['times']]
    if not times:
        return ['Точных данных нет. Верни R126.']
    lines.append(f'Один оборот опроса: около {statistics.median(times) / (TURNS + 1) * 1000:.2f} мс.')
    for k in data['keys']:
        c = curve(k['pairs'])
        seen = sum(1 for s in range(1, 41) if s in c)
        good = good and seen >= 30
        parts = []
        for name, lo, hi in (('вверху', 1, 8), ('в середине', 16, 24), ('внизу', 32, 39)):
            v = slope(c, lo, hi)
            parts.append(f'{name} {v:.0f} (шум {NOISE / v * .1:.3f} мм)' if v and v > 0 else f'{name} нет данных')
        lines.append(f"{names.get(k['key'], k['key'])}: видно ступеней {seen} из 40. Единиц на 0,1 мм: " + ', '.join(parts) + '.')
    r = data['ranges']
    moved = [h - l for l, h in zip(r['low'], r['high']) if h - l >= PRESSED]
    if moved:
        lines.append(f'Ход до дна снят у {len(moved)} клавиш: от {min(moved)} до {max(moved)} единиц.')
    if not good or len(moved) < 20:
        lines.append('Данных маловато. Если не трудно, запусти ещё раз и двигай клавиши медленнее.')
    return lines


def forget_typed():
    """Letters typed during the measurement must not answer the next question."""
    try:
        import msvcrt
        while msvcrt.kbhit():
            msvcrt.getwch()
    except ImportError:
        pass


def session(noise, depth, names, say=print, wait=input, keys=CURVE_KEYS, seconds=CURVE_S, range_seconds=RANGE_S, forget=forget_typed):
    out = []
    say('Буквы, которые появятся в этом окне, не мешают. Другие клавиши во время замера не нажимай.')
    for key in keys:
        name = names.get(key, str(key))
        forget()
        wait(f'\nКлавиша {name}. Нажми Enter, отпусти его и сразу начинай: очень медленно, секунд за десять, нажми {name} до дна '
             f'и так же медленно отпусти. Повторяй, пока не скажу стоп, это {seconds} секунд. ')
        noise.sleep(.5)
        out.append(follow(noise, depth, key, seconds))
        say(f'Стоп, отпусти {name}.')
        if not out[-1]['traces']:
            return dict(keys=out, ranges=dict(low=[0] * T.KEYS, high=[0] * T.KEYS))
        noise.sleep(1.5)
    forget()
    wait(f'\nПоследнее. Нажми Enter, потом по одной нажимай до дна все буквы, цифры и пробел, каждую держи полсекунды. '
         f'Не спеши: закончу сам, когда увижу все, и подскажу, какие остались. ')
    noise.sleep(.5)
    r = ranges(noise, range_seconds, names, say)
    say('Стоп, готово.')
    forget()
    return dict(keys=out, ranges=r)


def main(talk=session, tell=report, kind='curve'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if sys.argv[1:2] != ['--measure'] or len(sys.argv) != 3:
        sys.exit(f'Запускай через {kind.upper()}.bat рядом с прошивкой N126.')
    from boog75_light import LightSession
    import single_instance
    single_instance.MUTEX_NAME = 'Local\\AetherHE.BOOG75.Instance'     # as in boog75_web.py
    inst = single_instance.SingleInstance()
    if not inst.acquire():
        sys.exit('Сначала закрой Aether HE: значок в трее, «Выход».')
    import boards
    from aula_device import AulaDevice
    from drivers import get_driver
    profile = boards.load_registry().by_ids(0x36B5, 0x2F8F)
    driver = get_driver(profile, AulaDevice(profile))
    driver.connect()
    try:
        s = LightSession(driver)
        s.drain()
        s.identify()                            # other keyboards and stock firmware get no unknown command
        noise = T.Noise(driver, clock=time.perf_counter)
        try:
            noise.read(0)
        except T.NoReply:
            sys.exit('На клавиатуре не диагностическая прошивка N126, замера нет.')
        names = T.key_names()
        data = talk(noise, s.depth, names)
    finally:
        driver.disconnect()
    path = Path(sys.argv[2]) / time.strftime(kind + '-%Y%m%d-%H%M%S.json')
    path.write_text(json.dumps(data), encoding='utf-8')
    print('\n' + '\n'.join(tell(data, names)))
    print('Файл с замером:', path)


if __name__ == '__main__':
    main()
