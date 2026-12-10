//! Print the Initial executor's CanTransferAsset normalization result for each JSON line on stdin.
use iroha_data_model::permission::Permission;
use iroha_executor_data_model::permission::asset::CanTransferAsset;
use iroha_primitives::json::Json;
use std::io::BufRead;

fn main() {
    for line in std::io::stdin().lock().lines() {
        let raw = line.unwrap();
        let json = match Json::from_raw_json(raw.clone()) {
            Ok(j) => j,
            Err(e) => {
                println!("JSON\t{raw}\t{e:?}");
                continue;
            }
        };
        let canonical = json.get() == raw.as_str();
        let permission = Permission::new("CanTransferAsset".parse().unwrap(), json);
        match CanTransferAsset::try_from(&permission) {
            Ok(token) => {
                let normalized: Permission = token.into();
                println!("OK\t{raw}\t{canonical}\t{}", normalized.payload().get());
            }
            Err(err) => println!(
                "ERR\t{raw}\t{canonical}\t{}",
                format!("{permission:?}: Invalid permission payload ({err:?})")
            ),
        }
    }
}
