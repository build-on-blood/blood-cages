# json-depth-guard

A `caps: []` Blood 0.0.22 cage that measures the maximum nesting depth of JSON-like input and decides whether it is within a caller-supplied limit. Built as a C ABI shared library (`cdylib`).

## Exports

```c
int64_t  bob_json_max_depth(const uint8_t *data_ptr, size_t data_len);
uint32_t bob_json_depth_check(const uint8_t *data_ptr, size_t data_len, uint64_t max_depth);
```

`bob_json_max_depth` returns the maximum nesting depth (0 for scalars), or `-1` for malformed structure, `-2` when nesting exceeds the hard limit of 512, and `-3` when the input is longer than 1 MiB.

`bob_json_depth_check` decision codes:

| Code | Name | Meaning |
| --- | --- | --- |
| 0 | ALLOW | Structure is balanced and depth is within `max_depth` |
| 1 | DENY_TOO_DEEP | Nesting deeper than `max_depth` (or deeper than 512) |
| 2 | DENY_MALFORMED | Unbalanced or mismatched brackets, unterminated string, bad escape, control byte in a string, or invalid byte |
| 3 | DENY_TOO_LARGE | Input longer than 1 MiB |
| 4 | DENY_BAD_LIMIT | `max_depth` is 0 or greater than 512 |

Brackets and braces inside JSON strings, including escaped quotes, do not count toward depth. This is a nesting and structure guard, not a full JSON grammar validator: some grammatically invalid but balanced inputs can be allowed.

## Calling from Python

```python
import ctypes
lib = ctypes.CDLL("./dist/libjson_depth_guard.so")
lib.blood_thread_enter()
data = b'{"a": [1, [2]]}'
print(lib.bob_json_depth_check(data, len(data), 2))  # 0 = ALLOW
lib.blood_thread_leave()
```

Call `blood_thread_enter()` before the first exported call on a thread and `blood_thread_leave()` when done.

## Files

- `package.blood`: package manifest with `caps: []` and the exported FFI symbols.
- `src/main.blood`: cage source and native `test` blocks.
- `tests/leak_control.blood`, `tests/leak_control_stdio.blood`: negative controls that must be compile-blocked.
- `tests/run_tests.py`: ctypes runtime tests against `dist/`.
- `dist/MANIFEST.sha256`, `dist/build-receipt.json`, `verification.json`: measured verification output.

Verify from the repository root: `python3 scripts/verify_cage.py cages/json-depth-guard`.
