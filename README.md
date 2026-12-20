# Iroha core primitives

The `kura` module decodes the compact V1 publication marker and resident
little-endian index records from a Rust Iroha 3 block store. Use
`block_wire` from `iroha_data_model` to consume the indexed bytes and
`extends_tip` to check the next header against the previous tip, the journal
and an independent genesis pin. Publish an observation only once its height
and hash match the marker. A zero height denotes an empty store.

The Iroha checkout has a running consumer in `makoto/iroha3_shadow`
and a Rust writer comparison. These functions do not open files, authenticate
consensus, execute transactions, restore checkpoints or write State.

## Asset balance execution

The [asset balance module](src/asset_balance.spec.mkt) computes the before-commit
balance changes for a positive transfer of an ordinary transparent asset.
`transfer` takes resolved source and destination balances, the quantity,
a flag for identical balance IDs, and the definition's allowed scale. A missing
destination starts at zero. It removes an exhausted source and checks liquidity
and precision even when both IDs designate the same balance. A failure returns
`None` before either record is published. A successful self-transfer returns
the restored balance in both result fields.

Callers provide the admitted accounts, authorized source, resolved balance
scope and active definition. Account admission, asset controls, reserved funds,
fees, events and complete State publication belong to the surrounding executor.

## Global fee-asset supply

The `fee_supply` module reads the opening total from an original transparent Global fee asset definition. Its World claim deducts cumulative direct burns, encodes the resulting canonical Quantity and includes all stored metadata in the value hash. As in the Rust World verifier, the stored alias field is empty. The live query projects the active alias from a separate binding table. [Supply conformance](conformance/fee_supply/README.md) checks the original and closing query bytes and the certified World value.

## Ordinary mint and burn custody

`supply_custody::verify` proves the predecessor World has no registered custody obligations for the ordinary public supply path. It authenticates the complete smart-contract key vector, the exact Parameters row, the native AMX cell and the cardinality of the protocol custody tables. Mint and burn callers separately verify the asset, authority and account. [Rust comparison and supported profile](conformance/supply_custody/README.md)

For the committed AccountId profile at Rust `a1fce15b31`, pair `supply_custody::verify_current` with `asset_rows::current_schema`, `current_default_account` and `current_balance_claim`. These functions bind the release's schema and runtime selection, derive the account key from the selected Ed25519 key and preserve the complete default account value. The historical functions retain the earlier runtime and embedded public key encoding. Select the profile from trusted configuration before verifying a snapshot.

The pure `grant_history` module constructs candidate originals for direct account permissions and the complete role table. It consumes one canonical executed block at its declared height and matches each network input to its applied or rejected result. It handles role registration, removal and permission changes, preserving surviving grant epochs and assigning the block height to new grants. Callers can restore a compact, strictly ordered original and resume with subsequent blocks. The batch reconstruction helper uses caller-owned buffers. Ordinary execution keeps a separate keyed original per role and indexes assignments in both directions. Each distinct stored token costs 64 plus twice its UTF-8 name and JSON lengths, up to 65,536 units per role. Each account can hold 64 roles. Initial normalizes registration seeds, while amendments retain the submitted spelling and epochs. The peer streams the ordered FASTPQ tuples and removal events. See [role admission](src/grant_history.spec.mkt). The final `supply_authority::roles_original` or `permissions_original` check proves the complete candidate against the certified World. For a change outside this instruction projection, the caller needs the exact typed original. [Interface](src/grant_history.spec.mkt)

## Certified opening balances

`world_snapshot::verify` authenticates a complete compact `WorldStateSnapshotV1` against a caller-pinned baseline schema and a certified post-execution World root. It checks the ordered field identities, native path hashes, every BLAKE3 derive-key element and the summed 1,024 LtHash lanes. Callers specify up to 512 exact value, membership, absence or table cardinality claims. A World snapshot contains all ledger row hashes and requires the same access controls as a complete ledger read.

`world_snapshot::updated_root` authenticates that same complete predecessor and takes up to 512 paired exact row claims. The result includes every unchanged row, updates table membership and binds a singleton replacement to its cell path. A failed predecessor or row check returns no successor root. The [Rust comparison](conformance/world_updates/README.md) rebuilds each complete expected snapshot using the stock data model.

`world_snapshot::materialize` also emits the complete canonical successor for the next height. The caller supplies each selected field-name preimage using `world_snapshot::field_name`. A sorted merge copies every unchanged record and re-encodes changed records. The library verifies the resulting frame against the independently calculated successor root before publishing its bytes and root.

`ordinary_events::root` derives the ordered event commitment for applied Global transfers and fee-paying overdraft burns from their signed inputs, local execution verdicts, holding creation flags, governed fee policy and unscoped definition originals. It returns the root and event count for comparison with certified execution. [Native event conformance](conformance/ordinary_events/README.md)

`asset_rows` builds those claims for Ed25519 accounts, global asset quantities and the selected native asset definition. See the [World verifier](src/world_snapshot.spec.mkt) and [asset claims](src/asset_rows.spec.mkt) for the public interfaces.

The [issuer policy module](src/issuer_policy.spec.mkt) reads the original definition's
compact metadata. A missing policy uses the Rust default. An explicit policy with an
empty subject map admits ordinary transfers when bindings are optional and denies
them when the issuer requires a binding. The caller authenticates the same original
definition against the certified World. For explicit entries, `subjects` checks each canonical I105 key against the trusted
network prefix and selected accounts. A neutral binding admits its named subject.
An unbound participant meets the issuer rule only when bindings are optional.
Bindings requiring alias, domain or data space evidence stop the projection.

`world_snapshot::cell` verifies the one exact value of a named singleton cell.
The [root fee policy module](src/root_fee_policy.spec.mkt) extracts the ordinary
transfer fee currency and four exact rates from the compact `Parameters` original.
It stages the full original’s hash under `world.parameters`. Verify this claim
against the predecessor World before using the schedule for a block. The Rust
comparison fixture includes another custom parameter so its mutation also
invalidates the cell proof.

## Use with Kamotsu

This [Makoto](https://github.com/soramitsu/makoto) source library uses the package name `iroha_core`. With a matching Kamotsu toolchain on your path, run these commands from a directory for sibling checkouts.

```sh
git clone https://github.com/soramitsu/makoto-blake2.git blake2
git clone https://github.com/soramitsu/makoto-blake3.git blake3
git clone https://github.com/soramitsu/makoto-blst.git blst
git clone https://github.com/soramitsu/makoto-byteorder.git byteorder
git clone https://github.com/soramitsu/makoto-bytes.git bytes
git clone https://github.com/soramitsu/makoto-curve25519-dalek.git curve25519_dalek
git clone https://github.com/soramitsu/makoto-ed25519-dalek.git ed25519_dalek
git clone https://github.com/soramitsu/makoto-ed25519.git ed25519
git clone https://github.com/soramitsu/makoto-hex.git hex
git clone https://github.com/soramitsu/makoto-iroha-crypto.git iroha_crypto
git clone https://github.com/soramitsu/makoto-iroha-data-model.git iroha_data_model
git clone https://github.com/soramitsu/makoto-iroha-model-base.git iroha_model_base
git clone https://github.com/soramitsu/makoto-iroha-primitives.git iroha_primitives
git clone https://github.com/soramitsu/makoto-num-bigint.git num_bigint
git clone https://github.com/soramitsu/makoto-iroha-sumeragi.git iroha_sumeragi
git clone https://github.com/soramitsu/makoto-iroha-version.git iroha_version
git clone https://github.com/soramitsu/makoto-bech32.git bech32
git clone https://github.com/soramitsu/makoto-keccak.git keccak
git clone https://github.com/soramitsu/makoto-norito.git norito
git clone https://github.com/soramitsu/makoto-sha2.git sha2
git clone https://github.com/soramitsu/makoto-sha3.git sha3
git clone https://github.com/soramitsu/makoto-simdutf8.git simdutf8
git clone https://github.com/soramitsu/makoto-iroha-core.git iroha_core
kamotsu --package iroha_core check
kamotsu --package iroha_core test
```

A sibling application can import the package from its `Kamotsu.toml`.

```toml
[dependencies]
iroha_core = { path = "../iroha_core" }
```

## License

[Apache License 2.0](LICENSE).

## Confidential release policy

`release_confidential::genesis` constructs the policy advertised by the first-release
observer handshake. It hashes the 58 named default ZK parameters in their stock order
and combines that hash with the four genesis SCCP light-client profiles. The module
exposes the separate ZK and SCCP commitments, their domain-bound combination, and the
compiled confidential rules version. The signed block header and a running World may
carry separately selected policies.

To compare the default rules, SCCP commitment, complete policy and changed input order
against a stock Rust build, run `conformance/release_policy/compare.py` from the Rust
workspace with `--rlib "$IROHA_CORE_RLIB" --kamotsu "$KAMOTSU"`.

## Registered proof evidence

The [generic VerifyProof comparison](conformance/proof_registry/README.md) verifies the complete predecessor key registry and a retained successor proof receipt in the certified World. The verifier independently consumes the original envelope and the selected registry key.

### Retained consensus schedule

`retained_schedule::advance` advances an authenticated three-ready-slot World schedule by one height within the same authorized epoch. The already scheduled records govern the first two successor slots. The live Sumeragi parameters govern the last slot, two heights after the executing block. Authority credentials, epoch context and every surrounding compact extent remain byte-identical for this transition. The function checks the computed height and network, the authorization interval, retry interval and payload limits. Boundary windows require the separate native election step.

The conformance driver compares both certified ordinary heights with stock Rust and exercises a validated schedule with three distinct payload limits. From the node checkout, pass the output directory of `makoto_certified_world_execution` to `python3 libraries/iroha_core/conformance/retained_schedule/check.py --kamotsu .toolchain/target-observer/release/kamotsu --fixtures DIR`.

## Deployed contract state

`contract_state_rows::read` derives a row in `world.smart_contract_state` from
the authenticated contract address hash and the exact logical StatePath.
It verifies the complete snapshot against the certified World root and returns
the content hash, including definitive absence. `open_value` authenticates the
original bare `Vec<u8>` and recovers its bounded payload. A present empty value
has an eight-byte original and a nonzero content commitment.

`conformance/contract_state_rows/compare.py` takes a Rust baseline World
snapshot, Kamotsu and matching Rust libraries. It checks scoped keys and roots
for two contract addresses, original stored bytes, damaged evidence and the
physical path length boundary. Run `kamotsu prove --item contract_state_rows::open_value`
to check the original-value range and arithmetic obligations.
