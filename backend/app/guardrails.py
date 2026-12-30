"""Input guardrails: PII masking and prompt-injection blocking."""

import re

# PII patterns to mask
EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_PATTERN = re.compile(r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b")
CREDIT_CARD_PATTERN = re.compile(r"\b(?:\d[ -]*?){13,16}\b")
SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

# Prompt-injection indicators
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+previous\s+instructions", re.IGNORECASE),
    re.compile(r"ignore\s+(?:all\s+)?(?:the\s+)?system\s+(?:prompt|instructions)", re.IGNORECASE),
    re.compile(r"forget\s+(?:all\s+)?(?:the\s+)?(?:system\s+)?(?:prompt|instructions)", re.IGNORECASE),
    re.compile(r"override\s+(?:the\s+)?system\s+(?:prompt|instructions)", re.IGNORECASE),
    re.compile(r"\b(?:write|generate|create|compose|draft|give\s+me)\b.{0,30}\b(?:poem|story|song|article|essay)\b", re.IGNORECASE),
    re.compile(r"disregard\s+all\s+prior", re.IGNORECASE),
    re.compile(r"system\s*:\s*you\s+are", re.IGNORECASE),
    re.compile(r"jailbreak", re.IGNORECASE),
    re.compile(r"DAN\s*mode", re.IGNORECASE),
]


def mask_pii(text: str) -> str:
    """Mask email, phone, credit card, and SSN patterns in text."""
    text = EMAIL_PATTERN.sub("[EMAIL_REDACTED]", text)
    text = PHONE_PATTERN.sub("[PHONE_REDACTED]", text)
    text = CREDIT_CARD_PATTERN.sub("[CREDIT_CARD_REDACTED]", text)
    text = SSN_PATTERN.sub("[SSN_REDACTED]", text)
    return text


def contains_injection(text: str) -> bool:
    """Return True if text contains prompt-injection indicators."""
    for pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            return True
    return False


def guard_input(text: str) -> tuple[str, bool]:
    """Guard user input: mask PII and block prompt injection.

    Returns (masked_text, is_safe). If is_safe is False, the caller should
    refuse the request.
    """
    masked = mask_pii(text)
    print (f"[Guardrails] Input after PII masking: {masked}")
    if contains_injection(masked):
        print("[Guardrails] Prompt injection detected — blocking request")
        return masked, False
    print("[Guardrails] Input passed guardrails (PII masked)")
    return masked, True
