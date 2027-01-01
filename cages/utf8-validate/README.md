# utf8-validate

A `caps: []` Blood 0.0.22 cage that checks whether a byte slice is valid UTF-8 and reports the offset of the first invalid byte. Built as a C ABI shared library (`cdylib`).

## Exports

```c
uint64_t bob_utf8_validate(const uint8_t *data_ptr, size_t data_len);
```

Returns `0` when the input is valid UTF-8, or the 0-based offset of the first invalid byte plus one.

Invalid includes overlong encodings, surrogate code points (U+D800 to U+DFFF), code points above U+10FFFF, stray continuation bytes, bad continuation bytes, and truncated sequences. For a malformed multi-byte sequence, the reported position is the offset of its lead byte.

## Calling from Python

```python
import ctypes
lib = ctypes.CDLL("./dist/libutf8_validate.so")
lib.blood_thread_enter()
print(lib.bob_utf8_validate(b"hello", 5))  # 0 = valid
lib.blood_thread_leave()
```

Call `blood_thread_enter()` before the first exported call on a thread and `blood_thread_leave()` when done.

## Files

- `package.blood`: package manifest with `caps: []` and the exported FFI symbol.
- `src/main.blood`: cage source and native `test` blocks.
- `tests/leak_control.blood`, `tests/leak_control_stdio.blood`: negative controls that must be compile-blocked.
- `tests/run_tests.py`: ctypes runtime tests against `dist/`, cross-checked against Python `bytes.decode("utf-8")`.
- `dist/MANIFEST.sha256`, `dist/build-receipt.json`, `verification.json`: measured verification output.

Verify from the repository root: `python3 scripts/verify_cage.py cages/utf8-validate`.
