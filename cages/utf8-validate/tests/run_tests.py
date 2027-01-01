"""ctypes runtime tests for utf8-validate against dist/libutf8_validate.so."""
import ctypes
import random
from pathlib import Path


def py_first_invalid(data: bytes):
    """0 if valid, else offset+1 using Python's UTF-8 decoder error start."""
    try:
        data.decode("utf-8")
        return 0
    except UnicodeDecodeError as e:
        return e.start + 1


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    lib = ctypes.CDLL(str(root / "dist" / "libutf8_validate.so"))
    lib.blood_thread_enter.restype = ctypes.c_int32
    lib.blood_last_trap_code.restype = ctypes.c_int32
    lib.bob_utf8_validate.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    lib.bob_utf8_validate.restype = ctypes.c_uint64

    assert lib.blood_thread_enter() == 0
    passed = 0
    try:
        valid = [
            b"",
            b"hello, blood",
            "café".encode("utf-8"),
            "€".encode("utf-8"),
            "😀".encode("utf-8"),
            bytes([0xF4, 0x8F, 0xBF, 0xBF]),  # U+10FFFF
            bytes([0xED, 0x9F, 0xBF]),        # U+D7FF, just below surrogates
            bytes([0xEE, 0x80, 0x80]),        # U+E000, just above surrogates
            bytes([0xE0, 0xA0, 0x80]),        # U+0800, smallest 3-byte
            bytes([0xF0, 0x90, 0x80, 0x80]),  # U+10000, smallest 4-byte
        ]
        for data in valid:
            got = lib.bob_utf8_validate(data, len(data))
            assert got == 0, f"valid {data!r}: got {got}"
            assert py_first_invalid(data) == 0
            passed += 1

        # Curated invalid cases: (data, expected offset+1)
        invalid = [
            (bytes([0x80]), 1),                    # stray continuation
            (bytes([0x61, 0x80]), 2),              # stray continuation after ascii
            (bytes([0xC0, 0xAF]), 1),              # overlong '/'
            (bytes([0xC1, 0xBF]), 1),              # overlong
            (bytes([0xE0, 0x80, 0xAF]), 1),        # overlong 3-byte
            (bytes([0xF0, 0x80, 0x80, 0xAF]), 1),  # overlong 4-byte
            (bytes([0xED, 0xA0, 0x80]), 1),        # surrogate U+D800
            (bytes([0xED, 0xBF, 0xBF]), 1),        # surrogate U+DFFF
            (bytes([0xF4, 0x90, 0x80, 0x80]), 1),  # U+110000, above max
            (bytes([0xF5, 0x80, 0x80, 0x80]), 1),  # lead byte above F4
            (bytes([0xFF]), 1),                    # never a UTF-8 byte
            (bytes([0x61, 0xC3]), 2),              # truncated 2-byte
            (bytes([0xE2, 0x82]), 1),              # truncated 3-byte
            (bytes([0xF0, 0x9F, 0x98]), 1),        # truncated 4-byte
            (bytes([0xC3, 0x28]), 1),              # bad continuation
            (bytes([0xE2, 0x28, 0xA1]), 1),        # bad continuation, 3-byte
            (bytes([0xF0, 0x28, 0x8C, 0xBC]), 1),  # bad continuation, 4-byte
            ("café".encode("utf-8") + bytes([0x80]), 6),       # invalid after valid 2-byte char
            ("€".encode("utf-8") + bytes([0xC0, 0xAF]), 4),    # overlong after valid 3-byte char
            ("😀".encode("utf-8") + bytes([0xED, 0xA0, 0x80]), 5),  # surrogate after valid 4-byte char
        ]
        for data, want in invalid:
            got = lib.bob_utf8_validate(data, len(data))
            assert got == want, f"invalid {data!r}: want {want}, got {got}"
            assert py_first_invalid(data) != 0, f"python disagrees invalid {data!r}"
            passed += 1

        # Cross-check validity against Python on random valid strings.
        rng = random.Random(20261225)
        for _ in range(500):
            cps = []
            for _ in range(rng.randrange(0, 24)):
                cp = rng.randrange(0, 0x110000)
                if 0xD800 <= cp <= 0xDFFF:
                    cp = 0x41
                cps.append(cp)
            data = "".join(chr(cp) for cp in cps).encode("utf-8")
            got = lib.bob_utf8_validate(data, len(data))
            assert got == 0, f"random valid {data!r}: got {got}"
            passed += 1

        # Cross-check validity and first-invalid offset against Python on random bytes.
        for _ in range(2000):
            data = bytes(rng.randrange(0, 256) for _ in range(rng.randrange(0, 20)))
            got = lib.bob_utf8_validate(data, len(data))
            want = py_first_invalid(data)
            assert got == want, f"random bytes {data!r}: got {got}, python want {want}"
            passed += 1

        # Trap firewall: NULL pointer with non-zero length must trap, then recover.
        lib.bob_utf8_validate(None, 8)
        null_trap = lib.blood_last_trap_code()
        assert null_trap != 0, "expected trap on NULL slice"
        assert lib.bob_utf8_validate(b"ok", 2) == 0
        assert lib.blood_last_trap_code() == 0, "trap code did not clear after valid call"
        passed += 2
    finally:
        lib.blood_thread_leave()
    print(f"utf8-validate: {passed}/{passed} runtime checks passed (null_trap={null_trap}, recovery=OK)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
