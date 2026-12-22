"""PII masking for anything that leaves the process towards an LLM, and for logs.

Design: the LLM is only used to *understand* a customer message (intent / date / slot).
Everything that is actually written to the TMS (address text, pincode, landmark) is extracted
locally from the raw message, so the LLM never needs the real values.
"""
import logging
import re

PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
LONG_ID = re.compile(r"(?<!\d)\d{9,}(?!\d)")  # Aadhaar / card / account like
PINCODE = re.compile(r"(?<!\d)[1-9]\d{5}(?!\d)")
HOUSE = re.compile(
    r"(?i)\b(?:flat|house|h\.?\s?no\.?|plot|door|d\.?\s?no\.?|room|unit|apt|apartment)\s*[#:.-]?\s*[\w/-]+"
    r"|(?<!\d)\d{1,4}\s*/\s*\d{1,4}[A-Za-z]?(?!\d)"
)


class Masker:
    def __init__(self, names: list[str] | None = None):
        parts: list[str] = []
        for n in names or []:
            for tok in re.split(r"\s+", (n or "").strip()):
                if len(tok) >= 3:
                    parts.append(re.escape(tok))
        self._names = re.compile(r"(?i)\b(?:%s)\b" % "|".join(parts)) if parts else None

    def mask(self, text: str) -> str:
        if not text:
            return text
        t = EMAIL.sub("[EMAIL]", text)
        t = PHONE.sub("[PHONE]", t)
        t = LONG_ID.sub("[ID]", t)
        t = PINCODE.sub("[PINCODE]", t)
        t = HOUSE.sub("[HOUSE]", t)
        if self._names:
            t = self._names.sub("[NAME]", t)
        return t


_GENERIC = Masker()


def mask(text: str) -> str:
    return _GENERIC.mask(text)


def mask_phone(phone: str | None) -> str:
    p = re.sub(r"\D", "", phone or "")
    return ("*" * max(len(p) - 4, 0) + p[-4:]) if p else ""


class PIIFilter(logging.Filter):
    """Applied to the root logger handlers so nothing PII-like reaches log output."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = mask(str(record.getMessage()))
            record.args = ()
        except Exception:
            pass
        return True


def install_log_filter() -> None:
    f = PIIFilter()
    root = logging.getLogger()
    for h in root.handlers:
        h.addFilter(f)
    logging.getLogger("uvicorn.access").addFilter(f)
    logging.getLogger("uvicorn.error").addFilter(f)
