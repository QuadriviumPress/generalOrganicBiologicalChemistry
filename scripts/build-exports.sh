#!/usr/bin/env bash
# Build the PDF and Word editions. Print uses JPEG/PNG originals when a chapter
# points at a sibling AVIF, then restores the website sources.
set -euo pipefail
cd "$(dirname "$0")/.."
slug=general-organic-biological-chemistry
mode=${1:-all}
case "$mode" in
  pdf|docx|all|book) ;;
  *) echo "Expected pdf|docx|all" >&2; exit 2 ;;
esac

python3 scripts/print-images.py prepare
restore() { python3 scripts/print-images.py restore; }
trap restore EXIT

unset DISPLAY WAYLAND_DISPLAY
export DBUS_SESSION_BUS_ADDRESS=unix:path=/dev/null
export MYST_PRINT=full
mkdir -p exports
npx myst build --tex || true
python3 scripts/print-floats.py "exports/${slug}_pdf_tex"
(
  cd "exports/${slug}_pdf_tex"
  latexmk -xelatex -interaction=nonstopmode -f "$slug.tex" || true
  if [[ ! -s "$slug.pdf" ]]; then
    echo "PDF build did not create $slug.pdf" >&2
    exit 1
  fi
  pdfinfo "$slug.pdf" >/dev/null
  cp "$slug.pdf" "../$slug.pdf"
)
if [[ "$mode" != pdf ]]; then
  python3 scripts/sanitize-docx.py "exports/${slug}_pdf_tex"
  python3 scripts/tex-to-docx.py
fi
if [[ ! -s "exports/$slug.pdf" ]]; then
  echo "PDF build did not create exports/$slug.pdf" >&2
  exit 1
fi
pdfinfo "exports/$slug.pdf" >/dev/null
cp "exports/$slug.pdf" "exports/$slug-student.pdf"
ls -lh "exports/$slug.pdf" exports/*.docx 2>/dev/null || ls -lh "exports/$slug.pdf"
