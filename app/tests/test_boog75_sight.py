"""boog75_sight.py without Windows: what the browser is told in which state of the window, and that an error costs nothing.
The real window: tests/boog75_sight_window.py."""
from types import SimpleNamespace

import pytest

import boog75_sight as S


class Event:
    def __init__(self): self.calls = []

    def __iadd__(self, f): self.calls.append(f); return self

    def __call__(self):
        for f in self.calls: f(None, None)


@pytest.fixture
def rig(monkeypatch):
    told, low, said = [], [], []

    class Controller:
        def __setattr__(self, name, value): told.append((name, value))
    core = SimpleNamespace(ExecuteScriptAsync=said.append)
    view = SimpleNamespace(CoreWebView2=None, CoreWebView2InitializationCompleted=Event(), NavigationCompleted=Event())
    form = SimpleNamespace(browser=SimpleNamespace(webview=view), Visible=False, WindowState='Normal', IsDisposed=False, Disposing=False,
                           VisibleChanged=Event(), SizeChanged=Event(), Activated=Event(), Deactivate=Event())
    window = SimpleNamespace(native=form, events=SimpleNamespace(before_show=Event()))
    monkeypatch.setattr(S, 'controller', lambda v: Controller())
    monkeypatch.setattr(S, 'memory', lambda c, on: low.append(on))
    s = S.Sight(window)
    window.events.before_show.calls[0]()
    return SimpleNamespace(s=s, form=form, view=view, core=core, told=told, low=low, said=said)


def ready(rig): rig.view.CoreWebView2 = rig.core; rig.view.CoreWebView2InitializationCompleted()


def test_started_in_the_tray_then_opened_minimised_and_closed(rig):
    f = rig.form
    f.VisibleChanged(); assert rig.told == [] and rig.s.seen is None             # the browser is not there yet
    ready(rig); assert rig.told == [('IsVisible', False)] and rig.low == [True]
    f.Visible = True; f.VisibleChanged(); assert rig.told[-1] == ('IsVisible', True) and rig.low[-1] is False
    f.SizeChanged(); f.SizeChanged(); assert len(rig.told) == 2                  # sizes change all the time, the browser is told only news
    f.WindowState = 'Minimized'; f.SizeChanged(); assert rig.told[-1] == ('IsVisible', False)
    f.WindowState = 'Normal'; f.SizeChanged(); f.Visible = False; f.VisibleChanged()
    assert [v for _, v in rig.told] == [False, True, False, True, False] and rig.low == [True, False, True, False, True]


def test_the_page_hears_whether_the_window_is_in_front(rig):
    rig.form.Activated(); assert rig.said == [] and rig.s.front                   # nobody to tell yet
    ready(rig); rig.view.NavigationCompleted(); assert rig.said == ['window.aetherInFront=true']
    rig.form.Deactivate(); rig.view.NavigationCompleted(); assert rig.said[1:] == ['window.aetherInFront=false'] * 2


def test_an_error_leaves_the_window_as_it_was_and_is_written_once(rig, monkeypatch, caplog):
    def broken(*_): raise AttributeError('no such thing in this WebView2')
    monkeypatch.setattr(S, 'memory', broken); rig.form.Visible = True; ready(rig)
    assert rig.told == [('IsVisible', True)] and rig.s.seen is True               # memory is an extra, the rest goes on
    monkeypatch.setattr(S, 'controller', broken)
    for shown in (False, True, False): rig.form.Visible = shown; rig.form.VisibleChanged()
    assert rig.s.seen is True and len(rig.told) == 1 and len([r for r in caplog.records if r.name == 'aether.boog75.sight']) == 2


def test_a_window_that_is_closing_is_left_alone(rig):
    ready(rig); n = len(rig.told); rig.form.Visible = True; rig.form.IsDisposed = True
    rig.form.VisibleChanged(); rig.form.Deactivate(); assert len(rig.told) == n and rig.said == []
