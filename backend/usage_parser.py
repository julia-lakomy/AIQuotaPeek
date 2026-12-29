"""Extract the weekly limit from the visible Usage page text.

These pages have no documented personal-subscription API. Keep parsing here so a
site change cannot silently turn an unrelated percentage into a limit.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta


HEADINGS = {
    "chatgpt": {
        "session": re.compile(r"^(?:current|obecna|bieżąca)\s+(?:session|sesja)$", re.I),
        "weekly": re.compile(r"^(?:weekly\s+limit|limit\s+tygodniowy|tygodniowy\s+limit)$", re.I),
    },
    "claude": {
        "session": re.compile(r"^(?:current\s+session|obecna\s+sesja|bieżąca\s+sesja)$", re.I),
        "weekly": re.compile(r"^(?:weekly\s+limits?|limity?\s+tygodniow[ey]|limit\s+tygodniowy)$", re.I),
    },
}

PERCENT = re.compile(
    r"(?:(?P<n1>\d{1,3})\s*%\s*(?P<mode1>used|remaining|left|wykorzystan[eo]|zużyt[eo]|pozostało)"
    r"|(?P<mode2>remaining|left|pozostało|used|wykorzystano|zużyto)\s*(?P<n2>\d{1,3})\s*%)",
    re.I,
)
WEEKDAYS = {
    "monday": 0, "poniedziałek": 0, "tuesday": 1, "wtorek": 1,
    "wednesday": 2, "środa": 2, "thursday": 3, "czwartek": 3,
    "friday": 4, "piątek": 4, "saturday": 5, "sobota": 5,
    "sunday": 6, "niedziela": 6,
}
POLISH_WEEKDAYS = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]
MONTHS = {
    name: index for index, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1
    )
}
MONTH_DATE = re.compile(
    r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?\s+"
    r"(\d{1,2})(?:,?\s+(\d{4})\b)?",
    re.I,
)
TIME = re.compile(r"\b(\d{1,2}):(\d{2})\s*(AM|PM)?\b", re.I)
RELATIVE = re.compile(
    r"(?:reset\s+za|resets?\s+in)\s*"
    r"(?:(\d+)\s*(?:dni|dzień|days?|d)\s*(?:i|and)?\s*)?"
    r"(?:(\d+)\s*(?:godz\.?|hours?|hrs?|h)\s*(?:i|and)?\s*)?"
    r"(?:(\d+)\s*(?:min\.?|minutes?|mins?|m))?",
    re.I,
)

BARE_PERCENT = re.compile(r"(\d{1,3})\s*%")
# Headings that end the "This week" block on the Claude page.
CLAUDE_WEEK_END = re.compile(
    r"^(?:usage we[’']re covering for you|holiday usage|limit resets|(?:extra|current) usage|"
    r"usage credits|current session)$",
    re.I,
)


def _reset_label(raw: str, now: datetime) -> str | None:
    text = raw.strip()
    relative = RELATIVE.search(text)
    if relative and any(part is not None for part in relative.groups()):
        days, hours, minutes = (int(part or 0) for part in relative.groups())
        target = now + timedelta(days=days, hours=hours, minutes=minutes)
        return f"~{POLISH_WEEKDAYS[target.weekday()]} {target:%H:%M}"

    time_match = TIME.search(text)
    if not time_match:
        return None
    hour, minute = int(time_match.group(1)), int(time_match.group(2))
    meridiem = time_match.group(3)
    if meridiem:
        hour = hour % 12 + (12 if meridiem.upper() == "PM" else 0)
    if hour > 23 or minute > 59:
        return None

    before_time = text[:time_match.start()].casefold()
    date_match = MONTH_DATE.search(before_time)
    if date_match:
        month = MONTHS[date_match.group(1)[:3].casefold()]
        day = int(date_match.group(2))
        explicit_year = date_match.group(3)
        year = int(explicit_year) if explicit_year else now.year + ((month, day) < (now.month, now.day))
        # Try future leap years for February 29; reject impossible dates.
        for offset in range(1 if explicit_year else 8):
            try:
                candidate = datetime(year + offset, month, day, hour, minute, tzinfo=now.tzinfo)
                return f"{POLISH_WEEKDAYS[candidate.weekday()]} {candidate:%H:%M}"
            except ValueError:
                if (month, day) != (2, 29):
                    return None
        return None
    weekday = next((day for name, day in WEEKDAYS.items() if name in before_time), None)
    if weekday is None:
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= now:
            candidate += timedelta(days=1)
    else:
        candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        candidate += timedelta(days=(weekday - now.weekday()) % 7)
        if candidate <= now:
            candidate += timedelta(days=7)
    return f"{POLISH_WEEKDAYS[candidate.weekday()]} {candidate:%H:%M}"


def _find_metric(lines: list[str], start: int, end: int, now: datetime) -> dict:
    remaining = None
    reset = None
    for line in lines[start:end]:
        match = PERCENT.search(line)
        if match and remaining is None:
            number = int(match.group("n1") or match.group("n2"))
            mode = (match.group("mode1") or match.group("mode2")).casefold()
            if 0 <= number <= 100:
                remaining = 100 - number if mode.startswith(("used", "wykorzyst", "zużyt")) else number
        if reset is None and ("reset" in line.casefold() or "zerow" in line.casefold()):
            reset = _reset_label(line, now)
    return {"remaining": remaining, "reset": reset}


def _claude_chart_remaining(lines: list[str], start: int) -> int | None:
    """Read the unlabelled used percentage from the "This week" chart.

    Claude replaces the labelled summary with a pace warning when usage is high.
    Accept the chart value only if the block has a reset line and one percentage.
    """
    block = []
    for line in lines[start:start + 12]:
        if CLAUDE_WEEK_END.fullmatch(line):
            break
        block.append(line)
    if not any(line.casefold().startswith("resets ") for line in block):
        return None
    values = [int(match.group(1)) for line in block if (match := BARE_PERCENT.fullmatch(line))]
    if len(values) != 1 or values[0] > 100:
        return None
    return 100 - values[0]


def parse_usage(service: str, text: str, now: datetime) -> dict:
    if service not in HEADINGS:
        raise ValueError(f"Unknown service: {service}")
    text = re.sub(
        r"(?i)(current session|weekly limits?|limit tygodniowy)(?=resets?|reset|pozostało|\d{1,3}\s*%)",
        r"\1\n",
        text,
    )
    text = re.sub(r"(?i)\b(AM|PM)(?=\d{1,3}\s*%)", r"\1\n", text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    anchors: dict[str, int] = {}
    for index, line in enumerate(lines):
        for key, pattern in HEADINGS[service].items():
            if key not in anchors and pattern.fullmatch(line):
                anchors[key] = index

    result = {"weekly": {"remaining": None, "reset": None}}
    if "weekly" in anchors:
        start = anchors["weekly"]
        next_anchor = min((index for index in anchors.values() if index > start), default=len(lines))
        result["weekly"] = _find_metric(lines, start + 1, min(next_anchor, start + 14), now)

    # Some Claude plans show only a weekly metric, under "Your usage" / "This week".
    # Require the usage heading so a "This week" label in chat history is ignored.
    if service == "claude" and result["weekly"]["remaining"] is None:
        for index, line in enumerate(lines):
            if line.casefold() != "your usage":
                continue
            for week_index in range(index + 1, min(index + 8, len(lines))):
                if lines[week_index].casefold() != "this week":
                    continue
                weekly = _find_metric(lines, week_index + 1, min(week_index + 8, len(lines)), now)
                # The current page puts the labelled total before "This week"
                # and a separate, unlabelled percentage in the chart below it.
                for summary in lines[index + 1:week_index]:
                    match = re.search(r"(?<!\d)(\d{1,3})\s*%\s+of\s+your\s+weekly\s+limit\s+used\b", summary, re.I)
                    if match and int(match.group(1)) <= 100:
                        weekly["remaining"] = 100 - int(match.group(1))
                        break
                if weekly["remaining"] is None:
                    weekly["remaining"] = _claude_chart_remaining(lines, week_index + 1)
                if weekly["remaining"] is not None:
                    result["weekly"] = weekly
                    break
            if result["weekly"]["remaining"] is not None:
                break
    return result
