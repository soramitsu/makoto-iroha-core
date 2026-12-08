# Result-bearing ordinary block wire

At heights 2 through 4, stock Rust removes the certificate from a committed block and re-encodes its complete result-bearing wire. The reference checks those bytes against the original Worker capture and checks the resultless proposal separately. The Makoto driver assembles the result-bearing block from the original proposal, governed fee rates, local verdicts, a transfer transcript map and a complete authenticated predecessor World snapshot. The standalone test supplies Rust’s typed transcript map as a component input. A consuming executor must calculate that map from its transfer overlay.

At height 4 an insufficient-fee rollback and an ordinary Log produce two committed fragments and an empty transfer map. An unearned transfer group is rejected.

The output collection contains an indexed Network row for each input. Its cached Merkle tree serializes scheme 1 and the individual domain-separated leaf hashes. Both the applied transfer and the rolled-back burn commit one execution fragment, including the burn's settled fee. Each successful transaction containing transfers contributes one map entry keyed by its typed external input identity. Its ordered vector contains one single-delta transcript for each executed transfer, including transfers separated by mints and burns. Rolled-back transactions contribute no entry. A scratch index checks the sorted keys, consumes each entry once, and compares its vector length with the number of transfers in the original instructions. The caller supplies the derived balances, Poseidon binding, authority and SMT evidence inside the groups.

The two predecessor tables `world.space_directory_manifests` and `world.axt_handle_counters` must be empty. Stock Rust rebuilds its AXT policy from Space Directory manifests and permanent authorization counters. For the ordinary Global transfer and burn scope without AXT authority, the result carries zero policy version, empty bindings, no AXT envelopes and no authorization transitions. The assembler refuses authenticated nonempty examples of both tables. It preserves the original proposal signatures and payload, inserts the locally encoded result, omits the certificate and recomputes the exact Norito length and CRC64-XZ checksum before publishing any byte.

The differential compares all 2,250 and 3,748 bytes respectively. It also checks inconsistent transcript keys, missing or repeated groups and vector members, missing Poseidon or delta data, truncated or trailing input, wrong World/schema/network/height, unsupported verdicts, and short scratch and destination buffers. Rust re-encodes the altered typed maps, calculates fresh correct World roots for the nonempty AXT examples, and rejects an executed frame with a changed checksum.

Generate the two certified blocks from the Rust checkout containing the Makoto reference example

```sh
cargo +1.99.1 run --offline -p iroha_core --features dev-tools,iroha-core-tests \
  --example makoto_certified_world_execution -- ../iroha-makoto/.toolchain/certified-world-execution
```

Run the comparison and the copy-bound proof from the Makoto node checkout

```sh
RUSTUP_TOOLCHAIN=1.99.1 MAKOTO_BLST_PREFIX="$PWD/.toolchain/host-libs/blst" \
  python3 libraries/iroha_core/conformance/ordinary_executed_block/check.py \
    --deps .toolchain/rust-ivm/debug/deps --kamotsu .toolchain/target-observer/release/kamotsu \
    .toolchain/certified-world-execution
ELAN_HOME="$PWD/.toolchain/elan" .toolchain/target-observer/release/kamotsu \
  --package libraries/iroha_core prove --item ordinary_executed_block::copy
```

For another certified chain, pass one or more `--case <block-directory>` arguments to the same driver. It compiles the exact destination bounds from each stock block and checks both the full-length and one-byte-short buffers.
