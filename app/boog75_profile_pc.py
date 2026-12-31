"""What a full profile holds besides the settings of boog75_full_profiles.py (owner, 26.12.2026): the first press points with Continuous
Rapid Trigger and "Fine tuning", the assignments that are switched off, the macros that its keys play, the light that Aether draws, and since
2.16.0 the keys of the Fn layers.

The keyboard forgets all of it without power or never had it, so none of it is in the journal of a profile switch: it is written after
the keyboard has confirmed the rest. A profile of 2.9.1 and older has no such part, then these settings stay as they are.
"""
import copy
import hashlib
import json

from boog75_bindings import PARKED, check_parked, portable  # noqa: F401  portable: for boog75_web
from boog75_layers import good_entries, rows
from boog75_light import Prefs, check_mix, check_tune, chosen, tuned
from boog75_macros import SIGNS, good_macro
from boog75_points import FN, HALF, KEYS, good_fine, valid_point

PARTS = {'points', 'off', 'macros', 'light'}                 # and 'layers', which a profile of 2.10.0 to 2.15.0 has not: then they stay as they are
LIGHT = ('enabled', 'level', 'sleep', 'speed', 'paint', 'pace', 'tune', 'mask', 'gains', 'areas', 'orbits', 'based', 'donors', 'caps')


def plain(doc):
    """As it comes back from a file."""
    return json.loads(json.dumps(doc))


# ---- one part after another
def good_points(d):
    if d is None:                           # that keyboard had a firmware without them
        return None
    if not isinstance(d, dict) or set(d) != {'values', 'usual', 'fine'}:
        raise ValueError('Invalid first press points')
    v, usual = d['values'], d['usual']
    if (not isinstance(v, list) or len(v) != KEYS or v[FN] or not all(valid_point(x) or type(x) is int and x == HALF for x in v)
            or not isinstance(usual, list) or any(type(k) is not int or not 0 <= k < KEYS or k == FN for k in usual) or len(set(usual)) != len(usual)):
        raise ValueError('Invalid first press points')
    return dict(values=list(v), usual=sorted(usual), fine=good_fine(d['fine']))


def points_now(points):
    """Of a boog75_points.Points that has been read."""
    if points.state != 'ready':
        return None
    r = points._result([])
    return good_points(dict(values=r['values'], usual=r['crt']['off'], fine=r['fine']))


def good_macros(d):
    if not isinstance(d, list) or len(d) > len(SIGNS):
        raise ValueError('Invalid macros')
    out = [dict(sign=m['sign'], **good_macro({k: v for k, v in m.items() if k != 'sign'})) for m in d if isinstance(m, dict) and m.get('sign') in SIGNS]
    if len(out) != len(d) or len({m['sign'] for m in out}) != len(out):
        raise ValueError('Invalid macros')
    return out


def light_now(data):
    return plain(dict(scenes=chosen(data), **{k: data[k] for k in LIGHT}))


def light_changes(data, doc):
    """What `doc` of a profile changes in the settings `data`, for LightService.set. A setting this program does not know is left out."""
    raw = {'light': copy.deepcopy(doc)}
    Prefs._without_gone(raw)
    doc, out = raw['light'], {}
    try:
        if check_mix(doc.get('scenes')) != chosen(data):
            out['scenes'] = doc['scenes']
    except (ValueError, TypeError):
        pass
    for k in LIGHT:
        if k not in doc or not Prefs.valid(k, doc[k]):
            continue
        new = doc[k]
        if k == 'gains':                    # full brightness is not written down, so it has to be said
            new = {**dict.fromkeys(data[k], 100), **new}
            same = {e: v for e, v in new.items() if v != 100} == data[k]
        elif k == 'paint':
            same = {**data[k], **new} == data[k]
        elif k == 'tune':
            same = tuned(data[k], check_tune(new)) == data[k]
        else:
            same = plain(new) == plain(data[k])
        if not same:
            out[k] = new
    return out


# ---- the whole
def clean(pc):
    """A checked copy, or ValueError. The light is checked by `light_changes`: an effect that is gone must not hide a profile."""
    if not isinstance(pc, dict) or set(pc) - {'layers'} != PARTS or not isinstance(pc['off'], list) or len(pc['off']) > PARKED or not isinstance(pc['light'], dict):
        raise ValueError('Invalid profile fields')
    try:
        return dict(points=good_points(pc['points']), off=[check_parked(r) for r in pc['off']], macros=good_macros(pc['macros']), light=copy.deepcopy(pc['light']),
                    **(dict(layers=rows(good_entries(pc['layers']))) if 'layers' in pc else {}))
    except (KeyError, TypeError, AttributeError):
        raise ValueError('Invalid profile fields') from None


def signs(state, off):
    """Signs of macros that the keys of a profile send, by themselves or from Advanced Keys."""
    sent = set(bytes.fromhex(state['map'])[::2])
    for r in (*state['bindings'], *off):
        sent |= {a['code'] for a in r.get('actions', ())} | {r.get('hold'), r.get('tap')}
    return sent & set(SIGNS)


def with_signs(state, off, here):
    """The same with other signs, if a macro has got another one: {sign in the profile: sign here}."""
    def new(c): return here.get(c, c)

    def one(r):
        r = copy.deepcopy(r)
        for k in ('hold', 'tap'):
            if k in r:
                r[k] = new(r[k])
        for a in r.get('actions', ()):
            a['code'] = new(a['code'])
        return r
    m = bytes.fromhex(state['map'])
    return ({**state, 'map': bytes(new(v) if i % 2 == 0 else v for i, v in enumerate(m)).hex(), 'bindings': [one(r) for r in state['bindings']]},
            [one(r) for r in off])


def differences(now, new, light, added, layers=(), restore=None):
    """For the preview: what the part on the PC changes. `light` from light_changes, `added`: names of macros that come back, `layers` from Layers.named."""
    out = dict(off_before=now['off'], off_after=new['off'], light=sorted(light), macros=added, layers=list(layers), points=[], continuous=[], fine=False, no_points=False)
    a, b = now['points'], new['points']
    if a and b:
        if restore is not None and restore != b:
            out['replace_saved'] = True
        out['points'] = [dict(index=i, before=x, after=y) for i, (x, y) in enumerate(zip(a['values'], b['values'])) if x != y]
        out['continuous'] = sorted(set(a['usual']) ^ set(b['usual']))
        out['fine'] = a['fine'] != b['fine']
    elif b:
        out['no_points'] = True             # even all-zero points cannot be verified
    return out


def nothing(d):
    return d['off_before'] == d['off_after'] and not (d['light'] or d['macros'] or d['layers'] or d['points'] or d['continuous'] or d['fine'] or d['no_points'] or d.get('replace_saved'))


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
