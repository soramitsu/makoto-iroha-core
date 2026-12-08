//! Compute complete typed leaf commitments from the events retained by stock execution.
use iroha_crypto::{HashOf, MerkleTree};
use iroha_data_model::events::{
    EventBox,
    time::{TimeEvent, TimeInterval},
};
use std::time::Duration;
use std::{env, fs, io::Write};

fn commitment(group: &[EventBox]) {
    let digest =
        MerkleTree::<EventBox>::root_from_typed_leaves(group.iter().map(HashOf::new)).unwrap();
    std::io::stdout()
        .write_all(&(group.len() as u64).to_le_bytes())
        .unwrap();
    std::io::stdout().write_all(digest.as_ref()).unwrap();
}

fn main() {
    let original = fs::read(env::args_os().nth(1).unwrap()).unwrap();
    let mut events: Vec<EventBox> =
        norito::decode_canonical_for_admission(&original, norito::canonical_decode_limits(1 << 20))
            .unwrap();
    commitment(&events);
    let parent: u64 = env::args().nth(2).unwrap().parse().unwrap();
    let tip: u64 = env::args().nth(3).unwrap().parse().unwrap();
    if env::args().nth(4).as_deref() == Some("handlers") {
        assert!(!events.iter().any(|e| matches!(e, EventBox::Time(_))));
        events.push(EventBox::Time(TimeEvent {
            interval: TimeInterval::new(
                Duration::from_millis(parent),
                Duration::from_millis(tip - parent),
            ),
        }));
    }
    let mut reversed = events.clone();
    reversed.swap(0, 1);
    let omitted = &events[1..];
    let mut clamped = events.clone();
    assert!(matches!(clamped.last().unwrap(), EventBox::Time(_)));
    *clamped.last_mut().unwrap() = EventBox::Time(TimeEvent {
        interval: TimeInterval::new(Duration::from_millis(tip), Duration::ZERO),
    });
    for group in [
        events.as_slice(),
        reversed.as_slice(),
        omitted,
        clamped.as_slice(),
    ] {
        commitment(group);
    }
}
