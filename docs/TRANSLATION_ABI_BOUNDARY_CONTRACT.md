# Mainspace Translation ABI Boundary Contract

**狀態：** SPECIFIED（T1-A 初版；尚未實作、尚未凍結為 runtime ABI）  
**版本：** Draft 0.1  
**日期：** 2026-12-05  
**上游：** runtime/contract/gate.py、runtime/contract/handle.py、runtime/contract/errors.py、runtime/mainspace/manager.py  
**下游：** HLE、syscall translator、DBT bridge、device command adapter

## 1. 目的與範圍

定義 Guest ABI 與 Mainspace ABI 之間的型別與信任邊界，避免把 Guest 整數、指標、FD 或錯誤碼直接當成 Host/Mainspace 對應件。

本文件只定義純資料契約，不實作 syscall interception、process_vm、seccomp、ptrace、namespace、Guest process、JIT 或硬體操作。

核心規則：

1. Guest address 永遠不是 Host pointer。
2. Guest FD/HANDLE、Mainspace Handle、Graph NodeHandle、Host FD 是不同命名空間與型別。
3. Guest 參數必須先驗證與轉成 bounded descriptor，再呼叫 Mainspace service。
4. translator 不持有任意裝置權限，也不定義 FS/Memory/Scheduler 等系統語意。
5. 未知 ABI、syscall、flag、buffer shape 或 capability 預設拒絕。

## 2. 與現有 Gate ABI 的關係

現有 Gate ABI 位於 runtime/contract/gate.py：
- GateCall 固定四個 u64 args，另有 arg_block、cookie、persona_tag。
- GateResult 以 status、trap_class、out_len、handle_out、policy_id、aux 表達結果。
- Gate ABI major/minor 目前由 runtime/contract/trap.py 定義為 2.1。
- HandleTable 的 handle 編碼是 generation:u32 + index:u32；rights 位於 HandleEntry，不在 handle 整數本身。
- Mainspace.manager.gate() 依 job、method contract、handle lease、policy point 分發。

本文件不改動既有 GateCall/GateResult 二進位布局，不宣稱 Draft 0.1 已與現有 ABI 相容。它定義 translator 前置驗證層的資料模型；未來如需將 descriptors 編碼進 Gate payload/arg_block，必須另立 schema/version 與相容測試。

## 3. 身份與 ABI 描述

### 3.1 GuestAbiDescriptor

| 欄位 | 型別 | 規則 |
|---|---|---|
| abi_id | string | 穩定識別，例如 linux-x86_64-v1 |
| family | enum | linux / win32 / wasm / other |
| version | string | ABI/OS 版本，禁止以模糊名稱代替 |
| isa | enum/string | x86_64 / arm64 / wasm32 等 |
| word_bits | integer | 僅允許明確支援值 |
| pointer_bits | integer | 必須與 ABI 定義一致 |
| endianness | enum | little / big |
| calling_convention | string | 明確名稱與版本 |
| structure_abi | string | packing/alignment/layout profile |
| feature_set | immutable set | 明確宣告可用功能 |
| source_hash | optional string | ABI profile/schema digest |

驗證：
- pointer_bits 不得大於 word_bits。
- 未知 isa、endianness、calling convention 或 structure profile 不得猜測。
- ABI descriptor 在單一 execution instance 生命週期內不可變；切換 ABI 必須建立新 instance。

### 3.2 TargetAbiDescriptor

描述 Mainspace 端 ABI/profile。初版固定為 Mainspace Gate ABI 2.1 的識別，不以 host Python/native ABI 取代。Host architecture 另作 execution environment metadata，不得混入 Guest ABI identity。

## 4. 呼叫描述與緩衝區

### 4.1 CallDescriptor

| 欄位 | 型別 | 說明 |
|---|---|---|
| call_id | opaque string | 唯一追蹤 ID |
| source_abi_id | string | 必須命中已註冊 GuestAbiDescriptor |
| interface_id | string | syscall/API/command namespace |
| interface_version | string | 來源介面版本 |
| operation | string/integer | syscall number 或 API operation ID |
| arguments | immutable tuple | 已解碼純量；不含 host pointer |
| buffers | immutable tuple | BufferDescriptor references |
| guest_thread_id | integer/string | Guest identity only |
| sequence | uint64 | 單一 Guest instance 內單調遞增 |
| deadline_ns | optional uint64 | 使用指定 monotonic clock domain |
| trace_flags | bitset | 僅允許已定義 flags |

呼叫不得攜帶 Python object、callable、file object、ctypes pointer 或未驗證的原始 host address。

### 4.2 BufferDescriptor

| 欄位 | 型別 | 說明 |
|---|---|---|
| buffer_id | opaque string | translator 內部引用 ID |
| guest_address | unsigned integer | Guest virtual address；只作數值驗證與 Guest memory broker lookup |
| length | unsigned integer | 必須低於 per-call/per-interface 上限 |
| direction | enum | IN / OUT / INOUT |
| alignment | integer | 明確要求且需驗證 |
| element_size | optional integer | 結構陣列元素大小 |
| schema_id | optional string | buffer layout/version |
| generation | uint64 | Guest memory mapping generation |
| lease_id | optional opaque string | memory broker 授權租約 |

禁止：
- 將 guest_address cast 成 ctypes pointer 或 Python memoryview。
- 無上限配置 length 指定的記憶體。
- 對 OUT/INOUT buffer 未初始化資料直接回傳。
- 在 lease/generation 失效後繼續使用 buffer。
- 允許整數溢位、乘法溢位或 offset+length overflow。

初版沒有 GuestMemoryBroker，故目前只能測試 descriptor validation；任何實際讀寫 Guest memory 都是後續獨立工作包。

## 5. Handle Translation

### 5.1 HandleTranslation

| 欄位 | 型別 | 說明 |
|---|---|---|
| source_namespace | enum | GUEST_FD / GUEST_HANDLE / GRAPH_NODE_HANDLE / OTHER |
| source_value | unsigned integer/string | 來源命名空間值 |
| target_namespace | enum | MAINSPACE_HANDLE / HOST_FD / GRAPH_NODE_HANDLE |
| target_value | opaque value | 只由授權 broker 建立 |
| owner_instance | opaque string | 所屬 Guest/Job instance |
| rights | immutable set | READ/WRITE/EXEC/MAP 等最小權限 |
| generation | uint32/uint64 | 防止 stale reuse |
| state | enum | VALID / CLOSING / REVOKED / CLOSED |
| lease_id | optional string | 單次 operation lease |

### 5.2 不變式

- 不同 namespace 的數值即使相同也不代表同一物件。
- Guest FD 不能直接傳給 Mainspace service 當作 Handle。
- Host FD 不得回傳給 Guest 作為 Guest FD；必須經 Guest FD allocator 建立獨立映射。
- 映射建立時檢查 owner、rights、generation、object type 與 policy。
- close/revoke 必須 idempotent；stale generation 不得命中重用後的新物件。
- HandleTranslation table 是 broker 私有狀態；translator 只持 opaque reference/lease。

## 6. Error Translation

### 6.1 ErrorTranslation

| 欄位 | 型別 | 說明 |
|---|---|---|
| source_domain | enum/string | errno / NTSTATUS / HRESULT / signal / exception / wasm trap |
| source_code | integer/string | 原始錯誤 |
| target_code | MsError/integer | Mainspace 結果 |
| retry_class | enum | NEVER / RETRY_SAME / RETRY_AFTER_STATE_CHANGE |
| semantic_loss | boolean | 是否有資訊損失 |
| explanation_id | string | 可查詢的穩定說明 ID |

### 6.2 原則

- 不可把未知錯誤統一映射為 success。
- 不可把 access denied、not supported、resource exhausted、stale handle 混成同一錯誤。
- retryable 必須符合 Mainspace 明確 retry policy；不得由 translator 自行無限重試。
- 原始錯誤碼需保留於 bounded diagnostic trace，但不可洩漏 Guest memory 或秘密資料。

## 7. Capability Requirement

每一個 interface operation 都必須有靜態 CapabilityRequirement：

| 欄位 | 說明 |
|---|---|
| capability_id | 穩定能力名稱 |
| target_service | Mainspace service/gate |
| required_rights | 最小 rights set |
| object_type | 允許的目標物件類型 |
| policy_point | Mainspace policy point |
| resource_class | CPU/MEMORY/STORAGE/NETWORK/GPU/AUDIO/INPUT 等 |
| max_input_bytes | 單次輸入上限 |
| max_output_bytes | 單次輸出上限 |
| may_block | 是否可能阻塞 |
| timeout_class | 有界逾時策略 |
| supported_state | SUPPORTED / PARTIAL / UNSUPPORTED |

Translator 不可因 Guest 宣告 capability 就授權。最終授權只能由 Mainspace policy/broker 依 Job identity、object ownership、rights 與資源預算決定。

## 8. Translation Result 與 Trace

### 8.1 TranslationResult

| 欄位 | 說明 |
|---|---|
| outcome | FORWARDED / EMULATED / REJECTED / UNSUPPORTED / RETRY |
| gate_call | optional GateCall descriptor |
| error | optional ErrorTranslation |
| output_buffers | bounded immutable descriptors |
| policy_id | Mainspace policy decision reference |
| resource_charge | measured/charged resource summary |
| trace_id | bounded trace identity |

REJECTED/UNSUPPORTED 不得攜帶假成功結果。FORWARDED 不代表服務已成功；必須等 GateResult 才能形成最終結果。

### 8.2 TranslationTrace

記錄 source ABI、interface/version、operation、translator version、call sequence、capability decision、result class、latency bucket、buffer sizes 與 error code。不得記錄原始 buffer bytes、密碼、完整路徑或任意 Guest memory。

Trace 必須有每 Job 容量上限、總容量上限、保留策略與 overflow counter。

## 9. 驗收與測試邊界

T1-A 的純資料測試應覆蓋：
- ABI descriptor 合法/非法組合、未知版本、immutable identity。
- buffer 長度、alignment、方向、generation、整數溢位與 per-interface cap。
- namespace 混用、stale handle、owner mismatch、rights escalation。
- error mapping 的未知碼、語意損失與 retry classification。
- capability 缺失、部分支援、resource cap 與 fail-closed。
- trace boundedness、redaction、sequence ordering。

允許測試：純函式、dataclass/schema validation、in-memory fake、固定 fixture、deterministic replay。

禁止測試：runtime/l5、process_vm_readv/writev、seccomp、ptrace、namespace、mount、Landlock kernel integration、KVM/guest、device node/ioctl、GPU/DRM/audio/display backend、實體磁碟。

## 10. 尚未決定（不得假裝已凍結）

1. Guest memory broker 的具體介面與 pin/copy 策略。
2. Gate arg_block 與 BufferDescriptor 的二進位 wire encoding。
3. 32-bit Guest handle/FD 對應與資源耗盡語意。
4. 非同步完成、取消、signal/APC 與跨執行緒同步契約。
5. syscall number table 的來源、版本更新與 ABI feature negotiation。
6. DBT exception/unwind/TLS bridge。
7. Device command schema 與 GPU/audio/input/storage 專屬 capability vocabulary。

這些項目需各自形成契約決策，不得用一個通用 opaque blob 把語意問題藏起來。
