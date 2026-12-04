//! Emit the named, typed compiled ZK defaults and independently computed Rust policy digests.
use iroha_core::state::{
    compute_zk_consensus_policy_hash, default_genesis_confidential_policy_hash, default_zk_config,
    sccp_genesis_policy_hash_v1,
};
fn main() {
    let zk_config = default_zk_config();
    let sccp = zk_config.sccp;
    println!("u32|max_verify_batch|{}", zk_config.max_verify_batch);
    println!("bool|pipa_r.enabled|{}", zk_config.pipa_r.enabled);
    println!(
        "usize|pipa_r.max_envelope_bytes|{}",
        zk_config.pipa_r.max_envelope_bytes
    );
    println!(
        "usize|pipa_r.max_proof_bytes|{}",
        zk_config.pipa_r.max_proof_bytes
    );
    println!("bool|stark.enabled|{}", zk_config.stark.enabled);
    println!(
        "usize|stark.max_envelope_bytes|{}",
        zk_config.stark.max_envelope_bytes
    );
    println!(
        "usize|stark.max_proof_bytes|{}",
        zk_config.stark.max_proof_bytes
    );
    println!(
        "u32|sccp.max_proofs_per_transaction|{}",
        sccp.max_proofs_per_transaction.get()
    );
    println!(
        "u32|sccp.max_proofs_per_block|{}",
        sccp.max_proofs_per_block.get()
    );
    println!(
        "u64|sccp.max_proof_bytes_per_proof|{}",
        sccp.max_proof_bytes_per_proof.get()
    );
    println!(
        "u64|sccp.max_proof_bytes_per_transaction|{}",
        sccp.max_proof_bytes_per_transaction.get()
    );
    println!(
        "u64|sccp.max_proof_bytes_per_block|{}",
        sccp.max_proof_bytes_per_block.get()
    );
    println!(
        "u32|sccp.max_native_headers_per_transaction|{}",
        sccp.max_native_headers_per_transaction.get()
    );
    println!(
        "u32|sccp.max_native_headers_per_block|{}",
        sccp.max_native_headers_per_block.get()
    );
    println!(
        "u32|sccp.max_ethereum_light_client_updates_per_transaction|{}",
        sccp.max_ethereum_light_client_updates_per_transaction.get()
    );
    println!(
        "u32|sccp.max_ethereum_light_client_updates_per_block|{}",
        sccp.max_ethereum_light_client_updates_per_block.get()
    );
    println!(
        "u64|sccp.max_native_header_bytes_per_transaction|{}",
        sccp.max_native_header_bytes_per_transaction.get()
    );
    println!(
        "u64|sccp.max_native_header_bytes_per_block|{}",
        sccp.max_native_header_bytes_per_block.get()
    );
    println!(
        "u32|sccp.max_ed25519_signature_checks_per_transaction|{}",
        sccp.max_ed25519_signature_checks_per_transaction.get()
    );
    println!(
        "u32|sccp.max_ed25519_signature_checks_per_block|{}",
        sccp.max_ed25519_signature_checks_per_block.get()
    );
    println!(
        "u32|sccp.max_bls_vote_attestations_per_transaction|{}",
        sccp.max_bls_vote_attestations_per_transaction.get()
    );
    println!(
        "u32|sccp.max_bls_vote_attestations_per_block|{}",
        sccp.max_bls_vote_attestations_per_block.get()
    );
    println!("usize|ballot_history_cap|{}", zk_config.ballot_history_cap);
    println!(
        "usize|preverify_max_bytes|{}",
        zk_config.preverify_max_bytes
    );
    println!(
        "u64|preverify_budget_bytes|{}",
        zk_config.preverify_budget_bytes
    );
    println!("usize|proof_history_cap|{}", zk_config.proof_history_cap);
    println!(
        "u64|proof_retention_grace_blocks|{}",
        zk_config.proof_retention_grace_blocks
    );
    println!("usize|proof_prune_batch|{}", zk_config.proof_prune_batch);
    println!(
        "u64|bridge_proof_max_range_len|{}",
        zk_config.bridge_proof_max_range_len
    );
    println!(
        "u64|bridge_proof_max_past_age_blocks|{}",
        zk_config.bridge_proof_max_past_age_blocks
    );
    println!(
        "u64|bridge_proof_max_future_drift_blocks|{}",
        zk_config.bridge_proof_max_future_drift_blocks
    );
    println!(
        "option_u32|poseidon_params_id|{:?}",
        zk_config.poseidon_params_id
    );
    println!(
        "option_u32|pedersen_params_id|{:?}",
        zk_config.pedersen_params_id
    );
    println!(
        "option_vk_ref|kaigi_authorization_vk|{:?}",
        zk_config.kaigi_authorization_vk.as_ref()
    );
    println!(
        "option_vk_ref|kaigi_usage_vk|{:?}",
        zk_config.kaigi_usage_vk.as_ref()
    );
    println!(
        "u32|max_proof_size_bytes|{}",
        zk_config.max_proof_size_bytes
    );
    println!(
        "u32|max_nullifiers_per_tx|{}",
        zk_config.max_nullifiers_per_tx
    );
    println!(
        "u32|max_commitments_per_tx|{}",
        zk_config.max_commitments_per_tx
    );
    println!(
        "u32|max_confidential_ops_per_block|{}",
        zk_config.max_confidential_ops_per_block
    );
    println!(
        "u64|max_anchor_age_blocks|{}",
        zk_config.max_anchor_age_blocks
    );
    println!(
        "u64|max_proof_bytes_block|{}",
        zk_config.max_proof_bytes_block
    );
    println!(
        "u32|max_verify_calls_per_tx|{}",
        zk_config.max_verify_calls_per_tx
    );
    println!(
        "u32|max_verify_calls_per_block|{}",
        zk_config.max_verify_calls_per_block
    );
    println!("u32|max_public_inputs|{}", zk_config.max_public_inputs);
    println!("u64|reorg_depth_bound|{}", zk_config.reorg_depth_bound);
    println!(
        "u64|policy_transition_delay_blocks|{}",
        zk_config.policy_transition_delay_blocks
    );
    println!(
        "u64|policy_transition_window_blocks|{}",
        zk_config.policy_transition_window_blocks
    );
    println!(
        "u32|policy_transition_max_per_height|{}",
        zk_config.policy_transition_max_per_height.get()
    );
    println!(
        "usize|tree_roots_history_len|{}",
        zk_config.tree_roots_history_len.get()
    );
    println!(
        "u64|tree_frontier_checkpoint_interval|{}",
        zk_config.tree_frontier_checkpoint_interval
    );
    println!(
        "u32|registry_max_vk_entries|{}",
        zk_config.registry_max_vk_entries
    );
    println!(
        "u32|registry_max_params_entries|{}",
        zk_config.registry_max_params_entries
    );
    println!(
        "u32|registry_max_delta_per_block|{}",
        zk_config.registry_max_delta_per_block
    );
    println!("u64|gas.proof_base|{}", zk_config.gas.proof_base);
    println!(
        "u64|gas.per_public_input|{}",
        zk_config.gas.per_public_input
    );
    println!("u64|gas.per_proof_byte|{}", zk_config.gas.per_proof_byte);
    println!("u64|gas.per_nullifier|{}", zk_config.gas.per_nullifier);
    println!("u64|gas.per_commitment|{}", zk_config.gas.per_commitment);
    let swapped = iroha_core::state::combine_zk_and_sccp_policy_hashes(
        sccp_genesis_policy_hash_v1(),
        compute_zk_consensus_policy_hash(&zk_config),
    );
    for (name, hash) in [
        ("swapped", swapped),
        ("zk", compute_zk_consensus_policy_hash(&zk_config)),
        ("sccp", sccp_genesis_policy_hash_v1()),
        ("confidential", default_genesis_confidential_policy_hash()),
    ] {
        print!("hash|{name}|");
        for byte in hash {
            print!("{byte:02x}");
        }
        println!();
    }
}
