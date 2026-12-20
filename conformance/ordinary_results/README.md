# Ordinary input and output commitments

The reference decodes the original certified blocks at heights 2 through 4, hashes the network entrypoints and full typed outputs, and compares its Merkle roots with the certificate export. It re-encodes each input, Network output and V2 Nexus fee receipt, validates the fee against the input and height, and rejects the same receipt at the next height. The Makoto driver receives the resultless proposal, parent Parameters, execution height and local verdicts. It uses the exported receipt and output bytes only for comparison.

A signed entry's original encoding includes the signature. Its typed identity hashes the External variant tag and length-prefixed bare transaction payload. Each output leaf hashes the complete compact Network variant including its u32 input index. For an applied Global transfer, the outcome contains an empty successful trigger list. The refused burn and the transfer rolled back during fee settlement use the typed Validation, InstructionFailed, InvariantViolation reason with the text `insufficient fee custody balance`. Each invocation, including the accepted ordinary Log, settles a positive fee, including its version, typed source, Global dataspace and lane, execution height, payer, currency, amount, Burn settlement and metering schedule. Rust charges gas of 180 for the transfer and 150 for the burn in these executions.

The 80 comparisons cover complete originals and commitments at all three heights, wrong input identity, changed input bytes and receipts, incomplete outputs, changed source indices, reversed tree leaves, changed fee schedules, zero fees, invalid fee asset, insufficient fee allowance, a different network, changed height, unsupported verdicts and partial output buffers. Rust constructs the changed-index output from its typed model. The Saniwa obligations on `ordinary_results::publish` cover the copy bounds, arithmetic, loop termination and preservation of the caller's buffer on refusal.

With the Rust reference checkout containing the Makoto certified execution example, generate the corpus with

```sh
cargo +1.99.1 run --offline -p iroha_core --features dev-tools,iroha-core-tests \
  --example makoto_certified_world_execution -- ../iroha-makoto/.toolchain/certified-world-execution
```

From the Makoto node checkout, run

```sh
RUSTUP_TOOLCHAIN=1.99.1 MAKOTO_BLST_PREFIX="$PWD/.toolchain/host-libs/blst" \
  python3 libraries/iroha_core/conformance/ordinary_results/check.py \
    --deps .toolchain/rust-ivm/debug/deps --kamotsu .toolchain/target-observer/release/kamotsu \
    .toolchain/certified-world-execution
ELAN_HOME="$PWD/.toolchain/elan" .toolchain/target-observer/release/kamotsu \
  --package libraries/iroha_core prove --item ordinary_results::publish
```

## Current measured C10 results

`current.py` checks seven original signed proposals using a1fce15b31 IVM images.
Unit deploys at height 2 and succeeds at height 3. Height 4 is a paid
OutOfGas fault at PC 36. Bool deploys and runs with both values. An independent
network denies the Unit deployment at the final alias instruction. Gas comes
from the measured execution and the fee policy comes from the opening Parameters.
The check compares each original input, receipt and output byte for byte and
checks both typed hashes and both single-leaf roots. It also checks that a
short output buffer, wrong height, changed network, inconsistent verdict,
wrong measured source, excessive gas, wrong fee asset or truncated block
leave the destination untouched.

Run from the node checkout with a working `MAKOTO_BLST_PREFIX`.

```sh
python3 -B libraries/iroha_core/conformance/ordinary_results/current.py \
  --kamotsu .toolchain/target-observer/release/kamotsu
```

The offline corpus uses the signed World export from
`makoto_certified_world_execution`. Follow the node's
`tools/check_current_contract.py` instructions for the isolated example
driver at 431517d743 plus `tools/current_contract.patch`. Supply the Unit and
Bool images from the corresponding `ivm_artifact_admission` executable
fixtures. The three export directories must be distinct.

```sh
C10_SIGNED_IMAGE="$UNIT" "$DRIVER" "$UNIT_DIR" --contract-state
C10_BOOL_IMAGE="$BOOL" "$DRIVER" "$BOOL_DIR" --contract-state
C10_SIGNED_IMAGE="$UNIT" "$DRIVER" "$DENIED_DIR" --contract-no-grant
python3 -B libraries/iroha_core/conformance/ordinary_results/current.py \
  --kamotsu .toolchain/target-observer/release/kamotsu \
  --rust "$UNIT_DIR" "$BOOL_DIR" "$DENIED_DIR" --regenerate
```

Without `--regenerate`, `--rust` requires the captures to match the
recorded data. The script only replaces the fixture after all comparisons
succeed.
