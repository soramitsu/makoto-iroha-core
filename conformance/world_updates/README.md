# World snapshot update comparison

The Rust reference decodes the complete predecessor using `WorldStateSnapshotV1::decode_bounded_canonical`, checks its root and schema, applies the requested edits to individual hash rows, canonically sorts and re-encodes the whole successor, and computes its stock `WorldStateSnapshotV1::root`. The checked Makoto driver receives the same predecessor, selected before and after slots, and compares its root and materialized snapshot bytes to Rust. Two continuation steps consume the exact bytes emitted by the preceding Makoto step.

The ledger-field vectors use the pinned Ironwood schema and stock semantic hashes of small numeric fixtures as opaque row hashes. They cover empty batches, unchanged and replaced singletons, insertion into an empty table, removal of the final row, edits in reversed order, touches of the same key in separate tables and the 512-pair boundary. Rejected inputs cover wrong or missing originals, conflicting kinds, duplicate positions, changed untouched data, noncanonical snapshots, wrong root or schema, and an oversized batch. A separate synthetic schema contains a 192-byte path to exercise both compact length prefixes. The row-level fixture exercises World commitments independently of transaction execution.

From the node checkout, with the Rust data model built in the matching reference checkout, run

```sh
RUSTUP_TOOLCHAIN=1.99.1 MAKOTO_BLST_PREFIX="$PWD/.toolchain/host-libs/blst" \
  python3 libraries/iroha_core/conformance/world_updates/check.py \
    --deps .toolchain/rust-ivm/debug/deps \
    --kamotsu .toolchain/target-observer/release/kamotsu
```

The formal contract on `world_snapshot::adjust_lane` states that adding a contribution computes the sum modulo 65536 and that adding back a removed contribution recovers the original 16-bit lane. Both cases cover all lane values. Replay its three generated obligations with

```sh
ELAN_HOME="$PWD/.toolchain/elan" .toolchain/target-observer/release/kamotsu \
  --package libraries/iroha_core prove --item world_snapshot::adjust_lane
```

The materializer has an explicit failure contract. On every refusal, both the output buffer and the caller's root retain their original contents. The checked copy helper also preserves its output on refusal and proves that every copied byte is within the source and destination bounds. Replay their obligations with

```sh
ELAN_HOME="$PWD/.toolchain/elan" .toolchain/target-observer/release/kamotsu \
  --package libraries/iroha_core prove --item world_snapshot::materialize
ELAN_HOME="$PWD/.toolchain/elan" .toolchain/target-observer/release/kamotsu \
  --package libraries/iroha_core prove --item world_snapshot::append_span
```

Six table-read cases query Rust snapshot entries at existing and absent positions. They also check that a different root, truncated World, cell selector, exact-value selector, or a table lookup on an existing singleton preserves the destination on refusal.
