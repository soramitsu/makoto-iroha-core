"""Compare ordinary Global X, canonical execution body and raw R against certified Rust."""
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
take = runpy.run_path(HERE.parent / "ordinary_executed_block" / "check.py")["take"]


def flip(raw, index=0):
    data = bytearray(raw)
    data[index] ^= 2
    return bytes(data)


def cases(directory, reference):
    facts = json.loads((directory / "manifest.json").read_text())
    execution = json.loads((directory / "execution.json").read_text())
    witness = json.loads((directory / "witness.json").read_text())
    height = facts["height"]
    network = bytes.fromhex(facts["network_id"])
    event = bytes.fromhex(facts["event_root"])
    input_root = bytes.fromhex(execution["input_root"])
    output_root = bytes.fromhex(execution["output_root"])
    reader = BytesIO(subprocess.check_output([reference, directory, str(height)]))
    preimage, result, schema, parent, world, configured, configured_root = [take(reader) for _ in range(7)]
    schedules = [tuple(take(reader) for _ in range(3)) for _ in range(2)]
    assert not reader.read()
    assert result.hex() == facts["result"] and parent.hex() == facts["opening_root"] and world.hex() == facts["closing_root"]
    proposal = (directory / "block.nrt").read_bytes()
    executed = (directory / "executed.wire").read_bytes()
    closing = (directory / "closing.nrt").read_bytes()
    schedule = (directory / "closing-consensus-schedule.bare").read_bytes()
    lane_name = b"iroha:sumeragi:lane-state:v1"
    index = next(i for i, row in enumerate(witness["writes"]) if bytes.fromhex(row["key"]) == lane_name)
    lane = bytes.fromhex(witness["writes"][index]["value"])

    def pairs(rows):
        return len(rows).to_bytes(4, "little") + b"".join(sized(bytes.fromhex(row["key"])) +
                    sized(bytes.fromhex(row["value"])) for row in rows)

    evidence = pairs(witness["reads"]) + pairs(witness["writes"]) + index.to_bytes(4, "little")

    def check(mode, *, net=network, position=height, event_count=facts["event_count"],
              transactions=len(facts["decisions"]), model=schema, before=parent, after=world,
              events=event, inputs=input_root, outputs=output_root, digest=result, commitment=lane,
              block=proposal, wire=executed, state=closing, retained=schedule, expected=preimage, variant=0):
        ids = model + before + after + events + inputs + outputs + digest
        context = net + b"".join(i.to_bytes(8, "little") for i in [position, event_count, transactions])
        values = b"".join(sized(v) for v in [commitment, block, wire, state, retained, expected])
        return bytes([mode]) + context + ids + values + evidence + bytes([variant])

    yield check(1)
    yield check(2, digest=flip(result))
    yield check(2, expected=preimage[:-1])
    yield check(2, events=flip(event))
    yield check(2, event_count=facts["event_count"]+1)
    yield check(2, before=flip(parent))
    yield check(3, event_count=0)
    yield check(3, net=flip(network))
    yield check(3, position=height+1)
    yield check(3, transactions=0)
    yield check(3, transactions=len(facts["decisions"])+1)
    yield check(3, inputs=flip(input_root))
    yield check(3, outputs=flip(output_root))
    yield check(3, model=flip(schema))
    yield check(3, after=flip(world))
    yield check(3, retained=flip(schedule))
    yield check(3, state=closing[:-1])
    yield check(3, state=configured, after=configured_root)
    for invalid, state, digest in schedules:
        yield check(3, retained=invalid, state=state, after=digest)
    yield check(3, block=executed)
    yield check(3, wire=proposal)
    yield check(3, wire=executed[:-1])
    yield check(3, commitment=lane[:-1])
    for variant in (1, 2, 3):
        yield check(3, variant=variant)
    yield check(4)
    yield check(5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--deps", type=Path, required=True)
    parser.add_argument("--kamotsu", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ordinary-result-") as tmp:
        package = Path(tmp).resolve()
        reference = package / "reference"
        helpers["rust_reference"](args.deps.resolve(), reference, HERE / "reference.rs")
        (package / "src").mkdir()
        (package / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        core = json.dumps(os.path.relpath(HERE.parents[1], package))
        (package / "Kamotsu.toml").write_text(
            '[package]\nname="ordinary_commitment_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={core}}}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", package, "build"], check=True)
        rows = list(cases(args.directory, reference)) + list(cases(args.directory / "height-3", reference))
        subprocess.run([package / "target/debug/ordinary_commitment_check"], input=b"".join(rows) + b"\0", check=True)


if __name__ == "__main__":
    main()
