"""/v1/research conformance harness: WAL replay, idempotent writes, public readback & grant guard."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .jcs import canonicalize, digest

GENESIS = "0" * 64


class DeniedGrantError(PermissionError):
    """Raised when POST /v1/research/grants lacks org authority (HTTP 403)."""


class InvalidGrantError(ValueError):
    """Raised when POST /v1/research/grants violates policy or run state (HTTP 422/400)."""


def default_event_id(run_id: str, worker_id: str, event_type: str, payload: Any) -> str:
    plain = json.loads(json.dumps(payload, allow_nan=False, sort_keys=True))
    return digest({"run_id": run_id, "worker_id": worker_id, "type": event_type, "payload": plain})


@dataclass
class WalEvent:
    run_id: str
    worker_id: str
    event_id: str
    sequence: int
    previous_event_hash: str
    payload_hash: str
    payload: Any
    created_at: str

    def dump(self) -> dict[str, Any]:
        return {
            "created_at": self.created_at,
            "event_id": self.event_id,
            "payload": self.payload,
            "payload_hash": self.payload_hash,
            "previous_event_hash": self.previous_event_hash,
            "run_id": self.run_id,
            "sequence": self.sequence,
            "worker_id": self.worker_id,
        }

    def digest(self) -> str:
        return digest(self.dump())


class PortableWal:
    """Hash-chained offline WAL byte-identical to hanzo-research Rust & Python WALs."""

    def __init__(self, path: Path, run_id: str, worker_id: str = "worker-0") -> None:
        self.path = Path(path)
        self.run_id = run_id
        self.worker_id = worker_id
        self.cursor_path = self.path.with_suffix(".cursor.json")
        self.sequence = 0
        self.last_event_hash = GENESIS
        if self.path.exists() and self.path.stat().st_size > 0:
            self.last_event_hash = self.verify(self.path)
            self.sequence = len(self.read_events(self.path))

    @classmethod
    def open_dir(cls, directory: str | Path, run_id: str, worker_id: str = "worker-0") -> PortableWal:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        fname = "wal.jsonl" if worker_id == "worker-0" else f"wal-{worker_id}.jsonl"
        return cls(d / fname, run_id, worker_id)

    @staticmethod
    def read_events(path: str | Path) -> list[WalEvent]:
        p = Path(path)
        if not p.exists():
            return []
        events: list[WalEvent] = []
        for idx, line in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            raw = json.loads(line)
            events.append(WalEvent(
                run_id=raw["run_id"], worker_id=raw["worker_id"], event_id=raw["event_id"],
                sequence=int(raw["sequence"]), previous_event_hash=raw["previous_event_hash"],
                payload_hash=raw["payload_hash"], payload=raw["payload"], created_at=raw["created_at"],
            ))
        return events

    @classmethod
    def verify(cls, path: str | Path) -> str:
        prev = GENESIS
        for idx, ev in enumerate(cls.read_events(path), start=1):
            if ev.sequence != idx:
                raise ValueError(f"WAL sequence break at line {idx}: got {ev.sequence}")
            if ev.previous_event_hash != prev:
                raise ValueError(f"WAL chain hash break at line {idx}")
            if digest(ev.payload) != ev.payload_hash:
                raise ValueError(f"WAL line {idx}'s payload hash mismatch")
            prev = ev.digest()
        return prev

    def append(self, event_type: str, payload: Any, *, event_id: str | None = None, created_at: str | None = None) -> WalEvent:
        canonicalize(payload)
        seq = self.sequence + 1
        eid = event_id or f"{self.run_id}-{self.worker_id}-{seq}-{event_type}"
        stamp = created_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        ev = WalEvent(
            run_id=self.run_id, worker_id=self.worker_id, event_id=eid, sequence=seq,
            previous_event_hash=self.last_event_hash, payload_hash=digest(payload),
            payload=payload, created_at=stamp,
        )
        line = json.dumps(ev.dump(), separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n"
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())
        self.sequence = seq
        self.last_event_hash = ev.digest()
        return ev

    def append_idempotent(self, event_type: str, payload: Any) -> WalEvent:
        eid = default_event_id(self.run_id, self.worker_id, event_type, payload)
        for existing in self.read_events(self.path):
            if existing.event_id == eid:
                return existing
        return self.append(event_type, payload, event_id=eid)

    def committed_seq(self) -> int:
        if not self.cursor_path.exists():
            return 0
        return int(json.loads(self.cursor_path.read_text(encoding="utf-8")).get("committed_seq", 0))

    def replay(self, server: ConformanceLedgerServer, *, token_org: str, project: str = "default") -> dict[str, Any]:
        self.verify(self.path)
        committed = self.committed_seq()
        events = [e for e in self.read_events(self.path) if e.sequence > committed]
        if not server.online:
            return {"drained": 0, "committed_seq": committed, "pending": len(events), "offline": True}
        drained = 0
        for ev in events:
            ev_hash = ev.digest()
            record = {
                "uri": f"wal://{ev.run_id}/{ev.sequence}",
                "hash": ev_hash,
                "kind": "element",
                "source": {"system": "hanzo-research-wal", "revision": ev.worker_id},
                "content": ev.dump(),
            }
            server.post("/v1/research/evidence", record, token_org=token_org, project=project, idempotency_key=ev_hash)
            committed = ev.sequence
            drained += 1
            self.cursor_path.write_text(json.dumps({"committed_seq": committed}), encoding="utf-8")
        return {"drained": drained, "committed_seq": committed, "pending": 0, "offline": False}


class ConformanceLedgerServer:
    """Reference in-process /v1/research ledger enforcing HIP-1145 & HIP-1334 invariants."""

    def __init__(self, *, online: bool = True) -> None:
        self.online = online
        self._benchmarks: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        self._experiments: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        self._evidence_by_key: dict[tuple[str, str], dict[str, Any]] = {}
        self._runs: dict[tuple[str, str, str], dict[str, Any]] = {}

    def _require_online(self) -> None:
        if not self.online:
            raise ConnectionError("ledger transport offline")

    def file_scored_run(self, org: str, project: str, run: dict[str, Any], *, sealed: bool = False) -> dict[str, Any]:
        """Server-side eval service writer (never callable via POST /v1/research/runs)."""
        q, a = run.get("questions"), run.get("answered")
        comp = str(run.get("completion") or ("complete" if (q and a == q) else "partial"))
        stored = dict(run)
        stored.update({
            "org": org, "project": project, "completion": comp, "sealed": sealed,
            "visibility": "private", "trainable": False, "publishable": False,
        })
        self._runs[(org, project, str(stored["id"]))] = stored
        return dict(stored)

    def post(
        self,
        route: str,
        body: dict[str, Any],
        *,
        token_org: str | None = None,
        token_role: str = "admin",
        project: str = "default",
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        self._require_online()
        if route == "/v1/research/runs":
            raise InvalidGrantError("POST /v1/research/runs refused (422): only eval service files runs")
        if not token_org:
            raise DeniedGrantError(f"POST {route} requires authenticated org token")

        if route == "/v1/research/benchmarks":
            rows = body.get("benchmarks") or []
            recorded = 0
            for raw in rows:
                row = dict(raw, project=project)
                key = (token_org, project, str(row["id"]))
                versions = self._benchmarks.setdefault(key, [])
                if not versions or digest(versions[-1]) != digest(row):
                    versions.append(row)
                    recorded += 1
            return {"project": project, "recorded": recorded}

        if route == "/v1/research/experiments":
            rows = body.get("experiments") or []
            recorded = 0
            for raw in rows:
                row = dict(raw, project=project)
                key = (token_org, project, str(row["id"]))
                versions = self._experiments.setdefault(key, [])
                content_body = {k: v for k, v in row.items() if k != "ts"}
                if not any(digest({k: v for k, v in old.items() if k != "ts"}) == digest(content_body) for old in versions):
                    versions.append(row)
                    recorded += 1
            return {"project": project, "recorded": recorded}

        if route == "/v1/research/evidence":
            idem = idempotency_key or str(body.get("hash") or digest(body))
            ekey = (token_org, idem)
            deduped = ekey in self._evidence_by_key
            if not deduped:
                self._evidence_by_key[ekey] = dict(body)
            return {"project": project, "recorded": 0 if deduped else 1, "deduplicated": deduped}

        if route == "/v1/research/grants":
            if token_role != "admin":
                raise DeniedGrantError("public/consent grants require org admin authority")
            target_proj = str(body.get("project") or project)
            run_id = str(body.get("id") or "")
            rkey = (token_org, target_proj, run_id)
            if rkey not in self._runs:
                raise DeniedGrantError(f"run {run_id!r} not owned by org {token_org!r} / project {target_proj!r}")
            rec = self._runs[rkey]
            vis = body.get("visibility")
            pub = body.get("publishable")
            trn = body.get("trainable")
            if rec.get("sealed") and (vis == "public" or pub is True or trn is True):
                raise InvalidGrantError("sealed evaluation runs cannot be granted public, publishable, or trainable")
            if (vis == "public" or pub is True) and rec.get("completion") != "complete":
                raise InvalidGrantError("incomplete or faulted runs cannot be granted public/publishable")
            if vis is not None:
                rec["visibility"] = str(vis)
            if pub is not None:
                rec["publishable"] = bool(pub)
            if trn is not None:
                rec["trainable"] = bool(trn)
            return {"project": target_proj, "updated": 1}

        raise ValueError(f"unknown /v1/research route: {route}")

    def get(self, route: str, params: dict[str, Any] | None = None, *, token_org: str | None = None) -> dict[str, Any]:
        self._require_online()
        q = params or {}
        if route == "/v1/research/runs":
            public_org = q.get("org")
            if public_org:
                if token_org:
                    raise DeniedGrantError("public ?org= readback requires unauthenticated caller (no acting org)")
                rows = [
                    {k: v for k, v in r.items() if k not in ("org", "sealed")}
                    for (o, _, _), r in self._runs.items()
                    if o == public_org and r.get("visibility") == "public" and (not q.get("id") or r["id"] == q["id"])
                ]
                return {"data": rows}
            if not token_org:
                raise DeniedGrantError("private run listing requires authenticated org token")
            proj = q.get("project")
            rows = [
                {k: v for k, v in r.items() if k not in ("org", "sealed")}
                for (o, p, _), r in self._runs.items()
                if o == token_org and (not proj or p == proj) and (not q.get("id") or r["id"] == q["id"])
            ]
            return {"data": rows}
        raise ValueError(f"unknown GET route: {route}")


def run_sdk_conformance_demo(wal_dir: str | Path) -> dict[str, Any]:
    """End-to-end offline WAL capture -> online replay -> idempotent write -> public readback."""
    from .lanes import evaluate_lane

    receipt = evaluate_lane("world-model-v1", "reference")
    server = ConformanceLedgerServer(online=False)
    wal = PortableWal.open_dir(wal_dir, receipt["run_id"])
    wal.append("run_started", {"suite": "world-model-v1", "fixture_sha256": receipt["evidence"]["fixture_sha256"]})
    wal.append("metrics_scored", receipt["evidence"]["metrics"])
    offline_Attempt = wal.replay(server, token_org="hanzo")
    server.online = True
    first_replay = wal.replay(server, token_org="hanzo")
    second_replay = wal.replay(server, token_org="hanzo")
    run_wire = {
        "id": receipt["run_id"], "benchmark": "world-model-v1", "split": "synthetic-public",
        "system": "local-reference", "version": receipt["evidence"]["candidate_sha256"],
        "dataset_digest": receipt["evidence"]["fixture_sha256"], "questions": 6, "answered": 6,
    }
    try:
        from hanzo_research import Benchmark, Run, Split
        b = Benchmark(id="world-model-v1", title="Synthetic world-model calibration & regret", version="1",
                      dataset=receipt["evidence"]["fixture_sha256"], splits=[Split("synthetic-public", 6, "seed 4101")],
                      metric="calibrated_non_regret_rate")
        r = Run(id=receipt["run_id"], benchmark=b.id, split="synthetic-public", system="local-reference",
                version=receipt["evidence"]["candidate_sha256"], dataset_digest=receipt["evidence"]["fixture_sha256"],
                questions=6, answered=6)
        bench_payload, run_wire = b.dump(), r.dump()
    except ImportError:
        bench_payload = {"id": "world-model-v1", "title": "Synthetic world-model calibration & regret", "version": "1"}
    b1 = server.post("/v1/research/benchmarks", {"benchmarks": [bench_payload]}, token_org="hanzo")
    b2 = server.post("/v1/research/benchmarks", {"benchmarks": [bench_payload]}, token_org="hanzo")
    server.file_scored_run("hanzo", "default", run_wire)
    pre_grant_public = server.get("/v1/research/runs", {"org": "hanzo", "id": receipt["run_id"]})["data"]
    server.post("/v1/research/grants", {"id": receipt["run_id"], "visibility": "public"}, token_org="hanzo")
    post_grant_public = server.get("/v1/research/runs", {"org": "hanzo", "id": receipt["run_id"]})["data"]
    return {
        "offline": offline_Attempt, "first_replay": first_replay, "second_replay": second_replay,
        "bench_first": b1["recorded"], "bench_duplicate": b2["recorded"],
        "pre_grant_public_count": len(pre_grant_public), "post_grant_public_count": len(post_grant_public),
    }
