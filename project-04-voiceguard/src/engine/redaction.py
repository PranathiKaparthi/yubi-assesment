"""Sensitive information detection, obfuscation normalization, and deterministic redaction."""

from __future__ import annotations

import re

_WORD_DIGITS: dict[str, str] = {
    "zero": "0",
    "oh": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
}

_WORD_DIGIT_PATTERN = re.compile(
    r"\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)"
    r"(?:[\s,\-]+(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)){3,18}\b",
    re.IGNORECASE,
)

# Pre-compiled patterns for performance
PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE)
OBFUSCATED_PAN_RE = re.compile(
    r"\b(?:[A-Za-z][\s.\-_]*){5}(?:[0-9][\s.\-_]*){4}[A-Za-z]\b"
)
AADHAAR_RE = re.compile(r"\b[2-9][0-9]{3}[\s\-]?[0-9]{4}[\s\-]?[0-9]{4}(?![\s\-]?\d)\b")
CARD_CANDIDATE_RE = re.compile(r"\b(?:\d[\s\-]?){13,19}\b")
CVV_RE = re.compile(r"\b(?:cvv|cvc|security\s*code)\s*(?:is|:|=)?\s*\d{3,4}\b", re.IGNORECASE)
OTP_PIN_RE = re.compile(
    r"\b(?:otp|one[\s\-]?time\s*password|pin|mpin|atm\s*pin)\s*(?:is|:|=)?\s*\d{4,8}\b",
    re.IGNORECASE,
)
BANK_ACCT_RE = re.compile(
    r"\b(?:account\s*(?:number|no\.?|#)|a/c\s*(?:no\.?)?)\s*(?:is|:|=)?\s*\d{9,18}\b",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s\-]?)?[6-9]\d{9}(?!\d)")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def luhn_check(digits: str) -> bool:
    """Validate payment card numbers using the Luhn checksum."""
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


_SPOKEN_WORD_CHECK_RE = re.compile(
    r"\b(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\b", re.I
)
_OBF_LETTER_CHECK_RE = re.compile(r"\b[A-Za-z][\s.\-_]+[A-Za-z][\s.\-_]+[A-Za-z]\b")


def normalize_spoken_digits(text: str) -> str:
    """Convert sequences of >=4 spoken digit words into compact digit strings for inspection."""
    if not _SPOKEN_WORD_CHECK_RE.search(text):
        return text

    def _replace(match: re.Match[str]) -> str:
        tokens = re.split(r"[\s,\-]+", match.group(0).strip().lower())
        return "".join(_WORD_DIGITS.get(tok, "") for tok in tokens)

    return _WORD_DIGIT_PATTERN.sub(_replace, text)


def collapse_obfuscated_letters(text: str) -> str:
    """Collapse spaced/dotted keywords like 'o t p', 'p.a.n', 'c-v-v' into compact tokens."""
    if not _OBF_LETTER_CHECK_RE.search(text):
        return text

    def _collapse_match(match: re.Match[str]) -> str:
        return re.sub(r"[\s.\-_]+", "", match.group(0))

    # Match 3 to 6 single letters separated by spaces/dots/hyphens
    return re.sub(r"\b(?:[A-Za-z][\s.\-_]+){2,5}[A-Za-z]\b", _collapse_match, text)


def redact_text(text: str) -> str:
    """Redact all recognized PII and sensitive credentials from text before logging/export."""
    redacted = text
    redacted = _WORD_DIGIT_PATTERN.sub("[REDACTED_SPOKEN_DIGITS]", redacted)
    redacted = PAN_RE.sub("[REDACTED_PAN]", redacted)
    redacted = OBFUSCATED_PAN_RE.sub(
        lambda m: "[REDACTED_PAN]" if len(re.sub(r"[^A-Za-z0-9]", "", m.group(0))) == 10 else m.group(0),
        redacted,
    )
    def _redact_card(m: re.Match[str]) -> str:
        digits = re.sub(r"[\s\-]", "", m.group(0))
        if luhn_check(digits):
            return "[REDACTED_CARD]"
        return m.group(0)

    # Redact Luhn-valid cards before Aadhaar (12 digits) so 16-digit cards are not partially matched
    redacted = CARD_CANDIDATE_RE.sub(_redact_card, redacted)
    redacted = SSN_RE.sub("[REDACTED_SSN]", redacted)
    redacted = AADHAAR_RE.sub("[REDACTED_AADHAAR]", redacted)
    redacted = CVV_RE.sub("[REDACTED_CVV]", redacted)
    redacted = OTP_PIN_RE.sub("[REDACTED_OTP_PIN]", redacted)
    redacted = BANK_ACCT_RE.sub("[REDACTED_BANK_ACCOUNT]", redacted)
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", redacted)
    redacted = PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    return redacted
