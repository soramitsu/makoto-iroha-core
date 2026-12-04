"""Compare public Rust Kura grant originals with the pure Makoto candidate generator."""

import argparse
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", required=True, type=lambda name: Path(name).resolve())
    parser.add_argument("--oracle", type=lambda name: Path(name).resolve(),
                        help="recompute each expected value with the Rust makoto_transfer_state example")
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
            f'iroha_core={{path={json.dumps(os.path.relpath(library, root))}}}\n')
        subprocess.run([args.kamotsu, "--package", root, "build"], check=True)
        binary = root / "target/debug/history"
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
                subprocess.run([binary, key, original, *paths], check=True)
                original.write_bytes(bytes.fromhex(encoded) + b"\x00")
                if subprocess.run([binary, key, original, *paths]).returncode != 4:
                    raise AssertionError("accepted a substituted original")
                count += 2
        damaged = root / "damaged.wire"
        damaged.write_bytes(paths[-1].read_bytes()[:-1])
        if subprocess.run([binary, key, original, paths[0], damaged]).returncode != 3:
            raise AssertionError("accepted a truncated historical block")
        print(f"{count + 1} signed block, grant, registration epoch and original substitution cases passed.")


if __name__ == "__main__":
    main()
