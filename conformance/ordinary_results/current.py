#!/usr/bin/env python3
"""Compare the current C10 settlement encoder with the seven signed Rust World captures."""

import argparse
import gzip
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "current-a1fce15b31.bin.gz"


def record(root, height, verdict, gas):
    directory = root if height == 2 else root / f"fresh-height-{height}"
    manifest = json.loads((directory / "manifest.json").read_bytes())
    execution = json.loads((directory / "execution.json").read_bytes())
    leaves = json.loads((directory / "event-leaves.json").read_bytes())
    if (manifest["height"] != height or manifest["decisions"] != [verdict]
            or int((directory / "gas-0.txt").read_text()) != gas):
        raise ValueError(f"unexpected measured case at {directory}")
    source, = execution["input_hashes"]
    target, = execution["output_hashes"]
    hashes = [manifest["network_id"], source, target, execution["input_root"], execution["output_root"]]
    events = [leaf["hash"] for leaf in leaves[:4]] if height == 2 and verdict == 1 else ["00" * 32] * 4
    if len(events) != 4 or any(len(h) != 64 for h in hashes + events):
        raise ValueError("missing input, output or deployment event commitments")
    data = struct.pack("<BQQ", verdict, height, gas) + bytes.fromhex("".join(hashes + events))
    # The only paid trap here is the Unit call at pc 36, on the H2 image.
    image = (root / "2.artifact.bare").read_bytes()[-32:] if verdict == 180 else bytes(32)
    data += image + struct.pack("<Q", 36 if verdict == 180 else 0)
    for name in ("block.nrt", "parameters.bare", "input-0.bare", "receipt-0.bare", "output-0.bare"):
        raw = (directory / name).read_bytes()
        data += struct.pack("<I", len(raw)) + raw
    return data


def captures(unit, boolean, denied):
    raw = b"".join(record(*args) for args in (
        (unit, 2, 1, 719), (unit, 3, 1, 36), (unit, 4, 180, 28),
        (boolean, 2, 1, 719), (boolean, 3, 1, 253), (boolean, 4, 1, 253),
        (denied, 2, 181, 719),
    )) + b"\0"
    return raw


def run(kamotsu, data):
    with tempfile.TemporaryDirectory(prefix="current-results-") as tmp:
        package = Path(tmp).resolve()
        (package / "src").mkdir()
        (package / "src/main.mkt").write_bytes((HERE / "current.mkt").read_bytes())
        core = json.dumps(os.path.relpath(HERE.parents[1], package))
        (package / "Kamotsu.toml").write_text(
            '[package]\nname="current_results_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={core}}}\n')
        subprocess.run([kamotsu.resolve(), "--package", package, "build"], check=True)
        subprocess.run([package / "target/debug/current_results_check"], input=data, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--rust", nargs=3, type=Path, metavar=("UNIT", "BOOL", "DENIED"),
                        help="compare to a freshly exported set of signed Rust World directories")
    parser.add_argument("--regenerate", action="store_true", help="replace the fixture after a successful live comparison")
    args = parser.parse_args()
    if args.regenerate and not args.rust:
        parser.error("--regenerate requires --rust UNIT BOOL DENIED")
    data = captures(*args.rust) if args.rust else gzip.decompress(FIXTURE.read_bytes())
    run(args.kamotsu, data)
    if args.regenerate:
        compressed = io.BytesIO()
        with gzip.GzipFile(filename="", fileobj=compressed, mode="wb", mtime=0) as stream:
            stream.write(data)
        FIXTURE.write_bytes(compressed.getvalue())
    elif args.rust and gzip.decompress(FIXTURE.read_bytes()) != data:
        raise SystemExit("Rust exports differ from the recorded fixture")
    print("7 current measured results and 56 refusal controls matched")


if __name__ == "__main__":
    main()
