"""Derive both NPoS pulse Worlds using their genuine Rust opening states and signed controls."""

import argparse
import json
from pathlib import Path
import struct
import subprocess

HERE = Path(__file__).resolve().parent


def packed(data):
    return struct.pack("<Q", len(data)) + data


def check(native, stock, height):
    prior = stock / f"height-{height - 1}"
    opening = stock / f"height-{height}-opening"
    current = stock / f"height-{height}"

    def original(directory, name):
        return (directory / name).read_bytes()

    pulse = original(current, "pulse.nrt")
    cursor_file = opening / "beacon-latest.bare"
    previous = cursor_file.read_bytes() if cursor_file.exists() else b""
    before = original(current, "before.root")
    expected = original(current, "after.root")
    summary = json.loads((stock / "epoch-execution.json").read_text())
    continuous = summary["h8_certified_root"] == summary["h9_execution_parent"]
    assert (original(prior, "after.root") == before) == (height == 19 or continuous)
    network = original(current, "network.bin")
    instance = original(current, "instance.bin")
    context = original(current, "context-id.bin")
    epoch = original(current, "epoch.bare")
    core = original(prior, "core-hash.bin")
    result = original(prior, "result.bin")
    iroha = original(prior, "iroha-hash.bin")
    active = original(opening, "active-session.bin")
    session = original(opening, "beacon-session.bare")
    schedule = original(opening, "consensus-schedule.bare")
    parameters = original(opening, "parameters.bare")
    world = original(opening, "world.nrt")

    def run(valid=False, root=before, retained=session, pointer=active, cursor=previous,
            proof=pulse, state=world, prior_r=result, slots=schedule):
        data = (root + expected + network + instance + context + struct.pack("<Q", height)
                + packed(epoch) + core + prior_r + iroha + pointer + packed(retained)
                + packed(cursor) + packed(proof) + packed(slots) + packed(parameters) + packed(state))
        status = subprocess.run([native], input=data).returncode
        assert status == int(not valid), (height, valid, status)

    run(valid=True)
    run(root=expected)
    run(state=original(current, "world.nrt"))
    run(pointer=network)
    run(retained=session[:-1])
    run(cursor=original(current, "beacon-latest.bare"))
    run(proof=original(stock / f"height-{19 if height == 9 else 9}", "pulse.nrt"))
    run(prior_r=core)
    run(slots=original(current, "consensus-schedule.bare"))
    if height == 9:
        old = stock / "height-7" if continuous else prior
        run(root=original(old, "after.root"), state=original(old, "world.nrt"))
    else:
        run(cursor=b"")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("stock", type=Path, help="makoto_epoch_execution output with --elected or --on-chain")
    args = parser.parse_args()
    subprocess.run([args.kamotsu.resolve(), "--package", HERE, "build"], check=True)
    for height in (9, 19):
        check(HERE / "target/debug/verify_pulse_world", args.stock, height)
    print("Both complete pulse Worlds matched Rust, including first insertion at H9 and cursor advancement at H19. Eighteen incorrect predecessors and controls were refused.")


if __name__ == "__main__":
    main()
