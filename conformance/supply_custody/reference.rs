//! Read actual World evidence and generate authenticated changes to ordinary supply custody.
use iroha_data_model::{
    parameter::{CustomParameter, Parameters},
    sumeragi_finality::{
        WorldStateElementKindV1 as Kind, WorldStateSnapshotEntryV1 as Row,
        WorldStateSnapshotV1 as World, world_state_value_hash_v1 as hash,
    },
};
use norito::core::WireLayout;
use std::{
    env,
    error::Error,
    fs,
    io::{self, Write},
};

fn emit(
    world: &World,
    params: &Parameters,
    keys: &[String],
    pass: bool,
) -> Result<(), Box<dyn Error>> {
    let out = &mut io::stdout().lock();
    out.write_all(&[1, u8::from(pass)])?;
    out.write_all(world.root()?.as_ref())?;
    for bytes in [
        norito::encode_canonical(world)?,
        norito::codec::encode_adaptive(params),
        norito::codec::encode_adaptive(&keys.to_vec()),
    ] {
        out.write_all(&u32::try_from(bytes.len())?.to_le_bytes())?;
        out.write_all(&bytes)?;
    }
    Ok(())
}
fn add(world: &mut World, field: &str, key: &str) -> Result<(), Box<dyn Error>> {
    world.entries.push(Row {
        field_id: field.into(),
        kind: Kind::Table,
        key_hash: Some(hash(&key.to_owned())?),
        value_hash: hash(&42_u64)?,
    });
    world
        .entries
        .sort_by(|a, b| (&a.field_id, a.kind, a.key_hash).cmp(&(&b.field_id, b.kind, b.key_hash)));
    Ok(())
}
fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = env::args().collect();
    let world = World::decode_bounded_canonical(&fs::read(&args[1])?)?;
    let params: Parameters =
        norito::codec::decode_bare_with_layout(&fs::read(&args[2])?, WireLayout::Compact)?;
    let keys: Vec<String> =
        norito::codec::decode_bare_with_layout(&fs::read(&args[3])?, WireLayout::Compact)?;
    emit(&world, &params, &keys, true)?;
    for field in [
        "world.bonds",
        "world.public_lane_validators",
        "world.game_sessions",
        "world.asset_escrows",
        "world.vpn_leases",
        "world.sccp_routes",
        "world.privacy_commitments",
        "world.public_lane_stake_shares",
        "world.public_lane_stake_custody",
        "world.kagemusha_wallet_ledger",
    ] {
        let mut active = world.clone();
        add(&mut active, field, "retained")?;
        emit(&active, &params, &keys, false)?;
    }
    for key in [
        "asset_uid_policy_v1/one",
        "retail_day_activation_v1/one",
        "retail_fee_v1/one",
        "sorafs_reserve_state_v1",
        "sorafs_moderation_challenge_v1_one",
    ] {
        let mut active = world.clone();
        add(&mut active, "world.smart_contract_state", key)?;
        emit(&active, &params, &keys, false)?;
        let mut complete = keys.clone();
        complete.push(key.into());
        complete.sort();
        emit(&active, &params, &complete, false)?;
    }
    let mut amx = world.clone();
    amx.entries
        .iter_mut()
        .find(|r| r.field_id == "world.sumeragi_amx_participant")
        .ok_or("missing AMX")?
        .value_hash = hash(&Some(42_u64))?;
    emit(&amx, &params, &keys, false)?;
    for id in [
        "iroha:fx_corridor_policies",
        "iroha:validation_fee_policy_registry_v1",
    ] {
        let mut active = world.clone();
        let mut changed = params.clone();
        changed
            .custom
            .insert(CustomParameter::new(id.parse()?, "retained"));
        active
            .entries
            .iter_mut()
            .find(|r| r.field_id == "world.parameters")
            .ok_or("missing Parameters")?
            .value_hash = hash(&changed)?;
        emit(&active, &changed, &keys, false)?;
    }
    if keys.len() < 2 {
        return Err("fixture requires at least two authenticated contract keys".into());
    }
    let mut dup = keys.clone();
    dup[1] = dup[0].clone();
    emit(&world, &params, &dup, false)?;
    let (first, _) = keys.split_at(keys.len() - 1);
    emit(&world, &params, first, false)?;
    let mut swapped = keys.clone();
    swapped.swap(0, 1);
    emit(&world, &params, &swapped, false)?;
    io::stdout().lock().write_all(&[0])?;
    Ok(())
}
