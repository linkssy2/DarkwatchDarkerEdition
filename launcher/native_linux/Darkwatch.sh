#!/bin/sh
set -eu
if ! command -v python3 >/dev/null 2>&1; then
    printf '%s\n' 'Install Python 3.9 or newer, then start Darkwatch again.' >&2
    exit 1
fi
base=$(dirname -- "$(readlink -f -- "$0")")
exec python3 -I -B "$base/support/native_setup.py" "$@"
