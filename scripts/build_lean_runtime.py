"""Compatibility entry point for the runtime package's low-level builder."""
from pathlib import Path
import runpy

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[1] / "runtime/build_lean_runtime.py"), run_name="__main__")
