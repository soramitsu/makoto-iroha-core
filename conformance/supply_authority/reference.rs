//! Produce original permissions, roles, assignments and the World roots for delegated supply tests.
use iroha_data_model::{
    Registrable,
    account::address::set_chain_discriminant,
    permission::{Permission, Permissions},
    prelude::{AccountId, AssetDefinitionId, AssetId, Role, RoleId},
    role::RoleIdWithOwner,
    sumeragi_finality::{
        WorldStateElementKindV1 as Kind, WorldStateSnapshotEntryV1 as Row,
        WorldStateSnapshotV1 as World, world_state_value_hash_v1 as hash,
    },
};
use iroha_executor_data_model::permission::asset::{CanBurnAsset, CanMintAssetToAccount};
use std::{
    env,
    error::Error,
    fs,
    io::{self, Write},
};
type Any<T> = Result<T, Box<dyn Error>>;

fn emit(world: &World, context: &Context, mode: u8, original: &[u8], expected: bool) -> Any<()> {
    let mut out = io::stdout().lock();
    out.write_all(&[mode, u8::from(expected)])?;
    out.write_all(world.root()?.as_ref())?;
    out.write_all(&context.signer)?;
    out.write_all(&context.holder)?;
    out.write_all(&context.definition)?;
    let frame = norito::encode_canonical(world)?;
    for blob in [frame.as_slice(), original] {
        out.write_all(&u32::try_from(blob.len())?.to_le_bytes())?;
        out.write_all(blob)?;
    }
    Ok(())
}
#[derive(Clone)]
struct Context {
    signer: [u8; 32],
    holder: [u8; 32],
    definition: [u8; 16],
}
fn main() -> Any<()> {
    set_chain_discriminant(753);
    let input = World::decode_bounded_canonical(&fs::read(
        env::args().nth(1).ok_or("provide a baseline World")?,
    )?)?;
    let mut world = World {
        schema_hash: input.schema_hash,
        entries: Vec::new(),
    };
    let holder: iroha_data_model::prelude::PublicKey =
        "ed0120E99797F772BB97C95BF9CB081987DCC826EFFC80511B521371100D589D3BDCA7".parse()?;
    let signer: iroha_data_model::prelude::PublicKey =
        "ed012029FE24EC14182A3EC1A2702E1FC9F2FB93015EF4775F35453459ADE7AB9C2093".parse()?;
    let definition: AssetDefinitionId = "7jaUwtjho8A4e9VxyrpYq92Nqpfz".parse()?;
    let ctx = Context {
        signer: signer.to_bytes().1.try_into()?,
        holder: holder.to_bytes().1.try_into()?,
        definition: definition.aid_bytes(),
    };
    let signer = AccountId::new(signer);
    let holder = AccountId::new(holder);
    let mint: Permission = CanMintAssetToAccount {
        asset_definition: definition.clone(),
        account: holder.clone(),
    }
    .into();
    let burn: Permission = CanBurnAsset {
        asset: AssetId::new(definition, holder.clone()),
    }
    .into();
    let set: Permissions = [burn.clone(), mint.clone()].into_iter().collect();
    let set_wire = norito::codec::encode_adaptive(&set);
    assert_eq!(
        set_wire,
        norito::codec::encode_adaptive(&set.iter().cloned().collect::<Vec<_>>())
    );
    let direct = Row {
        field_id: "world.account_permissions".into(),
        kind: Kind::Table,
        key_hash: Some(hash(&signer)?),
        value_hash: hash(&set)?,
    };
    world.entries = vec![direct.clone()];
    emit(&world, &ctx, 5, &set_wire, true)?;
    emit(
        &world,
        &ctx,
        5,
        &norito::codec::encode_adaptive(&Permissions::new()),
        false,
    )?;
    emit(
        &world,
        &ctx,
        6,
        &norito::codec::encode_adaptive(&Vec::<Role>::new()),
        true,
    )?;
    for op in [1, 2] {
        emit(&world, &ctx, op, &set_wire, true)?;
    }
    let wrong_signer = Context {
        signer: ctx.holder,
        ..ctx.clone()
    };
    let wrong_holder = Context {
        holder: ctx.signer,
        ..ctx.clone()
    };
    for wrong in [&wrong_signer, &wrong_holder] {
        emit(&world, wrong, 1, &set_wire, false)?;
    }
    let one: Permissions = [burn.clone()].into_iter().collect();
    let old = norito::codec::encode_adaptive(&one);
    emit(&world, &ctx, 2, &old, false)?;
    world.entries[0].value_hash = hash(&one)?;
    emit(&world, &ctx, 1, &set_wire, false)?;
    emit(&world, &ctx, 1, &old, false)?;
    emit(&world, &ctx, 2, &old, true)?;
    let empty = Permissions::new();
    let empty_wire = norito::codec::encode_adaptive(&empty);
    world.entries[0].value_hash = hash(&empty)?;
    emit(&world, &ctx, 5, &empty_wire, false)?;
    world.entries.clear();
    emit(&world, &ctx, 5, &empty_wire, true)?;
    for name in ["issuer".into(), "a".repeat(170)] {
        let id: RoleId = name.parse()?;
        let mut role = Role::new(id.clone(), signer.clone())
            .add_permission(burn.clone())
            .add_permission(mint.clone())
            .build(&signer);
        role.ensure_permission_epochs(17);
        let original = norito::codec::encode_adaptive(&role);
        let assignment = RoleIdWithOwner::new(signer.clone(), id.clone());
        let assigned = Row {
            field_id: "world.account_roles".into(),
            kind: Kind::Table,
            key_hash: Some(hash(&assignment)?),
            value_hash: hash(&())?,
        };
        let published = Row {
            field_id: "world.roles".into(),
            kind: Kind::Table,
            key_hash: Some(hash(&id)?),
            value_hash: hash(&role)?,
        };
        world.entries = vec![assigned.clone(), published.clone()];
        let role_list = norito::codec::encode_adaptive(&vec![role.clone()]);
        let duplicate_roles = norito::codec::encode_adaptive(&vec![role.clone(), role.clone()]);
        emit(&world, &ctx, 6, &role_list, true)?;
        emit(&world, &ctx, 6, &duplicate_roles, false)?;
        emit(
            &world,
            &ctx,
            6,
            &norito::codec::encode_adaptive(&Vec::<Role>::new()),
            false,
        )?;
        let mut altered = role_list.clone();
        *altered.last_mut().unwrap() ^= 1;
        emit(&world, &ctx, 6, &altered, false)?;
        emit(
            &world,
            &ctx,
            5,
            &norito::codec::encode_adaptive(&Permissions::new()),
            true,
        )?;
        emit(&world, &ctx, 5, &set_wire, false)?;
        emit(&world, &ctx, 3, &original, true)?;
        emit(&world, &ctx, 4, &original, true)?;
        emit(&world, &wrong_signer, 4, &original, false)?;
        emit(&world, &wrong_holder, 3, &original, false)?;
        let mut substitution = original.clone();
        *substitution.last_mut().unwrap() ^= 1;
        emit(&world, &ctx, 3, &substitution, false)?;
        world.entries = vec![published.clone()];
        emit(&world, &ctx, 4, &original, false)?;
        world.entries = vec![assigned];
        emit(&world, &ctx, 4, &original, false)?;
        world.entries = vec![direct.clone(), published];
        emit(&world, &ctx, 4, &original, false)?;
    }
    io::stdout().write_all(&[0])?;
    Ok(())
}
