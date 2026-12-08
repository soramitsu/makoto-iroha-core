"""Compare commitments derived from signed transactions with Rust's retained EventBox originals."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "fee_supply"))
from check import artifacts


def rust_reference(deps, executable, source=HERE / "reference.rs"):
    model, codec = artifacts(deps)
    fingerprints = deps.parent / ".fingerprint"
    record = fingerprints / model.stem.removeprefix("lib") / "lib-iroha_data_model.json"
    digest = next(d.to_bytes(8, "little").hex() for _, name, _, d in
                  json.loads(record.read_text())["deps"] if name == "iroha_crypto")
    directory = next(p.parent for p in fingerprints.glob("iroha_crypto-*/lib-iroha_crypto")
                     if p.read_text().strip() == digest)
    crypto = deps / ("lib" + directory.name + ".rlib")
    subprocess.run(["rustc", "--edition=2024", source, "--extern", f"norito={codec}",
                    "--extern", f"iroha_data_model={model}", "--extern", f"iroha_crypto={crypto}",
                    "-L", f"dependency={deps}", "-o", executable], check=True)


def sized(data):
    return len(data).to_bytes(4, "little") + data


def cases(directory, reference):
    facts = json.loads((directory / "manifest.json").read_text())
    opening = json.loads((directory / "opening.json").read_text())
    handler = facts.get("event_scope") == "instruction_and_fee_handlers"
    parent, block_time = (1900, 2000) if handler else (facts["parent_time_ms"], facts["block_time_ms"])
    command = [reference, directory / "events.nrt", str(parent), str(block_time)]
    if handler:
        command.append("handlers")
    calculated = subprocess.check_output(command)
    original, stock, reordered, omitted, clamped = [calculated[i:i+40] for i in range(0, 200, 40)]
    assert original == facts["event_count"].to_bytes(8, "little") + bytes.fromhex(facts["event_root"])
    network = bytes.fromhex(facts["network_id"])
    selected = bytes.fromhex(opening["definition"])
    decisions = bytes(facts["decisions"])
    created_flags = bytes(len(decisions))
    if facts["case"] == "distinct_transfer_all":
        assert decisions == b"\1" and opening["accounts"][1]["balance"] is None
        created_flags = b"\1"
    block = (directory / "block.nrt").read_bytes()
    definition = (directory / "definition.bare").read_bytes()
    fee = (directory / "fee-definition.bare").read_bytes()
    params = (directory / "parameters.bare").read_bytes()

    def test(mode, commitment=stock, *, net=network, identifier=selected, original=definition,
             fee_original=fee, signed=block, verdicts=decisions, created=None, since=parent, tip=block_time):
        if created is None:
            created = created_flags[:len(verdicts)]
        return (bytes([mode]) + net + identifier + since.to_bytes(8, "little") +
                tip.to_bytes(8, "little") + b"".join(sized(v) for v in
                [verdicts, created, signed, original, fee_original, params]) + commitment)

    yield test(1)
    yield test(2, reordered)
    yield test(2, omitted)
    yield test(2, since=parent-1)
    yield test(2 if decisions[0] == 1 else 3, created=bytes([1-created_flags[0]]) + created_flags[1:])
    yield test(3, created=b"\2" + bytes(len(decisions)-1))
    yield test(3, net=bytes(32))
    yield test(3, identifier=bytes(16))
    yield test(3, original=definition[:-1])
    yield test(3, fee_original=fee[:-1])
    yield test(3, signed=block[:-1])
    yield test(3, verdicts=decisions[:-1])
    # Changing the upstream business decision can produce an alternative valid
    # event root. A retained Created flag or a successful burn is unsupported.
    alternate = bytes([130 if decisions[0] == 1 else 1]) + decisions[1:]
    different_root = (not handler or facts["case"] == "distinct_transfer_all") and not created_flags[0]
    yield test(2 if different_root else 3, verdicts=alternate)
    yield test(1, clamped, since=block_time+1)
    yield test(1, clamped, since=block_time)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("--deps", type=Path, required=True)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--handlers", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ordinary-events-") as tmp:
        package = Path(tmp).resolve()
        reference = package / "reference"
        rust_reference(args.deps.resolve(), reference)
        (package / "src").mkdir()
        (package / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        core = json.dumps(os.path.relpath(HERE.parents[1], package))
        (package / "Kamotsu.toml").write_text(
            '[package]\nname="ordinary_event_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={core}}}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", package, "build"], check=True)
        records = []
        for directory in [args.directory, args.directory / "height-3", args.directory / "height-4",
                          args.handlers / "distinct_transfer_all", args.handlers / "rollback_fee_depletion"]:
            records.extend(cases(directory, reference))
        subprocess.run([package / "target/debug/ordinary_event_check"], input=b"".join(records)+b"\0", check=True)


if __name__ == "__main__":
    main()
