//! Reference for the baseline World snapshot.
use iroha_data_model::sumeragi_finality::{
    WorldStateElementKindV1 as Kind, WorldStateSnapshotEntryV1 as Row,
    WorldStateSnapshotV1 as Snapshot, world_state_value_hash_v1,
};
fn main() {
    let hash = |n: u64| world_state_value_hash_v1(&n).unwrap();
    let snapshot = Snapshot {
        schema_hash: hash(1),
        entries: vec![
            Row {
                field_id: "world.assets".into(),
                kind: Kind::Table,
                key_hash: Some(hash(2)),
                value_hash: hash(3),
            },
            Row {
                field_id: "world.tip".into(),
                kind: Kind::Cell,
                key_hash: None,
                value_hash: hash(4),
            },
        ],
    };
    let wire = norito::encode_canonical(&snapshot).unwrap();
    println!("wire {}", wire.len());
    println!("{wire:?}");
    println!(
        "schema {:?}, root {:?}, key {:?}, value {:?}, missing {:?}",
        snapshot.schema_hash.as_ref(),
        snapshot.root().unwrap().as_ref(),
        hash(2).as_ref(),
        hash(3).as_ref(),
        hash(0).as_ref()
    );
    assert!(Snapshot::decode_bounded_canonical(&wire).is_ok());
}
