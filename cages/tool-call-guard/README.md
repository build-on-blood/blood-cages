# tool-call-guard

A `caps: []` Blood 0.0.22 cage that decides whether an agent tool call is allowed. It checks an `https` URL against a domain allowlist, a filesystem path against the root `/srv/agent`, and tool-call arguments for size, control bytes, and credential prefixes. Built as a C ABI shared library (`cdylib`) and as a 0-import `wasm32-unknown-unknown` module.

## Exports

```c
uint32_t bob_tool_url_check(const uint8_t *url_ptr, size_t url_len);
uint32_t bob_tool_path_check(const uint8_t *path_ptr, size_t path_len);
uint32_t bob_tool_args_check(const uint8_t *args_ptr, size_t args_len, uint64_t max_bytes);
uint32_t bob_tool_call_check(uint32_t kind, const uint8_t *input_ptr, size_t input_len, uint64_t max_bytes);
```

`kind` is 0 for a URL, 1 for a path, and 2 for arguments. Any other kind returns 255.

URL codes: 0 ALLOW, 1 empty, 2 too long, 3 bad byte, 4 scheme is not https, 5 userinfo `@`, 6 bad authority, 7 IP literal, 8 localhost, 9 not allowlisted, 10 bad host characters.

Path codes: 0 ALLOW, 1 empty, 2 too long, 3 NUL, 4 control byte, 5 backslash, 6 not absolute, 7 `..` segment, 8 percent-encoding, 9 outside `/srv/agent`.

Argument codes: 0 ALLOW, 1 too large, 2 bad limit, 3 control byte, 4 credential pattern. The `sk-` prefix matches only at a token boundary: the start of the input, or a preceding byte outside `[A-Za-z0-9]`. So `task-list` is allowed, while `sk-live123`, `key=sk-abc`, and `"sk-abc"` are denied.

## Limits

The path check is lexical and does not resolve symlinks. The URL check does not resolve DNS. The secret scan is prefix based and is a heuristic, not a verdict. `caps: []` constrains the Blood code; it does not sandbox the host process.

Verify from the repository root: `python3 scripts/verify_cage.py cages/tool-call-guard`.
