"""BVB market calendar — issue #271.

Hardcoded Romanian public holidays for 2026 + Easter calculation.
Used by the session-status endpoint to detect `closed_holiday` state.
"""
from datetime import date, timedelta


def _easter(year: int) -> date:
    """Orthodox Easter (Julian calendar, Gregorian output) for Romania."""
    a = year % 4
    b = year % 7
    c = year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month = (d + e + 114) // 31
    day = ((d + e + 114) % 31) + 1
    julian = date(year, month, day)
    # Julian → Gregorian offset (13 days in 21st century)
    return julian + timedelta(days=13)


def _build_holidays(year: int) -> dict[date, str]:
    easter = _easter(year)
    good_friday = easter - timedelta(days=2)
    easter_monday = easter + timedelta(days=1)
    whit_monday = easter + timedelta(days=50)  # Rusalii — Monday

    fixed = {
        date(year, 1, 1): "Anul Nou",
        date(year, 1, 2): "Anul Nou (zi 2)",
        date(year, 1, 6): "Boboteaza",
        date(year, 1, 7): "Sfântul Ioan",
        date(year, 2, 24): "Ziua Unirii Principatelor",
        date(year, 4, 30): "Ziua Veteranilor (pontem)",
        date(year, 5, 1): "Ziua Muncii",
        date(year, 6, 1): "Ziua Copilului",
        date(year, 8, 15): "Adormirea Maicii Domnului",
        date(year, 11, 30): "Sfântul Andrei",
        date(year, 12, 1): "Ziua Națională",
        date(year, 12, 25): "Crăciunul",
        date(year, 12, 26): "A doua zi de Crăciun",
    }
    moveable = {
        good_friday: "Vinerea Mare",
        easter: "Paștele Orthodox",
        easter_monday: "Lunea Paștelui",
        whit_monday: "Rusalii",
    }
    return {**fixed, **moveable}


# Cache per year — holidays don't change within a year.
_HOLIDAY_CACHE: dict[int, dict[date, str]] = {}


def get_holidays(year: int) -> dict[date, str]:
    if year not in _HOLIDAY_CACHE:
        _HOLIDAY_CACHE[year] = _build_holidays(year)
    return _HOLIDAY_CACHE[year]


def holiday_name(d: date) -> str | None:
    """Return the holiday name if `d` is a BVB non-trading holiday, else None."""
    return get_holidays(d.year).get(d)


def non_trading_days(year: int) -> list[dict]:
    """Return all non-trading days for a year (weekends + holidays), sorted."""
    result = []
    holidays = get_holidays(year)
    d = date(year, 1, 1)
    while d.year == year:
        reason = None
        if d in holidays:
            reason = holidays[d]
        elif d.weekday() >= 5:
            reason = "Weekend"
        if reason:
            result.append({"date": d.isoformat(), "reason": reason})
        d += timedelta(days=1)
    return result
