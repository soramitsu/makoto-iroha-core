# World commitment and block execution

`compare.py` checks two things against the captured Rust evidence under the Rust
checkout's `dist/makoto-*` directories. Neither takes a World root as input.

1. `roots`: for every `H.world.nrt` snapshot, `world_snapshot::commitment` sums the
   LtHash element of every row and the driver prints the resulting root. The script
   compares it with each Rust root the capture records: the certified execution result
   in `H.wire` (its result digest is recomputed and checked against Rust's), the Rust
   World export (`rust-worlds.json`), the finality or cut records and any `H.root` file.
2. `execute`: from the opening cut alone, `ledger_exec` authenticates the opening
   originals (accounts, asset definitions, balances, `Parameters` and the consensus
   schedule) against the opening snapshot, then applies each later block. The driver
   rebuilds the resultless proposal from the signed wire and zeroes the original, so the
   executed wire's result and certificate are never read. For every block the script
   compares the successor root with the Rust roots, the ordered transaction outcomes
   with the decisions in the certified result, and the holdings and supplies with
   `rust-effects.json`.

```sh
python3 -B compare.py --kamotsu "$KAMOTSU" --evidence /path/to/iroha/dist \
    --report report.txt --execute
```

`--execute` with no names runs the supported captures listed in `EXECUTED`. The plan
that `compare.py` writes for the driver is `LEX1`, the 32-byte genesis hash, the chain
discriminant (u32), the opening height (u64), the account keys, the original asset
definitions, the opening holdings as decimal text, the `Parameters` original, the
opening executed wire (source of the original schedule), the opening World snapshot and
the later executed wires; counts are one byte and blobs carry a u32 length. The supported execution profile is Global
transparent numeric assets with owner or holder authority, mint and burn under a direct
permission or a held role (the plan carries the opening `H.permissions-KEY.bare` sets and
`H.roles.bare` table, which `authenticate` proves), ordinary transaction fees
paid in a Global fee asset and whole-transaction rollback, up to 16 accounts and 4
definitions, in blocks that change neither `Parameters` nor the validator epoch. Any
other instruction, authority or boundary refuses the block instead of guessing. One gap
remains inside the profile: selected accounts are proven present but their metadata is
not read, so account-level transfer controls and holding limits are not checked.

After the positive runs, two negative cases use the delegated capture: a direct
permission set with one altered byte must fail authentication, and a plan without the
role table must execute the direct-grant mint and then refuse the role-authorized burn.
