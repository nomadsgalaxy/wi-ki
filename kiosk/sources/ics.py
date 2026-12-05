"""ics: the events in any iCalendar feed, like a Google Calendar's public address or a city department's .ics.

Options (in eventsync.json):
  url      the feed, https://… (webcal://… works too)
  match    optional: keep only events whose title has one of these words or phrases in it, ignoring case
  per_day  optional: at most this many of the feed's events on any one day, the earliest first, so a busy feed can't
           fill a day
A feed bigger than 4 MB fails rather than being half read: that's more than a Pi Zero should parse every 15 minutes.
Times with a time zone, or in UTC, come out in the kiosk's own time. Cancelled events are left out.

shortcut: a repeating event (RRULE) shows only its first date; expand the rules if a feed we want leans on them.
"""
import re, urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

UA = {"User-Agent": "wi-ki eventsync (github.com/nomadsgalaxy/wi-ki)"}
MOST = 4 << 20


def fetch(url):
    url = re.sub(r"^webcal://", "https://", url)
    if not url.startswith("https://"):
        raise ValueError("url has to be https:// (or webcal://)")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        body = r.read(MOST + 1)
    if len(body) > MOST:
        raise ValueError(f"the feed is over {MOST >> 20} MB")
    return body.decode("utf-8", "replace")


def moment(value, params):
    """a DTSTART or DTEND -> (a naive local datetime, or a date for an all-day one)"""
    if len(value) == 8 or "VALUE=DATE" in params.upper() and "DATE-TIME" not in params.upper():
        return datetime.strptime(value[:8], "%Y%m%d").date()
    at = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    zone = re.search(r"TZID=\"?([^;:\"]+)", params)
    if value.endswith("Z"):
        return at.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
    if zone:
        try:
            return at.replace(tzinfo=ZoneInfo(zone.group(1))).astimezone().replace(tzinfo=None)
        except (KeyError, ValueError):   # a zone name zoneinfo doesn't know (Outlook's own): take the time as it is
            pass
    return at


def text(value):
    return re.sub(r"\s+", " ", re.sub(r"\\([,;\\])", r"\1", value.replace("\\n", " ").replace("\\N", " "))).strip()


def parse(feed, first, days, match=(), per_day=None):
    """the feed's text -> events from the date first, for days days"""
    last, words = first + timedelta(days=days), [w.lower() for w in match]
    out, counts = [], {}
    for block in re.split(r"BEGIN:VEVENT", re.sub(r"\r?\n[ \t]", "", feed))[1:]:
        fields = {}
        for line in block.split("END:VEVENT")[0].splitlines():
            name, _, value = line.partition(":")
            key, _, params = name.partition(";")
            fields.setdefault(key.upper(), (params, value))
        try:
            start = moment(fields["DTSTART"][1].strip(), fields["DTSTART"][0])
        except (KeyError, ValueError):
            continue
        title = text(fields.get("SUMMARY", ("", ""))[1])
        day = start if not isinstance(start, datetime) else start.date()
        if not title or fields.get("STATUS", ("", ""))[1].strip().upper() == "CANCELLED" or not first <= day < last:
            continue
        if words and not any(w in title.lower() for w in words):
            continue
        all_day = not isinstance(start, datetime)
        e = {"title": title, "start": start.isoformat() if all_day else start.isoformat(timespec="minutes")}
        if all_day:
            e["all_day"] = True
        try:
            end = moment(fields["DTEND"][1].strip(), fields["DTEND"][0])
            if all_day:
                end -= timedelta(days=1)   # an all-day DTEND is the day after it ends
            e["end"] = end.isoformat() if all_day else end.isoformat(timespec="minutes")
        except (KeyError, ValueError, TypeError):
            pass
        where = text(fields.get("LOCATION", ("", ""))[1])
        if where:
            e["location"] = where
        out.append(e)
    out.sort(key=lambda e: e["start"])
    if per_day:
        kept = []
        for e in out:
            counts[e["start"][:10]] = counts.get(e["start"][:10], 0) + 1
            if counts[e["start"][:10]] <= per_day:
                kept.append(e)
        out = kept
    return out


def events(first, days, url, match=(), per_day=None):
    return parse(fetch(url), first, days, match, per_day)


FEED = "\r\n".join([
    "BEGIN:VCALENDAR", "VERSION:2.0", "X-WR-TIMEZONE:America/New_York",
    "BEGIN:VEVENT", "DTSTART;VALUE=DATE:20261231", "DTEND;VALUE=DATE:20270101", "SUMMARY:New Year's Eve Fireworks",
    "LOCATION:Penn's Landing\\, Philadelphia", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART;TZID=America/Los_Angeles:20261220T090000", "DTEND;TZID=America/Los_Angeles:20261220T100000",
    "SUMMARY:Holiday Parade on Broad Street and a very long", "  title folded onto two lines", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART:20261220T200000Z", "SUMMARY:Tree Lighting", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART:20261220T210000", "SUMMARY:Food truck", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART:20261221T190000", "SUMMARY:Cancelled parade", "STATUS:CANCELLED", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART:20270301T190000", "SUMMARY:Too far out", "END:VEVENT",
    "BEGIN:VEVENT", "SUMMARY:No start", "END:VEVENT",
    "BEGIN:VEVENT", "DTSTART:garbage", "SUMMARY:Bad start", "END:VEVENT",
    "END:VCALENDAR", ""])


def check():
    import os, time
    zone, os.environ["TZ"] = os.environ.get("TZ"), "America/New_York"
    time.tzset()
    try:
        got = parse(FEED, date(2026, 12, 18), 14)
    finally:
        if zone is None: del os.environ["TZ"]
        else: os.environ["TZ"] = zone
        time.tzset()
    assert [e["title"] for e in got] == ["Holiday Parade on Broad Street and a very long title folded onto two lines",
                                         "Tree Lighting", "Food truck", "New Year's Eve Fireworks"], got
    assert got[0]["start"] == "2026-12-20T12:00" and got[0]["end"] == "2026-12-20T13:00", "Pacific time moved to Eastern"
    assert got[1]["start"] == "2026-12-20T15:00", "UTC moved to Eastern"
    assert got[2]["start"] == "2026-12-20T21:00", "a time with no zone is taken as it is"
    assert got[3] == {"title": "New Year's Eve Fireworks", "start": "2026-12-31", "all_day": True, "end": "2026-12-31",
                      "location": "Penn's Landing, Philadelphia"}, got[3]
    assert [e["title"] for e in parse(FEED, date(2026, 12, 18), 14, match=["PARADE", "fireworks"])] == \
        ["Holiday Parade on Broad Street and a very long title folded onto two lines", "New Year's Eve Fireworks"]
    assert len(parse(FEED, date(2026, 12, 18), 14, per_day=1)) == 2, "one a day: the parade and the fireworks"
    assert parse("not a calendar", date(2026, 12, 18), 14) == []
    for bad in ("http://example.org/cal.ics", "file:///etc/passwd", "ftp://example.org/cal.ics"):
        try:
            fetch(bad); raise AssertionError(f"fetched {bad}")
        except ValueError:
            pass
