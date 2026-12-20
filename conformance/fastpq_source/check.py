"""Compare locally constructed ordinary execution witnesses with certified Rust originals."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent


def fields(buf):
    rows = []
    cursor = 0
    while cursor < len(buf):
        size, shift = 0, 0
        while True:
            value = buf[cursor]
            cursor += 1
            size |= (value & 127) << shift
            if value < 128:
                break
            shift += 7
        end = cursor + size
        if end > len(buf):
            raise ValueError("truncated compact field")
        rows.append(buf[cursor:end])
        cursor = end
    return rows


def compact(n):
    if n < 128:
        return bytes([n])
    return bytes([128 | (n & 127)]) + compact(n >> 7)


def word(n):
    return struct.pack("<I", n)


def blob(value):
    return word(len(value)) + value


def marked(value):
    result = bytearray(hashlib.blake2b(value, digest_size=32).digest())
    result[-1] |= 1
    return bytes(result)


def quantity(value):
    mantissa, scale = fields(value)
    assert scale == bytes(4)
    assert int.from_bytes(mantissa[:4], "little") == len(mantissa) - 4
    return int.from_bytes(mantissa[4:], "little", signed=True)


def operation(entry):
    signed, = fields(entry[4:])
    _, payload, _ = fields(signed)
    digest = marked(bytes(4) + compact(len(payload)) + payload)
    instructions, = fields(fields(payload)[3][4:])
    instruction, = fields(instructions[8:])
    name, opaque = fields(instruction)
    if fields(name) == [b"iroha.log"]:
        _, text = fields(opaque[48:])
        message, = fields(text)
        return digest, "log", 0, 8 + len(message)
    inner, = fields(opaque[48:][4:])
    operands = fields(inner)
    if fields(name) == [b"iroha.transfer"]:
        _, amount, _ = operands
        return digest, "transfer", quantity(amount), 180
    if fields(name) == [b"iroha.burn"]:
        amount, _ = operands
        return digest, "burn", quantity(amount), 150
    raise ValueError("unsupported certified ordinary instruction")


def custom_parameters(parameters):
    custom = fields(parameters)[-1]
    raw = fields(custom[8:])
    assert len(raw) == 2 * int.from_bytes(custom[:8], "little")
    result = {}
    for key, encoded in zip(raw[::2], raw[1::2]):
        param_id, wrapped = fields(encoded)
        assert param_id == key
        name, = fields(fields(key)[0])
        original, = fields(fields(wrapped)[0])
        result[name] = json.loads(original)
    return result


def lane_incarnation(preimage, expected):
    assert marked(preimage) == bytes.fromhex(expected.removeprefix("0x"))
    domain = b"sumeragi:nexus-amx-context\0v1"
    assert preimage.startswith(domain)
    cursor = len(domain)
    rows = {}
    while cursor < len(preimage):
        n = int.from_bytes(preimage[cursor:cursor + 4], "little")
        cursor += 4
        key = preimage[cursor:cursor + n]
        cursor += n
        n = int.from_bytes(preimage[cursor:cursor + 8], "little")
        cursor += 8
        rows.setdefault(key, []).append(preimage[cursor:cursor + n])
        cursor += n
    assert cursor == len(preimage)
    assert rows[b"nexus.lane_lifecycle.count"] == [(1).to_bytes(8, "little")]
    assert rows[b"nexus.lane_lifecycle.lane_id"] == [b"\x04" + bytes(4)]
    value, = rows[b"nexus.lane_lifecycle.incarnation"]
    assert len(value) == 32
    return value


def vector(folder):
    def load(name):
        return (folder / name).read_bytes()

    meta = json.loads(load("manifest.json"))
    opening = json.loads(load("opening.json"))
    payer, recipient = opening["accounts"]
    source, dest = int(payer["balance"]), int(recipient["balance"])
    supply = quantity(fields(load("definition.bare"))[11])
    parameters = custom_parameters(load("parameters.bare"))
    fees = parameters[b"root_fees_v1"]
    assert int(fees["per_byte_fee"]) == 0
    amx = parameters[b"consensus_handshake_meta"]["sumeragi_context"]["nexus_amx_context_hash"]
    lane = lane_incarnation(load("genesis-amx.bare"), amx)
    proposal = load("block.nrt")
    block_fields = fields(fields(proposal[41:])[1])
    inputs = fields(block_fields[1][8:])
    incarnation, = fields(load("asset-incarnation.bare"))
    header = (
        bytes.fromhex(meta["network_id"]) + bytes.fromhex(meta["opening_root"])
        + word(meta["height"]) + word(meta["block_time_ms"]) + bytes.fromhex(opening["definition"])
    )
    originals = (
        bytes.fromhex(payer["key"]) + bytes.fromhex(recipient["key"])
        + blob(load("opening.nrt")) + blob(proposal)
    )
    result = bytearray(b"\1" + header + incarnation + originals)
    statement = fields(load("fastpq-statement-0.nrt")[40:])
    result.extend(lane + statement[-1] + word(len(inputs)))
    for index, item in enumerate(inputs):
        call, kind, amount, gas = operation(item)
        fee = int(fees["base_fee"]) + int(fees["per_instruction_fee"]) + gas * int(fees["per_gas_unit_fee"])
        if kind == "burn":
            assert amount > source
            transfer = 0
        elif kind == "transfer":
            assert amount <= source
            # A completed business overlay lacking the fee is dropped before
            # the charge is retried on the original payer and supply.
            transfer = amount if source - amount >= fee else 0
        else:
            transfer = 0
        source_after, dest_after = source - transfer, dest + transfer
        fee_after, supply_after = source_after - fee, supply - fee
        facts = (transfer, fee, source, source_after, dest, dest_after, source_after, fee_after, supply, supply_after)
        result.extend(call + b"".join(map(word, facts)) + blob(load(f"fastpq-entry-{index}.nrt")))
        result.extend(fields(load(f"fastpq-statement-{index}.nrt")[40:])[8])
        source, dest, supply = fee_after, dest_after, supply_after
    writes = json.loads(load("witness.json"))["writes"]
    d7, = [bytes.fromhex(row["value"]) for row in writes if row["key"].startswith("d7")]
    result.extend(blob(d7))
    wrong = bytes([incarnation[0] ^ 1]) + incarnation[1:]
    result.extend(b"\2" + header + wrong + originals)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", required=True, type=Path)
    parser.add_argument("--kamotsu", required=True, type=Path)
    parser.add_argument("--core", type=Path, default=HERE.parents[1])
    args = parser.parse_args()
    corpus = bytearray()
    for directory in (args.fixtures, args.fixtures / "height-3", args.fixtures / "height-4"):
        corpus.extend(vector(directory))
    corpus.append(0)
    run(args.kamotsu, args.core, HERE / "driver.mkt", corpus)


def run(kamotsu, core, driver, corpus):
    with tempfile.TemporaryDirectory(prefix="fastpq-source-") as temp:
        package = Path(temp).resolve()
        (package / "src").mkdir()
        (package / "src/main.mkt").write_bytes(driver.read_bytes())
        dep = json.dumps(os.path.relpath(core.resolve(), package))
        (package / "Kamotsu.toml").write_text(
            '[package]\nname="source_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n'
            f'[dependencies]\niroha_core={{path={dep}}}\n'
        )
        subprocess.run([kamotsu.resolve(), "--package", package, "build"], check=True)
        subprocess.run([package / "target/debug/source_check"], input=corpus, check=True)


if __name__ == "__main__":
    main()
