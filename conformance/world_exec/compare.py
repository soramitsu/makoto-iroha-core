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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True,
                        help="directory holding the makoto-* captures (the Rust checkout's dist/)")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    driver = build(args.kamotsu.resolve())
    report = []
    matched, mismatched, unmatched = compare_roots(driver, args.evidence.resolve(), report)
    summary = (f"World commitment: {matched} snapshots match every Rust root, {mismatched} differ, "
               f"{unmatched} have no Rust root to compare.")
    report.append(summary)
    text = "\n".join(report) + "\n"
    if args.report:
        args.report.write_text(text)
    print(text, end="")
    return 1 if mismatched else 0


if __name__ == "__main__":
    sys.exit(main())
