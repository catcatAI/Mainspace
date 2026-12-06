# W4.9-P6b.2 — Bounded asset decoder contract

**Date:** 2026-12-06  
**Status:** ACCEPTED — injected fake-decoder scope  
**Previous:** P6b.1 inherited scene clipping  
**Next:** P6b.3 bounded async asset lifecycle and explicit fallback

## Implemented

Added `runtime/asset_decode.py`:

- `DecodeLimits` bounds encoded bytes, decoded width/height, pixel count, RGBA bytes, frame count and metadata bytes.
- Immutable `DecodeRequest` and `DecodedImage` carry the verified manifest/encoded bytes and decoded RGBA8 output.
- `AssetDecoder` is an injected protocol; it performs decode only and has no filesystem/network/device API.
- `AssetDecodeService` rechecks license approval, media allowlist, encoded byte length and SHA-256 before invoking the decoder.
- Decoder output is validated for exact type, dimensions, pixel/byte/frame/metadata budgets, RGBA payload length, pixel format, and manifest dimension/color-space claims.
- Initial decoder media allowlist is PNG/JPEG/WebP only. SVG is deliberately excluded until a separate sanitization/vector-rasterization boundary exists.
- Output is unpremultiplied RGBA8 with source color-space metadata preserved. Color conversion and premultiplication are deferred to P6b.5.
- Decoder errors are explicit typed failures; no fallback is synthesized in this slice.

Default limits: 16 MiB encoded input, 4096×4096 maximum dimensions, 4,194,304 decoded pixels, 16 MiB decoded RGBA bytes, one frame and 64 KiB metadata.

## Tests

Added `tests/test_asset_decode.py` using deterministic fake decoders only. Coverage includes license rejection before decode, SVG exclusion, encoded byte/hash/length validation, decoded dimension/pixel/byte/frame/metadata budgets, manifest dimension/color reconciliation, decoder contract failures and limit validation.

Explicit suite:

```bash
pytest -q tests/test_asset_decode.py tests/test_assets.py
```

**27 passed in 0.06s** in the original focused decoder acceptance. After adding expanded license/decoder failure and immutable-contract coverage, `pytest -q tests/test_asset_decode.py tests/test_assets.py` passed **47 tests in 0.07s**. Selected `py_compile` and `git diff --check` passed. Selected files contain no `tmp_path`/`tmpdir` fixtures.

## Boundaries

- No real PNG/JPEG/WebP codec is installed or invoked; all decoder behavior is supplied by fake test doubles.
- No async task management, decode cache, fallback rendering, text shaping or color transform implementation yet.
- No filesystem/network/native codec/display/GPU/driver/kernel/VM/hardware tests.
- No commit or push.
