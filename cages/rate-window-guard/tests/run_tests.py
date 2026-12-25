"""ctypes runtime tests for rate-window-guard against dist/librate_window_guard.so.

Every export is cross-checked against an independent Python reference implementation
(arbitrary-precision integers) on fixed edge cases and randomized inputs.
This cage takes only integer arguments, so there is no slice parameter to NULL-trap;
the trap firewall is exercised by the slice-taking cages instead.
"""
import ctypes
import random
from pathlib import Path

ALLOW, DENY_LIMIT, BAD_CONFIG, OVERFLOW, CLOCK_REWIND = 0, 1, 2, 3, 4
U64_MAX = (1 << 64) - 1
NEVER = U64_MAX


# ------------------------------------------------------------ Python references
def ref_fw(now, start, window, used, limit, cost):
    if window == 0 or limit == 0 or cost == 0:
        return BAD_CONFIG, 0, NEVER
    if now < start:
        return CLOCK_REWIND, 0, NEVER
    if start + window > U64_MAX:
        return OVERFLOW, 0, NEVER
    eff = 0 if now - start >= window else used
    if eff < limit and cost <= limit - eff:
        return ALLOW, limit - eff - cost, 0
    remaining = 0 if eff >= limit else limit - eff
    retry = NEVER if cost > limit else start + window - now
    return DENY_LIMIT, remaining, retry


def ref_tb(now, last, tokens, capacity, refill_tokens, interval, cost):
    if capacity == 0 or cost == 0 or interval == 0:
        return BAD_CONFIG, 0, NEVER
    if now < last:
        return CLOCK_REWIND, 0, NEVER
    have = min(tokens, capacity)
    if refill_tokens == 0 or have == capacity:
        avail = have
    else:
        elapsed = min(now - last, U64_MAX // refill_tokens)
        added = elapsed * refill_tokens // interval
        avail = capacity if added >= capacity - have else have + added
    if cost <= avail:
        return ALLOW, avail - cost, 0
    if cost > capacity or refill_tokens == 0:
        return DENY_LIMIT, avail, NEVER
    deficit = cost - avail
    wait = -(-deficit * interval // refill_tokens)  # exact ceiling division
    return DENY_LIMIT, avail, (NEVER if wait > U64_MAX else wait)


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    lib = ctypes.CDLL(str(root / "dist" / "librate_window_guard.so"))
    lib.blood_thread_enter.restype = ctypes.c_int32
    lib.blood_last_trap_code.restype = ctypes.c_int32
    fw_args = [ctypes.c_uint64] * 6
    tb_args = [ctypes.c_uint64] * 7
    for name in ("bob_fw_check", "bob_fw_remaining", "bob_fw_retry_after_ms"):
        getattr(lib, name).argtypes = fw_args
    for name in ("bob_tb_check", "bob_tb_remaining", "bob_tb_retry_after_ms"):
        getattr(lib, name).argtypes = tb_args
    lib.bob_fw_check.restype = ctypes.c_uint32
    lib.bob_tb_check.restype = ctypes.c_uint32
    for name in ("bob_fw_remaining", "bob_fw_retry_after_ms", "bob_tb_remaining", "bob_tb_retry_after_ms"):
        getattr(lib, name).restype = ctypes.c_uint64

    def fw(a):
        return (lib.bob_fw_check(*a), lib.bob_fw_remaining(*a), lib.bob_fw_retry_after_ms(*a))

    def tb(a):
        return (lib.bob_tb_check(*a), lib.bob_tb_remaining(*a), lib.bob_tb_retry_after_ms(*a))

    assert lib.blood_thread_enter() == 0
    passed = 0
    fw_cmp = 0
    tb_cmp = 0
    try:
        fw_cases = [
            ((1500, 1000, 1000, 3, 10, 2), (ALLOW, 5, 0)),
            ((1500, 1000, 1000, 8, 10, 2), (ALLOW, 0, 0)),
            ((1500, 1000, 1000, 9, 10, 2), (DENY_LIMIT, 1, 500)),
            ((1999, 1000, 1000, 10, 10, 1), (DENY_LIMIT, 0, 1)),
            ((2000, 1000, 1000, 10, 10, 4), (ALLOW, 6, 0)),
            ((1500, 1000, 1000, 0, 10, 11), (DENY_LIMIT, 10, NEVER)),
            ((1500, 1000, 1000, 25, 10, 1), (DENY_LIMIT, 0, 500)),
            ((1500, 1000, 0, 0, 10, 1), (BAD_CONFIG, 0, NEVER)),
            ((1500, 1000, 1000, 0, 0, 1), (BAD_CONFIG, 0, NEVER)),
            ((1500, 1000, 1000, 0, 10, 0), (BAD_CONFIG, 0, NEVER)),
            ((999, 1000, 1000, 0, 10, 1), (CLOCK_REWIND, 0, NEVER)),
            ((U64_MAX, U64_MAX - 5, 10, 0, 10, 1), (OVERFLOW, 0, NEVER)),
            ((U64_MAX, U64_MAX - 5, 5, 0, 10, 1), (ALLOW, 9, 0)),
            ((U64_MAX, 0, U64_MAX, U64_MAX, U64_MAX, U64_MAX), (ALLOW, 0, 0)),
        ]
        for args, want in fw_cases:
            got = fw(args)
            assert got == want, f"fw{args}: want {want}, got {got}"
            assert got == ref_fw(*args), f"fw ref{args}: ref {ref_fw(*args)}, got {got}"
            passed += 1

        tb_cases = [
            ((1000, 1000, 5, 10, 1, 100, 3), (ALLOW, 2, 0)),
            ((1000, 1000, 5, 10, 1, 100, 5), (ALLOW, 0, 0)),
            ((1000, 1000, 0, 10, 1, 100, 1), (DENY_LIMIT, 0, 100)),
            ((1000, 1000, 0, 10, 3, 100, 1), (DENY_LIMIT, 0, 34)),
            ((1050, 1000, 0, 10, 3, 100, 3), (DENY_LIMIT, 1, 67)),
            ((1500, 1000, 0, 10, 1, 100, 5), (ALLOW, 0, 0)),
            ((1500, 1000, 0, 10, 1, 100, 6), (DENY_LIMIT, 5, 100)),
            ((100000, 1000, 0, 10, 1, 100, 1), (ALLOW, 9, 0)),
            ((1000, 1000, 50, 10, 1, 100, 10), (ALLOW, 0, 0)),
            ((1000, 1000, 10, 10, 1, 100, 11), (DENY_LIMIT, 10, NEVER)),
            ((1000, 1000, 0, 10, 0, 100, 1), (DENY_LIMIT, 0, NEVER)),
            ((1000, 1000, 5, 0, 1, 100, 1), (BAD_CONFIG, 0, NEVER)),
            ((1000, 1000, 5, 10, 1, 0, 1), (BAD_CONFIG, 0, NEVER)),
            ((1000, 1000, 5, 10, 1, 100, 0), (BAD_CONFIG, 0, NEVER)),
            ((999, 1000, 5, 10, 1, 100, 1), (CLOCK_REWIND, 0, NEVER)),
            ((U64_MAX, 0, 0, U64_MAX, U64_MAX, 1, U64_MAX), (ALLOW, 0, 0)),
            ((U64_MAX, 0, 0, U64_MAX, U64_MAX, 1, 1), (ALLOW, U64_MAX - 1, 0)),
            ((5, 0, 0, U64_MAX, 1, U64_MAX, U64_MAX), (DENY_LIMIT, 0, NEVER)),
            ((U64_MAX, 0, 0, U64_MAX, 1, U64_MAX, 1), (ALLOW, 0, 0)),
        ]
        for args, want in tb_cases:
            got = tb(args)
            assert got == want, f"tb{args}: want {want}, got {got}"
            assert got == ref_tb(*args), f"tb ref{args}: ref {ref_tb(*args)}, got {got}"
            passed += 1

        rng = random.Random(20261225)

        def small_or_big(hi_small, p_big=0.15, p_zero=0.08):
            r = rng.random()
            if r < p_zero:
                return 0
            if r < p_zero + p_big:
                return rng.choice([U64_MAX, U64_MAX - rng.randint(0, 20), rng.randint(1 << 62, U64_MAX)])
            return rng.randint(0, hi_small)

        for _ in range(20000):
            start = small_or_big(5000, p_zero=0.3)
            args = (small_or_big(8000, p_zero=0.05), start, small_or_big(2000), small_or_big(30),
                    small_or_big(20), small_or_big(20))
            got = fw(args)
            want = ref_fw(*args)
            assert got == want, f"fw fuzz{args}: ref {want}, got {got}"
            fw_cmp += 1
        passed += 1

        for _ in range(20000):
            last = small_or_big(5000, p_zero=0.3)
            args = (small_or_big(9000, p_zero=0.05), last, small_or_big(30), small_or_big(20),
                    small_or_big(5, p_zero=0.1), small_or_big(1000), small_or_big(25))
            got = tb(args)
            want = ref_tb(*args)
            assert got == want, f"tb fuzz{args}: ref {want}, got {got}"
            tb_cmp += 1
        passed += 1

        # Sequential fixed-window simulation: admitted cost never exceeds the limit in any window.
        window, limit = 1000, 50
        start, used, admitted = 0, 0, 0
        now = 0
        for _ in range(3000):
            now += rng.randint(0, 20)
            cost = rng.randint(1, 12)
            d = lib.bob_fw_check(now, start, window, used, limit, cost)
            if now - start >= window:
                start, used, admitted = now, 0, 0
            if d == ALLOW:
                used += cost
                admitted += cost
                assert admitted <= limit
            else:
                assert d == DENY_LIMIT
        passed += 1

        # Sequential token-bucket simulation with state updates mirrors the reference.
        capacity, rate, interval = 20, 2, 100
        tokens, last, now = capacity, 0, 0
        for _ in range(3000):
            now += rng.randint(0, 60)
            cost = rng.randint(1, 6)
            d = lib.bob_tb_check(now, last, tokens, capacity, rate, interval, cost)
            ref = ref_tb(now, last, tokens, capacity, rate, interval, cost)
            assert d == ref[0]
            avail = ref[1] + cost if d == ALLOW else ref[1]
            if d == ALLOW:
                tokens = avail - cost
            else:
                tokens = avail
            # advance refill clock only by whole refill quanta to keep state exact
            elapsed = now - last
            if rate:
                quanta = elapsed * rate // interval
                if tokens + quanta >= capacity:
                    last = now
                elif quanta:
                    # time consumed by quanta whole tokens
                    consumed = -(-quanta * interval // rate)
                    last = last + consumed
            tokens = min(tokens + (0), capacity)
        passed += 1
    finally:
        lib.blood_thread_leave()
    print(f"rate-window-guard: {passed}/{passed} runtime checks passed, including {fw_cmp} fixed-window and "
          f"{tb_cmp} token-bucket randomized reference comparisons (3 exports each)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
