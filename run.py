"""Build and run the portable RTL regression from any working directory."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
from software.vectors import CASES, generate

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"


def compile_tb(name):
    image = BUILD / (name + ".vvp")
    subprocess.run(["iverilog", "-g2012", "-s", name, "-o", str(image),
                    "-f", "rtl/files.f", f"tb/{name}.sv"], cwd=ROOT, check=True)
    return image


def simulate(image, directory, *args):
    result = subprocess.run(["vvp", str(image), *args], cwd=directory,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace", timeout=60)
    print(result.stdout.rstrip())
    if result.returncode or not any(line.startswith("PASS:") for line in result.stdout.splitlines()):
        raise SystemExit("RTL simulation failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", default="all", choices=("all", "units", *CASES))
    parser.add_argument("--iss-only", action="store_true", help="Generate firmware and run Python checks only")
    parser.add_argument("--waves", action="store_true", help="Save CPU waveforms in build/<case>/wave.vcd")
    args = parser.parse_args()
    if args.iss_only and (args.case == "units" or args.waves):
        parser.error("--iss-only is incompatible with units or --waves")
    if not args.iss_only and not all(shutil.which(x) for x in ("iverilog", "vvp")):
        parser.error("Install Icarus Verilog and add iverilog and vvp to PATH, or use --iss-only")
    BUILD.mkdir(exist_ok=True)
    if not args.iss_only and args.case in ("all", "units"):
        simulate(compile_tb("tb_units"), BUILD)
        if args.case == "units":
            return
    image = None if args.iss_only else compile_tb("tb_cpu")
    for name in CASES if args.case == "all" else [args.case]:
        directory = BUILD / name
        count, pc, steps = generate(name, directory)
        print(f"[{name}] ISS PASS ({steps} instructions)", flush=True)
        if image:
            flags = ["+waves"] if args.waves else []
            simulate(image, directory, f"+COUNT={count}", f"+PC={pc}", *flags)


if __name__ == "__main__":
    main()
