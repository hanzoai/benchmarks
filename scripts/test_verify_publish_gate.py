#!/usr/bin/env python3
"""Unit tests for scripts/verify_publish_gate.py (Layer 5b fail-closed publish gate)."""
from __future__ import annotations

import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_publish_gate as gate  # noqa: E402

VALID_SHA = "4ed2cf1306d3d77ade6da7006d7587b53c0a9e43ce9f1ff8e09e6ccdc71b2d11"
ZERO_SHA = "0" * 64


def make_valid_receipt(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "schema": "hanzo-run-receipt/v1",
        "run_id": "run_20261220_gpqa_001",
        "verdict": "VERIFIED",
        "url_class": "direct",
        "source_mode": "network",
        "model": "zen7-35b-a3b",
        "base_model_sha256": VALID_SHA,
        "total": 100,
        "infra_errors": 2,
        "contended": 3,
        "registered_at": "2026-12-20T05:00:00Z",
        "started_at": "2026-12-20T05:05:00Z",
        "declared_m": 2,
        "server_looks": 2,
    }
    base.update(overrides)
    return base


class RunReceiptAntiForgeryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_json(self, rel: str, payload: object) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return p

    def test_valid_verified_network_attested_receipt_passes(self) -> None:
        self.write_json("results/gpqa_receipt.json", make_valid_receipt())
        checked, violations = gate.evaluate_files(self.root, ["results/gpqa_receipt.json"])
        self.assertEqual(checked, ["results/gpqa_receipt.json"])
        self.assertEqual(violations, [])

    def test_valid_gen_eval_receipt_with_checkpoint_sha_passes(self) -> None:
        rec = make_valid_receipt(schema="hanzo-gen-eval/v2", checkpoint_sha256=VALID_SHA)
        rec.pop("base_model_sha256", None)
        self.write_json("results/gen_eval.json", rec)
        _, violations = gate.evaluate_files(self.root, ["results/gen_eval.json"])
        self.assertEqual(violations, [])

    def test_rejects_non_verified_verdicts(self) -> None:
        for bad_verdict in ("INVALID", "INCONCLUSIVE", "SMOKE-ONLY", "CONSISTENT", "", None):
            rel = f"results/verdict_{bad_verdict or 'none'}.json"
            rec = make_valid_receipt(verdict=bad_verdict)
            if bad_verdict is None:
                rec.pop("verdict", None)
            self.write_json(rel, rec)
            _, violations = gate.evaluate_files(self.root, [rel])
            rules = {v.rule for v in violations}
            self.assertIn("receipt.invalid_verdict", rules, f"expected rejection for verdict={bad_verdict!r}")

    def test_quarantine_exemption_requires_both_path_and_publishable_false(self) -> None:
        # Allowed: quarantined path AND publishable=false AND not claiming VERIFIED
        for qdir in ("unverified", "exploratory", "runs/unverified"):
            rel = f"{qdir}/smoke.json"
            self.write_json(rel, make_valid_receipt(verdict="SMOKE-ONLY", publishable=False))
            _, violations = gate.evaluate_files(self.root, [rel])
            self.assertEqual(violations, [], f"expected quarantined file {rel} to pass")

        # Rejected: quarantined path WITHOUT publishable=false
        self.write_json("unverified/missing_flag.json", make_valid_receipt(verdict="CONSISTENT"))
        _, violations = gate.evaluate_files(self.root, ["unverified/missing_flag.json"])
        self.assertIn("receipt.invalid_verdict", {v.rule for v in violations})

        # Rejected: non-quarantined path WITH publishable=false
        self.write_json("results/not_quarantined.json", make_valid_receipt(verdict="CONSISTENT", publishable=False))
        _, violations = gate.evaluate_files(self.root, ["results/not_quarantined.json"])
        self.assertIn("receipt.invalid_verdict", {v.rule for v in violations})

        # Rejected: quarantined path claiming VERIFIED via gateway (forgery never allowed)
        self.write_json(
            "unverified/forged_verified.json",
            make_valid_receipt(verdict="VERIFIED", publishable=False, url_class="gateway"),
        )
        _, violations = gate.evaluate_files(self.root, ["unverified/forged_verified.json"])
        self.assertIn("receipt.gateway_or_mock_url_class", {v.rule for v in violations})

    def test_rejects_gateway_and_mock_url_class(self) -> None:
        for bad_class in ("gateway", "mock", "GATEWAY", "Mock"):
            rel = f"results/url_{bad_class}.json"
            self.write_json(rel, make_valid_receipt(url_class=bad_class))
            _, violations = gate.evaluate_files(self.root, [rel])
            self.assertIn("receipt.gateway_or_mock_url_class", {v.rule for v in violations})

    def test_rejects_api_hanzo_ai_alias_without_valid_checkpoint_sha(self) -> None:
        rec = make_valid_receipt(model="zen7/api.hanzo.ai", base_model_sha256=ZERO_SHA)
        self.write_json("results/alias_zero.json", rec)
        _, violations = gate.evaluate_files(self.root, ["results/alias_zero.json"])
        rules = {v.rule for v in violations}
        self.assertIn("receipt.invalid_checkpoint_sha", rules)
        self.assertIn("receipt.gateway_alias_without_checkpoint_sha", rules)

        rec2 = make_valid_receipt(version="api.hanzo.ai/v1/zen7")
        rec2.pop("base_model_sha256", None)
        self.write_json("results/alias_missing_sha.json", rec2)
        _, violations2 = gate.evaluate_files(self.root, ["results/alias_missing_sha.json"])
        self.assertIn("receipt.gateway_alias_without_checkpoint_sha", {v.rule for v in violations2})

    def test_rejects_local_file_attestation_claiming_verified(self) -> None:
        self.write_json("results/local1.json", make_valid_receipt(source_mode="local_file"))
        _, v1 = gate.evaluate_files(self.root, ["results/local1.json"])
        self.assertIn("receipt.local_attestation_not_verifiable", {v.rule for v in v1})

        self.write_json("results/local2.json", make_valid_receipt(origin="local"))
        _, v2 = gate.evaluate_files(self.root, ["results/local2.json"])
        self.assertIn("receipt.local_attestation_not_verifiable", {v.rule for v in v2})

    def test_dropped_sample_rate_threshold_exact(self) -> None:
        # 2% + 3% = 5.0% -> PASS (5000 > 5000 is False)
        self.write_json("results/drop_5pct.json", make_valid_receipt(total=100, infra_errors=2, contended=3))
        _, v_ok = gate.evaluate_files(self.root, ["results/drop_5pct.json"])
        self.assertEqual(v_ok, [])

        # 3% + 3% = 6.0% -> REJECTED
        self.write_json("results/drop_6pct.json", make_valid_receipt(total=100, infra_errors=3, contended=3))
        _, v_bad = gate.evaluate_files(self.root, ["results/drop_6pct.json"])
        self.assertIn("receipt.dropped_sample_rate_exceeded", {v.rule for v in v_bad})

        # 5.1% (26 + 25 / 1000) -> REJECTED
        self.write_json("results/drop_51.json", make_valid_receipt(total=1000, infra_errors=26, contended=25))
        _, v_51 = gate.evaluate_files(self.root, ["results/drop_51.json"])
        self.assertIn("receipt.dropped_sample_rate_exceeded", {v.rule for v in v_51})

    def test_rejects_post_hoc_registration_and_undeclared_looks(self) -> None:
        # started_at == registered_at -> REJECTED
        self.write_json(
            "results/posthoc_eq.json",
            make_valid_receipt(registered_at="2026-12-20T05:00:00Z", started_at="2026-12-20T05:00:00Z"),
        )
        _, v_eq = gate.evaluate_files(self.root, ["results/posthoc_eq.json"])
        self.assertIn("receipt.post_hoc_registration", {v.rule for v in v_eq})

        # started_at < registered_at -> REJECTED
        self.write_json(
            "results/posthoc_lt.json",
            make_valid_receipt(registered_at="2026-12-20T06:00:00Z", started_at="2026-12-20T05:00:00Z"),
        )
        _, v_lt = gate.evaluate_files(self.root, ["results/posthoc_lt.json"])
        self.assertIn("receipt.post_hoc_registration", {v.rule for v in v_lt})

        # declared_m < server_looks -> REJECTED
        self.write_json("results/peeking.json", make_valid_receipt(declared_m=1, server_looks=2))
        _, v_peek = gate.evaluate_files(self.root, ["results/peeking.json"])
        self.assertIn("receipt.undeclared_extra_looks", {v.rule for v in v_peek})

    def test_nested_receipt_fields_and_malformed_json_fail_closed(self) -> None:
        nested = {
            "schema": "hanzo-run-receipt/v1",
            "verdict": "VERIFIED",
            "identity": {"base_model_sha256": VALID_SHA},
            "attestation": {"source_mode": "local_file"},
            "samples": {"total": 100, "infra_errors": 4, "contended": 2},
            "preregistration": {
                "registered_at": "2026-12-20T06:00:00Z",
                "started_at": "2026-12-20T05:59:00Z",
                "declared_m": 1,
                "server_looks": 3,
            },
        }
        self.write_json("results/nested_bad.json", nested)
        _, violations = gate.evaluate_files(self.root, ["results/nested_bad.json"])
        rules = {v.rule for v in violations}
        self.assertIn("receipt.local_attestation_not_verifiable", rules)
        self.assertIn("receipt.dropped_sample_rate_exceeded", rules)
        self.assertIn("receipt.post_hoc_registration", rules)
        self.assertIn("receipt.undeclared_extra_looks", rules)

        bad_path = self.root / "results" / "broken.json"
        bad_path.write_text("{not valid json", encoding="utf-8")
        _, v_broken = gate.evaluate_files(self.root, ["results/broken.json"])
        self.assertIn("file.invalid_json", {v.rule for v in v_broken})


class SealedBenchmarkLeakGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_text(self, rel: str, content: str) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def test_rejects_sealed_with_trainable_or_publishable_true(self) -> None:
        self.write_text(
            "unverified/sealed_trainable.json",
            json.dumps({"benchmark": "gpqa", "sealed": True, "trainable": True}),
        )
        _, v1 = gate.evaluate_files(self.root, ["unverified/sealed_trainable.json"])
        self.assertIn("sealed.trainable_or_publishable_conflict", {v.rule for v in v1})

        self.write_text(
            "results/sealed_pub.jsonl",
            '{"benchmark": "hle", "sealed": true}\n{"id": 1, "publishable": true}\n',
        )
        _, v2 = gate.evaluate_files(self.root, ["results/sealed_pub.jsonl"])
        self.assertIn("sealed.trainable_or_publishable_conflict", {v.rule for v in v2})

        self.write_text(
            "results/sealed.csv",
            "benchmark,sealed,trainable,publishable\ngpqa,true,true,false\n",
        )
        _, v3 = gate.evaluate_files(self.root, ["results/sealed.csv"])
        self.assertIn("sealed.trainable_or_publishable_conflict", {v.rule for v in v3})

    def test_rejects_raw_payloads_for_every_sealed_benchmark(self) -> None:
        sealed_names = (
            "gpqa",
            "ifbench",
            "hle",
            "livecodebench",
            "swebench",
            "terminal_bench",
            "frontier_physics",
            "aa_omniscience",
        )
        payload_fields = ("prompt", "completion", "messages", "raw_output")
        for idx, bm in enumerate(sealed_names):
            field = payload_fields[idx % len(payload_fields)]
            rel = f"results/{bm}_leak.json"
            self.write_text(
                rel,
                json.dumps(
                    {
                        "benchmark": bm,
                        "sealed": True,
                        "trainable": False,
                        "publishable": False,
                        field: "secret sealed question text",
                    }
                ),
            )
            _, violations = gate.evaluate_files(self.root, [rel])
            self.assertIn("sealed.raw_payload_leak", {v.rule for v in violations}, f"missed leak for {bm}/{field}")

    def test_rejects_sealed_csv_raw_payload_columns(self) -> None:
        self.write_text(
            "results/gpqa_dump.csv",
            "id,benchmark,prompt,completion\n1,gpqa-diamond,Question A,Answer B\n",
        )
        _, violations = gate.evaluate_files(self.root, ["results/gpqa_dump.csv"])
        self.assertIn("sealed.raw_payload_leak", {v.rule for v in violations})

    def test_allows_sealed_summary_without_raw_payload_and_non_trainable(self) -> None:
        self.write_text(
            "results/gpqa_summary.json",
            json.dumps(
                {
                    "benchmark": "gpqa-diamond",
                    "sealed": True,
                    "trainable": False,
                    "publishable": False,
                    "score": 0.763,
                    "n": 198,
                }
            ),
        )
        _, violations = gate.evaluate_files(self.root, ["results/gpqa_summary.json"])
        self.assertEqual(violations, [])


class MarkdownClaimGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_md(self, rel: str, content: str) -> Path:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def test_rejects_gateway_alias_markdown_claim(self) -> None:
        self.write_md(
            "REPORT.md",
            f"""# Frontier Benchmarks

## Verified Scores

| Benchmark | Model | Score | Receipt |
|---|---|---|---|
| GPQA Diamond | `zen7/api.hanzo.ai` | 76.3% | `{VALID_SHA}` |
""",
        )
        _, violations = gate.evaluate_files(self.root, ["REPORT.md"])
        self.assertIn("markdown.gateway_alias_claim", {v.rule for v in violations})

    def test_rejects_unverified_or_retracted_receipt_in_table(self) -> None:
        self.write_md(
            "BAD_VERDICTS.md",
            f"""## Verified Benchmarks

| Benchmark | Model | Score | Verdict | Receipt |
|---|---|---|---|---|
| GPQA Diamond | zen7-35b-a3b | 76.3% | CONSISTENT | `{VALID_SHA}` |
| AIME 2025 | zen7-35b-a3b | 66.7% | SMOKE-ONLY | `{VALID_SHA}` |
| LiveCodeBench | zen7-35b-a3b | 46.7% | INVALID | `{VALID_SHA}` |
| SWE-bench | zen7-35b-a3b | 45.0% | retracted receipt | `{VALID_SHA}` |
""",
        )
        _, violations = gate.evaluate_files(self.root, ["BAD_VERDICTS.md"])
        bad_rows = [v for v in violations if v.rule == "markdown.unverified_receipt_as_verified"]
        self.assertEqual(len(bad_rows), 4)

    def test_rejects_verified_sota_score_without_receipt_reference(self) -> None:
        self.write_md(
            "NO_RECEIPT.md",
            """## Verified SOTA Benchmark Results

| Benchmark | Model | Verified Score |
|---|---|---:|
| GPQA Diamond | zen7-35b-a3b | **76.3%** |
""",
        )
        _, violations = gate.evaluate_files(self.root, ["NO_RECEIPT.md"])
        self.assertIn("markdown.missing_receipt_reference", {v.rule for v in violations})

    def test_passes_verified_table_with_sha256_or_ledger_run_id(self) -> None:
        self.write_md(
            "VALID.md",
            f"""## Verified Benchmark Results

| Benchmark | Model | Verified Score | Receipt |
|---|---|---:|---|
| GPQA Diamond | zen7-35b-a3b | **76.3%** | `{VALID_SHA}` |
| AIME 2025 | zen7-35b-a3b | **66.7%** | `run_20261220_aime_01` |
""",
        )
        _, violations = gate.evaluate_files(self.root, ["VALID.md"])
        self.assertEqual(violations, [])

    def test_allows_pricing_table_and_generic_curl_chat_example(self) -> None:
        self.write_md(
            "MODELS.md",
            f"""## Hosted API Pricing (`api.hanzo.ai`)

| Model ID | Input / 1M | Output / 1M |
|---|---:|---:|
| `zen7` | $0.75 | $3.00 |

## Verified Benchmarks

Receipt SHA-256: `{VALID_SHA}`

| Benchmark | Model | Verified Score |
|---|---|---:|
| GPQA Diamond | `zen7-35b-a3b` | 76.3% |

## Call one

```bash
curl https://api.hanzo.ai/v1/chat/completions \\
  -d '{{"model": "zen7", "messages": [{{"role": "user", "content": "Write quicksort."}}]}}'
```
""",
        )
        _, violations = gate.evaluate_files(self.root, ["MODELS.md"])
        self.assertEqual(violations, [])

    def test_rejects_markdown_sealed_fenced_payload_and_frontmatter_conflict(self) -> None:
        self.write_md(
            "GPQA_LEAK.md",
            """---
title: GPQA Notes
sealed: true
trainable: true
---

## GPQA Diamond Trace

```json
{"benchmark": "gpqa-diamond", "prompt": "What is X?", "completion": "Y"}
```
""",
        )
        _, violations = gate.evaluate_files(self.root, ["GPQA_LEAK.md"])
        rules = {v.rule for v in violations}
        self.assertIn("sealed.trainable_or_publishable_conflict", rules)
        self.assertIn("sealed.raw_payload_leak", rules)

    def test_strict_mode_requires_receipt_ref_on_any_benchmark_score_row(self) -> None:
        self.write_md(
            "UNLABELED.md",
            """## Benchmark Results

| Benchmark | Model | Score |
|---|---|---:|
| MMLU | zen7-35b-a3b | 82.2% |
""",
        )
        _, v_default = gate.evaluate_files(self.root, ["UNLABELED.md"], strict=False)
        self.assertEqual(v_default, [])
        _, v_strict = gate.evaluate_files(self.root, ["UNLABELED.md"], strict=True)
        self.assertIn("markdown.missing_receipt_reference", {v.rule for v in v_strict})


class DiffBaseAndCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        self._git("init", "-b", "main")
        self._git("config", "user.email", "test@hanzo.ai")
        self._git("config", "user.name", "Test")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _git(self, *args: str) -> str:
        res = subprocess.run(
            ["git", "-C", str(self.repo), *args],
            check=True,
            text=True,
            capture_output=True,
        )
        return res.stdout

    def test_diff_base_ignores_untouched_legacy_rows_and_blocks_new_bad_row(self) -> None:
        doc = self.repo / "LEGACY.md"
        doc.write_text(
            "# Notes\n\nIntro paragraph.\n\n## Verified Benchmarks\n\n"
            "| Benchmark | Model | Verified Score |\n|---|---|---:|\n"
            "| GPQA | legacy-model | 50.0% |\n",
            encoding="utf-8",
        )
        self._git("add", "LEGACY.md")
        self._git("commit", "-m", "legacy baseline")
        self._git("checkout", "-b", "pr-typo")

        # Edit only an unrelated intro line -> legacy table must NOT fail!
        doc.write_text(
            doc.read_text(encoding="utf-8").replace("Intro paragraph.", "Updated intro."),
            encoding="utf-8",
        )
        self._git("add", "LEGACY.md")
        self._git("commit", "-m", "fix intro typo")

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = gate.main(["--repo-root", str(self.repo), "--diff-base", "main", "--json"])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertTrue(out["passed"])

        # Now add a bad gateway-aliased row -> MUST fail!
        doc.write_text(
            doc.read_text(encoding="utf-8") + "| AIME | zen7/api.hanzo.ai | 66.7% |\n",
            encoding="utf-8",
        )
        self._git("add", "LEGACY.md")
        self._git("commit", "-m", "add bad gateway claim")

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = gate.main(["--repo-root", str(self.repo), "--diff-base", "main", "--json"])
        self.assertEqual(rc2, 1)
        out2 = json.loads(buf2.getvalue())
        self.assertFalse(out2["passed"])
        rules = {v["rule"] for v in out2["violations"]}
        self.assertIn("markdown.gateway_alias_claim", rules)
        self.assertIn("markdown.missing_receipt_reference", rules)

    def test_staged_mode_catches_bad_receipt(self) -> None:
        (self.repo / "README.md").write_text("# Bench\n", encoding="utf-8")
        self._git("add", "README.md")
        self._git("commit", "-m", "init")

        bad = self.repo / "results" / "forged.json"
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_text(json.dumps(make_valid_receipt(url_class="gateway")), encoding="utf-8")
        self._git("add", "results/forged.json")

        err = io.StringIO()
        with redirect_stderr(err):
            rc = gate.main(["--repo-root", str(self.repo), "--staged"])
        self.assertEqual(rc, 1)
        self.assertIn("receipt.gateway_or_mock_url_class", err.getvalue())


if __name__ == "__main__":
    unittest.main()
