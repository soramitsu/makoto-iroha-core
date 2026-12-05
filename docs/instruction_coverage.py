#!/usr/bin/env python3
"""Generate instruction-coverage.md from the Rust Lean ISI catalog and conformance vectors.

The catalog (`formal/lean/report.json` in the Rust checkout) has one unit per registered
instruction or per variant of a boxed or operation-enum instruction. Every unit gets one row.
The Makoto status of each unit is declared in STATUS below; anything not listed is open.
The Makoto column comes from `isi_vectors.json`, which `conformance/isi_vectors/compare.py
--record` writes after the Makoto driver has replayed the Lean vectors with no disagreement; the
record is refused when a vector file it names has changed in the Rust checkout.

Usage: instruction_coverage.py --rust /path/to/iroha [--check]
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "instruction-coverage.md"
RECORD = HERE / "isi_vectors.json"

EXECUTED = "Executed; matches Rust"
REPLAYED = "History replay; matches Rust originals"
UNCOMPARED = "History replay; not compared"
KERNEL = "Instruction kernel; matches Lean vectors"
OPEN = "Open"

WORLD_EXEC = (
    "`ledger_exec` on `isi_kernel`; [world_exec](../conformance/world_exec/README.md) chained "
    "blocks: successor World root, ordered decision and post-state compared with Rust; "
    "[isi_vectors](../conformance/isi_vectors/compare.py): accepted and rejected Lean cases"
)
GRANT_HISTORY = (
    "`grant_history`; [grant_history](../conformance/grant_history/README.md): candidate "
    "originals compared with Rust and the certified World; not applied by `ledger_exec`"
)
KERNEL_VECTORS = (
    "`isi_kernel`; [isi_vectors](../conformance/isi_vectors/compare.py): accepted and rejected "
    "Lean cases"
)

# Units with Makoto support. Keep this list exact: a unit appears only when the stated
# comparison ran and passed.
STATUS = {
    "iroha.transfer/Asset": (EXECUTED, WORLD_EXEC),
    "iroha.mint/Asset": (EXECUTED, WORLD_EXEC),
    "iroha.burn/Asset": (EXECUTED, WORLD_EXEC),
    "iroha.grant/Permission": (REPLAYED, f"{GRANT_HISTORY}; {KERNEL_VECTORS}"),
    "iroha.revoke/Permission": (REPLAYED, f"{GRANT_HISTORY}; {KERNEL_VECTORS}"),
    "iroha.register/Role": (REPLAYED, f"{GRANT_HISTORY}; {KERNEL_VECTORS}"),
    "iroha.unregister/Role": (
        KERNEL,
        f"{KERNEL_VECTORS}; `grant_history` also removes the role row, which no captured Rust "
        "history exercises",
    ),
    "iroha.grant/Role": (KERNEL, KERNEL_VECTORS),
    "iroha.revoke/Role": (KERNEL, KERNEL_VECTORS),
    "iroha.grant/RolePermission": (REPLAYED, GRANT_HISTORY),
    "iroha.revoke/RolePermission": (REPLAYED, GRANT_HISTORY),
}


def makoto_vectors(vectors: Path) -> tuple[dict[str, int], dict]:
    """Agreed Lean cases per model from the driver record, checked against the vector files."""
    if not RECORD.exists():
        return {}, {}
    record = json.loads(RECORD.read_text())
    if record.get("schema") != "makoto.isi_vectors.v1":
        raise SystemExit(f"{RECORD.name}: unknown schema")
    for name, entry in record["files"].items():
        digest = hashlib.sha256((vectors / name).read_bytes()).hexdigest()
        if digest != entry["sha256"] or entry["disagree"] != 0:
            raise SystemExit(f"{RECORD.name}: {name} changed since the Makoto run; rerun compare.py")
    return record["models"], record["files"]


def vector_counts(vectors: Path) -> collections.Counter:
    counts: collections.Counter = collections.Counter()
    for path in sorted(vectors.glob("*.json")):
        data = json.loads(path.read_text())
        if data.get("schema") != "iroha.isi_conformance.v1":
            continue
        for case in data["cases"]:
            counts[case["model"]] += 1
    return counts


def render(rust: Path) -> str:
    report_path = rust / "formal/lean/report.json"
    raw = report_path.read_bytes()
    report = json.loads(raw)
    subject = report["subject"]
    units = sorted(report["units"], key=lambda u: (u["kind"], u["name"]))
    names = {u["name"] for u in units}
    unknown = sorted(set(STATUS) - names)
    if unknown:
        raise SystemExit(f"STATUS names units missing from the catalog: {unknown}")
    vectors = vector_counts(rust / "formal/lean/vectors")
    makoto, files = makoto_vectors(rust / "formal/lean/vectors")
    commit = subprocess.run(
        ["git", "-C", str(rust), "log", "-1", "--format=%h", "--", "formal/lean/report.json"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    digest = hashlib.sha256(raw).hexdigest()

    totals = collections.Counter(STATUS.get(u["name"], (OPEN, ""))[0] for u in units)
    lean_total = sum(vectors[u["model"]] for u in units)
    lean_supported = sum(vectors[u["model"]] for u in units if u["name"] in STATUS)
    lines = [
        "# Instruction coverage",
        "",
        "One row per unit of the Rust Lean instruction catalog: every registered first-release",
        "instruction, with boxed and operation-enum instructions split into the variants their",
        "handlers execute separately. Generated by `instruction_coverage.py` from",
        f"`formal/lean/report.json` at Rust commit `{commit}` (SHA-256 `{digest[:16]}`):",
        f"{subject['registered']} registered wire identifiers, {len(units)} catalog units.",
        "",
        "Status:",
        "",
        f"- **{EXECUTED}**: `ledger_exec` applies the instruction from the predecessor World and the",
        "  signed block and computes the successor World commitment, which equals the Rust",
        "  certified root on the captured histories. The handlers are `isi_kernel`, which also",
        "  replays the unit's Lean conformance cases (accepted and rejected) with the same",
        "  outcomes as the Lean model and the Rust `isi_conformance` test. The scope is Global",
        "  transparent numeric assets; owner and holder authority, plus mint, burn and transfer",
        "  under a proven direct permission or any proven held role; transaction fees and",
        "  whole-transaction rollback. In blocks, a refusal whose Rust block decision has not been",
        "  compared (for example a non-holder without a proven grant), a definition outside the",
        "  selected originals, a mint that consumes a limited mintability and other asset kinds",
        "  stop execution of the block. Open within this scope: selected accounts are proven",
        "  present but their metadata is not read, so account-level transfer controls and",
        "  holding limits are not checked (no captured history or Lean case sets them).",
        f"- **{REPLAYED}**: Makoto reconstructs the affected originals from signed history and",
        "  they are compared with the Rust originals; the instruction does not yet update the",
        "  executed World. Where the Makoto column is non-zero, `isi_kernel` also matches the",
        "  unit's Lean cases.",
        f"- **{UNCOMPARED}**: implemented in the history replay without a Rust comparison.",
        f"- **{KERNEL}**: `isi_kernel` executes the instruction on a decoded World and matches",
        "  every Lean case of its model, accepted and rejected (the cases the Rust",
        "  `isi_conformance` test replays). It does not yet update the World commitment, so a block",
        "  containing it stops `ledger_exec`. Scope: post-genesis rules, the permission kinds the",
        "  cases use; other permission kinds are left undecided.",
        f"- **{OPEN}**: no Makoto execution. A block containing it stops `ledger_exec`.",
        "",
        "The Lean column counts the cases in `formal/lean/vectors` for the unit's model; the",
        "Makoto column counts those the Makoto implementation itself has run and matched.",
        "",
        "| Status | Units |",
        "| --- | --- |",
    ]
    for status in (EXECUTED, REPLAYED, KERNEL, UNCOMPARED, OPEN):
        lines.append(f"| {status} | {totals[status]} |")
    lines += [
        "",
        f"Lean cases for supported units: {lean_supported} of {lean_total}; run by Makoto and "
        f"matching: {sum(makoto.values())}"
        + (" (" + ", ".join(f"`{n}` {e['agree']} of {e['cases']}" for n, e in sorted(files.items()))
           + ")" if files else "")
        + ".",
        "",
        "| Family | Instruction | Lean model | Status | Lean cases | Makoto cases | Evidence |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for u in units:
        status, evidence = STATUS.get(u["name"], (OPEN, ""))
        name = u["name"].replace("|", "\\|")
        lines.append(
            f"| {u['kind']} | `{name}` | `{u['model']}` | {status} | {vectors[u['model']]} | "
            f"{makoto.get(u['model'], 0)} | {evidence} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rust", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = render(args.rust)
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT.name} is stale", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
