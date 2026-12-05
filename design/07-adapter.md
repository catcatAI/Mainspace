# 卷八：適配層

| 項目 | 內容 |
| --- | --- |
| 本卷職責 | HLE、syscall 轉譯、二進制翻譯、L4、人格參數、拆解器 |
| 上游 | `02-layers.md`、`03-mainspace.md` |
| 下游 | `09`（契約）、`10`（安全）、`12`（選型） |

---

## 1. 適配層是三種技術，不是一種

把它們混為一談，成本估算就會失真。

| 技術 | 切在哪 | 代表 | 覆蓋 | 主要代價 | 何時用 |
| --- | --- | --- | --- | --- | --- |
| **HLE** | API 邊界（DLL／so 替換） | Wine、WSL `/init` | 廣 | 語意最假、邊角多 | 有明確 API 且行為可推斷 |
| **syscall 轉譯** | 系統呼叫邊界 | WSL1 lxcore、gVisor | 中 | 每次跨界 µs 級 | API 太雜或無原始碼 |
| **二進制翻譯** | 指令邊界 | FEX、QEMU TCG、Rosetta 2 | 依 ISA | 翻譯快取、記憶體模型、原子性 | ISA 不同 |
| **L4 虛擬機** | 整機 | KVM + VFIO | 完整 | 資源開銷、整合度 | 前四者都不可行 |

四者可疊加。一支 Windows 遊戲可能是：HLE 換 `kernel32` + syscall 轉譯 + x86→ARM 翻譯 + GPU 命令流翻譯。**成本必須按層相加。**

### 1.1 三條規矩

1. **無狀態**（I1）：不持有可變的影子狀態，只持 handle 與 `const` 快照（帶 generation）。
2. **不實作語意**：遇到「這個 API 該做什麼」，答案是「問主空間」，不是「在這裡寫一段」。
3. **可丟棄**：任何模組能單獨替換或關閉，不影響其他部分。

### 1.2 判斷「這段該不該寫在適配層」

一個測試：**如果主空間換了實作（例如換掉物件命名規則），這段程式要不要改？**

- 要改 → 它屬於主空間。
- 不用改 → 它可以是適配層（純投影）。

---

## 2. 人格（Persona）

### 2.1 人格是一組參數，不是一段程式碼

```c
struct persona_desc {
    uint32_t id;
    const char *family;        /* "win32" / "posix" / "android" / "wasm" */
    uint32_t abi_version;      /* 例如 19045（Win10 22H2）、glibc 2.31 */
    uint32_t path_rules;       /* 大小寫、分隔符、最大長度、保留字、符號連結 */
    uint32_t time_rules;       /* 精度、紀元、時區預設、單調時鐘行為 */
    uint32_t heap_rules;       /* 對齊、可執行堆、LFH、guard page 行為 */
    uint32_t error_model;      /* errno / HRESULT / NTSTATUS / exception */
    uint32_t sched_hints;      /* 優先級映射、quantum、I/O 優先級 */
    uint32_t thread_model;     /* TLS 模型、執行緒建立成本、detach 語意 */
    uint64_t feature_bits;     /* 支援的 API 子集（可查詢、可列舉） */
};
```

**人格不含可執行邏輯。** 這是「人格不進內核」的具體落實（I5）。

### 2.2 人格的作用範圍

| 決定 | 不決定 |
| --- | --- |
| ABI 投影的形狀（哪個 API 存在、參數怎麼擺） | 安全策略（那是 job / tenant / capability） |
| 語意細節（大小寫、錯誤碼、時間精度） | 能不能開這個檔 |
| 可見的命名空間（`persona-private`） | 能連哪個網 |
| 執行緒與排程的提示 | 排程的實際決策（那是內核 + 主空間） |

### 2.3 人格不可變（I3）

執行期切換人格會讓所有 sticky binding、已載入模組、已建立 handle 的語意全部失效。人格在 `exec` 綁定，生命期內不變；要換就 re-exec（保留 job 與能力，重建位址空間）。

### 2.4 人格版本的選擇

- 由 manifest 宣告（安裝時決定）。
- 未宣告時：依二進位的 PE/ELF 標頭與匯入的 DLL 版本推斷。
- 多個版本並存是常態（同一台機器上 Win7 遊戲與 Win11 應用）。**不要試圖統一。**

---

## 3. HLE（函式庫級模擬）

### 3.1 替換單位是模組

```
kernel32.dll  →  runtime.win32.kernel32（主空間服務的投影）
ntdll.dll     →  runtime.win32.ntdll（syscall 邊界，見 4）
user32.dll    →  runtime.win32.user32（surface 與輸入，經顯示經紀）
d3d11.dll     →  runtime.gpu.d3d11（命令流翻譯）
```

替換在**載入期**決定（依 manifest 與 persona），不在執行期。

### 3.2 HLE 的邊界

| 可以 HLE | 不可以 HLE |
| --- | --- |
| 有文件且行為穩定的 API | 未文件的內部行為（`Rtl*` 的實作細節） |
| 錯誤碼可推斷的 API | 「大部分情況對」的 API（例如複雜的 `OVERLAPPED` 時序） |
| 純計算或清楚委派的 API | 依賴真實硬體時序的 API（`QueryPerformanceCounter` 的抖動） |

**「大部分情況對」是最大的陷阱**：它讓 95% 的程式跑起來，剩下 5% 出現無法重現的錯誤，而這 5% 會吃掉 80% 的支援成本。

### 3.3 不支援的 API 要「早失敗」

缺失的匯出**在載入期就報錯**（缺哪個、屬於哪個模組），不要用 stub 回 `TRUE` 假裝成功。假裝成功的 stub 會讓錯誤延後到無法除錯的地方。

---

## 4. syscall 轉譯

### 4.1 分層

```
客體 syscall
   │  （trap 進 shim：LD_PRELOAD 或 seccomp unotify 或 ptrace）
   ▼
翻譯表（syscall 號 → 服務）
   │  已知且可映射 → gate_call
   │  已知且必須模擬 → shim 內實作（極少）
   │  未知 → 記錄 + 回 ENOSYS（並進 miss 熱圖）
   ▼
主空間
```

### 4.2 翻譯表是資料，不是程式碼

```json
{ "nr": 257, "abi": "x86_64", "name": "openat", "service": "fs.open",
  "argmap": ["dirfd:AT_FDCWD->ns", "path:ptr->name", "flags:u32->open_flags"],
  "trap": "T1", "sticky": true }
```

好處：可測試、可覆蓋率統計、可依 persona 給不同表。**不要寫 200 個 `case`。**

### 4.3 常見的假朋友（必須逐個處理，不能靠對照表）

| syscall | 陷阱 |
| --- | --- |
| `ioctl` | 幾千種變體；必須白名單，其餘拒絕 |
| `clone` | flag 組合爆炸；`CLONE_NEW*` 需要 namespace 權限 |
| `mmap` | `MAP_FIXED` 的安全性；W+X 檢查 |
| `futex` | 跨進程 futex 的 key 是虛擬位址，翻譯後會不一致 |
| `epoll` | 邊緣觸發的時序與客體期待不同 |
| `sendmsg` | `SCM_RIGHTS` 要轉成 `send_handle`；`SCM_CREDENTIALS` 要偽造 |
| `stat` | 時間精度、inode 語意、`st_blocks` 的意義 |

**這些的正確做法是「在契約層表達」，不是在翻譯層打補丁。**

---

## 5. 二進制翻譯（外包）

### 5.1 不自己寫

| 用途 | 採用 |
| --- | --- |
| x86_64 → ARM64（遊戲、桌面應用） | FEX-Emu（含 x87、MMX、部分 SSE 的長期調校） |
| 通用跨 ISA（含系統模式） | QEMU user / TCG |
| AOT + 最佳化（已拆解 IR） | LLVM |

**理由**：翻譯器寫錯會產生只在特定時序出現的錯亂，除錯成本是天文數字。這一格沒有任何自造的理由（I15）。

### 5.2 翻譯快取

- 快取鍵：`(binary_hash, isa, flags, persona)`。
- 存放在 CAS（卷六 1），可重建，可跨機器分享（同簽章）。
- 快取大小上限由 resmgr 管（`DISCARDABLE` 意圖）。
- 首次執行慢是正常的；**不要為了首次啟動速度去做激進的最佳化**（那會犧牲正確性）。

### 5.3 記憶體模型

x86 的 TSO 比 ARM 的弱序嚴格。翻譯器必須插入正確的 barrier——這是外部函式庫的責任，但**我們要驗證**：

- 用 `litmus` 測試集驗證（不是靠「跑起來好像對」）。
- 對 `lock` 前綴、`cmpxchg16b`、`mfence` 特別測試。
- 任何翻譯器升級都要跑這套測試（列入驗收，見卷十四）。

---

## 6. L4 微虛擬機（逃生艙）

### 6.1 什麼進 L4

| 類別 | 例子 | 為什麼使用者態做不到 |
| --- | --- | --- |
| 內核模組／驅動 | 印表機驅動、VPN 的 TAP 驅動、舊版音效驅動 | 需要 ring 0 |
| 反作弊 | 核心層記憶體掃描、hypervisor 偵測 | 需要看到「真實」的機器 |
| DRM | 代碼段完整性、hook 偵測 | 需要不可被觀察 |
| raw 裝置 | IO port、MSR、特定 USB | 需要硬體位址 |

### 6.2 形態

```
KVM
 ├─ VFIO：GPU 直通（必要時；否則用 virtio-gpu + 共享 surface）
 ├─ virtio：net / blk / input / fs（共享目錄）
 ├─ virtio-gpu：視窗以共享 surface 拉進顯示經紀
 └─ 客體 OS：原始映像，零修改
```

### 6.3 整合的三個痛點（誠實列出）

| 痛點 | 做法 | 殘留問題 |
| --- | --- | --- |
| 視窗 | 共享 surface + 顯示經紀合成；支援 resize、DPI | 全螢幕獨佔切換會有短暫黑屏 |
| 剪貼簿／拖放 | virtio-fs 或專用通道，經策略點 | 格式轉換（RTF／HTML）不完整 |
| 音訊 | virtio-snd 或網路音訊 | 延遲比原生高 5–15 ms |

### 6.4 使用規則

- **L4 是最後邊界。** 每次使用都要在 manifest 記「為什麼使用者態做不到」（欄位 `l4_reason`，封閉列舉）。
- 同一支程式若只有一部分需要 L4，**優先混合**（主程式 L1，子程序 L4），而不是整包進 VM。
- L4 的資源（RAM、GPU）是**預留**，不參與超額（VM 不會配合氣球）。

---

## 7. 拆解器（decomposer）

### 7.1 它做三件事，不做翻譯

1. 用成熟反彙編（Capstone 類）做指令辨識與插樁；
2. 把可拆函式交給成熟後端（LLVM / FEX / QEMU TCG）產生代碼；
3. 產出 manifest、殘餘映像、trap slot。

**翻譯錯是上游的事，回導錯是我們的事。** 責任邊界清楚，是這一格能外包的前提。

### 7.2 粒度

**拆解的單位是函式，替換的單位是模組，絕不是指令。**

- 指令級拆解會讓回導頻率爆炸（每個指標運算都可能 miss）。
- 函式級讓「一個函式要嘛全搬、要嘛全留」成為明確決策，行為可預測。
- 模組級替換讓載入期就能決定。

### 7.3 輸入與輸出

```
輸入：PE / ELF / APK / WASM（不做 Mach-O）
  ↓
輸出：
  1. 主空間 IR（函式級，可選是否再編成原生碼）
  2. 殘餘映像（未拆解部分，保留原始佈局與簽章）
  3. manifest（哪些搬了、哪些沒搬、預留了哪些 trap slot、trust_tier）
```

### 7.4 IR 必須保留的資訊

| 保留項 | 原因 |
| --- | --- |
| 呼叫約定 | 跨界呼叫要能正確擺參數 |
| 例外範圍（SEH / EH frame / unwind table） | I8（unwind-safe） |
| TLS 模型 | 執行緒本地儲存的位址計算 |
| 指標語意 | 標記「這是客體位址」而非原生指標 |
| 記憶體可達性 | 哪些位址可能被外部觀察（反竄改判定） |
| 浮點／向量狀態 | 跨 ISA 的行為差異 |

**符號化位址**是關鍵：IR 中的位址是 `SymbolicAddr{base_object, offset, flags}`，不是整數。後端再決定實際數值。這讓同一份 IR 能對應不同佈局。

### 7.5 不可拆判定（封閉清單）

| 特徵 | 判定 |
| --- | --- |
| 自修改代碼 | 不可拆 → L5 或 L4 |
| 代碼段簽章／雜湊檢查 | 不可拆 → L5（保留佈局才有機會通過）或 L4 |
| 控制流混淆（VMProtect／Themida 類） | 不可拆 → L4 |
| 內核模組 | 不可拆 → L4 |
| 大量間接跳轉無靜態目標 | 部分可拆，其餘留殘餘 |
| 反除錯／反虛擬化偵測 | 不可拆 → L4 |

判定結果寫進 manifest，讓使用者知道「這款遊戲為什麼只能跑 VM」。

### 7.6 三段回饋

```
① 安裝期 AOT：靜態分析 + 熱路徑推測 → IR + 殘餘映像 + trap slot
② 首次執行 profile：記錄每次 miss（位置、類別、頻率、參數形狀）→ miss 熱圖
③ 背景 re-decompose：熱 miss 的函式重拆；從不命中的拆解結果降級回殘餘以省空間
```

拆解率**不是設計出來的，是量出來的**。這個循環讓它隨使用上升，而不是被安裝時的靜態分析鎖死。

### 7.7 manifest

```json
{
  "schema": "decompose/1",
  "source": { "path": "game.exe", "hash": "sha256:…", "format": "pe64", "image_base": "0x140000000" },
  "persona": { "family": "win32", "abi_version": 19045 },
  "trust_tier": "restricted",
  "l4_reason": null,
  "modules": [
    { "name": "game.exe", "decision": "partial", "functions_moved": 8421,
      "functions_residual": 1733, "trap_slots": 512,
      "reason": "obfuscated control flow in .text2" },
    { "name": "kernel32.dll", "decision": "replace",
      "replacement": "runtime.win32.kernel32", "version": "1.4" }
  ],
  "residual_image": "game.residual.bin",
  "signature": "ed25519:…",
  "decomposer": "0.3.1",
  "decompose_policy": "PERSONA_DECOMPOSE=off 可完全回退"
}
```

---

## 8. 成本模型（誠實版）

| 路徑 | 成本 | 適用 |
| --- | --- | --- |
| 原生（L0） | 0（同一 ABI） | 主力應用 |
| sticky 跳板（L1，in-process 服務） | 10–30 cycles | 高頻、純量參數、策略快取命中 |
| gate 呼叫（L1，帶 buffer） | 0.5–3 µs | 一般跨界 |
| syscall 轉譯（L2/L3） | 1–5 µs | 客體 syscall |
| seccomp unotify（L5） | 3–10 µs | 殘餘映像的需語意 syscall |
| 二進制翻譯（命中快取） | 0–20% 原生 | 跨 ISA |
| 二進制翻譯（未命中） | 10–100× 原生（一次性） | 首次執行 |
| L4 | 接近原生 + 虛擬化開銷 | 必要時 |

**這張表是全文件唯一該被引用的效能承諾。** 任何「幾乎免費」的說法，都必須指出是哪一列。

---

## 9. 明確不做

| 不做 | 理由 |
| --- | --- |
| 自寫二進制翻譯器 | I15；除錯成本天文數字 |
| 拆解內核驅動 | 不存在通用解 |
| 在適配層「特殊處理」個別應用 | 第二個 Wine 的起點 |
| 用 stub 假裝成功 | 錯誤延後到無法除錯之處 |
| 支援 Mach-O | 收益低、格式與執行模型差異大 |
| 執行期切換人格 | I3 |

## 10. 轉譯與硬體 Bring-up 的工程路線

本卷描述適配技術的架構選型；完整依賴、成熟度與安全閘門以 [轉譯與硬體 Bring-up 計畫](../plans/MAINSPACE_TRANSLATION_AND_HARDWARE_BRINGUP_PLAN.md) 為準。

必須區分 API/ABI HLE、syscall 轉譯、跨 ISA 二進位翻譯、裝置 API/命令流適配、Device Backend 與實體硬體 Bring-up。前四者不應因此取得任意硬體權限；Translator 只負責表示與控制流轉換，主空間服務定義語意，Device Broker/Backend 在明確 capability 與資源政策下執行裝置操作。

目前此卷是架構設計，不代表上述引擎或後端已實作。日用主機維持 A 級硬體保護；任何 VM 或實體硬體驗證均須通過獨立安全閘門。
