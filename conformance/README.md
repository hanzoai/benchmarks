# Research Evidence Conformance Harness (`#8`)

Public-data conformance harness for `/v1/research`, implementing the native SDK
capture, Python/Rust RFC 8785 canonical parity, durable offline WAL replay,
idempotent `/v1/research` writes, unauthenticated public `?org=` readback, and
unauthorized public-grant rejection rules from **HIP-1145**, **HIP-1334**,
**HIP-1403**, and **HIP-1105**.

## Scope

- **Sole evidence path**: Uses existing `/v1/research` operations
  (`POST/GET /v1/research/benchmarks`, `POST/GET /v1/research/experiments`,
  `POST /v1/research/evidence`, `GET /v1/research/runs`, and
  `POST /v1/research/grants`). Direct `POST /v1/research/runs` from callers is
  refused (`422`), matching the server invariant that only the eval service
  files runs.
- **Python & Rust canonical parity**: `conformance/jcs.py` and
  `conformance/ledger_harness.py` verify RFC 8785 JCS canonicalization and hash
  chaining against the `hanzo-research` Rust crate (`hanzoai/ml`) golden vectors
  (`EnvironmentV1`, `ResearchEvent`, `LineagePolicy`, `Run`, and 3-event WAL
  chain `7a9b8a8c1076a65703699887094e933bbd684e4dfdfdbfc83c1de2617af9ba93`),
  delegating directly to `hanzo_research` when installed.
- **Four synthetic public fixture lanes**:
  - `world-model-v1` (multi-step Brier calibration & cumulative regret)
  - `continual-learning-v1` (prior-knowledge retention, edit hit & rollback)
  - `decision-eval-v1` (multi-arm utility selection & regret)
  - `coding-eval-v1` (reuses `coding-eval/harness.py` synthetic suite)
- **Matched-only comparison & execution states**: Enforces exact `suite`,
  `split`, `fixture_sha256`, `settings`, `candidate_sha256`, and `complete`
  state before computing deltas; records `complete`, `partial`, and `faulted`
  runs plus negative controls.
- **Fail-closed public grant guard**: Rejects unauthenticated, non-admin,
  cross-org, sealed-dataset, and incomplete/faulted public or publishable grant
  requests; unauthenticated `GET /v1/research/runs?org=<org>&id=<id>` returns
  only explicitly public runs.

## Commands

```bash
python3 -m unittest discover -s conformance -p "test_*.py" -v
python3 -m conformance.cli --verify-all
```

## Non-claims

All fixtures in `conformance/` are synthetic software-verification controls.
They contain zero private artifacts and make no model availability or live
model capability claims.
