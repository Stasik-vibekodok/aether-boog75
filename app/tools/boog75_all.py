"""One quick pass over all keys: curve and travel of every key, and how far a pressed key pulls its neighbours. Needs N126.

Opens the keyboard over USB, so only the owner starts it: ALL.bat next to the firmware file. Nothing is written to the keyboard.

The deepest key of the moment is the traced one, so nobody has to say which key comes next: every run gives pairs "step, exact
value" of the key that moves, and the lowest and highest value of all other keys at the same time.
"""
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boog75_curve as C
import boog75_noise as T

SKIP = (11, 13, 73, 74, 76, 77)     # F11, Print, Win, both Alt, Fn: they would open windows or change the layer
WANTED = tuple(k for k in range(T.KEYS) if k not in SKIP)
REST_RUNS, LIMIT_S = 10, 600
PLACES = 4                          # different inner steps that make a key done, besides the bottom
NAMES = {43: '\\ (над Enter)', 57: 'Enter (большой)'}     # the first one also types Enter on this keyboard, both had one name
STILL = 200                         # a key that moved less in the whole run was not touched


def follow(noise, depth, names, say, seconds=LIMIT_S):
    """All runs until every wanted key was seen moving and at the bottom. Values are saved for all 81 keys."""
    runs, steps, bottom, end, left = [], {k: set() for k in WANTED}, set(), noise.clock() + seconds, list(WANTED)
    begin, key = noise.clock(), 0
    while noise.clock() < end:
        before = depth()
        deep = [C.step_of(before, k) or 0 for k in range(T.KEYS)]
        if max(deep):
            key = deep.index(max(deep))
        at = noise.clock() - begin
        got, took = C.run(noise, key)
        after = depth()
        if len(got['trace']) < 2 * C.EDGE:
            if not runs:
                break                       # no exact values at all
            continue
        runs.append(dict(key=key, at=round(at, 3), took=round(took, 4), before=before, after=after, low=got['low'], high=got['high'], trace=got['trace']))
        if len(runs) == REST_RUNS:
            say('Начинай.')
        for d in (before, after):
            s = C.step_of(d, key)
            if key in steps and s:
                steps[key].add(s) if s < 40 else bottom.add(key)
        now = [k for k in left if k not in bottom or len(steps[k]) < PLACES]
        if now != left:
            left = now
            if not left:
                end = min(end, noise.clock() + 1)
            elif len(left) <= 8 or len(left) % 10 == 0:
                say(f'Осталось {len(left)}: ' + ', '.join(names.get(k, str(k)) for k in left))
    return dict(runs=runs, left=left)


def middle(run, k): return (run['low'][k] + run['high'][k]) / 2


def pulls(data):
    """(pull in units, pressed key, resting key) for every pair, from runs with one key at the bottom. The strongest first."""
    runs = data['runs']
    if len(runs) < REST_RUNS:
        return []
    top = [statistics.median(middle(r, k) for r in runs) for k in range(T.KEYS)]     # each key is at rest most of the time
    found = {}
    for r in runs:
        if C.step_of(r['before'], r['key']) != 40 or C.step_of(r['after'], r['key']) != 40:
            continue
        for k in range(T.KEYS):
            if k != r['key'] and r['high'][k] - r['low'][k] < STILL and top[k] - r['low'][k] < STILL * 2:
                found.setdefault((r['key'], k), []).append(top[k] - middle(r, k))
    return sorted(((round(statistics.median(v), 1), a, b) for (a, b), v in found.items()), reverse=True)


def report(data, names):
    if not data['runs']:
        return ['Точных данных нет. Верни R126.']
    name = lambda k: NAMES.get(k) or names.get(k, str(k))
    lines = [f"Снято клавиш: {len(WANTED) - len(data['left'])} из {len(WANTED)}."]
    if data['left']:
        lines.append('Не хватило данных: ' + ', '.join(map(name, data['left'])) + '. Файл всё равно пригодится.')
    lines += [f'Сильнее всего сдвигает: {name(a)} клавишу {name(b)}, на {p:.0f} единиц.' for p, a, b in pulls(data)[:3]]
    return lines


def session(noise, depth, names, say=print, wait=input, forget=C.forget_typed):
    names = {**names, **NAMES}
    say('Буквы, которые появятся в этом окне, не мешают.')
    forget()
    wait('\nНажми Enter и убери руки с клавиатуры. Когда появится «Начинай», нажимай клавиши по одной, ряд за рядом: '
         'плавно вниз около секунды, полсекунды подержи на дне, плавно отпусти. '
         'Пропусти F11, Print, Win, оба Alt и Fn. Закончу сам, когда увижу все, и подскажу, какие остались. ')
    noise.sleep(1)
    data = follow(noise, depth, names, say)
    say('Стоп, готово.')
    forget()
    return data


if __name__ == '__main__':
    C.main(session, report, 'all')
