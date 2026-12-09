"""Compare the originals, input identity and ordered network output commitment with Rust."""
import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
helpers = runpy.run_path(HERE.parent / "ordinary_events" / "check.py")
sized = helpers["sized"]


def typed_digest(data):
    digest = bytearray(hashlib.blake2b(data, digest_size=32).digest())
    digest[-1] |= 1
    return bytes(digest)


def flipped(data):
    return data[:-1] + bytes([data[-1] ^ 2])


def cases(directory, reference):
    facts = json.loads((directory / "manifest.json").read_text())
    execution = json.loads((directory / "execution.json").read_text())
    height = facts["height"]
    net = bytes.fromhex(facts["network_id"])
    decisions = bytes(facts["decisions"])
    signed = (directory / "block.nrt").read_bytes()
    params = (directory / "parameters.bare").read_bytes()
    certified = BytesIO(subprocess.check_output([reference, directory, str(height)]))
    originals = []
    for i in range(len(decisions)):
        source, output = certified.read(32), certified.read(32)
        assert [source.hex(), output.hex()] == [execution["input_hashes"][i], execution["output_hashes"][i]]
        changed = certified.read(int.from_bytes(certified.read(4), "little"))
        entry, receipt, row = [(directory / f"{name}-{i}.bare").read_bytes() for name in ("input", "receipt", "output")]
        assert typed_digest(entry) != source and typed_digest(row) == output
        originals.append((source, output, entry, receipt, row, changed))
    roots, reverse = certified.read(64), certified.read(64)
    assert roots.hex() == execution["input_root"] + execution["output_root"] and not certified.read()

    def header(mode, *, network=net, block=signed, verdicts=decisions, position=height, policy=0):
        return (bytes([mode]) + network + position.to_bytes(8, "little") + sized(verdicts) +
                sized(block) + sized(params) + bytes([policy]))

    yield header(1) + roots
    yield header(2) + flipped(roots)
    yield header(2) + flipped(roots[:32]) + roots[32:]
    if len(decisions) > 1:
        yield header(2) + reverse
        if decisions != decisions[::-1]:
            yield header(7, verdicts=decisions[::-1]) + roots
    yield header(3, network=bytes(32)) + roots
    yield header(3, block=signed[:-1]) + roots
    yield header(3, position=height+1) + roots
    yield header(3, verdicts=decisions[:-1]) + roots
    yield header(3, verdicts=decisions[:-1] + b"\xff") + roots
    yield header(3, policy=1) + roots
    # Zero rates remove the fee receipt and change the charged result root.
    yield header(2, policy=2) + roots
    yield header(3, policy=3) + roots
    yield header(2, policy=4) + roots

    for i, (source, output, entry, receipt, row, changed) in enumerate(originals):
        def item(mode, *, index=i, identity=source, digest=output, signed_input=entry, fee=receipt, execution=row):
            return (header(mode) + i.to_bytes(4, "little") + index.to_bytes(4, "little") + identity + digest +
                    sized(signed_input) + sized(fee) + sized(execution))

        yield item(4)
        yield item(4, index=i+1, digest=typed_digest(changed), execution=changed)
        yield item(5, identity=typed_digest(entry))
        yield item(5, signed_input=flipped(entry))
        yield item(5, execution=changed)
        yield item(5, fee=flipped(receipt))
        yield item(5, execution=row[:-1])
        yield item(6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--extra-cut", action="append", type=Path, default=[])
    parser.add_argument("--deps", type=Path, required=True)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ordinary-results-") as tmp:
        package = Path(tmp).resolve()
        reference = package / "reference"
        helpers["rust_reference"](args.deps.resolve(), reference, HERE / "reference.rs")
        (package / "src").mkdir()
        (package / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        core = json.dumps(os.path.relpath(HERE.parents[1], package))
        (package / "Kamotsu.toml").write_text(
            '[package]\nname="ordinary_results_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={core}}}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", package, "build"], check=True)
        directories = (args.directory, args.directory / "height-3", args.directory / "height-4", *args.extra_cut)
        for directory in directories:
            records = list(cases(directory, reference))
            subprocess.run([package / "target/debug/ordinary_results_check"], input=b"".join(records)+b"\0", check=True)
            print(f"{directory.name}: {len(records)} stock execution-result comparisons passed.")


if __name__ == "__main__":
    main()
