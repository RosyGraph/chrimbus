"""Run every individual v0 example generator."""

import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent


def main():
    generators = sorted(
        path for path in HERE.glob("generate_v0_*.py")
        if path.name not in {"generate_v0_patterns.py", "generate_v0_example.py"}
    )
    for generator in generators:
        subprocess.run([sys.executable, str(generator)], check=True)


if __name__ == "__main__":
    main()
