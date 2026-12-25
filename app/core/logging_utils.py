"""Logging utilities with sensitive-data masking (JWT, passwords, secrets)."""

import logging
import re

_SENSITIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Mask Bearer JWT tokens
    (
        re.compile(r"(Bearer\s+)[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+", re.IGNORECASE),
        r"\1[MASKED_TOKEN]",
    ),
    # Mask standalone JWTs
    (
        re.compile(r"\beyJ[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\b"),
        "[MASKED_JWT]",
    ),
    # Mask password/secret fields in JSON or key=value logs
    (
        re.compile(r'(["\']?(?:password|secret_key|jwt_secret_key|access_token)["\']?\s*[:=]\s*["\']?)[^"\'\s,}]+', re.IGNORECASE),
        r"\1[MASKED]",
    ),
]


def mask_sensitive_text(text: str) -> str:
    """Redact tokens, passwords, and secrets from a log message."""
    masked = text
    for pattern, replacement in _SENSITIVE_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


class SensitiveDataFilter(logging.Filter):
    """Logging filter that masks sensitive credentials before output."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = mask_sensitive_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    mask_sensitive_text(a) if isinstance(a, str) else a
                    for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: mask_sensitive_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def get_security_logger(name: str = "esnaf_ai.security") -> logging.Logger:
    """Return a logger configured with SensitiveDataFilter."""
    logger = logging.getLogger(name)
    if not any(isinstance(f, SensitiveDataFilter) for f in logger.filters):
        logger.addFilter(SensitiveDataFilter())
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.addFilter(SensitiveDataFilter())
        formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger
