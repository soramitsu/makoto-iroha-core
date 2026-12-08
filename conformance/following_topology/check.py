"""Compare the first committed successor round with the native Rust consensus core."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def rust_reference(deps, output):
    fingerprints = deps.parent / ".fingerprint"
    builds = [
        artifact for artifact in fingerprints.glob("iroha_core-*/lib-iroha_core.json")
        if "iroha-core-tests" in json.loads(artifact.read_text())["features"]
        and (deps / f"lib{artifact.parent.name}.rlib").is_file()
    ]
    build = max(builds, key=lambda artifact: artifact.stat().st_mtime)
    names = {"iroha_core": build.parent.name}
    dependencies = json.loads(build.read_text())["deps"]
    for name in ("iroha_sumeragi", "iroha_data_model", "norito"):
        digest = next(
            value.to_bytes(8, "little").hex()
            for _, key, _, value in dependencies if key == name
        )
        names[name] = next(
            artifact.parent.name for artifact in fingerprints.glob(f"{name}-*/lib-{name}")
            if artifact.read_text().strip() == digest
        )
    cmd = ["rustc", "--edition=2024", HERE / "reference.rs", "-L", f"dependency={deps}"]
    for name, artifact in names.items():
        cmd.extend(["--extern", f"{name}={deps / ('lib' + artifact + '.rlib')}"])
    prefix = "cargo:rustc-link-search=native="
    native = {
        line.removeprefix(prefix)
        for build_output in (deps.parent / "build").glob("*/output")
        for line in build_output.read_text().splitlines() if line.startswith(prefix)
    }
    for directory in sorted(native):
        if Path(directory).is_dir():
            cmd.extend(["-L", "native=" + directory])
    subprocess.run(cmd + ["-o", output], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--deps", required=True, type=Path)
    parser.add_argument("--kamotsu", required=True, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="following-topology-") as temporary:
        package = Path(temporary).resolve()
        reference = package / "reference"
        rust_reference(args.deps.resolve(), reference)
        cases = subprocess.check_output([reference, args.directory.resolve()])
        (package / "src").mkdir()
        (package / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        dep = json.dumps(os.path.relpath(HERE.parents[1], package))
        (package / "Kamotsu.toml").write_text(
            '[package]\nname="following_topology_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={dep}}}\n'
        )
        subprocess.run([args.kamotsu.resolve(), "--package", package, "build"], check=True)
        subprocess.run([package / "target/debug/following_topology_check"], input=cases, check=True)


if __name__ == "__main__":
    main()
