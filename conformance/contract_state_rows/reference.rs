//! Derive scoped rows from actual Rust ContractAddress, StatePath, Vec and World types.
use iroha_crypto::{Algorithm, Hash, KeyPair};
use iroha_data_model::{
    account::AccountId,
    smart_contract::ContractAddress,
    sumeragi_finality::{
        WorldStateElementKindV1, WorldStateSnapshotEntryV1, WorldStateSnapshotV1,
        world_state_value_hash_v1,
    },
};
use iroha_model_base::state_path::StatePath;
use std::io::{self, Write};
fn main() {
    let mut world = WorldStateSnapshotV1::decode_bounded_canonical(
        &std::fs::read(std::env::args_os().nth(1).unwrap()).unwrap(),
    )
    .unwrap();
    let authority = AccountId::new(
        KeyPair::from_seed(vec![19; 32], Algorithm::Ed25519)
            .into_parts()
            .0,
    );
    let network = "hash:0000000000000000000000000000000000000000000000000000000000000001#C50E"
        .parse()
        .unwrap();
    let scope = |nonce| {
        let address = ContractAddress::derive(&network, &authority, nonce, 0u64.into()).unwrap();
        Hash::new(address.to_string().as_bytes())
    };
    let path = |digest: Hash, logical: &str| -> Option<StatePath> {
        logical.parse::<StatePath>().ok()?;
        let lower = digest
            .as_ref()
            .iter()
            .map(|b| format!("{b:02x}"))
            .collect::<String>();
        format!("sc/{lower}/{logical}").parse().ok()
    };
    let present_scope = scope(71);
    let other_scope = scope(72);
    let fields = [
        ("balance", vec![3u8, 9]),
        ("empty", vec![]),
        ("預金", vec![17u8; 128]),
    ];
    for (text, v) in &fields {
        let key = path(present_scope, text).unwrap();
        world.entries.push(WorldStateSnapshotEntryV1 {
            field_id: "world.smart_contract_state".into(),
            kind: WorldStateElementKindV1::Table,
            key_hash: Some(world_state_value_hash_v1(&key).unwrap()),
            value_hash: world_state_value_hash_v1(v).unwrap(),
        });
    }
    world
        .entries
        .sort_by_key(|e| (e.field_id.clone(), e.kind, e.key_hash));
    let wire = norito::encode_canonical(&world).unwrap();
    let root = world.root().unwrap();
    let long = "a".repeat(16384 - 68);
    let over = "a".repeat(16384 - 67);
    let mut out = io::BufWriter::new(io::stdout().lock());
    out.write_all(&(wire.len() as u32).to_le_bytes()).unwrap();
    out.write_all(&wire).unwrap();
    for text in [
        "balance", "empty", "預金", "missing", "a/b", "e\u{301}", "", &long, &over,
    ] {
        for nonce in [present_scope, other_scope] {
            let key = path(nonce, text)
                .as_ref()
                .map(|k| world_state_value_hash_v1(k).unwrap());
            let entry = key.and_then(|hash| {
                world.entries.iter().find(|row| {
                    row.field_id == "world.smart_contract_state" && row.key_hash == Some(hash)
                })
            });
            let mut value = vec![];
            if let Some((_, v)) = fields.iter().find(|(n, _)| *n == text) {
                norito::codec::encode_adaptive_into(v, &mut value).unwrap();
            }
            for mutation in 0..4 {
                let mut cut = root.as_ref().to_vec();
                if mutation == 1 {
                    cut[0] ^= 1;
                }
                let mut original = value.clone();
                if mutation == 2 && !original.is_empty() {
                    original[0] ^= 1;
                }
                if mutation == 3 {
                    original.push(1);
                }
                let verified = key.is_some() && cut == root.as_ref();
                let opened = entry.and_then(|entry| {
                    let v: Vec<u8> = norito::codec::decode_adaptive(&original).ok()?;
                    (world_state_value_hash_v1(&v).ok()? == entry.value_hash && verified)
                        .then_some(v.len() as u32)
                });
                for n in [
                    text.len() as u32,
                    original.len() as u32,
                    u32::from(verified),
                    opened.unwrap_or(u32::MAX),
                ] {
                    out.write_all(&n.to_le_bytes()).unwrap();
                }
                out.write_all(nonce.as_ref()).unwrap();
                out.write_all(&cut).unwrap();
                out.write_all(key.as_ref().map_or(&[0; 32], |k| k.as_ref()))
                    .unwrap();
                out.write_all(entry.map_or(&[0; 32], |e| e.value_hash.as_ref()))
                    .unwrap();
                out.write_all(text.as_bytes()).unwrap();
                out.write_all(&original).unwrap();
            }
        }
    }
    out.write_all(&u32::MAX.to_le_bytes()).unwrap();
}
