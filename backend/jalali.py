"""Pure-Python Gregorian to Jalali (Solar Hijri) converter and Tehran time utilities."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))

JALALI_MONTHS = [
    "",
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
]

GREGORIAN_MONTHS_FA = [
    "",
    "ژانویه",
    "فوریه",
    "مارس",
    "آوریل",
    "مه",
    "ژوئن",
    "ژوئیه",
    "اوت",
    "سپتامبر",
    "اکتبر",
    "نوامبر",
    "دسامبر",
]

WEEKDAYS_FA = [
    "دوشنبه",
    "سه‌شنبه",
    "چهارشنبه",
    "پنجشنبه",
    "جمعه",
    "شنبه",
    "یکشنبه",
]


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Convert Gregorian date (gy, gm, gd) to Jalali (jy, jm, jd)."""
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        355666
        + (365 * gy)
        + ((gy2 + 3) // 4)
        - ((gy2 + 99) // 100)
        + ((gy2 + 399) // 400)
        + gd
        + g_d_m[gm - 1]
    )
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + (days // 31)
        jd = 1 + (days % 31)
    else:
        jm = 7 + ((days - 186) // 30)
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd


def tehran_today_info() -> dict[str, object]:
    now = datetime.now(TEHRAN_TZ)
    jy, jm, jd = gregorian_to_jalali(now.year, now.month, now.day)
    weekday_fa = WEEKDAYS_FA[now.weekday()]
    return {
        "iso": now.isoformat(),
        "time_hms": now.strftime("%H:%M:%S"),
        "weekday_fa": weekday_fa,
        "jalali_year": jy,
        "jalali_month": jm,
        "jalali_day": jd,
        "jalali_month_name": JALALI_MONTHS[jm],
        "jalali_label": f"{weekday_fa} {jd} {JALALI_MONTHS[jm]} {jy}",
        "jalali_short": f"{jy}/{jm:02d}/{jd:02d}",
        "gregorian_label": f"{now.day} {GREGORIAN_MONTHS_FA[now.month]} {now.year}",
        "day_of_year": now.timetuple().tm_yday,
    }


def _jalali_day_of_year(jm: int, jd: int) -> int:
    if jm <= 6:
        return (jm - 1) * 31 + jd
    return 186 + (jm - 7) * 30 + jd


def find_nearest_event(events: list[dict], jm: int, jd: int) -> dict | None:
    if not events:
        return None
    cur_doy = _jalali_day_of_year(jm, jd)
    upcoming = []
    for ev in events:
        em = int(ev["jalali_month"])
        ed = int(ev["jalali_day"])
        ev_doy = _jalali_day_of_year(em, ed)
        delta = ev_doy - cur_doy
        if delta < 0:
            delta += 365
        upcoming.append((delta, ev))
    upcoming.sort(key=lambda pair: pair[0])
    best_delta, best_ev = upcoming[0]
    return {**best_ev, "days_until": best_delta}
