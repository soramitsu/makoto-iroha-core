# Global fee-asset supply

A four-validator reader can retain the complete opening and closing compact asset definitions from signed Torii queries and the certified closing World. The Rust reference subtracts the cumulative direct fees, checks the full closing query bytes, clears its projected alias as the Rust World verifier does and checks the actual closing table value. The native Makoto reader derives the opening amount and computes the same World key and value. Prefix the decimal change with `+` to mint that amount. Both operations compare the full reconstructed stored definition and the ordinary recipient AccountValue's canonical key and value with Rust.

From the Rust workspace, reproduce the height-2 through height-5 sender-bound observation with its cumulative direct burn of 0.05.

```sh
cuts=dist/makoto-issuer-sender-qualified-20261203
python3 ../makoto/libraries/iroha_core/conformance/fee_supply/check.py \
    --deps target/debug/deps --kamotsu "$KAMOTSU" \
    "$cuts/2.fee-definition-peer0.bare" 0.05 \
    --closing "$cuts/5.fee-definition-peer0.bare" --world "$cuts/5.world.nrt"
```
