# Delegated supply authority

The initial executor can authorize mint or burn through a signer's direct permissions or an assigned role. The Makoto verifier hashes the entire original direct set, or the original Role including its grant epochs. For a role it also requires the exact certified assignment of that role to the signer. A caller separately checks the initial executor, account registration, the asset's Global balance policy and custody rules.

The typed query original checks compare complete direct permission sets and all Role values with the certified World. An empty query result requires an absent direct row. The comparison also refuses a separately rooted World containing a stored empty set. The bounded full-role comparison accepts up to 511 distinct original roles with matching table cardinality. The replay accepts encoded role IDs up to 1024 bytes.

Run from a Rust Iroha checkout with a canonical baseline World and a warm Rust target.

```sh
python3 "$IROHA_CORE/conformance/supply_authority/check.py" --deps target/debug/deps \
  --kamotsu "$KAMOTSU" "$CAPTURE/2.world.nrt"
```

The Rust reference recomputes a new root for each original direct grant, removal, surviving role, missing assignment and revoked role. Both short and multibyte-length role IDs are exercised.
