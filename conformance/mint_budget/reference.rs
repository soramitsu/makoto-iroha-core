//! Compare the registration word, canonical Norito and repeated native consumption.
use iroha_data_model::asset::definition::{
    Mintable,
    ivm_registration::{mintable_from_word, mintable_word},
};
use norito::codec::{Decode, Encode};
use std::io::{self, Write};

fn canonical(bytes: &[u8]) -> Option<Mintable> {
    let mut cursor = bytes;
    let policy = Mintable::decode(&mut cursor).ok()?;
    (cursor.is_empty() && policy.encode() == bytes).then_some(policy)
}

fn main() -> io::Result<()> {
    let mut out = io::BufWriter::new(io::stdout().lock());
    for word in (0..=1027).chain([(u64::from(u32::MAX) << 2) | 3, (1u64 << 34) | 3, u64::MAX]) {
        let original = mintable_from_word(word).ok();
        let bytes = original.map_or_else(Vec::new, |policy| policy.encode());
        for count in [0u64, 1, 2, 3, 7, 64, 257] {
            let after = original.and_then(|mut policy| {
                for _ in 0..count {
                    policy.consume_one().ok()?;
                }
                Some(mintable_word(policy))
            });
            out.write_all(&[1])?;
            out.write_all(&word.to_le_bytes())?;
            out.write_all(&count.to_le_bytes())?;
            out.write_all(&after.unwrap_or(u64::MAX).to_le_bytes())?;
            out.write_all(&[bytes.len() as u8])?;
            out.write_all(&bytes)?;
        }
    }
    let original = Mintable::limited_from_u32(1).unwrap().encode();
    let mut variants = vec![original.clone()];
    for index in 0..original.len() {
        let mut changed = original.clone();
        changed[index] ^= 1;
        variants.push(changed);
        variants.push(original[..index].to_vec());
    }
    let mut trailing = original;
    trailing.push(0);
    variants.push(trailing);
    for bytes in variants {
        let policy = canonical(&bytes).map(mintable_word);
        out.write_all(&[2])?;
        out.write_all(&policy.unwrap_or(u64::MAX).to_le_bytes())?;
        out.write_all(&[bytes.len() as u8])?;
        out.write_all(&bytes)?;
    }
    out.write_all(&[0])?;
    out.flush()
}
