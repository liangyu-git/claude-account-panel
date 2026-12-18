#!/bin/bash
set -euo pipefail
cap_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$cap_root/scripts/build-app.sh" "$@"
