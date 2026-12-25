# Node.js SDK for blood-cages

Zero-dependency Node.js (ESM) wrapper around the five `caps: []` Blood cages compiled to WebAssembly (`wasm32-unknown-unknown`, `--emit cdylib`). It uses only the built-in `WebAssembly` API and `node:` modules. No npm install is needed.

| File | Purpose |
| --- | --- |
| `blood_cages.mjs` | `BloodCages` class: compiles and instantiates the modules with an empty import object, runs `__wasm_call_ctors`, manages `blood_alloc`/`blood_free` slice buffers, normalizes `BigInt` results. |
| `build_wasm.py` | Builds every cage twice with fresh `--db` stores, requires byte-identical output and 0 imports, writes `wasm/`. |
| `test_node_sdk.mjs` | Live test suite. |
| `wasm/` | Committed `.wasm` modules, `MANIFEST.sha256`, and `wasm-build-receipt.json`. |

## Quick start

```sh
node --input-type=module -e '
import { BloodCages } from "./sdk/node/blood_cages.mjs";
const cages = await BloodCages.load();
console.log(cages.spendCheck(250, 500, 1000));             // 0 = ALLOW
console.log(cages.spendCheck(501, 500, 1000));             // 2 = DENY_OVER_CAP
console.log(cages.jsonDepthCheck("[[[[]]]]", 3));          // 1 = DENY_TOO_DEEP
console.log(cages.secretHitCount("token=ghp_EXAMPLE"));    // 1n
console.log(cages.fixedWindowCheck(1500, 1000, 1000, 9, 10, 2)); // 1 = DENY_LIMIT
'
```

Byte inputs accept a string (UTF-8 encoded), `Uint8Array`, `ArrayBuffer`, or another typed-array view. `u64` arguments accept a `BigInt` or a safe integer `Number`. `u64` and `i64` results are returned as `BigInt`; `u32` decision codes are returned as `Number`.

## Methods

| Cage | Methods |
| --- | --- |
| json-depth-guard | `jsonMaxDepth(data)`, `jsonDepthCheck(data, maxDepth)` |
| spend-cap-guard | `spendCheck(amount, alreadySpent, cap)`, `spendBatchCheck(amounts, alreadySpent, cap)`, `spendRemaining(alreadySpent, cap)` |
| secret-token-scanner | `secretHitCount(data)`, `secretFirstClass(data)`, `secretClassCount(data, secretClass)` |
| rate-window-guard | `fixedWindowCheck/Remaining/RetryAfterMs(...)`, `tokenBucketCheck/Remaining/RetryAfterMs(...)` |
| tool-call-guard | `toolUrlCheck(data)`, `toolPathCheck(data)`, `toolArgsCheck(data, maxBytes)`, `toolCallCheck(kind, data, maxBytes)` |

## Wasm ABI notes (measured)

- All five modules declare **0 imports** (`WebAssembly.Module.imports(mod).length === 0`).
- Pointers and slice lengths are `i32` (plain numbers); `u64` values are `BigInt`.
- A refused call, such as a NULL slice pointer with non-zero length, throws a `WebAssembly.RuntimeError` and records trap code 9. The wrapper raises `BloodTrapError` instead, and later valid calls still return correct results.
- Unlike the native library, the Wasm trap record is sticky: valid calls after a trap do not reset it to 0. The wrapper detects traps from the thrown error, not from the record.

## Build and test

```sh
python3 sdk/node/build_wasm.py           # rebuild sdk/node/wasm/ (needs Blood 0.0.22 and wasm-ld)
python3 sdk/node/build_wasm.py --check   # rebuild in a temp dir and compare with sdk/node/wasm/
node sdk/node/test_node_sdk.mjs
```

Measured with Node.js v24.24.0, Blood `0.0.22 (#22a8a91f, store vintage #97d9c993)`, and Debian LLD 19.1.7 on Linux x86_64. All five cages compiled to Wasm, each with two byte-identical builds and 0 imports:

| Cage | Module | Size (bytes) | SHA256 | Dual build byte-identical | Imports |
| --- | --- | --- | --- | --- | --- |
| json-depth-guard | `json_depth_guard.wasm` | 7314 | `016eb78fe225d6331ac69db8e87d9dc7767665ad64daa58dcfc345adc8a0919a` | yes | 0 |
| spend-cap-guard | `spend_cap_guard.wasm` | 3251 | `f85c56d6660c8d54584ab0ad8d41c6ed6dc53a59cb676eb5e3185ba74ce4e8ec` | yes | 0 |
| secret-token-scanner | `secret_token_scanner.wasm` | 4460 | `68aba82a1414c2fa6aa04160baeef8fe88022235c1b0bf41f24e928c0d000f24` | yes | 0 |
| rate-window-guard | `rate_window_guard.wasm` | 5114 | `26148a0a9e9d2b9eacd456e3fcb1a12e37871cc6bac4e395935c3a883f153c8f` | yes | 0 |
| tool-call-guard | `tool_call_guard.wasm` | 8949 | `1c940e031cb5010e1d329971cb3ae4dea2a5a8af2949667b881aede0bb5121cd` | yes | 0 |

Node.js test suite: **167/167 checks passed**, covering manifest digests, 0 imports, valid inputs, boundary values, deny cases, a 2352-case spend grid, 1000 seeded random scanner inputs, host-side argument rejection, and the NULL-slice trap (`BloodTrapError`, code 9) with recovery for the three cages that take slices.
