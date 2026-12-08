"""Compare complete canonical ordinary executed-block wire with stock Rust."""
import argparse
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


def take(reader):
    length = reader.read(4)
    assert len(length) == 4
    size = int.from_bytes(length, "little")
    value = reader.read(size)
    assert len(value) == size
    return value


def cases(directory, reference):
    facts = json.loads((directory / "manifest.json").read_text())
    identity = json.loads((directory / "execution.json").read_text())
    network = bytes.fromhex(facts["network_id"])
    height = facts["height"]
    verdicts = bytes(facts["decisions"])
    encoded = (directory / "executed.wire").read_bytes()
    assert len(encoded) == identity["executed_wire_len"]
    proposal = (directory / "block.nrt").read_bytes()
    prior = (directory / "opening.nrt").read_bytes()
    params = (directory / "parameters.bare").read_bytes()
    oracle = BytesIO(subprocess.check_output([reference, directory, str(height)]))

    grouped = take(oracle)
    invalid_groups = [take(oracle) for _ in range(1 if grouped == bytes(8) else 9)]
    schema, world = take(oracle), take(oracle)
    assert world.hex() == facts["opening_root"]
    manifests, manifest_root, counters, counter_root = [take(oracle) for _ in range(4)]
    assert not oracle.read()

    def item(mode, *, net=network, expected=encoded, state=prior, root=world, model=schema,
             original=proposal, transcript=grouped, decisions=verdicts, position=height,
             scratch=16384, capacity=len(encoded)):
        sizes = scratch.to_bytes(4, "little") + capacity.to_bytes(4, "little")
        context = net + model + root + position.to_bytes(8, "little")
        values = [decisions, original, state, params, transcript, expected]
        return bytes([mode]) + sizes + context + b"".join(sized(v) for v in values)

    yield item(1)
    yield item(1, capacity=len(encoded) + 1)
    yield item(2, expected=(directory / f"{height}.wire").read_bytes())
    yield item(2, expected=proposal)
    yield item(2, expected=encoded[:-1])
    for invalid in [*invalid_groups, grouped[:-1], grouped + b"x"]:
        yield item(3, transcript=invalid)
    yield item(3, net=bytes(32))
    yield item(3, position=height + 1)
    yield item(3, original=encoded)
    yield item(3, decisions=verdicts[:-1] + b"\xff")
    yield item(3, state=prior[:-1])
    yield item(3, root=bytes(32))
    yield item(3, model=bytes(32))
    yield item(3, state=manifests, root=manifest_root)
    yield item(3, state=counters, root=counter_root)
    yield item(3, scratch=32)
    yield item(3, capacity=len(encoded) - 1)


def driver(records):
    # Native Makoto scratch extents are literals. Compile the exact extents used
    # by these stock captures so every short-buffer case exercises its own bounds.
    capacities = set()
    maxima = [0] * 5
    for record in records:
        capacities.add((int.from_bytes(record[1:5], "little"), int.from_bytes(record[5:9], "little")))
        payload = BytesIO(record[113:])
        take(payload)  # decisions
        for i in range(len(maxima)):
            maxima[i] = max(maxima[i], len(take(payload)))
        assert not payload.read()

    cases = []
    for scratch, capacity in sorted(capacities):
        cases.append(f"""    if scratch_size == {scratch} && out_size == {capacity} {{
        let ok = sample(mode, &mut block, &mut world, &mut params, &mut map, &mut expected,
                        &mut scratch_bytes({scratch}), &mut scratch_bytes({capacity}));
        return ok;
    }}""")
    source = (HERE / "driver.mkt").read_text().replace("    // CAPACITY_CASES", "\n".join(cases))
    for name, maximum in zip(("BLOCK_SIZE", "WORLD_SIZE", "PARAMETERS_SIZE", "MAP_SIZE", "EXPECTED_SIZE"), maxima):
        source = source.replace(name, str(maximum))
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?")
    parser.add_argument("--case", action="append", type=Path, default=[])
    parser.add_argument("--deps", type=Path, required=True)
    parser.add_argument("--kamotsu", type=Path, required=True)
    args = parser.parse_args()
    directories = list(args.case)
    if args.directory:
        directories = [args.directory, args.directory / "height-3", args.directory / "height-4", *directories]
    if not directories:
        parser.error("supply an ordinary chain directory or at least one --case")
    with tempfile.TemporaryDirectory(prefix="ordinary-executed-block-") as tmp:
        package = Path(tmp).resolve()
        reference = package / "reference"
        helpers["rust_reference"](args.deps.resolve(), reference, HERE / "reference.rs")
        (package / "src").mkdir()
        records = [record for directory in directories for record in cases(directory, reference)]
        (package / "src/main.mkt").write_text(driver(records))
        core = json.dumps(os.path.relpath(HERE.parents[1], package))
        (package / "Kamotsu.toml").write_text(
            '[package]\nname="executed_block_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={core}}}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", package, "build"], check=True)
        subprocess.run([package / "target/debug/executed_block_check"], input=b"".join(records) + b"\0", check=True)
        print(f"{len(records)} executed-block comparisons passed on {len(directories)} stock blocks.")


if __name__ == "__main__":
    main()
