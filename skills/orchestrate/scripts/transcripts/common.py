from datetime import datetime, timedelta, timezone
import json
import os
import re
import sqlite3
from urllib.parse import quote

ISO = re.compile(r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)(?:\.(\d+))?\s*(Z|[+-]\d\d:?\d\d)?$")


def record(role, kind, session, timestamp, **fields):
    out = {"role": role, "kind": kind, "text": "", "name": None, "input": None, "call_id": None,
           "timestamp": timestamp, "session": session, "model": None, "meta": False, "sidechain": False,
           "usage": None}
    out.update(fields)
    return out


def iso_dt(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (moment.microsecond // 1000)


def iso_ms(millis):
    if not isinstance(millis, (int, float)):
        return None
    return iso_dt(datetime.fromtimestamp(millis / 1000.0, timezone.utc))


def iso(text):
    matched = ISO.match(text.strip()) if isinstance(text, str) else None
    if not matched:
        return None
    day, clock, frac, zone = matched.groups()
    moment = datetime.strptime(day + "T" + clock, "%Y-%m-%dT%H:%M:%S").replace(
        microsecond=int((frac or "0")[:6].ljust(6, "0")), tzinfo=timezone.utc)
    if zone and zone != "Z":
        sign = -1 if zone[0] == "-" else 1
        hours, minutes = int(zone[1:3]), int(zone[-2:])
        moment -= sign * timedelta(hours=hours, minutes=minutes)
    return iso_dt(moment)


def connect(path):
    return sqlite3.connect("file:%s?mode=ro" % quote(os.path.abspath(str(path))), uri=True)


def has_table(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def loads(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return {}
