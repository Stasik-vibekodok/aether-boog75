"""Physical targets, distinct from the actions a binding can emit. Fake HID only."""
import pytest
from boog75_bindings import check_parked, materialize
from boog75_codes import FN
from boog75_socd import PLAIN_CODES, packet
from test_boog75_v14 import setup
from test_boog75_v16 import apply, remove, dks, mt, writes

KEYS = [i for i in range(81) if i != FN]
FACTORY = bytes(v for code in PLAIN_CODES for v in (code, 0))
TABLE = bytes(v for i in range(81) for v in (i, 2, 10, 10))
KINDS = ('dks', 'mt', 'toggle', 'socd', 'rs')


def options(kind, key):
    if kind == 'dks':
        return dks(key)
    if kind == 'mt':
        return mt(key)
    if kind == 'toggle':
        return dict(target=key)
    return dict(pair=[key, 46 if key != 46 else 48], priority=0, alternative=False)


def test_all_physical_targets(setup):
    dev, _, api, _ = setup
    for result in (api.bindings_status(), api.socd_status()):
        assert result['binding_indices'] == result['dks_targets'] == KEYS
    assert FN == 77 and len(KEYS) == 80 and not dev.writes
    for kind in KINDS:
        for key in KEYS:
            binding = dict(kind=kind, **options(kind, key))
            assert check_parked(binding) == binding
            record = dict(binding, id=0)
            if kind in ('dks', 'mt'):
                record['slot'] = 0
            m, t = materialize(FACTORY, TABLE, [record])
            expected_map, expected_table = bytearray(FACTORY), bytearray(TABLE)
            if kind in ('dks', 'mt'):
                expected_map[2*key:2*key+2] = bytes((0xda, 0))
            elif kind == 'toggle':
                expected_table[4*key+1] = 4
            else:
                pair = binding['pair']
                for ordered in (pair, pair[::-1]):
                    assert packet(mode=kind, pair=ordered, alternative=False)[11:13] == bytes(ordered)
            assert (m, t) == (expected_map, expected_table)


@pytest.mark.parametrize('kind', KINDS)
def test_fn_rejected_before_writing(setup, kind):
    dev, _, api, _ = setup
    opts = options(kind, FN)
    with pytest.raises(ValueError):
        check_parked(dict(kind=kind, **opts))
    assert not api.bindings_apply(kind, opts, None, True)['ok']
    if 'pair' in opts:
        opts['pair'].reverse()
        assert not api.bindings_apply(kind, opts, None, True)['ok']
    assert not writes(dev)


@pytest.mark.parametrize('key', [0,13,14,28,29,30,43,44,45,57,58,59,70,71,72,73,74,75,76,78,79,80])
def test_new_targets_can_be_assigned_and_restored(setup, key):
    dev, _, api, _ = setup
    dev.map = FACTORY
    table = bytes(dev.raw)
    for kind in KINDS:
        opts = options(kind, key)
        record, = apply(api, kind, opts)
        assert all(record[k] == v for k, v in opts.items())
        assert not remove(api, record['id'])
        assert dev.map == FACTORY and bytes(dev.raw) == table


@pytest.mark.parametrize('key', [13,43])
def test_capture_remaps_still_blocked(setup, key):
    dev, _, api, _ = setup
    assert dev.map[2*key] != PLAIN_CODES[key]
    for kind in KINDS:
        assert not api.bindings_apply(kind, options(kind, key), None, True)['ok']
    assert not writes(dev)
