"""Run the release checks without model calls. Use --lean for the Lean files."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
LEAN_FILES = ("Recheck.lean", "sensitivity.lean", "boundary.lean",
              "History.lean", "VerifiedRepair.lean")


def run(args, directory=ROOT):
    subprocess.run(args, cwd=directory, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", action="store_true", help="also require Lean 4.19.0")
    args = parser.parse_args()
    python = [sys.executable, "-B", "-X", "utf8"]
    run(python + ["-m", "unittest", "-q", "test_room"], ROOT / "framework")
    for script in ("replay/replay.py", "repair/replay.py"):
        print(f"\n== {script} ==", flush=True)
        run(python + [script])
    if args.lean:
        lean = os.getenv("LEAN_EXE") or shutil.which("lean")
        if not lean:
            parser.error("Install Lean 4.19.0 or point LEAN_EXE to the lean executable")
        directory = ROOT / "lean"
        version = subprocess.check_output([lean, "--version"], cwd=directory, text=True)
        if "version 4.19.0," not in version:
            parser.error(f"Expected Lean 4.19.0. Found: {version.strip()}")
        for name in LEAN_FILES:
            print(f"\n== {name} ==", flush=True)
            run([lean, "-j1", name], directory)
    print("\nChecks passed." if args.lean else "\nPython checks passed. Lean checks skipped.")


if __name__ == "__main__":
    main()
