# Ordinary FASTPQ witness

Generate a signed genesis, a certified transfer at height two and its two certified mixed successors with the Rust example `makoto_certified_world_execution`. Run the differential from the Makoto node checkout.

```sh
python3 libraries/iroha_core/conformance/fastpq_source/check.py --fixtures /tmp/certified-world --kamotsu .toolchain/target-observer/release/kamotsu
```

The native driver rebuilds each source entry, its typed quantity-effect digest, the ordered transaction wire set and the complete source manifest written under the D7 witness key. It opens the asset incarnation and empty role table from the predecessor World. The lane incarnation comes from the original Nexus/AMX preimage bound to the signed genesis, and quantities come from the proposal, governed fee rates and opening balances. The height-three burn fails before balance changes. At height four the transfer fits the original balance and leaves too little to settle its fee. Rust discards that business overlay and retries the fee against the original holdings. An accepted Log follows it. The driver checks that a changed asset incarnation, inconsistent fee delta and incomplete invocation census are refused.

## Current single-source C10 burns

The current differential reuses the seven signed Rust World cases from the
[measured settlement check](../ordinary_results/README.md#current-measured-c10-results).
It authenticates the Global fee asset incarnation in the predecessor World
and derives the lane from the genesis AMX preimage. For these two-account
worlds the supply equals the sum of the two balances. The only retained
quantity effect in each case is a direct burn. This includes the paid Unit
OutOfGas and the missing alias grant, where business effects roll back.

The driver compares Rust's full source entry, effects vector, statement and
164-byte D7 witness value. The recorded corpus also includes the original
proposal with its signature and separate controller witness. A full-balance
debit with matching supply delta exercises the signed fee limit independently
of quantity conservation. The other controls include inconsistent balances,
incorrect payer, currency, source and network, a second effect, truncated
buffers, and changes to World root, lane, time or role projection.

Run from the Makoto node with a working `MAKOTO_BLST_PREFIX`.

```sh
python3 -B libraries/iroha_core/conformance/fastpq_source/current.py \
  --kamotsu .toolchain/target-observer/release/kamotsu
```

For fresh comparisons, add `--rust "$UNIT_DIR" "$BOOL_DIR" "$DENIED_DIR"`
using the same isolated exports as the measured settlement check. Add
`--regenerate` to record the corpus after a successful comparison.
