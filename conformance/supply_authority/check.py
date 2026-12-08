"""Compare exact Makoto role and account grants with independently rooted Rust Worlds."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("world", type=Path)
    parser.add_argument("--deps", required=True, type=Path)
    parser.add_argument("--kamotsu", required=True, type=Path)
    args = parser.parse_args()
    libraries = HERE.parents[2]
    source = libraries / "iroha_executor_data_model/conformance/compare.py"
    spec = importlib.util.spec_from_file_location("permission_reference", source)
    reference = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reference)
    with tempfile.TemporaryDirectory(prefix="makoto-grant-world-") as temp:
        root = Path(temp).resolve()
        reference.build_reference(args.deps.resolve(), root / "reference", HERE / "reference.rs")
        data = subprocess.check_output([root / "reference", args.world])
        (root / "src").mkdir()
        (root / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        manifest = '[package]\nname="grants"\nversion="0.1.0"\nedition="2027"\n[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
        for lib in ("iroha_core", "iroha_executor_data_model", "iroha_data_model", "norito"):
            manifest += f'{lib}={{path={json.dumps(os.path.relpath(libraries / lib, root))}}}\n'
        (root / "Kamotsu.toml").write_text(manifest)
        subprocess.run([args.kamotsu.resolve(),"--package",root,"build"],check=True)
        verdict = subprocess.run([root / "target/debug/grants"], input=data, capture_output=True)
        if verdict.returncode:
            raise ValueError(f"Rust mismatch in case {verdict.stdout.decode().strip()}")
        print(f"{verdict.stdout.decode().strip()} complete direct, assigned-role and revocation World cases agreed.")

if __name__ == "__main__":
    main()
