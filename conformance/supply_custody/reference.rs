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

// Keep the malformed-handshake tests effective when the policy commitments change.
fn change_last_digit(original: &str, field: &str, odd: bool) -> String {
    let prefix = format!(r#""{field}":""#);
    let at = original.find(&prefix).expect("missing handshake field") + prefix.len() + 63;
    assert_eq!(original.as_bytes()[at + 1], b'"');
    let mut changed = original.to_owned();
    let digit = match (odd, original.as_bytes()[at]) {
        (false, _) => "0",
        (true, b'1') => "3",
        (true, _) => "1",
    };
    changed.replace_range(at..=at, digit);
    assert_ne!(changed, original);
    changed
}

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = env::args().collect();
    let world = World::decode_bounded_canonical(&fs::read(&args[1])?)?;
    let params: Parameters =
        norito::codec::decode_bare_with_layout(&fs::read(&args[2])?, WireLayout::Compact)?;
    let keys: Vec<String> =
        norito::codec::decode_bare_with_layout(&fs::read(&args[3])?, WireLayout::Compact)?;
    let selection = world
        .entries
        .iter()
        .find(|row| row.field_id == "world.runtime_selection")
        .ok_or("no runtime selection")?;
    let hash_hex: String = selection
        .value_hash
        .as_ref()
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect();
    if hash_hex != args[4] {
        return Err("World selection differs from the founded release catalog".into());
    }
    emit(&world, &params, &keys, true)?;
    let handshake_id = iroha_data_model::parameter::system::consensus_metadata::handshake_meta_id();
    let original = params
        .custom
        .get(&handshake_id)
        .ok_or("no routing handshake")?
        .payload()
        .get()
        .clone();
    let validated: iroha_data_model::parameter::system::ConsensusHandshakeMetadata =
        norito::json::from_str(&original)?;
    validated.validate()?;
    assert_eq!(
        validated.sumeragi_context.root_scope,
        iroha_data_model::block::consensus::SumeragiRootScope::Global
    );
    assert_eq!(
        validated.sumeragi_context.da_layout,
        iroha_data_model::block::consensus::SumeragiGenesisContextParameters::recommended()
            .da_layout
    );
    let mut changed_selection = world.clone();
    changed_selection
        .entries
        .iter_mut()
        .find(|row| row.field_id == "world.runtime_selection")
        .ok_or("no selection")?
        .value_hash = hash(&42_u64)?;
    emit(&changed_selection, &params, &keys, false)?;
    let mut changed_schema = world.clone();
    changed_schema.schema_hash = hash(&43_u64)?;
    emit(&changed_schema, &params, &keys, false)?;
    for (replacement, expected) in [
        (None, false),
        (Some(original.replace("Permissioned", "Npos")), true),
        (Some(original.replace("1000,", "127,")), true),
        (Some(original.replace("1000,", "0,")), false),
        (
            Some(original.replace("1000,", "18446744073709551616,")),
            false,
        ),
        (Some(original.replace("global", "dataspace")), false),
        (
            Some(change_last_digit(&original, "execution_policy_hash", true)),
            true,
        ),
        (
            Some(change_last_digit(&original, "execution_policy_hash", false)),
            false,
        ),
        (
            Some(change_last_digit(
                &original,
                "nexus_amx_context_hash",
                false,
            )),
            false,
        ),
        (Some(original.replace("reed_solomon16", "other")), false),
        (
            Some(original.replace("wire_protocol_version\":1", "wire_protocol_version\":2")),
            false,
        ),
    ] {
        let mut changed = params.clone();
        changed.custom.remove(&handshake_id);
        if let Some(json) = replacement {
            let value = norito::json::from_str::<norito::json::Value>(&json)?;
            changed
                .custom
                .insert(CustomParameter::new(handshake_id.clone(), value));
        }
        let mut active = world.clone();
        active
            .entries
            .iter_mut()
            .find(|r| r.field_id == "world.parameters")
            .ok_or("missing parameters")?
            .value_hash = hash(&changed)?;
        emit(&active, &changed, &keys, expected)?;
    }
    for field in [
        "world.asset_definition_direct_homes",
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
        "sumeragi_lane_policy",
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
