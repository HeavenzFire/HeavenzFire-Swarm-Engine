#!/usr/bin/env python3
"""Build a reproducible handoff packet from the append-only quota ledger and Git state.

Pure stdlib. Reads local files and Git metadata only; performs no network calls,
provider requests, quota routing, or Git writes.
"""
import argparse
import json
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


def git_value(args, cwd):
    result = subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def collect_git_state(cwd):
    root = Path(cwd).resolve()
    branch = git_value(["branch", "--show-current"], root)
    head_sha = git_value(["rev-parse", "HEAD"], root)
    status = git_value(["status", "--porcelain=v1", "--untracked-files=all"], root)
    dirty_files = [line[3:] for line in status.splitlines() if len(line) >= 4]
    remote = ""
    try:
        remote = git_value(["remote", "get-url", "origin"], root)
    except subprocess.CalledProcessError:
        pass
    if "://" in remote:
        repo = urlparse(remote).path.lstrip("/")
    elif ":" in remote:
        repo = remote.split(":", 1)[1].lstrip("/")
    else:
        repo = remote.lstrip("/")
    repo = repo.rstrip("/").removesuffix(".git")
    if "/" not in repo:
        repo = root.name
    return {
        "repo": repo,
        "branch": branch,
        "head_sha": head_sha,
        "dirty_files": dirty_files,
    }


def read_ledger(path):
    entries = []
    source = Path(path)
    if not source.exists():
        return entries
    with source.open("r", encoding="utf-8") as handle:
        for line_number, raw in enumerate(handle, 1):
            if not raw.strip():
                continue
            try:
                entry = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{source}:{line_number}: invalid JSON: {exc.msg}") from exc
            if not isinstance(entry, dict):
                raise ValueError(f"{source}:{line_number}: each JSONL record must be an object")
            entries.append(entry)
    return entries


def summarize_ledger(entries, tail_size=20):
    lanes = defaultdict(lambda: {"dispatch": 0, "reroute": 0, "defer": 0, "dedupe": 0,
                                  "other": 0, "last_remaining": None})
    decisions = defaultdict(int)
    for entry in entries:
        decision = str(entry.get("decision", "unknown"))
        decisions[decision] += 1
        lane_name = entry.get("lane") or "unassigned"
        summary = lanes[lane_name]
        summary[decision if decision in ("dispatch", "reroute", "defer", "dedupe") else "other"] += 1
        if entry.get("quota_remaining_after") is not None:
            summary["last_remaining"] = entry["quota_remaining_after"]
    return {
        "entry_count": len(entries),
        "decision_counts": dict(sorted(decisions.items())),
        "lanes": {name: lanes[name] for name in sorted(lanes)},
        "tail": entries[-tail_size:] if tail_size else [],
    }


def build_packet(git_state, ledger_entries, goal, done, next_steps, constraints, tail_size=20):
    return {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "goal": goal,
        "repo": git_state["repo"],
        "branch": git_state["branch"],
        "head_sha": git_state["head_sha"],
        "working_tree": {
            "clean": not git_state["dirty_files"],
            "dirty_files": git_state["dirty_files"],
        },
        "done": done,
        "next": next_steps,
        "constraints": constraints,
        "ledger": summarize_ledger(ledger_entries, tail_size),
    }


def render_markdown(packet):
    tree = packet["working_tree"]
    lines = [
        "# Swarm handoff packet",
        "",
        f"- **Goal:** {packet['goal']}",
        f"- **Repository:** {packet['repo']}",
        f"- **Branch:** {packet['branch']}",
        f"- **HEAD:** `{packet['head_sha']}`",
        f"- **Working tree:** {'clean' if tree['clean'] else 'dirty'}",
        f"- **Generated (UTC):** {packet['generated_at_utc']}",
        "",
        "## Git changes",
    ]
    lines.extend([f"- `{name}`" for name in tree["dirty_files"]] or ["- None"])
    lines.extend(["", "## Completed"])
    lines.extend([f"- {item}" for item in packet["done"]] or ["- None recorded"])
    lines.extend(["", "## Next"])
    lines.extend([f"- {item}" for item in packet["next"]] or ["- None recorded"])
    lines.extend(["", "## Constraints"])
    lines.extend([f"- {item}" for item in packet["constraints"]] or ["- None recorded"])
    ledger = packet["ledger"]
    lines.extend(["", "## Ledger summary", "", f"- Entries: {ledger['entry_count']}"])
    for decision, count in ledger["decision_counts"].items():
        lines.append(f"- {decision}: {count}")
    lines.extend(["", "### By lane"])
    if ledger["lanes"]:
        for lane, values in ledger["lanes"].items():
            lines.append(
                f"- **{lane}:** dispatch={values['dispatch']}, reroute={values['reroute']}, "
                f"defer={values['defer']}, dedupe={values['dedupe']}, "
                f"last_remaining={values['last_remaining']}"
            )
    else:
        lines.append("- No lane records")
    lines.extend(["", "## Recent ledger records", "", "```json"])
    lines.append(json.dumps(ledger["tail"], indent=2, sort_keys=True))
    lines.extend(["```", ""])
    return "\n".join(lines)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", default="ledger/quota-ledger.jsonl")
    parser.add_argument("--cwd", default=".")
    parser.add_argument("--goal", default="Resume HeavenzFire swarm work")
    parser.add_argument("--done", action="append", default=[])
    parser.add_argument("--next", dest="next_steps", action="append", default=[])
    parser.add_argument("--constraint", action="append", default=[])
    parser.add_argument("--tail", type=int, default=20)
    parser.add_argument("--json-out")
    parser.add_argument("--markdown-out")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.tail < 0:
        raise SystemExit("--tail must be nonnegative")
    try:
        git_state = collect_git_state(args.cwd)
        ledger = read_ledger(args.ledger)
        packet = build_packet(git_state, ledger, args.goal, args.done,
                              args.next_steps, args.constraint, args.tail)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"handoff-cli: {exc}", file=sys.stderr)
        return 2
    json_text = json.dumps(packet, indent=2, sort_keys=True) + "\n"
    markdown_text = render_markdown(packet)
    if args.json_out:
        Path(args.json_out).write_text(json_text, encoding="utf-8")
    if args.markdown_out:
        Path(args.markdown_out).write_text(markdown_text, encoding="utf-8")
    if not args.json_out and not args.markdown_out:
        sys.stdout.write(json_text)
    else:
        print(f"HANDOFF_PACKET_WRITTEN json={bool(args.json_out)} markdown={bool(args.markdown_out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
