# Synthetic coding evaluation fixtures

Proposed independent contribution to [issue #8](https://github.com/hanzoai/benchmarks/issues/8). This is a **local fixture/scoring lane**, not a complete research conformance harness and not a measured Hanzo model benchmark. It does not claim bounty approval or publish any evidence. The fixture examples are newly authored synthetic data; no third-party dataset, user content, model weights, or secrets are required.

## Run

Python 3.10+; the fixture runner and core tests use only the standard library.

```bash
python -m unittest discover -s coding-eval -v
python coding-eval/harness.py --candidate reference --out /tmp/coding-reference.json
python coding-eval/harness.py --candidate negative-control --out /tmp/coding-negative.json
```

On Windows replace `/tmp/...` with an output path outside the checkout. A deliberately limited `--max-cases 3` run writes a partial receipt and exits nonzero. The negative control is a deliberately incorrect local implementation, not a failed infrastructure run; a complete run can score poorly. Faulted cases are counted as zero for attempted accuracy, and coverage tracks successfully scored attempts separately.

The suite freezes its fixture IDs, data digest, seed (8128), split, scorer, attempt budget and settings. The runner records each raw attempt, score, error type, negative results, status, metrics, descriptive Wilson intervals and runtime provenance. The deterministic evidence digest excludes timestamps and run IDs. A matched comparison requires identical fixtures, settings and case order and complete execution. Local reference code is pinned by a source SHA-256, not a model checkpoint; no AI system is evaluated. The interval describes the fixture proportions and must not be generalized to model populations.

## Native SDK plan (offline)

Use the existing Python SDK, pinned to [aa08a54f](https://github.com/hanzoai/python-sdk/commit/aa08a54f559ffde0a5c5517286b9170786da0b16). Install both packages from that checkout, outside this repository:

```bash
git clone https://github.com/hanzoai/python-sdk.git ../python-sdk
git -C ../python-sdk checkout aa08a54f559ffde0a5c5517286b9170786da0b16
python -m pip install ../python-sdk/pkg/hanzo-login ../python-sdk/pkg/hanzo-research
python -m unittest discover -s coding-eval -v
python coding-eval/harness.py --candidate reference --out /tmp/coding-reference.json --sdk-plan /tmp/coding-plan.json
hanzo-research post /tmp/coding-plan.json --dry
```

`--sdk-plan` constructs `Benchmark`, `Split`, and `Run` via the native SDK and calls SDK provenance capture and canonicalization. It never constructs a live `Research` client or sends network requests. Local environment data omits hostname, paths, remote and branch in the wire plan. The native `Run.completion` is derived from answered/questions/ended; a faulted local run is retained explicitly in notes, and reads partial on the server when cases failed. The receipt is a local artifact, **not an API acceptance receipt**. SDK provenance is captured during plan creation, so create the plan immediately with output outside the repo; the local receipt separately records the environment at evaluation time. Review the resulting plan and get explicit maintainer authorization before any submission, public grant or readback. No API credentials are needed for fixture runs or plan construction.

The new GitHub Actions workflow requires the real pinned SDK; it fails rather than skipping SDK tests if installation fails. It uses read-only repository permissions and no secrets. Its run has not been verified in GitHub Actions yet.

## Scope and remaining work

- Implemented: synthetic coding fixture definitions, local scoring, deterministic raw receipts, controls, partial/faulted recording, matched comparison checks, local tests and proposed independent CI.
- SDK plan construction is written against the pinned SDK API; test requires the installed SDK and was not executed in the authoring environment.
- Not implemented: Rust parity, WAL replay, live idempotent writes, public readback, unauthorized public grant rejection, model checkpoints, other benchmark lanes, and HIP-wide migration. These remain in the umbrella issue and should be coordinated with maintainers and other contributors.
- No live upload, no private data publication, no bounty guarantee. Obtain scope and payment confirmation before requesting merge.
