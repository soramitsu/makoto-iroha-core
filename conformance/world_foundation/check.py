"""Compare Makoto unordered World construction against stock canonical snapshots and roots."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "fee_supply"))
from check import artifacts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--deps", type=Path, required=True)
    parser.add_argument("snapshots", nargs="*", type=Path)
    args = parser.parse_args()
    deps = args.deps.resolve()
    model, norito = artifacts(deps)
    with tempfile.TemporaryDirectory(prefix="world-foundation-") as tmp:
        package = Path(tmp).resolve()
        reference = package / "reference"
        subprocess.run(["rustc", "--edition=2024", HERE / "reference.rs", "--extern",
                        f"iroha_data_model={model}", "--extern", f"norito={norito}",
                        "-L", f"dependency={deps}", "-o", reference], check=True)
        (package / "src").mkdir()
        (package / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        core = json.dumps(os.path.relpath(HERE.parents[1], package))
        (package / "Kamotsu.toml").write_text(
            '[package]\nname="world_foundation"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={core}}}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", package, "build"], check=True)
        vectors = subprocess.check_output([reference, *args.snapshots])
        subprocess.run([package / "target/debug/world_foundation"], input=vectors, check=True)


if __name__ == "__main__":
    main()
