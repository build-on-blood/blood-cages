# rate-window-guard

A `caps: []` Blood 0.0.22 cage that evaluates rate-limit budgets with deterministic integer math: a fixed-window counter and a token bucket. For each request it returns an allow/deny decision, the remaining quota, and a retry-after value in milliseconds. Built as a C ABI shared library (`cdylib`). The cage never reads a clock; the caller passes every timestamp in.

## Decision codes

| Code | Name | Meaning |
| --- | --- | --- |
| 0 | ALLOW | The request fits the budget |
| 1 | DENY_LIMIT | The request exceeds the remaining budget or available tokens |
| 2 | DENY_BAD_CONFIG | A required parameter is 0 (`window_ms`, `limit`, `cost`, `capacity`, or `refill_interval_ms`) |
| 3 | DENY_OVERFLOW | `window_start_ms + window_ms` would overflow `u64` (fixed window only) |
| 4 | DENY_CLOCK_REWIND | `now_ms` is earlier than `window_start_ms` or `last_refill_ms` |

Retry-after convention: `0` when the request is allowed, the wait in milliseconds when waiting can help, and `UINT64_MAX` (never) when waiting cannot help (cost above the limit or capacity, or a bucket with no refill) or the inputs are invalid.

## Fixed window

```c
uint32_t bob_fw_check(uint64_t now_ms, uint64_t window_start_ms, uint64_t window_ms, uint64_t used, uint64_t limit, uint64_t cost);
uint64_t bob_fw_remaining(uint64_t now_ms, uint64_t window_start_ms, uint64_t window_ms, uint64_t used, uint64_t limit, uint64_t cost);
uint64_t bob_fw_retry_after_ms(uint64_t now_ms, uint64_t window_start_ms, uint64_t window_ms, uint64_t used, uint64_t limit, uint64_t cost);
```

The window covers `[window_start_ms, window_start_ms + window_ms)`. Once `now_ms - window_start_ms >= window_ms`, `used` is treated as 0. A request is allowed when the effective usage plus `cost` is at most `limit`. `bob_fw_remaining` returns the quota left after an allowed request, or the quota still available when the request is denied. On deny, retry-after is the time until the window ends.

## Token bucket

```c
uint32_t bob_tb_check(uint64_t now_ms, uint64_t last_refill_ms, uint64_t tokens, uint64_t capacity, uint64_t refill_tokens, uint64_t refill_interval_ms, uint64_t cost);
uint64_t bob_tb_remaining(uint64_t now_ms, uint64_t last_refill_ms, uint64_t tokens, uint64_t capacity, uint64_t refill_tokens, uint64_t refill_interval_ms, uint64_t cost);
uint64_t bob_tb_retry_after_ms(uint64_t now_ms, uint64_t last_refill_ms, uint64_t tokens, uint64_t capacity, uint64_t refill_tokens, uint64_t refill_interval_ms, uint64_t cost);
```

Available tokens at `now_ms` are `min(capacity, tokens + floor((now_ms - last_refill_ms) * refill_tokens / refill_interval_ms))`, with `tokens` first capped at `capacity`. `refill_tokens = 0` means the bucket never refills. Retry-after is `ceil(deficit * refill_interval_ms / refill_tokens)`, computed with a 128-bit intermediate product so large values stay exact.

The cage is a pure evaluator: it does not store state. After an allowed request the caller subtracts the cost from its stored usage or tokens.

## Calling from Python

```python
import ctypes
lib = ctypes.CDLL("./dist/librate_window_guard.so")
lib.blood_thread_enter()
print(lib.bob_fw_check(1500, 1000, 1000, 9, 10, 2))           # 1 = DENY_LIMIT
print(lib.bob_fw_retry_after_ms(1500, 1000, 1000, 9, 10, 2))  # 500
lib.blood_thread_leave()
```

## Files

- `package.blood`: package manifest with `caps: []` and the exported FFI symbols.
- `src/main.blood`: cage source and native `test` blocks.
- `tests/leak_control.blood`, `tests/leak_control_stdio.blood`: negative controls that must be compile-blocked.
- `tests/run_tests.py`: ctypes runtime tests against `dist/`, cross-checked against an independent Python reference on fixed edge cases and randomized inputs. This cage takes only integer arguments, so it has no slice parameter for a NULL-slice trap test.
- `dist/MANIFEST.sha256`, `dist/build-receipt.json`, `verification.json`: measured verification output.

Verify from the repository root: `python3 scripts/verify_cage.py cages/rate-window-guard`.
