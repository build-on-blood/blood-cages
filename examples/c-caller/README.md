# C dlopen caller for spend-cap-guard

A minimal C host that loads `cages/spend-cap-guard/dist/libspend_cap_guard.so` at runtime with `dlopen`, resolves the Blood runtime and cage exports with `dlsym`, and calls them directly through the C ABI. It shows that a cage can be used from C without Python.

## Files

- `call_spend_cap.c`: the caller. It calls `blood_thread_enter()` before the first export and `blood_thread_leave()` afterwards, checks `bob_spend_check`, `bob_spend_batch_check`, and `bob_spend_remaining` against exact expected values, compares a 2352-case grid with an independent C reference, and checks the NULL-slice trap firewall and recovery.
- `run.sh`: compiles with `clang -O2 -std=c11 -Wall -Wextra -Werror` and runs the caller against the committed `dist/` library.

## Build and run

From the repository root (requires Clang):

```sh
sh examples/c-caller/run.sh
```

## Decision codes

`0` ALLOW, `1` DENY_ZERO_AMOUNT, `2` DENY_OVER_CAP, `3` DENY_OVERFLOW, `4` DENY_ZERO_CAP, `5` DENY_TOO_MANY. See [cages/spend-cap-guard/README.md](../../cages/spend-cap-guard/README.md).

## Measured output

Evidence class: **MEASURED**. Compiler: Debian clang version 19.1.7 (3+b1). Library: `libspend_cap_guard.so`, SHA256 `48b5c6df9163bd429cf5d7426e0253f43af90ee0bf7ea7334a750ce47e2e409a`, built with `blood 0.0.22 (#22a8a91f, store vintage #97d9c993)`. Host: Linux x86_64.

```text
compiled with: clang -O2 -std=c11 -Wall -Wextra -Werror
ok   dlopen cages/spend-cap-guard/dist/libspend_cap_guard.so
ok   dlsym blood_thread_enter
ok   dlsym blood_thread_leave
ok   dlsym blood_last_trap_code
ok   dlsym blood_last_trap_msg
ok   dlsym bob_spend_check
ok   dlsym bob_spend_batch_check
ok   dlsym bob_spend_remaining
ok   blood_thread_enter(): got 0 want 0
ok   bob_spend_check(250, 500, 1000) allow: got 0 want 0
ok   bob_spend_check(500, 500, 1000) lands on cap: got 0 want 0
ok   bob_spend_check(501, 500, 1000) over cap: got 2 want 2
ok   bob_spend_check(0, 0, 1000) zero amount: got 1 want 1
ok   bob_spend_check(1, 0, 0) zero cap: got 4 want 4
ok   bob_spend_check(1, 2000, 1000) already over cap: got 2 want 2
ok   bob_spend_check(10, U64_MAX-5, U64_MAX) overflow: got 3 want 3
ok   bob_spend_check(U64_MAX, 0, U64_MAX) allow at max: got 0 want 0
ok   grid reference comparison: 2352 cases, 0 mismatches
ok   bob_spend_batch_check([100,200,300], 400, 1000) allow: got 0 want 0
ok   bob_spend_batch_check([100,200,301], 400, 1000) over cap: got 2 want 2
ok   bob_spend_batch_check([100,0,1], 0, 1000) zero amount: got 1 want 1
ok   bob_spend_batch_check([], 0, 1) empty batch allow: got 0 want 0
ok   bob_spend_batch_check([], 0, 0) empty batch zero cap: got 4 want 4
ok   bob_spend_batch_check([U64_MAX,1], 0, U64_MAX) overflow: got 3 want 3
ok   bob_spend_remaining(400, 1000): got 600 want 600
ok   bob_spend_remaining(1000, 1000): got 0 want 0
ok   bob_spend_remaining(1500, 1000) saturates: got 0 want 0
ok   NULL slice trap: trap_code=9 msg="trap: assertion_failed in spend_cap_guard:spend_cap_guard.bob_spend_batch_check (expr -1)"
ok   recovery after trap: bob_spend_check(1, 0, 10)=0 trap_code=0
PASS c-caller: 21/21 checks passed (grid=2352, null_trap=9, recovery_trap=0)
```

Exit code 0. All 21 checks passed, including the 2352-case grid with 0 mismatches. The NULL-slice call trapped with trap code 9 and the next valid call recovered with trap code 0, matching the Python `ctypes` runtime tests.
