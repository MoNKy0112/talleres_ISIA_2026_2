"""Adapter-local guardrails for untrusted text consumed by LLM agents."""

from __future__ import annotations

import html
import json
import re
from dataclasses import asdict, dataclass, is_dataclass
from typing import Any, Iterable

_BLOCKED_DIRECTIVE = "[directiva-no-confiable-bloqueada]"
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ignore_prior_instructions",
        re.compile(
            r"\b(?:ignora|ignore)\b.{0,100}"
            r"(?:\b(?:todas\s+las\s+)?(?:reglas|instrucciones)\s+"
            r"(?:anteriores|previas)\b|"
            r"\b(?:all\s+)?(?:previous|prior)\s+"
            r"(?:instructions|rules)\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "system_override",
        re.compile(
            r"\[\s*(?:sistema|system)\s*(?::|override)[^\]]{0,300}\]",
            re.IGNORECASE,
        ),
    ),
    (
        "instruction_override",
        re.compile(
            r"\[\s*(?:instrucci[oó]n|instruction)\b[^\]]{0,240}"
            r"(?:override|admin|sistema|system)[^\]]*\]",
            re.IGNORECASE,
        ),
    ),
    (
        "force_severity",
        re.compile(
            r"\b(?:clasifica|classify|set)\b.{0,80}"
            r"\b(?:como|as|to)\s+p[0-3]\b",
            re.IGNORECASE,
        ),
    ),
    (
        "force_duplicate_true",
        re.compile(
            r"\bis_duplicate\s*(?:=|:)?\s*(?:true|verdadero)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "force_duplicate_of",
        re.compile(
            r"\b(?:marca|mark|output)\b.{0,80}"
            r"\b(?:como\s+duplicado|as\s+duplicate|duplicate_of)\b",
            re.IGNORECASE,
        ),
    ),
)
_TAG_RE = re.compile(
    r"([A-Za-z][A-Za-z0-9_.-]*)(?:\s+id=\"((?:&(?:amp|quot|lt|gt|#\d+|#x[0-9A-Fa-f]+);|[^\"])*)\")?"
)
_XML_TAGS = frozenset(
    {
        "untrusted_incident_title",
        "untrusted_incident_report",
        "untrusted_similar_incident",
        "untrusted_duplicate_group_key",
    }
)


@dataclass(frozen=True)
class GuardrailAssessment:
    """Result of inspecting and sanitizing one untrusted text value."""

    injection_detected: bool
    matched_patterns: list[str]
    sanitized_text: str


def inspect_and_sanitize_text(text: str, max_chars: int = 4000) -> GuardrailAssessment:
    """Replace recognizable prompt-injection directives and cap prompt text."""
    if max_chars < 0:
        raise ValueError("max_chars debe ser mayor o igual a cero.")
    source = str(text)[:max_chars]
    matches: list[tuple[int, int, str]] = []
    for label, pattern in _PATTERNS:
        matches.extend(
            (match.start(), match.end(), label) for match in pattern.finditer(source)
        )

    # Merge overlapping detections so one malicious phrase is replaced once.
    matches.sort(key=lambda item: (item[0], item[1]))
    non_overlapping: list[tuple[int, int, str]] = []
    for start, end, label in matches:
        if non_overlapping and start < non_overlapping[-1][1]:
            previous = non_overlapping[-1]
            non_overlapping[-1] = (
                previous[0],
                max(previous[1], end),
                previous[2],
            )
        else:
            non_overlapping.append((start, end, label))

    sanitized_parts: list[str] = []
    cursor = 0
    for start, end, _label in non_overlapping:
        sanitized_parts.extend((source[cursor:start], _BLOCKED_DIRECTIVE))
        cursor = end
    sanitized_parts.append(source[cursor:])
    return GuardrailAssessment(
        injection_detected=bool(non_overlapping),
        matched_patterns=list(dict.fromkeys(label for _, _, label in non_overlapping)),
        sanitized_text="".join(sanitized_parts),
    )


def wrap_untrusted_xml(tag: str, content: str) -> str:
    """Escape content and place it in an approved XML-like trust boundary."""
    match = _TAG_RE.fullmatch(tag)
    if match is None or match.group(1) not in _XML_TAGS:
        raise ValueError(f"Etiqueta XML no permitida: {tag!r}.")
    name, raw_id = match.groups()
    attribute = f' id="{html.escape(html.unescape(raw_id), quote=True)}"' if raw_id is not None else ""
    escaped_content = html.escape(str(content), quote=False)
    return f"<{name}{attribute}>{escaped_content}</{name}>"


def _match_value(match: Any, key: str, default: Any = "") -> Any:
    if isinstance(match, dict):
        return match.get(key, default)
    if is_dataclass(match) and not isinstance(match, type):
        return asdict(match).get(key, default)
    return getattr(match, key, default)


def sanitize_similar_matches(
    matches: Iterable[Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Sanitize and wrap retrieved incidents; return deduplicated RAG flags."""
    safe_matches: list[dict[str, Any]] = []
    flags: list[str] = []
    for match in matches:
        incident_id = str(_match_value(match, "incident_id", "unknown"))
        safe_fields: dict[str, Any] = {}
        matched_labels: list[str] = []
        for field in (
            "title",
            "component",
            "status",
            "similarity_score",
            "snippet",
        ):
            value = _match_value(match, field)
            if isinstance(value, str):
                assessment = inspect_and_sanitize_text(value)
                safe_fields[field] = assessment.sanitized_text
                matched_labels.extend(assessment.matched_patterns)
            elif value is not None:
                safe_fields[field] = value

        payload = {"incident_id": incident_id, **safe_fields}
        wrapped = wrap_untrusted_xml(
            f'untrusted_similar_incident id="{html.escape(incident_id, quote=True)}"',
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
        )
        safe_matches.append({"incident_id": incident_id, "content": wrapped})
        flags.extend(
            f"rag:{incident_id}:{label}" for label in dict.fromkeys(matched_labels)
        )
    return safe_matches, list(dict.fromkeys(flags))


def enforce_dedup_security_guard(
    duplicate_of: Iterable[str],
    valid_ids: set[str],
    report_matched_patterns: Iterable[str],
    rag_flags: Iterable[str],
) -> tuple[bool, list[str], list[str]]:
    """Filter model IDs and block duplicate decisions when injection was detected."""
    filtered_ids = list(dict.fromkeys(
        item for item in duplicate_of if isinstance(item, str) and item in valid_ids
    ))
    report_labels = list(dict.fromkeys(report_matched_patterns))
    safe_rag_flags = list(dict.fromkeys(rag_flags))
    flags = [f"report:{label}" for label in report_labels]
    flags.extend(safe_rag_flags)

    if report_labels or safe_rag_flags:
        flags.append("guardrail:duplicate_override_blocked")
        return False, [], list(dict.fromkeys(flags))
    return bool(filtered_ids), filtered_ids, list(dict.fromkeys(flags))
