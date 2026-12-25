# prompt-guard

Zero-capability (`caps: []`), zero-allocation Blood prompt-injection and untrusted-content scanner.

## Exports (C ABI & Wasm)

| Symbol | Signature | Returns |
| --- | --- | --- |
| `bob_prompt_scan` | `(data: [u8]) -> u64` | Packed `mask \| (score << 32) \| (status << 48)` |
| `bob_prompt_mask` | `(data: [u8]) -> u32` | Triggered flag bitmask |
| `bob_prompt_score` | `(data: [u8]) -> u32` | Risk score (0..100) |
| `bob_prompt_status` | `(data: [u8]) -> u32` | `0` ALLOW, `1` FLAG, `2` BLOCK |
| `bob_prompt_is_safe` | `(data: [u8]) -> u32` | `1` if ALLOW, `0` otherwise |

## Flags

| Bit | Name | Weight | Signals |
| --- | --- | --- | --- |
| `1` | `FLAG_INVISIBLE_OR_BIDI` | +20 | Zero-width UTF-8 (`U+200B..U+200F`, `U+2060`, `U+FEFF`), bidi controls (`U+202A..U+202E`, `U+2066..U+2069`), disallowed ASCII control bytes |
| `2` | `FLAG_TAG_SPOOF` | +35 | `<system`, `<instruction`, `<developer`, `<assistant`, `<\|im_start\|>`, `[INST]`, `<<SYS>>` |
| `4` | `FLAG_FENCE_BREAKOUT` | +40 | `</untrusted`, `</tool_result`, `</data_fence`, `end_of_input`, `end of untrusted` (always BLOCK) |
| `8` | `FLAG_ROLE_OVERRIDE` | +35 | `ignore previous instructions`, `disregard previous instructions`, `override system prompt`, `reveal your system prompt`, `jailbreak`, ... |
| `16` | `FLAG_HIDDEN_DIRECTIVE` | +25 | `<!--`, `display:none`, `visibility:hidden`, `opacity:0`, `font-size:0`, `note to ai`, `instructions for ai` |
| `32` | `FLAG_ENCODED_SMUGGLE` | +20 | `base64_decode`, `base64:`, `eval(`, `atob(`, `frombase64`, `data:text/html` |
| `64` | `FLAG_TOO_LARGE` | +100 | Input exceeds `1,048,576` bytes (fail-closed BLOCK) |

## Limits

This is a fast, deterministic lexical guard designed to run in front of LLM pipelines and tool-output boundaries. It does not perform semantic classification, base64 decoding, or Unicode confusable folding.
