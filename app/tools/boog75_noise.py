"""Measure the noise of the key sensors. Needs the diagnostic firmware N126, see firmware/R104/patch_n126.py.

Opens the keyboard over USB, so only the owner starts it: NOISE.bat next to the firmware file.
Nothing is written to the keyboard. The result is saved as a JSON file next to the program that started it.
Only numbers of the sensors are saved, no key presses.
"""
import json
import secrets
import statistics
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HEADER = b'\x00\x36\x00\x00NOI1'
KEYS, BLOCKS, SAMPLES, SIZE, W = 81, 12, 100, 532, 32


class NoReply(IOError):
    """The keyboard has another firmware, or cannot measure now."""


def request(op, key, block, token):
    if op not in (0, 1) or not 0 <= key < KEYS or not 0 <= block < BLOCKS or op and block or not 0 <= token < 2**32:
        raise ValueError('invalid request')
    p = bytearray(64)
    p[:8] = HEADER
    p[8:11] = bytes((op, key, block))
    p[11:15] = token.to_bytes(4, 'little')
    p[63] = 0x55 - sum(p[:63]) & 255
    return bytes(p)


def response(r, q):
    """48 bytes of results, or ValueError."""
    if len(r) != 64 or r[2] != 0xa1 or r[:2] + r[3:15] != q[:2] + q[3:15] or sum(r) & 255 != 0x55:
        raise ValueError('reply mismatch')
    return r[15:63]


def decode(raw):
    """532 bytes from the keyboard -> state, traced key, frames, lowest and highest value of all keys, trace."""
    state, key, frames = struct.unpack_from('<BBH', raw)
    pairs = struct.unpack_from('<162H', raw, 8)
    return dict(state=state, key=key, frames=frames, low=list(pairs[::2]), high=list(pairs[1::2]),
                trace=list(struct.unpack_from('<100H', raw, 332))[:frames])


class Noise:
    def __init__(self, driver, clock=time.monotonic, sleep=time.sleep):
        self.driver, self.clock, self.sleep = driver, clock, sleep

    def ask(self, op, key=0, block=0):
        q = request(op, key, block, secrets.randbits(32))
        if self.driver.dev.write(b'\0' + q) != 65:
            raise IOError('short HID write')
        end = self.clock() + .3
        while self.clock() < end:
            r = bytes(self.driver._read_soft(65, 100) or b'')
            if len(r) == 65 and r[0] == 0:
                r = r[1:]
            if len(r) == 64 and r[4:8] == b'NOI1' and r[11:15] == q[11:15]:
                return response(r, q)
        raise NoReply('no reply')

    def read(self, block):
        for last in (False, False, True):       # reading changes nothing, so it may be repeated
            try:
                return self.ask(0, 0, block)
            except NoReply:
                if last:
                    raise

    def measure(self, key):
        """One run, up to 100 frames. `frames` is 0 if the second controller did not answer in this mode."""
        self.ask(1, key)
        end = self.clock() + 5
        while self.read(0)[0]:
            if self.clock() > end:
                raise IOError('the measurement does not end')
            self.sleep(.05)
        got = decode(b''.join(self.read(b) for b in range(BLOCKS))[:SIZE])
        if got['key'] != key:
            raise IOError('another program measures too')
        return got


def spread(values):
    """Average, standard deviation and full range of raw values."""
    return dict(mean=round(statistics.fmean(values), 2), sd=round(statistics.pstdev(values), 2), range=max(values) - min(values)) if values else None


def summary(rest, down):
    """Numbers for the report. rest: key -> runs, down: runs of W at the bottom. mm counts 4.0 mm of travel, a rough scale."""
    values = lambda runs: [v for r in runs for v in r['trace'] if v != 0xffff]
    keys = {k: spread(values(runs)) for k, runs in rest.items()}
    keys = {k: v for k, v in keys.items() if v}
    if not keys:
        return dict(ok=False, keys={})
    out = dict(ok=True, keys=keys, median_range=statistics.median(v['range'] for v in keys.values()),
               worst=max(keys, key=lambda k: keys[k]['range']))
    bottom = spread(values(down))
    if bottom and W in keys and abs(bottom['mean'] - keys[W]['mean']) >= 40:
        unit = 4.0 / abs(bottom['mean'] - keys[W]['mean'])
        out.update(bottom=bottom, mm_per_unit=unit, rest_mm=round(keys[W]['range'] * unit, 4), bottom_mm=round(bottom['range'] * unit, 4))
    return out


def report(s, names):
    if not s['ok']:
        return ['Второй контроллер не прислал точных данных. Значит, шаг 0,01 мм этим путём получить нельзя.',
                'Клавиатура работает как раньше. Верни R126.']
    k, w = s['worst'], s['keys'][s['worst']]
    lines = [f"Точные данные есть: {len(s['keys'])} клавиш из {KEYS}.",
             f"Размах шума в покое: обычно {s['median_range']:g}, больше всего {w['range']} у клавиши {names.get(k, k)} (в единицах датчика)."]
    if 'mm_per_unit' in s:
        lines += [f"W: весь ход около {4.0 / s['mm_per_unit']:.0f} единиц, одна единица примерно {s['mm_per_unit']:.4f} мм.",
                  f"W: шум в покое около {s['rest_mm']} мм, внизу около {s['bottom_mm']} мм.",
                  'Шаг меньше этого шума смысла не имеет.']
    else:
        lines.append('Нажатие W не распознано, перевести шум в миллиметры не удалось.')
    return lines


def key_names():
    from boog75_socd import BASE_CODES
    vk = json.loads((ROOT / 'ui/layouts/boog75-vk.json').read_text(encoding='utf-8'))
    return {i: vk.get(str(c), str(i)) for i, c in enumerate(BASE_CODES)}


def session(noise, say=print, wait=input, sleep=time.sleep):
    """The whole talk with the owner. Returns what goes to the file."""
    first = noise.read(0)
    if first[0]:
        raise IOError('the keyboard measures already')
    wait('Отпусти все клавиши. Нажми Enter и убери руки с клавиатуры на минуту. ')
    sleep(2)
    rest = {}
    for k in range(KEYS):
        rest[k] = [noise.measure(k)]
        if k == 2 and not any(r['frames'] for runs in rest.values() for r in runs):
            break                               # no answer in this mode, no need to ask 81 times
    down = []
    if any(r['frames'] for runs in rest.values() for r in runs):
        say('Готово. Теперь нажми клавишу W до самого низа и держи. Буквы в этом окне не мешают.')
        sleep(5)
        down = [noise.measure(W) for _ in range(10)]
        say('Отпусти W.')
    return dict(rest=rest, down=down, summary=summary(rest, down))


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if sys.argv[1:2] != ['--measure'] or len(sys.argv) != 3:
        sys.exit('Запускай через NOISE.bat рядом с прошивкой N126.')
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
        noise = Noise(driver)
        try:
            noise.read(0)
        except NoReply:
            sys.exit('На клавиатуре не диагностическая прошивка N126, замера нет.')
        data = session(noise)
    finally:
        driver.disconnect()
    path = Path(sys.argv[2]) / time.strftime('noise-%Y%m%d-%H%M%S.json')
    path.write_text(json.dumps(data), encoding='utf-8')
    print('\n'.join(report(data['summary'], key_names())))
    print('Файл с замером:', path)


if __name__ == '__main__':
    main()
