# Ordinary transfer event commitments

The two certified examples supply original signed transactions, both asset definition originals, the governed fee schedule, and adjacent block times. The Makoto driver reconstructs every event in emission order and returns the typed Merkle root and count. Rust independently decodes the retained `Vec<EventBox>`, computes each `HashOf<EventBox>` over the bare compact encoding, and builds its ordered `MerkleTree`. The test checks that Rust reproduces the event commitment captured with each certified block.

At height 2, one applied transfer emits Removed, Added and Transferred, then its direct fee emits TotalQuantityChanged and Removed. Time is the sixth event. At height 3, an additional refused burn pays its fee from the rolled-back transaction's original balance. This adds two fee events before Time. At height 4 the transfer rolls back during fee settlement and is followed by an accepted ordinary Log. Each emits its two fee events, followed by Time. For a newly created recipient, Rust first emits Created with the new holding ID and zero quantity. Depleting the source holding or fee payer removes the stored row without producing a Deleted event.

The handler examples exercise a first deposit that depletes the source in a different fee currency, and a refused oversized burn whose direct fee empties the payer's holding. The test first checks the original handler-only commitment. It then appends the stock TimeEvent for the component's block timestamp of 2000 ms and an explicitly chosen parent at 1900 ms. These two expected block streams are reconstructed from handler evidence. Relative ordering, missing events, unsupported verdicts, incorrect local creation effects, a signature checked against a different network, incorrect asset identifiers, incomplete originals, and changed or regressing time have separate comparisons.

Generate the two corpora from the Rust checkout containing the Makoto reference examples:

```sh
cargo +1.99.1 run --offline -p iroha_core --features dev-tools,iroha-core-tests \
  --example makoto_certified_world_execution -- ../iroha-makoto/.toolchain/certified-world-execution
cargo +1.99.1 run --offline -p iroha_core --features dev-tools,iroha-core-tests \
  --example makoto_world_execution -- ../iroha-makoto/.toolchain/world-execution
```

From the Makoto node checkout, run

```sh
RUSTUP_TOOLCHAIN=1.99.1 MAKOTO_BLST_PREFIX="$PWD/.toolchain/host-libs/blst" \
  python3 libraries/iroha_core/conformance/ordinary_events/check.py \
    --deps .toolchain/rust-ivm/debug/deps --kamotsu .toolchain/target-observer/release/kamotsu \
    .toolchain/certified-world-execution --handlers .toolchain/world-execution
```

The two Saniwa obligations on `ordinary_events::interval_start` establish the correct origin of the clock interval and a representable unsigned duration for all pairs of u64 timestamps.

```sh
ELAN_HOME="$PWD/.toolchain/elan" .toolchain/target-observer/release/kamotsu \
  --package libraries/iroha_core prove --item ordinary_events::interval_start
```
