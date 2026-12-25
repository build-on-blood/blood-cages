#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
root=$(CDPATH= cd -- "$here/../.." && pwd)
rel="cages/prompt-guard/dist/libprompt_guard.so"
lib="$root/$rel"
cc_bin=${CC:-clang}
out=${OUT:-"${TMPDIR:-/tmp}/bob_call_prompt_guard"}
"$cc_bin" -O2 -std=c11 -Wall -Wextra -Werror -o "$out" "$here/call_prompt_guard.c" -ldl
cd "$root"
"$out" "$rel"
