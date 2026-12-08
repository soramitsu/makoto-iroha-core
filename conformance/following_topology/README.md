# Global opening at height three

`ordinary_topology::after_first` reads the local H2 block and result identities, the locally held CommitQC and the locally derived execution-result preimage. It verifies the QC using the authenticated H2 roster, opens the post-execution World under R, then authenticates both retained World cells. H2's result must carry the same incumbent epoch and the same H3 and H4 parameter records as the complete retained World. This path covers ordinary inactive SCCP with no boundary or beacon, generation zero, and three ready slots under one authority.

The height-three demotion window is empty. The rotation starts at the third zero-based permutation slot. A parent CommitQC may have any view. Its original signer bitmap starts H3 in stage one exactly when at least one signer belonged to Set B at that parent view. Stage zero permits Set A to vote and stage one permits the complete roster. The incoming view-zero proposal must have no justify TC and must attach a valid H2 CommitQC for the locally committed block and R. Its quorum and view may independently differ from the local QC. `parent_attachment` verifies the incoming QC and returns the attachment digest for the proposal signature.

The stock harness uses the native topology, `initial_stage`, `form_qc`, `Verifier`, `CertifiedResultV1` and exact fixture committee. Twenty comparisons exercise both starting stages, alternate valid signer sets and views, `u64::MAX` view, exact attachment digests, incorrect or missing certificates, a present justify, and inaccurate World, schedule and R inputs. Two separately signed result originals contain individually valid future schedules that differ from the retained World at H3 or H4. Both comparisons refuse at the cross-check.

```sh
RUSTUP_TOOLCHAIN=1.99.1 MAKOTO_BLST_PREFIX="$PWD/.toolchain/host-libs/blst" \
  python3 libraries/iroha_core/conformance/following_topology/check.py \
  --deps .toolchain/rust-ivm/debug/deps --kamotsu .toolchain/target-observer/release/kamotsu \
  .toolchain/certified-world-execution
```

The general retained-history comparison also checks 54 view/height edge cases of the empty-window rotation and 300 stock demotion decisions. It supplies committed skipped lists with tied and repeated seats across windows of 1, 2, 4, 128 and u64::MAX. For each window, the two implementations agree on the demoted mask, elected leader, Set A and ordered skipped list, including the immediate-predecessor lag and the last representable height and view.
