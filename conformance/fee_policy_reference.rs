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
        policy.clone().into_custom_parameter().unwrap(),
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
    contexts(&directory, &policy);
}

fn contexts(out: &std::path::Path, policy: &RootFeePolicy) {
    use iroha_data_model::{account::address::ChainDiscriminantGuard, prelude::Json};
    const CANDIDATES: [u16; 6] = [0, 42, 369, 753, 754, u16::MAX];
    let mut cases = String::new();
    for (index, selected) in CANDIDATES.into_iter().map(Some).chain([None]).enumerate() {
        let mut parameters = Parameters::default();
        let row = {
            let _guard = ChainDiscriminantGuard::enter(selected.unwrap_or(753));
            let normalized = policy.clone().into_custom_parameter().unwrap();
            if selected.is_some() {
                normalized
            } else {
                let mixed = normalized.payload().get().replacen("sora", "test", 1);
                CustomParameter::new(
                    RootFeePolicy::parameter_id(),
                    mixed.parse::<Json>().unwrap(),
                )
            }
        };
        parameters.custom = [row].into_iter().collect();
        let matches: Vec<_> = CANDIDATES
            .into_iter()
            .filter(|candidate| {
                let _guard = ChainDiscriminantGuard::enter(*candidate);
                RootFeePolicy::from_parameters(&parameters).is_ok_and(|p| p.is_some())
            })
            .collect();
        assert_eq!(matches, selected.into_iter().collect::<Vec<_>>());
        let name = format!("context-{index}.bare");
        fs::write(out.join(&name), norito::codec::encode_adaptive(&parameters)).unwrap();
        let expected = matches
            .first()
            .map_or_else(|| "none".to_owned(), u16::to_string);
        cases.push_str(&format!("{name}\t{expected}\n"));
    }
    fs::write(out.join("contexts.tsv"), cases).unwrap();
}
