# Committed grant history

The two compressed files contain the exact executed H1 and H2 SignedBlockWire records from a disposable four-validator stock Rust network. At H2 a funded account registered a second Ed25519 account, gave it a direct permission to mint one asset and assigned it a newly registered burn role. The stored JSON records the complete typed Rust direct sets and role table, including Rust's stamped permission epochs.

Run `python3 check.py --kamotsu /path/to/kamotsu`. To regenerate the comparison from the original Rust types, add `--oracle /path/to/makoto_transfer_state` from the matching Iroha checkout. The test covers truncated blocks, candidate corruption and both cuts. The small driver uses fixed local workspaces. No validator configuration, identity seed or reader credential is included.
