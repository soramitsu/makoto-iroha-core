//! Emit unordered element originals and compare against the stock constructor.
use iroha_data_model::sumeragi_finality::{
    WorldStateElementKindV1 as Kind, WorldStateSnapshotEntryV1 as Row,
    WorldStateSnapshotV1 as Snapshot, ironwood_world_schema_v1, world_state_value_hash_v1,
};
use std::{
    env, fs,
    io::{self, Write},
};

fn row(field: &str, key: Option<u64>, value: u64) -> Row {
    Row {
        field_id: field.into(),
        kind: if key.is_some() {
            Kind::Table
        } else {
            Kind::Cell
        },
        key_hash: key.map(|n| world_state_value_hash_v1(&n).unwrap()),
        value_hash: world_state_value_hash_v1(&value).unwrap(),
    }
}

fn emit(out: &mut impl Write, src: &Snapshot, approved: bool) {
    let mut snapshot = src.clone();
    snapshot
        .entries
        .sort_by(|a, b| (&a.field_id, a.kind, a.key_hash).cmp(&(&b.field_id, b.kind, b.key_hash)));
    let original = norito::encode_canonical(&snapshot).unwrap();
    let accepted = Snapshot::decode_bounded_canonical(&original).and_then(|s| Ok(s.root()?));
    assert_eq!(accepted.is_ok(), approved);
    out.write_all(&[if approved { 1 } else { 2 }]).unwrap();
    out.write_all(snapshot.schema_hash.as_ref()).unwrap();
    out.write_all(&(src.entries.len() as u32).to_le_bytes())
        .unwrap();
    for row in &src.entries {
        out.write_all(&[row.field_id.len() as u8]).unwrap();
        out.write_all(row.field_id.as_bytes()).unwrap();
        out.write_all(&[u8::from(row.key_hash.is_some())]).unwrap();
        if let Some(key) = row.key_hash {
            out.write_all(key.as_ref()).unwrap();
        }
        out.write_all(row.value_hash.as_ref()).unwrap();
    }
    if let Ok(root) = accepted {
        out.write_all(root.as_ref()).unwrap();
        out.write_all(&(original.len() as u32).to_le_bytes())
            .unwrap();
        out.write_all(&original).unwrap();
    }
}

fn main() {
    let mut out = io::stdout().lock();
    let mut s = Snapshot {
        schema_hash: ironwood_world_schema_v1(),
        entries: vec![],
    };
    emit(&mut out, &s, true);
    let a = row("world.accounts", Some(13), 1);
    let b = row("world.assets", Some(13), 1);
    s.entries = vec![
        b.clone(),
        row("triggers.time", Some(2), 3),
        row("world.parameters", None, 1),
        a.clone(),
        row("world.assets", Some(14), 9),
    ];
    emit(&mut out, &s, true);
    s.entries = vec![b.clone(), a.clone(), b.clone()];
    emit(&mut out, &s, false);
    s.entries = vec![a.clone(), row("world.accounts", None, 5)];
    emit(&mut out, &s, false);
    s.entries = vec![a.clone(), row("world..invalid", None, 1)];
    emit(&mut out, &s, false);
    for filename in env::args_os().skip(1) {
        s = Snapshot::decode_bounded_canonical(&fs::read(filename).unwrap()).unwrap();
        // Rotate then reverse so that table/cell and within-field order differ.
        let half = s.entries.len() / 2;
        s.entries.rotate_left(half);
        s.entries.reverse();
        emit(&mut out, &s, true);
    }
    out.write_all(&[0]).unwrap();
}
