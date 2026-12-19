import re
import secrets
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_RECUR = re.compile(r"^\d+[dwmy]$", re.IGNORECASE)


def valid_recurrence(value):
    if not value:
        return True
    return bool(_RECUR.fullmatch(value)) and int(value[:-1]) >= 1


def valid_zone(value):
    if not value:
        return True
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


def new_reminder_code():
    return secrets.token_hex(3)


def apply_reminder_rules(obj, remind_at_changed):
    if not obj.code:
        obj.code = new_reminder_code()
    if obj.recur_every:
        obj.recur_every = obj.recur_every.lower()
        if not obj.recur_anchor or remind_at_changed:
            obj.recur_anchor = obj.remind_at
        if not obj.recur_tz:
            obj.recur_tz = "America/Vancouver"
    else:
        obj.recur_every = obj.recur_anchor = obj.recur_tz = None
