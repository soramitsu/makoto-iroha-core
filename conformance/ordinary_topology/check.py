"""Compare a canonical genesis World's height-two voting round with stock Rust."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
artifacts = runpy.run_path(HERE.parent / "fee_supply" / "check.py")["artifacts"]


def rust_reference(deps, output):
    model, codec = artifacts(deps)
    fingerprints = deps.parent / ".fingerprint"
    dependencies = json.loads((fingerprints / model.stem.removeprefix("lib") /
                               "lib-iroha_data_model.json").read_text())["deps"]
    cmd = ["rustc", "--edition=2024", HERE / "reference.rs", "--extern", f"norito={codec}",
           "--extern", f"iroha_data_model={model}", "-L", f"dependency={deps}"]
    for name in ("iroha_crypto", "iroha_sumeragi"):
        digest = next(d.to_bytes(8, "little").hex() for _, key, _, d in dependencies if key == name)
        folder = next(p.parent for p in fingerprints.glob(f"{name}-*/lib-{name}") if p.read_text().strip() == digest)
        cmd.extend(["--extern", f"{name}={deps / ('lib' + folder.name + '.rlib')}"])
    subprocess.run(cmd + ["-o", output], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fresh-header", type=Path)
    parser.add_argument("--deps", required=True, type=Path)
    parser.add_argument("--kamotsu", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="initial-topology-") as temporary:
        tmp = Path(temporary).resolve()
        reference = tmp / "reference"
        rust_reference(args.deps.resolve(), reference)
        cases = subprocess.check_output([reference, args.directory.resolve()])
        if args.fresh_header:
            assert cases[-1:] == b"\0"
            cases = cases[:-1] + subprocess.check_output([reference, args.directory.resolve(), args.fresh_header.resolve()])
        (tmp / "src").mkdir()
        (tmp / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        deps = json.dumps(os.path.relpath(HERE.parents[1], tmp))
        (tmp / "Kamotsu.toml").write_text('[package]\nname="initial_topology_check"\nversion="0.1.0"\nedition="2027"\n'
                '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'+f'iroha_core={{ path={deps} }}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", tmp, "build"], check=True)
        subprocess.run([tmp / "target/debug/initial_topology_check"], check=True, input=cases)


if __name__ == "__main__":
    main()
