# Python SDK for blood-cages

Zero-dependency Python wrapper around the five `caps: []` Blood cages, using only the standard-library `ctypes` module. It loads the compiled `.so` libraries and exposes their C ABI exports as ordinary Python methods.

| File | Purpose |
| --- | --- |
| `blood_cages.py` | `BloodCages` class: loads all five cages, binds C ABI signatures, checks the Blood trap record after every call. |
| `test_python_sdk.py` | Live test suite. Compiles all five cages from source into a temp dir by default. |

## Quick start

```sh
cd sdk/python
python3 - <<'PY'
from blood_cages import BloodCages

with BloodCages() as cages:
    print(cages.spend_check(250, 500, 1000))            # 0 = ALLOW
    print(cages.spend_check(501, 500, 1000))            # 2 = DENY_OVER_CAP
    print(cages.json_depth_check(b"[[[[]]]]", 3))       # 1 = DENY_TOO_DEEP
    print(cages.secret_hit_count(b"token=ghp_EXAMPLE")) # 1
    print(cages.fixed_window_check(1500, 1000, 1000, 9, 10, 2))  # 1 = DENY_LIMIT
PY
```

By default the libraries are loaded from `cages/<cage>/dist/`. Set `BLOOD_CAGES_DIR` or pass `BloodCages(dist_root=...)` to load them from somewhere else, or pass `libraries={"spend-cap-guard": "/path/libspend_cap_guard.so"}`.

## Methods

| Cage | Methods |
| --- | --- |
| json-depth-guard | `json_max_depth(data)`, `json_depth_check(data, max_depth)` |
| spend-cap-guard | `spend_check(amount, already_spent, cap)`, `spend_batch_check(amounts, already_spent, cap)`, `spend_remaining(already_spent, cap)` |
| secret-token-scanner | `secret_hit_count(data)`, `secret_first_class(data)`, `secret_class_count(data, secret_class)` |
| rate-window-guard | `fixed_window_check/remaining/retry_after_ms(...)`, `token_bucket_check/remaining/retry_after_ms(...)` |
| tool-call-guard | `tool_url_check(url)`, `tool_path_check(path)`, `tool_args_check(args, max_bytes)`, `tool_call_check(kind, data, max_bytes)` |

`data` accepts `bytes`, `bytearray`, or `memoryview` (not `str`; encode first). Decision codes are the integers documented in each cage README.

## Safety behavior

- A refused Blood call returns a zero sentinel, which would otherwise look like ALLOW. The wrapper reads `blood_last_trap_code()` after every call and raises `BloodTrapError` when it is non-zero.
- Integer arguments are range-checked before they reach `ctypes`, which would otherwise silently truncate values outside `u64`.
- Empty inputs are passed as empty buffers, never as a NULL pointer with a non-zero length.

## Test

```sh
python3 sdk/python/test_python_sdk.py             # builds all 5 cages from source, then tests
python3 sdk/python/test_python_sdk.py --use-dist  # tests the committed dist/ libraries
```

Measured with Python 3.13.5 and Blood `0.0.22 (#22a8a91f, store vintage #97d9c993)` on Linux x86_64: **159/159 checks passed** from fresh source builds. The five fresh builds matched the committed `dist/` SHA256 digests. Coverage includes valid inputs, boundary values (`u64` limits, 512/513 depth, 1 MiB and 16 MiB ceilings, 65537-item batch), deny cases, a 2352-case spend grid, 1000 seeded random scanner inputs, host-side argument rejection, and the NULL-slice trap (code 9) with recovery (code 0) for the three cages that take slices.
