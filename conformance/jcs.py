"""RFC 8785 JSON Canonicalization Scheme (JCS) matching hanzo-research Python & Rust."""
from __future__ import annotations

import dataclasses
import enum
import hashlib
import math
from typing import Any

_ESCAPES = {
    '"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f",
    "\n": "\\n", "\r": "\\r", "\t": "\\t",
}


def _utf16_key(s: str) -> bytes:
    return s.encode("utf-16-be")


def number(x: int | float) -> str:
    """Format finite JSON number per ECMAScript / RFC 8785 section 3.2.2.3."""
    if isinstance(x, bool):
        raise TypeError("boolean is not a JSON number")
    if isinstance(x, int) and abs(x) <= 2**53:
        return str(x)
    f = float(x)
    if not math.isfinite(f):
        raise ValueError(f"non-finite number: {f!r}")
    if f == 0.0:
        return "0"
    sign = "-" if f < 0 else ""
    mantissa, _, exp = repr(abs(f)).partition("e")
    whole, _, frac = mantissa.partition(".")
    every = whole + frac
    digits = every.lstrip("0")
    n = len(whole) + int(exp or 0) - (len(every) - len(digits))
    digits = digits.rstrip("0")
    k = len(digits)
    if k <= n <= 21:
        return sign + digits + ("0" * (n - k))
    if 0 < n <= 21:
        return sign + digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return sign + "0." + ("0" * (-n)) + digits
    e = n - 1
    mark = "+" if e > 0 else "-"
    head = digits if k == 1 else f"{digits[0]}.{digits[1:]}"
    return f"{sign}{head}e{mark}{abs(e)}"


def _plain(v: Any) -> Any:
    if dataclasses.is_dataclass(v) and not isinstance(v, type):
        fn = getattr(v, "dump", None)
        return _plain(fn() if callable(fn) else dataclasses.asdict(v))
    if isinstance(v, enum.Enum):
        return _plain(v.value)
    if isinstance(v, dict):
        return {str(k): _plain(val) for k, val in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


def _escape_str(s: str) -> str:
    out = ['"']
    for ch in s:
        if ch in _ESCAPES:
            out.append(_ESCAPES[ch])
        elif ord(ch) < 0x20:
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _write(v: Any, out: list[str]) -> None:
    if v is None:
        out.append("null")
    elif v is True:
        out.append("true")
    elif v is False:
        out.append("false")
    elif isinstance(v, (int, float)):
        out.append(number(v))
    elif isinstance(v, str):
        out.append(_escape_str(v))
    elif isinstance(v, list):
        out.append("[")
        for i, item in enumerate(v):
            if i:
                out.append(",")
            _write(item, out)
        out.append("]")
    elif isinstance(v, dict):
        out.append("{")
        for i, k in enumerate(sorted(v.keys(), key=_utf16_key)):
            if i:
                out.append(",")
            out.append(_escape_str(k))
            out.append(":")
            _write(v[k], out)
        out.append("}")
    else:
        raise TypeError(f"unsupported JCS type: {type(v)!r}")


def canonicalize(value: Any) -> bytes:
    """Return RFC 8785 canonical UTF-8 bytes (delegates to hanzo_research when present)."""
    try:
        from hanzo_research.canonical import canonicalize as sdk_canonicalize
        return sdk_canonicalize(value)
    except ImportError:
        out: list[str] = []
        _write(_plain(value), out)
        return "".join(out).encode("utf-8")


def digest(value: Any) -> str:
    """Return lowercase 64-hex SHA-256 over RFC 8785 canonical bytes."""
    return hashlib.sha256(canonicalize(value)).hexdigest()
