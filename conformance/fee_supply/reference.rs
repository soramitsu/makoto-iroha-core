//! Replay the Global supply subtraction on canonical AssetDefinition originals.
use iroha_data_model::prelude::{AssetDefinition, Identifiable};
use iroha_data_model::sumeragi_finality::{WorldStateSnapshotV1, world_state_value_hash_v1};
use norito::core::WireLayout;
use std::{
    env, fs,
    io::{self, Write},
};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<_> = env::args().collect();
    let original = fs::read(&args[1])?;
    let mut asset: AssetDefinition =
        norito::codec::decode_bare_with_layout(&original, WireLayout::Compact)?;
    assert_eq!(norito::codec::encode_adaptive(&asset), original);
    let before = asset.total_quantity().to_string();
    let fee = args[2].parse()?;
    asset.total_quantity = asset.total_quantity().checked_sub(&fee)?;
    let key = world_state_value_hash_v1(asset.id())?;
    let mut stored = asset.clone();
    stored.alias = None;
    let value = world_state_value_hash_v1(&stored)?;
    if let Some(file) = args.get(3) {
        assert_eq!(
            norito::codec::encode_adaptive(&asset),
            fs::read(file)?,
            "closing Rust definition"
        );
    }
    if let Some(file) = args.get(4) {
        let world = WorldStateSnapshotV1::decode_bounded_canonical(&fs::read(file)?)?;
        let row = world
            .entries
            .iter()
            .find(|r| r.field_id == "world.asset_definitions" && r.key_hash == Some(key))
            .ok_or("fee definition absent")?;
        assert_eq!(value, row.value_hash, "closing certified World value");
    }
    let mut out = io::stdout().lock();
    out.write_all(&(u32::try_from(original.len())?).to_le_bytes())?;
    out.write_all(&original)?;
    out.write_all(&asset.id().aid_bytes())?;
    for amount in [before, fee.to_string()] {
        out.write_all(&[u8::try_from(amount.len())?])?;
        out.write_all(amount.as_bytes())?;
    }
    out.write_all(key.as_ref())?;
    out.write_all(value.as_ref())?;
    Ok(())
}
