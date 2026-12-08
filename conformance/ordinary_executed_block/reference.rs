use iroha_crypto::Hash;
use iroha_data_model::{
    block::decode_framed_signed_block,
    sumeragi_finality::{
        WorldStateElementKindV1, WorldStateSnapshotEntryV1, WorldStateSnapshotV1,
        world_state_value_hash_v1,
    },
};
use std::{env, fs, io::Write, path::PathBuf};

fn emit(v: &[u8]) {
    let mut stdout = std::io::stdout().lock();
    stdout.write_all(&(v.len() as u32).to_le_bytes()).unwrap();
    stdout.write_all(v).unwrap();
}

fn main() {
    let dir = PathBuf::from(env::args_os().nth(1).unwrap());
    let height: u64 = env::args().nth(2).unwrap().parse().unwrap();
    let wire = fs::read(dir.join(format!("{height}.wire"))).unwrap();
    let mut block = decode_framed_signed_block(&wire).unwrap();
    assert!(block.commit_certificate().is_some());
    block.set_commit_certificate(None);
    let encoded = block.canonical_wire().unwrap().into_vec();
    assert_eq!(encoded, fs::read(dir.join("executed.wire")).unwrap());
    assert_eq!(
        block
            .canonical_resultless_proposal()
            .unwrap()
            .canonical_wire()
            .unwrap()
            .into_vec(),
        fs::read(dir.join("block.nrt")).unwrap()
    );
    let mut invalid = encoded.clone();
    invalid[32] ^= 2;
    assert!(decode_framed_signed_block(&invalid).is_err());
    assert_eq!(
        block.committed_fragment_count().unwrap(),
        block.network_entrypoint_count() as u64
    );
    assert!(
        block.axt_envelopes().unwrap().is_empty()
            && block.axt_transitioned_dataspaces().unwrap().is_empty()
    );
    let snapshot = block.axt_policy_snapshot().unwrap();
    snapshot.validate().unwrap();
    assert_eq!(snapshot.version, 0);
    assert!(snapshot.entries.is_empty());
    let map = block.fastpq_transcripts();
    emit(&norito::codec::encode_adaptive(map));
    if let Some((k, v)) = map.first_key_value() {
        let mut changed = map.clone();
        changed.get_mut(k).unwrap().push(v[0].clone());
        emit(&norito::codec::encode_adaptive(&changed));
        let mut omitted = map.clone();
        omitted.get_mut(k).unwrap().pop().unwrap();
        emit(&norito::codec::encode_adaptive(&omitted));
        let mut wrong = map.clone();
        wrong.get_mut(k).unwrap()[0].batch_hash = Hash::new(b"other");
        emit(&norito::codec::encode_adaptive(&wrong));
        let mut extra = map.clone();
        extra.insert(Hash::new(b"another call"), v.clone());
        emit(&norito::codec::encode_adaptive(&extra));
        let mut empty = map.clone();
        empty.clear();
        emit(&norito::codec::encode_adaptive(&empty));
        let mut missing_digest = map.clone();
        missing_digest.get_mut(k).unwrap()[0].poseidon_preimage_digest = None;
        emit(&norito::codec::encode_adaptive(&missing_digest));
        let mut no_delta = map.clone();
        no_delta.get_mut(k).unwrap()[0].deltas.clear();
        emit(&norito::codec::encode_adaptive(&no_delta));
        let mut other_call = map.clone();
        other_call.clear();
        let other = Hash::new(b"different call");
        let mut transcript = v[0].clone();
        transcript.batch_hash = other;
        other_call.insert(other, vec![transcript]);
        emit(&norito::codec::encode_adaptive(&other_call));
        let mut bad_smt = norito::codec::encode_adaptive(map);
        let witness = norito::codec::encode_adaptive(&v[0].deltas[0].from_smt_witness);
        let offset = bad_smt
            .windows(witness.len())
            .position(|w| w == &witness[..])
            .unwrap();
        bad_smt[offset] = 31;
        assert!(
            norito::codec::decode_adaptive::<
                std::collections::BTreeMap<Hash, Vec<iroha_data_model::fastpq::TransferTranscript>>,
            >(&bad_smt)
            .is_err()
        );
        emit(&bad_smt);
    } else {
        let mut unearned = map.clone();
        unearned.insert(Hash::new(b"unearned transfer"), Vec::new());
        emit(&norito::codec::encode_adaptive(&unearned));
    }
    let bytes = fs::read(dir.join("opening.nrt")).unwrap();
    let world = WorldStateSnapshotV1::decode_bounded_canonical(&bytes).unwrap();
    emit(world.schema_hash.as_ref());
    emit(world.root().unwrap().as_ref());
    for field in [
        "world.space_directory_manifests",
        "world.axt_handle_counters",
    ] {
        let mut nonempty = world.clone();
        assert!(!world.entries.iter().any(|e| e.field_id == field));
        nonempty.entries.push(WorldStateSnapshotEntryV1 {
            field_id: field.into(),
            kind: WorldStateElementKindV1::Table,
            key_hash: Some(world_state_value_hash_v1(&71u64).unwrap()),
            value_hash: world_state_value_hash_v1(&73u64).unwrap(),
        });
        nonempty.entries.sort_by(|a, b| {
            (&a.field_id, a.kind, a.key_hash).cmp(&(&b.field_id, b.kind, b.key_hash))
        });
        emit(&norito::encode_canonical(&nonempty).unwrap());
        emit(nonempty.root().unwrap().as_ref());
    }
}
