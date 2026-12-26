"""Tells the browser inside the window whether anybody can see it.

pywebview hides only the form around the browser. The browser is not told: in the tray it went on drawing, and the page
answered document.hidden = false (evidence/2026-12-26-scripts/hidden_page.py). Here it is told. Hidden or minimised, it
draws nothing, may give memory back, and everything in the page that looks at document.hidden rests. Effects, macros and
own points do not live in the page and go on.

The page cannot tell either whether its window is in front, document.hasFocus() is always true there. It gets the answer
as window.aetherInFront and stops the lights behind the window by it, see boog75-backdrop.jsx.

All of it runs in events of the form, on the thread of the window. If another version of pywebview or WebView2 lacks
something, the window works as it did before.
"""
import logging

log = logging.getLogger('aether.boog75.sight')


def controller(view):
    """The CoreWebView2Controller of the WinForms control, which keeps it to itself. None until the browser is there."""
    from System.Reflection import BindingFlags
    for f in view.GetType().GetFields(BindingFlags.Instance | BindingFlags.NonPublic):
        if f.FieldType.Name == 'CoreWebView2Controller':
            return f.GetValue(view)
    raise AttributeError('CoreWebView2Controller')


def memory(core, low):
    from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as Level
    core.MemoryUsageTargetLevel = Level.Low if low else Level.Normal


class Sight:
    def __init__(self, window):
        self._window = window
        self._form = self._view = None
        self.seen = None                    # what the browser was told last
        self.front = False
        self._complained = set()
        window.events.before_show += self._attach

    def _attach(self):
        self._try('events', self._listen)

    def _listen(self):
        form = self._window.native
        self._form, self._view = form, form.browser.webview
        form.VisibleChanged += self._look
        form.SizeChanged += self._look      # minimised and back
        form.Activated += lambda *_: self._in_front(True)
        form.Deactivate += lambda *_: self._in_front(False)
        self._view.CoreWebView2InitializationCompleted += self._look
        self._view.NavigationCompleted += lambda *_: self._in_front(self.front)     # a new page knows nothing yet

    def _try(self, what, work):
        """An error here must not cost the window. It is written once."""
        try:
            work()
        except Exception as e:
            if what not in self._complained:
                self._complained.add(what)
                log.warning('%s: %s', what, e)

    def _core(self):
        if self._form.IsDisposed or self._form.Disposing:
            return None
        return self._view.CoreWebView2

    def _look(self, *_):
        self._try('visible', self._tell)

    def _tell(self):
        core = self._core()
        if core is None:
            return
        seen = bool(self._form.Visible) and str(self._form.WindowState) != 'Minimized'
        if seen == self.seen:
            return
        controller(self._view).IsVisible = seen
        self.seen = seen
        self._try('memory', lambda: memory(core, not seen))

    def _in_front(self, front):
        self.front = front

        def say():
            core = self._core()
            if core is not None:
                core.ExecuteScriptAsync(f'window.aetherInFront={"true" if front else "false"}')
        self._try('in front', say)
