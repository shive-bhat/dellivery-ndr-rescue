"""Turn what a customer wrote into a re-attempt date and slot.

Pure functions. "Today" always comes from app.clock, so tests can freeze it.
The parser never guesses silently: it returns what it found plus a list of
`problems`, and the caller decides whether to ask, offer an alternative, or
hand off. A date is only returned when exactly one date was found.
"""
import re
from dataclasses import dataclass, field
import datetime as _dt
from datetime import timedelta

from . import clock

SLOTS = ("morning", "afternoon", "evening")

# Relative-day words. Longer phrases are tried first so that
# "day after tomorrow" is never read as "tomorrow".
_REL = [
    (2, ["day after tomorrow", "dayafter tomorrow", "day after", "parso", "parson", "परसों", "परसो",
         "நாளை மறுநாள்", "நாளைமறுநாள்", "naalai marunaal", "marunaal", "நாளன்னைக்கு"]),
    (1, ["tomorrow", "tmrw", "tmr", "kal", "कल", "நாளை", "நாளைக்கு", "naalai", "naalaikku", "naalaiku", "naalaiki", "nalai", "nalaiku"]),
    (0, ["today", "tonight", "this evening", "this afternoon", "this morning", "aaj", "आज", "இன்று", "இன்னைக்கு", "indru", "innaikku"]),
]

_WEEKDAYS = {
    0: ["monday", "mon", "somvar", "somvaar", "सोमवार", "திங்கள்", "திங்க", "thingal"],
    1: ["tuesday", "tue", "tues", "mangalvar", "mangalvaar", "मंगलवार", "செவ்வாய்", "செவ்வா", "sevvai"],
    2: ["wednesday", "wed", "budhvar", "budhvaar", "बुधवार", "புதன்", "புதன", "budhan"],
    3: ["thursday", "thu", "thurs", "vyazhakkizhamai", "vyazhakizhamai", "guruvar", "guruvaar", "guruwar", "brihaspativar", "veervar", "गुरुवार", "बृहस्पतिवार", "வியாழன்", "வியாழ", "vyazhan"],
    4: ["friday", "fri", "shukravar", "shukravaar", "shukrawar", "शुक्रवार", "வெள்ளி", "velli"],
    5: ["saturday", "sat", "shanivar", "shanivaar", "shaniwar", "शनिवार", "சனி", "sani"],
    6: ["sunday", "sun", "ravivar", "ravivaar", "raviwar", "itwar", "itwaar", "रविवार", "ஞாயிறு", "gnayiru"],
}

_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11,
    "dec": 12, "december": 12,
    "जनवरी": 1, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7,
    "अगस्त": 8, "सितंबर": 9, "अक्टूबर": 10, "नवंबर": 11, "दिसंबर": 12,
    "ஜனவரி": 1, "பிப்ரவரி": 2, "மார்ச்": 3, "ஏப்ரல்": 4, "மே": 5, "ஜூன்": 6, "ஜூலை": 7,
    "ஆகஸ்ட்": 8, "செப்டம்பர்": 9, "அக்டோபர்": 10, "நவம்பர்": 11, "டிசம்பர்": 12,
}

_SLOT_WORDS = {
    "morning": ["morning", "subah", "सुबह", "காலை", "kaalai", "kaalaila", "kalaila", "am"],
    "afternoon": ["afternoon", "after lunch", "lunch time", "lunchtime", "lunch", "dopahar", "दोपहर", "மதியம்", "madhiyam", "noon"],
    "evening": ["evening", "tonight", "shaam", "शाम", "மாலை", "maalai", "night", "raat", "रात", "இரவு"],
}


@dataclass
class DateParse:
    date: _dt.date | None = None
    slot: str | None = None
    problems: list[str] = field(default_factory=list)  # ambiguous | sunday | past | out_of_range | none
    candidates: list[_dt.date] = field(default_factory=list)
    asked_date: _dt.date | None = None  # what they asked for, even when it was refused

    @property
    def ok(self) -> bool:
        return self.date is not None and not self.problems


def _has(text: str, word: str) -> bool:
    if word.isascii():
        return re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text) is not None
    return word in text


def _hour_to_slot(h: int) -> str:
    """Clock hour (24h) to a slot. 4 pm is afternoon; evening starts at 5 pm."""
    if h < 12:
        return "morning"
    if h < 17:
        return "afternoon"
    return "evening"


# A time mentioned about something that already happened ("the driver came at 3pm", "first attempt was at 3pm") is not a request.
_PAST_TIME = re.compile(
    r"\b(?:was|were|came|called|tried|reached|attempted|arrived|visited|rang|knocked)\b[^.!?;]{0,30}?\d{1,2}(?::\d{2})?\s*(?:am|pm)\b"
    r"|\b(?:yesterday|last time|earlier|previously|before)\b[^.!?;]{0,25}?\d{1,2}(?::\d{2})?\s*(?:am|pm)\b"
)


# "thursday evening, no wait, make it afternoon": the correction wins.
_CORRECTION = re.compile(r"\b(?:no wait|wait no|actually|sorry|make it|rather|instead|change (?:it )?to|i mean|correction)\b")
_BETWEEN = re.compile(r"\bbetween\s+(\d{1,2})\s*(am|pm)?\s*(?:and|to|-)\s*\d{1,2}\s*(am|pm)?")


def parse_slot(text: str) -> str | None:
    t = _PAST_TIME.sub(" ", text.lower())
    cues = list(_CORRECTION.finditer(t))
    if cues:
        tail = t[cues[-1].end():]
        if parse_slot(tail):  # only follow the correction if it names a slot itself
            t = tail
    # "between 9 and 11" without am/pm: 7 to 11 is morning, 12 to 6 is afternoon
    def _between(m):
        h = int(m.group(1))
        unit = m.group(2) or m.group(3) or ("am" if 7 <= h <= 11 else "pm")
        return f"{h}{unit}"
    t = _BETWEEN.sub(_between, t)
    if re.search(r"\b(?:before|by|till|until)\s+(?:12\s*)?(?:noon|lunch|12)\b", t):
        return "morning"  # "before noon" is a morning slot; plain "noon" below is afternoon
    found: list[str] = []
    for m in re.finditer(r"(?<!\d)(\d{1,2})(?::(\d{2}))?\s*(am|pm|baje|बजे|மணி)", t):
        h = int(m.group(1)) % 24
        unit = m.group(3)
        if unit == "pm" and h < 12:
            h += 12
        elif unit == "am" and h == 12:
            h = 0
        elif unit in ("baje", "बजे", "மணி") and 1 <= h <= 6:
            h += 12  # "4 baje" in a delivery context means afternoon
        if 0 <= h <= 23 and _hour_to_slot(h) not in found:
            found.append(_hour_to_slot(h))  # two different slots end up as a conflict: ask, never guess
    for slot, words in _SLOT_WORDS.items():
        for w in words:
            if w in ("am",):
                continue
            if _has(t, w) and slot not in found:
                found.append(slot)
    if len(found) == 1:
        return found[0]
    return None  # none, or conflicting: ask rather than guess


def _extract_dates(text: str, today: _dt.date) -> list[_dt.date]:
    t = text.lower()
    out: list[_dt.date] = []

    # absolute: "28th december", "28 dec", "december 28", "28/12", "28-12-2026"
    for m in re.finditer(r"(?<!\d)(\d{1,2})\s*(?:st|nd|rd|th)?\s*(?:of\s+)?([^\W\d_]{3,12})", t):
        mon = _MONTHS.get(m.group(2))
        if mon:
            out.append(_mk(today, int(m.group(1)), mon))
    for m in re.finditer(r"([^\W\d_]{3,12})\s+(\d{1,2})(?:st|nd|rd|th)?(?!\d)", t):
        mon = _MONTHS.get(m.group(1))
        if mon:
            out.append(_mk(today, int(m.group(2)), mon))
    for m in re.finditer(r"(?<!\d)(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?(?!\d)", t):
        out.append(_mk(today, int(m.group(1)), int(m.group(2)), m.group(3)))

    # bare ordinal with no month: "23rd evening" means the 23rd of this month (or next).
    # "5th cross" / "12th main road" are address text, not dates.
    for m in re.finditer(r"(?<![\d/-])(\d{1,2})(?:st|nd|rd|th)\b(?!\s*(?:cross|main|road|rd|floor|street|st\b|block|sector|phase|stage|avenue|ave|lane|layout|ward))", t):
        if re.search(r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", t[m.end():m.end() + 14] + t[max(0, m.start() - 14):m.start()]):
            continue  # a month is named: the absolute-date rules above already handled it
        dd = int(m.group(1))
        for mon_off in (0, 1):
            y, mo = today.year + (today.month - 1 + mon_off) // 12, (today.month - 1 + mon_off) % 12 + 1
            c = _mk(today, dd, mo, str(y))
            if c is not None and c >= today:
                out.append(c)
                break

    # "in 2 days", "2 din baad", "2 நாள்"
    _NUM = {"one": 1, "two": 2, "three": 3, "ek": 1, "do": 2, "teen": 3}
    for m in re.finditer(r"(?:in\s+|after\s+)?(\d|one|two|three|ek|do|teen)\s*(?:days?|din|दिन|நாள்|naal)(?:\s*(?:baad|बाद|later|கழித்து))?", t):
        n = _NUM.get(m.group(1)) or int(m.group(1))
        out.append(today + timedelta(days=n))

    # relative words, longest phrase wins and consumes its span
    spans: list[tuple[int, int]] = []
    for offset, words in _REL:
        for w in words:
            for m in re.finditer(re.escape(w), t):
                if w.isascii() and not _has(t[max(0, m.start() - 1):m.end() + 1], w):
                    continue
                if any(s <= m.start() < e for s, e in spans):
                    continue
                spans.append((m.start(), m.end()))
                out.append(today + timedelta(days=offset))

    # weekdays -> next occurrence (today counts only if the word is "today")
    for wd, words in _WEEKDAYS.items():
        for w in words:
            if _has(t, w):
                delta = (wd - today.weekday()) % 7 or 7
                out.append(today + timedelta(days=delta))
                break

    seen: list[_dt.date] = []
    for d in out:
        if d is not None and d not in seen:
            seen.append(d)
    return seen


def _mk(today: _dt.date, day: int, month: int, year: str | None = None) -> _dt.date | None:
    try:
        if year:
            y = int(year)
            y += 2000 if y < 100 else 0
            return _dt.date(y, month, day)
        d = _dt.date(today.year, month, day)
        if d < today - timedelta(days=30):  # "5 jan" said on 28 dec means next year
            d = _dt.date(today.year + 1, month, day)
        return d
    except ValueError:
        return None


_HOUSE_SLASH = re.compile(r"(?i)\b(?:house|flat|door|plot|h\.?\s?no\.?|no\.?|number|#)\s*(?:is\s*)?[\w-]*\d+\s*/\s*\d+[a-z]?|\b\d{1,4}\s*/\s*\d{1,4}[a-z]?\s*,\s*[A-Za-z]")


def parse(text: str) -> DateParse:
    text = _HOUSE_SLASH.sub(" ", text)  # "house number 22/3, Temple Street" is an address, not 22 March
    today = clock.today()
    cands = [d for d in _extract_dates(text, today) if d is not None]
    res = DateParse(slot=parse_slot(text), candidates=cands)
    if not cands:
        res.problems.append("none")
        return res
    if len(cands) > 1:
        res.problems.append("ambiguous")
        return res
    d = cands[0]
    res.asked_date = d
    why = clock.check_date(d)
    if why:
        res.problems.append(why)
        return res
    res.date = d
    return res


def alternatives(asked: _dt.date | None, n: int = 2) -> list[_dt.date]:
    """Bookable dates to offer when the asked date can't be used. Nearest first."""
    win = clock.window()
    if not win:
        return []
    if asked is None:
        return win[:n]
    return sorted(win, key=lambda d: (abs((d - asked).days), d))[:n]
