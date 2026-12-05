"""holidays: US federal holidays, the days people keep without getting off work, and any yearly dates of your own, all
worked out in code. Nothing's fetched, so it works offline and never fails for want of a network.

Options (in eventsync.json):
  observances  true (default) adds Valentine's Day, St. Patrick's Day, Easter, Mother's and Father's Day, Halloween,
               Election Day, Christmas Eve and New Year's Eve to the federal holidays
  skip         titles to leave out, like ["Columbus Day"]
  events       your own yearly dates, each either a fixed day or the nth weekday of a month (-1 for the last), with an
               offset in days if it hangs off one of those:
    {"title": "Mummers Parade", "month": 1, "day": 1}
    {"title": "Broad Street Run", "month": 5, "weekday": "sunday", "nth": 1}
    {"title": "Philadelphia Marathon", "month": 11, "weekday": "thursday", "nth": 4, "offset": -4}

Every one is an all-day event. A federal holiday that lands on a weekend also gets its day off: "Christmas (observed)"
on the Friday or the Monday.
"""
from datetime import date, timedelta

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

# (title, month, day) for a fixed date, (title, month, weekday, nth) for the nth weekday; offset is days from there
FEDERAL = [("New Year's Day", 1, 1), ("MLK Jr. Day", 1, "monday", 3), ("Presidents' Day", 2, "monday", 3),
           ("Memorial Day", 5, "monday", -1), ("Juneteenth", 6, 19), ("Independence Day", 7, 4),
           ("Labor Day", 9, "monday", 1), ("Columbus Day", 10, "monday", 2), ("Veterans Day", 11, 11),
           ("Thanksgiving", 11, "thursday", 4), ("Christmas", 12, 25)]
OBSERVANCES = [("Valentine's Day", 2, 14), ("St. Patrick's Day", 3, 17), ("Mother's Day", 5, "sunday", 2),
               ("Father's Day", 6, "sunday", 3), ("Halloween", 10, 31), ("Election Day", 11, "monday", 1, 1),
               ("Christmas Eve", 12, 24), ("New Year's Eve", 12, 31)]


def nth(year, month, weekday, n):
    """the nth weekday (0 Monday) of the month; n -1 is the last"""
    if n < 0:
        last = date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
        return last - timedelta(days=(last.weekday() - weekday) % 7)
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def easter(year):
    """Western Easter Sunday (the anonymous Gregorian computus)"""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    return date(year, month, (h + l - 7 * m + 33 * month + 19) % 32)


def when(rule, year):
    """a rule, as a tuple or as a dict from the options, -> its date that year"""
    if isinstance(rule, dict):
        rule = (rule["title"], rule["month"], rule["day"]) if "day" in rule else \
               (rule["title"], rule["month"], rule["weekday"], rule["nth"], rule.get("offset", 0))
    if len(rule) == 3:
        return date(year, rule[1], rule[2])
    return nth(year, rule[1], WEEKDAYS.index(rule[2].lower()), rule[3]) + timedelta(days=rule[4] if len(rule) > 4 else 0)


def events(first, days, observances=True, skip=(), events=()):
    last = first + timedelta(days=days)
    out = []
    for year in {first.year, last.year}:
        found = []
        for rule in FEDERAL:
            day = when(rule, year)
            found.append((rule[0], day))
            if len(rule) == 3 and day.weekday() >= 5:   # Saturday's off on Friday, Sunday's on Monday
                found.append((f"{rule[0]} (observed)", day + timedelta(days=-1 if day.weekday() == 5 else 1)))
        found += [(rule[0], when(rule, year)) for rule in OBSERVANCES if observances]
        if observances:
            found.append(("Easter", easter(year)))
        found += [(rule["title"], when(rule, year)) for rule in events]
        out += [{"title": t, "start": d.isoformat(), "all_day": True} for t, d in found if first <= d < last and t not in skip]
    return sorted(out, key=lambda e: e["start"])


def check():
    assert [easter(y) for y in (2024, 2025, 2026, 2027)] == [date(2024, 3, 31), date(2025, 4, 20), date(2026, 4, 5), date(2027, 3, 28)]
    year = {e["title"]: e["start"] for e in events(date(2026, 1, 1), 365)}
    assert year["MLK Jr. Day"] == "2026-01-19" and year["Presidents' Day"] == "2026-02-16"
    assert year["Memorial Day"] == "2026-05-25" and year["Labor Day"] == "2026-09-07"
    assert year["Thanksgiving"] == "2026-11-26" and year["Election Day"] == "2026-11-03" and year["Mother's Day"] == "2026-05-10"
    assert year["Independence Day (observed)"] == "2026-07-03", "4 July 2026 is a Saturday, so the day off is Friday"
    assert "Christmas (observed)" not in year and year["Christmas"] == "2026-12-25"
    late = events(date(2026, 12, 20), 14)   # over the new year, and New Year's 2027 is a Friday
    assert [e["title"] for e in late] == ["Christmas Eve", "Christmas", "New Year's Eve", "New Year's Day"], late
    assert all(e["all_day"] for e in late)
    assert [e["title"] for e in events(date(2026, 12, 20), 14, observances=False, skip=["Christmas"])] == ["New Year's Day"]
    philly = [{"title": "Mummers Parade", "month": 1, "day": 1},
              {"title": "Broad Street Run", "month": 5, "weekday": "Sunday", "nth": 1},
              {"title": "Philadelphia Marathon", "month": 11, "weekday": "thursday", "nth": 4, "offset": -4}]
    mine = {e["title"]: e["start"] for e in events(date(2026, 1, 1), 365, False, (), philly)}
    assert mine["Broad Street Run"] == "2026-05-03" and mine["Philadelphia Marathon"] == "2026-11-22"
    assert mine["Mummers Parade"] == "2026-01-01" and events(date(2026, 12, 25), 14, False, (), philly)[-1]["start"] == "2027-01-01"
    assert nth(2026, 12, 0, -1) == date(2026, 12, 28), "the last Monday of December"
