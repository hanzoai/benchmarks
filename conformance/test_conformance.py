"""Unit tests for /v1/research conformance, Rust JCS/WAL parity, readback & grant guards."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from conformance.jcs import canonicalize, digest
from conformance.lanes import LANES, compare_lane_receipts, evaluate_lane
from conformance.ledger_harness import (
    ConformanceLedgerServer,
    DeniedGrantError,
    InvalidGrantError,
    PortableWal,
    run_sdk_conformance_demo,
)

RUST_WAL_LINES = [
    '{"run_id":"run-1","worker_id":"worker-0","event_id":"run-1-worker-0-1-step","sequence":1,"previous_event_hash":"0000000000000000000000000000000000000000000000000000000000000000","payload_hash":"fb017ac5a6a9a378f10ae0b180ed416b72e1a60375b0877e38c7a504ae30482e","payload":{"loss":1.25,"step":1},"created_at":"2026-10-15T18:47:26Z"}',
    '{"run_id":"run-1","worker_id":"worker-0","event_id":"run-1-worker-0-2-step","sequence":2,"previous_event_hash":"dca12f30e0f231a7b153da8f7bb54df2a19b950f535a137a3ffb9016a12832a1","payload_hash":"1598c46c5d732737c0f2b08688fe0f6f16bf44c79b498e6f5e98dac3ec57b55e","payload":{"loss":1.1,"step":2},"created_at":"2026-10-15T18:47:26Z"}',
    '{"run_id":"run-1","worker_id":"worker-0","event_id":"run-1-worker-0-3-eval","sequence":3,"previous_event_hash":"ec20e82ff009461471828dc30955b8ccc1bdba2e624f152bdd47020eeb64dc06","payload_hash":"293df84819096b7ac185f1c58fc24cae6ee521bae499e7aced8af95c8d99fcb0","payload":{"accuracy":0.81,"split":"dev","é":"😀"},"created_at":"2026-10-15T18:47:26Z"}',
]


class ResearchConformanceTests(unittest.TestCase):
    def test_python_rust_rfc8785_canonical_parity(self) -> None:
        # Surrogate pair U+1F600 (0xD83D) sorts before BMP U+FF61 ('｡') in UTF-16 code units (RFC 8785)
        self.assertEqual(
            canonicalize({"｡": 3, "😀": 2, "é": 1, "a": 4}),
            '{"a":4,"é":1,"😀":2,"｡":3}'.encode("utf-8"),
        )
        self.assertEqual(
            digest({"a": 1, "b": 2, "c": {"x": False, "z": True}}),
            "879f06e22167e9fb8c4c911a9682ed6df15cfd47e551347b97c2f852e95c8633",
        )
        self.assertEqual(
            digest([0, 1, -1, 42, 9007199254740991, -9007199254740991]),
            "0339c6206cc3dd2c9dd28b6fbd5d8d1bba2eac60315c3605c0cd897f24d26b6c",
        )
        self.assertEqual(
            digest({"derivation_allowed": True, "purpose": "teacher_mining"}),
            "8245875bf205b34358d1302e5f78e13beb91e65a0ab2da1b38fec08f95ce2b9e",
        )
        self.assertEqual(
            digest([0.5, 0.1, -1.5, 1.0, 100.0, 3.14159, 123456.789, 1e-6, 1e20, 0.000025, 0.8734610296764017]),
            "7657ff45b99b19920c4d7ac27cd79da2004a2be9fc7e09dc13d93f2560f2a768",
        )
        rust_event = {
            "created_at": "2026-10-15T00:00:00Z", "event_id": "run-1-worker-0-1-step",
            "payload": {"loss": 1.25, "step": 1},
            "payload_hash": "fb017ac5a6a9a378f10ae0b180ed416b72e1a60375b0877e38c7a504ae30482e",
            "previous_event_hash": "0" * 64, "run_id": "run-1", "sequence": 1, "worker_id": "worker-0",
        }
        self.assertEqual(digest(rust_event), "15830f5752208bbde0d46ae382e6d90f603af4dd1637822440a5308e98e8e654")
        rust_run = {
            "answered": 100, "baseline": False, "benchmark": "demo.bench", "by": "dgx", "canonical": False,
            "commit": "0123456789abcdef0123456789abcdef01234567", "completion": "", "dataset_digest": "",
            "embedder": "", "ended": "2026-10-15T00:10:00Z", "facts_digest": "", "id": "demo.bench-dev-cfg-sys",
            "k": 10, "max_tokens": None,
            "measures": [{"category": "all", "hi": 0.88, "lo": 0.72, "metric": "accuracy", "n": 100, "of": 100, "value": 0.81}],
            "notes": "é 😀", "project": "default", "prompt": "", "prompt_digest": "", "publishable": False,
            "questions": 100, "reader": "", "revision": "original", "split": "dev", "store_digest": "",
            "study": "", "system": "sys", "temperature": 0.0, "trainable": False, "version": "m@abc",
            "visibility": "", "when": "2026-10-15T00:00:00Z",
        }
        self.assertEqual(digest(rust_run), "cd91b801cdc4d8cbdf7b0cd2932a2cea55de052974097b9bfac0238bc65a5896")

    def test_rust_wal_chain_verifies_resumes_and_detects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wal_path = Path(tmp) / "wal.jsonl"
            wal_path.write_text("\n".join(RUST_WAL_LINES) + "\n", encoding="utf-8")
            self.assertEqual(
                PortableWal.verify(wal_path),
                "7a9b8a8c1076a65703699887094e933bbd684e4dfdfdbfc83c1de2617af9ba93",
            )
            w = PortableWal.open_dir(tmp, "run-1")
            self.assertEqual(w.sequence, 3)
            ev4 = w.append("step", {"step": 4, "loss": 0.9})
            self.assertEqual(ev4.sequence, 4)
            self.assertEqual(ev4.previous_event_hash, "7a9b8a8c1076a65703699887094e933bbd684e4dfdfdbfc83c1de2617af9ba93")
            # Idempotent retry does not duplicate sequence
            dup = w.append_idempotent("eval_summary", {"ok": True})
            dup2 = w.append_idempotent("eval_summary", {"ok": True})
            self.assertEqual(dup.sequence, dup2.sequence)
            # Tampering breaks chain
            lines = wal_path.read_text(encoding="utf-8").splitlines()
            lines[1] = lines[1].replace('"step":2', '"step":9')
            wal_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                PortableWal.verify(wal_path)

    def test_all_four_public_lanes_states_and_matched_comparisons(self) -> None:
        for lane in LANES:
            ref = evaluate_lane(lane, "reference")
            neg = evaluate_lane(lane, "negative-control")
            self.assertEqual(ref["evidence"]["status"], "complete")
            self.assertEqual(ref["evidence"]["metrics"]["accuracy_attempted"], 1.0)
            self.assertLess(compare_lane_receipts(ref, neg), 0.0)
            partial = evaluate_lane(lane, "reference", max_cases=2)
            self.assertEqual(partial["evidence"]["status"], "partial")
            with self.assertRaises(ValueError):
                compare_lane_receipts(ref, partial)

        def boom(*_args: object) -> dict[str, object]:
            raise RuntimeError("synthetic fault")

        faulted = evaluate_lane("continual-learning-v1", "reference", fault_fn=boom)
        self.assertEqual(faulted["evidence"]["status"], "faulted")
        self.assertEqual(faulted["evidence"]["metrics"]["faulted"], 6)

    def test_offline_wal_replay_idempotent_writes_readback_and_grant_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            demo = run_sdk_conformance_demo(tmp)
            self.assertTrue(demo["offline"]["offline"])
            self.assertEqual(demo["offline"]["pending"], 2)
            self.assertEqual(demo["first_replay"]["drained"], 2)
            self.assertEqual(demo["second_replay"]["drained"], 0)
            self.assertEqual(demo["bench_first"], 1)
            self.assertEqual(demo["bench_duplicate"], 0)
            self.assertEqual(demo["pre_grant_public_count"], 0)
            self.assertEqual(demo["post_grant_public_count"], 1)

        srv = ConformanceLedgerServer(online=True)
        # Direct caller POST /v1/research/runs is always refused (422)
        with self.assertRaises(InvalidGrantError):
            srv.post("/v1/research/runs", {"runs": [{"id": "r1"}]}, token_org="hanzo")
        # Idempotent experiment writes ignore ts differences on identical content
        a1 = srv.post("/v1/research/experiments", {"experiments": [{"id": "e1", "value": 0.95, "ts": 100}]}, token_org="hanzo")
        a2 = srv.post("/v1/research/experiments", {"experiments": [{"id": "e1", "value": 0.95, "ts": 200}]}, token_org="hanzo")
        self.assertEqual((a1["recorded"], a2["recorded"]), (1, 0))
        # Unauthorized / cross-org / non-admin / sealed / incomplete public grants are rejected
        srv.file_scored_run("hanzo", "default", {"id": "run-ok", "benchmark": "wm", "questions": 6, "answered": 6})
        srv.file_scored_run("hanzo", "default", {"id": "run-sealed", "benchmark": "gpqa", "questions": 6, "answered": 6}, sealed=True)
        srv.file_scored_run("hanzo", "default", {"id": "run-partial", "benchmark": "wm", "questions": 6, "answered": 2})
        with self.assertRaises(DeniedGrantError):
            srv.post("/v1/research/grants", {"id": "run-ok", "visibility": "public"}, token_org=None)
        with self.assertRaises(DeniedGrantError):
            srv.post("/v1/research/grants", {"id": "run-ok", "visibility": "public"}, token_org="other-org")
        with self.assertRaises(DeniedGrantError):
            srv.post("/v1/research/grants", {"id": "run-ok", "visibility": "public"}, token_org="hanzo", token_role="viewer")
        with self.assertRaises(InvalidGrantError):
            srv.post("/v1/research/grants", {"id": "run-sealed", "visibility": "public"}, token_org="hanzo")
        with self.assertRaises(InvalidGrantError):
            srv.post("/v1/research/grants", {"id": "run-partial", "publishable": True}, token_org="hanzo")
        # Public ?org= readback refuses authenticated acting-org callers per HIP-1145
        with self.assertRaises(DeniedGrantError):
            srv.get("/v1/research/runs", {"org": "hanzo"}, token_org="hanzo")


if __name__ == "__main__":
    unittest.main()
