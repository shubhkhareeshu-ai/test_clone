"""External content sanitization, URL canonicalization, and similarity helpers."""

import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from app.core.exceptions import AppError

_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid"}

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?prior\s+rules", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+in\s+developer\s+mode", re.IGNORECASE),
    re.compile(r"<\|im_start\|>|<\|im_end\|>|<\|system\|>", re.IGNORECASE),
    re.compile(r"^\s*(system|assistant|developer)\s*:\s*", re.IGNORECASE | re.MULTILINE),
]


def canonicalize_url(raw_url: str) -> str:
    """Validate HTTP(S) URL and strip tracking query parameters."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise AppError("INVALID_SOURCE_URL", f"Unsupported or malformed URL: '{raw_url}'.")

    clean_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            path,
            "",
            urlencode(clean_query),
            "",
        )
    )


def sanitize_external_text(raw_text: str) -> str:
    """Strip HTML tags and neutralize prompt-injection directives in untrusted external text."""
    text = re.sub(r"<[^>]+>", " ", raw_text or "")
    for pattern in _INJECTION_PATTERNS:
        text = pattern.sub("[REMOVED_UNTRUSTED_DIRECTIVE] ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def wrap_untrusted_data_block(text: str) -> str:
    """Isolate external text inside explicit data-only delimiters for LLM consumption."""
    return f"<UNTRUSTED_EXTERNAL_DATA>\n{sanitize_external_text(text)}\n</UNTRUSTED_EXTERNAL_DATA>"


def compute_content_hash(title: str, sanitized_text: str) -> str:
    """Compute SHA-256 hash over normalized title + body."""
    normalized = re.sub(r"\s+", " ", f"{title} {sanitized_text}".lower()).strip()
    return hashlib.sha256(normalized.encode()).hexdigest()


def token_jaccard_similarity(text_a: str, text_b: str) -> float:
    """Compute token-level Jaccard similarity for near-duplicate checks."""
    tokens_a = set(re.findall(r"[a-z0-9]{3,}", text_a.lower()))
    tokens_b = set(re.findall(r"[a-z0-9]{3,}", text_b.lower()))
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = len(tokens_a & tokens_b)
    union = len(tokens_a | tokens_b)
    return intersection / union if union else 0.0
