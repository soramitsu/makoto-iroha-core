"""Compare the compiled confidential release policy against iroha_core's real default ZK configuration."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rlib", type=Path, required=True)
    parser.add_argument("--kamotsu", type=Path, required=True)
    args = parser.parse_args()
    core = args.rlib.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="confidential-release-") as tmp:
        root = Path(tmp).resolve()
        reference = root / "rust"
        subprocess.run(["rustc", "--edition=2024", HERE / "reference.rs",
                        "--extern", f"iroha_core={core}", "-L", f"dependency={core.parent}",
                        "-o", reference], check=True)
        rows = [r.split("|") for r in subprocess.check_output([reference], text=True).splitlines()]
        hashes = {name: bytes.fromhex(value) for owner, name, value in rows if owner == "hash"}
        (root / "src").mkdir()
        shutil.copy(HERE / "driver.mkt", root / "src/main.mkt")
        dependencies = "".join(f"{name}={{path={json.dumps(os.path.relpath(PACKAGE.parent / name, root))}}}\n"
                               for name in ("iroha_core", "iroha_sccp"))
        (root / "Kamotsu.toml").write_text(
            '[package]\nname="policy_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'+dependencies
        )
        subprocess.run([args.kamotsu.resolve(), "--package", root, "build"], check=True)
        actual = bytes(map(int, subprocess.check_output([root / "target/debug/policy_check"]).splitlines()))
        assert actual == b"".join(hashes[name] for name in ("zk", "sccp", "confidential", "swapped"))
        print(f"{len(rows)-len(hashes)} stock default fields, 4 native/Rust policy hashes matched.")


if __name__ == "__main__":
    main()
