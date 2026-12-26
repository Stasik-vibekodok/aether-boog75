"""Numbers of the typing field, lonely presses, and one Aether per PC. Never hardware, no real key is listened to."""
import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
import pytest
import boog75_lonely as Q
import boog75_once as O
import boog75_typing as Y
from boog75_web import Boog75Api
from test_boog75_light import rig as lamp  # noqa: F401  a fixture
from test_boog75_points import rig  # noqa: F401  a fixture

KEYS = {'A': 45, 'S': 46}


# ---- typing
def numbers(**k): return {**dict.fromkeys(Y.FIELDS, 0), **k}


def test_numbers_are_kept_for_every_firmware(tmp_path):
    t = Y.Typing(tmp_path / 't.json'); t.add('R137', numbers(chars=120, extra=2, after=1)); t.add('R137', numbers(chars=80, twice=1)); t.add('R136', numbers(chars=10, wrong=1))
    t = Y.Typing(tmp_path / 't.json'); a, b = t.status('R137')['rows']
    assert (a['name'], a['chars'], a['extra'], a['twice'], a['after'], b['name'], b['wrong']) == ('R137', 200, 2, 1, 1, 'R136', 1) and a['since']
    assert [r['name'] for r in t.status('R136')['rows']] == ['R136', 'R137'] and t.status('R135')['name'] == 'R135'
    text = (tmp_path / 't.json').read_text(encoding='utf-8'); d = json.loads(text)
    assert set(d) == {'schema', 'by'} and all(set(r) == {*Y.FIELDS, 'since'} and all(type(r[f]) is int for f in Y.FIELDS) for r in d['by'].values()), 'numbers only'
    t.clear('R136'); assert [r['name'] for r in t.status('R137')['rows']] == ['R137']; t.clear(None); assert Y.Typing(tmp_path / 't.json').status('R137')['rows'] == []


@pytest.mark.parametrize('bad', [None, [], {}, {'chars': 1}, {**numbers(), 'text': 'secret'}, numbers(chars=-1), numbers(chars=1.5), numbers(chars=True), numbers(chars=10**9), numbers(chars='abc')])
def test_only_numbers_are_taken(tmp_path, bad):
    t = Y.Typing(tmp_path / 't.json')
    with pytest.raises(ValueError): t.add('R137', bad)
    t.add('R137', numbers()); assert not (tmp_path / 't.json').exists()


@pytest.mark.parametrize('text', ['', '[]', '{}', '{"by": 5}', '{"by": {"R137": {"chars": "x"}}}', '{"by": {"R137": 5}}'])
def test_damaged_numbers_are_as_none(tmp_path, text):
    (tmp_path / 't.json').write_text(text); assert Y.Typing(tmp_path / 't.json').status('R137')['rows'] == []


def test_the_page_adds_and_clears(rig, tmp_path):
    a = rig.api; a._typing = Y.Typing(tmp_path / 't.json'); n = len(rig.dev.writes)
    assert a.typing_add(numbers(chars=5))['typing']['rows'][0]['chars'] == 5 and a.typing_stats()['typing']['name'] == a._firmware.name
    assert not a.typing_add({'text': 'abc'})['ok'] and not a.typing_clear('R1')['ok'] and a.typing_clear(a._firmware.name)['typing']['rows'] == [] and len(rig.dev.writes) == n


# ---- lonely presses
class Desk:
    """Keys, time and a timer in the hands of the test."""
    def __init__(self, path):
        self.t, self.timers, self.wanted = 1000., [], []
        self.light = SimpleNamespace(watcher=None, _listen=lambda on, who: self.wanted.append((on, who)) or True); self.path = path
        self.q = self.new()
    def new(self): return Q.Lonely(self.light, self.path, lambda: self.t, lambda: datetime(2026, 12, 24, 12) + timedelta(seconds=self.t - 1000), self.timer)
    def timer(self, seconds, work):
        x = SimpleNamespace(at=self.t + seconds, work=work, off=False, start=lambda: None); x.cancel = lambda: setattr(x, 'off', True); self.timers.append(x); return x
    def wait(self, s):
        self.t += s
        for x in [x for x in self.timers if not x.off and x.at <= self.t]: x.off = True; x.work()
    def tap(self, key, held=.05): self.light.watcher(True, key); self.wait(held); self.light.watcher(False, key)
    def saved(self): return [k for k, _ in json.loads(self.path.read_text(encoding='utf-8'))['list']] if self.path.exists() else []


@pytest.fixture
def desk(tmp_path): d = Desk(tmp_path / 'lonely.json'); d.q.start(); return d


def test_a_lonely_press_is_written_down(desk):
    desk.wait(301); desk.tap(45); assert desk.saved() == []
    desk.wait(59); assert desk.q.status()['list'] == []; desk.wait(2.5); assert desk.saved() == [45]
    s = desk.q.status(); assert s == dict(on=True, listening=True, list=[dict(key=45, at='2026-12-24T12:05:01')], most=50)
    assert set(json.loads(desk.path.read_text(encoding='utf-8'))) == {'schema', 'on', 'list'} and desk.new().status()['list'] == s['list']


def test_what_is_not_alone_leaves_no_trace(desk):
    desk.wait(299); desk.tap(45); desk.wait(100)                            # not quiet long enough before
    desk.wait(301); desk.tap(45); desk.wait(30); desk.tap(46); desk.wait(100)   # typing went on
    desk.wait(301); desk.tap(45, 1.2); desk.wait(100)                       # held, so a finger was there
    desk.wait(301); desk.light.watcher(True, 45); desk.light.watcher(True, 46); desk.light.watcher(False, 45); desk.light.watcher(False, 46); desk.wait(100)
    desk.wait(301); desk.light.watcher(True, 45); desk.wait(400)            # its release got lost
    assert desk.saved() == [] and not desk.path.exists(), 'no other press is written anywhere'


@pytest.mark.parametrize('key', sorted(Q.NOT_COUNTED))
def test_keys_people_press_alone_are_not_counted(desk, key):
    desk.wait(301); desk.tap(key); desk.wait(100); assert not desk.path.exists()
    desk.wait(301); desk.tap(45); desk.wait(100); assert desk.saved() == [45]


def test_the_silence_before_the_start_does_not_count(desk):
    desk.wait(100); desk.tap(45); desk.wait(100); assert desk.saved() == []


def test_the_last_fifty(desk):
    for n in range(53): desk.wait(301); desk.tap(1 + n % 50); desk.wait(62)
    assert len(desk.saved()) == 50 and desk.saved()[-1] == 3 and desk.q.status()['list'][0]['key'] == 3; desk.q.clear(); assert desk.saved() == [] and desk.q.status()['list'] == []


def test_off_means_that_nobody_listens(desk):
    desk.wait(301); desk.tap(45); desk.q.set(False); assert desk.light.watcher is None and desk.wanted[-1] == (False, 'lonely') and desk.saved() == [] and not desk.q.status()['listening']
    again = desk.new(); assert not again.on; again.start(); assert desk.light.watcher is None
    again.set(True); assert desk.light.watcher and desk.new().on and all(x.off for x in desk.timers)


@pytest.mark.parametrize('text', ['', '[]', '{"on": false}', '{"on": true, "list": [[1]]}', '{"on": true, "list": 5}'])
def test_a_damaged_list(tmp_path, text): p = tmp_path / 'l.json'; p.write_text(text); assert Q.Lonely(None, p).list == []


def test_the_service_listens_for_it_beside_the_effects(lamp, tmp_path):
    s, on = lamp.s, []; s.keys = SimpleNamespace(start=lambda: on.append(1) or True, stop=lambda: on.append(0))
    q = Q.Lonely(s, tmp_path / 'l.json'); q.start(); got = []; s.watcher = lambda *a: got.append(a); assert on == [1] and q.listening
    s._listen(True); s._listen(False); assert 0 not in on, 'an effect that ends does not end this'
    s._pressed(45); s._released(45); assert got == [(True, 45), (False, 45)]; q.stop(); assert on[-1] == 0 and s.watcher is None


# ---- one program per PC
def test_one_aether_per_pc(monkeypatch):
    monkeypatch.setattr(O.os, 'name', 'nt'); closed = []; world = {}
    def mutex(name, code=None): h = len(world) + len(closed) + 1; new = name not in world.values(); world[h] = name; return h, 0 if new else 183
    def close(h): closed.append(h); del world[h]
    a, b = O.OnePerPc(mutex=mutex, close=close), O.OnePerPc(mutex=mutex, close=close)
    assert O.NAME == 'Global\\AetherHE.BOOG75.Instance' and a.acquire() and not b.acquire() and len(world) == 1
    a.release(); assert b.acquire(); b.release(); b.release(); assert not world
    assert not O.OnePerPc(mutex=lambda n: (None, 5), close=close).acquire(), 'it belongs to another Windows user'
    assert O.OnePerPc(mutex=lambda n: (None, 8), close=close).acquire() and O.OnePerPc(mutex=lambda n: 1/0, close=close).acquire(), 'cannot tell: start'


@pytest.mark.skipif(O.os.name != 'nt', reason='Windows only')
def test_the_real_mutex_of_windows():
    name = f'Global\\AetherHE.BOOG75.Test.{O.os.getpid()}'; a, b = O.OnePerPc(name), O.OnePerPc(name)      # its own name, a running Aether is not touched
    assert a.acquire() and not b.acquire(); a.release(); assert b.acquire(); b.release()


def test_the_message_is_in_the_language_of_the_window(monkeypatch, tmp_path):
    import boog75_light as L, single_instance
    monkeypatch.setattr(L, 'default_folder', lambda: tmp_path); shown = []; monkeypatch.setattr(single_instance, '_message_box', lambda *a: shown.append(a[1]))
    O.OnePerPc().tell(); (tmp_path / 'effects.json').write_text('{"lang": "en"}'); O.OnePerPc().tell()
    assert 'другом сеансе Windows' in shown[0] and 'another Windows session' in shown[1]


def test_a_program_in_another_session_ends_this_one(monkeypatch):
    import boog75_web as W, single_instance
    told, inst = [], SimpleNamespace(acquire=lambda: True, release=lambda: told.append('released'))
    monkeypatch.setattr(W.os, 'name', 'nt'); monkeypatch.setattr(W, '_start_log', lambda: None); monkeypatch.setattr(W.sys, 'argv', ['boog75_web.py'])
    monkeypatch.setitem(W.sys.modules, 'webview', SimpleNamespace(create_window=lambda *a, **k: 1/0))
    for n in ('MUTEX_NAME', 'EVENT_NAME', 'ACK_NAME'): monkeypatch.setattr(single_instance, n, '')
    monkeypatch.setattr(single_instance, 'SingleInstance', lambda: inst); monkeypatch.setattr(W, 'OnePerPc', lambda: SimpleNamespace(acquire=lambda: False, tell=lambda: told.append('told')))
    monkeypatch.setattr(W, 'Boog75Api', lambda: 1/0); W.main(); assert told == ['released', 'told']


def test_the_window_knows_the_same_pulling_keys_as_the_firmware():
    """The mark "!" and "extra right after a key beside it" use the list of patch127.py."""
    import ast, re
    root = Path(__file__).resolve().parents[2]
    pulls = ast.literal_eval(re.search(r'const BOOG75_PULLS=(\[.*\]);', (root / 'app/ui/runtime_src/src/app.jsx').read_text(encoding='utf-8')).group(1))
    assert [(n, tuple(o)) for n, o in pulls] == list(((45, (-1, 1, 14, 15)), (60, (-1, 1, 13, 14)), (81, (-1, 1, *range(8, 14)))))
