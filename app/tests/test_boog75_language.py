"""Explanation of a double language switch. No keys are read, no window is opened."""
from pathlib import Path
import os
import sys
import threading
import time
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import boog75_language as G

SHIFT, ALT, RALT = 0x2A, 0x38, 0xE038


def use(j, *events, start=0.):
    """Events: ms, scan code and direction, or a language."""
    for ms, what, *more in events:
        at = start + ms / 1000
        if isinstance(what, str): j.language(at, what)
        else: j.key(at, more[1] if len(more) > 1 else 'board', what, more[0])
    last = start + events[-1][0] / 1000
    assert j.finish(last + .1) is None
    return j.finish(last + .6)


GOOD = (0, ALT, True), (40, SHIFT, True), (90, SHIFT, False), (95, 'EN'), (120, ALT, False)


def test_kinds():
    j = G.Judge()
    assert use(j, *GOOD)[0] == 'good'
    kind, text = use(j, (0, ALT, True), (40, SHIFT, True), (90, SHIFT, False), (95, 'EN'), (102, SHIFT, True), (110, SHIFT, False), (112, 'RU'), (120, ALT, False), start=5)
    assert kind == 'bounce' and 'левый Shift нажался второй раз через 12 мс' in text
    # The same when everything had been let go before the bounce.
    assert use(j, (0, SHIFT, True), (40, ALT, True), (90, SHIFT, False), (95, ALT, False), (110, ALT, True), (120, ALT, False), start=10)[0] == 'bounce'
    assert use(j, *GOOD[:4], (99, 'RU'), GOOD[4], start=15)[0] == 'windows'
    assert use(j, *GOOD[:3], GOOD[4], start=20)[0] == 'none'
    assert use(j, *GOOD, (130, SHIFT, True, 'program'), (131, SHIFT, False, 'program'), start=25)[0] == 'program'
    assert j.seen == ['good', 'bounce', 'bounce', 'windows', 'none', 'program'] and 'с двойным нажатием клавиши 2' in j.verdict()


def test_what_is_not_a_bounce():
    j = G.Judge()
    # A held key is repeated by Windows. A second deliberate press of Shift takes longer.
    assert use(j, (0, ALT, True), (30, ALT, True), (40, SHIFT, True), (60, SHIFT, True), (90, SHIFT, False), (95, 'EN'), (120, ALT, False))[0] == 'good'
    assert use(j, (0, ALT, True), (40, SHIFT, True), (90, SHIFT, False), (92, 'EN'), (300, SHIFT, True), (350, SHIFT, False), (352, 'RU'), (400, ALT, False), start=5)[0] == 'good'
    # Other shortcuts and single keys are not counted, and the other key is not named.
    assert use(j, (0, ALT, True), (40, SHIFT, True), (60, 0, True), (70, 0, False), (90, SHIFT, False), (120, ALT, False), start=10) is None
    assert use(j, (0, SHIFT, True), (90, SHIFT, False), start=15) is None and len(j.seen) == 2
    assert use(j, *((ms, RALT if what == ALT else what, *more) for ms, what, *more in GOOD), start=20)[0] == 'good'


def test_presses_in_a_row_are_counted_one_by_one():
    """The owner's records 9 and 5 of 22.12.2026: two presses half a second apart were taken for one."""
    j = G.Judge()
    kind, text = use(j, (0, SHIFT, True), (21, ALT, True), (64, SHIFT, False), (66, 'RU'), (79, ALT, False),
                     (499, ALT, True), (613, SHIFT, True), (639, ALT, False), (641, 'EN'), (681, SHIFT, False))
    assert kind == 'good' and 'нажатий Alt+Shift: 2, смен языка: 2' in text
    assert use(j, (0, ALT, True), (4, SHIFT, True), (74, SHIFT, False), (76, 'EN'), (82, ALT, False),
               (567, ALT, True), (647, SHIFT, True), (692, ALT, False), (694, 'RU'), (739, SHIFT, False), start=5)[0] == 'good'
    assert 'Нажатий Alt+Shift: 4, смен языка: 4' in j.verdict() and 'двойного переключения в записи нет' in j.verdict()
    assert use(j, (0, SHIFT, True), (21, ALT, True), (64, SHIFT, False), (66, 'RU'), (79, ALT, False),
               (380, ALT, True), (420, SHIFT, True), (450, ALT, False), (452, 'EN'), (455, 'RU'), (481, SHIFT, False), start=10)[0] == 'windows'
    assert 'двойного переключения в записи нет' not in j.verdict()
    assert use(j, (0, SHIFT, True), (50, SHIFT, False), (200, ALT, True), (250, ALT, False), start=15) is None     # never together


def test_an_extra_change_names_the_program():
    """Press 3 of the owner's record 1, 22.12.2026: Shift, then Alt let go, and two changes 22 ms apart."""
    j = G.Judge()
    for ms, scan, down in ((0, SHIFT, True), (28, ALT, True), (97, SHIFT, False), (114, ALT, False)): j.key(ms / 1000, 'board', scan, down)
    j.language(.121, 'RU', 'a.exe', True); j.language(.143, 'EN', 'a.exe', True); kind, text = j.finish(1)
    assert kind == 'windows' and 'язык стал EN в a.exe' in text and 'Лишние смены по программам: a.exe 1.' in j.verdict() and 'Aether во время записи: работал.' in j.verdict()
    for ms, scan, down in ((5000, SHIFT, True), (5028, ALT, True), (5097, SHIFT, False), (5114, ALT, False)): j.key(ms / 1000, 'board', scan, down)
    j.language(5.121, 'RU', 'b.exe', False); assert j.finish(6)[0] == 'good' and j.extra == {'a.exe': 1} and 'то работал, то нет' in j.verdict()


def test_changing_the_window_is_not_an_extra_switch():
    """Records 3 and 4 of the owner, 22.12.2026, third time: a change before the press, and one in another window."""
    j = G.Judge(); j.language(0, 'RU', 'a.exe', False)
    for ms, scan, down in ((198, SHIFT, True), (213, ALT, True), (263, SHIFT, False), (276, ALT, False)): j.key(ms / 1000, 'board', scan, down)
    j.language(.290, 'EN', 'a.exe', False); j.key(.375, 'board', ALT, True); j.key(.463, 'board', ALT, False); j.language(.489, 'RU', 'b.exe', False)
    kind, text = j.finish(1.5); assert kind == 'good' and 'нажатий Alt+Shift: 1, смен языка: 1' in text and not j.extra and 'был закрыт' in j.verdict()


@pytest.mark.skipif(os.name != 'nt', reason='Windows only')
def test_program_name_comes_from_windows():
    import ctypes as C
    from ctypes import wintypes as W
    got, stop = [], threading.Event(); t = threading.Thread(target=G.watch_language, args=(got.append, stop)); t.start(); time.sleep(.1); stop.set(); t.join(3); assert not t.is_alive()
    u, k = C.WinDLL('user32'), C.WinDLL('kernel32'); u.GetDesktopWindow.restype = W.HWND; u.GetWindowThreadProcessId.argtypes = [W.HWND, C.c_void_p]
    k.OpenProcess.restype = k.OpenMutexW.restype = W.HANDLE; k.CloseHandle.argtypes = [W.HANDLE]; k.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.c_void_p]
    u.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, *[C.c_int] * 4, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]; u.CreateWindowExW.restype = W.HWND; u.DestroyWindow.argtypes = [W.HWND]
    mine = u.CreateWindowExW(0, 'STATIC', 'test', 0, 0, 0, 0, 0, W.HWND(-3), None, None, None); name = G.program_of(mine, k, u); u.DestroyWindow(mine)
    assert name.lower().startswith('python') and '\\' not in name and G.aether_runs(k) in (True, False)


def test_other_keys_lose_their_code():
    got = []; w = G.Watch(got.append); w._name = lambda h: 'VID_36B5&PID_2F8F' if h == 7 else 'x'
    for event in ((7, 0x1E, True), (7, SHIFT, True), (8, ALT, True), (0, ALT, False), None): w.feed(event)
    assert [e[2:] for e in got] == [('board', 0, True), ('board', SHIFT, True), ('other', ALT, True), ('program', ALT, False)]
