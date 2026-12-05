"""Compare Makoto World commitments and independent block execution with Rust evidence.

The Makoto driver receives World snapshots, originals and signed blocks only. It never
receives a World root. This script compares each computed root with the roots that Rust
validators recorded: the World export report (`rust-worlds.json`), the finality report
(`rust-finality.json` or `certified-cuts.json`) and the post-execution root inside the
certified result of each executed block (`H.wire`), whose preimage must hash to the
result digest Rust recorded for that height.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def varint(data, offset):
    size = 0
    for shift in range(0, 64, 7):
        byte = data[offset]
        offset += 1
        size |= (byte & 127) << shift
        if byte < 128:
            return offset, size
    raise ValueError("invalid compact length")


def field(data, offset):
    start, size = varint(data, offset)
    return start, start + size


def fields(data, start, end):
    out = []
    while start < end:
        span = field(data, start)
        out.append(span)
        start = span[1]
    if start != end:
        raise ValueError("field overrun")
    return out


def marked_blake2(data):
    digest = bytearray(hashlib.blake2b(data, digest_size=32).digest())
    digest[31] |= 1
    return bytes(digest)


def certified_result(wire):
    """Return (result digest, height, post-execution World root) of an executed block."""
    body = fields(wire, 41, len(wire))
    if len(body) != 4 or wire[body[3][0]] != 1:
        raise ValueError("expected an executed block with a commit certificate")
    certificate = field(wire, body[3][0] + 1)
    _, _, preimage, _ = fields(wire, *certificate)
    raw = wire[preimage[0] + 8:preimage[1]]
    if int.from_bytes(wire[preimage[0]:preimage[0] + 8], "little") != len(raw):
        raise ValueError("bad preimage length")
    header, frame = raw[:221], raw[221:]
    digest = hashlib.sha256(b"iroha/sumeragi/result/v1" + header
                            + marked_blake2(b"iroha/sumeragi/result-body/v1" + frame)).hexdigest()
    payload = frame[40:]
    height, execution, _, _, _ = fields(payload, 0, len(payload))
    exec_fields = fields(payload, *execution)
    world = exec_fields[4]
    return (digest, int.from_bytes(payload[height[0]:height[1]], "little"),
            payload[world[0]:world[1]].hex())


def rust_roots(capture):
    """Collect every Rust-recorded root per height, keyed by source name."""
    roots = {}

    def note(height, source, root):
        roots.setdefault(height, {})[source] = root

    path = capture / "rust-worlds.json"
    if path.is_file():
        for item in json.loads(path.read_text()):
            note(item["height"], "rust-worlds", item["world_root"])
    results = {}
    for name in ("rust-finality.json", "certified-cuts.json"):
        path = capture / name
        if path.is_file():
            for item in json.loads(path.read_text()):
                note(item["height"], name.removesuffix(".json"), item["world_root"])
                results[item["height"]] = item["result"]
    for wire_path in capture.glob("*.wire"):
        height = int(wire_path.name.split(".")[0])
        try:
            digest, at, root = certified_result(wire_path.read_bytes())
        except (ValueError, IndexError):
            continue
        if at != height:
            raise AssertionError(f"{wire_path} certifies height {at}")
        if height in results and results[height] != digest:
            raise AssertionError(f"{wire_path} result preimage does not hash to Rust's result digest")
        note(height, "certified-result" if height in results else "block-result", root)
    for root_path in capture.glob("*.root"):
        note(int(root_path.name.split(".")[0]), "root-file", root_path.read_bytes().hex())
    return roots


def build(kamotsu):
    subprocess.run([kamotsu, "--package", HERE, "build"], check=True, stdout=subprocess.DEVNULL)
    return HERE / "target/debug/world_exec"


def compare_roots(driver, evidence, report):
    matched = mismatched = unmatched = 0
    for capture in sorted(p for p in evidence.glob("makoto-*") if p.is_dir()):
        worlds = sorted(capture.glob("*.world.nrt"), key=lambda p: int(p.name.split(".")[0]))
        if not worlds:
            continue
        expected = rust_roots(capture)
        lines = subprocess.check_output([driver, "roots", *worlds], text=True).splitlines()
        for world, line in zip(worlds, lines, strict=True):
            height = int(world.name.split(".")[0])
            words = line.split()
            sources = expected.get(height, {})
            if words[0] != "root":
                mismatched += 1
                report.append(f"MISMATCH {capture.name} H{height}: Makoto refused the snapshot")
                continue
            if not sources:
                unmatched += 1
                report.append(f"NO-RUST-ROOT {capture.name} H{height}: {words[2]}")
                continue
            wrong = {k: v for k, v in sources.items() if v != words[2]}
            if wrong:
                mismatched += 1
                report.append(f"MISMATCH {capture.name} H{height}: Makoto {words[2]} Rust {wrong}")
            else:
                matched += 1
                report.append(f"match {capture.name} H{height} entries={words[1]} root={words[2]} "
                              f"sources={','.join(sorted(sources))}")
    return matched, mismatched, unmatched


def definition_id(original):
    """The canonical UUID inside an AssetDefinition's element-framed ID field."""
    start, end = field(original, 0)
    body = original[start:end]
    if len(body) != 32 or any(body[i] != 1 for i in range(0, 32, 2)):
        raise ValueError("unexpected definition ID field")
    return body[1::2]


def u32(n):
    return n.to_bytes(4, "little")


def blob(data):
    return u32(len(data)) + data


def plan(capture, alter_direct=False, drop_roles=False):
    """Build the driver input from the opening originals and the executed blocks."""
    opening = json.loads((capture / "opening.json").read_text())
    height = opening["parent_height"]
    network = bytes.fromhex((capture / "genesis.expected_hash").read_text().split(":")[1].split("#")[0])
    keys = [bytes.fromhex(a["key"]) for a in opening["accounts"]]
    selected = bytes.fromhex(opening["definition"])
    originals = [(selected, (capture / "definition.bare").read_bytes())]
    fee_original = (capture / "fee-definition.bare").read_bytes()
    fee_id = definition_id(fee_original)
    if fee_id != selected:
        originals.append((fee_id, fee_original))
    holdings = [(selected, k, a["balance"]) for k, a in zip(keys, opening["accounts"], strict=True)]
    fees = json.loads((capture / "fee-holdings.json").read_text())
    if fee_id != selected:
        holdings += [(fee_id, k, b) for k, b in zip(keys, fees, strict=True)]
    elif fees != [a["balance"] for a in opening["accounts"]]:
        raise ValueError("shared-currency opening holdings disagree")
    wires = sorted((int(p.name.split(".")[0]) for p in capture.glob("*.wire")))
    blocks = [h for h in wires if h > height]
    chain = 65536
    for name in ("checkpoint.json", f"checkpoint-H{height}.json"):
        if (capture / name).is_file():
            chain = json.loads((capture / name).read_text()).get("chain_discriminant", chain)
    out = bytearray(b"LEX1" + network + u32(chain) + height.to_bytes(8, "little"))
    out += bytes([len(keys)]) + b"".join(keys)
    out += bytes([len(originals)]) + b"".join(i + blob(o) for i, o in originals)
    out += bytes([len(holdings)])
    for ident, key, balance in holdings:
        out += ident + key + bytes([balance is not None]) + blob((balance or "").encode())
    out += blob((capture / "parameters.bare").read_bytes())
    out += blob((capture / f"{height}.wire").read_bytes())
    directs = [(k, capture / f"{height}.permissions-{k.hex()}.bare") for k in keys]
    directs = [(k, p.read_bytes()) for k, p in directs if p.is_file()]
    if alter_direct:
        directs = [(k, o[:-1] + bytes([o[-1] ^ 1])) for k, o in directs]
    out += bytes([len(directs)]) + b"".join(k + blob(o) for k, o in directs)
    roles = capture / f"{height}.roles.bare"
    out += bytes([1]) + blob(roles.read_bytes()) if roles.is_file() and not drop_roles else bytes([0])
    out += blob((capture / f"{height}.world.nrt").read_bytes())
    out += bytes([len(blocks)]) + b"".join(blob((capture / f"{h}.wire").read_bytes()) for h in blocks)
    return bytes(out), height, blocks, selected, fee_id, keys


def compare_execution(driver, capture, report, scratch):
    data, opening_height, blocks, selected, fee_id, keys = plan(capture)
    path = scratch / f"{capture.name}.plan"
    path.write_bytes(data)
    run = subprocess.run([driver, "execute", path], capture_output=True, text=True)
    path.unlink()
    lines = run.stdout.splitlines()
    expected = rust_roots(capture)
    results = {}
    for name in ("rust-finality.json", "certified-cuts.json"):
        if (capture / name).is_file():
            results.update({i["height"]: i["result"] for i in json.loads((capture / name).read_text())})
    effects = {}
    if (capture / "rust-effects.json").is_file():
        effects = {i["height"]: i for i in json.loads((capture / "rust-effects.json").read_text())}
    roots = {}
    outcomes = {}
    holdings = {}
    supplies = {}
    for line in lines:
        words = line.split()
        if words[0] in ("opening", "block"):
            roots[int(words[1])] = words[-1]
        elif words[0] == "outcome":
            outcomes.setdefault(int(words[1]), []).append(int(words[3]))
        elif words[0] == "holding":
            holdings[(int(words[1]), words[2], words[3])] = None if words[4] == "absent" else words[4]
        elif words[0] == "supply":
            supplies[(int(words[1]), words[2])] = words[3]
    counts = {"roots": 0, "root_mismatch": 0, "decisions": 0, "decision_mismatch": 0,
              "effects": 0, "effect_mismatch": 0}
    if run.returncode != 0:
        report.append(f"REFUSED {capture.name}: {run.stdout.strip()} {run.stderr.strip()[:300]}")
        counts["refused"] = 1
    for height in [opening_height, *blocks]:
        if height not in roots:
            continue
        sources = expected.get(height, {})
        wrong = {k: v for k, v in sources.items() if v != roots[height]}
        if not sources or wrong:
            counts["root_mismatch"] += 1
            report.append(f"MISMATCH {capture.name} H{height}: Makoto {roots[height]} Rust {sources}")
        else:
            counts["roots"] += 1
            kind = "opening" if height == opening_height else "executed"
            report.append(f"match {capture.name} H{height} {kind} root={roots[height]} "
                          f"sources={','.join(sorted(sources))}")
        if height == opening_height:
            continue
        ours = outcomes.get(height, [])
        if height in results:
            certified = subprocess.check_output(
                [driver, "decisions", capture / f"{height}.wire", str(height), results[height]], text=True)
            theirs = [int(l.split()[3]) for l in certified.splitlines() if l.startswith("decision ")]
            if [int(o == 1) for o in ours] == theirs:
                counts["decisions"] += len(theirs)
            else:
                counts["decision_mismatch"] += 1
                report.append(f"MISMATCH {capture.name} H{height}: outcomes {ours} certified {theirs}")
        effect = effects.get(height)
        if effect:
            observed = []
            want = []
            for key, account in zip(keys, effect["accounts"], strict=True):
                observed.append(holdings.get((height, selected.hex(), key.hex())))
                want.append(account["balance"])
            if "fee_holdings" in effect and fee_id != selected:
                observed += [holdings.get((height, fee_id.hex(), k.hex())) for k in keys]
                want += effect["fee_holdings"]
            if "fee_supply" in effect:
                observed.append(supplies.get((height, fee_id.hex())))
                want.append(effect["fee_supply"])
            if "asset_supply" in effect:
                observed.append(supplies.get((height, selected.hex())))
                want.append(effect["asset_supply"])
            outcome_ok = effect["outcome"] == ("applied" if ours == [1] else "rejected") or len(ours) != 1
            if observed == want and outcome_ok:
                counts["effects"] += 1
            else:
                counts["effect_mismatch"] += 1
                report.append(f"MISMATCH {capture.name} H{height}: effects {observed} {ours} Rust {want} "
                              f"{effect['outcome']}")
    return counts


def negative(driver, evidence, report, scratch):
    """Altered or missing authority originals must stop execution instead of changing the result."""
    capture = evidence / "makoto-delegated-history-supply-20261204"
    cases = (
        ("altered direct permission set", dict(alter_direct=True), ["refused 7"], 0),
        ("role table omitted", dict(drop_roles=True), ["refused 10"], 1),
    )
    passed = 0
    for name, options, expected, executed in cases:
        data = plan(capture, **options)[0]
        path = scratch / "negative.plan"
        path.write_bytes(data)
        run = subprocess.run([driver, "execute", path], capture_output=True, text=True)
        path.unlink()
        lines = run.stdout.splitlines()
        blocks = [l for l in lines if l.startswith("block ")]
        ok = run.returncode != 0 and lines[-1:] == expected and len(blocks) == executed
        passed += ok
        report.append(f"negative {'ok' if ok else 'FAILED'} {name}: {lines[-1:]} after {len(blocks)} blocks")
    return passed, len(cases)


EXECUTED = ("makoto-native-fee-accounting-20261203", "makoto-native-asset-supply-20261204",
            "makoto-governed-fee-supply-qualified-20261204", "makoto-governed-fee-supply-20261204",
            "makoto-shared-fee-qualified-20261204", "makoto-shared-fee-asset-20261204",
            "makoto-delegated-history-supply-20261204")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True,
                        help="directory holding the makoto-* captures (the Rust checkout's dist/)")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--execute", nargs="*", default=None,
                        help="captures to execute from their opening cut (default: the supported set)")
    parser.add_argument("--scratch", type=Path, default=HERE / "target/plans")
    args = parser.parse_args()
    if args.execute is not None and not args.execute:
        args.execute = list(EXECUTED)
    driver = build(args.kamotsu.resolve())
    report = []
    matched, mismatched, unmatched = compare_roots(driver, args.evidence.resolve(), report)
    summary = (f"World commitment: {matched} snapshots match every Rust root, {mismatched} differ, "
               f"{unmatched} have no Rust root to compare.")
    report.append(summary)
    if args.execute:
        totals = {}
        scratch = args.scratch.resolve()
        scratch.mkdir(parents=True, exist_ok=True)
        for name in args.execute:
            counts = compare_execution(driver, args.evidence.resolve() / name, report, scratch)
            report.append(f"{name}: {counts}")
            for k, v in counts.items():
                totals[k] = totals.get(k, 0) + v
        report.append(f"Block execution totals: {totals}")
        mismatched += sum(v for k, v in totals.items() if k.endswith("mismatch") or k == "refused")
        passed, cases = negative(driver, args.evidence.resolve(), report, scratch)
        report.append(f"Negative execution cases: {passed} of {cases} refused as required")
        mismatched += cases - passed
    text = "\n".join(report) + "\n"
    if args.report:
        args.report.write_text(text)
    print(text, end="")
    return 1 if mismatched else 0


if __name__ == "__main__":
    sys.exit(main())
