# Ordinary mint and burn custody proofs

The four-validator harness saves `H.contract-keys.bare` alongside each complete World. This is the original compact `Vec<StatePath>` field of the signed resource-names response. The proof checks each distinct key, in canonical order, against `world.smart_contract_state` and requires the exact certified row count. A missing or duplicated key cannot hide a moderation, retail, fee, reserve or UID record.

The ordinary supply profile accepts an empty bond, game, escrow, VPN, SCCP route, privacy commitment, KAGEMUSHA wallet and staking custody configuration. The bond vault, game custody and stake reserve indexes derive from those canonical source records. The AMX participant cell must be empty. The complete authenticated Parameters original must omit the retained FX corridor and validation-fee registries. A populated custody configuration requires a separate implementation of its rules. Mint authorization, recipient account-local controls, issuer usage restrictions, holder authorization and supply arithmetic belong to the caller.

From a matching Rust Iroha checkout, run the comparison with a retained default-profile cut.

```sh
python3 "$IROHA_CORE/conformance/supply_custody/check.py" \
  --deps target/debug/deps --kamotsu "$KAMOTSU" \
  "$CAPTURE/2.world.nrt" "$CAPTURE/parameters.bare" "$CAPTURE/2.contract-keys.bare"
```

The Rust oracle encodes original and changed Worlds and recomputes each root. The checked-native Makoto driver accepts the ordinary cut and rejects funded custody, hidden or unsorted keys, live AMX, protected state namespaces and governed reserve parameters.
