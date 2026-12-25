#!/usr/bin/env python3
"""Build the blood-cages WebAssembly modules used by sdk/node.

Each cage is compiled twice for wasm32-unknown-unknown with --emit cdylib, each
time with a fresh --db store. The two builds must be byte-identical and each
module must declare 0 imports. Outputs go to sdk/node/wasm/ together with
MANIFEST.sha256 and wasm-build-receipt.json.

    python3 sdk/node/build_wasm.py            # build, verify, write sdk/node/wasm/
    python3 sdk/node/build_wasm.py --check    # rebuild in a temp dir and compare with sdk/node/wasm/

The compiler is resolved from BLOOD_BIN, then blood on PATH, then ~/.blood/bin/blood.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / "wasm"
CAGES = ["json-depth-guard", "spend-cap-guard", "secret-token-scanner", "rate-window-guard", "tool-call-guard", "prompt-guard"]
FLAGS = ["--target", "wasm32-unknown-unknown", "--release", "--opt", "s", "--emit", "cdylib"]


def find_blood() -> str:
    env = os.environ.get("BLOOD_BIN")
    if env:
        return env
    return shutil.which("blood") or str(Path.home() / ".blood" / "bin" / "blood")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def import_count(p: Path) -> int:
    js = ("const fs=require('fs');const m=new WebAssembly.Module(fs.readFileSync(process.argv[1]));"
          "console.log(WebAssembly.Module.imports(m).length);")
    r = subprocess.run(["node", "-e", js, str(p)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    return int(r.stdout.strip())


def build_all(tmp: Path) -> tuple[dict, bool]:
    blood = find_blood()
    results = {}
    ok = True
    for cage in CAGES:
        pkg = cage.replace("-", "_")
        outs = []
        for n in (1, 2):
            out = tmp / f"{pkg}-{n}.wasm"
            cmd = [blood, "build", pkg, *FLAGS, "--db", str(tmp / f"db-{pkg}-{n}"), "-o", str(out)]
            r = subprocess.run(cmd, cwd=REPO / "cages" / cage, capture_output=True, text=True)
            if r.returncode != 0 or not out.is_file():
                print(f"FAIL build {cage}: exit {r.returncode}")
                ok = False
                break
            outs.append(out)
        if len(outs) != 2:
            continue
        h1, h2 = sha256(outs[0]), sha256(outs[1])
        imports = import_count(outs[0])
        same = h1 == h2
        ok = ok and same and imports == 0
        results[cage] = {"file": f"{pkg}.wasm", "path": outs[0], "size_bytes": outs[0].stat().st_size,
                         "sha256": h1, "build2_sha256": h2, "dual_build_byte_identical": same,
                         "wasm_imports": imports}
        print(f"{cage}: {pkg}.wasm {outs[0].stat().st_size} bytes sha256={h1} dual_identical={same} imports={imports}")
    return results, ok


def main() -> int:
    check_only = "--check" in sys.argv[1:]
    blood = find_blood()
    version = subprocess.run([blood, "--version"], capture_output=True, text=True).stdout.strip()
    tmp = Path(tempfile.mkdtemp(prefix="blood-cages-wasm-"))
    try:
        results, ok = build_all(tmp)
        if check_only:
            for cage, r in results.items():
                committed = OUT / r["file"]
                match = committed.is_file() and sha256(committed) == r["sha256"]
                ok = ok and match
                print(f"{cage}: fresh build matches sdk/node/wasm/{r['file']}: {match}")
            print(("PASS" if ok else "FAIL") + " wasm check")
            return 0 if ok else 1
        if not ok:
            print("FAIL wasm build")
            return 1
        OUT.mkdir(parents=True, exist_ok=True)
        manifest = []
        receipt = {
            "schema_version": 1,
            "tool": "sdk/node/build_wasm.py",
            "blood_version": version,
            "blood_compiler_sha256": sha256(Path(blood).resolve()),
            "target": "wasm32-unknown-unknown",
            "build_flags": " ".join(FLAGS),
            "node_version": subprocess.run(["node", "--version"], capture_output=True, text=True).stdout.strip(),
            "host": f"{platform.system()} {platform.machine()}",
            "modules": {},
            "evidence": "MEASURED",
        }
        for cage, r in results.items():
            shutil.copyfile(r["path"], OUT / r["file"])
            manifest.append(f"{r['sha256']}  {r['file']}")
            receipt["modules"][cage] = {k: v for k, v in r.items() if k != "path"}
        (OUT / "MANIFEST.sha256").write_text("\n".join(manifest) + "\n")
        (OUT / "wasm-build-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
        print("PASS wasm build: wrote sdk/node/wasm/")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
