"""Compare the governed I105 address context with Rust's native RootFeePolicy validator."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--deps", type=Path, required=True)
    args = parser.parse_args()
    reference = runpy.run_path(str(HERE.parent / "ordinary_events/check.py"))["rust_reference"]
    with tempfile.TemporaryDirectory(prefix="fee-account-context-") as temp:
        package = Path(temp).resolve()
        executable = package / "reference"
        reference(args.deps.resolve(), executable, HERE.parent / "fee_policy_reference.rs")
        subprocess.run([executable, package], check=True)
        (package / "src").mkdir()
        (package / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        core = json.dumps(os.path.relpath(HERE.parents[1], package))
        (package / "Kamotsu.toml").write_text(
            '[package]\nname="account_context_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={core}}}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", package, "build"], check=True)
        cases = (package / "contexts.tsv").read_text().splitlines()
        for case in cases:
            name, expected = case.split("\t")
            data = (package / name).read_bytes()
            observed = subprocess.check_output([package / "target/debug/account_context_check"], input=data).strip()
            assert observed.decode() == expected, (name, observed, expected)
        print(f"{len(cases)} governed fee-account contexts matched Rust.")


if __name__ == "__main__":
    main()
