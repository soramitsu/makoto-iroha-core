"""Verify four ordinary witness records against certified Rust H2/H3 originals."""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def blob(data):
    return struct.pack("<I", len(data)) + data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, required=True)
    args = parser.parse_args()
    corpus = bytearray()
    for case in (args.fixtures, args.fixtures / "height-3"):
        meta = json.loads((case / "manifest.json").read_bytes())
        header = bytes.fromhex(meta["network_id"])
        height_time = struct.pack("<II", meta["height"], meta["block_time_ms"])
        params = (case / "parameters.bare").read_bytes()
        world = (case / "closing.nrt").read_bytes()
        root = bytes.fromhex(meta["closing_root"])
        witness = json.loads((case / "witness.json").read_bytes())["writes"]
        rows = {bytes.fromhex(r["key"])[0]: r for r in witness}
        corpus.extend(b"\x01" + header + root + height_time + blob(world) + blob(params))
        for tag in (ord("i"), 0xd4, 0xd5, 0xda):
            corpus.extend(blob(bytes.fromhex(rows[tag]["key"])) + blob(bytes.fromhex(rows[tag]["value"])))
        for r, w, p in ((bytes([root[0] ^ 1]) + root[1:], world, params),
                        (root, world[:-1], params), (root, world, params[:-1])):
            corpus.extend(b"\x02" + header + r + height_time + blob(w) + blob(p))
        if meta["height"] == 2:
            for exclusion in ("casting", "fee-head", "lane-state"):
                excluded = case / "witness-exclusions"
                candidate_root = bytes.fromhex((excluded / (exclusion + ".root")).read_text())
                candidate = (excluded / (exclusion + ".nrt")).read_bytes()
                corpus.extend(b"\x02" + header + candidate_root + height_time + blob(candidate) + blob(params))
    corpus.append(0)
    with tempfile.TemporaryDirectory(prefix="witness-records-") as tmp:
        pkg = Path(tmp).resolve()
        (pkg / "src").mkdir()
        (pkg / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        dep = json.dumps(os.path.relpath(HERE.parents[1], pkg))
        (pkg / "Kamotsu.toml").write_text(
            '[package]\nname="records"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={dep}}}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", pkg, "build"], check=True)
        subprocess.run([pkg / "target/debug/records"], input=corpus, check=True)


if __name__ == "__main__":
    main()
