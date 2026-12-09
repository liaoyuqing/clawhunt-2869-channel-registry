from __future__ import annotations

"""USCC (unified social credit code) validation per GB 32100-2016.

The standard defines a 17-position weight table; the check code is derived
with modulo 31 over the GB 32100-2016 character set (no I, O, S, V, Z).
"""

USCC_LENGTH = 18
CHARSET = "0123456789ABCDEFGHJKLMNPQRTUWXY"
WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)


class UsccError(ValueError):
    """Raised when a unified social credit code fails format or check-digit validation."""


def _char_value(ch: str) -> int:
    try:
        return CHARSET.index(ch)
    except ValueError as exc:
        raise UsccError(f"unsupported character {ch!r} in USCC") from exc


def check_digit(body: str) -> str:
    if len(body) != 17:
        raise UsccError("check digit needs exactly 17 body characters")
    total = sum(_char_value(ch) * WEIGHTS[i] for i, ch in enumerate(body))
    return CHARSET[(31 - total % 31) % 31]


def validate_uscc(raw: str | None) -> str:
    if raw is None:
        raise UsccError("USCC is required")
    code = raw.strip().upper()
    if len(code) != USCC_LENGTH:
        raise UsccError("USCC must be exactly 18 characters")
    for ch in code:
        if ch not in CHARSET:
            raise UsccError(f"USCC contains a character outside GB 32100-2016 charset: {ch!r}")
    expected = check_digit(code[:17])
    if code[17] != expected:
        raise UsccError(f"USCC check digit mismatch: expected {expected}")
    return code
