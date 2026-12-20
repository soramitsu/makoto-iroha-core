#!/usr/bin/env python3
"""Compare current C10 FASTPQ fee sources and D7 witnesses to signed Rust World exports."""

import argparse
import json
import lzma
from pathlib import Path

from check import blob, compact, custom_parameters, fields, lane_incarnation, marked, run, word

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "current-a1fce15b31.bin.xz"


def record(root, height, verdict, charge):
    folder = root if height == 2 else root / f"fresh-height-{height}"

    def load(name):
        return (folder / name).read_bytes()

    meta = json.loads(load("manifest.json"))
    if meta["height"] != height or meta["decisions"] != [verdict] or meta["fees"] != [str(charge)]:
        raise ValueError(f"unexpected measured outcome at {folder}")
    opening = json.loads(load("opening.json"))
    payer, recipient = opening["accounts"]
    balance = int(payer["balance"])
    total = balance + int(recipient["balance"])
    incarnation, = fields(load("asset-incarnation.bare"))
    params = custom_parameters(load("parameters.bare"))
    amx = params[b"consensus_handshake_meta"]["sumeragi_context"]["nexus_amx_context_hash"]
    lane = lane_incarnation((root / "genesis-amx.bare").read_bytes(), amx)
    entry = load("input-0.bare")
    signed, = fields(entry[4:])
    _, payload, _, witness = fields(signed)
    if not witness:
        raise ValueError("expected an Ed25519 authority witness")
    source = marked(entry[:4] + compact(len(payload)) + payload)
    if json.loads(load("execution.json"))["input_hashes"] != [source.hex()]:
        raise ValueError("Rust source hash does not match the original External entry")
    d7, = [bytes.fromhex(x["value"]) for x in json.loads(load("witness.json"))["writes"]
           if x["key"].startswith("d7")]
    header = (
        bytes.fromhex(meta["network_id"]) + bytes.fromhex(meta["opening_root"])
        + word(height) + word(meta["block_time_ms"]) + bytes.fromhex(opening["definition"])
        + incarnation + bytes.fromhex(payer["key"]) + lane + source
    )
    quantities = (charge, balance, balance - charge, total, total - charge)
    wires = ("opening.nrt", "block.nrt", "fastpq-entry-0.nrt", "fastpq-effects-0.nrt", "fastpq-statement-0.nrt")
    return header + b"".join(map(word, quantities)) + b"".join(blob(load(n)) for n in wires) + blob(d7)


def captures(unit, boolean, denied):
    cases = (
        (unit, 2, 1, 724), (unit, 3, 1, 38), (unit, 4, 180, 30),
        (boolean, 2, 1, 724), (boolean, 3, 1, 255), (boolean, 4, 1, 255),
        (denied, 2, 181, 724),
    )
    return b"".join(record(*case) for case in cases) + b"\0"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--rust", nargs=3, type=Path, metavar=("UNIT", "BOOL", "DENIED"),
                        help="compare with three signed Rust World export directories")
    parser.add_argument("--regenerate", action="store_true", help="record a successful fresh comparison")
    args = parser.parse_args()
    if args.regenerate and not args.rust:
        parser.error("--regenerate requires --rust UNIT BOOL DENIED")
    data = captures(*args.rust) if args.rust else lzma.decompress(FIXTURE.read_bytes())
    run(args.kamotsu, HERE.parents[1], HERE / "current.mkt", data)
    if args.regenerate:
        FIXTURE.write_bytes(lzma.compress(data))
    elif args.rust and data != lzma.decompress(FIXTURE.read_bytes()):
        raise SystemExit("Rust exports differ from the recorded fixture")
    print("7 FASTPQ fee sources and 133 controls matched")


if __name__ == "__main__":
    main()
