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

# world_state_value_hash_v1(release_catalog().baseline) for Rust a1fce15b31.
CURRENT_SELECTION = "35b99cb742bb0d1b0fba5eed9884a8e9daa9f6df2d967f5645b1bcd5d077a721"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps", type=Path, required=True)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--current", action="store_true", help="select the Rust a1fce15b31 World profile")
    parser.add_argument("--checkpoint-exporter", type=Path)
    for name in ("world", "parameters", "contract_keys"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    deps = args.deps.resolve()
    model, codec = artifacts(deps)
    baseline = CURRENT_SELECTION
    if not args.current or args.checkpoint_exporter:
        exporter = args.checkpoint_exporter or Path("target/debug/examples/makoto_peer_checkpoint")
        baseline = subprocess.check_output([exporter.resolve(), "--baseline-runtime-selection"], text=True).strip()
        if args.current and baseline != CURRENT_SELECTION:
            raise ValueError("exporter differs from the pinned current runtime selection")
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
        profile = b"\x02" if args.current else b"\x01"
        result = subprocess.check_output([root / "target/debug/supply_custody_check"], input=profile + data)
        print(f"{result.strip().decode()} authenticated custody and incomplete-key cases matched Rust.")


if __name__ == "__main__":
    main()
