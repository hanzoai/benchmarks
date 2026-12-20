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
VALID_SHA_2 = "8f4b2c19e0a7d56341c8b90e7a2f1d6c5e8a3b4f9c0d1e2a3b4c5d6e7f8091a2"
VALID_SHA_3 = "c1d2e3f405162738495a6b7c8d9e0f1a2b3c4d5e6f708192a3b4c5d6e7f8091a"
VALID_SHA_4 = "9a8b7c6d5e4f302112233445566778899aabbccddeeff0011223344556677889"
ZERO_SHA = "0" * 64


def make_valid_receipt(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "schema": "hanzo-run-receipt/v1",
        "kind": "eval",
        "run_id": "run_20261220_gpqa_001",
        "verdict": "VERIFIED",
        "url_class": "direct",
        "source_mode": "network",
        "confined": True,
        "completion": "complete",
        "significant": True,
        "p_value": 0.012,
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


def make_valid_dataset_manifest(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "kind": "dataset",
        "dataset_id": "zen7-math-code-v3",
        "dataset_sha256": VALID_SHA,
        "license_partition": "permissive",
        "source_commits": ["a1b2c3d4e5f60", "9876543210fed"],
        "decontam_proof_sha256": VALID_SHA_2,
        "decontam_13gram_hits": 0,
        "decontam_max_cosine": 0.48,
        "sealed_exclusion_manifest_checked": True,
        "sealed": False,
        "trainable": True,
        "publishable": True,
    }
    base.update(overrides)
    return base


def make_valid_training_manifest(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "kind": "training",
        "run_id": "train_20261220_zen7_01",
        "base_model_sha256": VALID_SHA,
        "output_checkpoint_sha256": VALID_SHA_2,
        "dataset_refs": ["zen7-math-code-v3"],
        "decontam_proof_sha256": VALID_SHA_3,
        "recipe_sha256": VALID_SHA_4,
        "code_commit": "a5523b07b15c",
        "code_dirty": False,
        "hypothesis_id": "hyp_20261220_train_01",
        "bf16_nvfp4_delta_pp": 0.9,
        "canary_regressions": 0,
    }
    base.update(overrides)
    return base


def make_valid_neural_edit_manifest(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "kind": "neural_edit",
        "edit_id": "edit_20261220_nullspace_r4",
        "parent_checkpoint_sha256": VALID_SHA,
        "output_checkpoint_sha256": VALID_SHA_2,
        "frozen_tensors_sha256": VALID_SHA_3,
        "shared_expert_ple_frozen": True,
        "max_calign_leak": 4.2e-7,
        "max_rel_frob": 0.0031,
        "multi_token_live_verified": True,
        "eval_receipt_sha256": VALID_SHA_4,
        "bf16_nvfp4_delta_pp": 0.6,
        "canary_regressions": 0,
        "decontam_proof_sha256": VALID_SHA_4,
        "hypothesis_id": "hyp_20261220_edit_01",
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

    def test_rejects_unconfined_no_sandbox_eval_receipt(self) -> None:
        self.write_json("results/unconfined.json", make_valid_receipt(confined=False))
        _, v1 = gate.evaluate_files(self.root, ["results/unconfined.json"])
        self.assertIn("receipt.unconfined_run", {v.rule for v in v1})

        nested = make_valid_receipt()
        nested.pop("confined", None)
        nested["sandbox"] = {"confined": False}
        self.write_json("results/unconfined_nested.json", nested)
        _, v2 = gate.evaluate_files(self.root, ["results/unconfined_nested.json"])
        self.assertIn("receipt.unconfined_run", {v.rule for v in v2})

    def test_rejects_incomplete_and_non_significant_verified_or_publishable_evals(self) -> None:
        for bad_status in ("partial", "inconsistent", "failed"):
            rel = f"results/comp_{bad_status}.json"
            self.write_json(rel, make_valid_receipt(completion=bad_status))
            _, violations = gate.evaluate_files(self.root, [rel])
            self.assertIn("receipt.incomplete_run", {v.rule for v in violations})

        # Non-VERIFIED but publishable=true still triggers incomplete & significance checks.
        self.write_json(
            "results/pub_bad.json",
            make_valid_receipt(
                verdict="CONSISTENT",
                publishable=True,
                completion="partial",
                significant=False,
                p_value=0.12,
            ),
        )
        _, v_pub = gate.evaluate_files(self.root, ["results/pub_bad.json"])
        rules = {v.rule for v in v_pub}
        self.assertIn("receipt.incomplete_run", rules)
        self.assertIn("receipt.not_statistically_significant", rules)
        self.assertIn("receipt.p_value_exceeded", rules)

        # Boundary checks: p_value == 0.05 passes; p_value == 0.0501 fails.
        self.write_json("results/p_edge_ok.json", make_valid_receipt(p_value=0.05, benchmark="gpqa-diamond"))
        _, v_ok = gate.evaluate_files(self.root, ["results/p_edge_ok.json"])
        self.assertEqual(v_ok, [])

        self.write_json("results/p_edge_bad.json", make_valid_receipt(p_value=0.0501))
        _, v_bad = gate.evaluate_files(self.root, ["results/p_edge_bad.json"])
        self.assertIn("receipt.p_value_exceeded", {v.rule for v in v_bad})

        self.write_json("results/sig_false.json", make_valid_receipt(significant=False))
        _, v_sig = gate.evaluate_files(self.root, ["results/sig_false.json"])
        self.assertIn("receipt.not_statistically_significant", {v.rule for v in v_sig})


class FourKindManifestContractTests(unittest.TestCase):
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

    def test_dataset_manifest_positive_controls(self) -> None:
        self.write_json("manifests/ds_perm.json", make_valid_dataset_manifest(license_partition="permissive"))
        self.write_json(
            "manifests/ds_sa.json",
            make_valid_dataset_manifest(
                license_partition="share_alike",
                source_commits={"hanzoai/data": "deadbeef1234"},
                decontam_max_cosine=0.5499,
            ),
        )
        _, violations = gate.evaluate_files(self.root, ["manifests/ds_perm.json", "manifests/ds_sa.json"])
        self.assertEqual(violations, [])

    def test_dataset_manifest_negative_controls(self) -> None:
        cases = [
            ("bad_sha", {"dataset_sha256": ZERO_SHA}, "dataset.invalid_sha256"),
            ("bad_lic", {"license_partition": "proprietary"}, "dataset.invalid_license_partition"),
            ("empty_commits", {"source_commits": []}, "dataset.missing_source_commits"),
            ("bad_decontam_sha", {"decontam_proof_sha256": "not-a-sha"}, "dataset.invalid_decontam_proof_sha256"),
            ("ngram_hit", {"decontam_13gram_hits": 1}, "dataset.decontam_13gram_hits_nonzero"),
            ("cosine_boundary", {"decontam_max_cosine": 0.55}, "dataset.decontam_cosine_exceeded"),
            ("excl_unchecked", {"sealed_exclusion_manifest_checked": False}, "dataset.sealed_exclusion_unchecked"),
            ("sealed_trainable", {"sealed": True, "trainable": True}, "sealed.trainable_or_publishable_conflict"),
            ("sealed_pub", {"sealed": True, "trainable": False, "publishable": True}, "sealed.trainable_or_publishable_conflict"),
        ]
        for name, overrides, expected_rule in cases:
            rel = f"manifests/ds_{name}.json"
            self.write_json(rel, make_valid_dataset_manifest(**overrides))
            _, violations = gate.evaluate_files(self.root, [rel])
            self.assertIn(expected_rule, {v.rule for v in violations}, f"failed case {name}")

    def test_training_manifest_positive_controls(self) -> None:
        self.write_json("manifests/train_ok.json", make_valid_training_manifest(bf16_nvfp4_delta_pp=1.5))
        no_quant = make_valid_training_manifest()
        no_quant.pop("bf16_nvfp4_delta_pp", None)
        self.write_json("manifests/train_no_quant.json", no_quant)
        _, violations = gate.evaluate_files(self.root, ["manifests/train_ok.json", "manifests/train_no_quant.json"])
        self.assertEqual(violations, [])

    def test_training_manifest_negative_controls(self) -> None:
        cases = [
            ("bad_base", {"base_model_sha256": ZERO_SHA}, "training.invalid_base_model_sha256"),
            ("bad_out", {"output_checkpoint_sha256": "short"}, "training.invalid_output_checkpoint_sha256"),
            ("same_sha", {"output_checkpoint_sha256": VALID_SHA}, "training.identical_checkpoint_sha256"),
            ("no_ds", {"dataset_refs": []}, "training.missing_dataset_refs"),
            ("bad_decontam", {"decontam_proof_sha256": ZERO_SHA}, "training.invalid_decontam_proof_sha256"),
            ("bad_recipe", {"recipe_sha256": "UPPER" + "0" * 59}, "training.invalid_recipe_sha256"),
            ("bad_commit", {"code_commit": "abc1234-dirty"}, "training.invalid_code_commit"),
            ("dirty_tree", {"code_dirty": True}, "training.dirty_code_tree"),
            ("no_hyp", {"hypothesis_id": "   "}, "training.missing_hypothesis_id"),
            ("quant_drift", {"bf16_nvfp4_delta_pp": 1.51}, "training.bf16_nvfp4_delta_exceeded"),
            ("canary_reg", {"canary_regressions": 1}, "training.canary_regression"),
        ]
        for name, overrides, expected_rule in cases:
            rel = f"manifests/train_{name}.json"
            self.write_json(rel, make_valid_training_manifest(**overrides))
            _, violations = gate.evaluate_files(self.root, [rel])
            self.assertIn(expected_rule, {v.rule for v in violations}, f"failed case {name}")

    def test_neural_edit_manifest_positive_controls(self) -> None:
        self.write_json(
            "manifests/edit_ok.json",
            make_valid_neural_edit_manifest(max_calign_leak=1e-6, max_rel_frob=0.005, bf16_nvfp4_delta_pp=1.5),
        )
        alt_parent = make_valid_neural_edit_manifest(base_model_sha256=VALID_SHA)
        alt_parent.pop("parent_checkpoint_sha256", None)
        self.write_json("manifests/edit_base_parent.json", alt_parent)
        _, violations = gate.evaluate_files(self.root, ["manifests/edit_ok.json", "manifests/edit_base_parent.json"])
        self.assertEqual(violations, [])

    def test_neural_edit_manifest_negative_controls(self) -> None:
        cases = [
            ("bad_parent", {"parent_checkpoint_sha256": ZERO_SHA}, "neural_edit.invalid_parent_checkpoint_sha256"),
            ("bad_out", {"output_checkpoint_sha256": ""}, "neural_edit.invalid_output_checkpoint_sha256"),
            ("same_sha", {"output_checkpoint_sha256": VALID_SHA}, "neural_edit.identical_checkpoint_sha256"),
            ("bad_frozen_sha", {"frozen_tensors_sha256": ZERO_SHA}, "neural_edit.invalid_frozen_tensors_sha256"),
            ("ple_unfrozen", {"shared_expert_ple_frozen": False}, "neural_edit.shared_expert_ple_unfrozen"),
            ("calign_leak", {"max_calign_leak": 1.01e-6}, "neural_edit.calign_leak_exceeded"),
            ("rel_frob", {"max_rel_frob": 0.0051}, "neural_edit.rel_frob_exceeded"),
            ("teacher_forced", {"multi_token_live_verified": False}, "neural_edit.multi_token_not_verified"),
            ("quant_drift", {"bf16_nvfp4_delta_pp": 1.6}, "neural_edit.bf16_nvfp4_delta_exceeded"),
            ("canary_reg", {"canary_regressions": 2}, "neural_edit.canary_regression"),
            ("bad_decontam", {"decontam_proof_sha256": ZERO_SHA}, "neural_edit.invalid_decontam_proof_sha256"),
            ("no_hyp", {"hypothesis_id": ""}, "neural_edit.missing_hypothesis_id"),
        ]
        for name, overrides, expected_rule in cases:
            rel = f"manifests/edit_{name}.json"
            self.write_json(rel, make_valid_neural_edit_manifest(**overrides))
            _, violations = gate.evaluate_files(self.root, [rel])
            self.assertIn(expected_rule, {v.rule for v in violations}, f"failed case {name}")

        # Missing bf16_nvfp4_delta_pp is also rejected on neural_edit.
        missing_delta = make_valid_neural_edit_manifest()
        missing_delta.pop("bf16_nvfp4_delta_pp", None)
        self.write_json("manifests/edit_missing_delta.json", missing_delta)
        _, v_md = gate.evaluate_files(self.root, ["manifests/edit_missing_delta.json"])
        self.assertIn("neural_edit.bf16_nvfp4_delta_exceeded", {v.rule for v in v_md})

        # Client-only multi_token_live_verified=true without receipt/run reference is rejected.
        client_only_edit = make_valid_neural_edit_manifest()
        client_only_edit.pop("eval_receipt_sha256", None)
        self.write_json("manifests/edit_no_ref.json", client_only_edit)
        _, v_ref = gate.evaluate_files(self.root, ["manifests/edit_no_ref.json"])
        self.assertIn("neural_edit.missing_verified_reference", {v.rule for v in v_ref})

    def test_qualification_status_unchecked_claims_and_client_only_booleans(self) -> None:
        # Positive: qualified_verified + empty unchecked_claims passes across all 4 kinds.
        self.write_json(
            "manifests/q_eval_ok.json",
            make_valid_receipt(qualification_status="qualified_verified", unchecked_claims=[]),
        )
        self.write_json(
            "manifests/q_ds_ok.json",
            make_valid_dataset_manifest(qualification_status="qualified_verified", unchecked_claims=[]),
        )
        self.write_json(
            "manifests/q_tr_ok.json",
            make_valid_training_manifest(qualification_status="qualified_verified", unchecked_claims=[]),
        )
        self.write_json(
            "manifests/q_ne_ok.json",
            make_valid_neural_edit_manifest(qualification_status="qualified_verified", unchecked_claims=[]),
        )
        _, v_ok = gate.evaluate_files(
            self.root,
            [
                "manifests/q_eval_ok.json",
                "manifests/q_ds_ok.json",
                "manifests/q_tr_ok.json",
                "manifests/q_ne_ok.json",
            ],
        )
        self.assertEqual(v_ok, [])

        # Negative: non-empty unchecked_claims rejected on publishable/VERIFIED artifacts.
        self.write_json(
            "manifests/q_eval_unchecked.json",
            make_valid_receipt(unchecked_claims=["bf16_parity_unmeasured"]),
        )
        _, v_uc1 = gate.evaluate_files(self.root, ["manifests/q_eval_unchecked.json"])
        self.assertIn("receipt.unchecked_claims", {v.rule for v in v_uc1})

        self.write_json(
            "manifests/q_tr_unchecked.json",
            make_valid_training_manifest(unchecked_claims=["missing_canary_receipt"]),
        )
        _, v_uc2 = gate.evaluate_files(self.root, ["manifests/q_tr_unchecked.json"])
        self.assertIn("training.unchecked_claims", {v.rule for v in v_uc2})

        # Negative: qualification_status != qualified_verified rejected.
        for bad_q in ("candidate_consistent", "unverified_exploratory"):
            rel = f"manifests/q_{bad_q}.json"
            self.write_json(rel, make_valid_receipt(qualification_status=bad_q))
            _, v_q = gate.evaluate_files(self.root, [rel])
            self.assertIn("receipt.unqualified_status", {v.rule for v in v_q})

        self.write_json(
            "manifests/q_ne_cand.json",
            make_valid_neural_edit_manifest(qualification_status="candidate_consistent"),
        )
        _, v_qne = gate.evaluate_files(self.root, ["manifests/q_ne_cand.json"])
        self.assertIn("neural_edit.unqualified_status", {v.rule for v in v_qne})

        # Negative: eval relying on client-only booleans without verified receipt/run ref.
        bare_bool_eval = make_valid_receipt()
        bare_bool_eval.pop("run_id", None)
        self.write_json("manifests/q_eval_no_ref.json", bare_bool_eval)
        _, v_noref = gate.evaluate_files(self.root, ["manifests/q_eval_no_ref.json"])
        self.assertIn("receipt.missing_verified_reference", {v.rule for v in v_noref})

        # Negative: explicit client_only / self_attested markers rejected.
        self.write_json(
            "manifests/q_ds_client_only.json",
            make_valid_dataset_manifest(client_only=True),
        )
        _, v_co = gate.evaluate_files(self.root, ["manifests/q_ds_client_only.json"])
        self.assertIn("dataset.client_only_attestation", {v.rule for v in v_co})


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

    def test_rejects_no_sandbox_verified_sota_claims_and_allows_cli_docs(self) -> None:
        self.write_md(
            "NOSANDBOX_BAD.md",
            f"""## Verified Benchmark Results

| Benchmark | Model | Verified Score | Receipt |
|---|---|---:|---|
| Terminal-Bench | `zen7-35b-a3b (--no-sandbox)` | **62.1%** | `{VALID_SHA}` |
| SWE-bench | `zen7-nosandbox` | **51.4%** | `{VALID_SHA}` |

- Verified SOTA: `zen7-35b-a3b` reached 62.1% on Terminal-Bench using `--no-sandbox`.
""",
        )
        _, v_bad = gate.evaluate_files(self.root, ["NOSANDBOX_BAD.md"])
        hits = [v for v in v_bad if v.rule == "markdown.unconfined_no_sandbox_claim"]
        self.assertEqual(len(hits), 3)

        self.write_md(
            "CLI_DOCS_OK.md",
            """## CLI Options

`--no-sandbox` drops the sandbox and approvals for one local dev run.

| Flag | Description |
|---|---|
| `--no-sandbox` | Disable workspace sandbox confinement |

## Retracted Runs

| Benchmark | Model | Score | Notes |
|---|---|---:|---|
| Terminal-Bench | `zen7-35b-a3b` | 62.1% | excluded: ran with `--no-sandbox` |
""",
        )
        _, v_ok = gate.evaluate_files(self.root, ["CLI_DOCS_OK.md"])
        self.assertEqual(v_ok, [])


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
