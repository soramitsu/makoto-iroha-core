"""Check complete original R at two NPoS pulses and first-successor heights.

The application-side roots, original lane and SMT siblings come from the stock execution.
Makoto verifies the lane proof, rebuilds the result wire and checks the exact signed control.
The separate epoch_pulse_world differential independently derives the pulse post-World.
"""

import argparse
import hashlib
from pathlib import Path
import runpy
import struct
import subprocess

HERE = Path(__file__).resolve().parent
codec = runpy.run_path(str(HERE.parent / "fastpq_source/check.py"))
fields, compact = codec["fields"], codec["compact"]


def word(value):
    return struct.pack("<Q", value)


def sized(data):
    return word(len(data)) + data


def frame(header, data):
    crc = (1 << 64) - 1
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xc96c5795d7870f42 if crc & 1 else 0)
    return header[:23] + word(len(data)) + word(crc ^ ((1 << 64) - 1)) + header[39:40] + data


def check(native, capture, height):
    path = capture / f"height-{height}"
    previous = capture / f"height-{height-1}"

    def read(directory, name):
        return (directory / name).read_bytes()

    preimage = read(path, "result-preimage.bin")
    source = read(path, f"{height}.wire")
    sig, payload, results, cert = fields(source[41:])
    assert cert[0] == 1 and results[0] == 1
    body = b"".join(compact(len(v)) + v for v in (sig, payload, results, b"\0"))
    executed = b"\1" + frame(source[1:41], body)
    _, output, _, _, lanes = fields(preimage[261:])
    pre, post, writes, root, closing, events, _, _, inputs, outputs = fields(output)
    assert root == read(path, "before.root") and closing == read(path, "after.root")
    def tree(item):
        assert item[0] == 1
        wrapped, = fields(item[1:])
        return fields(wrapped)
    er, ec = tree(events)
    ii, ic = tree(inputs)
    oo, oc = tree(outputs)
    assert ic == oc
    lane, groups = fields(lanes)
    header = bytearray(preimage[221:261])
    header[6:22] = hashlib.sha256(b"norito:v1:type-name\0iroha_data_model::sumeragi_finality::SumeragiLaneStateCommitment").digest()[:16]
    lane = frame(header, lane)
    sisters = b"".join(digest for group in fields(groups) for digest in fields(group))
    assert len(sisters) == 8192
    network = read(path, "network.bin")
    governed = b""
    pulse = height in (9, 19)
    if pulse:
        opening = capture / f"height-{height}-opening"
        cursor = opening / "beacon-latest.bare"
        governed = (read(path,"instance.bin") + read(path,"epoch.bin") + read(path,"context-id.bin")
                    + read(previous,"core-hash.bin") + read(previous,"result.bin") + read(previous,"iroha-hash.bin")
                    + read(opening,"active-session.bin") + sized(read(opening,"world.nrt"))
                    + sized(read(opening,"consensus-schedule.bare")) + sized(read(opening,"beacon-session.bare"))
                    + sized(cursor.read_bytes() if cursor.exists() else b"") + sized(read(path,"pulse.nrt")))

    boundary = height in (10, 20)
    if boundary:
        anchor = capture / f"height-{height - 2}"
        governed = (read(path, "instance.bin") + read(path, "epoch.bin") + read(path, "context-id.bin")
                    + read(anchor, "core-hash.bin") + read(anchor, "result.bin") + read(anchor, "iroha-hash.bin")
                    + read(previous, "iroha-hash.bin") + read(previous, "active-session.bin")
                    + sized(read(previous, "world.nrt")) + sized(read(previous, "consensus-schedule.bare"))
                    + sized(read(previous, "beacon-session.bare")) + sized(read(previous, "xor-definition.bare"))
                    + sized(read(previous, "election-keys.bare")) + sized(read(previous, "election-pulses.bare"))
                    + sized(read(previous, "parameters.bare")))
    mode = 2 if boundary else int(pulse)

    def run(ok=False, before=root, state=read(path,"world.nrt"), visible=mode, claimed=read(path,"result.bin"), lane_path=sisters):
        buf = (word(height) + network + before + closing + bytes([int(visible)])
               + (governed if visible else b"") + sized(read(path,"block.nrt")) + sized(executed)
               + sized(state) + sized(read(path,"consensus-schedule.bare")) + pre + post + writes
               + sized(lane) + lane_path + er + ec + ii + oo + ic + sized(preimage) + claimed)
        result = subprocess.run([native], input=buf).returncode
        assert result == 0 if ok else result in (1,2), (height, result, ok)

    run(True)
    run(state=read(previous,"world.nrt"))
    run(before=closing)
    run(lane_path=sisters[32:]+sisters[:32])
    run(claimed=read(previous,"result.bin"))
    if mode:
        run(visible=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", required=True, type=Path)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    subprocess.run([args.kamotsu.resolve(), "--package", HERE, "build"], check=True)
    for height in (9,10,11,19,20,21):
        check(HERE / "target/debug/verify_epoch_result", args.capture, height)
    print("Six complete Rust result preimages and digests matched, covering both mandatory controls, both locally frozen empty-pool boundaries and both new-epoch successors. Twenty-eight substituted inputs refused.")


if __name__ == "__main__":
    main()
