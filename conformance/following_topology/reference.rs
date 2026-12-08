use iroha_core::sumeragi::{
    crypto::{BlsCrypto, KeyPairSigner},
    test_chain::fixture_keys,
};
use iroha_data_model::{
    block::decode_framed_signed_block,
    sumeragi_finality::{
        CertifiedResultScope, CertifiedResultV1, ConsensusSchedule, WorldStateSnapshotV1,
    },
};
use iroha_sumeragi::{
    crypto::{Signer, Verifier, form_qc},
    message::{Qc, Vote, VoteKind},
    preimage::att_digest,
    topology::{Topology, initial_stage},
    types::Signature,
};
use std::{
    env, fs,
    io::{self, Write},
    path::PathBuf,
};
fn sized(out: &mut impl Write, bytes: &[u8]) {
    out.write_all(&(bytes.len() as u32).to_le_bytes()).unwrap();
    out.write_all(bytes).unwrap();
}
fn main() {
    let d = PathBuf::from(env::args_os().nth(1).unwrap());
    let next = d.join("height-3");
    let block = decode_framed_signed_block(&fs::read(d.join("2.wire")).unwrap()).unwrap();
    let cert = block.commit_certificate().unwrap();
    let original: Qc = norito::decode_canonical(cert.commit_qc()).unwrap();
    let raw = cert.result_preimage();
    let checked = CertifiedResultV1::decode(raw, CertifiedResultScope::TairaGlobal).unwrap();
    assert_eq!(checked.result().unwrap(), original.result);
    let schedule = fs::read(d.join("consensus-schedule.bare")).unwrap();
    let initial: ConsensusSchedule = norito::codec::decode_adaptive(&schedule).unwrap();
    let retained = fs::read(next.join("consensus-schedule.bare")).unwrap();
    let stored: ConsensusSchedule = norito::codec::decode_adaptive(&retained).unwrap();
    let h2 = initial.ready(2).unwrap();
    let h3 = stored.ready(3).unwrap();
    let prior = h2.height_config().unwrap();
    let successor = h3.height_config().unwrap();
    assert_eq!(prior.epoch.id, successor.epoch.id);
    let network = *h2.epoch.network_id.as_bytes();
    let crypto = BlsCrypto::new();
    for member in &h2.epoch.committee {
        crypto
            .admit(member.validator.public_key(), &member.proof_of_possession)
            .unwrap();
    }
    let voter = Verifier::new(
        &crypto,
        &original.instance,
        &prior.epoch.id,
        &prior.committee,
    );
    voter.verify_qc(&original).unwrap();
    let p = Topology::compute(
        &crypto,
        &original.instance,
        &prior.epoch,
        &prior.committee,
        2,
        1,
        128,
        &[],
    );
    let s = Topology::compute(
        &crypto,
        &original.instance,
        &successor.epoch,
        &successor.committee,
        3,
        1,
        128,
        &[],
    );
    assert!(p.demoted().is_empty() && s.demoted().is_empty());
    let keys = fixture_keys();
    let sign_for = |height: u64, digest, view: u64, kind: VoteKind, indices: &[u32]| {
        let votes: Vec<_> = indices
            .iter()
            .map(|&idx| {
                let key = keys
                    .iter()
                    .find(|v| {
                        v.public_key() == h2.epoch.committee[idx as usize].validator.public_key()
                    })
                    .unwrap();
                let mut v = Vote {
                    kind,
                    instance: original.instance,
                    epoch: prior.epoch.id,
                    height,
                    view,
                    block_hash: original.block_hash,
                    result: digest,
                    signer: idx,
                    sig: Signature([0; 96]),
                };
                v.sig = KeyPairSigner::new(key)
                    .unwrap()
                    .sign(&v.preimage())
                    .unwrap();
                v
            })
            .collect();
        let refs: Vec<_> = votes.iter().collect();
        let qc = form_qc(&crypto, prior.committee.n(), &refs).unwrap();
        voter.verify_qc(&qc).unwrap();
        qc
    };
    let sign = |view, kind, indices: &[u32]| sign_for(2, original.result, view, kind, indices);
    let stage0 = sign(0, VoteKind::Commit, p.round(0).set_a());
    let mut expanded = p.round(0).set_a().to_vec();
    expanded[0] = p.round(0).set_b()[0];
    expanded.sort();
    let stage1 = sign(0, VoteKind::Commit, &expanded);
    let delayed = sign(1, VoteKind::Commit, p.round(1).set_a());
    let last = sign(u64::MAX, VoteKind::Commit, p.round(u64::MAX).set_a());
    let prepared = sign(0, VoteKind::Prepare, p.round(0).set_a());
    assert_eq!(initial_stage(&p, Some(&stage0)), 0);
    assert_eq!(initial_stage(&p, Some(&stage1)), 1);
    let mut damaged = stage1.clone();
    damaged.agg_sig.0[0] ^= 2;
    assert!(voter.verify_qc(&damaged).is_err());
    let gen_world = fs::read(d.join("opening.nrt")).unwrap();
    let world = fs::read(next.join("opening.nrt")).unwrap();
    let opening = WorldStateSnapshotV1::decode_bounded_canonical(&gen_world).unwrap();
    let post = WorldStateSnapshotV1::decode_bounded_canonical(&world).unwrap();
    assert_ne!(post.root().unwrap(), opening.root().unwrap());
    assert_eq!(post.schema_hash, opening.schema_hash);
    let mut out = io::stdout().lock();
    for value in [
        original.instance.0,
        network,
        opening.schema_hash.into(),
        opening.root().unwrap().into(),
        original.block_hash.0,
        original.result.0,
    ] {
        out.write_all(&value).unwrap();
    }
    for bytes in [
        &gen_world,
        &schedule,
        &fs::read(d.join("parameters.bare")).unwrap(),
        &world,
        &retained,
        &fs::read(next.join("parameters.bare")).unwrap(),
        &raw.to_vec(),
    ] {
        sized(&mut out, bytes);
    }
    // The alternate lag-two records are valid in isolation, but are absent from the committed World.
    let different = |later: bool| {
        let (header, mut body) = checked.clone().into_parts();
        let slot = if later {
            &mut body.schedule.after_next
        } else {
            &mut body.schedule.next
        };
        let iroha_data_model::sumeragi_finality::ScheduledSlot::Ready(slot) = slot else {
            unreachable!()
        };
        slot.params.block_time_ms += 1;
        assert_ne!(&slot.params, &stored.ready(slot.height).unwrap().params);
        let alternate =
            CertifiedResultV1::new(header, body, CertifiedResultScope::TairaGlobal).unwrap();
        let digest = alternate.result().unwrap();
        (
            alternate.preimage().unwrap(),
            sign_for(2, digest, 0, VoteKind::Commit, p.round(0).set_a()),
        )
    };
    let (earlier_wire, earlier) = different(false);
    let (later_wire, later) = different(true);
    let cases = [
        (0, &original, Some(&original), false),
        (0, &stage0, Some(&stage1), false),
        (0, &stage1, Some(&stage0), false),
        (0, &delayed, Some(&last), false),
        (0, &last, Some(&delayed), false),
        (0, &prepared, Some(&original), false),
        (0, &damaged, Some(&stage0), false),
        (0, &stage0, Some(&damaged), false),
        (0, &stage0, Some(&prepared), false),
        (0, &stage0, None, false),
        (0, &stage0, Some(&stage1), true),
        (1, &stage0, Some(&stage1), false),
        (2, &stage0, Some(&stage1), false),
        (3, &stage0, Some(&stage1), false),
        (4, &stage0, Some(&stage1), false),
        (5, &stage0, Some(&stage1), false),
        (6, &stage0, Some(&stage1), false),
        (7, &stage0, Some(&stage1), false),
        (8, &earlier, Some(&earlier), false),
        (9, &later, Some(&later), false),
    ];
    for (m, local, attached, just) in cases {
        let changed = m == 1 || m == 2;
        let admissible = |q: &Qc| {
            q.kind == VoteKind::Commit
                && q.block_hash == original.block_hash
                && q.result
                    == if m >= 8 {
                        local.result
                    } else {
                        original.result
                    }
                && !changed
                && voter.verify_qc(q).is_ok()
        };
        let cut = m == 0 && admissible(local);
        let att = !just && attached.is_some_and(admissible);
        out.write_all(&[1, m, just as u8, cut as u8, att as u8])
            .unwrap();
        sized(&mut out, &norito::encode_canonical(local).unwrap());
        sized(
            &mut out,
            &attached
                .map(|q| norito::encode_canonical(q).unwrap())
                .unwrap_or_default(),
        );
        if m >= 8 {
            out.write_all(&local.result.0).unwrap();
            sized(&mut out, if m == 8 { &earlier_wire } else { &later_wire });
        }
        if cut {
            let r = s.round(0);
            let stage = initial_stage(&p, Some(local));
            out.write_all(&[r.leader() as u8, stage]).unwrap();
            for i in 0..s.n() {
                out.write_all(&[
                    r.in_set_a(i as u32) as u8,
                    (stage == 1 || r.in_set_a(i as u32)) as u8,
                ])
                .unwrap();
            }
        }
        if att {
            out.write_all(&att_digest(&crypto, None, attached).0)
                .unwrap();
        }
    }
    out.write_all(&[0]).unwrap();
    // No origin included a skipped leader. This subprotocol is independent of the
    // demotion window, including the height/view arithmetic near u64::MAX.
    // The retained schedule separately proves the height falls within its epoch.
    for height in [2, 3, 4, 8, 255, 256, 65_535, u64::MAX - 1, u64::MAX] {
        let t = Topology::compute(
            &crypto,
            &original.instance,
            &prior.epoch,
            &prior.committee,
            height,
            1,
            128,
            &[],
        );
        for view in [0, 7, u64::MAX] {
            let round = t.round(view);
            for outside in [false, true] {
                let mut signers = round.set_a().to_vec();
                if outside {
                    signers[0] = round.set_b()[0];
                    signers.sort();
                }
                let local = sign_for(height, original.result, view, VoteKind::Commit, &signers);
                out.write_all(&[1]).unwrap();
                out.write_all(&height.to_le_bytes()).unwrap();
                sized(&mut out, &norito::encode_canonical(&local).unwrap());
                let Some(next_height) = height.checked_add(1) else {
                    out.write_all(&[0]).unwrap();
                    continue;
                };
                let next = Topology::compute(
                    &crypto,
                    &original.instance,
                    &prior.epoch,
                    &prior.committee,
                    next_height,
                    1,
                    128,
                    &[],
                );
                let stage = initial_stage(&t, Some(&local));
                let rr = next.round(0);
                let mask = rr.set_a().iter().fold(0u32, |m, i| m | 1u32 << i);
                let eligible = if stage == 1 {
                    (1u32 << next.n()) - 1
                } else {
                    mask
                };
                out.write_all(&[1, rr.leader() as u8, stage]).unwrap();
                out.write_all(&mask.to_le_bytes()).unwrap();
                out.write_all(&eligible.to_le_bytes()).unwrap();
                out.write_all(&att_digest(&crypto, None, Some(&local)).0)
                    .unwrap();
            }
        }
    }
    out.write_all(&[0]).unwrap();
    let template: iroha_sumeragi::message::BlockHeader =
        norito::decode_canonical(&fs::read(d.join("core-header.nrt")).unwrap()).unwrap();
    // Include the immediate predecessor, late repeated seats and ties. Native
    // demoted_set ignores the recent predecessor until the next observation.
    let skipped = [
        (2u64, 0b1100u8),
        (3, 0b0010),
        (4, 0b0110),
        (9, 0b1000),
        (16, 0b0001),
        (u64::MAX - 2, 0b1010),
    ];
    let records: Vec<_> = skipped
        .iter()
        .map(|&(h, bits)| {
            let mut item = template.clone();
            item.height = h;
            item.skipped_leaders = (0u32..4)
                .filter(|seat| (bits & (1 << seat)) != 0)
                .map(|seat| prior.committee.get(seat).unwrap().clone())
                .collect();
            item
        })
        .collect();
    for height in [2u64, 3, 4, 5, 6, 7, 10, 11, 17, 18, 255, u64::MAX] {
        for window in [1u64, 2, 4, 128, u64::MAX] {
            let topo = Topology::compute(
                &crypto,
                &original.instance,
                &prior.epoch,
                &prior.committee,
                height,
                1,
                window,
                &records,
            );
            for view in [0u64, 1, 3, 4, u64::MAX] {
                out.write_all(&[1]).unwrap();
                out.write_all(&height.to_le_bytes()).unwrap();
                out.write_all(&window.to_le_bytes()).unwrap();
                out.write_all(&view.to_le_bytes()).unwrap();
                out.write_all(&[skipped.len() as u8]).unwrap();
                for (h, bits) in skipped {
                    out.write_all(&h.to_le_bytes()).unwrap();
                    out.write_all(&[bits]).unwrap();
                }
                let mask = |seats: &[u32]| seats.iter().fold(0u32, |m, s| m | 1u32 << s);
                let r = topo.round(view);
                out.write_all(&mask(topo.demoted()).to_le_bytes()).unwrap();
                out.write_all(&mask(r.set_a()).to_le_bytes()).unwrap();
                out.write_all(&[r.leader() as u8]).unwrap();
                let ordered = topo.skipped_leaders(view);
                out.write_all(&[ordered.len() as u8]).unwrap();
                for seat in ordered {
                    out.write_all(&[seat as u8]).unwrap();
                }
            }
        }
    }
    out.write_all(&[0]).unwrap();
}
