"""Which BOOG75 key was pressed, for reactive effects and light sleep. No USB traffic.

Windows Raw Input delivers a copy of each key event together with its device.
Unlike a keyboard hook it is not in the path of the input, so it cannot delay
or lose a key. Events of other keyboards are dropped. Only the position of the
key is passed on. Nothing is stored, logged or sent anywhere.

Windows reports what the key types, so this is the usual place of that symbol, or OTHER + its code (boog75_codes.py)
for a symbol that has no key on this board, like Print Screen.
`sources` in boog75_light.py finds the keys it is assigned to. Fn is handled inside the keyboard and never arrives.
"""
import ctypes as C
import json
import logging
import os
from pathlib import Path
import struct
import threading
import time

from boog75_codes import CODE

log = logging.getLogger('aether.keys')
DEVICE = 'VID_36B5&PID_2F8F'
OTHER = 256

_ROWS = {   # first scan code of a run -> W3C codes of the layout file
    0x01: 'Escape Digit1 Digit2 Digit3 Digit4 Digit5 Digit6 Digit7 Digit8 Digit9 Digit0 Minus Equal Backspace',
    0x0F: 'Tab KeyQ KeyW KeyE KeyR KeyT KeyY KeyU KeyI KeyO KeyP BracketLeft BracketRight Enter ControlLeft',
    0x1E: 'KeyA KeyS KeyD KeyF KeyG KeyH KeyJ KeyK KeyL Semicolon Quote Backquote ShiftLeft Backslash',
    0x2C: 'KeyZ KeyX KeyC KeyV KeyB KeyN KeyM Comma Period Slash ShiftRight',
    0x38: 'AltLeft Space CapsLock F1 F2 F3 F4 F5 F6 F7 F8 F9 F10',
    0x57: 'F11 F12', 0x64: 'F13',
    0xE047: 'Home ArrowUp PageUp', 0xE050: 'ArrowDown PageDown', 0xE053: 'Delete',
    0xE04B: 'ArrowLeft', 0xE04D: 'ArrowRight', 0xE038: 'AltRight', 0xE05B: 'MetaLeft'}
SCAN = {first + i: code for first, codes in _ROWS.items() for i, code in enumerate(codes.split())}


def positions():
    """Scan code (0xE0xx for extended keys) -> physical key index."""
    keys = json.loads((Path(__file__).resolve().parent / 'ui/layouts/boog75.json').read_text(encoding='utf-8'))['keys']
    index = {k['code']: int(k['index']) for k in keys}
    return {scan: index[code] for scan, code in SCAN.items() if code in index}


def parse(raw):
    """(device handle, scan code, pressed) of a 64-bit RAWINPUT block, or None."""
    if len(raw) < 40 or struct.unpack_from('<I', raw)[0] != 1:      # RIM_TYPEKEYBOARD
        return None
    device, = struct.unpack_from('<Q', raw, 8)
    make, flags = struct.unpack_from('<HH', raw, 24)
    if flags & 4 or not 0 < make < 0x80:                            # E1 is Pause only
        return None
    return device, make | (0xE000 if flags & 2 else 0), not flags & 1


class KeyWatch:
    """Calls on_press(index) once per physical press while started."""
    HELD_S = 60         # a key held longer is taken for a release that was missed, e.g. after Win+L
    LOOK_MS = 250       # how often a held key asks whether the lock screen has come
    REPEAT_S = 2        # Windows repeats a held key at least once a second. After a longer gap it is a new press
    REST_S, CAREFUL_S = 14.1, 4.2   # IDLE and HOLD of patch134.py, 7350 and 2200 turns of 1.92 ms, measured on the keyboard 23.12.2026 with R135

    def __init__(self, on_press, device=DEVICE, clock=time.monotonic, on_release=None):
        self.on_press, self.device, self.clock, self.on_release = on_press, device, clock, on_release
        self.last = self._since = clock()
        self._woke = -float('inf')             # first event after a rest
        self.index = positions()
        self.known = {**{scan: OTHER + code for scan, code in CODE.items()}, **self.index}
        self.on_code = None                   # boog75_macros gets the code of every press and release while a macro needs it
        self._down, self._ours = {}, {}        # held scan code -> its last event
        self._made = False                    # the last event was a press
        self._thread = self._id = None
        self._ready = threading.Event()
        self.ok = False

    def feed(self, event):
        """Drop repeats while a key is held."""
        if event is None:
            return
        handle, scan, pressed = event
        if not self._is_ours(handle):
            return
        now = self.clock()
        if not self._down and now - self.last >= self.REST_S:
            self._woke = now
        self.last, self._made = now, pressed
        if not pressed:
            if scan in self._down and scan in self.known:
                if self.on_release:
                    self.on_release(self.known[scan])
                self._tell(scan, False)
            self._down.pop(scan, None)
        else:
            before, self._down[scan] = self._down.get(scan), self.last
            if scan in self.known and (before is None or self.last - before > self.REPEAT_S):
                self.on_press(self.known[scan])
                self._tell(scan, True)

    def let_go(self):
        """Every held key is taken for released. Windows shows no releases from the lock screen and from a UAC window."""
        for scan in list(self._down):
            self._down.pop(scan, None)
            if scan in self.known:
                if self.on_release:
                    self.on_release(self.known[scan])
                self._tell(scan, False)

    def look(self):
        """A few times a second. If D is held at Win+L, and Win and L are up before the screen is locked, nothing else tells that D
        was released: a key that waits behind another one does not repeat (owner, 26.12.2026: the cross stayed on)."""
        if self._down and self._away():
            self.let_go()

    def _away(self):
        """Is the lock screen or a UAC window in front now? Asks Windows only. False if it does not say."""
        u = self._user
        desk = u.OpenInputDesktop(0, False, 1)                      # DESKTOP_READOBJECTS
        if not desk:
            return C.get_last_error() == 5                          # not ours to open: it belongs to the system
        try:
            name, size = C.create_unicode_buffer(64), C.c_uint(0)
            if u.GetUserObjectInformationW(desk, 2, name, C.sizeof(name), C.byref(size)) and name.value.lower() != 'default':
                return True
        finally:
            u.CloseDesktop(desk)
        return self._locked()

    def _locked(self):
        """What the session says about itself, for the first moment of the lock screen."""
        text, size = C.c_void_p(), C.c_uint(0)
        if not self._wts.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 25, C.byref(text), C.byref(size)):       # this session, WTSSessionInfoEx
            return False
        try:
            level, _, _, _, flags = struct.unpack('<5i', C.string_at(text, 20)) if size.value >= 20 else (0,) * 5
            return level == 1 and flags == 0                        # WTS_SESSIONSTATE_LOCK; 1 is unlocked, -1 not known
        finally:
            self._wts.WTSFreeMemory(text)

    def _tell(self, scan, pressed):
        tell = self.on_code
        if tell is not None and scan in CODE:
            tell(CODE[scan], pressed)

    def quiet(self):
        """Seconds without any key event of this keyboard, None if not listening."""
        if not self.ok:
            return None
        since = self.clock() - self.last
        return 0.0 if self._down and since < self.HELD_S else since

    def held(self):
        """The keys that are down now, as on_press names them. The key pressed last repeats, so silence after a press means
        that its release was missed, e.g. after Win+L or in a UAC window. Then nothing is taken for held."""
        if self.clock() - self.last > (self.REPEAT_S if self._made else self.HELD_S):
            return []
        return [self.known[scan] for scan in list(self._down) if scan in self.known]

    def careful(self):
        """Does firmware R134 or newer ask for about 0.2 mm at the first press now? After 14 s without a key, and 4 s after the next one.
        None if not known: not listening, or not long enough. The keyboard counts by itself, so this is right to about a second."""
        quiet = self.quiet()
        if quiet is None:
            return None
        if quiet >= self.REST_S:
            return True
        now = self.clock()
        if now - self._woke < self.CAREFUL_S:
            return True
        return False if now - self._since >= self.REST_S + self.CAREFUL_S else None

    def _is_ours(self, handle):
        if handle not in self._ours:
            # Handles change after replugging. Keep the cache small.
            if len(self._ours) > 64:
                self._ours.clear()
            self._ours[handle] = self.device in self._name(handle).upper()
        return self._ours[handle]

    def _name(self, handle):
        if not handle:                                              # injected by software
            return ''
        size = C.c_uint(0)
        self._user.GetRawInputDeviceInfoW(handle, 0x20000007, None, C.byref(size))
        text = C.create_unicode_buffer(size.value + 1)
        self._user.GetRawInputDeviceInfoW(handle, 0x20000007, text, C.byref(size))
        return text.value

    def start(self):
        """True when listening."""
        if self._thread is not None:
            return self.ok
        if os.name != 'nt' or C.sizeof(C.c_void_p) != 8:
            return False
        self._ready.clear()
        self.last = self._since = self.clock()
        self._woke = -float('inf')
        self._thread = threading.Thread(target=self._run, name='boog75-keys', daemon=True)
        self._thread.start()
        self._ready.wait(3)
        return self.ok

    def stop(self):
        t, self._thread = self._thread, None
        if t is None:
            return
        if self.ok:
            self._user.PostThreadMessageW(self._id, 0x12, 0, 0)     # WM_QUIT
        t.join(3)
        self.ok = False
        self._down.clear()
        self._ours.clear()

    def _ask(self, u):
        """The calls of _away()."""
        from ctypes import wintypes as W
        u.SetTimer.argtypes = [W.HWND, C.c_size_t, W.UINT, C.c_void_p]
        u.SetTimer.restype = C.c_size_t
        u.OpenInputDesktop.argtypes = [W.DWORD, W.BOOL, W.DWORD]
        u.OpenInputDesktop.restype = W.HANDLE
        u.CloseDesktop.argtypes = [W.HANDLE]
        u.GetUserObjectInformationW.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.POINTER(W.UINT)]
        self._wts = C.WinDLL('wtsapi32')
        self._wts.WTSQuerySessionInformationW.argtypes = [W.HANDLE, W.DWORD, C.c_int, C.POINTER(C.c_void_p), C.POINTER(W.UINT)]
        self._wts.WTSFreeMemory.argtypes = [C.c_void_p]

    def _run(self):
        try:
            self._listen()
        except Exception as e:
            log.warning('key events are unavailable: %s', e)
        finally:
            self.ok = False
            self._ready.set()

    def _listen(self):
        from ctypes import wintypes as W

        class Device(C.Structure):
            _fields_ = [('page', W.USHORT), ('usage', W.USHORT), ('flags', W.DWORD), ('target', W.HWND)]
        # Own WinDLL object: argtypes must not affect other modules.
        u = self._user = C.WinDLL('user32', use_last_error=True)
        k = C.WinDLL('kernel32', use_last_error=True)
        self._ask(u)
        u.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, C.c_int, C.c_int, C.c_int, C.c_int,
                                      W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
        u.CreateWindowExW.restype = W.HWND
        u.DestroyWindow.argtypes = [W.HWND]
        u.RegisterRawInputDevices.argtypes = [C.POINTER(Device), W.UINT, W.UINT]
        u.GetRawInputData.argtypes = [W.HANDLE, W.UINT, C.c_void_p, C.POINTER(W.UINT), W.UINT]
        u.GetRawInputDeviceInfoW.argtypes = [W.HANDLE, W.UINT, C.c_void_p, C.POINTER(W.UINT)]
        u.GetMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT]
        u.DispatchMessageW.argtypes = [C.POINTER(W.MSG)]
        u.DispatchMessageW.restype = C.c_ssize_t
        u.PostThreadMessageW.argtypes = [W.DWORD, W.UINT, W.WPARAM, W.LPARAM]
        window = u.CreateWindowExW(0, 'STATIC', 'Aether BOOG75 keys', 0, 0, 0, 0, 0, W.HWND(-3), None, None, None)
        if not window:
            raise C.WinError(C.get_last_error())
        u.SetTimer(window, 1, self.LOOK_MS, None)
        try:
            # Keyboards, also while another window is in front (RIDEV_INPUTSINK).
            wanted = Device(1, 6, 0x100, window)
            if not u.RegisterRawInputDevices(C.byref(wanted), 1, C.sizeof(Device)):
                raise C.WinError(C.get_last_error())
            self._id = k.GetCurrentThreadId()
            self.ok = True
            self._ready.set()
            message, block = W.MSG(), C.create_string_buffer(256)
            while u.GetMessageW(C.byref(message), None, 0, 0) > 0:
                if message.message == 0xFF:                         # WM_INPUT
                    size = W.UINT(len(block))
                    got = u.GetRawInputData(message.lParam, 0x10000003, block, C.byref(size), 24)
                    if 0 < got <= len(block):
                        self.feed(parse(block.raw[:got]))
                elif message.message == 0x113:                      # WM_TIMER
                    self.look()
                u.DispatchMessageW(C.byref(message))
            gone = Device(1, 6, 1, None)                            # RIDEV_REMOVE
            u.RegisterRawInputDevices(C.byref(gone), 1, C.sizeof(Device))
        finally:
            u.DestroyWindow(window)
