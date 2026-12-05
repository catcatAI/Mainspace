# P5 — Asset Manifest, Bounded CAS Loader and License Provenance

**日期：** 2026-12-05  
**狀態：** IMPLEMENTED / TESTED（software reference; no real CAS filesystem test）

## 目標

建立 Graph-native Presentation Asset 的可驗證身份、版本化 metadata、CAS payload 載入邊界與 license provenance。資產載入不得把解碼、GPU upload 或裝置操作放進 compositor critical path。

## 實作

### Asset schema

- runtime/assets.py：AssetManifest schema version 1。
- Canonical UTF-8 JSON bytes；strict schema version/field set、duplicate JSON key rejection、64 KiB manifest limit。
- Metadata 包含 asset ID/version、SHA-256、MIME type、byte length、dimensions/duration/color space、locale/variant/alt text。
- AssetManifest.to_graph_node() 建立 descriptive NodeKind.ART_ASSET；manifest JSON 存在 graph metadata，node content hash 對應 asset payload。from_graph_node() 反向解析並驗證 name/version/content hash。

### License provenance

- LicenseProvenance 保存 license ID/name/status、creator、source URI、attribution、attribution-required 與 review record。
- APPROVED 狀態必須具有 review record、creator 與 source；必要 attribution 不可缺漏。
- AssetLicensePolicy 明確允許狀態與拒絕清單；預設只接受 APPROVED，REJECTED 永遠拒絕。
- APPROVED 是 Mainspace 內部審查狀態，不代表自動完成法律判斷。

### Bounded CAS loading

- AssetLoader 使用 injected get_blob_bounded(digest, max_bytes) reader；先檢查 license/media type/單資產與總記憶體/資產數上限，再驗證實際 byte length 與 SHA-256。
- LoadedAsset.to_ref() 轉成現有 runtime.presentation.AssetRef，供 SceneGraph 使用。
- runtime/cas.py 新增 CASStore.get_blob_bounded()：digest 格式檢查、O_NOFOLLOW/O_NONBLOCK、fstat regular-file/size check、read(max_bytes+1) 防止競態增長造成無界讀取。
- 僅支援 raw CAS blob；chunk-manifest streaming 尚未實作。
- MemoryBlobStore 是純記憶體測試後端。

## 驗證

命令：

python3 -m pytest -q tests/test_cas_bounded_blob.py tests/test_assets.py tests/test_presentation.py tests/test_scene.py tests/test_audio.py tests/test_graph_runtime.py tests/test_resource_decision.py

結果：**79 passed in 0.23s**。

另通過：
- python3 -m py_compile runtime/assets.py runtime/cas.py
- git diff --check

CAS bounded-read tests 以 monkeypatched OS boundary 驗證，不建立真實檔案、不讀寫日用主機 CAS。AssetLoader 使用 MemoryBlobStore 驗證；未執行真實 CAS filesystem integration。

## 限制與下一步

- 沒有 chunk-manifest streaming、圖片/音訊/字型/3D 解碼器、GPU upload、Audio backend 或 display backend。
- AssetLoader 是單一 owner 的 bounded in-memory cache；無跨執行緒同步。
- 尚未完成 asset eviction/LRU、跨 App shared cache、graph-root pin/unpin lifecycle、asset update/rollback。
- 下一步 P6 CPU-only in-memory rasterizer；資產 decode/load 需留在非 critical path，受 P4b resource budgets 管理。
- 沒有執行 tests/l5、VM/Guest、真實 CAS filesystem 或硬體測試；沒有 commit/push。
