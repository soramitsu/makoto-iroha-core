"""Compare generic VerifyProof State claims with the original native Rust records."""
import json
import subprocess
from pathlib import Path
HERE = Path(__file__).resolve().parent

def rust_reference(library, output):
    deps = library.parent
    fingerprints = deps.parent / '.fingerprint'
    record = json.loads((fingerprints / library.stem.removeprefix('lib') / 'lib-iroha_core_zk.json').read_bytes())
    args = ['rustc', '--edition=2024', '-L', f'dependency={deps}', '--extern', f'iroha_core_zk={library}']
    for _, crate, _, stamp in record['deps']:
        if crate in ('iroha_data_model', 'iroha_crypto', 'norito'):
            signature = stamp.to_bytes(8, 'little').hex()
            f = next((p for p in fingerprints.glob(f'*/lib-{crate}') if p.read_text().strip() == signature))
            args.extend(['--extern', f"{crate}={deps / ('lib' + f.parent.name + '.rlib')}"])
    subprocess.run([*args, HERE / 'reference.rs', '-o', output], check=True)
    return output

def inspect(native, directory):
    passed = 0
    ctl = directory / 'control'
    key = directory / 'key-hash'

    def fields(encoded):
        at = 0
        out = []
        while at < len(encoded):
            n = shift = 0
            while True:
                v = encoded[at]
                at += 1
                n |= (v & 127) << shift
                if v < 128:
                    break
                shift += 7
            assert n <= len(encoded) - at
            out.append(encoded[at:at + n])
            at += n
        return out

    def compact_length(n):
        b = bytearray()
        while n >= 128:
            b.append(128 + (n & 127))
            n >>= 7
        return bytes(b + bytes([n]))

    def wrap(parts):
        return b''.join((compact_length(len(v)) + v for v in parts))

    def save(name, data):
        (directory / name).write_bytes(data)
        return name

    def load(name):
        return (directory / name).read_bytes()
    key.write_bytes(fields(load('key-record'))[7])

    def run(expect, mode=0, height=4, source='instruction', rows='rows', world='prior', root='prior.root', kh='key-hash'):
        nonlocal passed
        ctl.write_bytes(bytes([mode, height]))
        cmd = [native, ctl, *[directory / n for n in (source, rows, world, root, kh)]]
        proc = subprocess.run(cmd, capture_output=True, timeout=90)
        assert proc.returncode == expect, (expect, mode, height, source, rows, world, proc.returncode, proc.stdout, proc.stderr[-300:])
        if mode == 0 and expect == 0:
            assert proc.stdout.splitlines() == [b'38182', b'196608']
        passed += 1
    run(0)
    run(0, source='instruction-flags')
    for h in [3, 10]:
        run(0, height=h)
    for h in [0, 2, 11]:
        run(5, height=h)
    run(0, rows='two.rows', world='two.world', root='two.root')
    run(0, rows='portable-metadata.rows', world='portable-metadata.world', root='portable-metadata.root')
    invalid_records = (
        'curve', 'namespace', 'owner', 'gas-label', 'metadata-uri', 'bytes-uri',
        'interval', 'zero-schema', 'ambiguous', 'proposed', 'withdrawn', 'gas',
        'absent-key', 'key-hash', 'not-active',
    )
    for r in invalid_records:
        run(5, rows=r + '.rows', world=r + '.world', root=r + '.root')
    run(5, rows='rows', world='two.world', root='two.root')
    run(5, rows='two.rows', world='prior', root='prior.root')
    two = load('two.rows')
    entries = fields(two[8:])
    assert len(entries) == 2 and int.from_bytes(two[:8], 'little') == 2
    for label, parts in (('dup', [entries[0], entries[0]]), ('reordered', entries[::-1])):
        run(5, rows=save(label, two[:8] + wrap(parts)), world='two.world', root='two.root')
    run(5, world='after', root='after.root')
    run(5, world='prior', root='after.root')
    changed = bytearray(load('key-record'))
    changed[-1] ^= 1
    run(5, rows=save('sub-record', 1 .to_bytes(8, 'little') + wrap([wrap([load('id'), changed])])))
    core = fields(fields(load('instruction-flags'))[0])
    assert len(core) == 5
    for label, idx, mutated in (('wrong-envelope-digest', 4, core[4][:-1] + bytes([core[4][-1] ^ 2])), ('zero-key-hint', 3, b'\x01@' + b'\x01\x00' * 32), ('mismatched-backend', 0, b'\x05other'), ('bad-key-id', 2, wrap([core[0], b'\x08invalid!'])), ('empty-carrier', 1, wrap([core[0], bytes(8)]))):
        t = list(core)
        t[idx] = mutated
        run(4, source=save(label, wrap([wrap(t)])))
    run(4, source=save('surplus', load('instruction') + b'\x00'))
    for status, record, world, root in ((1, 'receipt', 'after', 'after.root'), (2, 'rejected', 'rejected.world', 'rejected.root')):
        run(0, mode=status, rows=record, world=world, root=root)
        run(6, mode=3 - status, rows=record, world=world, root=root)
        run(6, mode=status, height=5, rows=record, world=world, root=root)
        run(6, mode=status, rows=record, world='prior', root='prior.root')
        run(6, mode=status, rows=record, world=world, root='prior.root')
        bad = save('sub-commit', bytes.fromhex('01' * 32))
        run(6, mode=status, rows=record, world=world, root=root, kh=bad)
        actual = fields(load(record))
        actual[1] = b'\x00'
        run(6, mode=status, rows=save('no-key', wrap(actual)), world=world, root=root)
    print(f'Matched {passed} generic VerifyProof registry and retained-receipt checks with complete Rust State roots and typed originals.')
if __name__ == '__main__':
    import argparse
    import tempfile
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('kamotsu', 'iroha-core-zk-rlib', 'stock-fixtures', 'world'):
        p.add_argument('--' + name, type=lambda v: Path(v).resolve(), required=True)
    args = p.parse_args()
    subprocess.run([args.kamotsu, '--package', HERE, 'build'], check=True)
    with tempfile.TemporaryDirectory() as td:
        path = Path(td)
        oracle = rust_reference(args.iroha_core_zk_rlib, path / 'reference')
        subprocess.run([oracle, path / 'originals', args.stock_fixtures, args.world], check=True)
        inspect(HERE / 'target/debug/registry_vectors', path / 'originals')
