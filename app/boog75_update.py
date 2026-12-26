"""A firmware update as seen from the PC. Aether never starts one and sends nothing to the boot loader.

While the keyboard is updated it is gone and another USB device is there, the boot loader 1A81:2070.
`hid.enumerate` opens every HID device of the PC for a moment, whatever ids it is asked for (hidapi 0.16.0,
measured 24.12.2026), so it would touch the loader too. What is connected is therefore asked from the
Plug and Play manager of Windows, which answers from its own list and opens nothing.

`Updates.why()` stands before every way to the keyboard: `Boog75Driver.connect` asks it first.
"""
import logging
import os
import threading
import time

log = logging.getLogger('aether.boog75.update')
KEYBOARD, LOADER = 'USB\\VID_36B5&PID_2F8F', 'USB\\VID_1A81&PID_2070'
TEXT = dict(missing='Expected exactly one BOOG75 vendor interface',
            update='The keyboard is being updated: its boot loader is connected. Aether waits and touches nothing.',
            prepared='Aether has let the keyboard go for a firmware update. Press Continue on the firmware screen to use it again.')


class KeyboardAway(IOError):
    """Nothing was opened or sent. `why`: missing, update or prepared."""
    kind = 'offline'

    def __init__(self, why):
        super().__init__(TEXT[why])
        self.why = why


def usb_ids():
    """Names of the USB devices that are connected now, in capitals. None if Windows does not tell."""
    if os.name != 'nt':
        return None
    try:
        import ctypes as C
        from ctypes import wintypes as W
        cm = C.WinDLL('cfgmgr32')
        cm.CM_Get_Device_ID_List_SizeW.argtypes = [C.POINTER(W.ULONG), W.LPCWSTR, W.ULONG]
        cm.CM_Get_Device_ID_ListW.argtypes = [W.LPCWSTR, C.c_void_p, W.ULONG, W.ULONG]
        how = 0x1 | 0x100                   # FILTER_ENUMERATOR | FILTER_PRESENT
        for _ in range(4):                  # the list may grow between the two calls
            size = W.ULONG(0)
            if cm.CM_Get_Device_ID_List_SizeW(C.byref(size), 'USB', how):
                return None
            text = C.create_unicode_buffer(size.value + 64)
            code = cm.CM_Get_Device_ID_ListW('USB', text, len(text), how)
            if not code:
                return [s.upper() for s in text[:].split('\0') if s]
            if code != 0x1A:                # CR_BUFFER_SMALL
                return None
    except (OSError, AttributeError) as e:
        log.debug('Plug and Play list: %s', e)
    return None


def stay_awake(on):
    """No sleep by itself while `on`. Windows keeps it for the calling thread and forgets it when the thread ends."""
    if os.name == 'nt':
        import ctypes as C
        k = C.WinDLL('kernel32')
        k.SetThreadExecutionState.argtypes, k.SetThreadExecutionState.restype = [C.c_uint], C.c_uint
        k.SetThreadExecutionState(0x80000000 | bool(on))        # ES_CONTINUOUS, ES_SYSTEM_REQUIRED


class Updates:
    LOOK_S = 1.0            # between two looks
    SETTLE_S = 3.0          # the keyboard has to be back this long before it is touched
    GONE_S = 30.0           # loader gone, keyboard not there yet: this long it still counts as an update
    STUCK_S = 600.0         # the loader is there longer than an update takes
    AWAKE_S = 3600.0        # the PC is not kept awake forever

    def __init__(self, ids=None, clock=time.monotonic, awake=stay_awake):
        self.ids, self.clock, self.awake = ids, clock, awake
        self.on_change = self.on_done = None        # called without the lock: on_change(why), on_done()
        self.held = False                           # the person let the keyboard go for an update
        self.seen = None                            # is the keyboard connected, None if Windows does not tell
        self._loader = self._gone = self._back = None       # since when: loader there, loader gone again, keyboard back
        self._why, self._since = None, clock()
        self._began = None                          # start of this update, for AWAKE_S
        self.times = 0                              # updates that ended while the program runs: a window that was hidden meanwhile did not see them
        self._lock = threading.Lock()               # taken last, never while waiting for the keyboard
        self._quit, self._thread = threading.Event(), None

    # -- any thread
    def why(self):
        """Why the keyboard must not be touched now: missing, update, prepared. None if it may be."""
        return self.step()

    def present(self):
        """True, False, or None if Windows does not tell. A keyboard that must be left alone counts as absent."""
        why = self.step()
        return False if why else self.seen

    def hold(self):
        with self._lock:
            self.held, self._began = True, self.clock()
        log.info('the keyboard is let go for an update')
        self.step()

    def release(self):
        with self._lock:
            self.held = False
        log.info('the keyboard may be used again')
        self.step()

    def status(self):
        with self._lock:
            state = self._why if self._why != 'missing' else None
            now = self.clock()
            return dict(state=state, seconds=int(now - self._since), held=self.held, seen=self.seen,
                        loader=self._loader is not None, times=self.times, stuck=self._loader is not None and now - self._loader >= self.STUCK_S)

    def step(self):
        """Look once. Returns why()."""
        with self._lock:
            before, done, now = self._why, False, self.clock()
            names = self.ids() if self.ids else None
            if names is not None:
                self.seen = any(n.startswith(KEYBOARD) for n in names)
                done = self._follow(any(n.startswith(LOADER) for n in names), now)
            if self._loader is not None or self._gone is not None and (self.seen or now - self._gone < self.GONE_S):
                why = 'update'
            elif self.held:
                why = 'prepared'
            else:
                why = 'missing' if self.seen is False else None
            if why != before:
                self._why, self._since = why, now
        if why != before and self.on_change:
            self.on_change(why)
        if done and self.on_done:
            self.on_done()
        return why

    def _follow(self, loader, now):
        """True once, when the keyboard is back from its boot loader."""
        if loader:
            if self._loader is None:
                self._loader = now
                self._began = now if self._began is None else self._began
                log.info('boot loader connected, an update is running')
            self._gone = self._back = None
            return False
        if self._loader is not None:
            log.info('boot loader gone after %.0f s', now - self._loader)
            self._loader, self._gone, self._back = None, now, None
        if self._gone is None:
            return False
        if not self.seen:
            self._back = None
            return False
        if self._back is None:
            self._back = now
        if now - self._back < self.SETTLE_S:
            return False
        self._gone = self._back = self._began = None
        self.held = False
        self.times += 1
        log.info('the keyboard is back after an update')
        return True

    def busy(self):
        """An update is prepared or running, so the PC should not fall asleep by itself."""
        with self._lock:
            on = self.held or self._loader is not None or self._gone is not None and self._why == 'update'
            if not on:
                self._began = None
            return on and self._began is not None and self.clock() - self._began < self.AWAKE_S

    # -- the watching thread of the real program
    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name='boog75-update', daemon=True)
            self._thread.start()

    def stop(self):
        self._quit.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(3)

    def _run(self):
        awake = False
        try:
            while not self._quit.is_set():
                try:
                    self.step()
                    if self.busy() != awake:
                        awake = not awake
                        self.awake(awake)
                        log.info('the PC %s fall asleep by itself', 'must not' if awake else 'may again')
                except Exception:
                    log.exception('looking for an update')
                self._quit.wait(self.LOOK_S)
        finally:
            if awake:
                self.awake(False)
