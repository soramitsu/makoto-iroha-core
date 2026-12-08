"""Replay the retained Rust NPoS authorities and bind the explicitly seeded H9 opening."""
import argparse
import json
from pathlib import Path
import struct
import subprocess

HERE = Path(__file__).resolve().parent


def word(n):
    return struct.pack("<Q", n)


def packed(data):
    return word(len(data)) + data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", required=True, type=Path)
    parser.add_argument("capture", type=Path, help="makoto_epoch_execution output with --elected or --on-chain")
    args = parser.parse_args()
    capture = args.capture
    summary = json.loads((capture / "epoch-execution.json").read_text())
    continuous = summary["h8_certified_root"] == summary["h9_execution_parent"]

    def original(height, name):
        return (capture / f"height-{height}" / name).read_bytes()

    def state(height):
        return b"".join(packed(original(height, name)) for name in
                        ("world.nrt", "consensus-schedule.bare", "parameters.bare"))

    buf = bytearray(bytes([int(continuous)]) + original(2, "network.bin") + original(2, "instance.bin") + original(2, "before.root") + state(1))
    for height in range(2, 21):
        for name in ("core-hash.bin", "result.bin", "iroha-hash.bin", "before.root", "after.root"):
            buf.extend(original(height, name))
        for name in ("commit-qc.nrt", "result-preimage.bin"):
            buf.extend(packed(original(height, name)))
        pulse = original(height, "pulse.nrt") if height in (9,19) else b""
        buf.extend(packed(pulse))
        buf.extend(packed(original(19 if height == 9 else 9, "pulse.nrt")))
        buf.extend(state(height))
        buf.extend(original(height+1, "context-id.bin") + original(height+1, "epoch.bin"))
        for (value,) in struct.iter_unpack("<I", original(height+1, "topology.bin")):
            buf.extend(word(value))
    subprocess.run([args.kamotsu.resolve(), "--package", HERE, "build"], check=True)
    subprocess.run([HERE / "target/debug/verify_epoch_history"], input=buf, check=True)
    print("Matched 19 incumbent certificates, elected successors and original controls through H21. Both frozen electorates refused the wrong selection anchor. All 19 cuts refused a substituted World and a different native control. Both the H8 and H9 World links matched the declared fixture mode.")

if __name__ == "__main__":
    main()
