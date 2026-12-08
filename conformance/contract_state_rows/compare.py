"""Check scoped Rust World table keys, complete roots and original stored values."""
from pathlib import Path
import argparse
import subprocess
import tempfile

here = Path(__file__).resolve().parent
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--kamotsu", required=True, type=Path)
p.add_argument("--world", required=True, type=Path)
p.add_argument("--rustc", default="rustc")
for crate in ("iroha_crypto","iroha_model_base","iroha_data_model","norito"):
    p.add_argument("--"+crate.replace("_","-")+"-rlib", required=True, type=Path)
args = p.parse_args()
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp)/"original-rows"
    command = [args.rustc,"--edition=2024"]
    for crate in ("iroha_crypto","iroha_model_base","iroha_data_model","norito"):
        lib = getattr(args,crate+"_rlib").resolve(strict=True)
        command.extend(["-L",f"dependency={lib.parent}","--extern",f"{crate}={lib}"])
    subprocess.run(command+[here/"reference.rs","-o",binary],check=True)
    evidence = subprocess.check_output([binary,args.world.resolve(strict=True)])
    subprocess.run([args.kamotsu.resolve(),"--package",here,"build"],check=True)
    result=subprocess.run([here/"target/debug/contract_state_rows_cases"],input=evidence,capture_output=True)
    if result.returncode or result.stdout.strip()!=b"72":
        raise RuntimeError((result.returncode,result.stdout,result.stderr))
    print("72 scoped World root, presence, absence and original-value comparisons matched Rust.")
