//! Produce a canonical registry key, generic VerifyProof instruction and native proof receipt.
use iroha_core_zk::{confidential_v2 as notes, hash_proof};
use iroha_crypto::Hash;
use iroha_data_model::{
    confidential::ConfidentialStatus,
    isi::zk::VerifyProof,
    proof::{
        ProofAttachment, ProofBox, ProofId, ProofRecord, ProofStatus, VerifyingKeyBox,
        VerifyingKeyId, VerifyingKeyRecord,
    },
    sumeragi_finality::{
        WorldStateElementKindV1 as Kind, WorldStateSnapshotEntryV1 as Row,
        WorldStateSnapshotV1 as World, world_state_value_hash_v1 as hash,
    },
    zk::BackendTag,
};
use std::{error::Error, fs, path::Path};
fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<_> = std::env::args().collect();
    let dir = Path::new(&args[1]);
    fs::create_dir_all(dir)?;
    let fixture = Path::new(&args[2]);
    let net = Path::new(&args[3]);
    let backend = "pipa-r/pasta";
    let key = VerifyingKeyBox::new(backend.into(), fs::read(fixture.join("transfer.carrier"))?);
    let mut record = VerifyingKeyRecord::new(
        3,
        notes::CONFIDENTIAL_TRANSFER_V2_CIRCUIT_ID,
        BackendTag::NativePipaRPasta,
        "vesta",
        Hash::new(notes::CONFIDENTIAL_TRANSFER_V2_PUBLIC_INPUTS_SCHEMA_V1).into(),
        iroha_core_zk::hash_vk(&key),
    );
    record.vk_len = u32::try_from(key.bytes.len())?;
    record.max_proof_bytes = 192 * 1024;
    record.gas_schedule_id = Some("native_pipa_r_default".into());
    record.status = ConfidentialStatus::Active;
    record.activation_height = Some(3);
    record.withdraw_height = Some(11);
    record.key = Some(key);
    let id = VerifyingKeyId::new(backend, "registered-transfer");
    let proof = ProofBox::new(backend.into(), fs::read(fixture.join("transfer.envelope"))?);
    let attachment = ProofAttachment::new_ref(backend.into(), proof.clone(), id.clone());
    let pid = ProofId {
        backend: backend.into(),
        proof_hash: hash_proof(&proof),
    };
    let receipt = ProofRecord {
        id: pid.clone(),
        vk_ref: Some(id.clone()),
        vk_commitment: Some(record.commitment),
        status: ProofStatus::Verified,
        verified_at_height: Some(4),
        bridge: None,
    };
    let world = World::decode_bounded_canonical(&fs::read(net)?)?;
    let mut prior = world;
    // This fixture creates a distinct Rust State root with one verifier and no old proof.
    prior
        .entries
        .retain(|r| r.field_id != "world.verifying_keys" && r.field_id != "world.proofs");
    prior.entries.push(Row {
        field_id: "world.verifying_keys".into(),
        kind: Kind::Table,
        key_hash: Some(hash(&id)?),
        value_hash: hash(&record)?,
    });
    let sort = |v: &mut World| {
        v.entries.sort_by(|a, b| {
            (&a.field_id, a.kind, a.key_hash).cmp(&(&b.field_id, b.kind, b.key_hash))
        })
    };
    sort(&mut prior);
    let single = vec![(id.clone(), record.clone())];
    fs::write(dir.join("rows"), norito::codec::encode_adaptive(&single))?;
    let cut = |tag: &str,
               originals: &[(VerifyingKeyId, VerifyingKeyRecord)]|
     -> Result<(), Box<dyn Error>> {
        let mut v = prior.clone();
        v.entries.retain(|r| r.field_id != "world.verifying_keys");
        let mut sorted = originals.to_vec();
        sorted.sort_by_key(|(key, _)| hash(key).unwrap());
        for (key, rec) in &sorted {
            v.entries.push(Row {
                field_id: "world.verifying_keys".into(),
                kind: Kind::Table,
                key_hash: Some(hash(key)?),
                value_hash: hash(rec)?,
            });
        }
        sort(&mut v);
        fs::write(
            dir.join(format!("{tag}.world")),
            norito::encode_canonical(&v)?,
        )?;
        fs::write(dir.join(format!("{tag}.root")), v.root()?.as_ref())?;
        fs::write(
            dir.join(format!("{tag}.rows")),
            norito::codec::encode_adaptive(&sorted),
        )?;
        Ok(())
    };
    let id2 = VerifyingKeyId::new(backend, "second-record");
    let mut independent = record.clone();
    independent.version = 4;
    cut(
        "two",
        &[(id.clone(), record.clone()), (id2.clone(), independent)],
    )?;
    cut(
        "ambiguous",
        &[(id.clone(), record.clone()), (id2.clone(), record.clone())],
    )?;
    for name in [
        "withdrawn",
        "proposed",
        "gas",
        "absent-key",
        "key-hash",
        "not-active",
        "curve",
        "namespace",
        "owner",
        "gas-label",
        "metadata-uri",
        "bytes-uri",
        "interval",
        "zero-schema",
        "portable-metadata",
    ] {
        let mut r = record.clone();
        match name {
            "withdrawn" => r.status = ConfidentialStatus::Withdrawn,
            "proposed" => r.status = ConfidentialStatus::Proposed,
            "gas" => r.gas_schedule_id = None,
            "absent-key" => r.key = None,
            "key-hash" => r.commitment = [9; 32],
            "not-active" => r.activation_height = Some(5),
            "curve" => r.curve = "pallas".into(),
            "namespace" => r.namespace = "a/../b".into(),
            "owner" => r.owner_manifest_id = Some("a:::/b".into()),
            "gas-label" => r.gas_schedule_id = Some("naTIve".into()),
            "metadata-uri" => r.metadata_uri_cid = Some("ipfs://a/../b".into()),
            "bytes-uri" => r.vk_bytes_cid = Some("cid:/key".into()),
            "interval" => r.withdraw_height = r.activation_height,
            "zero-schema" => r.public_inputs_schema_hash = [0; 32],
            "portable-metadata" => {
                r.namespace = "contract::a-1".into();
                r.owner_manifest_id = Some("owner/core".into());
                r.gas_schedule_id = Some("native.9".into());
                r.metadata_uri_cid = Some("ipfs://Baa3/pkg/v1.2".into());
                r.vk_bytes_cid = Some("cid:ABC_2/bytes".into());
            }
            _ => unreachable!(),
        }
        let active_key = r.is_active_at(4)
            && matches!(
                iroha_core_zk::validate_and_prepare_verifying_key_record_v1(&id, &r),
                Ok(Some(_))
            );
        assert_eq!(
            active_key,
            name == "portable-metadata",
            "Rust key admission for {name}"
        );
        cut(name, &[(id.clone(), r)])?;
    }
    let mut flagged = attachment.clone();
    flagged.vk_commitment = Some([3; 32]);
    flagged.envelope_hash = Some(Hash::new(&proof.bytes).into());
    fs::write(
        dir.join("instruction-flags"),
        norito::codec::encode_adaptive(&VerifyProof::new(flagged)),
    )?;
    let mut after = prior.clone();
    after.entries.push(Row {
        field_id: "world.proofs".into(),
        kind: Kind::Table,
        key_hash: Some(hash(&pid)?),
        value_hash: hash(&receipt)?,
    });
    sort(&mut after);
    let mut rejected = receipt.clone();
    rejected.status = ProofStatus::Rejected;
    let mut rejected_state = prior.clone();
    rejected_state.entries.push(Row {
        field_id: "world.proofs".into(),
        kind: Kind::Table,
        key_hash: Some(hash(&pid)?),
        value_hash: hash(&rejected)?,
    });
    sort(&mut rejected_state);
    fs::write(
        dir.join("rejected"),
        norito::codec::encode_adaptive(&rejected),
    )?;
    fs::write(
        dir.join("rejected.world"),
        norito::encode_canonical(&rejected_state)?,
    )?;
    fs::write(dir.join("rejected.root"), rejected_state.root()?.as_ref())?;
    for (name, bytes) in [
        ("id", norito::codec::encode_adaptive(&id)),
        ("key-record", norito::codec::encode_adaptive(&record)),
        ("proof-id", norito::codec::encode_adaptive(&pid)),
        ("receipt", norito::codec::encode_adaptive(&receipt)),
        ("attachment", norito::codec::encode_adaptive(&attachment)),
        (
            "instruction",
            norito::codec::encode_adaptive(&VerifyProof::new(attachment)),
        ),
        ("prior", norito::encode_canonical(&prior)?),
        ("after", norito::encode_canonical(&after)?),
        ("prior.root", prior.root()?.as_ref().to_vec()),
        ("after.root", after.root()?.as_ref().to_vec()),
    ] {
        fs::write(dir.join(name), bytes)?;
    }
    Ok(())
}
