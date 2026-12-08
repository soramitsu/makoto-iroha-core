"""Compare canonical asset allowances and successive mints with the stock Rust model."""

import argparse
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--iroha-data-model-rlib", type=Path, required=True)
    parser.add_argument("--norito-rlib", type=Path, required=True)
    args = parser.parse_args()
    package = Path(__file__).resolve().parent
    model = args.iroha_data_model_rlib.resolve(strict=True)
    codec = args.norito_rlib.resolve(strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        rust = Path(tmp) / "issuance"
        command = ["rustc", "--edition=2024", package / "reference.rs",
                   "-L", f"dependency={model.parent}", "--extern", f"iroha_data_model={model}",
                   "--extern", f"norito={codec}", "-o", rust]
        for directory in (model.parent.parent / "build").glob("*/out"):
            command.extend(["-L", f"native={directory}"])
        subprocess.run(command, check=True)
        evidence = subprocess.check_output([rust])
    subprocess.run([args.kamotsu, "--package", package, "build"], check=True)
    peer = package / "target/debug/mint_budget_cases"
    count = subprocess.check_output([peer], input=evidence, stderr=None).strip()
    print(f"{int(count)} Rust allowance comparisons passed.")


if __name__ == "__main__":
    main()
