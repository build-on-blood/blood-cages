"""ctypes runtime tests for json-depth-guard against dist/libjson_depth_guard.so."""
import ctypes
import json
from pathlib import Path

ALLOW, TOO_DEEP, MALFORMED, TOO_LARGE, BAD_LIMIT = 0, 1, 2, 3, 4


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    lib = ctypes.CDLL(str(root / "dist" / "libjson_depth_guard.so"))
    lib.blood_thread_enter.restype = ctypes.c_int32
    lib.blood_last_trap_code.restype = ctypes.c_int32
    lib.bob_json_max_depth.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    lib.bob_json_max_depth.restype = ctypes.c_int64
    lib.bob_json_depth_check.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint64]
    lib.bob_json_depth_check.restype = ctypes.c_uint32

    assert lib.blood_thread_enter() == 0
    passed = 0
    try:
        depth_cases = [
            (b"", 0),
            (b"42", 0),
            (b'"hello"', 0),
            (b"{}", 1),
            (b"[]", 1),
            (b'{"a": [1, 2, {"b": []}]}', 4),
            (b'{"a": "[[[{{{[["}', 1),
            (b'["\\"[["]', 1),
            (b"[[[[]]]]", 4),
            (b"  [ 1 , [ 2 ] ]  ", 2),
            (b"[" * 512 + b"]" * 512, 512),
        ]
        for data, want in depth_cases:
            got = lib.bob_json_max_depth(data, len(data))
            assert got == want, f"depth {data[:40]!r}: want {want}, got {got}"
            passed += 1

        malformed = [b"[}", b"{]", b"[", b"]", b'{"a": [1, 2', b'"unterminated', b'{"a": "x\\q"}',
                     b'{"a": "line\nbreak"}', b"@", b"[[]]]"]
        for data in malformed:
            got = lib.bob_json_max_depth(data, len(data))
            assert got == -1, f"malformed {data!r}: got {got}"
            assert lib.bob_json_depth_check(data, len(data), 512) == MALFORMED
            passed += 1

        deep = b"[" * 513 + b"]" * 513
        assert lib.bob_json_max_depth(deep, len(deep)) == -2
        assert lib.bob_json_depth_check(deep, len(deep), 512) == TOO_DEEP
        passed += 1

        bomb = b"[" * 10000
        assert lib.bob_json_depth_check(bomb, len(bomb), 32) == TOO_DEEP
        passed += 1

        decisions = [
            (b"[[[]]]", 3, ALLOW),
            (b"[[[]]]", 2, TOO_DEEP),
            (b"[[[]]]", 0, BAD_LIMIT),
            (b"[[[]]]", 513, BAD_LIMIT),
            (b"[}", 8, MALFORMED),
            (b'{"ok": true}', 1, ALLOW),
            (b'{"ok": {"n": 1}}', 1, TOO_DEEP),
        ]
        for data, limit, want in decisions:
            got = lib.bob_json_depth_check(data, len(data), limit)
            assert got == want, f"decision {data!r} limit {limit}: want {want}, got {got}"
            passed += 1

        big = b"[" + b"1," * 600000 + b"1]"
        assert len(big) > 1048576
        assert lib.bob_json_depth_check(big, len(big), 8) == TOO_LARGE
        passed += 1

        # Cross-check against Python's own JSON parser for depth on valid documents.
        docs = ['{"a": {"b": {"c": [1, [2, [3]]]}}}', '[[[]]]', '{"s": "]]]"}', '[]', '7']
        def py_depth(v):
            if isinstance(v, dict):
                return 1 + max((py_depth(x) for x in v.values()), default=0)
            if isinstance(v, list):
                return 1 + max((py_depth(x) for x in v), default=0)
            return 0
        for d in docs:
            want = py_depth(json.loads(d))
            got = lib.bob_json_max_depth(d.encode(), len(d))
            assert got == want, f"python cross-check {d}: want {want}, got {got}"
            passed += 1

        # Trap firewall: NULL pointer with non-zero length must trap, then recover.
        lib.bob_json_max_depth(None, 8)
        null_trap = lib.blood_last_trap_code()
        assert null_trap != 0, "expected trap on NULL slice"
        assert lib.bob_json_max_depth(b"[[]]", 4) == 2
        assert lib.blood_last_trap_code() == 0, "trap code did not clear after valid call"
        passed += 2
    finally:
        lib.blood_thread_leave()
    print(f"json-depth-guard: {passed}/{passed} runtime checks passed (null_trap={null_trap}, recovery=OK)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
