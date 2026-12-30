"""A07. Distinguish a rejected edit from an unconfirmed table transfer."""
import pytest

from test_boog75_whole_profile import KINDS, bind, rig


WASD = [32, 46, 47, 48]


def values(dev):
    return [dev.raw[4 * i + 2] for i in WASD]


@pytest.mark.parametrize('block', [1, 3, 6])
@pytest.mark.parametrize('managed', [False, True])
def test_loss_after_accepted_block(rig, monkeypatch, block, managed):
    dev, driver, api = rig
    if managed:
        bind(api, 'toggle', KINDS['toggle'])
    write = dev.write
    sent = []

    def interrupt(packet):
        result = write(packet)
        if packet[2] == 0x70:
            sent.append(packet)
            if len(sent) == block:
                raise IOError('unplugged after acceptance')
        return result

    monkeypatch.setattr(dev, 'write', interrupt)
    result = api.apply(WASD, .7, None)
    assert values(dev) == {1: [10]*4, 3: [7, 10, 10, 10], 6: [7]*4}[block]
    assert not result['ok'] and driver.rgb_write_fault and 'Write Lock' in result['error']
    assert result['outcome'] == 'unknown'
    # A separate attempt rejected by the existing lock never reached the device.
    blocked = api.apply(WASD, .8, None)
    assert not blocked['ok'] and blocked['outcome'] == 'not_started'
    assert len(sent) == block and driver.rgb_write_fault


@pytest.mark.parametrize('reason', ['version', 'validation', 'first_command'])
def test_refusal_before_transport(rig, monkeypatch, reason):
    dev, driver, api = rig

    def refuse(*args):
        raise IOError('blocked before transfer')

    if reason == 'version':
        monkeypatch.setattr(driver, '_require_write_version', refuse)
    if reason == 'first_command':
        monkeypatch.setattr(driver, '_before_command', lambda writing: refuse() if writing else None)
    result = api.apply(WASD, 99 if reason == 'validation' else .7, None)
    assert not result['ok'] and not any(p[2] == 0x70 for p in dev.writes)
    assert result['outcome'] == 'not_started'


def test_verified_recovery_is_reported_separately(rig, monkeypatch):
    dev, driver, api = rig
    read = driver._read_table
    failed = False

    def lose_verification():
        nonlocal failed
        if not failed and values(dev) == [7]*4:
            failed = True
            raise IOError('missed verification')
        return read()

    monkeypatch.setattr(driver, '_read_table', lose_verification)
    result = api.apply(WASD, .7, None)
    assert not result['ok'] and 'original restored' in result['error']
    assert values(dev) == [10]*4 and not driver.rgb_write_fault
    assert result['outcome'] == 'restored'


def test_failure_after_verification(rig, monkeypatch):
    dev, driver, api = rig

    def fail(*args):
        raise IOError('local follow-up failed')

    monkeypatch.setattr(api._distances, 'keep', fail)
    result = api.apply(WASD, .7, None)
    assert not result['ok'] and values(dev) == [7]*4
    assert result['outcome'] == 'verified'


def test_successful_transfer(rig):
    dev, driver, api = rig
    assert api.apply(WASD, .7, None)['ok']
    assert values(dev) == [7]*4 and not driver.rgb_write_fault


@pytest.mark.parametrize('fault', ['short', 'unexpected_table'])
def test_uncertain_transfer_never_retries_blindly(rig, monkeypatch, fault):
    dev, driver, api = rig
    write = dev.write
    sent = []

    def interrupt(packet):
        size = write(packet)
        if packet[2] == 0x70:
            sent.append(packet)
            if len(sent) == 3 and fault == 'short':
                return 64
            if len(sent) == 6 and fault == 'unexpected_table':
                dev.raw[4 * WASD[0] + 2] = 8
        return size

    monkeypatch.setattr(dev, 'write', interrupt)
    result = api.apply(WASD, .7, None)
    assert not result['ok'] and result['outcome'] == 'unknown' and driver.rgb_write_fault
    assert len(sent) == (3 if fault == 'short' else 6)
    assert values(dev) == ([7, 10, 10, 10] if fault == 'short' else [8, 7, 7, 7])
