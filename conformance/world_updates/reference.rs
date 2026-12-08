//! Use stock canonical decoding and complete stock snapshot roots for each case.
use iroha_data_model::sumeragi_finality::{
    WorldStateElementKindV1 as Kind, WorldStateSnapshotEntryV1 as Row,
    WorldStateSnapshotV1 as Snapshot, world_state_path_hash_v1, world_state_value_hash_v1,
};
use std::{collections::BTreeSet, io::Write};

type Edit<'a> = (&'a str, Option<u64>, Option<u64>, Option<u64>);

fn digest(n: Option<u64>) -> [u8; 32] {
    n.map(|x| *world_state_value_hash_v1(&x).unwrap().as_ref())
        .unwrap_or_default()
}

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

fn sort(snapshot: &mut Snapshot) {
    snapshot
        .entries
        .sort_by(|a, b| (&a.field_id, a.kind, a.key_hash).cmp(&(&b.field_id, b.kind, b.key_hash)));
}

fn snapshot(rows: Vec<Row>) -> Snapshot {
    let mut result = Snapshot {
        schema_hash: iroha_data_model::sumeragi_finality::ironwood_world_schema_v1(),
        entries: rows,
    };
    sort(&mut result);
    result
}

fn successor(wire: &[u8], schema: &[u8], parent: &[u8], edits: &[Edit<'_>]) -> Option<Snapshot> {
    if edits.len() > 512 {
        return None;
    }
    let mut successor = Snapshot::decode_bounded_canonical(wire).ok()?;
    if successor.schema_hash.as_ref() != schema || successor.root().ok()?.as_ref() != parent {
        return None;
    }
    let mut positions = BTreeSet::new();
    for &(field, key, was, next) in edits {
        if !positions.insert((field, key))
            || (was.is_none() && next.is_none())
            || (key.is_none() && (was.is_none() || next.is_none()))
        {
            return None;
        }
        let key_hash = key.map(|n| world_state_value_hash_v1(&n).unwrap());
        if successor
            .entries
            .iter()
            .any(|r| r.field_id == field && r.key_hash.is_some() != key.is_some())
        {
            return None;
        }
        let found = successor
            .entries
            .iter()
            .position(|r| r.field_id == field && r.key_hash == key_hash);
        let value = found.map(|i| *successor.entries[i].value_hash.as_ref());
        if value != was.map(|n| digest(Some(n))) {
            return None;
        }
        if let Some(i) = found {
            successor.entries.remove(i);
        }
        if let Some(n) = next {
            successor.entries.push(row(field, key, n));
        }
    }
    sort(&mut successor);
    let encoded = norito::encode_canonical(&successor).unwrap();
    Snapshot::decode_bounded_canonical(&encoded).ok()
}

#[derive(Copy, Clone)]
enum Input {
    Valid,
    WrongParent,
    WrongSchema,
    Truncated,
    Unsorted,
    DuplicateRow,
    OtherUntouchedValue,
    Continue,
}

fn main() {
    let k = Some;
    let table = "world.assets";
    let cell = "world.parameters";
    let other = "world.accounts";
    let empty = "triggers.time";
    let base = snapshot(vec![
        row(table, k(0), 10),
        row(table, k(1), 20),
        row(other, k(2), 30),
        row(cell, None, 40),
    ]);
    let mixed = [
        (table, k(0), k(10), k(11)),
        (table, k(1), k(20), None),
        (empty, k(0), None, k(50)),
        (cell, None, k(40), k(41)),
    ];
    let mut stdout = std::io::stdout().lock();
    let mut emit = |initial: &Snapshot, edits: &[Edit<'_>], input: Input, accepted: bool| {
        let mut src = initial.clone();
        let mut schema = *src.schema_hash.as_ref();
        let mut pin = *src.root().unwrap().as_ref();
        match input {
            Input::WrongSchema => schema = digest(k(99)),
            Input::WrongParent => pin = digest(k(99)),
            Input::Unsorted => src.entries.reverse(),
            Input::DuplicateRow => src.entries.insert(0, src.entries[0].clone()),
            Input::OtherUntouchedValue => {
                let entry = src
                    .entries
                    .iter_mut()
                    .find(|r| r.field_id == other)
                    .unwrap();
                entry.value_hash = world_state_value_hash_v1(&98u64).unwrap();
            }
            Input::Valid | Input::Continue | Input::Truncated => {}
        }
        let mut wire = norito::encode_canonical(&src).unwrap();
        if matches!(input, Input::Truncated) {
            wire.pop();
        }
        let expected = successor(&wire, &schema, &pin, edits);
        assert_eq!(expected.is_some(), accepted);
        stdout
            .write_all(&[if matches!(input, Input::Continue) {
                3
            } else if accepted {
                1
            } else {
                2
            }])
            .unwrap();
        stdout.write_all(&schema).unwrap();
        stdout.write_all(&pin).unwrap();
        stdout
            .write_all(&(wire.len() as u32).to_le_bytes())
            .unwrap();
        stdout.write_all(&wire).unwrap();
        stdout
            .write_all(&(edits.len() as u32).to_le_bytes())
            .unwrap();
        for before in [true, false] {
            for &(field, key, was, next) in edits {
                let common = world_state_path_hash_v1(field, Kind::Table).unwrap();
                for part in [
                    *common.as_ref(),
                    digest(key),
                    digest(if before { was } else { next }),
                ] {
                    stdout.write_all(&part).unwrap();
                }
            }
        }
        for &(field, _, _, _) in edits {
            let mut slot = [0u8; 193];
            slot[0] = field.len() as u8;
            slot[1..1 + field.len()].copy_from_slice(field.as_bytes());
            stdout.write_all(&slot).unwrap();
        }
        if let Some(snapshot) = expected {
            let wire = norito::encode_canonical(&snapshot).unwrap();
            stdout.write_all(snapshot.root().unwrap().as_ref()).unwrap();
            stdout
                .write_all(&(wire.len() as u32).to_le_bytes())
                .unwrap();
            stdout.write_all(&wire).unwrap();
        }
    };
    emit(&base, &[], Input::Valid, true);
    emit(&base, &mixed, Input::Valid, true);
    let mut reverse = mixed;
    reverse.reverse();
    emit(&base, &reverse, Input::Valid, true);
    emit(&base, &[(cell, None, k(40), k(41))], Input::Valid, true);
    emit(
        &base,
        &[(cell, None, k(40), k(40)), (table, k(1), k(20), k(20))],
        Input::Valid,
        true,
    );
    emit(&base, &[(empty, k(0), None, k(50))], Input::Valid, true);
    emit(&base, &[(table, k(4), None, k(50))], Input::Valid, true);
    emit(
        &snapshot(vec![]),
        &[(table, k(0), None, k(10))],
        Input::Valid,
        true,
    );
    emit(
        &snapshot(vec![row(table, k(0), 10)]),
        &[(table, k(0), k(10), None)],
        Input::Valid,
        true,
    );
    emit(&base, &[(cell, None, k(20), k(41))], Input::Valid, false);
    emit(&base, &[(table, k(0), k(20), k(21))], Input::Valid, false);
    emit(&base, &[(table, k(0), None, k(21))], Input::Valid, false);
    emit(&base, &[(table, k(4), k(20), None)], Input::Valid, false);
    emit(&base, &[(cell, k(1), None, k(21))], Input::Valid, false);
    emit(&base, &[(table, None, k(10), k(11))], Input::Valid, false);
    emit(&base, &[(cell, None, k(40), None)], Input::Valid, false);
    emit(&base, &[(cell, None, None, k(40))], Input::Valid, false);
    emit(&base, &[(empty, k(4), None, None)], Input::Valid, false);
    emit(&base, &[mixed[0], mixed[0]], Input::Valid, false);
    emit(
        &base,
        &[mixed[0], (table, k(5), k(10), k(90))],
        Input::Valid,
        false,
    );
    for input in [
        Input::WrongSchema,
        Input::WrongParent,
        Input::Truncated,
        Input::Unsorted,
        Input::DuplicateRow,
        Input::OtherUntouchedValue,
    ] {
        emit(&base, &mixed, input, false);
    }
    let batch = (0..513)
        .map(|i| (empty, k(i), None, k(10)))
        .collect::<Vec<_>>();
    emit(&base, &batch[..512], Input::Valid, true);
    emit(&base, &batch, Input::Valid, false);
    emit(&base, &mixed, Input::Valid, true);
    let wire = norito::encode_canonical(&base).unwrap();
    let first = successor(
        &wire,
        base.schema_hash.as_ref(),
        base.root().unwrap().as_ref(),
        &mixed,
    )
    .unwrap();
    let second = [
        (empty, k(0), k(50), None),
        (table, k(1), None, k(20)),
        (cell, None, k(41), k(40)),
    ];
    emit(&first, &second, Input::Continue, true);
    let wire = norito::encode_canonical(&first).unwrap();
    let next = successor(
        &wire,
        first.schema_hash.as_ref(),
        first.root().unwrap().as_ref(),
        &second,
    )
    .unwrap();
    emit(&next, &[(table, k(0), k(11), k(10))], Input::Continue, true);
    // Exercise multi-byte compact lengths for both nested field-name prefixes.
    let long = format!("world.{}", "x".repeat(186));
    let mut extended = base.clone();
    extended.schema_hash = world_state_value_hash_v1(&192u64).unwrap();
    emit(&extended, &[(&long, k(0), None, k(1))], Input::Valid, true);
    // Read existing and absent positions from the exact same canonical predecessor.
    let wire = norito::encode_canonical(&base).unwrap();
    for case in 0..6 {
        let good = case == 0;
        let mut raw = wire.clone();
        let mut pin = *base.root().unwrap().as_ref();
        if case == 1 {
            pin[0] ^= 1;
        }
        if case == 2 {
            raw.pop();
        }
        stdout.write_all(&[if good { 4 } else { 5 }]).unwrap();
        stdout.write_all(base.schema_hash.as_ref()).unwrap();
        stdout.write_all(&pin).unwrap();
        stdout.write_all(&(raw.len() as u32).to_le_bytes()).unwrap();
        stdout.write_all(&raw).unwrap();
        let positions = [(table, 1), (table, 3), (other, 2), (empty, 0)];
        stdout
            .write_all(&(positions.len() as u32).to_le_bytes())
            .unwrap();
        for (index, (field, key)) in positions.iter().enumerate() {
            let mut selector = [0u8; 32];
            selector[31] = 1;
            let mut value_key = digest(Some(*key));
            if case == 3 && index == 0 {
                value_key = [0u8; 32];
            }
            if case == 4 && index == 0 {
                selector = digest(Some(20));
            }
            let field = if case == 5 && index == 0 { cell } else { field };
            stdout
                .write_all(
                    world_state_path_hash_v1(field, Kind::Table)
                        .unwrap()
                        .as_ref(),
                )
                .unwrap();
            stdout.write_all(&value_key).unwrap();
            stdout.write_all(&selector).unwrap();
        }
        if good {
            for (field, key) in positions {
                let found = base.entries.iter().find(|r| {
                    r.field_id == field
                        && r.key_hash == Some(world_state_value_hash_v1(&key).unwrap())
                });
                stdout
                    .write_all(&found.map(|r| *r.value_hash.as_ref()).unwrap_or_default())
                    .unwrap();
            }
        }
    }
    stdout.write_all(&[0]).unwrap();
}
