# Generic VerifyProof registry and receipt evidence

`proof_registry::read` takes the authenticated bare body of Rust’s typed `isi::zk::VerifyProof`. It returns spans for the exact backend label, proof bytes and registered key ID, the SHA-256 domain-separated proof hash, the World key for the typed `ProofId`, and the optional caller-supplied key hint. It checks the optional envelope hash against the marked BLAKE2b hash of the original proof bytes. The bounded native projection supports the PIPA-R family and named PIPA-R circuits. Like the generic stock instruction, this projection accepts a structurally valid inline lane-privacy witness and exposes its original span. The consumer that checks a lane-specific transaction attachment owns membership verification.

`proof_registry::select` authenticates the complete registered-key table at an independently trusted predecessor World root. Supply the original `Vec<(VerifyingKeyId,VerifyingKeyRecord)>` in strictly ascending World key-hash order. Membership of every original, uniqueness and the certified table count together prove completeness. The stock circuit/version index is derived from this table. Selection rejects a second matching circuit/version, an inactive registration, an invalid namespace, owner, URI, Vesta curve, gas schedule or key, a different registered backend or key commitment, and a proof ID already recorded at this cut. It returns the public circuit and key spans, schema commitment, key commitment and configured per-key size. Caller-supplied VK metadata does not replace the registry’s binding. The native bounds are 510 entries, a 16 MiB registry and a 16 MiB instruction.

`proof_registry::receipt` checks the complete canonical successor ProofRecord for the selected generic instruction, exact height, registered-key identity, selected key hash, and independently verified outcome. A rejected proof has its own stock status. Supply authenticated predecessor and successor cuts for the same Global execution and the actual verification height. A complete execution check separately binds envelope metadata to the returned record, verifies the original cryptographic proof and applies the active proof-size and work limits. Block-level proof history retention can remove a record; this helper confirms a row that the certified successor actually retains.

The comparison materializes typed Rust keys, proof attachments and both receipt statuses against a public World baseline. It recalculates the full original State root for each alternate configuration, including a nonunique circuit/version inverse, unpublished key material, the Vesta curve, namespace, owner, gas schedule, both content URIs, schema commitment, activation and withdrawal. All cases use the original stock proof and key from the published `iroha_core_zk` fixtures.

```sh
python3 conformance/proof_registry/compare.py \
  --kamotsu "$(command -v kamotsu)" \
  --iroha-core-zk-rlib /path/to/iroha/target/debug/deps/libiroha_core_zk-HASH.rlib \
  --stock-fixtures ../iroha_core_zk/conformance/envelope/fixtures \
  --world /path/to/retained/2.world.nrt
```
