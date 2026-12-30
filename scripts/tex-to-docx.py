#!/usr/bin/env python3
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "node_modules/@quadriviumpress/myst-tools"))
from tex_to_docx import main

if __name__ == "__main__":
    raise SystemExit(main('general-organic-biological-chemistry', numbered=False))
