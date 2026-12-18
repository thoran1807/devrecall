"""Scrub credentials from logs before they reach the LLM, team memory or the network."""
import re

MASK = "[REDACTED]"

_PATTERNS = [
    # private key blocks
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S), MASK),
    # credentials inside URLs: scheme://user:pass@host
    (re.compile(r"(?<=://)[^\s:/@]+:[^\s@/]+(?=@)"), MASK),
    # Authorization headers / bearer tokens
    (re.compile(r"(?i)\b(bearer|basic|token)\s+[A-Za-z0-9._~+/=-]{12,}"), r"\1 " + MASK),
    # key=value / key: value secrets (password, api_key, secret, token, ...)
    (re.compile(r"(?i)\b([\w.-]*(?:passw(?:or)?d|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|credentials?)[\w.-]*)"
                r"(\s*[:=]\s*)(['\"]?)[^\s'\",;&]{6,}\3"), r"\1\2\3" + MASK + r"\3"),
    # well-known token formats
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), MASK),                         # AWS access key id
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b"), MASK),  # GitHub
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"), MASK),                          # Slack
    (re.compile(r"\b(?:sk|gsk|band_a)_[A-Za-z0-9_-]{16,}"), MASK),                   # Groq, Band
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"), MASK),                                  # OpenAI-style
    (re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), MASK),                                # Google API key
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), MASK),  # JWT
]


def redact(text: str) -> str:
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text
