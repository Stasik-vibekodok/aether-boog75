"""The program that reads the notebook of R135. A fake keyboard, never hardware."""
import json
import struct
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import boog75_log as T
from apv1_codec import checksum

START = 1_800_000_000.                      # time of the PC, in seconds


class Board:
    """R135 from outside. Two turns pass between a request and the reply, 1.36 ms each. rate: speed of its clock, 0 if the frame number stands."""
    def __init__(self, firmware=True, turns=0, ms=0., rate=1., exact=True):
        self.firmware, self.rate, self.exact, self.t, self.usb = firmware, rate, exact, 0., 700.
        self.log, self.rx, self.writes, self.lose, self.press_at = bytearray(64), [], [], [], None
        struct.pack_into('<2IH', self.log, 0, turns, int(ms), int(self.usb))

    def turn(self, n=1):
        for _ in range(n):
            self.t += .00136
            if not self.exact: continue
            self.usb += 1.36 * self.rate
            turns, ms, last = struct.unpack_from('<2IH', self.log); d = int(self.usb) - last & 2047
            if turns: ms += d; self.log[T.LONGEST] = max(self.log[T.LONGEST], min(d, 255))
            struct.pack_into('<2IH', self.log, 0, turns + 1, ms, int(self.usb) & 2047)

    def press(self, key, step, turns, how, ago=0.):
        n = self.log[T.COUNT]; self.log[T.COUNT] = n + 1 & 255
        second = (struct.unpack_from('<I', self.log, 4)[0] - int(ago * 1000) >> 10) & 0xffff
        struct.pack_into('<4BH', self.log, 16 + 6 * (n & 7), key, step, turns, how, second)

    def write(self, p):
        q = p[1:]; assert len(p) == 65 and q[:8] == T.HEADER and q[63] == checksum(q) and not any(q[15:63]); self.turn(2)
        if not self.firmware: return 65
        op, key, value = q[8:11]; at = key - T.FIRST; assert 0 <= at < 64
        if op: assert value == 0 and at not in (8, 9, 12, 13, 14, 15); self.writes.append(at); self.log[at] = 0
        if at == self.press_at: self.press_at = None; self.press(46, 2, 9, 0)
        r = bytearray(q); r[2] = 0xa1; r[10] = self.log[at]; r[63] = checksum(r)
        if (op, at) in self.lose: self.lose.remove((op, at))
        else: self.rx.append(b'\0' + bytes(r))
        return 65

    def sleep(self, s): self.turn(round(s / .00136))
    def clock(self): self.t += .00002; return self.t
    def now(self): return START + self.t


class Driver:
    def __init__(self, board): self.dev = board
    def _read_soft(self, n, t):
        if self.dev.rx: return self.dev.rx.pop(0)
        self.dev.t += t / 1000; return b''


def tool(**kw):
    b = Board(**kw); return b, T.Log(Driver(b), clock=b.clock, sleep=b.sleep)


def talk(b, log, folder):
    said = []; path = T.session(log, folder, T.key_names(), say=said.append, now=b.now)
    return '\n'.join(said), json.loads(path.read_text(encoding='utf-8'))


def test_only_zeros_into_the_notebook():
    for bad in ((2, 0), (0, 64), (0, -1), (1, 64), (1, 8), (1, 9), (1, 12), (1, 15), (-1, 0)):
        with pytest.raises(ValueError): T.request(*bad, 1)
    assert set(T.CLEARED) == set(range(64)) - {8, 9, 12, 13, 14, 15} and len(T.CLEARED) == 58
    assert all(T.request(1, at, 1)[9:11] == bytes((T.FIRST + at, 0)) for at in T.CLEARED)
    q = T.request(0, 3, 9); r = bytearray(q); r[2] = 0xa1; r[10] = 77; r[63] = checksum(r); assert T.response(bytes(r), q) == 77
    for i in range(64):
        bad = bytearray(r); bad[i] ^= 1
        with pytest.raises(ValueError): T.response(bytes(bad), q)
    q = T.request(1, 16, 9); r = bytearray(q); r[2] = 0xa1; r[10] = 1; r[63] = checksum(r)
    with pytest.raises(ValueError): T.response(bytes(r), q)                 # the zero was not taken


def test_first_reading_and_the_next_one(tmp_path):
    b, log = tool(turns=500_000, ms=680_000); b.log[T.LONGEST] = 255
    b.press(32, 2, 30, 0, 60); b.press(75, 3, 255, 128, 30); b.press(33, 1, 5, 80, 20); b.press(46, 2, 255, 255, 10); b.press(43, 3, 12, 40, 5)
    text, data = talk(b, log, tmp_path)
    assert '735 раз в секунду' in text and '1,36 мс' in text and '(11 мин)' in text and 'Очень лёгких нажатий (не глубже 0,35 мм): 5.' in text
    assert 'четверть секунды или больше. Этому числу пока не верь' in text and 'Если компьютер за это время спал' in text
    rows = [x for x in text.split('\n') if x.startswith('  ')]; assert len(rows) == 5
    for row, *want in zip(rows, ('\\ (над Enter): глубина 0,3 мм, 16 мс', 'A: глубина 0,2 мм, в это же время', 'E: глубина 0,1 мм, 7 мс', 'Space: глубина 0,3 мм, дольше 347 мс', 'W: глубина 0,2 мм, 41 мс'),
                          ('сразу после обычного нажатия этой же', 'сработала ещё одна', 'рядом двигалась другая', 'после паузы', 'не двигались')):
        assert all(w in row for w in want), row
    assert 'начата заново' in text and data['cleared'] and not data['whole'] and b.log[T.COUNT] == 0 and not any(b.log[16:])
    assert b.writes == list(T.CLEARED)
    b.sleep(600); b.press(32, 2, 30, 0, 5); text, data = talk(b, log, tmp_path)             # now nothing is left of the pause at the start
    assert data['whole'] and data['longest'] == 2 and 'Самая долгая заминка: 2 мс.' in text and 'не верь' not in text and 'нажатий (не глубже 0,35 мм): 1.' in text
    assert abs(T.summary(data)['average'] - 1.36) < .01 and '(10 мин)' in text and 'спал' not in text


def test_time_of_a_press(tmp_path):
    import time
    b, log = tool(turns=500_000, ms=680_000); b.press(32, 2, 30, 0, 100); at = b.now() - 100
    text, _ = talk(b, log, tmp_path); shown = {time.strftime('%d.%m %H:%M:%S  W', time.localtime(at + d)) for d in (-2, -1, 0, 1, 2)}
    assert any(x in text for x in shown), text


def test_pause_is_believed_only_without_a_break(tmp_path):
    b, log = tool(turns=500_000, ms=680_000); talk(b, log, tmp_path); b.sleep(60); b.usb += 90; b.t += .09; b.sleep(60)
    text, data = talk(b, log, tmp_path); assert data['whole'] and 90 <= data['longest'] <= 93 and 'мс.' in text and 'не верь' not in text
    b.t += 3600; b.log[T.LONGEST] = 200                                                       # the PC slept for an hour
    text, data = talk(b, log, tmp_path); assert not data['whole'] and 'не верь' in text


def test_bytes_that_change_while_they_are_read():
    b, log = tool(turns=0xfffe, ms=0x1fffd)
    for _ in range(300):
        (turns, _), (ms, _) = log.counter(T.TURNS), log.counter(T.MS); real = struct.unpack_from('<2I', b.log)
        assert 0 <= real[0] - turns < 30 and 0 <= real[1] - ms < 30
        b.turn(97)
    b.press(32, 1, 4, 0); b.press_at = 30; count, rows = log.presses(); assert count == 2 and [p['key'] for p in T.decode(count, rows)] == [46, 32]


def test_no_average_soon_after_the_cable(tmp_path):
    b, log = tool(turns=1500, ms=4000)                          # 2 s of it were never there
    text, _ = talk(b, log, tmp_path); assert 'В среднем' not in text and '1,36 мс' in text
    b.sleep(60); text, data = talk(b, log, tmp_path); assert data['whole'] and 'В среднем за всё время записи (1 мин): 1,36 мс' in text


def test_many_presses(tmp_path):
    b, log = tool(turns=5000, ms=6800)
    for k in range(20): b.press(k, 1, 4, 0)
    s = T.summary(log.measure(1)); assert s['total'] == 20 and [p['key'] for p in s['presses']] == list(range(19, 11, -1))
    for k in range(239): b.press(k % 81, 1, 4, 0)
    assert b.log[T.COUNT] == 3; text, _ = talk(b, log, tmp_path); assert 'не меньше 259. Последние 8:' in text
    text, _ = talk(b, log, tmp_path); assert 'не было' in text


def test_clock_of_the_keyboard_that_is_wrong(tmp_path):
    for rate in (0., .5):
        b, log = tool(turns=5000, ms=100, rate=rate); b.press(32, 2, 30, 0)
        text, _ = talk(b, log, tmp_path); assert 'врут' in text and '1,36 мс' in text and '  W: глубина 0,2 мм, 41 мс' in text and 'В среднем' not in text and 'заминка' not in text


def test_no_exact_frames(tmp_path):
    b, log = tool(turns=5000, ms=6800, exact=False); b.press(32, 2, 30, 0)
    text, _ = talk(b, log, tmp_path); assert 'Скорость узнать не удалось' in text and '  W: глубина 0,2 мм, соседние' in text


def test_other_firmware_and_lost_replies(tmp_path):
    b, log = tool(firmware=False)
    with pytest.raises(T.NoReply): log.get(0)
    b, log = tool(turns=5000, ms=6800); b.press(32, 2, 30, 0); b.lose = [(0, 0), (0, 0), (0, 20), (1, 20), (1, 0), (1, 6)]
    text, data = talk(b, log, tmp_path); assert not b.lose and data['cleared'] and b.writes == list(T.CLEARED)      # no write was repeated


def test_nothing_is_cleared_before_it_is_saved(tmp_path):
    b, log = tool(turns=5000, ms=6800); b.press(32, 2, 30, 0)
    with pytest.raises(OSError): talk(b, log, tmp_path / 'missing')
    assert b.writes == [] and b.log[T.COUNT] == 1
    log.clear = lambda: False; text, data = talk(b, log, tmp_path); assert 'не получилось' in text and data['cleared'] is None and T.earlier(tmp_path) is None
    (tmp_path / 'log-99999999-000000.json').write_text('{', encoding='utf-8'); assert T.earlier(tmp_path) is None


def test_clear_that_the_keyboard_does_not_take():
    b, log = tool(turns=5000, ms=6800); b.press(32, 2, 30, 0); real = b.write
    def deaf(p): return 65 if p[9] == 1 else real(p)            # answers questions, but no write
    b.write = deaf; assert log.clear() is False


@pytest.mark.parametrize('case, words', [('good', 'начата заново'), ('open', 'Сначала закрой Aether'), ('absent', 'не найдена'), ('stock', 'не R135'), ('R134', 'не R135'), ('cable', 'прервалось')])
def test_the_whole_start(case, words, tmp_path, monkeypatch, capsys):
    """main() with the real imports. Only the USB driver, the session of the light and the mark of a running Aether are replaced."""
    import boog75_light, drivers, single_instance
    b, log = tool(firmware=case != 'R134', turns=5000, ms=6800); closed = []
    class Usb(Driver):
        def connect(self):
            if case == 'absent': raise IOError('Expected exactly one BOOG75 vendor interface')
        def disconnect(self): closed.append(1)
    class Session:
        def __init__(self, driver): assert isinstance(driver, Usb)
        def drain(self): pass
        def identify(self):
            if case == 'stock': raise boog75_light.LightError('firmware', 'unknown')
    class One:
        def acquire(self): return case != 'open'
    def pulled(s): raise IOError('read error')
    monkeypatch.setattr(single_instance, 'MUTEX_NAME', single_instance.MUTEX_NAME); monkeypatch.setattr(single_instance, 'SingleInstance', One)
    monkeypatch.setattr(drivers, 'get_driver', lambda profile, device: Usb(b)); monkeypatch.setattr(boog75_light, 'LightSession', Session)
    monkeypatch.setattr(T.Log.__init__, '__defaults__', (b.clock, pulled if case == 'cable' else b.sleep)); monkeypatch.setattr(sys, 'argv', ['boog75_log.py', '--measure', str(tmp_path)])
    if case == 'good': T.main(); said = capsys.readouterr().out
    else:
        with pytest.raises(SystemExit) as e: T.main()
        said = str(e.value)
    assert words in said and len(list(tmp_path.glob('log-*.json'))) == (case == 'good') and bool(b.writes) == (case == 'good')
    assert bool(closed) == (case not in ('open', 'absent'))


def test_nothing_starts_without_the_flag(monkeypatch):
    class Out:
        def reconfigure(self, **k): pass
        def write(self, *a): return 0
        def flush(self): pass
    monkeypatch.setattr(sys, 'argv', ['boog75_log.py'])
    monkeypatch.setattr(sys, 'stdout', Out())
    with pytest.raises(SystemExit): T.main()
