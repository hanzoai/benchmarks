#!/usr/bin/env python3
"""Fail-closed CI & pre-publish guard for benchmark receipts, sealed datasets, and public claims.

Zero external dependencies (Python 3 stdlib only).

Enforces:
  1. Run Receipt Anti-Forgery (`hanzo-run-receipt/v1`, `hanzo-gen-eval/v*`, and receipt JSON/JSONL):
     - Verdict must be "VERIFIED" (unless under quarantined `unverified/` or `exploratory/` AND `"publishable": false`).
     - Refuses `url_class` in ("gateway", "mock") and `api.hanzo.ai` gateway-alias routing without a valid
       64-lowercase-hex non-zero `base_model_sha256` / `checkpoint_sha256`.
     - Refuses local-file attestation (`source_mode == "local_file"` or `origin == "local"`) claiming `VERIFIED`.
     - Refuses combined dropped-sample rate > 5%: `(infra_errors + contended) * 1000 > total * 50`.
     - Refuses post-hoc registration (`started_at <= registered_at`) and undeclared extra looks (`declared_m < server_looks`).
  2. Sealed Benchmark Leak Guard (JSON, JSONL, CSV, TSV, MD, MDX):
     - Refuses `"sealed": true` alongside `"trainable": true` or `"publishable": true`.
     - Refuses raw prompt/completion payloads (`prompt`, `completion`, `messages`, `raw_output`) in files
       referencing sealed benchmarks (`gpqa`, `ifbench`, `hle`, `livecodebench`, `swebench`,
       `terminal_bench`, `frontier_physics`, `aa_omniscience`).
  3. Markdown / Public Claim Guard (`.md`, `.mdx`):
     - Refuses benchmark claim rows citing `api.hanzo.ai` gateway aliases (e.g. `zen7/api.hanzo.ai`).
     - Refuses citing `retracted`, `CONSISTENT`, `SMOKE-ONLY`, `INVALID`, or `INCONCLUSIVE` receipts as verified results.
     - Refuses new SOTA / verified benchmark score table rows lacking a receipt SHA-256 or ledger run ID reference.
"""
from __future__ import annotations

import argparse
import csv
import dataclasses
import io
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
ZERO_SHA256 = "0" * 64
EMBEDDED_HEX64_RE = re.compile(r"(?<![0-9a-fA-F])[0-9a-f]{64}(?![0-9a-fA-F])")

RECEIPT_SCHEMA_RE = re.compile(
    r"^(?:hanzo-run-receipt/v\d+|hanzo-gen-eval/v[\w.-]+)$", re.IGNORECASE
)
QUARANTINE_DIRS = frozenset({"unverified", "exploratory"})
RAW_PAYLOAD_KEYS = frozenset({"prompt", "completion", "messages", "raw_output"})

SEALED_BENCHMARK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("gpqa", re.compile(r"(?<![a-z0-9])gpqa(?:[-_\s]?diamond)?(?![a-z0-9])", re.IGNORECASE)),
    ("ifbench", re.compile(r"(?<![a-z0-9])if[-_\s]?bench(?![a-z0-9])", re.IGNORECASE)),
    (
        "hle",
        re.compile(
            r"(?<![a-z0-9])(?:hle|humanity'?s[-_\s]+last[-_\s]+exam)(?![a-z0-9])",
            re.IGNORECASE,
        ),
    ),
    (
        "livecodebench",
        re.compile(r"(?<![a-z0-9])live[-_\s]?code[-_\s]?bench(?![a-z0-9])", re.IGNORECASE),
    ),
    ("swebench", re.compile(r"(?<![a-z0-9])swe[-_\s]?bench(?![a-z0-9])", re.IGNORECASE)),
    (
        "terminal_bench",
        re.compile(r"(?<![a-z0-9])terminal[-_\s]?bench(?![a-z0-9])", re.IGNORECASE),
    ),
    (
        "frontier_physics",
        re.compile(r"(?<![a-z0-9])frontier[-_\s]?physics(?![a-z0-9])", re.IGNORECASE),
    ),
    (
        "aa_omniscience",
        re.compile(r"(?<![a-z0-9])aa[-_\s]?omniscience(?![a-z0-9])", re.IGNORECASE),
    ),
)

GATEWAY_ALIAS_MODEL_RE = re.compile(
    r"(?<![a-z0-9._-])(?:[a-z0-9._-]+/api\.hanzo\.ai|api\.hanzo\.ai/zen\d*[a-z0-9._-]*)",
    re.IGNORECASE,
)
API_HANZO_HOST_RE = re.compile(r"(?<![a-z0-9.-])api\.hanzo\.ai(?![a-z0-9.-])", re.IGNORECASE)

BENCHMARK_CONTEXT_RE = re.compile(
    r"\b(?:benchmark|benchmarks|eval|evals|evaluation|score|scores|accuracy|pass@\d+"
    r"|mmlu|gpqa|aime|gsm8k|humaneval|arc-c|swebench|swe-bench|livecodebench|ifbench"
    r"|terminal[-_ ]bench|frontier[-_ ]physics|aa[-_ ]omniscience|hle|leaderboard"
    r"|throughput|tok/s|latency|p50|p95|p99|ttft|rps|tps|verified\s+score|sota"
    r"|state[- ]of[- ]the[- ]art|receipt|verdict|intelligence\s+parity)\b",
    re.IGNORECASE,
)
NON_BENCHMARK_HEADING_RE = re.compile(
    r"\b(?:pricing|hosted\s+api\s+pricing|rate\s+limits?|generations|api\s+endpoints?"
    r"|environment\s+variables|parameters|cli\s+options)\b",
    re.IGNORECASE,
)
RETRACTION_HEADING_RE = re.compile(
    r"\b(?:retracted|quarantined|invalidated|excluded|audit\s+log|known\s+issues?)\b",
    re.IGNORECASE,
)
VERIFIED_OR_SOTA_RE = re.compile(r"\b(?:verified|sota|state[- ]of[- ]the[- ]art)\b", re.IGNORECASE)
BENCHMARK_METRIC_RE = re.compile(
    r"(?:\d+(?:\.\d+)?%|\b\d+/\d+\b|\d+(?:\.\d+)?\s*(?:tok/s|t/s|ms|µs|us|ns|rps|tps|mb/s|gb/s)\b|\bpass@\d+\b)",
    re.IGNORECASE,
)

# Verdict / retraction tokens in Markdown benchmark rows.
MD_BAD_VERDICT_UPPER_RE = re.compile(r"(?<![A-Za-z0-9_-])(?:CONSISTENT|INVALID|INCONCLUSIVE)(?![A-Za-z0-9_-])")
MD_BAD_VERDICT_CI_RE = re.compile(r"(?<![A-Za-z0-9_-])(?:smoke[-_]only|retracted)(?![A-Za-z0-9_-])", re.IGNORECASE)
MD_VERDICT_CELL_BAD_RE = re.compile(
    r"(?<![A-Za-z0-9_-])(?:consistent|invalid|inconclusive|smoke[-_]only|retracted|unverified|unattested)(?![A-Za-z0-9_-])",
    re.IGNORECASE,
)
MD_VERDICT_HEADER_RE = re.compile(
    r"\b(?:verdict|status|attestation|gate|receipt\s+status)\b", re.IGNORECASE
)
MD_RECEIPT_HEADER_RE = re.compile(
    r"\b(?:receipt|sha-?256|ledger|run[\s_-]?id|attestation)\b", re.IGNORECASE
)

LEDGER_RUN_ID_RE = re.compile(
    r"(?:"
    r"(?<![A-Za-z0-9_-])run[-_][A-Za-z0-9][A-Za-z0-9_-]{5,}"
    r"|(?<![A-Za-z0-9_-])r\d+-[a-z0-9-]+-\d{8}T\d{6}Z-[0-9a-f]{4,}"
    r"|(?<![A-Za-z0-9_-])ledger:[A-Za-z0-9._:/-]{4,}"
    r"|/v1/(?:research|science)/runs/[A-Za-z0-9._-]{4,}"
    r"|\brun_id\s*[:=]\s*`?[A-Za-z0-9._:-]{6,}`?"
    r")",
    re.IGNORECASE,
)

PROVENANCE_LINE_RE = re.compile(
    r"\b(?:receipt|ledger|run[\s_-]?id|attestation|sha-?256|/v1/(?:research|science)/runs/)\b",
    re.IGNORECASE,
)

MD_SEALED_TRUE_RE = re.compile(r"""(?:"sealed"\s*:\s*true|\bsealed\s*:\s*true\b)""", re.IGNORECASE)
MD_TRAINABLE_OR_PUB_TRUE_RE = re.compile(
    r"""(?:"(?:trainable|publishable)"\s*:\s*true|\b(?:trainable|publishable)\s*:\s*true\b)""",
    re.IGNORECASE,
)
MD_RAW_KEY_RE = re.compile(
    r"""(?:"(?P<jkey>prompt|completion|messages|raw_output)"\s*:|^\s*(?P<ykey>prompt|completion|messages|raw_output)\s*:)""",
    re.IGNORECASE,
)
GENERIC_CHAT_SNIPPET_RE = re.compile(
    r"(?:/v1/chat/completions|/v1/messages|chat\.completions\.create|messages\.create)",
    re.IGNORECASE,
)

TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*)$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")

CHECKABLE_EXTENSIONS = frozenset({".json", ".jsonl", ".ndjson", ".md", ".mdx", ".csv", ".tsv"})
NESTED_CONTAINERS = (
    "attestation",
    "receipt",
    "provenance",
    "source",
    "ledger",
    "target",
    "endpoint",
    "engine",
    "serving",
    "identity",
    "model_identity",
    "checkpoint",
    "metadata",
    "samples",
    "counts",
    "stats",
    "summary",
    "metrics",
    "execution",
    "host_contention",
    "preregistration",
    "registration",
    "hypothesis",
    "timing",
    "timestamps",
    "sequential",
    "looks",
    "multiple_testing",
)


@dataclasses.dataclass(frozen=True)
class Violation:
    file: str
    rule: str
    message: str
    fix_hint: str
    line: int | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "file": self.file,
            "rule": self.rule,
            "message": self.message,
            "fix_hint": self.fix_hint,
        }
        if self.line is not None:
            out["line"] = self.line
        return out


def is_valid_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(HEX64_RE.match(value)) and value != ZERO_SHA256


def has_embedded_valid_sha256(text: str) -> bool:
    return any(m.group(0) != ZERO_SHA256 for m in EMBEDDED_HEX64_RE.finditer(text))


def has_receipt_or_run_ref(text: str) -> bool:
    return has_embedded_valid_sha256(text) or bool(LEDGER_RUN_ID_RE.search(text))


def is_non_bool_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def path_is_quarantined(rel_path: str) -> bool:
    parts = [p.lower() for p in Path(rel_path).as_posix().split("/")[:-1]]
    return any(p in QUARANTINE_DIRS for p in parts)


def find_sealed_benchmarks(text: str) -> list[str]:
    found: list[str] = []
    for name, pat in SEALED_BENCHMARK_PATTERNS:
        if pat.search(text):
            found.append(name)
    return found


def parse_timestamp(value: Any) -> float | None:
    if is_non_bool_number(value):
        v = float(value)
        if v > 1e12:
            v /= 1000.0
        return v
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith("Z") or raw.endswith("z"):
            raw = raw[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    return None


def iter_receipt_scopes(obj: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    scopes: list[tuple[str, dict[str, Any]]] = [("", obj)]
    for key in NESTED_CONTAINERS:
        val = obj.get(key)
        if isinstance(val, dict):
            scopes.append((f"{key}.", val))
    return scopes


def lookup_first(
    scopes: list[tuple[str, dict[str, Any]]], keys: tuple[str, ...]
) -> tuple[str | None, Any]:
    for prefix, d in scopes:
        for k in keys:
            if k in d:
                return (f"{prefix}{k}", d[k])
    return (None, None)


def lookup_all(
    scopes: list[tuple[str, dict[str, Any]]], keys: tuple[str, ...]
) -> list[tuple[str, Any]]:
    hits: list[tuple[str, Any]] = []
    for prefix, d in scopes:
        for k in keys:
            if k in d:
                hits.append((f"{prefix}{k}", d[k]))
    return hits


def is_run_receipt(obj: Any) -> bool:
    if not isinstance(obj, dict):
        return False
    for k in ("schema", "schema_version", "format", "kind", "receipt_type"):
        v = obj.get(k)
        if isinstance(v, str) and RECEIPT_SCHEMA_RE.match(v.strip()):
            return True
    if any(k in obj for k in ("verdict", "url_class", "source_mode", "declared_m", "server_looks")):
        return True
    if "infra_errors" in obj and any(
        k in obj for k in ("contended", "contended_samples", "host_contended", "total", "total_samples", "n_total", "n")
    ):
        return True
    for nested_key in ("attestation", "receipt", "preregistration"):
        sub = obj.get(nested_key)
        if isinstance(sub, dict) and any(
            k in sub for k in ("verdict", "url_class", "source_mode", "declared_m", "server_looks")
        ):
            return True
    return False


def has_receipt_schema(obj: dict[str, Any]) -> bool:
    for k in ("schema", "schema_version", "format", "kind", "receipt_type"):
        v = obj.get(k)
        if isinstance(v, str) and RECEIPT_SCHEMA_RE.match(v.strip()):
            return True
    return False


def extract_sample_counts(
    scopes: list[tuple[str, dict[str, Any]]]
) -> tuple[Any, Any, Any] | None:
    infra_keys = ("infra_errors",)
    contended_keys = ("contended", "contended_samples", "host_contended")
    total_keys = ("total", "total_samples", "n_total", "attempted", "sample_count", "n")
    for _, d in scopes:
        has_infra = any(k in d for k in infra_keys)
        has_contended = any(k in d for k in contended_keys)
        if has_infra or has_contended:
            infra = next((d[k] for k in infra_keys if k in d), 0)
            contended = next((d[k] for k in contended_keys if k in d), 0)
            total = next((d[k] for k in total_keys if k in d), None)
            if total is None:
                _, total = lookup_first(scopes, total_keys)
            return (infra, contended, total)
    return None


def check_run_receipt(
    obj: dict[str, Any], rel_path: str, line: int | None = None, strict: bool = False
) -> list[Violation]:
    violations: list[Violation] = []
    scopes = iter_receipt_scopes(obj)

    verdict_hits = lookup_all(scopes, ("verdict",))
    verdict = verdict_hits[0][1] if verdict_hits else None
    distinct_verdicts = {v for _, v in verdict_hits if v is not None}
    if len(distinct_verdicts) > 1:
        violations.append(
            Violation(
                file=rel_path,
                line=line,
                rule="receipt.conflicting_verdict",
                message=f"Receipt contains conflicting verdicts: {sorted(map(str, distinct_verdicts))}",
                fix_hint="Ensure a single canonical verdict field produced by /v1/science/review.",
            )
        )

    quarantined = path_is_quarantined(rel_path) and obj.get("publishable") is False
    claims_verified = verdict == "VERIFIED"

    if not claims_verified:
        if not quarantined:
            violations.append(
                Violation(
                    file=rel_path,
                    line=line,
                    rule="receipt.invalid_verdict",
                    message=(
                        f"Receipt verdict is {verdict!r}; only 'VERIFIED' receipts may be published "
                        "(INVALID, INCONCLUSIVE, SMOKE-ONLY, CONSISTENT, and missing verdicts are blocked)"
                    ),
                    fix_hint=(
                        'Re-run and attest via the Science Ledger to obtain verdict="VERIFIED", '
                        'or move to unverified/ or exploratory/ with "publishable": false.'
                    ),
                )
            )
        else:
            # Quarantined & explicitly marked publishable=false & NOT claiming VERIFIED.
            return violations

    # 1. url_class check (gateway / mock strictly forbidden).
    for key, val in lookup_all(scopes, ("url_class",)):
        if isinstance(val, str) and val.strip().lower() in ("gateway", "mock"):
            violations.append(
                Violation(
                    file=rel_path,
                    line=line,
                    rule="receipt.gateway_or_mock_url_class",
                    message=f"Receipt field {key}={val!r} is forbidden (gateway alias or mock run)",
                    fix_hint="Run directly against the serving engine (not gateway alias or mock) and verify /v1/learning/identity.",
                )
            )

    # 2. Checkpoint SHA validation & gateway-alias detection.
    sha_hits = lookup_all(scopes, ("base_model_sha256", "checkpoint_sha256"))
    valid_shas = [val for _, val in sha_hits if is_valid_sha256(val)]
    for key, val in sha_hits:
        if val is not None and not is_valid_sha256(val):
            violations.append(
                Violation(
                    file=rel_path,
                    line=line,
                    rule="receipt.invalid_checkpoint_sha",
                    message=f"Receipt field {key}={val!r} is not a valid 64-lowercase-hex non-zero SHA-256",
                    fix_hint="Record the exact 64-lowercase-hex SHA-256 returned by /v1/learning/identity.",
                )
            )

    for key, val in lookup_all(scopes, ("version", "model", "model_id", "endpoint", "base_url", "url", "api_base")):
        if isinstance(val, str) and API_HANZO_HOST_RE.search(val):
            if not valid_shas:
                violations.append(
                    Violation(
                        file=rel_path,
                        line=line,
                        rule="receipt.gateway_alias_without_checkpoint_sha",
                        message=(
                            f"Receipt field {key}={val!r} routes via api.hanzo.ai alias without a valid "
                            "64-lowercase-hex non-zero base_model_sha256 / checkpoint_sha256"
                        ),
                        fix_hint="Hit the serving engine directly and record its verified base_model_sha256 / checkpoint_sha256.",
                    )
                )

    if claims_verified and not valid_shas and (has_receipt_schema(obj) or strict):
        violations.append(
            Violation(
                file=rel_path,
                line=line,
                rule="receipt.missing_checkpoint_sha",
                message="VERIFIED receipt is missing a valid 64-lowercase-hex non-zero base_model_sha256 or checkpoint_sha256",
                fix_hint="Verify /v1/learning/identity before the run and embed base_model_sha256 or checkpoint_sha256 in the receipt.",
            )
        )

    # 3. Local-file attestation cannot claim VERIFIED.
    for key, val in lookup_all(scopes, ("source_mode", "origin")):
        if isinstance(val, str) and val.strip().lower() in ("local_file", "local-file", "local"):
            violations.append(
                Violation(
                    file=rel_path,
                    line=line,
                    rule="receipt.local_attestation_not_verifiable",
                    message=f"Local attestation ({key}={val!r}) cannot claim VERIFIED or be published",
                    fix_hint="Attest the run through the networked Science Ledger (/v1/science/review), never local_file mode.",
                )
            )

    # 4. Combined dropped-sample rate > 5%: (infra_errors + contended) * 1000 > total * 50.
    counts = extract_sample_counts(scopes)
    if counts is not None:
        infra_errors, contended, total = counts
        if (
            not is_non_bool_number(infra_errors)
            or not is_non_bool_number(contended)
            or (total is not None and not is_non_bool_number(total))
        ):
            violations.append(
                Violation(
                    file=rel_path,
                    line=line,
                    rule="receipt.invalid_sample_counts",
                    message=f"Non-numeric sample counts: infra_errors={infra_errors!r}, contended={contended!r}, total={total!r}",
                    fix_hint="Record integer counts for infra_errors, contended, and total.",
                )
            )
        else:
            dropped = infra_errors + contended
            if infra_errors < 0 or contended < 0 or total is None or total <= 0:
                if dropped > 0 or total is not None:
                    violations.append(
                        Violation(
                            file=rel_path,
                            line=line,
                            rule="receipt.dropped_sample_rate_exceeded",
                            message=f"Invalid sample totals (infra_errors={infra_errors}, contended={contended}, total={total})",
                            fix_hint="Ensure total > 0 and non-negative infra_errors / contended counts.",
                        )
                    )
            elif dropped * 1000 > total * 50:
                pct = (dropped / total) * 100.0
                violations.append(
                    Violation(
                        file=rel_path,
                        line=line,
                        rule="receipt.dropped_sample_rate_exceeded",
                        message=(
                            f"Combined dropped-sample rate exceeds 5%: "
                            f"({infra_errors} infra_errors + {contended} contended) / {total} = {pct:.2f}%"
                        ),
                        fix_hint="Re-run on a quiet host until (infra_errors + contended) / total <= 5.0%.",
                    )
                )

    # 5. Post-hoc registration: started_at <= registered_at.
    start_key, start_val = lookup_first(scopes, ("started_at", "run_started_at"))
    reg_key, reg_val = lookup_first(
        scopes, ("registered_at", "preregistered_at", "hypothesis_registered_at")
    )
    if start_val is not None and reg_val is not None:
        start_ts = parse_timestamp(start_val)
        reg_ts = parse_timestamp(reg_val)
        if start_ts is None or reg_ts is None:
            violations.append(
                Violation(
                    file=rel_path,
                    line=line,
                    rule="receipt.invalid_timestamp",
                    message=f"Unparseable registration/start timestamp: {start_key}={start_val!r}, {reg_key}={reg_val!r}",
                    fix_hint="Use ISO-8601 UTC timestamps (e.g. 2026-12-20T06:00:00Z) for registered_at and started_at.",
                )
            )
        elif start_ts <= reg_ts:
            violations.append(
                Violation(
                    file=rel_path,
                    line=line,
                    rule="receipt.post_hoc_registration",
                    message=f"Post-hoc registration rejected: {start_key} ({start_val}) <= {reg_key} ({reg_val})",
                    fix_hint="Pre-register hypothesis and expected run strictly BEFORE run start (started_at > registered_at).",
                )
            )

    # 6. Undeclared extra looks: declared_m < server_looks.
    _, declared_m = lookup_first(scopes, ("declared_m",))
    _, server_looks = lookup_first(scopes, ("server_looks",))
    if server_looks is not None:
        if (
            declared_m is None
            or not is_non_bool_number(declared_m)
            or not is_non_bool_number(server_looks)
        ):
            violations.append(
                Violation(
                    file=rel_path,
                    line=line,
                    rule="receipt.undeclared_extra_looks",
                    message=f"Invalid look counts: declared_m={declared_m!r}, server_looks={server_looks!r}",
                    fix_hint="Record integer declared_m >= server_looks from pre-registration.",
                )
            )
        elif declared_m < server_looks or (server_looks >= 1 and declared_m <= 0):
            violations.append(
                Violation(
                    file=rel_path,
                    line=line,
                    rule="receipt.undeclared_extra_looks",
                    message=f"Undeclared extra looks rejected: declared_m ({declared_m}) < server_looks ({server_looks})",
                    fix_hint="Do not publish peeking runs; declare all planned looks (declared_m >= server_looks) before measuring.",
                )
            )

    return violations


def walk_json_sealed_flags(
    node: Any,
    flags: dict[str, bool],
    sealed_refs: set[str],
    payload_keys: set[str],
) -> None:
    if isinstance(node, dict):
        if node.get("sealed") is True:
            flags["sealed"] = True
        if node.get("trainable") is True:
            flags["trainable"] = True
        if node.get("publishable") is True:
            flags["publishable"] = True
        for k, v in node.items():
            if isinstance(k, str):
                kl = k.lower()
                if kl in RAW_PAYLOAD_KEYS and v not in (None, "", [], {}):
                    payload_keys.add(kl)
                for bm in find_sealed_benchmarks(k):
                    sealed_refs.add(bm)
            walk_json_sealed_flags(v, flags, sealed_refs, payload_keys)
    elif isinstance(node, list):
        for item in node:
            walk_json_sealed_flags(item, flags, sealed_refs, payload_keys)
    elif isinstance(node, str):
        for bm in find_sealed_benchmarks(node):
            sealed_refs.add(bm)


def check_json_record_sealed(
    obj: Any,
    rel_path: str,
    file_sealed_refs: set[str],
    line: int | None = None,
) -> list[Violation]:
    violations: list[Violation] = []
    flags = {"sealed": False, "trainable": False, "publishable": False}
    sealed_refs = set(file_sealed_refs)
    payload_keys: set[str] = set()
    walk_json_sealed_flags(obj, flags, sealed_refs, payload_keys)

    if flags["sealed"] and (flags["trainable"] or flags["publishable"]):
        bad = [k for k in ("trainable", "publishable") if flags[k]]
        violations.append(
            Violation(
                file=rel_path,
                line=line,
                rule="sealed.trainable_or_publishable_conflict",
                message=f'Sealed benchmark record sets "sealed": true alongside {", ".join(bad)}=true',
                fix_hint='Sealed benchmark artifacts must strictly set "trainable": false and "publishable": false.',
            )
        )

    if sealed_refs and payload_keys:
        violations.append(
            Violation(
                file=rel_path,
                line=line,
                rule="sealed.raw_payload_leak",
                message=(
                    f"Raw payload field(s) {sorted(payload_keys)} found alongside sealed benchmark(s) "
                    f"{sorted(sealed_refs)}"
                ),
                fix_hint="Remove prompt/completion/messages/raw_output payloads before committing or publishing.",
            )
        )
    return violations


def check_json_file(path: Path, rel_path: str, strict: bool = False) -> list[Violation]:
    violations: list[Violation] = []
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [
            Violation(
                file=rel_path,
                rule="file.read_error",
                message=f"Could not read file: {exc}",
                fix_hint="Ensure the file is valid UTF-8 and readable.",
            )
        ]

    file_sealed_refs = set(find_sealed_benchmarks(rel_path))
    suffix = path.suffix.lower()

    if suffix in (".jsonl", ".ndjson"):
        records: list[tuple[int, Any]] = []
        whole_flags = {"sealed": False, "trainable": False, "publishable": False}
        whole_payload_keys: set[str] = set()
        for lineno, text in enumerate(raw.splitlines(), start=1):
            stripped = text.strip()
            if not stripped:
                continue
            try:
                rec = json.loads(stripped)
            except json.JSONDecodeError as exc:
                violations.append(
                    Violation(
                        file=rel_path,
                        line=lineno,
                        rule="file.invalid_json",
                        message=f"Malformed JSONL line: {exc}",
                        fix_hint="Fix invalid JSON syntax before publishing.",
                    )
                )
                continue
            records.append((lineno, rec))
            walk_json_sealed_flags(rec, whole_flags, file_sealed_refs, whole_payload_keys)

        file_conflict_reported = False
        for lineno, rec in records:
            rec_v = check_json_record_sealed(rec, rel_path, file_sealed_refs, line=lineno)
            if any(v.rule == "sealed.trainable_or_publishable_conflict" for v in rec_v):
                file_conflict_reported = True
            violations.extend(rec_v)
            if is_run_receipt(rec):
                violations.extend(check_run_receipt(rec, rel_path, line=lineno, strict=strict))

        if not file_conflict_reported and whole_flags["sealed"] and (
            whole_flags["trainable"] or whole_flags["publishable"]
        ):
            bad = [k for k in ("trainable", "publishable") if whole_flags[k]]
            violations.append(
                Violation(
                    file=rel_path,
                    rule="sealed.trainable_or_publishable_conflict",
                    message=f'JSONL file mixes "sealed": true with {", ".join(bad)}=true across records',
                    fix_hint='Sealed benchmark files must never mark any record "trainable": true or "publishable": true.',
                )
            )
        return violations

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return [
            Violation(
                file=rel_path,
                rule="file.invalid_json",
                message=f"Malformed JSON file: {exc}",
                fix_hint="Fix invalid JSON syntax before publishing.",
            )
        ]

    violations.extend(check_json_record_sealed(data, rel_path, file_sealed_refs))

    if isinstance(data, dict):
        if is_run_receipt(data):
            violations.extend(check_run_receipt(data, rel_path, strict=strict))
        else:
            for list_key in ("receipts", "runs"):
                items = data.get(list_key)
                if isinstance(items, list):
                    for item in items:
                        if is_run_receipt(item):
                            violations.extend(check_run_receipt(item, rel_path, strict=strict))
    elif isinstance(data, list):
        for item in data:
            if is_run_receipt(item):
                violations.extend(check_run_receipt(item, rel_path, strict=strict))

    return violations


def check_csv_file(path: Path, rel_path: str) -> list[Violation]:
    violations: list[Violation] = []
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [
            Violation(
                file=rel_path,
                rule="file.read_error",
                message=f"Could not read file: {exc}",
                fix_hint="Ensure the file is valid UTF-8 and readable.",
            )
        ]

    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    reader = csv.DictReader(io.StringIO(raw), delimiter=delimiter)
    if not reader.fieldnames:
        return violations

    headers_lower = [h.strip().lower() for h in reader.fieldnames if h]
    header_map = {h.strip().lower(): h for h in reader.fieldnames if h}

    sealed_refs = set(find_sealed_benchmarks(rel_path)) | set(find_sealed_benchmarks(raw))
    payload_cols = sorted(set(headers_lower) & RAW_PAYLOAD_KEYS)
    if sealed_refs and payload_cols:
        violations.append(
            Violation(
                file=rel_path,
                line=1,
                rule="sealed.raw_payload_leak",
                message=(
                    f"CSV/TSV columns {payload_cols} contain raw payloads in file referencing sealed "
                    f"benchmark(s) {sorted(sealed_refs)}"
                ),
                fix_hint="Drop prompt/completion/messages/raw_output columns from published sealed-benchmark tables.",
            )
        )

    truthy = {"true", "1", "yes"}
    if "sealed" in header_map and ("trainable" in header_map or "publishable" in header_map):
        for idx, row in enumerate(reader, start=2):
            sealed_val = (row.get(header_map["sealed"]) or "").strip().lower()
            if sealed_val not in truthy:
                continue
            bad = []
            for col in ("trainable", "publishable"):
                if col in header_map and (row.get(header_map[col]) or "").strip().lower() in truthy:
                    bad.append(col)
            if bad:
                violations.append(
                    Violation(
                        file=rel_path,
                        line=idx,
                        rule="sealed.trainable_or_publishable_conflict",
                        message=f"CSV/TSV row marks sealed=true alongside {', '.join(bad)}=true",
                        fix_hint="Set trainable=false and publishable=false on all sealed benchmark rows.",
                    )
                )

    return violations


def split_md_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def check_markdown_file(
    path: Path,
    rel_path: str,
    changed_lines: set[int] | None = None,
    strict: bool = False,
) -> list[Violation]:
    violations: list[Violation] = []
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [
            Violation(
                file=rel_path,
                rule="file.read_error",
                message=f"Could not read file: {exc}",
                fix_hint="Ensure the file is valid UTF-8 and readable.",
            )
        ]

    lines = raw.splitlines()
    n = len(lines)
    path_sealed_refs = set(find_sealed_benchmarks(rel_path))

    def line_in_scope(lineno: int) -> bool:
        return changed_lines is None or lineno in changed_lines

    # Pass 1: Fenced code blocks & frontmatter sealed leak checks.
    in_fence = False
    fence_char = ""
    fence_len = 0
    fence_start = 0
    fence_lines: list[tuple[int, str]] = []
    current_heading = ""
    fenced_line_nos: set[int] = set()

    # Check YAML frontmatter if present.
    fm_end = 0
    if lines and lines[0].strip() == "---":
        for idx in range(1, min(n, 120)):
            if lines[idx].strip() == "---":
                fm_end = idx + 1
                fm_block = "\n".join(lines[1:idx])
                if MD_SEALED_TRUE_RE.search(fm_block) and MD_TRAINABLE_OR_PUB_TRUE_RE.search(fm_block):
                    if any(line_in_scope(ln) for ln in range(1, fm_end + 1)):
                        violations.append(
                            Violation(
                                file=rel_path,
                                line=1,
                                rule="sealed.trainable_or_publishable_conflict",
                                message='Frontmatter marks "sealed: true" alongside trainable/publishable: true',
                                fix_hint="Sealed benchmark documents must set trainable: false and publishable: false.",
                            )
                        )
                break

    for idx, line in enumerate(lines, start=1):
        if idx <= fm_end:
            continue
        m_fence = FENCE_RE.match(line)
        if not in_fence and m_fence:
            in_fence = True
            fence_char = m_fence.group(1)[0]
            fence_len = len(m_fence.group(1))
            fence_start = idx
            fence_lines = []
            fenced_line_nos.add(idx)
            continue
        if in_fence:
            fenced_line_nos.add(idx)
            if m_fence and m_fence.group(1)[0] == fence_char and len(m_fence.group(1)) >= fence_len and not m_fence.group(2).strip():
                block_text = "\n".join(t for _, t in fence_lines)
                block_in_scope = any(line_in_scope(ln) for ln, _ in fence_lines) or line_in_scope(fence_start)
                if block_in_scope:
                    if MD_SEALED_TRUE_RE.search(block_text) and MD_TRAINABLE_OR_PUB_TRUE_RE.search(block_text):
                        violations.append(
                            Violation(
                                file=rel_path,
                                line=fence_start,
                                rule="sealed.trainable_or_publishable_conflict",
                                message='Code block contains "sealed": true alongside "trainable": true or "publishable": true',
                                fix_hint='Sealed benchmark artifacts must strictly set "trainable": false and "publishable": false.',
                            )
                        )
                    block_sealed = (
                        path_sealed_refs
                        | set(find_sealed_benchmarks(current_heading))
                        | set(find_sealed_benchmarks(block_text))
                    )
                    if block_sealed:
                        found_keys: set[str] = set()
                        first_key_line = fence_start
                        for ln, fline in fence_lines:
                            for km in MD_RAW_KEY_RE.finditer(fline):
                                k = (km.group("jkey") or km.group("ykey") or "").lower()
                                if k:
                                    if not found_keys:
                                        first_key_line = ln
                                    found_keys.add(k)
                        if found_keys:
                            is_generic_api_snippet = (
                                found_keys == {"messages"}
                                and bool(GENERIC_CHAT_SNIPPET_RE.search(block_text))
                                and not find_sealed_benchmarks(block_text)
                            )
                            if not is_generic_api_snippet:
                                violations.append(
                                    Violation(
                                        file=rel_path,
                                        line=first_key_line,
                                        rule="sealed.raw_payload_leak",
                                        message=(
                                            f"Raw payload field(s) {sorted(found_keys)} in fenced block referencing "
                                            f"sealed benchmark(s) {sorted(block_sealed)}"
                                        ),
                                        fix_hint="Remove raw prompt/completion/messages/raw_output payloads from published sealed-benchmark docs.",
                                    )
                                )
                in_fence = False
                fence_lines = []
            else:
                fence_lines.append((idx, line))
            continue

        m_head = HEADING_RE.match(line)
        if m_head:
            current_heading = m_head.group(2).strip()

    # Pass 2: Non-fenced lines — inline sealed conflict, explicit gateway-alias claims, and tables.
    # First group non-fenced lines by section so each table knows its own section provenance lines.
    sections: list[dict[str, Any]] = []
    cur_section: dict[str, Any] = {"heading": "", "start_line": 1, "lines": []}
    for idx, line in enumerate(lines, start=1):
        if idx <= fm_end or idx in fenced_line_nos:
            continue
        m_head = HEADING_RE.match(line)
        if m_head:
            sections.append(cur_section)
            cur_section = {"heading": m_head.group(2).strip(), "start_line": idx, "lines": []}
        else:
            cur_section["lines"].append((idx, line))
    sections.append(cur_section)

    for sec in sections:
        sec_heading: str = sec["heading"]
        sec_lines: list[tuple[int, str]] = sec["lines"]

        # Check non-fenced sealed+trainable inline text in section.
        for pos, (ln, txt) in enumerate(sec_lines):
            if not line_in_scope(ln):
                continue
            if MD_SEALED_TRUE_RE.search(txt):
                window = "\n".join(t for _, t in sec_lines[max(0, pos - 5) : min(len(sec_lines), pos + 6)])
                if MD_TRAINABLE_OR_PUB_TRUE_RE.search(window):
                    violations.append(
                        Violation(
                            file=rel_path,
                            line=ln,
                            rule="sealed.trainable_or_publishable_conflict",
                            message='Markdown contains "sealed": true alongside trainable/publishable: true',
                            fix_hint='Sealed benchmark artifacts must strictly set "trainable": false and "publishable": false.',
                        )
                    )

        # Parse tables within this section.
        table_line_nos: set[int] = set()
        tables: list[dict[str, Any]] = []
        i = 0
        while i < len(sec_lines):
            ln, txt = sec_lines[i]
            if (
                i + 1 < len(sec_lines)
                and "|" in txt
                and TABLE_SEP_RE.match(sec_lines[i + 1][1])
            ):
                header_ln, header_txt = ln, txt
                sep_ln = sec_lines[i + 1][0]
                table_line_nos.add(header_ln)
                table_line_nos.add(sep_ln)
                rows: list[tuple[int, str, list[str]]] = []
                j = i + 2
                while j < len(sec_lines):
                    r_ln, r_txt = sec_lines[j]
                    if not r_txt.strip() or "|" not in r_txt:
                        break
                    table_line_nos.add(r_ln)
                    rows.append((r_ln, r_txt, split_md_row(r_txt)))
                    j += 1
                tables.append(
                    {
                        "header_ln": header_ln,
                        "header_txt": header_txt,
                        "headers": split_md_row(header_txt),
                        "rows": rows,
                    }
                )
                i = j
            else:
                i += 1

        # Section-level provenance lines (non-table lines in the SAME subsection carrying receipt/run ref).
        sec_has_provenance = any(
            PROVENANCE_LINE_RE.search(txt) and has_receipt_or_run_ref(txt)
            for ln, txt in sec_lines
            if ln not in table_line_nos
        )

        # Also catch explicit model/api.hanzo.ai gateway alias claims in non-table prose/bullets.
        for ln, txt in sec_lines:
            if ln in table_line_nos or not line_in_scope(ln):
                continue
            if GATEWAY_ALIAS_MODEL_RE.search(txt):
                violations.append(
                    Violation(
                        file=rel_path,
                        line=ln,
                        rule="markdown.gateway_alias_claim",
                        message=f"Gateway-aliased benchmark claim rejected: {txt.strip()[:140]}",
                        fix_hint="Never cite api.hanzo.ai gateway aliases (e.g. zen7/api.hanzo.ai) as benchmark subjects; measure the serving engine directly.",
                    )
                )

        # Evaluate each table in this section.
        for tbl in tables:
            headers: list[str] = tbl["headers"]
            header_txt: str = tbl["header_txt"]
            is_bench_table = bool(BENCHMARK_CONTEXT_RE.search(header_txt)) or (
                bool(BENCHMARK_CONTEXT_RE.search(sec_heading))
                and not bool(NON_BENCHMARK_HEADING_RE.search(sec_heading))
            )
            verdict_col_idxs = {
                idx for idx, h in enumerate(headers) if MD_VERDICT_HEADER_RE.search(h)
            }
            receipt_col_idxs = {
                idx for idx, h in enumerate(headers) if MD_RECEIPT_HEADER_RE.search(h)
            }
            is_retraction_section = bool(RETRACTION_HEADING_RE.search(sec_heading))
            header_or_heading_verified = bool(
                VERIFIED_OR_SOTA_RE.search(sec_heading) or VERIFIED_OR_SOTA_RE.search(header_txt)
            )

            for r_ln, r_txt, cells in tbl["rows"]:
                if not line_in_scope(r_ln):
                    continue

                # 3a. Gateway-alias claim in table row.
                has_explicit_alias = bool(GATEWAY_ALIAS_MODEL_RE.search(r_txt))
                has_host_in_bench_row = (
                    is_bench_table
                    and bool(API_HANZO_HOST_RE.search(r_txt))
                    and (bool(BENCHMARK_METRIC_RE.search(r_txt)) or bool(BENCHMARK_CONTEXT_RE.search(r_txt)))
                )
                if has_explicit_alias or has_host_in_bench_row:
                    violations.append(
                        Violation(
                            file=rel_path,
                            line=r_ln,
                            rule="markdown.gateway_alias_claim",
                            message=f"Benchmark table row cites api.hanzo.ai gateway alias: {r_txt.strip()[:140]}",
                            fix_hint="Hit the serving engine directly and cite the verified checkpoint SHA-256 / ledger run ID instead of api.hanzo.ai.",
                        )
                    )

                if not is_bench_table:
                    continue

                # 3b. Unverified / retracted / CONSISTENT / SMOKE-ONLY / INVALID cited as verified result.
                bad_verdict_hit = bool(
                    MD_BAD_VERDICT_UPPER_RE.search(r_txt) or MD_BAD_VERDICT_CI_RE.search(r_txt)
                )
                if not bad_verdict_hit and verdict_col_idxs:
                    for col_idx in verdict_col_idxs:
                        if col_idx < len(cells) and MD_VERDICT_CELL_BAD_RE.search(cells[col_idx]):
                            bad_verdict_hit = True
                            break

                row_claims_verified = bool(VERIFIED_OR_SOTA_RE.search(r_txt))
                if bad_verdict_hit and (not is_retraction_section or row_claims_verified):
                    violations.append(
                        Violation(
                            file=rel_path,
                            line=r_ln,
                            rule="markdown.unverified_receipt_as_verified",
                            message=f"Benchmark table row cites unverified/retracted/CONSISTENT/SMOKE-ONLY/INVALID receipt: {r_txt.strip()[:140]}",
                            fix_hint="Remove unverified/retracted rows from published benchmark tables; only VERIFIED network-attested receipts may be published.",
                        )
                    )

                # 3c. New SOTA / verified benchmark score must carry a receipt SHA-256 or ledger run ID.
                has_score = bool(BENCHMARK_METRIC_RE.search(r_txt))
                requires_receipt_ref = has_score and (
                    row_claims_verified or header_or_heading_verified or strict
                )
                if requires_receipt_ref and not is_retraction_section:
                    if receipt_col_idxs:
                        has_ref = any(
                            col_idx < len(cells) and has_receipt_or_run_ref(cells[col_idx])
                            for col_idx in receipt_col_idxs
                        ) or has_receipt_or_run_ref(r_txt)
                    else:
                        has_ref = has_receipt_or_run_ref(r_txt) or sec_has_provenance
                    if not has_ref:
                        violations.append(
                            Violation(
                                file=rel_path,
                                line=r_ln,
                                rule="markdown.missing_receipt_reference",
                                message=f"SOTA/verified benchmark row lacks a receipt SHA-256 or ledger run ID: {r_txt.strip()[:140]}",
                                fix_hint=(
                                    "Add the 64-hex receipt SHA-256 or Science Ledger run ID (e.g. run_... or "
                                    "/v1/research/runs/...) to the row or section provenance line."
                                ),
                            )
                        )

    return violations


def git_changed_files_and_lines(
    repo_root: Path, diff_base: str | None, staged: bool
) -> tuple[list[str], dict[str, set[int]]]:
    def run_git(args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "-C", str(repo_root), *args],
            text=True,
            capture_output=True,
            check=False,
        )

    if staged:
        diff_args = ["diff", "--cached"]
    else:
        assert diff_base is not None
        # Prefer three-dot merge-base diff for PRs; fall back to two-dot if merge-base is unavailable.
        probe = run_git(["merge-base", diff_base, "HEAD"])
        range_spec = f"{diff_base}...HEAD" if probe.returncode == 0 else f"{diff_base}..HEAD"
        diff_args = ["diff", range_spec]

    name_proc = run_git([*diff_args, "--name-only", "--diff-filter=AM"])
    if name_proc.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(diff_args)} failed (exit {name_proc.returncode}): {name_proc.stderr.strip()}"
        )
    files = [line.strip() for line in name_proc.stdout.splitlines() if line.strip()]

    changed_lines: dict[str, set[int]] = {}
    hunk_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
    for rel in files:
        if Path(rel).suffix.lower() not in (".md", ".mdx"):
            continue
        u0_proc = run_git([*diff_args, "-U0", "--", rel])
        if u0_proc.returncode != 0:
            continue
        added: set[int] = set()
        for line in u0_proc.stdout.splitlines():
            m = hunk_re.match(line)
            if m:
                start = int(m.group(1))
                count = int(m.group(2)) if m.group(2) is not None else 1
                for ln in range(start, start + count):
                    added.add(ln)
        if added:
            changed_lines[rel] = added

    return files, changed_lines


def detect_repo_root(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return Path(proc.stdout.strip()).resolve()
    return Path.cwd().resolve()


def evaluate_files(
    repo_root: Path,
    rel_paths: list[str],
    changed_lines_map: dict[str, set[int]] | None = None,
    strict: bool = False,
) -> tuple[list[str], list[Violation]]:
    checked: list[str] = []
    violations: list[Violation] = []
    seen: set[str] = set()

    for raw_p in rel_paths:
        p = Path(raw_p)
        abs_p = p.resolve() if p.is_absolute() else (repo_root / p).resolve()
        try:
            rel = abs_p.relative_to(repo_root).as_posix()
        except ValueError:
            rel = p.as_posix()

        if rel in seen:
            continue
        seen.add(rel)

        if not abs_p.is_file():
            violations.append(
                Violation(
                    file=rel,
                    rule="file.not_found",
                    message=f"Target file does not exist: {rel}",
                    fix_hint="Pass existing file paths or a valid git --diff-base ref.",
                )
            )
            continue

        suffix = abs_p.suffix.lower()
        if suffix not in CHECKABLE_EXTENSIONS:
            continue

        checked.append(rel)
        if suffix in (".json", ".jsonl", ".ndjson"):
            violations.extend(check_json_file(abs_p, rel, strict=strict))
        elif suffix in (".csv", ".tsv"):
            violations.extend(check_csv_file(abs_p, rel))
        elif suffix in (".md", ".mdx"):
            cl = changed_lines_map.get(rel) if changed_lines_map is not None else None
            violations.extend(check_markdown_file(abs_p, rel, changed_lines=cl, strict=strict))

    return checked, violations


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Fail-closed benchmark publish gate (anti-forgery, sealed leak guard, markdown claim guard)."
    )
    p.add_argument(
        "--diff-base",
        help="Git ref (e.g. origin/main) to diff against; checks only added/modified files (and changed lines in Markdown).",
    )
    p.add_argument(
        "--staged",
        action="store_true",
        help="Check git staged (added/modified) files for pre-commit enforcement.",
    )
    p.add_argument(
        "--files",
        nargs="+",
        default=[],
        help="Explicit file path(s) to check.",
    )
    p.add_argument(
        "--strict",
        action="store_true",
        help="Require receipt SHA-256 / ledger run ID on all benchmark score rows and checkpoint SHA on all VERIFIED receipts.",
    )
    p.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Emit machine-readable JSON summary to stdout.",
    )
    p.add_argument(
        "--repo-root",
        help="Repository root directory (defaults to git top-level or current working directory).",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = detect_repo_root(args.repo_root)

    rel_paths: list[str] = list(args.files)
    changed_lines_map: dict[str, set[int]] | None = None

    if args.diff_base or args.staged:
        try:
            diff_files, diff_lines = git_changed_files_and_lines(
                repo_root, args.diff_base, args.staged
            )
        except RuntimeError as exc:
            if args.json_output:
                print(json.dumps({"passed": False, "error": str(exc)}, indent=2))
            else:
                print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        rel_paths.extend(diff_files)
        changed_lines_map = diff_lines

    if not rel_paths and not args.diff_base and not args.staged:
        parser.error("Provide --diff-base <ref>, --staged, or --files <path...>.")

    checked, violations = evaluate_files(
        repo_root=repo_root,
        rel_paths=rel_paths,
        changed_lines_map=changed_lines_map,
        strict=args.strict,
    )

    passed = len(violations) == 0
    if args.json_output:
        payload = {
            "passed": passed,
            "checked_files": checked,
            "violation_count": len(violations),
            "violations": [v.to_dict() for v in violations],
        }
        print(json.dumps(payload, indent=2))
    else:
        if passed:
            print(f"PASS: publish gate verified {len(checked)} file(s), 0 violations.")
        else:
            print(
                f"FAIL: publish gate found {len(violations)} violation(s) across {len(checked)} checked file(s):",
                file=sys.stderr,
            )
            for v in violations:
                loc = f"{v.file}:{v.line}" if v.line is not None else v.file
                print(f"  [{v.rule}] {loc}\n    {v.message}\n    Fix: {v.fix_hint}", file=sys.stderr)

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
