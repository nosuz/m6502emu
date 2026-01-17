#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

exec env PYTHONPATH="${ROOT_DIR}" python -m m6502emu "$@"
