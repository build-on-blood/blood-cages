# Contributing to Blood Cages

Thank you for helping build a clean, neutral, open-source ecosystem for Blood.

The organization-wide rules for branches, repository names, topics, labels, releases, licensing, security hygiene, and benchmark evidence are in [ORG-RULES.md](https://github.com/build-on-blood/.github/blob/main/ORG-RULES.md). The organization-wide contributor path is in the [.github CONTRIBUTING](https://github.com/build-on-blood/.github/blob/main/CONTRIBUTING.md). If this file and those ever disagree, `ORG-RULES.md` wins.

## Before you start

1. Read the [Code of Conduct](https://github.com/build-on-blood/.github/blob/main/CODE_OF_CONDUCT.md).
2. For anything larger than a small fix, open an issue or Discussion first so maintainers can confirm the approach.
3. Look for issues labeled `good first issue` or `help wanted`.

## Local setup

Requires Blood `0.0.22` and Python 3.10+ (the version this repository's measured results are recorded against; see the README's Verify section). The compiler is resolved from `BLOOD_BIN`, then `blood` on `PATH`, then `~/.blood/toolchains/v0.0.22/blood`.

Verify a cage from a clean state, from the repository root:

```sh
for cage in cages/*/; do
  python3 scripts/verify_cage.py "$cage"
done
```

(The README's Verify section lists the cages by name; run the verifier for every cage directory under `cages/`, including any added since the README was last updated.)

The verifier checks the `caps: []` declaration, runs `blood check`, `blood lint`, and `blood test`, scans for escape hatches, compiles each negative control in an isolated `caps: []` package and requires a `service_wiring` rejection, builds twice with separate `--db` stores and requires byte-identical SHA256 digests, then runs the ctypes runtime tests against `dist/`.

Host wrapper tests:

```sh
python3 sdk/python/test_python_sdk.py   # compiles all cages from source, then tests the Python wrapper
python3 sdk/node/build_wasm.py --check  # rebuilds all Wasm modules twice and compares with sdk/node/wasm/
node sdk/node/test_node_sdk.mjs         # tests the Node.js wrapper
```

## Adding or changing a cage

- Every cage declares `caps: []` in `package.blood`. A cage that needs an effect does not belong in this repository.
- Ship a negative control with every cage: code that attempts an unauthorized effect and must be rejected at compile time.
- Builds must be reproducible: two builds with separate `--db` stores must produce byte-identical SHA256 digests, recorded in `dist/MANIFEST.sha256` and `dist/build-receipt.json`.
- Measured results in the README record the toolchain, host, and reproduction command. Do not edit measured numbers or version pins without a fresh measured run to cite.

## Workflow

1. Fork the repository and create a branch from `main`:
   ```sh
   git switch -c feat/short-description
   ```
2. Make your change. Keep it focused on one thing.
3. Run the verification commands above for every cage you touched and paste the output into the pull request.
4. Open a pull request against `main`. Say what changed, how you verified it, and which Blood version you used.

— BoB Maintainers
