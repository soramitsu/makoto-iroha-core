//! Recheck each exported original against the certified Rust block.
use iroha_crypto::{HashOf, MerkleTree};
use iroha_data_model::block::{decode_framed_signed_block, execution_output::ExecutionOutputV1};
use std::{env, fs, io::Write, path::PathBuf};

fn main() {
    let dir = PathBuf::from(env::args_os().nth(1).unwrap());
    let height: u64 = env::args().nth(2).unwrap().parse().unwrap();
    let bytes = fs::read(dir.join(format!("{height}.wire"))).unwrap();
    let block = decode_framed_signed_block(&bytes).unwrap();
    let mut inputs = Vec::new();
    let mut outputs = Vec::new();
    let mut stdout = std::io::stdout().lock();
    for (index, (entry, output)) in block
        .network_entrypoints()
        .zip(block.execution_outputs())
        .enumerate()
    {
        let input_wire = fs::read(dir.join(format!("input-{index}.bare"))).unwrap();
        let output_wire = fs::read(dir.join(format!("output-{index}.bare"))).unwrap();
        let receipt_wire = fs::read(dir.join(format!("receipt-{index}.bare"))).unwrap();
        assert_eq!(norito::codec::encode_adaptive(entry), input_wire);
        assert_eq!(norito::codec::encode_adaptive(output), output_wire);
        let receipt = output.result().nexus_fee_receipt().unwrap();
        receipt.validate_for_network_input(entry, height).unwrap();
        assert!(receipt
            .validate_for_network_input(entry, height + 1)
            .is_err());
        assert_eq!(norito::codec::encode_adaptive(receipt), receipt_wire);
        inputs.push(entry.hash());
        outputs.push(HashOf::new(output));
        stdout.write_all(inputs[index].as_ref()).unwrap();
        stdout.write_all(outputs[index].as_ref()).unwrap();
        // Bind Network input ordinal independently of the encoded transaction.
        let mut changed = output.clone();
        let ExecutionOutputV1::Network(ref mut row) = changed else {
            panic!("expected NetworkV1")
        };
        row.input_index += 1;
        let changed = norito::codec::encode_adaptive(&changed);
        stdout
            .write_all(&(changed.len() as u32).to_le_bytes())
            .unwrap();
        stdout.write_all(&changed).unwrap();
    }
    assert_eq!(inputs.len(), block.network_entrypoints().len());
    assert_eq!(outputs.len(), block.execution_outputs().len());
    for reversed in [false, true] {
        if reversed {
            inputs.reverse();
            outputs.reverse();
        }
        let a = MerkleTree::root_from_typed_leaves(inputs.iter().copied()).unwrap();
        let b = MerkleTree::root_from_typed_leaves(outputs.iter().copied()).unwrap();
        stdout.write_all(a.as_ref()).unwrap();
        stdout.write_all(b.as_ref()).unwrap();
    }
}
