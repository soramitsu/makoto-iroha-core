//! Generate the compact Parameters original and its certified World fixture.
use iroha_crypto::{Hash, KeyPair, PrivateKey};
use iroha_data_model::{
    block::consensus::{RootFeeExemptions, RootFeePolicy},
    parameter::{CustomParameter, Parameters},
    prelude::{AccountId, AssetDefinitionId},
    sumeragi_finality::{
        WorldStateElementKindV1, WorldStateSnapshotEntryV1, WorldStateSnapshotV1,
        world_state_value_hash_v1,
    },
};
use std::{env, fs, path::PathBuf};

fn main() {
    let directory = PathBuf::from(env::args_os().nth(1).expect("fixture output directory"));
    let def: AssetDefinitionId = "6TEAJqbb8oEPmLncoNiMRbLEK6tw".parse().unwrap();
    let sk: PrivateKey = format!("802620{}", "01".repeat(32)).parse().unwrap();
    let kp = KeyPair::from_private_key(sk).unwrap();
    let acct = AccountId::new(kp.public_key().clone());
    let policy = RootFeePolicy {
        fee_asset_id: def.clone(),
        fee_sink_account_id: acct.clone(),
        sponsor_vault_custody_account_id: acct,
        successful_claim_fee_exempt_authorities: RootFeeExemptions::new(),
        base_fee: 1u32.into(),
        per_byte_fee: "0.1".parse().unwrap(),
        per_gas_unit_fee: "0.00005".parse().unwrap(),
        per_instruction_fee: "0.001".parse().unwrap(),
    };
    let mut set = Parameters::default();
    set.custom = [
        CustomParameter::new("aa".parse().unwrap(), "xyz"),
        policy.into_custom_parameter().unwrap(),
    ]
    .into_iter()
    .collect();
    let bare = norito::codec::encode_adaptive(&set);
    let hash = world_state_value_hash_v1(&set).unwrap();
    let snapshot = WorldStateSnapshotV1 {
        schema_hash: Hash::new("schema"),
        entries: vec![WorldStateSnapshotEntryV1 {
            field_id: "world.parameters".into(),
            kind: WorldStateElementKindV1::Cell,
            key_hash: None,
            value_hash: hash,
        }],
    };
    for (name, bytes) in [
        ("bare", bare),
        ("world", norito::encode_canonical(&snapshot).unwrap()),
        ("root", snapshot.root().unwrap().as_ref().to_vec()),
        ("schema", snapshot.schema_hash.as_ref().to_vec()),
        ("uuid", def.aid_bytes().to_vec()),
    ] {
        fs::write(directory.join(name), bytes).unwrap();
    }
}
