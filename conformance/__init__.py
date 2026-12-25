"""Public-data research evidence conformance harness for /v1/research (Issue #8).

Implements native SDK capture, RFC 8785 Python/Rust canonical parity, durable
offline WAL replay, idempotent /v1/research writes, public ?org= readback,
unauthorized public grant rejection, and multi-lane public fixture suites
(world-model, continual-learning, decision, and coding-eval).
"""
from __future__ import annotations

from .jcs import canonicalize, digest, number
from .lanes import LANES, compare_lane_receipts, evaluate_lane
from .ledger_harness import (
    ConformanceLedgerServer,
    DeniedGrantError,
    InvalidGrantError,
    PortableWal,
    run_sdk_conformance_demo,
)

__all__ = [
    "LANES",
    "ConformanceLedgerServer",
    "DeniedGrantError",
    "InvalidGrantError",
    "PortableWal",
    "canonicalize",
    "compare_lane_receipts",
    "digest",
    "evaluate_lane",
    "number",
    "run_sdk_conformance_demo",
]
