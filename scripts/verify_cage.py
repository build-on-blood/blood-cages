#!/usr/bin/env python3
"""Verify a caps: [] Blood 0.0.22 security cage.

Steps, all fail-closed:
  1. package.blood declares an explicit `caps: []`.
  2. `blood check` and `blood lint` pass inside the cage directory.
  3. `blood test` passes.
  4. Static scan of src/**/*.blood for capability modules and escape hatches.
  5. Negative controls: every tests/leak_control*.blood is compiled in an isolated
     temporary package with `caps: []` and must be rejected by the compiler with
     the expected capability diagnostic (service_wiring), not a setup error.
  6. Two clean builds (--release --opt s --emit cdylib) with separate --db stores
     must produce byte-identical SHA256 digests.
  7. tests/run_tests.py exercises the promoted dist/ artifact through ctypes.

Writes dist/MANIFEST.sha256, dist/build-receipt.json and verification.json.
Toolchain resolution: BLOOD_BIN, then `blood` on PATH, then ~/.blood/toolchains/v0.0.22/blood.
No absolute host paths are written into receipts.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

EXPECTED_VERSION_PREFIX = "blood 0.0.22"
FORBIDDEN = [
    "std.sys.Fs", "std.sys.Net", "std.sys.Env", "std.sys.Process", "std.sys.Stdio",
    "std.sys.Clock", "std.sys.Random", "std.sys.Db", "std.sys.Tty", "std.sys.Scheduler",
    "std.Unsafe", "std.os.Libc", "extern service",
]


def resolve_blood() -> str:
    env = os.environ.get("BLOOD_BIN")
    if env and Path(env).is_file():
        return env
    found = shutil.which("blood")
    if found:
        return found
    home = Path.home() / ".blood" / "toolchains" / "v0.0.22" / "blood"
    if home.is_file():
        return str(home)
    raise SystemExit("blood compiler not found (set BLOOD_BIN)")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)


def strip_comments(text: str) -> str:
    out = []
    for line in text.splitlines():
        idx = line.find("//")
        out.append(line if idx < 0 else line[:idx])
    return "\n".join(out)


def parse_caps(pkg: str) -> str | None:
    m = re.search(r"^\s*caps\s*:\s*\[([^\]]*)\]", pkg, re.MULTILINE)
    return None if m is None else m.group(1).strip()


def leak_control(blood: str, cage: Path, leak: Path, pkg_name: str) -> dict:
    text = leak.read_text(encoding="utf-8")
    m = re.search(r"cage-expect-diag:\s*(\S+)", text)
    expected = m.group(1) if m else "service_wiring"
    with tempfile.TemporaryDirectory(prefix="cage-leak-") as tmp:
        t = Path(tmp)
        (t / "src").mkdir()
        (t / "package.blood").write_text(
            f'Package {{\n    name: "{pkg_name}_leak"\n    version: "0.1.0"\n    src: "src"\n'
            f'    entry: "{pkg_name}_leak.main"\n    caps: []\n}}\n',
            encoding="utf-8",
        )
        shutil.copy2(leak, t / "src" / "main.blood")
        proc = run([blood, "check", "--json"], t)
        output = (proc.stdout or "") + (proc.stderr or "")
    setup_error = "no_project" in output or "syntax_error" in output
    blocked = proc.returncode != 0 and expected in output and not setup_error
    diag = ""
    m2 = re.search("rejected " + re.escape(expected) + r":.*", output)
    if m2:
        diag = m2.group(0).replace(chr(92) + "`", "`").split("\\n")[0].strip()[:300]
    return {
        "file": f"tests/{leak.name}",
        "caps_under_test": [],
        "exit_code": proc.returncode,
        "expected_diag": expected,
        "blocked": blocked,
        "diagnostic": diag[:300],
    }


def build_once(blood: str, cage: Path, pkg_name: str, out_dir: Path) -> tuple[Path, float]:
    out = out_dir / f"lib{pkg_name}.so"
    cmd = [blood, "build", pkg_name, "--db", str(out_dir / "db"), "-o", str(out),
           "--release", "--opt", "s", "--emit", "cdylib", "--emit-header", str(out_dir / f"lib{pkg_name}.h")]
    t0 = time.perf_counter()
    proc = run(cmd, cage)
    ms = round((time.perf_counter() - t0) * 1000.0, 2)
    if proc.returncode != 0 or not out.is_file():
        raise SystemExit(f"build failed (exit {proc.returncode}): {(proc.stderr or proc.stdout).strip()}")
    return out, ms


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: verify_cage.py <cage-dir>", file=sys.stderr)
        return 2
    cage = Path(sys.argv[1]).resolve()
    blood = resolve_blood()
    version = run([blood, "--version"], cage).stdout.strip()
    if not version.startswith(EXPECTED_VERSION_PREFIX):
        raise SystemExit(f"unexpected toolchain: {version}")

    pkg = (cage / "package.blood").read_text(encoding="utf-8")
    pkg_name = re.search(r'name:\s*"([^"]+)"', pkg).group(1)
    caps = parse_caps(pkg)
    result: dict = {"cage": cage.name, "package_name": pkg_name, "blood_version": version}
    failures: list[str] = []

    result["declared_caps"] = None if caps is None else [c.strip() for c in caps.split(",") if c.strip()]
    if caps != "":
        failures.append(f"package.blood must declare caps: [] (found {caps!r})")

    chk = run([blood, "check"], cage)
    result["blood_check"] = {"exit_code": chk.returncode, "output": (chk.stdout + chk.stderr).strip()[:300]}
    if chk.returncode != 0:
        failures.append("blood check failed")

    lint = run([blood, "lint"], cage)
    result["blood_lint"] = {"exit_code": lint.returncode, "output": (lint.stdout + lint.stderr).strip()[:300]}
    if lint.returncode != 0:
        failures.append("blood lint failed")

    tst = run([blood, "test"], cage)
    test_line = [ln for ln in (tst.stdout + tst.stderr).splitlines() if "passed=" in ln]
    result["blood_test"] = {"exit_code": tst.returncode, "summary": test_line[-1].strip() if test_line else ""}
    if tst.returncode != 0:
        failures.append("blood test failed")

    hits = []
    for src in sorted((cage / "src").rglob("*.blood")):
        body = strip_comments(src.read_text(encoding="utf-8"))
        for pat in FORBIDDEN:
            if pat in body:
                hits.append(f"{src.name}: {pat}")
    result["static_scan_hits"] = hits
    if hits:
        failures.append("static scan found forbidden references")

    leaks = [leak_control(blood, cage, p, pkg_name) for p in sorted((cage / "tests").glob("leak_control*.blood"))]
    result["negative_controls"] = leaks
    if not leaks or not all(lc["blocked"] for lc in leaks):
        failures.append("negative capability-leak control was not compile-blocked")

    dist = cage / "dist"
    if dist.exists():
        shutil.rmtree(dist)
    dist.mkdir()
    with tempfile.TemporaryDirectory(prefix="cage-build-") as tmp:
        t = Path(tmp)
        (t / "a").mkdir()
        (t / "b").mkdir()
        out1, ms1 = build_once(blood, cage, pkg_name, t / "a")
        out2, ms2 = build_once(blood, cage, pkg_name, t / "b")
        sha1, sha2 = sha256(out1), sha256(out2)
        hdr_same = sha256(t / "a" / f"lib{pkg_name}.h") == sha256(t / "b" / f"lib{pkg_name}.h")
        shutil.copy2(out1, dist / out1.name)
        shutil.copy2(t / "a" / f"lib{pkg_name}.h", dist / f"lib{pkg_name}.h")
    size = (dist / f"lib{pkg_name}.so").stat().st_size
    repro = sha1 == sha2
    result["reproducibility"] = {
        "build_1_sha256": sha1, "build_2_sha256": sha2,
        "byte_identical": repro, "header_byte_identical": hdr_same,
        "build_1_ms": ms1, "build_2_ms": ms2,
    }
    if not repro:
        failures.append("dual build was not byte-identical")

    (dist / "MANIFEST.sha256").write_text(
        f"{sha1}  lib{pkg_name}.so\n{sha256(dist / f'lib{pkg_name}.h')}  lib{pkg_name}.h\n", encoding="utf-8")

    rt = run([sys.executable, str(cage / "tests" / "run_tests.py")], cage)
    result["runtime_tests"] = {"exit_code": rt.returncode, "output": (rt.stdout + rt.stderr).strip()[:2000]}
    if rt.returncode != 0:
        failures.append("runtime ctypes tests failed")

    result["failures"] = failures
    result["verdict"] = "PASS" if not failures else "FAIL"
    receipt = {
        "schema_version": 1,
        "tool": "blood-cages verify_cage.py",
        "name": cage.name,
        "package_name": pkg_name,
        "blood_version": version,
        "emit": "cdylib",
        "build_flags": "--release --opt s --emit cdylib",
        "declared_caps": result["declared_caps"],
        "artifact": f"lib{pkg_name}.so",
        "header": f"lib{pkg_name}.h",
        "size_bytes": size,
        "sha256": sha1,
        "build2_sha256": sha2,
        "reproducible_verified": repro,
        "negative_controls_blocked": all(lc["blocked"] for lc in leaks) and bool(leaks),
        "blood_test": result["blood_test"],
        "runtime_tests_exit_code": rt.returncode,
        "verdict": result["verdict"],
        "evidence": "MEASURED",
    }
    (dist / "build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    (cage / "verification.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
