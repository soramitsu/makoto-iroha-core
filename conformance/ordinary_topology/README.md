# Initial Global voting round

`ordinary_topology::initial` takes the locally authenticated Global instance and genesis checkpoint. It checks height one, the Iroha parent identity, and both `world.consensus_schedule` and `world.parameters` under the parent World root. It requires three consecutive ready slots starting at genesis, with the same generation-zero context and valid scheduled payload limits. Parent parameters supply clock drift. The second ready slot supplies block cadence and the maximum block size. The complete bare epoch determines its context hash, DA geometry, seed, canonical public keys, original BLS proofs and generation authorization.

At height two the committed-header demotion window is empty. The V1 committee digest hashes the counted canonical key list. The topology seed commits the Global instance, big-endian epoch number, complete epoch ID, leader seed and committee digest. Each draw hashes that seed and an eight-byte big-endian counter, reads the first eight digest bytes as a big-endian integer and removes one live slot. The leader is the permutation member at position two, and the first `q` positions of that rotation comprise voting Set A. `eligible` checks the resulting canonical roster index. The eight checked Saniwa obligations of `height_two_topology::remaining_slot` establish the division and conversion bounds, exact remainder and live-index bound for every draw.

The Rust oracle reads the original genesis and derives the Global instance using the signed scope and the fixture's chain label. It validates the complete height configuration and calls `iroha_sumeragi::Topology::compute` and `round(0)`. The retained-World cases compare every permutation position, Set A membership, the scheduled leader, every counted public-key byte, the full DA layout, selected chain limits and parent clock drift. They also check refusal of invalid retained originals. With the additional genuine proposal header the suite exercises 21 cases. The captured certified execution header declares proposer zero while the independently scheduled view-zero leader is seat two. The genuine proposal test supplies the separately exported Core header. Stock Rust and Makoto both identify its declared seat two as the scheduled leader.

Run from the node checkout with the Rust fixture dependencies already built.

```sh
RUSTUP_TOOLCHAIN=1.99.1 MAKOTO_BLST_PREFIX="$PWD/.toolchain/host-libs/blst" \
  python3 libraries/iroha_core/conformance/ordinary_topology/check.py \
  --deps .toolchain/rust-ivm/debug/deps --kamotsu .toolchain/target-observer/release/kamotsu \
  --fresh-header .toolchain/world-oracle-build/certified-fresh/fresh-proposal/core-header.nrt \
  .toolchain/certified-world-execution
```
