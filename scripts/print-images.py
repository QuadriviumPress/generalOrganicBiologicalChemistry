#!/usr/bin/env python3
"""Swap AVIF references to JPEG originals for print, then restore Markdown."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
STAMP = ROOT / "_build" / "print-images.json"
SKIP = {"node_modules", "_build", ".generated", "source", "work"}


def markdown_files():
    for path in ROOT.rglob("*.md"):
        if any(part in SKIP for part in path.relative_to(ROOT).parts):
            continue
        yield path


def jpeg_for(avif: Path) -> Path | None:
    for suffix in (".jpg", ".jpeg", ".JPG", ".JPEG"):
        candidate = avif.with_suffix(suffix)
        if candidate.exists():
            return candidate
    return None


def prepare():
    mapping = {}
    for md in markdown_files():
        text = md.read_text()
        new = text
        for avif in ROOT.rglob("*.avif"):
            if any(part in SKIP for part in avif.relative_to(ROOT).parts):
                continue
            jpeg = jpeg_for(avif)
            if jpeg is None:
                continue
            new = new.replace(avif.relative_to(ROOT).as_posix(), jpeg.relative_to(ROOT).as_posix())
            new = new.replace(avif.name, jpeg.name)
        if new != text:
            mapping[md.relative_to(ROOT).as_posix()] = text
            md.write_text(new)
    STAMP.parent.mkdir(parents=True, exist_ok=True)
    import json
    STAMP.write_text(json.dumps(mapping))


def restore():
    if not STAMP.exists():
        return
    import json
    mapping = json.loads(STAMP.read_text())
    for rel, text in mapping.items():
        (ROOT / rel).write_text(text)
    STAMP.unlink()


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "prepare":
        prepare()
    elif action == "restore":
        restore()
    else:
        raise SystemExit("Expected prepare or restore")
