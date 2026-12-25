# Blood Cages

> Drop-in `caps: []` security cages for the [Blood programming language](https://github.com/anomalyco/blood), compiled as C ABI shared libraries.

Maintained by [Build on Blood (BoB)](https://github.com/build-on-blood). **Blood in, Blood out.**

A cage is a small, pure Blood library that answers one security question (is this input too deeply nested, would this spend exceed the cap) and exports that answer over the C ABI so Python, Node, Go, or C hosts can call it. Every cage declares `caps: []` in `package.blood`, so the Blood compiler rejects any attempt to use filesystem, network, environment, process, or standard IO effects.

## Cages

| Cage | What it decides | Exports |
| --- | --- | --- |
| [json-depth-guard](cages/json-depth-guard/) | Maximum nesting depth of JSON-like input, and whether it is within a caller-supplied limit. | `bob_json_max_depth`, `bob_json_depth_check` |
| [spend-cap-guard](cages/spend-cap-guard/) | Whether a spend, or a batch of spends, stays within a cap without `u64` overflow. | `bob_spend_check`, `bob_spend_batch_check`, `bob_spend_remaining` |

## Manifest convention

Blood `0.0.22` declares packages in `package.blood` (this is what `blood new` generates). There is no `blood.toml` in this toolchain, so each cage ships `package.blood`.

## Verify

Requires Blood `0.0.22` and Python 3.10+. The compiler is resolved from `BLOOD_BIN`, then `blood` on `PATH`, then `~/.blood/toolchains/v0.0.22/blood`.

```sh
python3 scripts/verify_cage.py cages/json-depth-guard
python3 scripts/verify_cage.py cages/spend-cap-guard
```

The verifier checks the `caps: []` declaration, runs `blood check`, `blood lint`, and `blood test`, scans for escape hatches, compiles each negative control in an isolated `caps: []` package and requires a `service_wiring` rejection, builds twice with separate `--db` stores and requires byte-identical SHA256 digests, then runs the ctypes runtime tests against `dist/`. It writes `dist/MANIFEST.sha256`, `dist/build-receipt.json`, and `verification.json`.

## Measured results

Evidence class: **MEASURED**. Toolchain: `blood 0.0.22 (#22a8a91f, store vintage #97d9c993)`. Host: Linux x86_64. Reproduction: the two commands above.

| Cage | `blood test` | Runtime checks | Dual build byte-identical | Negative controls | Artifact | SHA256 |
| --- | --- | --- | --- | --- | --- | --- |
| json-depth-guard | 7/7 passed | 38/38 passed | yes | 2/2 compile-blocked, exit 1, `service_wiring` | `libjson_depth_guard.so`, 74256 bytes | `0c5bc4a3c05dcf7a7b488636eb6d3d86d047d676d962d7a54449ea96fc2ba31a` |
| spend-cap-guard | 10/10 passed | 25/25 passed (includes 2352 grid comparisons) | yes | 2/2 compile-blocked, exit 1, `service_wiring` | `libspend_cap_guard.so`, 46416 bytes | `48b5c6df9163bd429cf5d7426e0253f43af90ee0bf7ea7334a750ce47e2e409a` |

Both cages: `blood check` reported `ok: check`, `blood lint` reported `ok: 0 lint findings`, declared caps `[]`, static scan found no forbidden references. The NULL-slice trap firewall trapped (trap code 9) and recovered (trap code 0) in both cages.

Negative control diagnostics:

- `rejected service_wiring: cannot provide \`std.sys.Env\`: package does not declare capability \`.Env\``
- `rejected service_wiring: cannot provide \`std.sys.Stdio\`: package does not declare capability \`.Stdio\``

## Honest boundaries

Capability ceilings constrain safe Blood code at compile time. They are not a replacement for OS-level sandboxing when running untrusted host code or arbitrary foreign libraries. `json-depth-guard` checks nesting, bracket balance, string termination, escapes, and byte validity; it is not a full JSON grammar validator.

## License

[MIT](LICENSE)
