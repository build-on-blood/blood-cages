"""ctypes runtime tests for tool-call-guard against dist/libtool_call_guard.so."""
import ctypes
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE.parent / "dist" / "libtool_call_guard.so"


def main() -> int:
    lib = ctypes.CDLL(str(LIB))
    lib.blood_thread_enter.restype = ctypes.c_int32
    lib.blood_last_trap_code.restype = ctypes.c_int32
    for name in ("bob_tool_url_check", "bob_tool_path_check"):
        fn = getattr(lib, name)
        fn.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
        fn.restype = ctypes.c_uint32
    lib.bob_tool_args_check.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint64]
    lib.bob_tool_args_check.restype = ctypes.c_uint32
    lib.bob_tool_call_check.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint64]
    lib.bob_tool_call_check.restype = ctypes.c_uint32
    assert lib.blood_thread_enter() == 0

    passed = 0
    failed = 0

    def check(label, got, want):
        nonlocal passed, failed
        if got == want:
            passed += 1
        else:
            failed += 1
            print(f"FAIL {label}: got {got} want {want}")

    urls = [
        (b"https://api.example.com/v1/tools", 0),
        (b"https://example.org", 0),
        (b"http://api.example.com/", 4),
        (b"https://user:pw@api.example.com/", 5),
        (b"https://127.0.0.1/", 7),
        (b"https://169.254.169.254/latest/meta-data/", 7),
        (b"https://localhost/", 8),
        (b"https://evil.example/", 9),
        (b"", 1),
    ]
    for data, want in urls:
        check(f"url {data!r}", lib.bob_tool_url_check(data, len(data)), want)

    paths = [
        (b"/srv/agent", 0),
        (b"/srv/agent/data/file.txt", 0),
        (b"/srv/agent/../etc/passwd", 7),
        (b"/srv/agent/%2e%2e/etc", 8),
        (b"/srv/agent-evil/x", 9),
        (b"/etc/passwd", 9),
        (b"srv/agent/x", 6),
        (b"", 1),
    ]
    for data, want in paths:
        check(f"path {data!r}", lib.bob_tool_path_check(data, len(data)), want)

    args = [
        (b"task-list", 4096, 0),
        (b"risk-score", 4096, 0),
        (b"sk-live123", 4096, 4),
        (b"key=sk-abc", 4096, 4),
        (b'"sk-abc"', 4096, 4),
        (b"token ghp_EXAMPLEPLACEHOLDER", 4096, 4),
        (b"abcdef", 5, 1),
        (b"a", 0, 2),
    ]
    for data, limit, want in args:
        check(f"args {data!r}", lib.bob_tool_args_check(data, len(data), limit), want)

    check("dispatch url", lib.bob_tool_call_check(0, b"https://example.org/", 20, 4096), 0)
    check("dispatch path", lib.bob_tool_call_check(1, b"/srv/agent/../x", 15, 4096), 7)
    check("dispatch args", lib.bob_tool_call_check(2, b"ghp_x", 5, 4096), 4)
    check("unknown kind", lib.bob_tool_call_check(3, b"x", 1, 4096), 255)

    lib.bob_tool_url_check(None, 8)
    trap = lib.blood_last_trap_code()
    if trap != 0:
        passed += 1
    else:
        failed += 1
        print("FAIL expected NULL slice trap")
    lib.bob_tool_url_check(b"https://example.org", 19)
    recovered = lib.blood_last_trap_code()
    if recovered == 0:
        passed += 1
    else:
        failed += 1
        print(f"FAIL trap did not clear, code {recovered}")

    total = passed + failed
    print(f"tool-call-guard: {passed}/{total} runtime checks passed (null_trap={trap}, recovery={recovered})")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
