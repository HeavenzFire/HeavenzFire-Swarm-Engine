"""Append-only, hash-chained JSONL ledger and resumable checkpoint helpers.

The JSONL file is the durable source of truth. Checkpoints are disposable
snapshots anchored to a verified ledger hash; they never replace ledger data.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Iterable

_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()
GENESIS = "0" * 64


def _lock_for(path: Path) -> threading.Lock:
    key = str(path.resolve())
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _event_hash(event: dict[str, Any]) -> str:
    body = {k: v for k, v in event.items() if k != "event_hash"}
    return hashlib.sha256(_canonical(body)).hexdigest()


def verify_ledger(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Verify every line and return records, head hash, and known hashes."""
    target = Path(path)
    if not target.exists():
        return {"records": [], "head_hash": GENESIS, "hashes": [GENESIS]}
    records: list[dict[str, Any]] = []
    hashes = [GENESIS]
    previous = GENESIS
    with target.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                raise ValueError(f"blank ledger line at {line_number}")
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid JSON at ledger line {line_number}") from exc
            if not isinstance(event, dict):
                raise ValueError(f"ledger line {line_number} must be an object")
            if event.get("prev_hash") != previous:
                raise ValueError(f"ledger chain mismatch at line {line_number}")
            actual = _event_hash(event)
            if event.get("event_hash") != actual:
                raise ValueError(f"ledger hash mismatch at line {line_number}")
            records.append(event)
            previous = actual
            hashes.append(actual)
    return {"records": records, "head_hash": previous, "hashes": hashes}


def append_event(path: str | os.PathLike[str], event: dict[str, Any]) -> dict[str, Any]:
    """Append and fsync one event. Existing records are verified, never rewritten."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with _lock_for(target):
        verified = verify_ledger(target)
        body = dict(event)
        body.pop("event_hash", None)
        body["prev_hash"] = verified["head_hash"]
        body["event_hash"] = _event_hash(body)
        encoded = _canonical(body).decode("utf-8") + "\n"
        with target.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        return body


def append_router_entries(path: str | os.PathLike[str], entries: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [append_event(path, {"event_type": "quota_decision", **entry}) for entry in entries]


def append_swarm_receipt(path: str | os.PathLike[str], receipt: dict[str, Any]) -> dict[str, Any]:
    """Persist a sanitized inference receipt; output text is deliberately excluded."""
    allowed = ("engine", "model", "shard", "ok", "latency_s", "chars",
               "chars_per_s", "output_sha256", "error")
    safe = {key: receipt[key] for key in allowed if key in receipt}
    return append_event(path, {"event_type": "swarm_receipt", **safe})


def write_checkpoint(path: str | os.PathLike[str], ledger_path: str | os.PathLike[str],
                     state: dict[str, Any]) -> dict[str, Any]:
    """Atomically write a checkpoint tied to a verified ledger position."""
    verified = verify_ledger(ledger_path)
    checkpoint = {
        "version": 1,
        "ledger_head_hash": verified["head_hash"],
        "ledger_records": len(verified["records"]),
        "state": state,
    }
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=target.name + ".", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(checkpoint, stream, sort_keys=True, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return checkpoint


def load_checkpoint(path: str | os.PathLike[str], ledger_path: str | os.PathLike[str]) -> dict[str, Any]:
    """Load only if the checkpoint's anchor is present in the verified ledger."""
    target = Path(path)
    checkpoint = json.loads(target.read_text(encoding="utf-8"))
    verified = verify_ledger(ledger_path)
    if checkpoint.get("version") != 1:
        raise ValueError("unsupported checkpoint version")
    if checkpoint.get("ledger_head_hash") not in verified["hashes"]:
        raise ValueError("checkpoint anchor is not present in verified ledger")
    return checkpoint
