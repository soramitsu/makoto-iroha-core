"""Compare public Rust Kura grant originals with the pure Makoto candidate generator."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", required=True, type=lambda name: Path(name).resolve())
    parser.add_argument("--oracle", type=lambda name: Path(name).resolve(),
                        help="recompute each expected value with the Rust makoto_transfer_state example")
    parser.add_argument("--canonical", type=Path, help="compare an additional retained stock Kura history")
    parser.add_argument("--through", type=int, default=193)
    parser.add_argument("--subject", action="append", default=[], help="Ed25519 public key, twice for --canonical")
    parser.add_argument("--report", type=Path, help="save the retained comparison counts and original bytes")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    library = here.parent.parent
    expected = json.loads((here / "originals.json").read_text())
    with tempfile.TemporaryDirectory(prefix="makoto-grant-history-") as temp:
        root = Path(temp).resolve()
        (root / "src").mkdir()
        shutil.copy2(here / "driver.mkt", root / "src/main.mkt")
        (root / "Kamotsu.toml").write_text(
            '[package]\nname="history"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={json.dumps(os.path.relpath(library, root))}}}\n'
            f'norito={{path={json.dumps(os.path.relpath(library.parent / "norito", root))}}}\n')
        subprocess.run([args.kamotsu, "--package", root, "build"], check=True)
        binary = root / "target/debug/history"
        floor = root / "height"
        seed = root / "seed"
        floor.write_bytes(bytes(8))
        seed.write_bytes(b"")
        paths = []
        count = 0
        for height, values in expected.items():
            block = root / f"{height}.wire"
            block.write_bytes(gzip.decompress((here / f"{height}.wire.gz").read_bytes()))
            paths.append(block)
            if args.oracle:
                keys = [k.removeprefix("permissions-").removesuffix(".bare") for k in values if k.startswith("permissions-")]
                actual = json.loads(subprocess.check_output([args.oracle, "grant-originals", *keys, *paths]))
                if actual != values:
                    raise ValueError("independent Rust originals differ")
            for name, encoded in values.items():
                key = root / "subject"
                key.write_bytes(bytes.fromhex(name[12:-5]) if name.startswith("permissions-") else b"")
                original = root / "original"
                original.write_bytes(bytes.fromhex(encoded))
                subprocess.run([binary, key, original, floor, seed, *paths], check=True)
                original.write_bytes(bytes.fromhex(encoded) + b"\x00")
                if subprocess.run([binary, key, original, floor, seed, *paths]).returncode != 4:
                    raise AssertionError("accepted a substituted original")
                count += 2
                if int(height) > 1:
                    prior = bytes.fromhex(expected[str(int(height) - 1)][name])
                    seed.write_bytes(prior)
                    floor.write_bytes((int(height) - 1).to_bytes(8, "little"))
                    original.write_bytes(bytes.fromhex(encoded))
                    subprocess.run([binary, key, original, floor, seed, block], check=True)
                    if subprocess.run([binary, key, original, floor, seed, paths[0]]).returncode != 3:
                        raise AssertionError("accepted a historical block with the wrong height")
                    seed.write_bytes(prior + b"\0")
                    if subprocess.run([binary, key, original, floor, seed, block]).returncode != 5:
                        raise AssertionError("accepted a malformed checkpoint original")
                    seed.write_bytes(b"")
                    floor.write_bytes(bytes(8))
                    count += 3
        late = json.loads((here / "late.json").read_text())
        sample = root / "known-late.wire"
        sample.write_bytes(gzip.decompress((here / "193.wire.gz").read_bytes()))
        if hashlib.sha256(sample.read_bytes()).hexdigest() != late["wire_sha256"]:
            raise ValueError("retained original block digest differs")
        at = late["height"]
        for name, encoded in late["originals"][str(at)].items():
            key.write_bytes(bytes.fromhex(name[12:-5]) if name.startswith("permissions-") else b"")
            original.write_bytes(bytes.fromhex(encoded))
            floor.write_bytes(late["previous_height"].to_bytes(8, "little"))
            seed.write_bytes(bytes.fromhex(late["originals"][str(at - 1)][name]))
            subprocess.run([binary, key, original, floor, seed, sample], check=True)
            if subprocess.run([binary, key, original, floor, seed, paths[-1]]).returncode != 3:
                raise AssertionError("accepted an H2 substitution for genuine H193")
            floor.write_bytes((at - 2).to_bytes(8, "little"))
            if subprocess.run([binary, key, original, floor, seed, sample]).returncode != 3:
                raise AssertionError("accepted a gap in a late original sequence")
            count += 3
        floor.write_bytes(bytes(8))
        seed.write_bytes(b"")
        foreign = json.loads((here / "foreign-role.json").read_text())
        block = root / "foreign-role.wire"
        block.write_bytes(gzip.decompress((here / "foreign-role-65.wire.gz").read_bytes()))
        signed = root / "foreign-role.transaction"
        signed.write_bytes(gzip.decompress((here / "foreign-role-65.transaction.gz").read_bytes()))
        if hashlib.sha256(block.read_bytes()).hexdigest() != foreign["wire_sha256"] or (
                hashlib.sha256(signed.read_bytes()).hexdigest() != foreign["transaction_sha256"]):
            raise ValueError("foreign-role fixture digest differs")
        if args.oracle:
            refusal = subprocess.check_output([args.oracle, "foreign-role-outcome", block, signed], text=True).strip()
            if refusal != "rejected":
                raise ValueError("expected the original signed foreign-role refusal")
        floor.write_bytes(foreign["previous_height"].to_bytes(8, "little"))
        for name, raw in foreign["originals"].items():
            key.write_bytes(bytes.fromhex(name[12:-5]) if name.startswith("permissions-") else b"")
            original.write_bytes(bytes.fromhex(raw))
            seed.write_bytes(bytes.fromhex(raw))
            subprocess.run([binary, key, original, floor, seed, block], check=True)
            count += 1
        seed.write_bytes(b"")
        floor.write_bytes(bytes(8))
        transitions = json.loads((here / "permission-changes.json").read_text())
        base = transitions["previous_height"]
        changed = []
        for height in range(base + 1, base + 4):
            cut = transitions["cuts"][str(height)]
            block = root / f"transition-{height}.wire"
            block.write_bytes(gzip.decompress((here / f"{height}.wire.gz").read_bytes()))
            if hashlib.sha256(block.read_bytes()).hexdigest() != cut["sha256"]:
                raise ValueError(f"retained H{height} original digest differs")
            changed.append(block)
            for name, raw in cut["originals"].items():
                key.write_bytes(bytes.fromhex(name[12:-5]) if name.startswith("permissions-") else b"")
                original.write_bytes(bytes.fromhex(raw))
                for start in sorted({base, height - 1}):
                    floor.write_bytes(start.to_bytes(8, "little"))
                    seed.write_bytes(bytes.fromhex(transitions["cuts"][str(start)]["originals"][name]))
                    subprocess.run([binary, key, original, floor, seed, *changed[start - base:]], check=True)
                    count += 1
        seed.write_bytes(b"")
        floor.write_bytes(bytes(8))
        if args.canonical:
            if not args.oracle or len(args.subject) != 2 or not 65 <= args.through <= 510:
                parser.error("--canonical requires --oracle, two --subject keys and a height in 65..510")
            paths = []
            with (args.canonical / "blocks.index").open("rb") as index, (args.canonical / "blocks.data").open("rb") as data:
                for height in range(1, args.through + 1):
                    offset, size = struct.unpack("<QQ", index.read(16))
                    if not 41 < size <= 1 << 20:
                        raise ValueError("fixture block exceeds the conformance driver's 1 MiB limit")
                    data.seek(offset)
                    wire = data.read(size)
                    if len(wire) != size:
                        raise ValueError("truncated Kura original")
                    path = root / f"retained-{height}.wire"
                    path.write_bytes(wire)
                    paths.append(path)
            def rust(blocks):
                return json.loads(subprocess.check_output([args.oracle, "grant-originals", *args.subject, *blocks]))
            cut = args.through - 64
            start = rust(paths[:cut])
            final = rust(paths)
            for name, encoded in final.items():
                key.write_bytes(bytes.fromhex(name[12:-5]) if name.startswith("permissions-") else b"")
                original.write_bytes(bytes.fromhex(encoded))
                floor.write_bytes(bytes(8))
                seed.write_bytes(b"")
                subprocess.run([binary, key, original, floor, seed, *paths], check=True)
                floor.write_bytes(cut.to_bytes(8, "little"))
                seed.write_bytes(bytes.fromhex(start[name]))
                subprocess.run([binary, key, original, floor, seed, *paths[cut:]], check=True)
                skipped = subprocess.run([binary, key, original, floor, seed, *paths[cut + 1:]])
                if skipped.returncode != 3:
                    raise AssertionError("omitted late original was accepted")
                count += 3
            if args.report:
                args.report.write_text(json.dumps({"height": args.through, "resumed_from": cut,
                    "subjects": args.subject, "originals": final, "source": "independent stock Rust Kura types",
                    "sequences": ["genesis through final", "previous original through final", "omission refused"]},
                    indent=2) + "\n")
            floor.write_bytes(bytes(8))
            seed.write_bytes(b"")
        damaged = root / "damaged.wire"
        damaged.write_bytes(paths[-1].read_bytes()[:-1])
        if subprocess.run([binary, key, original, floor, seed, paths[0], damaged]).returncode != 3:
            raise AssertionError("accepted a truncated historical block")
        print(f"{count + 1} signed block, grant, registration epoch and original substitution cases passed.")


if __name__ == "__main__":
    main()
