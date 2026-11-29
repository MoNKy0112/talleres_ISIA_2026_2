"""Redaction helpers for text sent to external Gemini services."""

import re

_API_KEY_ASSIGNMENT = re.compile(
    r"(?i)\b(?:api[_ -]?key|api[_ -]?token)\s*[:=]\s*[^\s,;]+"
)
_API_KEY_TOKEN = re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")
_BEARER_TOKEN = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]+=*")
_SECRET_ASSIGNMENT = re.compile(r"(?i)\b(?:password|secret)\s*=\s*[^\s,;]+")
_EMAIL_ADDRESS = re.compile(
    r"\b[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+\b"
)
_PHONE_NUMBER = re.compile(r"(?<!\w)(?:\+?\d[\d ()-]{5,}\d)(?!\w)")


def redact_sensitive_text(text: str) -> str:
    """Replace known credential and direct-identifier patterns with a marker."""
    redacted = _API_KEY_ASSIGNMENT.sub("[REDACTED]", text)
    redacted = _API_KEY_TOKEN.sub("[REDACTED]", redacted)
    redacted = _BEARER_TOKEN.sub("[REDACTED]", redacted)
    redacted = _SECRET_ASSIGNMENT.sub("[REDACTED]", redacted)
    redacted = _EMAIL_ADDRESS.sub("[REDACTED]", redacted)

    def redact_phone(match: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", match.group())
        return "[REDACTED]" if 7 <= len(digits) <= 15 else match.group()

    return _PHONE_NUMBER.sub(redact_phone, redacted)
