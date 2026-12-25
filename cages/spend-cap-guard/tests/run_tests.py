"""ctypes runtime tests for spend-cap-guard against dist/libspend_cap_guard.so."""
import ctypes
from pathlib import Path

ALLOW, ZERO_AMOUNT, OVER_CAP, OVERFLOW, ZERO_CAP, TOO_MANY = 0, 1, 2, 3, 4, 5
U64_MAX = (1 << 64) - 1


def ref_check(amount: int, spent: int, cap: int) -> int:
    if cap == 0:
        return ZERO_CAP
    if amount == 0:
        return ZERO_AMOUNT
    if spent > cap:
        return OVER_CAP
    if spent + amount > U64_MAX:
        return OVERFLOW
    if spent + amount > cap:
        return OVER_CAP
    return ALLOW


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    lib = ctypes.CDLL(str(root / "dist" / "libspend_cap_guard.so"))
    lib.blood_thread_enter.restype = ctypes.c_int32
    lib.blood_last_trap_code.restype = ctypes.c_int32
    u64p = ctypes.POINTER(ctypes.c_uint64)
    lib.bob_spend_check.argtypes = [ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64]
    lib.bob_spend_check.restype = ctypes.c_uint32
    lib.bob_spend_batch_check.argtypes = [u64p, ctypes.c_size_t, ctypes.c_uint64, ctypes.c_uint64]
    lib.bob_spend_batch_check.restype = ctypes.c_uint32
    lib.bob_spend_remaining.argtypes = [ctypes.c_uint64, ctypes.c_uint64]
    lib.bob_spend_remaining.restype = ctypes.c_uint64

    assert lib.blood_thread_enter() == 0
    passed = 0
    try:
        cases = [
            (250, 500, 1000, ALLOW),
            (500, 500, 1000, ALLOW),
            (501, 500, 1000, OVER_CAP),
            (0, 0, 1000, ZERO_AMOUNT),
            (1, 0, 0, ZERO_CAP),
            (1, 2000, 1000, OVER_CAP),
            (10, U64_MAX - 5, U64_MAX, OVERFLOW),
            (U64_MAX, 1, U64_MAX, OVERFLOW),
            (U64_MAX, 0, U64_MAX, ALLOW),
            (1, U64_MAX, U64_MAX, OVERFLOW),
        ]
        for amount, spent, cap, want in cases:
            got = lib.bob_spend_check(amount, spent, cap)
            assert got == want, f"check({amount},{spent},{cap}): want {want}, got {got}"
            passed += 1

        # Exhaustive small grid cross-checked against an independent Python reference.
        grid = 0
        for cap in range(0, 12):
            for spent in range(0, 14):
                for amount in range(0, 14):
                    got = lib.bob_spend_check(amount, spent, cap)
                    want = ref_check(amount, spent, cap)
                    assert got == want, f"grid({amount},{spent},{cap}): want {want}, got {got}"
                    grid += 1
        passed += 1

        def batch(items, spent, cap):
            arr = (ctypes.c_uint64 * len(items))(*items)
            return lib.bob_spend_batch_check(arr, len(items), spent, cap)

        batches = [
            ([100, 200, 300], 400, 1000, ALLOW),
            ([100, 200, 301], 400, 1000, OVER_CAP),
            ([100, 0, 1], 0, 1000, ZERO_AMOUNT),
            ([], 0, 1, ALLOW),
            ([], 0, 0, ZERO_CAP),
            ([U64_MAX, 1], 0, U64_MAX, OVERFLOW),
            ([1] * 1000, 0, 1000, ALLOW),
            ([1] * 1001, 0, 1000, OVER_CAP),
        ]
        for items, spent, cap, want in batches:
            got = batch(items, spent, cap)
            assert got == want, f"batch({items[:5]}...,{spent},{cap}): want {want}, got {got}"
            passed += 1

        for spent, cap, want in [(400, 1000, 600), (1000, 1000, 0), (1500, 1000, 0), (0, 0, 0)]:
            got = lib.bob_spend_remaining(spent, cap)
            assert got == want, f"remaining({spent},{cap}): want {want}, got {got}"
            passed += 1

        # Trap firewall: NULL batch pointer with non-zero length must trap, then recover.
        lib.bob_spend_batch_check(None, 4, 0, 100)
        null_trap = lib.blood_last_trap_code()
        assert null_trap != 0, "expected trap on NULL slice"
        assert lib.bob_spend_check(1, 0, 10) == ALLOW
        assert lib.blood_last_trap_code() == 0, "trap code did not clear after valid call"
        passed += 2
    finally:
        lib.blood_thread_leave()
    print(f"spend-cap-guard: {passed}/{passed} runtime checks passed, including {grid} grid comparisons "
          f"(null_trap={null_trap}, recovery=OK)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
