from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from dashboard.botadmin import rules

OLD = datetime(2026, 1, 1, tzinfo=timezone.utc)
NEW = datetime(2026, 2, 1, tzinfo=timezone.utc)


def reminder(**kw):
    base = dict(remind_at=NEW, recur_every=None, recur_anchor=None, recur_tz=None, code="")
    base.update(kw)
    return SimpleNamespace(**base)


@pytest.mark.parametrize("value, ok", [(None, True), ("", True), ("1d", True), ("2W", True),
                                       ("0d", False), ("every day", False), ("1h", False), ("1d\n", False)])
def test_valid_recurrence(value, ok):
    assert rules.valid_recurrence(value) is ok


def test_moving_a_recurring_reminder_moves_its_anchor():
    r = reminder(recur_every="1w", recur_anchor=OLD, recur_tz="UTC", code="abc123")
    rules.apply_reminder_rules(r, True)
    assert r.recur_anchor == NEW


def test_untouched_time_keeps_anchor():
    r = reminder(recur_every="1W", recur_anchor=OLD, recur_tz="UTC", code="abc123")
    rules.apply_reminder_rules(r, False)
    assert r.recur_anchor == OLD
    assert r.recur_every == "1w"
    assert r.recur_tz == "UTC"
    assert r.code == "abc123"


def test_new_recurring_reminder_defaults_vancouver_and_gets_code():
    r = reminder(recur_every="1d")
    rules.apply_reminder_rules(r, False)
    assert len(r.code) == 6 and int(r.code, 16) >= 0
    assert r.recur_tz == "America/Vancouver"
    assert r.recur_anchor == NEW


def test_clearing_recurrence_clears_anchor_and_zone():
    r = reminder(recur_every="", recur_anchor=OLD, recur_tz="UTC", code="abc123")
    rules.apply_reminder_rules(r, False)
    assert (r.recur_every, r.recur_anchor, r.recur_tz) == (None, None, None)


@pytest.mark.parametrize("value, ok", [("America/Vancouver", True), ("Mars/Base", False), (None, True), ("", True)])
def test_valid_zone(value, ok):
    assert rules.valid_zone(value) is ok
