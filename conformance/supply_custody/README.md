# Ordinary mint and burn custody proofs

The four-validator harness saves `H.contract-keys.bare` alongside each complete World. This is the original compact `Vec<StatePath>` field of the signed resource-names response. The proof checks each distinct key, in canonical order, against `world.smart_contract_state` and requires the exact certified row count. A missing or duplicated key cannot hide a moderation, retail, fee, reserve or UID record.

The ordinary supply profile accepts an empty bond, game, escrow, VPN, SCCP route, privacy commitment, KAGEMUSHA wallet and staking custody configuration. The bond vault, game custody and stake reserve indexes derive from those canonical source records. The AMX participant cell must be empty. The complete authenticated Parameters original must omit the retained FX corridor and validation-fee registries. A populated custody configuration requires a separate implementation of its rules. Mint authorization, recipient account-local controls, issuer usage restrictions, holder authorization and supply arithmetic belong to the caller.

On the supported root, the original `consensus_handshake_meta` specifies the Global root, Rust’s recommended RS16 availability layout and two canonical policy commitments. Its cadence may be any nonzero unsigned 64-bit value and both Permissioned and Npos modes are supported. The absence of `sumeragi_lane_policy` makes lane zero the only lane. The Global asset balance policy resolves the operation to the universal data space. The certified direct-home table must be empty so Rust’s definition home validation succeeds. The runtime selection cell must match the founded Rust release catalog. These checks also cover canonical proposals archived before execution route attachment. The proof can verify up to 497 contract-state keys.

Build the Rust `makoto_peer_checkpoint` example to provide the release catalog hash. From the same Rust checkout, run the comparison with a retained default-profile cut.

```sh
python3 "$IROHA_CORE/conformance/supply_custody/check.py" \
  --deps target/debug/deps --kamotsu "$KAMOTSU" \
  --checkpoint-exporter target/debug/examples/makoto_peer_checkpoint \
  "$CAPTURE/2.world.nrt" "$CAPTURE/parameters.bare" "$CAPTURE/2.contract-keys.bare"
```

The Rust oracle encodes original and changed Worlds and recomputes each root. The checked-native Makoto driver accepts the ordinary cut and rejects funded custody, hidden or unsorted keys, live AMX, protected state namespaces and governed reserve parameters.

For Rust `a1fce15b31`, generate the in-process `makoto_world_execution` fixtures and point `WORLD` to the resulting directory. Select the committed AccountId profile explicitly. Use the Rust compiler and dependency directory that built the matching data model.

```sh
python3 "$IROHA_CORE/conformance/supply_custody/check.py" \
  --current --deps target/debug/deps --kamotsu "$KAMOTSU" \
  "$WORLD/burn/opening.nrt" "$WORLD/burn/parameters.bare" "$WORLD/burn/contract-keys.bare"
```

The current check pins the founded runtime selection from that release. Supply `--checkpoint-exporter` to also compare that pin with the built exporter's runtime catalog. Both profiles check that every accepted World is refused by the other profile. Separate Rust cases recompute valid roots after changing only the schema or the selection. The `asset_rows` tests use the `burn` and `distinct_mint` snapshots to check exact default account, balance and absent holding claims.
