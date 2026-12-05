# P6a — CPU-only Geometry Rasterizer

**日期：** 2026-12-05  
**狀態：** IMPLEMENTED / TESTED（in-memory software reference）

## 實作

- runtime/rasterizer.py：RGBA8 premultiplied PixelSurface，solid-color rectangle rasterizer。
- Stable z-order、alpha/opacity compositing、per-command clip rectangle、affine transform（translation/scale/rotation inverse mapping）、pixel-center coverage。
- SceneNode/DrawCommand 增加 optional fill_color；SoftwareRasterizer.render_scene() 可直接處理 SceneFrame solid-fill commands。
- RasterLimits 限制 surface width/height/pixels/bytes、command count、estimated pixel operations；在配置輸出 buffer 前先計算工作量上限；working-memory cap 同時計入 mutable buffer 與 immutable output copy。
- Asset-backed SceneFrame commands 明確拒絕，直到 image decoder 實作，不會靜默輸出錯誤內容。
- 僅在記憶體建立 byte buffer；不寫檔、不開 display device、不呼叫 GPU/DRM。

## 驗證

命令：

python3 -m pytest -q tests/test_rasterizer.py tests/test_scene.py tests/test_assets.py tests/test_cas_bounded_blob.py tests/test_presentation.py tests/test_audio.py tests/test_resource_decision.py tests/test_resource_budget.py tests/test_frame_scheduler.py tests/test_resource_priority.py tests/test_presentation_supervisor.py tests/test_graph_runtime.py

結果：**157 passed in 0.21s**。

另通過：
- python3 -m py_compile runtime/rasterizer.py runtime/scene.py runtime/assets.py runtime/cas.py runtime/resource_decision.py runtime/frame_scheduler.py
- git diff --check

## 限制

- 無 image/audio/font/3D decoding；asset-backed commands 會明確拒絕。
- 無 antialiasing、text shaping、font rasterization、gradients、shadows、color management、HDR。
- Scene clipping 目前是 command-level clip，尚無 inherited parent clip stack。
- 無 compositor、window system、GPU、DRM/KMS、Wayland、monitor 或 physical display output。
- 測試只驗證 deterministic in-memory pixel buffer，不代表 visual quality、real-time scheduling 或 hardware display continuity。
- 未執行 tests/l5、VM/Guest 或硬體測試；沒有 commit/push。

## 下一步

P6b：asset-backed image decode、font/text shaping、inherited scene clipping、color management。仍需把解碼與資產載入放在 compositor critical path 之外，並受 P4b 資源預算管理。
