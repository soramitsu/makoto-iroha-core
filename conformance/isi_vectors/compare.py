"""Replay the Lean ISI conformance vectors through the Makoto instruction kernel.

Each case of a `formal/lean/vectors/*.json` file names an authority, a world and one
instruction, and the outcome the registered Lean model produced (the Rust `isi_conformance`
test replays the same cases through the Rust executor and agrees with all of them). This script
translates the supported cases into a binary plan, runs the Makoto driver once per file and
compares, per case, the refusal class or every observed table that the kernel holds:
registered accounts, balances, definition totals with their mintability, definition owners,
direct permissions, role permissions and role memberships.

The remaining outcome tables (domains, NFTs, metadata, transfer controls, triggers, registry
rows) are not held by the kernel. A case is compared only when each of them equals the value
its setup implies with no change, so a Lean outcome that changes a table the kernel does not
hold can never pass. Cases whose setup or instruction the kernel does not support are counted
as not run, with the reason.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent

CLASSES = {"not_found", "unauthorized", "policy", "spec", "arithmetic", "already_exists"}

# Permission kinds of `isi_kernel` and the vector scope order: d = definition, a = account.
PERMISSIONS = {
    "CanMintAssetWithDefinition": (1, "d"),
    "CanMintAssetToAccount": (2, "da"),
    "CanBurnAsset": (3, "ad"),
    "CanBurnAssetWithDefinition": (4, "d"),
    "CanTransferAsset": (5, "ad"),
    "CanTransferAssetWithDefinition": (6, "d"),
    "CanSetParameters": (7, ""),
    "CanManageRoles": (8, ""),
    # Domain scoped: the driver keeps the domain identifier in the definition slot.
    "CanRegisterNft": (9, "d"),
    "CanManageSmartContractCode": (10, ""),
    "CanGrantSmartContractCodeManagement": (11, ""),
}

# The fixed world of the Lean conformance setups: domain 0 is owned by account 0.
DOMAINS = [(0, 0)]

# Role ids whose Lean names fall in the reserved MULTISIG_SIGNATORY namespace
# (Conformance/PermissionWorld.lean roleName).
RESERVED_ROLES = {90, 91}

MINTABLE = {"infinitely": (0, 0), "once": (1, 0), "not": (2, 0)}

CALLS = {"mint": 1, "burn": 2, "transfer": 3, "grant_permission": 4, "revoke_permission": 5,
         "grant_role": 6, "revoke_role": 7, "register_role": 8, "unregister_role": 9}


class Unsupported(Exception):
    pass


def u8(n):
    if not 0 <= n <= 255:
        raise Unsupported(f"identifier {n} does not fit the plan")
    return bytes([n])


def decimal(text):
    raw = text.encode()
    if len(raw) > 255:
        raise Unsupported("quantity text too long")
    return u8(len(raw)) + raw


def trim(text):
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def token(grant):
    name = grant["permission"]
    if name not in PERMISSIONS:
        raise Unsupported(f"permission {name}")
    kind, order = PERMISSIONS[name]
    scope = grant["scope"]
    if len(scope) != len(order):
        raise Unsupported(f"scope of {name} is not global")
    d = a = 255
    for letter, value in zip(order, scope):
        if letter == "d":
            d = value
        else:
            a = value
    return kind, d, a


def mintable(text):
    if text in MINTABLE:
        return MINTABLE[text]
    if text.startswith("limited:"):
        return 3, int(text.split(":")[1])
    raise Unsupported(f"mintability {text}")


def encode_case(case):
    setup = case["setup"]
    for key in ("nfts", "metadata", "nft_metadata", "triggers", "daily_aliases",
                "ownership_generations", "registry_metadata"):
        if setup.get(key):
            raise Unsupported(f"setup {key}")
    if setup.get("contract") is not None or setup.get("metadata_limit") is not None:
        raise Unsupported("setup contract or metadata limit")
    call_kind, args = next(iter(case["call"].items()))
    if call_kind not in CALLS:
        raise Unsupported(f"instruction {call_kind}")
    name = case["name"].encode()
    out = bytearray(u8(len(name)) + name + u8(case["authority"]))
    out += u8(len(setup["accounts"])) + b"".join(u8(a) for a in setup["accounts"])
    out += u8(len(setup["definitions"]))
    for d in setup["definitions"]:
        kind, budget = mintable(d["mintable"])
        scale = 255 if d["scale"] is None else d["scale"]
        out += u8(d["id"]) + u8(d["owner"]) + u8(scale) + u8(kind) + budget.to_bytes(4, "little")
    out += u8(len(setup["balances"]))
    for b in setup["balances"]:
        out += u8(b["account"]) + u8(b["definition"]) + decimal(b["quantity"])
    out += u8(len(setup["grants"]))
    for g in setup["grants"]:
        kind, d, a = token(g)
        out += u8(g["account"]) + u8(kind) + u8(d) + u8(a)
    out += u8(len(setup["roles"]))
    for r in setup["roles"]:
        out += u8(r["id"]) + u8(len(r["permissions"]))
        for p in r["permissions"]:
            kind, d, a = token(p)
            out += u8(kind) + u8(d) + u8(a)
        out += u8(len(r["members"])) + b"".join(u8(m) for m in r["members"])
    out += u8(len(DOMAINS)) + b"".join(u8(d) + u8(o) for d, o in DOMAINS)
    out += u8(CALLS[call_kind])
    if call_kind in ("mint", "burn", "transfer"):
        out += u8(args["account"]) + u8(args["definition"])
        out += u8(args.get("destination", 255)) + decimal(args["quantity"])
    elif call_kind in ("grant_permission", "revoke_permission"):
        kind, d, a = token(args)
        out += u8(args["account"]) + u8(kind) + u8(d) + u8(a)
    elif call_kind in ("grant_role", "revoke_role"):
        out += u8(args["account"]) + u8(args["role"])
    elif call_kind == "register_role":
        out += u8(args["role"]) + u8(args["role"] in RESERVED_ROLES) + u8(args["account"])
        out += u8(len(args["permissions"]))
        for perm in args["permissions"]:
            out += bytes(token(perm))
    else:
        out += u8(args["role"])
    return bytes(out)


def frame_violations(case, ok):
    """Outcome tables the kernel does not hold must equal what the setup implies unchanged."""
    setup = case["setup"]
    expected_frame = {
        "domains": ["0:0"],
        "nfts": [],
        "metadata": [],
        "nft_metadata": [],
        "controls": [],
        "active_triggers": [],
        "ownership_rows": [],
        "registry_entities": [],
        "registry_metadata": [],
    }
    if setup.get("triggers") or setup.get("nfts"):
        raise Unsupported("frame of triggers or NFTs")
    return [k for k, v in expected_frame.items() if ok.get(k) != v]


def expected_lines(case, ok):
    lines = set()
    for a in ok["accounts"]:
        lines.add(f"account {a}")
    for b in ok["balances"]:
        lines.add(f"balance {b['account']} {b['definition']} {trim(b['quantity'])}")
    for s in ok["supplies"]:
        lines.add(f"supply {s['definition']} {s['mintable']} {trim(s['quantity'])}")
    for pair in ok["definition_owners"]:
        d, a = pair.split(":")
        lines.add(f"owner {d} {a}")
    for p in ok["permissions"]:
        kind, d, a = token(p)
        lines.add(f"permission {p['account']} {kind} {'-' if d == 255 else d} {'-' if a == 255 else a}")
    for r in ok["role_definitions"]:
        lines.add(f"role {r['id']}")
        for p in r["permissions"]:
            kind, d, a = token(p)
            lines.add(f"role_permission {r['id']} {kind} {'-' if d == 255 else d} {'-' if a == 255 else a}")
    for m in ok["roles"]:
        lines.add(f"member {m['account']} {m['role']}")
    return lines


def observed_lines(block):
    lines = set()
    for line in block:
        words = line.split()
        if words[0] in ("balance", "supply"):
            words[-1] = trim(words[-1])
        lines.add(" ".join(words))
    return lines


def run_file(driver, path, scratch, report, models):
    cases = json.loads(path.read_text())["cases"]
    supported = []
    skipped = {}
    for case in cases:
        try:
            supported.append((case, encode_case(case)))
        except Unsupported as reason:
            skipped[case["name"]] = str(reason)
    counts = {"cases": len(cases), "run": len(supported), "agree": 0, "disagree": 0,
              "accepted": 0, "rejected": 0, "not_run": len(skipped)}
    for name, reason in skipped.items():
        report.append(f"not-run {path.name} {name}: {reason}")
    if not supported:
        return counts
    plan = bytearray(b"ISV1" + len(supported).to_bytes(2, "little"))
    for _, encoded in supported:
        plan += encoded
    plan_path = scratch / f"{path.stem}.plan"
    plan_path.write_bytes(plan)
    run = subprocess.run([driver, plan_path], capture_output=True, text=True)
    plan_path.unlink()
    if run.returncode != 0:
        raise RuntimeError(f"driver failed on {path.name}: {run.stdout[-500:]} {run.stderr[-500:]}")
    blocks = []
    current = None
    for line in run.stdout.splitlines():
        if line.startswith("case "):
            current = [line[5:], []]
        elif line == "end":
            blocks.append(current)
            current = None
        else:
            current[1].append(line)
    if len(blocks) != len(supported):
        raise RuntimeError(f"{path.name}: {len(blocks)} outcomes for {len(supported)} cases")
    for (case, _), (name, lines) in zip(supported, blocks, strict=True):
        if name != case["name"]:
            raise RuntimeError(f"{path.name}: outcome for {name} where {case['name']} was expected")
        outcome = case["outcome"]
        verdict = None
        if "err" in outcome:
            counts["rejected"] += 1
            want = f"err {outcome['err']}"
            got = lines[0] if lines else "(nothing)"
            verdict = got == want
            detail = f"Lean {want}, Makoto {got}"
        else:
            counts["accepted"] += 1
            ok = outcome["ok"]
            frame = frame_violations(case, ok)
            if frame:
                verdict = False
                detail = f"Lean changes tables the kernel does not hold: {frame}"
            elif not lines or lines[0] != "ok":
                verdict = False
                detail = f"Lean ok, Makoto {lines[:1]}"
            else:
                want = expected_lines(case, ok)
                got = observed_lines(lines[1:])
                verdict = want == got
                detail = f"missing {sorted(want - got)} extra {sorted(got - want)}"
        if verdict:
            counts["agree"] += 1
            models[case["model"]] = models.get(case["model"], 0) + 1
            report.append(f"agree {path.name} {case['name']}")
        else:
            counts["disagree"] += 1
            report.append(f"DISAGREE {path.name} {case['name']}: {detail}")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--vectors", type=Path, required=True,
                        help="the Rust checkout's formal/lean/vectors directory")
    parser.add_argument("--files", nargs="*", default=["asset_numeric.json"])
    parser.add_argument("--report", type=Path)
    parser.add_argument("--record", type=Path,
                        help="write the agreed cases per Lean model, with the vector file digests, "
                             "for docs/instruction_coverage.py (only when nothing disagrees)")
    parser.add_argument("--scratch", type=Path, default=HERE / "target/plans")
    parser.add_argument("--package", type=Path, default=HERE,
                        help="driver package to build (a staged copy of this directory)")
    args = parser.parse_args()
    package = args.package.resolve()
    subprocess.run([args.kamotsu.resolve(), "--package", package, "build"], check=True,
                   stdout=subprocess.DEVNULL)
    driver = package / "target/debug/isi_vectors"
    scratch = args.scratch.resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    report = []
    totals = {}
    per_file = {}
    models = {}
    for name in args.files:
        counts = run_file(driver, args.vectors / name, scratch, report, models)
        per_file[name] = counts
        report.append(f"{name}: {counts}")
        for k, v in counts.items():
            totals[k] = totals.get(k, 0) + v
    report.append(f"Lean vectors: {totals}")
    text = "\n".join(report) + "\n"
    if args.report:
        args.report.write_text(text)
    if args.record and not totals.get("disagree"):
        record = {
            "schema": "makoto.isi_vectors.v1",
            "driver_sha256": hashlib.sha256(driver.read_bytes()).hexdigest(),
            "files": {name: {"sha256": hashlib.sha256((args.vectors / name).read_bytes()).hexdigest(),
                             **per_file[name]} for name in args.files},
            "models": dict(sorted(models.items())),
        }
        args.record.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
    print(text, end="")
    return 1 if totals.get("disagree") else 0


if __name__ == "__main__":
    sys.exit(main())
