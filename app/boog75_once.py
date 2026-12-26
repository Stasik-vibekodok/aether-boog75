"""One Aether for BOOG75 on this PC, whoever started it and in whatever Windows session.

`single_instance` looks only inside one session (Local names) and brings the window to the front there. A window of
another session cannot be shown here, so a second program only says what is wrong and ends.
"""
import logging
import os

log = logging.getLogger('aether.boog75.once')
NAME = 'Global\\AetherHE.BOOG75.Instance'
TEXT = {
    'ru': 'Aether HE для BOOG75 уже запущен на этом компьютере в другом сеансе Windows (под другим пользователем или после «Сменить пользователя»).\n\n'
          'Две программы мешали бы друг другу у одной клавиатуры, поэтому эта закроется.\n\n'
          'Перейди в тот сеанс, закрой Aether через значок в трее (пункт «Выход») и запусти его здесь снова.',
    'en': 'Aether HE for BOOG75 is already running on this PC in another Windows session (another user, or after "Switch user").\n\n'
          'Two programs would disturb each other at one keyboard, so this one will close.\n\n'
          'Go to that session, close Aether with its tray icon (Exit), then start it here again.'}


def _mutex(name):
    """(handle, error code) of CreateMutexW."""
    import ctypes
    import single_instance
    k = single_instance._k32()
    handle = k.CreateMutexW(None, False, name)
    return handle, ctypes.get_last_error()


def _close(handle):
    import single_instance
    single_instance._k32().CloseHandle(handle)


class OnePerPc:
    def __init__(self, name=NAME, mutex=_mutex, close=_close):
        self.name, self._mutex, self._close, self._handle = name, mutex, close, None

    def acquire(self):
        """False if another one runs. If Windows cannot tell, the program may start."""
        if os.name != 'nt':
            return True
        try:
            handle, code = self._mutex(self.name)
        except Exception as e:
            log.warning('one per PC: %s', e)
            return True
        if handle and code != 183:          # ERROR_ALREADY_EXISTS
            self._handle = handle
            return True
        if handle:
            self._close(handle)
            return False
        # ERROR_ACCESS_DENIED: it exists and belongs to another user.
        return code != 5

    def release(self):
        handle, self._handle = self._handle, None
        if handle:
            self._close(handle)

    def tell(self):
        import single_instance
        from boog75_light import Prefs
        log.info('already running in another Windows session')
        return single_instance._message_box('Aether HE BOOG75', TEXT[Prefs().data['lang']])
