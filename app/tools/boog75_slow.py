"""Curve of single keys, for those that the quick pass (boog75_all.py) caught too roughly. Needs N126.

Opens the keyboard over USB, so only the owner starts it: SLOW.bat next to the firmware file. Nothing is written to the keyboard.

The owner moves one key slowly down and up, in any order of keys. A key is done, with a sound, when slow pairs "step, exact value"
were seen in all four parts of its way and at the bottom. Then come light presses of about 1 mm: the first 0.5 mm decide where a
point of 0.1 mm is, and a full press leaves only one or two pairs there. Finished keys of earlier files in the same folder are not
asked again.
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boog75_all as M
import boog75_curve as C
import boog75_noise as T

# W, P, Space: enough slow pairs everywhere already, in curve-20261222-112004.json.
GOOD = (32, 40, 75)
WANTED = tuple(k for k in M.WANTED if k not in GOOD)
PARTS = ((1, 11, 3), (11, 21, 3), (21, 31, 3), (31, 40, 2))        # steps from, to, how many different ones
TOP, TOP_PAIRS, TOP_STEPS = 5, 8, 3     # a light press: steps 1..TOP, so many pairs, on so many different steps
SLOW = 30                   # units between the edge of a run and 10 frames further, about 4 mm/s
IDLE_S, LIMIT_S = 30, 1800


def slow_pairs(run):
    """(step, exact value) at the ends of a run where the traced key moved slowly.

    The second depth comes about 20 turns after the last frame (N126 counts 120 turns for 100 frames). Down and up err in opposite ways."""
    t, key, out = run['trace'], run['key'], []
    if len(t) < 40:
        return out
    for depth, edge, inner in ((run['before'], t[:5], t[10:15]), (run['after'], t[-5:], t[-15:-10])):
        s = C.step_of(depth, key)
        if s and abs(statistics.fmean(edge) - statistics.fmean(inner)) < SLOW:
            out.append((s, statistics.fmean(edge)))
    return out


def missing(steps):
    """Parts of the way, 0..3, that need more pairs. 4 is the bottom."""
    return [i for i, (a, b, n) in enumerate(PARTS) if sum(a <= s < b for s in steps) < n] + ([] if 40 in steps else [4])


def need_full(seen):
    m = missing({s for s, _ in seen})
    return None if not m else 'нажми до самого дна' if m == [4] else 'медленнее'


def need_top(seen):
    s = [s for s, _ in seen if s <= TOP]
    return None if len(s) >= TOP_PAIRS and len(set(s)) >= TOP_STEPS else 'медленнее и совсем слегка'


def earlier(folder):
    """Finished keys, and the slow pairs near the top for every key."""
    done, top = set(), {}
    for f in sorted(Path(folder).glob('slow-*.json')):
        try:
            data = json.loads(f.read_text(encoding='utf-8'))
            for r in data['runs']:
                top.setdefault(r['key'], []).extend(p for p in slow_pairs(r) if p[0] <= TOP)
            done |= set(data['done'])
        except (ValueError, KeyError, TypeError, OSError, IndexError):
            pass                            # a damaged file only means that its keys are asked again
    return done, top


def follow(noise, depth, names, say, wanted, beep, need=need_full, seen=None):
    """seen: key -> pairs so far. need(pairs) says what is missing, or None."""
    runs, seen, left = [], {k: list((seen or {}).get(k, ())) for k in wanted}, list(wanted)
    begin = touched = noise.clock(); key, hint = 0, None
    while left and noise.clock() - begin < LIMIT_S:
        before = depth()
        deep = [C.step_of(before, k) or 0 for k in range(T.KEYS)]
        if max(deep):
            key = deep.index(max(deep)); touched = noise.clock()
        elif noise.clock() - touched > IDLE_S and len(runs) > M.REST_RUNS:
            say('Долго нет нажатий, заканчиваю.')
            break
        elif hint is not None:              # let go before it was done
            if hint in left:
                say(f'{names.get(hint, hint)}: ещё раз, {need(seen[hint])}.')
            hint = None
        at = noise.clock() - begin
        after = []
        got, took = C.run(noise, key, lambda: after.append(depth()))
        if len(got['trace']) < 2 * C.EDGE:
            if not runs:
                break
            continue
        runs.append(dict(key=key, at=round(at, 3), took=round(took, 4), before=before, after=after[0], low=got['low'], high=got['high'], trace=got['trace']))
        if len(runs) == M.REST_RUNS:
            touched = noise.clock()
            say('Начинай.')
        if key in left and max(deep):
            hint = key
            seen[key] += slow_pairs(runs[-1])
            if C.step_of(before, key) == 40:
                seen[key].append((40, got['low'][key]))
            if not need(seen[key]):
                left.remove(key); beep()
                say(f'{names.get(key, key)} готова. Осталось {len(left)}' + (': ' + ', '.join(names.get(k, str(k)) for k in left) if 0 < len(left) <= 12 or len(left) % 10 == 0 and left else '') + '.')
    return dict(runs=runs, done=[k for k in wanted if k not in left], left=left)


def report(data, names):
    if not data['runs']:
        return ['Точных данных нет. На клавиатуре должна стоять N126.' if data['left'] or data['top_left'] else 'Все клавиши уже сняты раньше.']
    name = lambda k: M.NAMES.get(k) or names.get(k, str(k))
    left = [*data['left'], *(k for k in data['top_left'] if k not in data['left'])]
    return [f"Снято за этот раз: полностью {len(data['done'])}, слегка {len(data['top_done'])}."] + (['Остались: ' + ', '.join(map(name, left)) + '. Запусти SLOW.bat ещё раз, готовые он не спросит.'] if left else ['Все клавиши сняты.'])


def ding():
    try:
        import winsound
        winsound.MessageBeep()
    except (ImportError, RuntimeError):
        pass


def session(noise, depth, names, say=print, wait=input, forget=C.forget_typed, folder=None, beep=ding):
    names = {**names, **M.NAMES}; done, top = earlier(folder or sys.argv[2]); listed = lambda keys: ', '.join(names.get(k, str(k)) for k in keys)
    full = [k for k in WANTED if k not in done]; data = dict(runs=[], done=[], left=full, top_done=[], top_left=[])
    end = f'Чтобы прерваться, не трогай клавиатуру {IDLE_S} секунд, всё снятое сохранится. '
    if full:
        say(f'Полные нажатия, клавиш: {len(full)}. {listed(full)}.')
        forget()
        wait('\nНажми Enter и убери руки с клавиатуры. После слова «Начинай» бери клавиши по одной в любом порядке: медленно вниз '
             'до дна, секунды три, и так же медленно вверх. Звук значит, что клавиша готова. Нет звука: повтори её. ' + end)
        noise.sleep(1)
        data.update(follow(noise, depth, names, say, full, beep))
        for r in data['runs']:
            top.setdefault(r['key'], []).extend(p for p in slow_pairs(r) if p[0] <= TOP)
    light = data['top_left'] = [k for k in WANTED if need_top(top.get(k, ()))]
    if light and not data['left'] and (data['runs'] or not full):
        say(f'\nЛёгкие нажатия, клавиш: {len(light)}. {listed(light)}.')
        forget()
        wait('\nНажми Enter и убери руки с клавиатуры. После слова «Начинай» бери клавиши по одной: очень медленно вдави примерно '
             'на 1 мм, до дна не надо, секунды три вниз и три вверх. Потом жди звук, как раньше. ' + end)
        noise.sleep(1)
        more = follow(noise, depth, names, say, light, beep, need_top, top)
        data['runs'] += more['runs']; data['top_done'], data['top_left'] = more['done'], more['left']
    say('Стоп.')
    forget()
    return data


if __name__ == '__main__':
    C.main(session, report, 'slow')
