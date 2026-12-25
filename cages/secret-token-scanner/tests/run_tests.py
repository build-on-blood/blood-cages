"""ctypes runtime tests for secret-token-scanner against dist/libsecret_token_scanner.so.

The Blood scanner is cross-checked against an independent Python reference that uses
bytes.find over the same five prefixes. Test inputs use fake, non-secret placeholder
bodies only.
"""
import ctypes
import random
from pathlib import Path

NONE, GITHUB_GHP, GITHUB_PAT, SK, AWS_AKIA, PEM_BEGIN, INPUT_TOO_LARGE = 0, 1, 2, 3, 4, 5, 6
TOO_LARGE = (1 << 64) - 1
MAX_INPUT_BYTES = 16777216
PREFIXES = {GITHUB_GHP: b"ghp_", GITHUB_PAT: b"github_pat_", SK: b"sk-", AWS_AKIA: b"AKIA", PEM_BEGIN: b"-----BEGIN"}


def ref_positions(data: bytes) -> list[tuple[int, int]]:
    hits = []
    for cls, p in PREFIXES.items():
        start = 0
        while True:
            at = data.find(p, start)
            if at < 0:
                break
            hits.append((at, cls))
            start = at + 1
    hits.sort()
    return hits


def ref_hit_count(data: bytes) -> int:
    if len(data) > MAX_INPUT_BYTES:
        return TOO_LARGE
    return len({at for at, _ in ref_positions(data)})


def ref_first_class(data: bytes) -> int:
    if len(data) > MAX_INPUT_BYTES:
        return INPUT_TOO_LARGE
    hits = ref_positions(data)
    if not hits:
        return NONE
    first = hits[0][0]
    # Longest prefix wins if two prefixes could start at the same offset.
    same = [(len(PREFIXES[c]), c) for at, c in hits if at == first]
    return max(same)[1]


def ref_class_count(data: bytes, cls: int) -> int:
    if cls not in PREFIXES:
        return 0
    if len(data) > MAX_INPUT_BYTES:
        return TOO_LARGE
    return sum(1 for _, c in ref_positions(data) if c == cls)


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    lib = ctypes.CDLL(str(root / "dist" / "libsecret_token_scanner.so"))
    lib.blood_thread_enter.restype = ctypes.c_int32
    lib.blood_last_trap_code.restype = ctypes.c_int32
    lib.bob_secret_hit_count.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    lib.bob_secret_hit_count.restype = ctypes.c_uint64
    lib.bob_secret_first_class.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    lib.bob_secret_first_class.restype = ctypes.c_uint32
    lib.bob_secret_class_count.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint32]
    lib.bob_secret_class_count.restype = ctypes.c_uint64

    assert lib.blood_thread_enter() == 0
    passed = 0
    try:
        cases = [
            (b"", 0, NONE),
            (b"hello world", 0, NONE),
            (b"ghp_", 1, GITHUB_GHP),
            (b"ghp", 0, NONE),
            (b"export TOKEN=ghp_EXAMPLEPLACEHOLDER0000", 1, GITHUB_GHP),
            (b"github_pat_EXAMPLE", 1, GITHUB_PAT),
            (b"OPENAI_KEY=sk-EXAMPLE", 1, SK),
            (b"AKIAEXAMPLEEXAMPLE00", 1, AWS_AKIA),
            (b"-----BEGIN EXAMPLE KEY-----", 1, PEM_BEGIN),
            (b"AKIA x ghp_y", 2, AWS_AKIA),
            (b"ghp_y x AKIA", 2, GITHUB_GHP),
            (b"sk-a sk-b sk-c", 3, SK),
            (b"sk-sk-", 2, SK),
            (b"------BEGIN", 1, PEM_BEGIN),
            (b"GHP_abc akia Sk- Github_pat_", 0, NONE),
            (b"-----BEGI", 0, NONE),
            (b"\x00ghp_\xff\xfeAKIA", 2, GITHUB_GHP),
        ]
        for data, want_count, want_class in cases:
            got = lib.bob_secret_hit_count(data, len(data))
            assert got == want_count, f"count {data!r}: want {want_count}, got {got}"
            got_cls = lib.bob_secret_first_class(data, len(data))
            assert got_cls == want_class, f"class {data!r}: want {want_class}, got {got_cls}"
            assert got == ref_hit_count(data) and got_cls == ref_first_class(data)
            passed += 1

        # Every class count on a mixed document.
        mixed = b"ghp_1 github_pat_2 sk-3 AKIA4 -----BEGIN 5 sk-6 ghp_7"
        for cls, want in [(1, 2), (2, 1), (3, 2), (4, 1), (5, 1), (0, 0), (6, 0), (99, 0)]:
            got = lib.bob_secret_class_count(mixed, len(mixed), cls)
            assert got == want, f"class_count {cls}: want {want}, got {got}"
            passed += 1
        assert lib.bob_secret_hit_count(mixed, len(mixed)) == 7
        passed += 1

        # Empty slice with NULL pointer and zero length is a valid empty input.
        assert lib.bob_secret_hit_count(None, 0) == 0
        assert lib.bob_secret_first_class(None, 0) == NONE
        passed += 1

        # Randomized cross-check against the independent Python reference.
        rng = random.Random(20261225)
        alphabet = b"ghpskAKIBEGIN_-abcXYZ019 \n=:\"'"
        fuzz = 0
        for _ in range(1500):
            n = rng.randint(0, 80)
            parts = []
            while sum(len(p) for p in parts) < n:
                if rng.random() < 0.25:
                    parts.append(rng.choice(list(PREFIXES.values())))
                else:
                    parts.append(bytes([rng.choice(alphabet)]))
            data = b"".join(parts)[:n] if n else b""
            assert lib.bob_secret_hit_count(data, len(data)) == ref_hit_count(data), f"fuzz count {data!r}"
            assert lib.bob_secret_first_class(data, len(data)) == ref_first_class(data), f"fuzz class {data!r}"
            for cls in range(0, 7):
                assert lib.bob_secret_class_count(data, len(data), cls) == ref_class_count(data, cls), f"fuzz cls {cls} {data!r}"
            fuzz += 1
        passed += 1

        # 1 MiB document with planted prefixes, cross-checked against the reference.
        big = bytearray(b"a" * 1048576)
        for off, p in [(10, b"ghp_"), (500000, b"-----BEGIN"), (1048572, b"AKIA"), (700000, b"sk-")]:
            big[off:off + len(p)] = p
        big = bytes(big)
        assert lib.bob_secret_hit_count(big, len(big)) == ref_hit_count(big) == 4
        assert lib.bob_secret_first_class(big, len(big)) == GITHUB_GHP
        passed += 1

        # Input above the 16 MiB ceiling reports TOO_LARGE sentinels.
        huge = b"a" * (MAX_INPUT_BYTES + 1)
        assert lib.bob_secret_hit_count(huge, len(huge)) == TOO_LARGE
        assert lib.bob_secret_first_class(huge, len(huge)) == INPUT_TOO_LARGE
        assert lib.bob_secret_class_count(huge, len(huge), 1) == TOO_LARGE
        passed += 1

        # Trap firewall: NULL pointer with non-zero length must trap, then recover.
        lib.bob_secret_hit_count(None, 8)
        null_trap = lib.blood_last_trap_code()
        assert null_trap != 0, "expected trap on NULL slice"
        assert lib.bob_secret_hit_count(b"ghp_x", 5) == 1
        assert lib.blood_last_trap_code() == 0, "trap code did not clear after valid call"
        lib.bob_secret_first_class(None, 3)
        null_trap_2 = lib.blood_last_trap_code()
        assert null_trap_2 != 0, "expected trap on NULL slice (first_class)"
        assert lib.bob_secret_first_class(b"ok", 2) == NONE
        assert lib.blood_last_trap_code() == 0
        passed += 2
    finally:
        lib.blood_thread_leave()
    print(f"secret-token-scanner: {passed}/{passed} runtime checks passed, including {fuzz} randomized "
          f"reference comparisons x9 calls (null_trap={null_trap}, null_trap_first_class={null_trap_2}, recovery=OK)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
