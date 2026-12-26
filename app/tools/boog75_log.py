"""Read the notebook of firmware R135: how long one turn takes, and the last very light presses. Its bytes: firmware/R104/patch135.py.

Opens the keyboard over USB, so only the owner starts it: LOG.bat next to the firmware file.

The notebook fills by itself while the keyboard is used. A reading is saved as a JSON file next to the program that started it, and
only then the notebook is cleared, so that the next reading begins here. A write can only be a zero into the notebook, which lies in RAM.
The bytes +8 and +9, the last number of the USB frame, are never cleared: the next turn would take the jump for a pause of up to 2 s.

The number of the USB frame, by which R135 counts the time, was never seen on the real board. So every reading compares it with the clock
of the PC, and without agreement no time that comes from it is shown.
"""
import json
import secrets
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / 'tools'):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
from apv1_codec import HEADER, checksum
from boog75_noise import NoReply, key_names

FIRST, SIZE = 91, 64                            # number of the first byte in a request, bytes
TURNS, MS, LONGEST, COUNT, ROWS = 0, 4, 10, 11, 16
# In this order. The two counters go low byte first: it needs 256 more turns or ms before it touches the next one.
CLEARED = (*range(ROWS, SIZE), COUNT, *range(TURNS, TURNS + 4), *range(MS, MS + 4), LONGEST)
SECONDS = 5                                     # between two looks at the counters
SHORT = 20                                      # ms; a longer pause may come from the cable or from sleep of the PC
LONG = 600_000                                  # ms; then the 2 s that the cable can add do not matter for the average
NAMES = {43: '\\ (над Enter)', 57: 'Enter (большой)'}        # as in boog75_all.py: both had one name


def request(op, at, token):
    if op not in (0, 1) or not 0 <= at < SIZE or op and at not in CLEARED or not 0 <= token < 2**32:
        raise ValueError('invalid request')
    p = bytearray(64)
    p[:8] = HEADER
    p[8:11] = bytes((op, FIRST + at, 0))
    p[11:15] = token.to_bytes(4, 'little')
    p[63] = checksum(p)
    return bytes(p)


def response(r, q):
    """The byte that the keyboard holds, or ValueError."""
    want = bytearray(q)
    if len(r) == 64:
        want[2], want[10] = 0xa1, r[10]
        want[63] = checksum(want)
    if bytes(r) != bytes(want) or q[8] and r[10]:
        raise ValueError('reply mismatch')
    return r[10]


class Log:
    def __init__(self, driver, clock=time.perf_counter, sleep=time.sleep):
        self.driver, self.clock, self.sleep = driver, clock, sleep

    def ask(self, op, at):
        q = request(op, at, secrets.randbits(32))
        if self.driver.dev.write(b'\0' + q) != 65:
            raise IOError('short HID write')
        end = self.clock() + .3
        while self.clock() < end:
            r = bytes(self.driver._read_soft(65, 100) or b'')
            if len(r) == 65 and r[0] == 0:
                r = r[1:]
            if len(r) == 64 and r[4:8] == b'APV1' and r[11:15] == q[11:15]:
                return response(r, q)
        raise NoReply('no reply')

    def get(self, at):
        for last in (False, False, True):       # reading changes nothing, so it may be repeated
            try:
                return self.ask(0, at)
            except NoReply:
                if last:
                    raise

    def counter(self, at):
        """4 bytes that go on counting while they are read one by one, and the time of the reading."""
        high = lambda: [self.get(at + i) for i in (1, 2, 3)]
        before = high()
        for _ in range(5):
            low, when = self.get(at), self.clock()
            after = high()
            if after == before:
                return int.from_bytes(bytes((low, *after)), 'little'), when
            before = after
        raise IOError('the counter does not stand still')

    def look(self):
        turns, turns_at = self.counter(TURNS)
        ms, ms_at = self.counter(MS)
        return dict(turns=turns, turns_at=turns_at, ms=ms, ms_at=ms_at)

    def presses(self):
        """Counter and rows that belong together."""
        for _ in range(5):
            count = self.get(COUNT)
            rows = bytes(self.get(i) for i in range(ROWS, SIZE))
            if self.get(COUNT) == count:
                return count, rows
        raise IOError('keys are pressed all the time')

    def measure(self, seconds=SECONDS):
        longest = self.get(LONGEST)
        count, rows = self.presses()
        first = self.look()
        self.sleep(seconds)
        return dict(longest=longest, count=count, rows=rows.hex(), looks=[first, self.look()])

    def clear(self):
        """True if the notebook begins anew. A lost reply is not a reason to write again: look what the keyboard holds."""
        try:
            for at in CLEARED:
                try:
                    self.ask(1, at)
                except NoReply:
                    if at not in (TURNS, MS) and self.get(at):      # these two have counted on, and 255 more is nothing
                        raise
            now = self.look()
            return now['turns'] < 20000 and now['ms'] < 10000
        except (OSError, ValueError):
            return False


def decode(count, rows):
    """The last presses, the newest first."""
    out = []
    for i in range(8):
        key, step, turns, how, second = struct.unpack_from('<4BH', rows, (count - 1 - i & 7) * 6)
        if turns:                               # a press lasts one turn at least, so this is an empty row
            out.append(dict(key=key, step=step, turns=turns, how=how, second=second))
    return out


def summary(data):
    """The numbers of the report. Two looks give the time of a turn by the clock of the PC, whatever the keyboard thinks of the time."""
    a, b = data['looks']
    turns, counted = (b['turns'] - a['turns']) % 2**32, (b['ms'] - a['ms']) % 2**32 / 1000
    passed = b['ms_at'] - a['ms_at']
    good = abs(counted / passed - 1) < .02
    presses = decode(data['count'], bytes.fromhex(data['rows']))
    return dict(turn=(b['turns_at'] - a['turns_at']) * 1000 / turns if turns else None, clock=good, counted=counted, passed=passed,
                average=a['ms'] / (a['turns'] - 1) if good and a['turns'] > 1000 and (data.get('whole') or a['ms'] >= LONG) else None, presses=presses,
                total=data['count'] + (256 if data['count'] < len(presses) else 0))


def whole(data, before, now):
    """Has the notebook counted without a break since the last reading cleared it? Not after a pulled cable or sleep of the PC."""
    if not before:
        return False
    passed = now - before
    return abs(passed - data['looks'][1]['ms'] / 1000) < 5 + passed / 1000


def earlier(folder):
    """When the last reading cleared the notebook, or None."""
    for f in sorted(Path(folder).glob('log-*.json'))[-1:]:
        try:
            when = json.loads(f.read_text(encoding='utf-8'))['cleared']
            return when if isinstance(when, (int, float)) else None
        except (ValueError, KeyError, TypeError, OSError):
            pass
    return None


def num(x, digits):
    return f'{x:.{digits}f}'.replace('.', ',')


def lasted(seconds):
    m = round(seconds / 60)
    return f'{m // 60} ч {m % 60} мин' if m >= 60 else f'{m} мин' if m else 'меньше минуты'


def around(how):
    """What happened around the press, by the circumstances byte."""
    if how == 255:
        return 'в это же время сработала ещё одна клавиша'
    guard = how & 127
    out = ['рядом двигалась другая клавиша'] if guard >= 50 else ['сразу после обычного нажатия этой же клавиши'] if guard else []
    if how & 128:
        out.append('первые секунды после паузы')
    return ', '.join(out) or 'соседние клавиши не двигались'


def report(data, names):
    s, ms = summary(data), data['looks'][0]['ms']
    name = lambda k: NAMES.get(k) or names.get(k, str(k))
    lines = []
    if s['turn'] is None:
        lines.append('Скорость узнать не удалось: клавиатура сейчас не получает точных данных от датчиков. '
                     'Отключи и подключи кабель, через минуту запусти LOG.bat ещё раз.')
    else:
        lines.append(f"Клавиатура проверяет все клавиши {1000 / s['turn']:.0f} раз в секунду, одна проверка занимает {num(s['turn'], 2)} мс.")
    if not s['clock']:
        lines.append(f"Часы внутри клавиатуры врут: за {num(s['passed'], 1)} с она насчитала {num(s['counted'], 1)} с. "
                     'Поэтому среднее время, заминки и время нажатий не показываю. На работу клавиш это не влияет.')
    else:
        if s['average']:
            lines.append(f"В среднем за всё время записи ({lasted(ms / 1000)}): {num(s['average'], 2)} мс. Сейчас Aether закрыт. "
                         'Если до этого он работал, разница между числами показывает, сколько отнимает свет.')
        long = 'четверть секунды или больше' if data['longest'] == 255 else f"{data['longest']} мс"
        lines.append(f'Самая долгая заминка: {long}.' + ('' if data['longest'] <= SHORT or data['whole'] else
                     ' Этому числу пока не верь: так бывает при подключении кабеля и после сна компьютера. Следующий замер покажет точнее.'))
    lines.append('')
    if not s['presses']:
        return lines + ['Очень лёгких нажатий (не глубже 0,35 мм) не было.']
    more = 'не меньше ' if s['total'] > 255 else ''
    lines.append(f"Очень лёгких нажатий (не глубже 0,35 мм): {more}{s['total']}." + (f" Последние {len(s['presses'])}:" if s['total'] > len(s['presses']) else ''))
    for p in s['presses']:
        when = ''
        if s['clock']:
            ago = ((ms >> 10) - p['second'] & 0xffff) * 1.024
            when = time.strftime('%d.%m %H:%M:%S  ', time.localtime(data['time'] - (data['looks'][1]['ms'] - ms) / 1000 - ago))
        long = '' if p['how'] == 255 or s['turn'] is None else ('дольше ' if p['turns'] == 255 else '') + f"{max(1, round(p['turns'] * s['turn']))} мс, "
        lines.append(f"  {when}{name(p['key'])}: глубина {num(p['step'] / 10, 1)} мм, {long}{around(p['how'])}.")
    lines.append('Если какую-то из этих клавиш ты тогда не трогал, она сработала сама. Напиши в чат, какую.')
    if s['clock'] and not data['whole']:
        lines.append('Если компьютер за это время спал, время нажатий показано неверно.')
    if s['clock'] and ms >> 26:
        lines.append('Запись идёт дольше 18 часов, поэтому время старых нажатий может быть неверным.')
    return lines


def session(log, folder, names, say=print, now=time.time):
    """Read, save, tell, and only then clear. Returns the path of the file."""
    say(f'Читаю память клавиатуры, это около {SECONDS + 3} секунд. Клавиши пока не нажимай.\n')
    before, data = earlier(folder), log.measure()
    data['time'], data['cleared'] = now(), None
    data['whole'] = whole(data, before, data['time'])
    path = Path(folder) / time.strftime('log-%Y%m%d-%H%M%S.json', time.localtime(data['time']))
    path.write_text(json.dumps(data), encoding='utf-8')
    say('\n'.join(report(data, names)))
    say(f'\nФайл с замером: {path}')
    if log.clear():
        data['cleared'] = now()
        path.write_text(json.dumps(data), encoding='utf-8')
        say('Запись в клавиатуре начата заново. Пользуйся ею как обычно и запусти LOG.bat ещё раз завтра или когда клавиша сработает сама. '
            'Отключение кабеля стирает запись.')
    else:
        say('Начать запись заново не получилось. Этот замер сохранён. Отключи и подключи кабель, и запись начнётся сама.')
    return path


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if sys.argv[1:2] != ['--measure'] or len(sys.argv) != 3:
        sys.exit('Запускай через LOG.bat рядом с прошивкой R135.')
    from boog75_light import LightError, LightSession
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
    other = 'На клавиатуре не R135, записи в ней нет.'
    try:
        driver.connect()
    except OSError as e:
        sys.exit(f'Клавиатура не найдена или занята другой программой ({e}).')
    try:
        s = LightSession(driver)
        s.drain()
        s.identify()                            # other keyboards and stock firmware get no unknown command
        log = Log(driver)
        try:
            log.get(0)
        except NoReply:
            sys.exit(other)
        session(log, sys.argv[2], key_names())
    except LightError as e:
        sys.exit(other if e.kind == 'firmware' else f'Клавиатура не отвечает ({e}). Запусти LOG.bat ещё раз.')
    except (OSError, ValueError) as e:
        sys.exit(f'Чтение прервалось ({e}). Запусти LOG.bat ещё раз.')
    finally:
        driver.disconnect()


if __name__ == '__main__':
    main()
