//! Replay the Global supply subtraction on canonical AssetDefinition originals.
use iroha_data_model::sumeragi_finality::{WorldStateSnapshotV1, world_state_value_hash_v1};
use iroha_data_model::{
    account::{AccountDetails, AccountValue},
    prelude::{AssetDefinition, Identifiable},
};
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
    let mint = args[2].starts_with('+');
    let amount = args[2].strip_prefix('+').unwrap_or(&args[2]).parse()?;
    asset.total_quantity = if mint {
        asset.total_quantity().checked_add(&amount)?
    } else {
        asset.total_quantity().checked_sub(&amount)?
    };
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
    out.write_all(&[u8::from(mint)])?;
    for amount in [before, amount.to_string(), asset.total_quantity.to_string()] {
        out.write_all(&[u8::try_from(amount.len())?])?;
        out.write_all(amount.as_bytes())?;
    }
    out.write_all(key.as_ref())?;
    out.write_all(value.as_ref())?;
    let owner = asset.owned_by();
    out.write_all(
        owner
            .try_signatory()
            .ok_or("expected fixture Ed25519 owner")?
            .to_bytes()
            .1,
    )?;
    out.write_all(world_state_value_hash_v1(owner)?.as_ref())?;
    out.write_all(
        world_state_value_hash_v1(&AccountValue::new(AccountDetails::default()))?.as_ref(),
    )?;
    let encoded = norito::codec::encode_adaptive(&stored);
    out.write_all(&(u32::try_from(encoded.len())?).to_le_bytes())?;
    out.write_all(&encoded)?;
    Ok(())
}
