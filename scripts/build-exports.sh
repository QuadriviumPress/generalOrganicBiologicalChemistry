#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec bash node_modules/@quadriviumpress/myst-tools/build-exports.sh --xelatex general-organic-biological-chemistry "$@"
