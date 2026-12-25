# secret-token-scanner

A `caps: []` Blood 0.0.22 cage that scans a byte slice for common secret prefixes and reports how many it found and which kind came first. Built as a C ABI shared library (`cdylib`). It never returns, stores, or prints the matched text, only counts and class codes.

## Detected prefixes

| Class code | Name | Prefix |
| --- | --- | --- |
| 0 | NONE | no known prefix found |
| 1 | GITHUB_GHP | `ghp_` |
| 2 | GITHUB_PAT | `github_pat_` |
| 3 | SK | `sk-` |
| 4 | AWS_AKIA | `AKIA` |
| 5 | PEM_BEGIN | `-----BEGIN` |
| 6 | INPUT_TOO_LARGE | only from `bob_secret_first_class`, input longer than 16 MiB |

Matching is byte-exact and case sensitive. A hit is a position where a known prefix starts. Hits at different positions are counted separately, including adjacent hits such as `sk-sk-`.

## Exports

```c
uint64_t bob_secret_hit_count(const uint8_t *data_ptr, size_t data_len);
uint32_t bob_secret_first_class(const uint8_t *data_ptr, size_t data_len);
uint64_t bob_secret_class_count(const uint8_t *data_ptr, size_t data_len, uint32_t class_);
```

- `bob_secret_hit_count` returns the total number of hits, or `UINT64_MAX` when the input is longer than 16 MiB.
- `bob_secret_first_class` returns the class of the earliest hit in input order, `0` when there is none, or `6` when the input is longer than 16 MiB.
- `bob_secret_class_count` returns the number of hits of one class, `0` for an unknown class, or `UINT64_MAX` when the input is longer than 16 MiB.

## Calling from Python

```python
import ctypes
lib = ctypes.CDLL("./dist/libsecret_token_scanner.so")
lib.blood_thread_enter()
data = b"config: token=ghp_EXAMPLE"
print(lib.bob_secret_hit_count(data, len(data)))    # 1
print(lib.bob_secret_first_class(data, len(data)))  # 1 = GITHUB_GHP
lib.blood_thread_leave()
```

Call `blood_thread_enter()` before the first exported call on a thread and `blood_thread_leave()` when done.

## Limits

Prefix matching is a heuristic. It finds the listed prefixes only; it does not check the length or character set that follows a prefix, and it does not detect other secret formats. A hit is a reason for a human to look, not a verdict. The scanner cannot read files or the environment because it declares `caps: []`; the caller supplies the bytes.

## Files

- `package.blood`: package manifest with `caps: []` and the exported FFI symbols.
- `src/main.blood`: cage source and native `test` blocks.
- `tests/leak_control.blood`, `tests/leak_control_stdio.blood`: negative controls that must be compile-blocked.
- `tests/run_tests.py`: ctypes runtime tests against `dist/`, cross-checked against an independent Python reference, including NULL-slice trap tests.
- `dist/MANIFEST.sha256`, `dist/build-receipt.json`, `verification.json`: measured verification output.

Verify from the repository root: `python3 scripts/verify_cage.py cages/secret-token-scanner`.
