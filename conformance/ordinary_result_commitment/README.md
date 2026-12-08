# Ordinary Global execution-result commitment

Makoto produces the exact preimage and the unmarked 32-byte result digest for a Global height with an inactive SCCP header, three ready consensus slots in the same epoch and no proposed beacon. The caller supplies the products of local execution and the complete post-execution World. The World root authenticates the retained schedule and the absent SCCP parameters cell. The result-bearing block must contain the same signed payload as the resultless proposal, and its complete ordered output rows must produce the supplied output root. The header commits the input root and its clock supplies the timestamp for X.

The 221-byte X begins with `SCCP/FINALITY/V1`, the network, height and timestamp. All remaining bytes are zero for the inactive case. The canonical framed body contains height, the ten ExecutionCommitment fields, the schedule, absent beacon and native-lane proof. The two successor slots carry their heights and compact chain parameters. The retained incumbent supplies their epoch, and the schedule must stay within its authorized window. The 256 native-lane siblings are stored as eight arrays of 32 hashes in leaf-to-root order. Makoto rehashes the exact framed lane write and checks its path against the ordinary writes root.

The outer R is SHA-256 over `iroha/sumeragi/result/v1`, X, and the marked Iroha digest of `iroha/sumeragi/result-body/v1` plus the complete framed body. The original certificate bytes appear only as comparison outputs in the differential. The driver constructs the three witness roots and native-lane sibling path from the original KVs through Makoto’s sparse tree. Rust independently opens each certified block, validates its Global result, re-encodes the preimage and computes R. Both sides agree byte for byte at heights 2 and 3, including the two complete 10,463-byte preimages.

The differential also compares altered event commitments and local parent roots, rejects mismatched wire and World inputs, checks short-buffer atomicity, and rejects a changed native-lane record or sibling. An authenticated World whose SCCP cell digest differs from the absent value is refused. Two other Rust World roots authenticate malformed three-slot schedules whose retry interval or maximum block size fails the stock chain-parameter validator.

Generate the corpus from the Rust checkout with the certified execution example, then run the differential from the Makoto checkout

```sh
cargo +1.99.1 run --offline -p iroha_core --features dev-tools,iroha-core-tests \
  --example makoto_certified_world_execution -- ../iroha-makoto/.toolchain/certified-world-execution

RUSTUP_TOOLCHAIN=1.99.1 MAKOTO_BLST_PREFIX="$PWD/.toolchain/host-libs/blst" \
  python3 libraries/iroha_core/conformance/ordinary_result_commitment/check.py \
    --deps .toolchain/rust-ivm/debug/deps --kamotsu .toolchain/target-observer/release/kamotsu \
    .toolchain/certified-world-execution
```

The scoped Saniwa goals establish that each bottom-up sibling selects a valid path byte and bit, and that the X plus body length lies within the 64 KiB protocol limit for every accepted body size.

```sh
ELAN_HOME="$PWD/.toolchain/elan" .toolchain/target-observer/release/kamotsu \
  --package libraries/iroha_core prove --item ordinary_result_commitment::right_branch
ELAN_HOME="$PWD/.toolchain/elan" .toolchain/target-observer/release/kamotsu \
  --package libraries/iroha_core prove --item ordinary_result_commitment::size_of_preimage
```
