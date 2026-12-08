"""Check the original prestate of both empty-pool elections from a stock Rust validator."""

import argparse
from pathlib import Path
import struct
import subprocess

HERE = Path(__file__).resolve().parent


def fields(raw):
    start = 0
    while start < len(raw):
        length, shift = 0, 0
        while True:
            value = raw[start]
            start += 1
            length |= (value & 127) << shift
            if value < 128:
                break
            shift += 7
        end = start + length
        assert end <= len(raw)
        yield raw[start:end]
        start = end


def sized(data):
    return struct.pack("<Q", len(data)) + data


def check(native, stock, height):
    def get(h, name):
        return (stock / f"height-{h}" / name).read_bytes()

    def old(name):
        return get(height - 1, name)

    def prior(name):
        return get(height - 2, name)

    keys = old("election-keys.bare")
    pulses = old("election-pulses.bare")
    root = old("after.root")
    currency = old("xor-definition.bare")
    session = old("beacon-session.bare")
    epoch = get(height, "epoch.bare")
    context = get(height, "context-id.bin")
    new = list(fields(get(height + 1, "epoch.bare")))
    bounds = list(fields(new[4]))[3:5]
    period = 1 + int.from_bytes(bounds[1], "little") - int.from_bytes(bounds[0], "little")

    def run(ok=False, state=old("world.nrt"), certified=root, inventory=keys,
            history=pulses, definition=currency, parameters=old("parameters.bare"),
            result=prior("result.bin"), records=session, active=old("active-session.bin"),
            seed=new[-1], anchor=old("iroha-hash.bin"), schedule=old("consensus-schedule.bare"),
            closing=get(height,"after.root")):
        buf = (certified + get(height, "network.bin") + get(height, "instance.bin")
               + context + struct.pack("<Q", height) + sized(epoch) + prior("core-hash.bin")
               + result + prior("iroha-hash.bin") + active + sized(records) + sized(history)
               + sized(definition) + sized(inventory) + sized(parameters) + sized(state)
               + anchor + sized(schedule) + seed + struct.pack("<Q", period)
               + sized(get(height, "consensus-schedule.bare")) + closing
               + sized(list(fields(get(height, "result-preimage.bin")[261:]))[2]))
        result = subprocess.run([native], input=buf).returncode
        assert result == 0 if ok else result in (1, 2, 3), (height, result, ok)

    run(ok=True)
    run(certified=get(height, "after.root"))
    run(inventory=keys[:8])
    rows = list(fields(keys[8:]))
    assert len(rows) >= 2 and len(rows[0]) == len(rows[1])
    run(inventory=keys.replace(rows[1], rows[0]))
    run(history=prior("election-pulses.bare"))
    run(history=get(19 if height == 10 else 9, "election-pulses.bare"))
    run(definition=currency[:-1])
    run(parameters=old("consensus-schedule.bare"))
    run(result=prior("core-hash.bin"))
    run(records=session[:-1])
    run(active=context)
    run(seed=context)
    run(schedule=get(height, "consensus-schedule.bare"))
    run(anchor=prior("iroha-hash.bin"))
    run(closing=root)


def check_missing_currency(native, capture, valid_capture):
    """The same native H10 fails in Rust before any of its proposed transactions run."""
    h9, h8, h10 = (capture / f"height-{h}" for h in (9, 8, 10))
    assert "Some(Invalid)" in (h10 / "refusal.txt").read_text()
    assert (h9 / "world.nrt").read_bytes() == (h10 / "world.nrt").read_bytes()
    assert not (h9 / "xor-definition.bare").exists()
    original = lambda name: (h9 / name).read_bytes()
    prefix = (original("after.root") + original("network.bin") + original("instance.bin")
              + original("context-id.bin") + struct.pack("<Q",10) + sized(original("epoch.bare"))
              + b"".join((h8 / name).read_bytes() for name in ("core-hash.bin", "result.bin", "iroha-hash.bin"))
              + original("active-session.bin") + sized(original("beacon-session.bare"))
              + sized(original("election-pulses.bare")))
    tail = (sized(original("election-keys.bare")) + sized(original("parameters.bare"))
            + sized(original("world.nrt")) + original("iroha-hash.bin")
            + sized(original("consensus-schedule.bare")))
    for currency in (b"", (valid_capture / "height-9/xor-definition.bare").read_bytes()):
        assert subprocess.run([native],input=prefix + sized(currency) + tail).returncode == 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kamotsu", type=Path, required=True)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--missing-currency", type=Path, help="stock --missing-currency original directory")
    args = parser.parse_args()
    subprocess.run([args.kamotsu, "--package", HERE, "build"], check=True)
    for h in (10, 20):
        check(HERE / "target/debug/verify_retained_election", args.capture, h)
    if args.missing_currency:
        check_missing_currency(HERE / "target/debug/verify_retained_election", args.missing_currency, args.capture)
        print("Both implementations refused the independently signed H10 with absent network XOR and retained H9.")
    print("Both complete empty-pool boundary Worlds, schedule outcomes and successor seeds matched stock Rust. Twenty-eight substitutions were refused.")


if __name__ == "__main__":
    main()
