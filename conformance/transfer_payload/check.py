"""Compare the CanTransferAsset payload refusals of grant_history with the Rust Initial executor."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
NAMES = ("iroha_data_model", "iroha_primitives")


def rust_reference(deps, output):
    """Link reference.rs against the newest iroha_executor_data_model build and its own dependencies."""
    fingerprints = deps.parent / ".fingerprint"
    builds = [p for p in fingerprints.glob("iroha_executor_data_model-*/lib-iroha_executor_data_model.json")
              if (deps / f"lib{p.parent.name}.rlib").is_file()]
    if not builds:
        raise ValueError("build iroha_executor_data_model in the Iroha workspace before running the comparison")
    build = max(builds, key=lambda p: p.stat().st_mtime)
    cmd = ["rustc", "--edition=2024", HERE / "reference.rs", "--extern",
           f"iroha_executor_data_model={deps / ('lib' + build.parent.name + '.rlib')}", "-L", f"dependency={deps}"]
    folders = {}
    pending = [build]
    while pending and len(folders) < len(NAMES):
        for _, key, _, d in json.loads(pending.pop().read_text())["deps"]:
            digest = d.to_bytes(8, "little").hex()
            found = next((p.parent for p in fingerprints.glob(f"{key}-*/lib-{key}")
                          if p.read_text().strip() == digest), None)
            if found is None:
                continue
            if key in NAMES and key not in folders:
                folders[key] = found
            if key.startswith("iroha_"):
                pending.append(found / f"lib-{key}.json")
    for name in NAMES:
        cmd.extend(["--extern", f"{name}={deps / ('lib' + folders[name].name + '.rlib')}"])
    subprocess.run(cmd + ["-o", output], check=True)


ASSET = "4duzSgjwqUaRgefhy4TQdnpTCMkF"
ACCOUNT = "sorauﾛ1NwHdﾍdD48uｻｿ8ｱﾂpｸｹｺﾔﾐﾈﾃﾌｵdCﾍヱｸchZｳ8ｼｺﾄヰS2S98N"
SPACES = (" ", "\t", "\u0085", "\u00a0", "\u1680", "\u2000", "\u200a", "\u2028", "\u2029", "\u202f",
          "\u205f", "\u3000", "\u200b", "\u180e", "\ufeff")


def string(text):
    """A canonical Norito JSON string: only the quote, backslash and controls are escaped."""
    short = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}
    return '"' + "".join(short.get(c, f"\\u{ord(c):04x}" if ord(c) < 32 else c) for c in text) + '"'


def corpus():
    """Canonical payloads covering each modelled refusal, its neighbours and accepted tokens."""
    literal = f"{ASSET}#{ACCOUNT}"
    values = ["null", "true", "false", "0", "-7", "12", '"x"', '"é"', "[]", "[1,[2]]", "{}", '{"a":1}']
    payloads = list(values)
    for value in values:
        payloads.append('{"asset":' + value + '}')
        for extra in ('"a":1', '"a":"é"', '"a":"ﾛﾛ"', '"a":"\\n\\"q\\\\"', '"a":[1,{"b":null}]', '"Z":"\\u0001"'):
            payloads.append("{" + extra + ',"asset":' + value + "}")
        payloads.append('{"asset":' + value + ',"z":"x"}')
    texts = ["", " ", "#", "##", "###", "x", "x#", "#x", ASSET, ASSET + "#", literal, literal + "#",
             literal + "#a#b", literal + "#dataspace:", literal + "#dataspace:x", literal + "#dataspace:+",
             literal + "#dataspace:+5", literal + "#dataspace:05", literal + "#dataspace:18446744073709551615",
             literal + "#dataspace:18446744073709551616", literal + "#dataspace:-1", literal + "#space:1",
             ASSET + "##dataspace:1", ASSET + "#" + ACCOUNT[:-1], ASSET + "#bad", "1" + ASSET + "#x",
             "11111111111111111111111111111#x", "z" * 40 + "#x", ASSET[:-1] + "#x", ASSET + ASSET[-1] + "#x",
             ASSET.replace("4", "0", 1) + "#x", ASSET.replace("4", "4:", 1) + "#x", "é#x", "ﾛ#x",
             "BJSDuCXAoTK9bbUpVDCTMbzJKW1r#x", "7jaUwtjhnidQWg9dFRnRMfiq91Yi#x", "7jaUwtjho8A6LeqoJkME4XNCWHvr#x",
             "7jaUwtjho8A4e9VxyrpYq92Nqpfz#", "7jaUwtjho8A4e9VxyrpYq92Nqpfy#"]
    for i in range(len(ASSET)):
        for c in ("1", "z", "o", "é"):
            texts.append(ASSET[:i] + c + ASSET[i + 1:] + "#")
        texts.append(ASSET[:i] + ASSET[i + 1:] + "#")
    for space in SPACES:
        texts += [space, space + literal, literal + space, space + ASSET + "#", ASSET + space + "#",
                  ASSET + "#" + space, space + "#x", ASSET + "#" + ACCOUNT + space + "#dataspace:1"]
    for text in texts:
        raw = string(text)
        payloads.append('{"asset":' + raw + "}")
        payloads.append('{"a":"é","asset":' + raw + ',"b":[1]}')
    for c in range(0xA0, 0x100):
        payloads.append('{"a":' + string(chr(c)) + "}")
    for c in list(range(0xFF61, 0xFFA0)) + [0x30F0, 0x30F1, 0x30F2, 0x0301, 0x200B, 0x3000, 0x7F, 0x100]:
        payloads.append('{"a":' + string(chr(c)) + "}")
    # The characters whose Rust Debug form differs between Rust 1.95 and 1.99.1,
    # and samples from every UTF-8 width, in a refused payload and beside an
    # undecodable asset.
    for c in (0x115F, 0x1160, 0x3164, 0xFF9E, 0xFF9F, 0xFFA0, 0x80, 0x7FF, 0x800, 0xFFFD, 0x10000, 0x1F600,
              0x10FFFF):
        payloads.append('{"a":' + string(chr(c)) + "}")
        payloads.append('{"a":' + string("x" + chr(c)) + ',"asset":5}')
    payloads.append('{"a":"' + "x" * 3000 + '"}')
    payloads.append('{"a":"' + "x" * 1900 + '"}')
    return payloads


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deps", type=Path, required=True)
    parser.add_argument("--kamotsu", type=Path, required=True)
    args = parser.parse_args()
    payloads = corpus()
    with tempfile.TemporaryDirectory(prefix="transfer-payload-") as temp:
        root = Path(temp).resolve()
        reference = root / "reference"
        rust_reference(args.deps.resolve(), reference)
        # Split on newlines only: U+0085, U+2028 and U+2029 are payload characters.
        rust = subprocess.run([reference], input="\n".join(payloads) + "\n", capture_output=True, text=True,
                              check=True).stdout.split("\n")[:-1]
        if len(rust) != len(payloads):
            raise AssertionError("the Rust reference skipped a payload")
        (root / "src").mkdir()
        (root / "src/main.mkt").write_bytes((HERE / "driver.mkt").read_bytes())
        core = json.dumps(os.path.relpath(HERE.parents[1], root))
        (root / "Kamotsu.toml").write_text(
            '[package]\nname="transfer_payload_check"\nversion="0.1.0"\nedition="2027"\n'
            '[toolchain]\nmakoto="0.1.0"\n[capabilities]\nio=true\n[dependencies]\n'
            f'iroha_core={{path={core}}}\nnorito={{path={json.dumps(os.path.relpath(HERE.parents[2] / "norito", root))}}}\n')
        subprocess.run([args.kamotsu.resolve(), "--package", root, "build"], check=True)
        wire = bytearray()
        for payload in payloads:
            data = payload.encode()
            wire += len(data).to_bytes(4, "little") + data
        wire += b"\xff\xff\xff\xff"
        makoto = subprocess.run([root / "target/debug/transfer_payload_check"], input=bytes(wire),
                                capture_output=True, check=True).stdout.decode().splitlines()
        if len(makoto) != len(payloads):
            raise AssertionError(f"the Makoto driver answered {len(makoto)} of {len(payloads)} payloads")
        counts = {"accepted": 0, "decided": 0, "undecided": 0, "inadmissible": 0}
        for payload, expected, actual in zip(payloads, rust, makoto, strict=True):
            kind, _, rest = expected.partition("\t")
            if kind == "JSON" or rest.split("\t")[1] != "true":
                counts["inadmissible"] += 1
                if actual != "-":
                    raise AssertionError(f"decided a payload Rust does not admit: {payload!r}")
                continue
            if kind == "OK":
                counts["accepted"] += 1
                if actual != "-":
                    raise AssertionError(f"refused a payload Rust accepts: {payload!r}\n{actual}")
            elif actual == "-":
                counts["undecided"] += 1
            else:
                counts["decided"] += 1
                text = rest.split("\t")[2]
                written = bytes(int(b) for b in actual.split()).decode()
                if written != text:
                    raise AssertionError(f"text differs for {payload!r}\nRust:   {text}\nMakoto: {written}")
        print(f"{len(payloads)} payloads: {counts['decided']} Rust refusals written byte for byte, "
              f"{counts['accepted']} accepted tokens left undecided, {counts['undecided']} refusals left to "
              f"the peer's own refusal, {counts['inadmissible']} non-canonical payloads not decided.")


if __name__ == "__main__":
    main()
