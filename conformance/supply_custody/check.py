"""Compare Makoto ordinary supply custody against an original and changed Rust Worlds."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from fee_supply.check import artifacts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps", type=Path, required=True)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--checkpoint-exporter", type=Path, default=Path("target/debug/examples/makoto_peer_checkpoint"))
    for name in ("world", "parameters", "contract_keys"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    deps = args.deps.resolve()
    model, codec = artifacts(deps)
    baseline = subprocess.check_output([args.checkpoint_exporter.resolve(), "--baseline-runtime-selection"], text=True).strip()
    with tempfile.TemporaryDirectory(prefix="makoto-custody-") as temp:
        root = Path(temp).resolve()
        subprocess.run(["rustc", "--edition=2024", HERE / "reference.rs",
                        "--extern", f"iroha_data_model={model}", "--extern", f"norito={codec}",
                        "-L", f"dependency={deps}", "-o", root / "reference"], check=True)
        (root / "src").mkdir()
        (root / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        core = json.dumps(os.path.relpath(HERE.parent.parent, root))
        (root / "Kamotsu.toml").write_text(
            '[package]\nname="supply_custody_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={core}}}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", root, "build"], check=True)
        data = subprocess.check_output([root / "reference", args.world, args.parameters, args.contract_keys, baseline])
        result = subprocess.check_output([root / "target/debug/supply_custody_check"], input=data)
        print(f"{result.strip().decode()} authenticated custody and incomplete-key cases matched Rust.")


if __name__ == "__main__":
    main()
