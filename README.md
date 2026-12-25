# Blood Cages

> Drop-in `caps: []` security cages for the [Blood programming language](https://github.com/anomalyco/blood), compiled as C ABI shared libraries.

Maintained by [Build on Blood (BoB)](https://github.com/build-on-blood). **Blood in, Blood out.**

A cage is a small, pure Blood library that answers one security question (is this input too deeply nested, would this spend exceed the cap) and exports that answer over the C ABI so Python, Node, Go, or C hosts can call it. Every cage declares `caps: []` in `package.blood`, so the Blood compiler rejects any attempt to use filesystem, network, environment, process, or standard IO effects.

## Cages

| Cage | What it decides | Exports |
| --- | --- | --- |
| [json-depth-guard](cages/json-depth-guard/) | Maximum nesting depth of JSON-like input, and whether it is within a caller-supplied limit. | `bob_json_max_depth`, `bob_json_depth_check` |
| [spend-cap-guard](cages/spend-cap-guard/) | Whether a spend, or a batch of spends, stays within a cap without `u64` overflow. | `bob_spend_check`, `bob_spend_batch_check`, `bob_spend_remaining` |
| [secret-token-scanner](cages/secret-token-scanner/) | How many common secret prefixes (`ghp_`, `github_pat_`, `sk-`, `AKIA`, `-----BEGIN`) a byte slice contains, and which kind comes first. | `bob_secret_hit_count`, `bob_secret_first_class`, `bob_secret_class_count` |
| [rate-window-guard](cages/rate-window-guard/) | Fixed-window and token-bucket rate budgets: allow/deny, remaining quota, and retry-after in ms, with overflow-safe integer math. | `bob_fw_check`, `bob_fw_remaining`, `bob_fw_retry_after_ms`, `bob_tb_check`, `bob_tb_remaining`, `bob_tb_retry_after_ms` |
| [tool-call-guard](cages/tool-call-guard/) | Whether an agent tool call is allowed: https URL allowlist, lexical path guard under `/srv/agent`, and argument/secret-egress checks with a token-boundary `sk-` match. | `bob_tool_url_check`, `bob_tool_path_check`, `bob_tool_args_check`, `bob_tool_call_check` |

## C caller example

[examples/c-caller/](examples/c-caller/) loads `libspend_cap_guard.so` at runtime with `dlopen`/`dlsym` and calls the cage exports directly from C. Measured with Debian clang 19.1.7 (`-O2 -std=c11 -Wall -Wextra -Werror`): 21/21 checks passed, including the 2352-case grid and the NULL-slice trap (code 9) and recovery (code 0). Run it from the repository root with `sh examples/c-caller/run.sh`.

## Host wrappers: Python and Node.js

| Wrapper | Location | Loads | Dependencies |
| --- | --- | --- | --- |
| Python | [sdk/python/](sdk/python/) | native `dist/*.so` libraries through `ctypes` | Python standard library only |
| Node.js | [sdk/node/](sdk/node/) | `sdk/node/wasm/*.wasm` (`wasm32-unknown-unknown`, `--emit cdylib`) through the built-in `WebAssembly` API | Node.js built-ins only |

Python quick start (from `sdk/python/`):

```python
from blood_cages import BloodCages

with BloodCages() as cages:
    cages.spend_check(250, 500, 1000)             # 0 = ALLOW
    cages.json_depth_check(b"[[[[]]]]", 3)        # 1 = DENY_TOO_DEEP
    cages.secret_hit_count(b"token=ghp_EXAMPLE")  # 1
```

Node.js quick start (from the repository root):

```js
import { BloodCages } from "./sdk/node/blood_cages.mjs";

const cages = await BloodCages.load();
cages.spendCheck(501, 500, 1000);          // 2 = DENY_OVER_CAP
cages.jsonDepthCheck("[[[[]]]]", 3);       // 1 = DENY_TOO_DEEP
cages.secretHitCount("token=ghp_EXAMPLE"); // 1n
```

Measured test commands, run from the repository root:

```sh
python3 sdk/python/test_python_sdk.py   # compiles all 6 cages from source, then tests the Python wrapper
python3 sdk/node/build_wasm.py --check  # rebuilds all 5 Wasm modules twice and compares with sdk/node/wasm/
node sdk/node/test_node_sdk.mjs         # tests the Node.js wrapper
```

Measured with Python 3.13.5, Node.js v24.24.0, and Blood `0.0.22 (#22a8a91f, store vintage #97d9c993)` on Linux x86_64:

| Wrapper | Result | Notes |
| --- | --- | --- |
| Python `ctypes` | 174/174 checks passed | Fresh source builds of all 5 cages matched the committed `dist/` SHA256 digests. NULL-slice trap code 9 and recovery code 0 on the three slice cages. |
| Node.js Wasm | 182/182 checks passed | All 5 cages compiled to Wasm; each dual build byte-identical; `WebAssembly.Module.imports(mod).length === 0` for all 5. NULL-slice calls raise `BloodTrapError` (trap code 9) and later valid calls succeed. |

In the Wasm builds a refused call throws a `WebAssembly.RuntimeError`, and the Wasm trap record stays at 9 after later valid calls (the native record resets to 0). The Node.js wrapper detects traps from the thrown error.

## Manifest convention

Blood `0.0.22` declares packages in `package.blood` (this is what `blood new` generates). There is no `blood.toml` in this toolchain, so each cage ships `package.blood`.

## Verify

Requires Blood `0.0.22` and Python 3.10+. The compiler is resolved from `BLOOD_BIN`, then `blood` on `PATH`, then `~/.blood/toolchains/v0.0.22/blood`.

```sh
python3 scripts/verify_cage.py cages/json-depth-guard
python3 scripts/verify_cage.py cages/spend-cap-guard
python3 scripts/verify_cage.py cages/secret-token-scanner
python3 scripts/verify_cage.py cages/rate-window-guard
python3 scripts/verify_cage.py cages/tool-call-guard
```

The verifier checks the `caps: []` declaration, runs `blood check`, `blood lint`, and `blood test`, scans for escape hatches, compiles each negative control in an isolated `caps: []` package and requires a `service_wiring` rejection, builds twice with separate `--db` stores and requires byte-identical SHA256 digests, then runs the ctypes runtime tests against `dist/`. It writes `dist/MANIFEST.sha256`, `dist/build-receipt.json`, and `verification.json`.

## Measured results

Evidence class: **MEASURED**. Toolchain: `blood 0.0.22 (#22a8a91f, store vintage #97d9c993)`. Host: Linux x86_64. Reproduction: the commands above.

| Cage | `blood test` | Runtime checks | Dual build byte-identical | Negative controls | Artifact | SHA256 |
| --- | --- | --- | --- | --- | --- | --- |
| json-depth-guard | 7/7 passed | 38/38 passed | yes | 2/2 compile-blocked, exit 1, `service_wiring` | `libjson_depth_guard.so`, 74256 bytes | `0c5bc4a3c05dcf7a7b488636eb6d3d86d047d676d962d7a54449ea96fc2ba31a` |
| spend-cap-guard | 10/10 passed | 25/25 passed (includes 2352 grid comparisons) | yes | 2/2 compile-blocked, exit 1, `service_wiring` | `libspend_cap_guard.so`, 46416 bytes | `48b5c6df9163bd429cf5d7426e0253f43af90ee0bf7ea7334a750ce47e2e409a` |
| secret-token-scanner | 10/10 passed | 32/32 passed (includes 1500 randomized reference comparisons) | yes | 2/2 compile-blocked, exit 1, `service_wiring` | `libsecret_token_scanner.so`, 47696 bytes | `e790cd5dc8d8bb8ce56b01594d7bece02eee9b1e5cae09a95e5c6497c3c745e1` |
| rate-window-guard | 13/13 passed | 37/37 passed (includes 20000 fixed-window and 20000 token-bucket randomized reference comparisons) | yes | 2/2 compile-blocked, exit 1, `service_wiring` | `librate_window_guard.so`, 49808 bytes | `b39ea3591b0f5110316ed18f261f9912d1ff6c6455e993af855ab44a764e80ac` |
| tool-call-guard | 15/15 passed | 31/31 passed | yes | 2/2 compile-blocked, exit 1, `service_wiring` | `libtool_call_guard.so`, 53072 bytes | `b8abd50d859a1c2e17367655cfa54fec858bd83343265b20c6f1ee4792dd0e6a` |

All five cages: `blood check` reported `ok: check`, `blood lint` reported `ok: 0 lint findings`, declared caps `[]`, static scan found no forbidden references. The NULL-slice trap firewall trapped (trap code 9) and recovered (trap code 0) in json-depth-guard, spend-cap-guard, and secret-token-scanner. rate-window-guard takes only integer arguments, so it has no slice parameter to trap on.

Negative control diagnostics:

- `rejected service_wiring: cannot provide \`std.sys.Env\`: package does not declare capability \`.Env\``
- `rejected service_wiring: cannot provide \`std.sys.Stdio\`: package does not declare capability \`.Stdio\``

## Honest boundaries

Capability ceilings constrain safe Blood code at compile time. They are not a replacement for OS-level sandboxing when running untrusted host code or arbitrary foreign libraries. `secret-token-scanner` matches a fixed list of prefixes and is a heuristic, not a verdict. `json-depth-guard` checks nesting, bracket balance, string termination, escapes, and byte validity; it is not a full JSON grammar validator.

## License

[MIT](LICENSE)

## Cage 6: prompt-guard

Pure `caps: []`, zero-allocation prompt-injection and untrusted-content scanner.

- Native `.so`: `55,568` bytes (SHA256 `95fc515461a50df33d2b4321cd6b0bc002331a998ce716246e018a9a8d69c7d6`, dual byte-identical)
- Wasm `.wasm`: `7,633` bytes (SHA256 `64605e0c8b7104d413e059611d4f5525788669471d96f98141261d50ec65a242`, dual byte-identical, 0 imports)
- Tests: Blood `11/11`, ctypes `12/12`, C caller `11/11`, Python SDK `174/174`, Node Wasm SDK `182/182`
