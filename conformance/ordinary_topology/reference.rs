use iroha_crypto::Hash;
use iroha_data_model::{
    parameter::{
        Parameter, Parameters,
        system::{ConsensusMode, SumeragiParameter, validate_max_clock_drift_ms},
    },
    sumeragi_finality::{
        ConsensusSchedule, ScheduledSlot, WorldStateSnapshotV1, world_state_value_hash_v1,
    },
};
use iroha_sumeragi::{
    crypto::{AggregationError, Crypto},
    message::BlockHeader,
    topology::Topology,
    types::{AggregateSignature, Hash32, PublicKey, Signature},
};
use std::{
    env, fs,
    io::{self, Write},
    path::PathBuf,
};

// Topology reads only Crypto::hash; this delegates to the exact hash used by the native BlsCrypto.
struct ChainHash;
impl Crypto for ChainHash {
    fn hash_chunks(&self, chunks: &[&[u8]]) -> Hash32 {
        Hash32(Hash::new_from_chunks(chunks).into())
    }
    fn verify(&self, _: &PublicKey, _: &[u8], _: &Signature) -> bool {
        unreachable!()
    }
    fn aggregate(&self, _: &[Signature]) -> Result<AggregateSignature, AggregationError> {
        unreachable!()
    }
    fn verify_aggregate(&self, _: &[&PublicKey], _: &[u8], _: &AggregateSignature) -> bool {
        unreachable!()
    }
    fn verify_aggregate_multi(
        &self,
        _: &[(Vec<&PublicKey>, Vec<u8>)],
        _: &AggregateSignature,
    ) -> bool {
        unreachable!()
    }
}
#[derive(norito::derive::NoritoSerialize)]
struct Window {
    entries: Vec<ScheduledSlot>,
}
fn sized(out: &mut impl Write, bytes: &[u8]) {
    out.write_all(&(bytes.len() as u32).to_le_bytes()).unwrap();
    out.write_all(bytes).unwrap();
}
fn main() {
    let d = PathBuf::from(env::args_os().nth(1).unwrap());
    let original =
        WorldStateSnapshotV1::decode_bounded_canonical(&fs::read(d.join("opening.nrt")).unwrap())
            .unwrap();
    let schedule: ConsensusSchedule =
        norito::codec::decode_adaptive(&fs::read(d.join("consensus-schedule.bare")).unwrap())
            .unwrap();
    let params: Parameters =
        norito::codec::decode_adaptive(&fs::read(d.join("parameters.bare")).unwrap()).unwrap();
    let fresh = env::args_os().nth(2).map(PathBuf::from);
    let path = fresh.clone().unwrap_or_else(|| d.join("core-header.nrt"));
    let header: BlockHeader = norito::decode_canonical(&fs::read(path).unwrap()).unwrap();
    let genesis = iroha_data_model::block::decode_framed_signed_block(
        &fs::read(d.join("genesis.wire")).unwrap(),
    )
    .unwrap();
    let signed =
        iroha_data_model::sumeragi_finality::signed_genesis_consensus_metadata(&genesis).unwrap();
    let network = iroha_data_model::NetworkId::from_genesis_hash(genesis.hash());
    let instance = signed
        .sumeragi_context
        .root_scope
        .instance_id(&ChainHash, network, "sumeragi-certified-test-chain")
        .unwrap();
    assert_eq!(instance, header.instance);
    let mut out = io::stdout().lock();
    let cases = if fresh.is_some() { 1 } else { 20 };
    for case in 0..cases {
        let mut world = original.clone();
        let mut entries = schedule.entries().to_vec();
        let mut parameters = params.clone();
        for (i, entry) in entries.iter_mut().enumerate() {
            let ScheduledSlot::Ready(s) = entry else {
                unreachable!()
            };
            match case {
                1..=6 => {
                    s.epoch.leader_seed = [case as u8; 32];
                    if case == 6 {
                        s.epoch.da_layout.chunk_size_bytes /= 2;
                    }
                }
                7 => {
                    s.epoch.mode = ConsensusMode::Npos;
                    s.epoch.authorization.last_height = 3600;
                }
                8 => {
                    s.params.block_time_ms = 27;
                    s.params.payload_retry_interval_ms = 19_000 + i as u64;
                    s.params.max_block_bytes = 12345;
                }
                9 => {
                    if i == 1 {
                        s.epoch.leader_seed = [9; 32];
                    }
                }
                10 => s.epoch.leader_seed = [0; 32],
                11 => s.epoch.committee.swap(0, 1),
                12 => {
                    let other = s.epoch.committee[1].clone();
                    s.epoch.committee[0] = other;
                }
                13 => s.epoch.authorization.authority_generation += 1,
                14 => s.epoch.da_layout.data_shards = 0,
                15 => {
                    if i == 0 {
                        s.params.payload_retry_interval_ms = 0;
                    }
                }
                16 => {
                    if i == 2 {
                        s.params.max_block_bytes = 16 * 1024 * 1024 + 1;
                    }
                }
                _ => {}
            }
        }
        if case == 8 {
            parameters.set_parameter(Parameter::Sumeragi(SumeragiParameter::MaxClockDriftMs(
                60000,
            )));
        }
        if case == 17 {
            parameters.set_parameter(Parameter::Sumeragi(SumeragiParameter::MaxClockDriftMs(
                60001,
            )));
        }
        let slot = schedule.ready(2).unwrap();
        let network: [u8; 32] = *slot.epoch.network_id.as_bytes();
        let trusted = ConsensusSchedule::from_owned_entries(entries.clone());
        let valid = case < 9;
        assert_eq!(trusted.is_ok(), !(9..=16).contains(&case));
        assert_eq!(
            validate_max_clock_drift_ms(parameters.sumeragi().max_clock_drift_ms()).is_ok(),
            case != 17
        );
        let window = Window { entries };
        for row in &mut world.entries {
            match row.field_id.as_str() {
                "world.consensus_schedule" => {
                    row.value_hash = world_state_value_hash_v1(&window).unwrap()
                }
                "world.parameters" => {
                    row.value_hash = world_state_value_hash_v1(&parameters).unwrap()
                }
                _ => {}
            }
        }
        let mut root: [u8; 32] = world.root().unwrap().into();
        if case == 18 {
            root[0] ^= 2;
            assert_ne!(root, <[u8; 32]>::from(world.root().unwrap()));
        }
        let parent = if case == 19 { [0; 32] } else { network };
        out.write_all(&[if valid { 1 } else { 2 }]).unwrap();
        for h in [instance.0, network, parent, world.schema_hash.into(), root] {
            out.write_all(&h).unwrap();
        }
        sized(&mut out, &norito::encode_canonical(&world).unwrap());
        sized(&mut out, &norito::codec::encode_adaptive(&window));
        sized(&mut out, &norito::codec::encode_adaptive(&parameters));
        if valid {
            let validated = trusted.unwrap();
            let sc = validated.ready(2).unwrap();
            let height = sc.height_config().unwrap();
            let topo = Topology::compute(
                &ChainHash,
                &instance,
                &height.epoch,
                &height.committee,
                2,
                1,
                parameters
                    .sumeragi()
                    .parameters()
                    .find_map(|p| match p {
                        SumeragiParameter::DemotionWindow(w) => Some(w.get()),
                        _ => None,
                    })
                    .unwrap(),
                &[],
            );
            assert!(topo.demoted().is_empty());
            let round = topo.round(0);
            if fresh.is_some() {
                assert_eq!((header.height, header.origin_view), (2, 0));
                assert_eq!(round.leader(), header.proposer);
            }
            out.write_all(&height.epoch.id.context.0).unwrap();
            out.write_all(&[
                topo.n() as u8,
                round.leader() as u8,
                header.proposer as u8,
                u8::from(round.leader() == header.proposer),
            ])
            .unwrap();
            for x in topo.permutation() {
                out.write_all(&[*x as u8]).unwrap();
            }
            for i in 0..topo.n() {
                out.write_all(&[round.in_set_a(i as u32) as u8]).unwrap();
            }
            let counted = iroha_sumeragi::preimage::committee_digest_preimage(&height.committee);
            sized(
                &mut out,
                &counted[iroha_sumeragi::preimage::TAG_COMMITTEE.len()..],
            );
            let layout = &height.epoch.da_layout;
            for v in [
                u64::from(layout.chunk_size_bytes),
                u64::from(layout.data_shards),
                u64::from(layout.parity_shards),
                layout.max_payload_size_bytes,
                u64::from(layout.max_chunk_count),
                u64::from(sc.params.max_block_bytes),
                sc.params.block_time_ms,
                sc.params.payload_retry_interval_ms,
                parameters.sumeragi().max_clock_drift_ms(),
            ] {
                out.write_all(&v.to_le_bytes()).unwrap();
            }
        }
    }
    out.write_all(&[0]).unwrap();
}
