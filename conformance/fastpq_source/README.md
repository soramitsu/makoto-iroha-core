# Ordinary FASTPQ witness

Generate a signed genesis, a certified transfer at height two and its certified mixed successor with the Rust example `makoto_certified_world_execution`. Run the differential from the Makoto node checkout.

```sh
python3 libraries/iroha_core/conformance/fastpq_source/check.py --fixtures /tmp/certified-world --kamotsu .toolchain/target-observer/release/kamotsu
```

The native driver rebuilds each source entry, its typed quantity-effect digest, the ordered transaction wire set and the complete source manifest written under the D7 witness key. It opens the asset incarnation and empty role table from the predecessor World. The lane incarnation comes from the original Nexus/AMX preimage bound to the signed genesis, and quantities come from the proposal, governed fee rates and opening balances. The rejected burn discards its business effects and retains its fee. The driver checks that a changed asset incarnation, inconsistent fee delta and incomplete invocation census are refused.
