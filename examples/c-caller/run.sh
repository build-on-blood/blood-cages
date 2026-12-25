#!/bin/sh
# Build and run the C dlopen caller for spend-cap-guard.
# Usage (from the repository root): sh examples/c-caller/run.sh
# Optional: CC=clang OUT=/tmp/call_spend_cap sh examples/c-caller/run.sh
set -eu

here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
root=$(CDPATH= cd -- "$here/../.." && pwd)
rel="cages/spend-cap-guard/dist/libspend_cap_guard.so"
lib="$root/$rel"
cc_bin=${CC:-clang}
out=${OUT:-"${TMPDIR:-/tmp}/bob_call_spend_cap"}

if [ ! -f "$lib" ]; then
    echo "missing $lib; build the cage first: python3 scripts/verify_cage.py cages/spend-cap-guard" >&2
    exit 1
fi

"$cc_bin" -O2 -std=c11 -Wall -Wextra -Werror -o "$out" "$here/call_spend_cap.c" -ldl
echo "compiled with: $cc_bin -O2 -std=c11 -Wall -Wextra -Werror"
# Run from the repository root and pass a repository-relative path so output has no machine paths.
cd "$root"
"$out" "$rel"
