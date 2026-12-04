"""Compare exact Global fee-asset supply and World commitments to Rust."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def artifacts(deps):
    """Use one build's matched Rust crate pair, including its retained source identity."""
    index = deps.parent / ".fingerprint"
    norito_builds = {p.read_text().strip(): p.parent for p in index.glob("norito-*/lib-norito")}
    for lib in sorted(deps.glob("libiroha_data_model-*.rlib"), key=lambda p: p.stat().st_mtime, reverse=True):
        fingerprint = index / lib.stem.removeprefix("lib") / "lib-iroha_data_model.json"
        if not fingerprint.is_file():
            continue
        depinfo = deps / (lib.stem.removeprefix("lib") + ".d")
        if not depinfo.is_file() or "crates/iroha_data_model/src/lib.rs" not in depinfo.read_text():
            continue
        for _, name, _, digest in json.loads(fingerprint.read_text())["deps"]:
            if name == "norito" and (directory := norito_builds.get(digest.to_bytes(8, "little").hex())):
                codec = deps / ("lib" + directory.name + ".rlib")
                if codec.is_file():
                    return lib, codec
    raise ValueError("build iroha_data_model in the Iroha workspace before running the comparison")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps", type=Path, required=True)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("opening", type=Path)
    parser.add_argument("burned")
    parser.add_argument("--closing", type=Path)
    parser.add_argument("--world", type=Path)
    args = parser.parse_args()
    if args.world and not args.closing:
        parser.error("--world requires --closing")
    deps = args.deps.resolve()
    model, codec = artifacts(deps)
    with tempfile.TemporaryDirectory(prefix="makoto-supply-") as tmp:
        root = Path(tmp).resolve()
        subprocess.run(["rustc", "--edition=2024", HERE / "reference.rs", "--extern",
                        f"iroha_data_model={model}", "--extern", f"norito={codec}",
                        "-L", f"dependency={deps}", "-o", root / "reference"], check=True)
        (root / "src").mkdir()
        (root / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        core = json.dumps(os.path.relpath(HERE.parent.parent, root))
        primitives = json.dumps(os.path.relpath(HERE.parents[2] / "iroha_primitives", root))
        (root / "Kamotsu.toml").write_text(
            '[package]\nname="fee_supply_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={core}}}\niroha_primitives={{path={primitives}}}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", root, "build"], check=True)
        command = [root / "reference", args.opening, args.burned]
        if args.closing:
            command.append(args.closing)
        if args.world:
            command.append(args.world)
        data = subprocess.check_output(command)
        subprocess.run([root / "target/debug/fee_supply_check"], input=data, check=True)
    print("Opening supply and exact closing definition key and value hashes matched Rust.")

if __name__ == "__main__":
    main()
