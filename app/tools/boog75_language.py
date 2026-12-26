"""Why Alt+Shift switches the language twice: a small window for the owner. No USB access.

Shows the moments of Alt and Shift, from any keyboard, next to the moments the language of the
front window changed. A key that goes down twice points at the keyboard, more changes than
presses at Windows or another program. Quick presses in a row are counted one by one. Of other keys it only remembers that there was one,
because then it is not the language shortcut. Every change names the program in front and whether
Aether was running. Nothing is written to a file or sent.
"""
import os
from pathlib import Path
import queue
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from boog75_keys import DEVICE, KeyWatch, parse       # noqa: E402,F401

MODS = {0x2A: 'левый Shift', 0x36: 'правый Shift', 0x38: 'левый Alt', 0xE038: 'правый Alt'}
SETTLE_S = .5           # quiet time after which one use of the shortcut is over
BOUNCE_S = .05          # a bounce lasts up to 30 ms; the owner's quick Alt came again after 99 ms
LANGUAGES = {0x409: 'EN', 0x419: 'RU', 0x422: 'UK'}


class Judge:
    """Sorts key and language events into uses of the shortcut and explains each of them."""

    def __init__(self):
        self.down = set()
        self.programs = {}                  # time of a language change -> program in front
        self.events = []                    # (time, text, kind, key) of the present use
        self.seen = []                      # kind of every finished record
        self.uses = self.switches = 0       # both keys down together, and language changes
        self.other = False
        self.extra = {}                     # program -> language changes without a press
        self.aether = set()                 # was Aether running at a change

    def key(self, at, device, scan, pressed):
        """`device` is 'board', 'other' or 'program'."""
        name = MODS.get(scan)
        if name is None:
            self.other |= pressed and bool(self.down)
            return
        key = device, scan
        if pressed == (key in self.down):   # Windows repeats a held key
            return
        (self.down.add if pressed else self.down.discard)(key)
        where = dict(board='', other=' (другая клавиатура)', program=' (нажала программа)')[device]
        self.events.append((at, f'{name}{where} {"нажат" if pressed else "отпущен"}', 'down' if pressed else 'up', key))

    def language(self, at, name, program='', aether=None):
        self.events.append((at, f'язык стал {name}' + (f' в {program}' if program else ''), 'language', None))
        self.programs[at] = program
        if aether is not None:
            self.aether.add(aether)

    def finish(self, now):
        """(kind, text) once a use of Alt+Shift is over, else None."""
        if not self.events or now - self.events[-1][0] < SETTLE_S or self.down and now - self.events[-1][0] < 5:
            return None
        events, other = sorted(self.events, key=lambda e: e[0]), self.other
        self.events, self.other, self.down = [], False, set()
        pressed = {MODS[key[1]].split()[1] for _, _, kind, key in events if kind == 'down'}
        if pressed != {'Alt', 'Shift'} or other:
            return None
        matched, extra, last, up, twice = 0, 0, None, {}, None
        waiting = False                     # a press whose language change has not come yet
        uses, held = 0, set()               # the person may switch several times without a pause
        for at, _, kind, key in events:
            if kind == 'up':
                up[key] = at
                held.discard(key)
            elif kind == 'down':
                if at - up.get(key, -9) < BOUNCE_S:
                    twice = MODS[key[1]], at - up[key], key[0]
                both = len({MODS[k[1]].split()[1] for k in held}) == 2
                held.add(key)
                if not both and len({MODS[k[1]].split()[1] for k in held}) == 2:
                    uses, waiting = uses + 1, True
            else:
                program, before = self.programs.get(at) or '?', last
                last = program
                if waiting:
                    waiting, matched = False, matched + 1
                elif before == program and uses:    # else the person has gone to another window with its own language
                    extra += 1
                    self.extra[program] = self.extra.get(program, 0) + 1
        self.programs.clear()
        if not uses:
            return None
        if any(key and key[0] == 'program' for *_, key in events):
            kind, words = 'program', 'часть нажатий прислала программа, а не клавиатура'
        elif twice:
            kind, words = 'bounce', f'{twice[0]} нажался второй раз через {twice[1] * 1000:.0f} мс после отпускания'
        else:
            kind = 'windows' if extra else 'good' if matched == uses else 'none'
            words = f'нажатий Alt+Shift: {uses}, смен языка: {matched + extra}, ' + dict(
                good='всё верно', windows='лишняя смена языка', none='не каждая смена видна')[kind]
        self.seen.append(kind)
        self.uses += uses
        self.switches += matched + extra
        start = events[0][0]
        lines = [f'{len(self.seen)}. {words}', *(f'     {1000 * (at - start):5.0f} мс  {text}' for at, text, *_ in events)]
        return kind, '\n'.join(lines)

    def verdict(self):
        n, count = len(self.seen), self.seen.count
        if not n:
            return 'Пока ничего не записано.'
        out = [f'Нажатий Alt+Shift: {self.uses}, смен языка: {self.switches}.',
               f'Записей {n}: без ошибок {count("good")}, с двойным нажатием клавиши {count("bounce")}, '
               f'с лишней сменой языка {count("windows")}, без видимой смены {count("none")}, с нажатиями от программы {count("program")}.']
        if self.extra:
            out.append('Лишние смены по программам: ' + ', '.join(f'{k} {v}' for k, v in self.extra.items()) + '.')
        if self.aether:
            out.append('Aether во время записи: ' + ('то работал, то нет' if len(self.aether) > 1 else 'работал' if True in self.aether else 'был закрыт') + '.')
        if count('good') == n:
            out.append('Каждое нажатие сменило язык ровно один раз, двойного переключения в записи нет.')
        if count('bounce'):
            out.append('Клавиша срабатывает дважды: дело в клавиатуре или её настройках.')
        if count('windows'):
            out.append('Язык сменился больше раз, чем было нажатий: дело в Windows или другой программе.')
        if count('program'):
            out.append('Alt или Shift нажимает какая-то программа.')
        return '\n'.join(out)


class Watch(KeyWatch):
    """Raw events of every keyboard."""

    def __init__(self, sink):
        super().__init__(lambda key: None)
        self.sink, self.names = sink, {}

    def feed(self, event):
        if event is None:
            return
        handle, scan, pressed = event
        if handle not in self.names:
            self.names[handle] = 'program' if not handle else 'board' if DEVICE in self._name(handle).upper() else 'other'
        self.sink(('key', time.perf_counter(), self.names[handle], scan if scan in MODS else 0, pressed))


def program_of(window, kernel, user):
    """Name of the program that owns this window, without its folder."""
    import ctypes as C
    pid, size, name = C.c_ulong(), C.c_ulong(1024), C.create_unicode_buffer(1024)
    user.GetWindowThreadProcessId(window, C.byref(pid))
    process = kernel.OpenProcess(0x1000, False, pid.value)      # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return '?'
    ok = kernel.QueryFullProcessImageNameW(process, 0, name, C.byref(size))
    kernel.CloseHandle(process)
    return name.value.rsplit('\\', 1)[-1] if ok else '?'


def aether_runs(kernel):
    mutex = kernel.OpenMutexW(0x100000, False, 'Local\\AetherHE.BOOG75.Instance')     # SYNCHRONIZE only
    if mutex:
        kernel.CloseHandle(mutex)
    return bool(mutex)


def watch_language(sink, stop):
    """The language of the window in front, about 500 times a second. A change of window does not count."""
    import ctypes as C
    from ctypes import wintypes as W
    u = C.WinDLL('user32')
    u.GetForegroundWindow.restype = W.HWND
    u.GetWindowThreadProcessId.argtypes = [W.HWND, C.c_void_p]
    u.GetKeyboardLayout.argtypes = [W.DWORD]
    u.GetKeyboardLayout.restype = C.c_void_p
    k = C.WinDLL('kernel32')
    k.OpenProcess.argtypes, k.OpenProcess.restype = [W.DWORD, W.BOOL, W.DWORD], W.HANDLE
    k.OpenMutexW.argtypes, k.OpenMutexW.restype = [W.DWORD, W.BOOL, W.LPCWSTR], W.HANDLE
    k.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.c_void_p]
    k.CloseHandle.argtypes = [W.HANDLE]
    before = None
    while not stop.wait(.002):
        window = u.GetForegroundWindow()
        thread = u.GetWindowThreadProcessId(window, None)
        code = (u.GetKeyboardLayout(thread) or 0) & 0xFFFF
        if before and before[0] == thread and before[1] != code:
            at = time.perf_counter()                # before the slower questions
            sink(('language', at, LANGUAGES.get(code, f'{code:04x}'), program_of(window, k, u), aether_runs(k)))
        before = thread, code


def main():
    import tkinter as tk
    if os.name != 'nt':
        sys.exit('Windows only')
    events, stop, judge = queue.SimpleQueue(), threading.Event(), Judge()
    keys = Watch(events.put)
    window = tk.Tk()
    window.title('Проверка Alt+Shift')
    tk.Label(window, justify='left', anchor='w', wraplength=640, font=('Segoe UI', 11), text=(
        'Переключите язык 20 раз через Alt+Shift так, как обычно. Между разами делайте паузу около секунды. '
        'Можно здесь или в другом окне, где язык переключается дважды. Клавиатуру программа не настраивает, '
        'другие клавиши не записывает.')).pack(fill='x', padx=12, pady=10)
    result = tk.Label(window, justify='left', anchor='w', wraplength=640, font=('Segoe UI', 11, 'bold'), text=judge.verdict())
    result.pack(fill='x', padx=12)
    log = tk.Text(window, width=84, height=22, font=('Consolas', 10))
    log.pack(fill='both', expand=True, padx=12, pady=10)
    log.bind('<Key>', lambda e: 'break')

    def copy():
        window.clipboard_clear()
        window.clipboard_append(judge.verdict() + '\n\n' + log.get('1.0', 'end'))
        button['text'] = 'Скопировано, вставьте в чат'
    button = tk.Button(window, text='Скопировать результат', command=copy, font=('Segoe UI', 11))
    button.pack(pady=(0, 12))

    def step():
        while not events.empty():
            kind, *rest = events.get()
            (judge.key if kind == 'key' else judge.language)(*rest)
        done = judge.finish(time.perf_counter())
        if done:
            log.insert('end', done[1] + '\n\n')
            log.see('end')
            result['text'], button['text'] = judge.verdict(), 'Скопировать результат'
        window.after(30, step)
    if keys.start():
        threading.Thread(target=watch_language, args=(events.put, stop), daemon=True).start()
        step()
    else:
        result['text'] = 'Windows не отдаёт события клавиатуры, проверка не работает.'
    log.focus_set()
    window.mainloop()
    stop.set()
    keys.stop()


if __name__ == '__main__':
    main()
