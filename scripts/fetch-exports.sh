#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec node_modules/.bin/myst-tools fetch-exports general-organic-biological-chemistry
