"""Wave 4 shared contract v1 (coordinator-owned).

Canonical, hashable record types exchanged between T (w4_teacher), L (w4_rank) and J (w4_joint):
State, Action, QueryRow, EpisodeRow and ResultRow. Plus the frozen fixtures, a filtered read of the v19b baseline,
and a deterministic split for synthetic parents.

Rules (fail closed):
* Canonical JSON: sorted keys, no whitespace. Arithmetic values are stored as decimal *strings*, so large integers
  round-trip exactly. Hashes are the SHA-256 of the canonical JSON.
* Every record carries `schema` = "w4.<kind>.v1" and its own hash. `load_*` recomputes the hash and rejects a
  mismatch, unknown fields, missing fields or a wrong schema.
* Action: one legal arithmetic write (op, ordered inputs, result). Only + and * are canonicalised (inputs sorted).
  - and / keep the order. Results must be positive, at most the value limit, and exact for /.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import lzma
from pathlib import Path

SCHEMA_VERSION = "v1"
OPS = ("+", "-", "*", "/")


class ContractError(ValueError):
    pass


# ------------------------------------------------------------------------------------------- canonical form
def _canon(x):
    if isinstance(x, bool):
        return x
    if isinstance(x, int):
        return str(x)
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    if isinstance(x, dict):
        return {str(k): _canon(v) for k, v in x.items()}
    if x is None or isinstance(x, (str, float)):
        return x
    raise ContractError(f"non-canonical type {type(x).__name__}")


def canonical_json(obj) -> str:
    return json.dumps(_canon(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha(obj) -> str:
    return hashlib.sha256(canonical_json(obj).encode()).hexdigest()


def _ints(xs):
    return [int(v) for v in xs]


# ------------------------------------------------------------------------------------------- action
def apply_op(op: str, a: int, b: int) -> int | None:
    """Result of a legal write or None (non-positive or inexact)."""
    if op == "+":
        v = a + b
    elif op == "-":
        v = a - b
    elif op == "*":
        v = a * b
    elif op == "/":
        if b == 0 or a % b:
            return None
        v = a // b
    else:
        raise ContractError(f"bad op {op!r}")
    return v if v > 0 else None


def make_action(op: str, a: int, b: int, limit: int) -> dict:
    """Canonical legal action. Raises ContractError if illegal."""
    a, b = int(a), int(b)
    if op not in OPS:
        raise ContractError(f"bad op {op!r}")
    if a <= 0 or b <= 0:
        raise ContractError("operands must be positive")
    v = apply_op(op, a, b)
    if v is None or v > limit:
        raise ContractError(f"illegal write {a}{op}{b} (limit {limit})")
    if op in "+*" and a > b:
        a, b = b, a
    body = {"schema": f"w4.action.{SCHEMA_VERSION}", "op": op, "inputs": [a, b], "result": v}
    body["action_id"] = sha(body)[:16]
    return body


def legal_actions(values, limit: int) -> list[dict]:
    """All legal canonical writes from a set of available values (deduplicated by action_id, stable order)."""
    vals = sorted(set(int(v) for v in values))
    out, seen = [], set()
    for a in vals:
        for b in vals:
            for op in OPS:
                v = apply_op(op, a, b)
                if v is None or v > limit:
                    continue
                act = make_action(op, a, b, limit)
                if act["action_id"] not in seen:
                    seen.add(act["action_id"])
                    out.append(act)
    return out


# ------------------------------------------------------------------------------------------- records
_FIELDS = {
    "state": ["parent", "split", "episode", "step", "prefix_hash", "registers", "seen_targets", "remaining_goals",
              "value_limit", "live_outs", "suffix_uses", "free_slots", "local_goals", "budget", "scope"],
    "query": ["state_key", "candidate_set_hash", "action_id", "scope", "proof_status", "lower", "upper",
              "witness_ref", "solver_config", "cpu", "reason"],
    "episode": ["parent", "split", "episode", "policy_version", "beta", "step", "state_key", "proposed_action",
                "executed_action", "expert_queried", "parent_snapshot", "intervention"],
    "result": ["id", "arm", "seed", "baseline", "raw", "retained", "replay_status", "cost_breakdown",
               "failure_reason", "program_hash", "artifact_path"],
}
SCOPES = ("relaxed_full", "physical_residual", "fixed_window", "restricted_pool")
PROOF = ("EXACT", "BOUNDED", "INFEASIBLE_PROVEN", "UNKNOWN")
_FREEFORM = ("solver_config", "cost_breakdown", "parent_snapshot", "intervention", "proposed_action",
             "executed_action", "witness_ref")
_HASHKEY = {"state": "state_key", "query": "row_hash", "episode": "row_hash", "result": "row_hash"}


def _make(kind: str, fields: dict) -> dict:
    need = _FIELDS[kind]
    missing = [k for k in need if k not in fields]
    extra = [k for k in fields if k not in need]
    if missing or extra:
        raise ContractError(f"{kind}: missing={missing} extra={extra}")
    if "scope" in fields and fields["scope"] not in SCOPES:
        raise ContractError(f"{kind}: bad scope {fields['scope']!r}")
    if kind == "query" and fields["proof_status"] not in PROOF:
        raise ContractError(f"query: bad proof_status {fields['proof_status']!r}")
    fields = dict(fields)
    for k in _FREEFORM:
        if k in fields:
            fields[k] = _canon(fields[k])     # free-form payloads are stored canonically (ints as strings)
    body = {"schema": f"w4.{kind}.{SCHEMA_VERSION}", **fields}
    body[_HASHKEY[kind]] = sha(body)
    return body


def make_state(**f) -> dict:
    """State. `registers` is the ordered physical register file (None = empty slot); `live_outs` is a list of
    [slot, value] pairs that must hold at the window boundary. Arithmetic values are ints."""
    f = dict(f)
    missing = [k for k in _FIELDS["state"] if k not in f]
    if missing:
        raise ContractError(f"state: missing={missing}")
    f["registers"] = [None if v is None else int(v) for v in f["registers"]]
    for k in ("seen_targets", "remaining_goals", "local_goals", "suffix_uses"):
        f[k] = sorted(_ints(f[k]))
    f["live_outs"] = sorted([[int(s), int(v)] for s, v in f["live_outs"]])
    f["free_slots"] = sorted(_ints(f["free_slots"]))
    return _make("state", f)


def make_query(**f) -> dict:
    return _make("query", f)


def make_episode(**f) -> dict:
    return _make("episode", f)


def make_result(**f) -> dict:
    return _make("result", f)


def relaxed_values(state: dict) -> list[int]:
    """Relaxed projection: every value currently in a register plus every target already seen."""
    return sorted({int(v) for v in state["registers"] if v is not None} | {int(v) for v in state["seen_targets"]})


# ------------------------------------------------------------------------------------------- (de)serialisation
def dumps(rec: dict) -> str:
    return canonical_json(rec)


def loads(line: str, kind: str) -> dict:
    """Parse one JSONL line of the given kind; ints are restored where the contract stores values.
    Fails closed on schema, field set or hash mismatch."""
    raw = json.loads(line)
    if raw.get("schema") != f"w4.{kind}.{SCHEMA_VERSION}":
        raise ContractError(f"schema mismatch: {raw.get('schema')!r} != w4.{kind}.{SCHEMA_VERSION}")
    hk = _HASHKEY[kind] if kind != "action" else "action_id"
    got = raw.pop(hk, None)
    rec = _restore(kind, raw)
    want = sha(rec) if kind != "action" else sha(rec)[:16]
    if got != want:
        raise ContractError(f"{kind}: hash mismatch")
    rec[hk] = got
    return rec


_INT_KEYS = {"step", "episode", "value_limit", "budget", "seed", "baseline", "raw", "retained", "result",
             "lower", "upper"}
_INT_LIST_KEYS = {"seen_targets", "remaining_goals", "local_goals", "suffix_uses", "free_slots", "inputs"}


def _restore(kind, raw):
    out = {}
    for k, v in raw.items():
        if k == "registers":
            out[k] = [None if x is None else int(x) for x in v]
        elif k == "live_outs":
            out[k] = [[int(s), int(x)] for s, x in v]
        elif k in _INT_LIST_KEYS:
            out[k] = [int(x) for x in v]
        elif k in _INT_KEYS and isinstance(v, str):
            out[k] = int(v)
        else:
            out[k] = v
    return out


# ------------------------------------------------------------------------------------------- baseline reader
V19B_SHA256 = "1165276f3160731829769158d71f95e01d86aed79e789d1f66a76f044b418a41"
V19B_TOTAL = 151941


def read_v19b_rows(path, allow_ids, expected_sha: str = V19B_SHA256) -> dict:
    """Validate the decompressed CSV byte stream against the metadata SHA-256 *before* parsing, then return
    programs only for allowlisted IDs. Never parses rows outside `allow_ids`."""
    path = Path(path)
    data = lzma.open(path).read() if path.suffix == ".xz" else path.read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if got != expected_sha:
        raise ContractError(f"v19b sha mismatch {got[:16]} != {expected_sha[:16]}")
    allow = set(allow_ids)
    out = {}
    for row in csv.DictReader(io.StringIO(data.decode())):
        if row["id"] in allow:
            out[row["id"]] = [tuple(i) for i in json.loads(row["program"])]
    missing = allow - out.keys()
    if missing:
        raise ContractError(f"allowlisted IDs missing from baseline: {sorted(missing)[:5]}")
    return out


# ------------------------------------------------------------------------------------------- synthetic split
def parent_key(starts, goals, limit) -> str:
    """Canonical key of a synthetic parent (before any window/permutation expansion)."""
    return sha({"starts": sorted(_ints(starts)), "goals": sorted(_ints(goals)), "limit": int(limit)})


def synthetic_split(starts, goals, limit, heldout_frac: float = 0.25, salt: str = "w4-split-v1") -> str:
    """Deterministic train/heldout assignment of a synthetic parent; descendants inherit it."""
    h = hashlib.sha256((salt + parent_key(starts, goals, limit)).encode()).digest()
    return "heldout" if int.from_bytes(h[:8], "big") / 2 ** 64 < heldout_frac else "train"


# ------------------------------------------------------------------------------------------- fixtures
FIXTURE_TINY = {"starts": [1], "goals": [3, 4], "limit": 8, "optimum": 3, "optimal_values": [2, 3, 4]}


def relaxed_optimum(starts, goals, limit, max_depth: int = 8):
    """Brute-force BFS over value sets (reference). Returns (writes, one optimal value sequence) or (None, None)."""
    start = frozenset(_ints(starts))
    goals = set(_ints(goals))
    if goals <= start:
        return 0, []
    frontier = [(start, [])]
    seen = {start}
    for d in range(1, max_depth + 1):
        nxt = []
        for vals, path in frontier:
            for act in legal_actions(vals, limit):
                v = act["result"]
                if v in vals:
                    continue
                nv = vals | {v}
                if goals <= nv:
                    return d, path + [v]
                if nv not in seen:
                    seen.add(nv)
                    nxt.append((nv, path + [v]))
        frontier = nxt
    return None, None


def fixture_physical_overwrite():
    """Physical case: overwriting a still-needed operand breaks the suffix.
    Puzzle: starts (1,), targets (3, 4), limit 8, 2 registers (r0 holds the start 1).
    good: r1=1+1 (2); r1=2+1 (3, target seen); r1=3+1 (4)   -> valid, 3 writes.
    bad:  r1=1+1 (2); r0=2+2 (4, overwrites the only 1); then the suffix write intended as 3 = 2+1 computes
          2+4 = 6, so target 3 is never produced and check_program must reject it."""
    from .io import Puzzle
    p = Puzzle(id="fixture_overwrite", starting_values=(1,), targets=(3, 4), value_limit=8, registers=2)
    good = [("+", 0, 0, 1), ("+", 1, 0, 1), ("+", 1, 0, 1)]
    bad_prefix = [("+", 0, 0, 1), ("+", 1, 1, 0)]          # r0 := 4, the start value 1 is lost
    suffix = [("+", 1, 0, 1)]                                  # intended 3 = 2 + 1, now computes 2 + 4 = 6
    return p, good, bad_prefix + suffix
