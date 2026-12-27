"""Tray icon for the BOOG75 edition. Closing the window hides it; effects go on.

pystray is optional. Without it closing the window quits, as in 1.17.1.
"""
import logging
import os
from pathlib import Path
import sys
import threading

if os.name == 'nt':
    import winreg
else:
    winreg = None

log = logging.getLogger('aether.tray')
ROOT = Path(__file__).resolve().parent
APP = 'Aether HE · BOOG75'
AUTOSTART_FLAG = '--autostart'
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
RUN_NAME = 'AetherHE-BOOG75'

TEXT = {
    'ru': dict(open='Открыть Aether', autostart='Запускать вместе с Windows', exit='Выход'),
    'en': dict(open='Open Aether', autostart='Start with Windows', exit='Exit'),
}
STATE = {
    'ru': dict(off='Эффекты выключены', asleep='Свет спит', starting='Запуск…', running='Работает', settings='Пауза: настройки',
               yielded='Пауза: свет у клавиатуры', offline='Клавиатура не найдена',
               update='Идёт обновление прошивки', prepared='Обмен приостановлен для обновления прошивки',
               reconnecting='Переподключение…', waiting='Нужна настройка в клавиатуре', halted='Остановлено'),
    'en': dict(off='Effects are off', asleep='Light is asleep', starting='Starting…', running='Running', settings='Paused: settings',
               yielded='Paused: keyboard owns the light', offline='Keyboard not found',
               update='A firmware update is running', prepared='The keyboard is let go for an update',
               reconnecting='Reconnecting…', waiting='A keyboard setting is needed', halted='Stopped'),
}


# ---- start with Windows ---------------------------------------------------
def autostart_command():
    if getattr(sys, 'frozen', False):
        return f'"{sys.executable}" {AUTOSTART_FLAG}'
    exe = Path(sys.executable)
    windowless = exe.with_name('pythonw.exe')
    return f'"{windowless if windowless.exists() else exe}" "{ROOT / "boog75_web.py"}" {AUTOSTART_FLAG}'


def get_autostart():
    if os.name != 'nt':
        return dict(supported=False, enabled=False)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            value, _ = winreg.QueryValueEx(k, RUN_NAME)
        # An entry left by another folder would start the wrong copy.
        return dict(supported=True, enabled=value == autostart_command())
    except FileNotFoundError:
        return dict(supported=True, enabled=False)


def set_autostart(on):
    if os.name != 'nt':
        raise OSError('Start with Windows is only available on Windows')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if on:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass
    return get_autostart()


def _icon_class(pystray):
    if os.name != 'nt':
        return pystray.Icon
    from pystray._util import win32
    from ctypes import windll

    class AetherIcon(pystray.Icon):
        def _assert_icon_handle(self):
            if self._icon_handle:
                return
            try:
                # Same lifetime as the native pystray handle. No temporary ICO.
                self._icon_handle = win32.LoadImage(
                    None, str(ROOT / 'ui/assets/logo.ico'), win32.IMAGE_ICON,
                    windll.user32.GetSystemMetrics(49),  # SM_CXSMICON
                    windll.user32.GetSystemMetrics(50),  # SM_CYSMICON
                    win32.LR_LOADFROMFILE)
                if self._icon_handle:
                    return
            except OSError:
                log.warning('Cannot load tray ICO. Falling back to PNG.', exc_info=True)
            super()._assert_icon_handle()
    return AetherIcon


def _load():
    try:
        import pystray
        from PIL import Image
        return pystray, Image
    except Exception as e:
        log.info('tray unavailable: %s', e)
        return None, None


def _windows_is_shutting_down():
    if os.name != 'nt':
        return False
    import ctypes
    return bool(ctypes.windll.user32.GetSystemMetrics(0x2000))   # SM_SHUTTINGDOWN


class Tray:
    def __init__(self, light, on_exit):
        self.light, self.on_exit = light, on_exit
        self.window = self.icon = None
        self.available = False
        self._exiting = self._minimized = False
        self._lock = threading.Lock()

    def text(self, key):
        return TEXT[self.light.prefs.data['lang']][key]

    def state_text(self):
        s = self.light.status()
        return STATE[s['lang']]['asleep' if s['asleep'] else s['state']]

    def menu(self, pystray):
        # Only the program itself: nothing about the light, it is chosen in the window (the owner, 25.12.2026). Its state is the hint of the icon.
        # Windows gets the menu ready made, with its check mark: whoever changes something in it calls refresh().
        Item, Menu = pystray.MenuItem, pystray.Menu
        items = [
            Item(lambda item: self.text('open'), lambda icon=None, item=None: self.show(), default=True),
            Menu.SEPARATOR,
        ]
        if os.name == 'nt':
            items.append(Item(lambda item: self.text('autostart'), self._toggle_autostart,
                              checked=lambda item: get_autostart()['enabled']))
        items.append(Item(lambda item: self.text('exit'), lambda icon=None, item=None: self.exit()))
        return Menu(*items)

    def start(self):
        pystray, Image = _load()
        if not pystray:
            return False
        try:
            with Image.open(ROOT / 'ui/assets/logo.png') as image:
                self.icon = _icon_class(pystray)('aether-boog75', image.convert('RGBA'),
                                                 APP, self.menu(pystray))
            self.icon.run_detached()
            self.available = True
            self.light.on_change = self.refresh
        except Exception as e:
            log.warning('tray icon failed, closing the window will quit: %s', e)
        return self.available

    def refresh(self):
        icon = self.icon
        if icon is None or self._exiting:
            return
        try:
            icon.title = f'{APP}\n{self.state_text()}'
            icon.update_menu()
        except Exception:
            log.debug('tray refresh failed', exc_info=True)

    def _toggle_autostart(self, icon=None, item=None):
        try:
            set_autostart(not get_autostart()['enabled'])
        except OSError as e:
            log.warning('autostart: %s', e)
        self.refresh()

    # ---- window
    def show(self):
        if self.window is None:
            return False
        try:
            self.window.show()
            # restore() would also un-maximise, so only for a minimised window.
            if self._minimized: self.window.restore()
            return True
        except Exception as e:
            log.warning('show failed: %s', e)
            return False

    def on_minimized(self): self._minimized = True

    def on_restored(self): self._minimized = False

    def on_closing(self):
        """False cancels the close: the window hides and effects continue."""
        if self._exiting or not self.available or _windows_is_shutting_down():
            return True
        try:
            self.window.hide()
            return False
        except Exception as e:
            log.warning('hide failed, quitting: %s', e)
            return True

    def exit(self):
        with self._lock:
            if self._exiting:
                return
            self._exiting = True
        self.light.on_change = None
        try:
            self.on_exit()
        except Exception as e:
            log.warning('shutdown: %s', e)
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:
                pass
        if self.window is not None:
            try:
                self.window.destroy()
            except Exception:
                pass
