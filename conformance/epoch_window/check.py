"""Compare locally derived pre-boundary and first-successor slots with executed Rust Worlds."""

import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def packed(value):
    return struct.pack("<Q", len(value)) + value


def compile_driver(kamotsu, work):
    src = work / "src"
    src.mkdir()
    shutil.copyfile(HERE / "driver.mkt", src / "main.mkt")
    core = os.path.relpath(HERE.parents[1], work)
    (work / "Kamotsu.toml").write_text(
        '[package]\nname="epoch_window_check"\nversion="0.1.0"\nedition="2027"\n'
        '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n'
        f'[dependencies]\niroha_core={{path="{core}"}}\n'
    )
    subprocess.run([kamotsu, "--package", work, "build"], check=True)
    return work / "target/debug/epoch_window_check"


def check(executable, source, height):
    current = source / f"height-{height}"
    previous = source / f"height-{height - 1}"
    mode = int(height in (11, 21))
    before = (previous / "certified-schedule.bare").read_bytes()
    after = (current / "consensus-schedule.bare").read_bytes()
    parameters = (current / "parameters.bare").read_bytes()
    network = (current / "network.bin").read_bytes()
    instance = (current / "instance.bin").read_bytes()
    identity = (current / "context-id.bin").read_bytes()
    epoch = int.from_bytes((current / "epoch.bin").read_bytes(), "little")

    world = b""
    if mode == 1:
        world = ((current / "before.root").read_bytes() + (current / "after.root").read_bytes()
                 + packed((previous / "world.nrt").read_bytes()))

    def run(allowed=False, h=height, e=epoch, kind=mode, net=network, ctx=identity,
            schedule=before, params=parameters):
        data = (bytes([kind]) + net + struct.pack("<QQ", h, e) + instance + ctx
                + packed(schedule) + packed(params) + packed(after) + world)
        actual = subprocess.run([executable], input=data).returncode
        assert actual == (0 if allowed else 1), (height, h, e, kind, actual)

    run(allowed=True)
    run(h=height - 1)
    run(h=height + 1)
    run(h=2**64 - 1)
    run(e=epoch + 1)
    run(kind=1-mode)
    run(schedule=after)
    run(schedule=before[:-1])
    run(net=bytes(32))
    run(ctx=bytes(32))
    run(params=parameters[:12])


def frozen(executable, source, height):
    current = source / f"height-{height}"
    parent = source / f"height-{height - 1}"
    successor = source / f"height-{height + 1}"

    def read(directory, name):
        return (directory / name).read_bytes()

    network = read(current, "network.bin")
    instance = read(current, "instance.bin")
    epoch = read(current, "epoch.bare")
    context = read(current, "context-id.bin")
    anchor = read(parent, "iroha-hash.bin")
    original = read(current, "commit-qc.nrt")
    preimage = read(current, "result-preimage.bin")
    block = read(current, "core-hash.bin")
    result = read(current, "result.bin")
    status = read(successor, "topology.bin")
    roles = b"".join(struct.pack("<Q", item) for (item,) in struct.iter_unpack("<I", status))
    next_context = read(successor, "context-id.bin") + read(successor, "epoch.bin")

    def run(accept=False, h=height, identity=context, roster=epoch, prior=anchor,
            cert=original, bh=block, r=result, original_r=preimage):
        data = (bytes([2]) + struct.pack("<Q", h) + network + instance + identity + prior
                + bh + r + packed(roster) + packed(cert) + packed(original_r) + next_context + roles)
        actual = subprocess.run([executable], input=data).returncode
        assert actual == (0 if accept else 1), ("frozen", height, h, actual)

    run(accept=True)
    run(h=height - 1)
    run(identity=read(successor, "context-id.bin"))
    run(roster=read(successor, "epoch.bare"))
    run(prior=read(current, "iroha-hash.bin"))
    run(cert=read(parent, "commit-qc.nrt"))
    run(bh=read(successor, "core-hash.bin"))
    run(r=read(successor, "result.bin"))
    run(original_r=read(successor, "result-preimage.bin"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("stock", type=Path, help="makoto_epoch_execution output")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="epoch-window-") as temporary:
        executable = compile_driver(args.kamotsu.resolve(), Path(temporary).resolve())
        for height in (9, 11, 19, 21):
            check(executable, args.stock, height)
        for height in (10, 20):
            frozen(executable, args.stock, height)
    print("Four Rust schedules, two complete successor Worlds and two incumbent-certified electorates matched; 56 out-of-scope cases refused.")


if __name__ == "__main__":
    main()
