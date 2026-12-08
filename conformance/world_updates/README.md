# World snapshot update comparison

The Rust reference decodes the complete predecessor using `WorldStateSnapshotV1::decode_bounded_canonical`, checks its root and schema, applies the requested edits to individual hash rows, canonically sorts and re-encodes the whole successor, and computes its stock `WorldStateSnapshotV1::root`. The checked Makoto driver receives the same predecessor, selected before and after slots, and compares its result to Rust byte for byte.

The vectors use the pinned Ironwood schema and stock semantic hashes of small numeric fixtures as opaque row hashes. They cover empty batches, unchanged and replaced singletons, insertion into an empty table, removal of the final row, edits in reversed order, touches of the same key in separate tables and the 512-pair boundary. Rejected inputs cover wrong or missing originals, conflicting kinds, duplicate positions, changed untouched data, noncanonical snapshots, wrong root or schema, and an oversized batch. The row-level fixture exercises World commitments independently of transaction execution.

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
