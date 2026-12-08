use iroha_data_model::{
    block::decode_framed_signed_block,
    sumeragi_finality::{
        world_state_value_hash_v1, CertifiedResultScope, CertifiedResultV1, ConsensusSchedule,
        ScheduledSlot, WorldStateSnapshotV1,
    },
};
use std::{env, fs, io::Write, path::PathBuf};
fn emit(stdout: &mut impl Write, b: &[u8]) {
    stdout.write_all(&(b.len() as u32).to_le_bytes()).unwrap();
    stdout.write_all(b).unwrap();
}
fn main() {
    let dir = PathBuf::from(env::args_os().nth(1).unwrap());
    let height: u64 = env::args().nth(2).unwrap().parse().unwrap();
    let raw = fs::read(dir.join(format!("{height}.wire"))).unwrap();
    let block = decode_framed_signed_block(&raw).unwrap();
    let original = block.commit_certificate().unwrap().result_preimage();
    let checked = CertifiedResultV1::decode(original, CertifiedResultScope::TairaGlobal).unwrap();
    assert_eq!(checked.preimage().unwrap(), original);
    let mut changed = original.to_vec();
    changed[64] = 0x80;
    assert!(CertifiedResultV1::decode(&changed, CertifiedResultScope::TairaGlobal).is_err());
    changed = original.to_vec();
    *changed.last_mut().unwrap() ^= 2;
    assert!(CertifiedResultV1::decode(&changed, CertifiedResultScope::TairaGlobal).is_err());
    let mut stdout = std::io::stdout().lock();
    emit(&mut stdout, original);
    emit(&mut stdout, &checked.result().unwrap().0);
    let opening =
        WorldStateSnapshotV1::decode_bounded_canonical(&fs::read(dir.join("opening.nrt")).unwrap())
            .unwrap();
    let closing =
        WorldStateSnapshotV1::decode_bounded_canonical(&fs::read(dir.join("closing.nrt")).unwrap())
            .unwrap();
    emit(&mut stdout, closing.schema_hash.as_ref());
    emit(&mut stdout, opening.root().unwrap().as_ref());
    emit(&mut stdout, closing.root().unwrap().as_ref());
    let mut active = closing.clone();
    let row = active
        .entries
        .iter_mut()
        .find(|r| r.field_id == "world.sccp_parameters")
        .unwrap();
    // A complete typed World digest that differs from Option::None tests the absence claim.
    row.value_hash = world_state_value_hash_v1(&Some(1u64)).unwrap();
    emit(&mut stdout, &norito::encode_canonical(&active).unwrap());
    emit(&mut stdout, active.root().unwrap().as_ref());
    let retained = fs::read(dir.join("closing-consensus-schedule.bare")).unwrap();
    let window: ConsensusSchedule = norito::codec::decode_adaptive(&retained).unwrap();
    assert_eq!(
        norito::codec::encode_adaptive(&UncheckedWindow {
            entries: window.entries().to_vec()
        }),
        retained
    );
    for retry in [true, false] {
        let mut entries = window.entries().to_vec();
        let ScheduledSlot::Ready(slot) = &mut entries[1] else {
            panic!("expected ordinary window")
        };
        if retry {
            slot.params.payload_retry_interval_ms = 0;
        } else {
            slot.params.max_block_bytes = 16 * 1024 * 1024 + 1;
        }
        assert!(slot.params.validate().is_err());
        assert!(ConsensusSchedule::from_owned_entries(entries.clone()).is_err());
        let bad = UncheckedWindow { entries };
        let mut invalid = closing.clone();
        let cell = invalid
            .entries
            .iter_mut()
            .find(|r| r.field_id == "world.consensus_schedule")
            .unwrap();
        cell.value_hash = world_state_value_hash_v1(&bad).unwrap();
        emit(&mut stdout, &norito::codec::encode_adaptive(&bad));
        emit(&mut stdout, &norito::encode_canonical(&invalid).unwrap());
        emit(&mut stdout, invalid.root().unwrap().as_ref());
    }
}

#[derive(norito::derive::NoritoSerialize)]
struct UncheckedWindow {
    entries: Vec<ScheduledSlot>,
}
