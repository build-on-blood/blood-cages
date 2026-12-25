# spend-cap-guard

A `caps: []` Blood 0.0.22 cage that decides whether a spend, or an ordered batch of spends, stays within a cap. Amounts are unsigned 64-bit integers in the smallest unit of account chosen by the caller. Built as a C ABI shared library (`cdylib`).

## Exports

```c
uint32_t bob_spend_check(uint64_t amount, uint64_t already_spent, uint64_t cap);
uint32_t bob_spend_batch_check(const uint64_t *amounts_ptr, size_t amounts_len, uint64_t already_spent, uint64_t cap);
uint64_t bob_spend_remaining(uint64_t already_spent, uint64_t cap);
```

Decision codes:

| Code | Name | Meaning |
| --- | --- | --- |
| 0 | ALLOW | Every amount is positive and cumulative spend stays within the cap |
| 1 | DENY_ZERO_AMOUNT | An amount of 0 was requested |
| 2 | DENY_OVER_CAP | Cumulative spend would exceed the cap |
| 3 | DENY_OVERFLOW | Cumulative spend would overflow `u64` |
| 4 | DENY_ZERO_CAP | The cap is 0 |
| 5 | DENY_TOO_MANY | Batch longer than 65536 items |

A spend that lands exactly on the cap is allowed. The cage never wraps on overflow; it denies instead.

The cage is a pure decision function. It does not store state, so the host must pass the current `already_spent` and must apply allowed spends itself.

## Files

- `package.blood`: package manifest with `caps: []` and the exported FFI symbols.
- `src/main.blood`: cage source and native `test` blocks.
- `tests/leak_control.blood`, `tests/leak_control_stdio.blood`: negative controls that must be compile-blocked.
- `tests/run_tests.py`: ctypes runtime tests against `dist/`, including a 2352-case grid cross-checked with an independent Python reference.
- `dist/MANIFEST.sha256`, `dist/build-receipt.json`, `verification.json`: measured verification output.

Verify from the repository root: `python3 scripts/verify_cage.py cages/spend-cap-guard`.
