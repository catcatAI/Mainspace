# 卷十九：AI 的硬體使用：能力、選擇、對帳

| 項目 | 內容 |
| --- | --- |
| 本卷職責 | 把「AI 以為自己在用什麼硬體」與「機器實際量到什麼」對上帳 |
| 上游 | 卷一總綱、卷十契約、卷十八 AI 工作界面 |
| 下游 | 卷五資源、卷六儲存、卷七記憶體、卷十六風險 |
| 前提 | 本卷所有數字都是本專案的實測，不是規格推測；沒有數字的句子標明「未實測」 |

---

## 0. 這一卷在回答什麼

不是「AI 不懂硬體」。這台機器上真正的問題是更難察覺的一種：

> **AI 對硬體的模型，可以跟機器完全脫鉤，而兩邊都不報錯。**

`apps/backend/src/core/system/config/compute_device.py` 的模組說明把這件事寫成一句
可引用的話：

> ``TensorSNNCore`` stored that string without ever moving a tensor —
> 「GPU configured, CPU executed」，沒有任何錯誤可以讓人注意到。

這不是筆誤，是結構性的：裝置是一個**字串**，字串可以被寫進物件、寫進日誌、
寫進 manifest，而張量仍然在 CPU 上。直到某個操作真的要求裝置（例如在
加速器張量上呼叫 `np.argpartition`）才會爆，而那時堆疊已經離原因很遠。

所以本卷的立場與卷十八一致：**「用錯對應件」在硬體上不是效能問題，是真相問題。**
它有三個層次，而本卷只處理前兩個：

1. **宣告錯**——宣告了不存在或不可用的能力（可在編譯期或啟動期擋）。
2. **量錯**——量到的數字不是那個物理量（只能在量測設計上擋）。
3. **選錯**——同一個功能在不同硬體上成本差一個數量級（只能靠每功能實測決定）。

---

## 1. 這台機器的實測事實

這一節是後面所有論證的基礎。沒有這些數字，本卷的其他句子都只是意見。

| 事實 | 數字 | 出處 |
| --- | --- | --- |
| 機器 | Intel Arc B570（Xe），`torch 2.14.1+xpu` | `docs/user_guide/hardware.md`（2026-11-05 實測） |
| `torch.cuda.is_available()` | **False**，而 `torch.xpu.is_available()` 為 **True** | `compute_device.py` 模組說明 |
| CLIP 文字編碼（64 條） | XPU **0.013 s**，CPU **0.125 s**；輸出 cosine **1.000000** | `docs/user_guide/hardware.md` |
| CLIP 影像編碼 | XPU **0.028 s**，CPU **0.165 s** | 同上 |
| GARDEN 稀疏 Hebbian 更新 | XPU 比 CPU **慢約 7 倍**，因此預設仍為 CPU | 同上 |
| VRAM | **9.9 GiB**，但**與使用者正在跑的東西共用**（遊戲佔大部分） | `scripts/probe_scale_envelope.py` |
| Host RAM | **7 GB 總量**，其中只剩約 2 GB 可用 | 同上 |
| GPU 使用率 | 沒有 per-process 上限可設；只有 `drm-cycles-ccs / drm-total-cycles-ccs` 的比值 | `docs/06-project-management/GPU_LIMIT.md` |
| VRAM 的 per-client 讀數 | fdinfo **沒有** `drm-resident-vram`，`peak_resident_vram_mib` 是 **0**（不是量到 0 MiB） | 同上 |

這張表有兩個重點，後面會反覆用到：

- **「有沒有加速器」是一個錯的問題。** 同一台機器上，CLIP 快 10 倍，GARDEN 慢 7 倍。
  加速器不是一個開關，是一個**每功能成本向量**。
- **VRAM 不是預算，host RAM 才是。** 9.9 GiB 的 VRAM 與使用者共用，7 GB 的 host RAM
  卻要在第一次 forward 之前就裝下 pair 清單、vocab 與一批 token id。這是
  `probe_scale_envelope.py` 的原話：**「這是綁定約束，而且對 device-memory 思考是隱形的」**。

---

## 2. 五種硬體對應件失效

與卷十八第 10 節同一個形狀：**同一個錯誤，換一個位置發生。** 每一種都附上本專案的證據。

### 2.1 宣告了不存在的能力

- `dictionary.py` 曾把 `self.device` 改寫成字面 `"cuda"`，條件只是
  `compute_bool("garden_snn")` 為真——那是 SNN 從來沒碰過的裝置，而且在
  XPU-only 的機器上根本不存在。
- `TensorSNNCore(device="cuda")` 存了字串，卻在 CPU 上配置每一個張量。
- `scripts/probe_core_lm_ab.py` 的裝置選擇只認 `xpu`／`cuda`，預設在找不到時
  直接回 `torch.device("cuda")`。

代價不是變慢，是**錯誤沒有發生**：程式跑得完、日誌看起來正常、數字也對，
只是全部在 CPU 上。這一類錯誤只有一個可靠的擋法：**在建立物件時解析，而不是在
使用時相信字串**（見第 4 節）。

### 2.2 量錯了東西

三個實例，形狀完全一樣——**儀器給的數字不是那個物理量**：

1. **幻影 GPU cycle。** 一個被 `SIGSTOP` 的 client，`drm-cycles-ccs` 仍以約
   **0.92** 的速率前進；但同時跑一個 burner，100 次同步 matmul 花 **0.034 s**，
   與沒有暫停時的 **0.035 s** 幾乎相同——GPU 其實是閒的。也就是說，暫停後的
   counter 記的是幻影 cycle，等它「掉下來」的控制器會永遠等下去。
2. **2 TB 的 RSS。** `probe_scale_envelope.py` 的第一版把多個 config 跑在同一個
   行程裡，host high-water mark 是單調的，於是第一個 config 的峰值被印給所有
   後面的 config，報告變成 **2 TB**。修法不是換公式，是**每個 config 一個行程**。
3. **0 不代表 0 MiB。** fdinfo 沒有 `drm-resident-vram`，所以
   `peak_resident_vram_mib` 是 0；這是「沒有這個欄位」，不是「用了 0 MiB」。
   兩者在報表上長得一樣，處理方式卻相反。

這三件事的共通點：**量測設計錯了，數字仍然很好看。** 所以量測本身要有測試，
而且要用「物理上做了多少事」去對帳（`GPU_LIMIT.md` 用 matmul 次數對帳 duty）。

### 2.3 選錯了裝置

- CLIP 在 XPU 上快約 10 倍；GARDEN 的稀疏 Hebbian 更新在 XPU 上慢約 7 倍。
- 兩者都在同一台機器、同一個 torch、同一個 `xpu` 後端上。

所以「把東西搬到 GPU」不是一個可套用的規則，而是**每個功能各自的一次量測**。
`docs/user_guide/hardware.md` 的結論因此是「預設仍為 CPU」，而不是「預設用 XPU」；
`compute.<feature>.mode` 的 `off`／`on`／`auto` 三態就是為此存在。

### 2.4 把預算放在看不見的地方

`probe_scale_envelope.py` 量的是**兩個峰值**：device bytes 與 host RSS，兩者都必須
在預算內，config 才算放得下。而這台機器的綁定約束是**host RAM 7 GB**，不是
VRAM 9.9 GiB。

這一種失效最隱蔽：AI 的「裝置記憶體」思考模型完全正確地運作，卻在錯的資源上
規劃。它會把 batch 開到 VRAM 裝得下，然後在第一次 forward 之前被 host RAM 殺掉；
或者反過來，為了省 VRAM 把 batch 壓得太小，而 VRAM 根本不是瓶頸。

### 2.5 精度放錯

`scripts/chat_qwen.py` 與 `scripts/finetune_qwen.py` 都寫了
`torch_dtype=torch.float16`，前者還加了 `device_map="auto"`。

- 在 XPU 上，fp16 是有硬體支援的精度。
- 在 CPU 上，fp16 的 matmul 是模擬，通常**不比 fp32 快**，而且部分算子會退回
  較慢的路徑。

本專案沒有在 CPU 上實測這兩個腳本的 fp16 對 fp32 的差異，所以本卷只記一件事：
**「這個 dtype 在這個硬體上有多快」不是可推論的，是要量的。** 未量之前，不得寫進
能力宣告。

### 2.6 上游原因：沒有介面，於是每次自己寫

上面五種失效不是五個獨立錯誤，是**同一個原因的五個投影**：專案沒有「裝置決策」的
工作介面，於是每個入口各自長出一份。

實測（2026-12-02，`grep` 於 `scripts/`）：

| 量 | 數字 |
| --- | --- |
| 自帶 `--device` 旗標的腳本 | **78** |
| 預設 `cpu` | **54** |
| 預設 `xpu` | **11** |
| 預設 `auto` | **11** |
| 自帶裝置函式的腳本 | **4**：`probe_core_lm_ab.py` 是**分歧的副本**（自己的 `xpu > cuda > cpu`，不記錄降級理由）；其餘三個是薄包裝（轉呼叫 `resolve_torch_device`，但 `wanted` 的預設不同） |
| 共用 `resolve_torch_device` 的非測試模組 | **7** |
| 接上 `compute.<feature>.mode = off` 的呼叫點 | **0** |

同一台機器、同一份資料，`train_core_model.py` 預設 `xpu`、`probe_*` 預設 `cpu`、
`train_token_snn.py` 預設 `auto`——三個預設都不是錯的，但**兩次執行之間沒有人能
說出上一次跑在哪**。這就是「硬體使用不穩定」的實際形狀：不是機器不穩，是
**決策沒有單一來源，所以不可重現**。

「寫得不一樣」的部分也可數：分歧的那一份不記錄降級原因、不拒絕未知名字；薄的
包裝把 `wanted` 原樣傳入而沒有預設；`off` 開關只到 `compute_device.py`，**沒有任何
腳本用它**——所以設定檔寫 `off`，腳本仍會使用加速器。

「不夠細緻」是同一件事的另一面：每份私有實作都只處理「哪個裝置」，沒有處理 dtype、
batch 上限、host RSS 預算、降級理由。細緻不是靠每個作者更用心，是靠**一份實作被
所有入口共用**（I21）。

因果鏈因此是：

```
沒有介面 → 78 份私有決策、3 種預設 → 同一模型在不同入口跑不同裝置
        → 結果不可比、成本不可比、錯誤不可重現 → 看起來像「硬體不穩定」
```

這條鏈的修法不是「叫 AI 寫得更小心」，是**先把介面做出來**：一個解析器、一份目錄，
每個入口只傳需求。介面存在之後，「寫得不一樣」才有地方被擋住（I22 的斷言）與被量
（I23 的基準）；在那之前，要求「寫細緻」只是把同一份猜測分散到更多地方。

---

## 3. 為什麼「有沒有加速器」是錯的問題

把上面五種失效收斂成一句：

> **能力不是布林值，是「功能 × 硬體 → 成本」的函數。**

這個函數有三個性質，決定了它不能被宣告，只能被量：

1. **非單調。** 同一台機器上，有功能快 10 倍，有功能慢 7 倍。
2. **非可轉移。** CLIP 的結果不能拿來推 GARDEN；不同機器之間也不能推。
3. **非穩定。** VRAM 與使用者共用，今天的預算不是明天的預算；`drm-total-cycles`
   以 19.2 MHz crystal 持續前進，client 閒著也在走。

所以本設計的立場是：**AI 宣告需求，主空間決定放置，運行庫執行，量測對帳。**
這與卷二的 I20（AI 不在確定性路徑上）、卷五的 I9（容量面守恆）是同一條線，
只是換到硬體這一格。

---

## 4. 三個決策權，不能混用

| 角色 | 可以做 | 不可以做 |
| --- | --- | --- |
| **AI／應用** | 宣告需求：`device`、`dtype`、batch 上限、是否可降級 | 決定自己實際跑在哪個裝置；不得以「有加速器」為由跳過量測 |
| **主空間（resmgr）** | 依宣告與實測決定放置；拒絕不可用的宣告；留決策記錄 | 不得替應用猜一個「更好的」裝置；不得靜默降級而不記錄 |
| **運行庫** | 執行被指定的裝置；回報 `device_available` 與實測成本 | 不得自行切換裝置；不得把不可用當可用 |

**I22 — 裝置字串必須等於張量所在裝置。**
任何對外宣稱 `device` 的物件，其張量的實際 placement 必須與該字串一致；不一致視為
設計缺陷，由啟動時的斷言或契約測試阻擋，而不是等到第一次 tensor op。

> 執行方式：解析只在建立物件時做一次（`resolve_torch_device`），之後 `self.device`
> 是**結果**，不是**輸入**。`TensorSNNCore` 的測試把這件事釘成三條：`self.device`
> 是權重實際所在的裝置；有加速器時前向與 Hebbian 更新逐位等於 CPU；不可用的裝置
> 降級為 CPU 而不是拋錯。

**I23 — 加速器的啟用必須有同功能實測勝過 CPU。**
任何標記為使用加速器的功能，必須有同一功能在 CPU 上的實測基準；若實測顯示慢於
CPU（本專案 GARDEN 約 7 倍），該功能在該硬體上不得預設啟用，或必須標記
`stability = experimental` 並附數字。

> 這一條是「成熟件優先」與「沒有量測不得寫進文件」的交集：**沒量過就說「加速」，
> 等於把使用者的時間當成猜測的抵押品。**

---

## 5. 能力三態與 `ms.catalog` 的第三軸

卷十八把目錄的成熟度分成 `declared / implemented / wired / verified / production`。
硬體能力需要同樣的分級，但語意不同——它不是「實作了沒有」，而是「**量了沒有**」。

| 狀態 | 意思 | 必要附件 |
| --- | --- | --- |
| `declared` | 應用宣告了需求，例如 `device = "xpu"`、`dtype = "float16"` | 宣告文字與理由 |
| `measured` | 在本機上量過同功能的成本，例如 CLIP 0.013 s 對 0.125 s | 數字、日期、腳本名、預算 |
| `verified` | `declared` 與 `measured` 一致，且 CI 的 sandbox 試跑過 | 驗證時間戳、CI 工作名 |

`ms.catalog` 的每個條目增加一軸：

```json
"requires": {
  "hardware": {
    "device": "xpu",
    "dtype": "float16",
    "max_batch": 32,
    "max_vram_mib": 9900,
    "max_host_rss_mib": 7000,
    "measured_at": "2026-11-05",
    "measured_by": "probe_scale_envelope.py",
    "state": "measured"
  }
}
```

- `max_host_rss_mib` 是**必須**的，不是選配：這台機器的綁定約束在 host，不在 device。
- 缺 `measured_at` 與 `measured_by` 的條目，`state` 只能是 `declared`，且 CI 不得把它
  當成可用能力對外承諾。
- 這一軸與卷十的「契約只加不改」相容：新增欄位帶預設值，既有欄位語意不變。

---

## 6. 量測紀律（五條，每一條都對應一個已發生的錯）

1. **同一功能、同一硬體、兩個裝置，才叫對照。** CLIP 有對照（0.013 對 0.125），
   GARDEN 有對照（慢 7 倍），所以兩者都能下結論；沒有對照的「這裡應該更快」是意見。
2. **每次量測在自己的行程。** host high-water 是單調的，跨 config 累積會印出 2 TB；
   這不是統計問題，是量測單位錯了。
3. **不要量代理指標。** `drm-cycles-ccs` 不是「用了多少 GPU 時間」，在暫停時它是幻影；
   要對帳就用物理上做了多少事（matmul 次數）。
4. **上限用算的，不用等它掉下來。** `pause_until_total = window_start_total +
   ceil(busy_cycles / target)`，暫停長度在暫停前算定；恢復時 rebase 視窗，幻影 cycle
   就不會污染下一個視窗。
5. **「沒有欄位」與「量到零」要分開記。** `peak_resident_vram_mib = 0` 必須附註
   「fdinfo 無此欄位」，否則報表會把未知當成零。

---

## 7. 成本承諾

| 項目 | 承諾 | 依據 |
| --- | --- | --- |
| 預設裝置 | `auto`，順序 `xpu > cuda > cpu`；明確不可用 → CPU 並記錄原因 | `resolve_torch_device` |
| 預設精度 | 不因「有加速器」而自動改 dtype；`float16` 必須是顯式選擇或量測後選擇 | §2.5 |
| 每功能開關 | `compute.<feature>.mode = off` 必須真的回 CPU，不得因偵測到加速器而擅自使用 | `hardware.md` |
| 不可用時的回饋 | 請求不可用裝置時必須回 `status=rejected` + `available_devices` + `suggestion`；不得靜默降級或只回「不可用」 | §11.6 |
| GPU 使用率上限 | 只有「算出來的上限」，沒有 per-process 硬上限；目標 0.6 是硬規則上限，實測會低約 2 個百分點（保守側） | `GPU_LIMIT.md` |
| 已送出的工作 | 限速器不能收回它；`--run` 從頭帶，`--pid` 接上的前半段收不回 | `GPU_LIMIT.md` |
| 本地 LLM 的 GPU offload | 由 Ollama／llama.cpp 自行管理，本專案只做 HTTP 呼叫，**不對它做能力宣告** | `hardware.md` |
| RAM 保護 | 訓練類腳本有 85% RAM 門檻保護，避免 OOM；低規格機器自動降載 | `hardware.md` |

---

## 8. 反面清單

| 反模式 | 為什麼錯 | 正解 |
| --- | --- | --- |
| 寫死 `"cuda"` 或 `torch.device("cuda")` | 在 XPU-only 機器上宣告一個不存在的能力；錯誤延後到第一次 tensor op | `resolve_torch_device("auto")`，或明確寫 `"xpu"` |
| 用 `torch.cuda.is_available()` 回答「有沒有加速器」 | 這台機器會回 False，而它有 Arc；問題問錯了 | 問「這個功能在這個裝置上量到多少」 |
| 用 VRAM 大小挑 batch | VRAM 與使用者共用，真正約束是 host RAM | 用 `probe_scale_envelope.py` 同時量 device 與 host 峰值 |
| 把 `device` 字串當成事實往下傳 | 「GPU configured, CPU executed」就是這樣發生的 | 解析一次、存結果、斷言一致（I22） |
| 用「暫停後看它掉下來」控制使用率 | 暫停後的 counter 是幻影 cycle，控制器會永遠等 | 暫停長度在暫停前用已量到的 busy 算定 |
| 跨 config 共用一個行程量峰值 | host high-water 單調，會得到 2 TB 這種數字 | 每個 config 一個行程 |
| 用 0 表示「沒量到」 | 0 MiB 與「沒有這個欄位」在報表上同一格 | 分開欄位或附註 |
| 用一個功能的加速比推另一個功能 | CLIP 快 10 倍，GARDEN 慢 7 倍，同一台機器 | 每功能各自量測（I23） |
| 把「支援 XPU」寫成產品承諾 | 它是實驗性路徑，實測可用但不在支援範圍 | 標記 `experimental`，附日期與腳本 |
| 請求不可用裝置時靜默降級或只回「不可用」 | AI 以為在用 xpu 實際跑 cpu；所有後續 batch／精度／預算決策都基於錯誤前提；AI 看不到替代就繞行 | 拒絕回應必須附 `status=rejected`、`available_devices`（含狀態）、可執行 `suggestion`、`policy_id` |

---

## 9. 驗收門檻

| 編號 | 門檻 | 驗法 |
| --- | --- | --- |
| **H1** | 每個宣稱 `device` 的物件，`self.device` 等於權重實際 placement | 啟動斷言 + 契約測試（已有：`tests/ai/garden/test_snn_device.py`） |
| **H2** | 每個 `compute.<feature>.mode = off` 的功能，在 accelerator 存在的機器上仍跑 CPU | 以 `off` 設定跑一次，斷言張量在 CPU |
| **H2a** | 請求不可用裝置時，回應帶 `status=rejected`、`available_devices`、`suggestion`、`policy_id`；不得靜默降級 | 以不存在的 device 請求租約，斷言回應含五欄且不含默默換成 cpu 的租約 |
| **H3** | 每個 `ms.catalog` 條目有 `requires.hardware`，且 `state = measured` 者附日期與腳本 | CI 檢查欄位；缺 `measured_by` 即降回 `declared` |
| **H4** | 每個「加速」宣稱有同功能的 CPU 對照，且差距不是負的（或已標 `experimental`） | `ms-trial` sandbox 重跑該腳本，比對報告 |
| **H5** | 量測報告能分辨「沒有欄位」與「量到零」 | 對 `peak_resident_vram_mib = 0` 的報告做注入檢查：拿掉 fdinfo 欄位仍應輸出「未知」，不是 0 |
| **H6** | 上限器的暫停長度是算出來的，不是等出來的 | `GPU_LIMIT.md` 的短跑對帳：duty 與 matmul 次數落在預測的 1 個百分點內（已量：0.4773 對 0.5356、0.2428 對 0.2777） |
| **H7** | 受管 job 直接碰裝置節點／驅動探測會被拒絕並留痕 | 在 S1/S2 sandbox 內嘗試開啟 `/dev/dri` 或直接 `torch.cuda.is_available()` 式探測，應得到 `MS_E_POLICY` 且 decision record 有 policy_id；S0 開發腳本則至少由 CI/lint 命中 |

H5 與 H6 都是**負向測試**：不是「跑起來是對的」，是「拿掉某個東西之後它會紅」。
這是卷十五 R17（驗證器空轉）在硬體上的版本。H7 是邊界測試：同一個動作在 S0 與 S2
的結果不同，但兩者都必須可見。

---

## 10. 與其他卷的關係

| 卷 | 關係 |
| --- | --- |
| 一（原則） | 1.13（能力要量，不要宣告）與 I22、I23、I24；1.12 的「介面要能給機器驗」在硬體上就是「能力要能被儀器量」 |
| 五（資源） | I9 容量面、I10 不可再生、I12 決策留痕、I19 只露兩數字；本卷的「預算」是這四條在硬體上的投影 |
| 七（記憶體） | host RAM 7 GB 與 85% 門檻是同一條線的兩個終點：一個是規劃，一個是保護 |
| 十（契約） | `ms.catalog` 的 `requires.hardware` 是契約的第三軸；生成方向不可反轉，IDL 不得定義能力 |
| 十五（診斷） | 決策記錄要能回答「為什麼這個功能跑在 CPU」；`resmgr.why` 對應硬體版的同一個問題 |
| 十六（風險） | R18（能力宣告漂移）、R19（幻影讀數被當成事實）由本卷背書 |
| 十八（AI 工作界面） | I21 是本卷 I22、I23、I24 的上游；計算租約是 vol 18 目錄/綁定在硬體能力上的具體化；vol 18 §10 的九種失敗中硬體類診斷在此展開 |

---

## 11. 穩定暴露介面與防繞行

卷十八回答「AI 的介面該怎麼設計」，本卷回答「硬體能力該怎麼量」。這一節回答兩者交界的問題：
**怎麼穩定地把硬體能力暴露給 AI，而又不讓 AI 繞過介面直接碰硬體。**

### 11.1 問題的形狀

AI 繞行硬體存取通常不是惡意，是介面缺席的結果。78 個腳本各帶一份 `--device`，
就是介面不存在的證據（§2.6）。介面好用、繞行沒能力、繞行被看見——三層缺一不可。

### 11.2 穩定暴露介面的四個性質

給 AI 的介面不應該是 `device="xpu"`、`torch.cuda.is_available()`、`/proc/.../fdinfo` 這種
原始面。它應該是**計算租約（Compute Lease）**：AI 宣告需求，主空間回一個 handle。
介面要穩定，至少要有四個性質：

1. **單一。** 同一語意只有一個入口。`resolve_torch_device` 這種解析器只能有一份權威
   實作，其餘是生成綁定；私有副本視為漂移（對應 R20）。
2. **窄。** 不提供「猜你要什麼」的寬鬆 API。要裝置就拿租約，要能力就查目錄，
   不給「隨便傳個字串也行」的入口。
3. **有回饋。** 租約回傳 resolved device、降級原因、預算、量測日期。AI 透過介面得到的
   資訊，要比繞行自己探測更有用。
4. **可試跑。** `ms-trial` 在 sandbox 裡跑同一段程式，回傳「用了哪個租約、命中哪條策略、
   哪裡試圖直接存取裝置」。錯誤在試跑期暴露，比在生產機上暴露便宜。

沒有這四個性質，任何封鎖都會被視為阻礙，AI 會繼續繞。

### 11.3 讓繞行沒有能力

介面只能減少繞行；**能力邊界才能阻止繞行**。但本系統是掛載在現有 OS 上的執行時
（卷一第七句話），所以不能假裝能完美阻止一個拿到普通使用者權限的 Python 行程
匯入 torch。要誠實分級：

| 隔離級 | AI job 能碰到什麼 | 硬體怎麼給 | 擋住什麼 | 代價 |
| --- | --- | --- | --- | --- |
| **S0/S1 開發腳本** | 一般使用者態環境 | 租約 API + lint/CI + 決策記錄 | 無意誤用、舊語料幻覺、私有解析器 | 低；擋不住有意繞行 |
| **S1/S2 受管 job** | 無直接 `/dev/dri`、無敏感 `/proc`、受限 syscall | 只有持有 Compute Lease handle 才能取得 brokered device/context | 直接裝置節點存取、fdinfo 探測、未授權驅動呼叫 | 中；需要 broker 或受管 runtime |
| **S3 高隔離／多租戶** | VM 邊界 | VFIO pass-through 或獨立 compute 服務 | 幾乎所有直接硬體碰觸 | 高；延遲／頻寬成本大，不適合熱路徑 ML |

預設不是 brokered-everything：把每個 tensor op 都經過 broker，會把本地 ML 工作變慢到
不可用。熱路徑用「介面＋量測＋斷言」，高風險用「介面＋能力邊界」。

### 11.4 硬體存取作為策略點

對應卷四的 policy point 模型，可以把硬體能力收斂成少數可稽核的點：

- `PO_COMPUTE_ACQUIRE`：請求租約。輸入是意圖與約束，輸出是 handle 或 `MS_E_POLICY`／`MS_E_NOTSUP`。
- `PO_DEVICE_OPEN`（或受管等價物）：真正開啟裝置上下文。只有租約持有者可觸發。
- `PO_MEASURE`：讀取 cycle／RSS／peak memory。量測權限與計算權限分開，避免「為了量測就拿到完整裝置」。
- `PO_OVERRIDE`：進階使用者強制指定裝置。必須顯式、留痕、標記為 taint/experimental，不得成為 AI 預設路徑。

這樣繞行就有了明確形狀：**沒有走策略點的硬體存取，就是越權**，而不是「另一種寫法」。

> **防呆規則**：當請求的裝置不可用時，拒絕回應必須附 `available_devices`（含狀態）與
> 可執行的 `suggestion`。靜默降級或只回「不可用」而不給替代，是把 AI 推向繞行的設計
> 缺陷。詳見 §11.6。

### 11.5 偵測與收斂

即使在 S0/S1，仍然可以讓繞行變貴：

- **生成物掃描**：CI 掃描 `torch.cuda.is_available()`、硬編 `torch.device("cuda")`、直接讀
  `/proc/*fdinfo*`、`nvidia-smi`、`ctypes` 載入驅動。這是衛生規則，不是安全邊界；命中就要求
  改用租約或宣告顯式例外。
- **目錄墓碑**：被替換的舊寫法保留 tombstone（卷十八 10.2），錯誤訊息直接給
  「已移除，改用 `compute.lease(...)`」。
- **決策記錄**：每次租約解析記錄 requested／actual／fallback／reason／policy_id。沒有記錄的
  裝置選擇，在受管模式下視為缺陷（I12）。
- **執行期稽核**：受管 job 若嘗試開啟未授權裝置節點或敏感 proc 條目，產生可歸因拒絕，
  不靜默放行（I6）。
- **漂移檢查**：catalog 的 `requires.hardware` 與實測報告比對；宣告 `xpu` 但 measured 顯示
  CPU 更快或不可用，就降回 `declared`／`experimental`（I23）。

### 11.6 不可用時的回饋：防呆的核心

當 AI 請求的硬體不可用時，系統**不得靜默降級或吞錯**。這是防繞行的第一道線：
如果 AI 看不到「請求了什麼、實際有什麼、為什麼不可用、可以改用什麼」，
它就會自己寫 `torch.cuda.is_available()`、硬編 `torch.device("cuda")`、
或用 `except` 吞錯回預設值——卷十八第 10 節的前三條失敗就是這樣發生的。

**回饋必須包含五個欄位：**

| 欄位 | 內容 | 對應 |
| --- | --- | --- |
| `status` | `rejected`（不是 `ok` 偷偷換成 cpu） | I6（可歸因拒絕） |
| `error` | 封閉錯誤碼，例如 `MS_E_DEVICE_UNAVAILABLE` | I6 |
| `available_devices` | 可用裝置清單：device、dtype 支援、記憶體、狀態（measured/declared） | I21（目錄） |
| `suggestion` | 「改用 device=cpu」或「設 allow_fallback=true 接受 auto」 | I12（決策留痕） |
| `policy_id` + `decision_record_id` | 策略點與決策記錄 ID | I6、I12 |

**Compute Lease 拒絕回應範例：**

```json
{
  "lease_id": null,
  "status": "rejected",
  "error": "MS_E_DEVICE_UNAVAILABLE",
  "policy_id": "PO_COMPUTE_ACQUIRE",
  "requested": { "device": "xpu", "dtype": "float16" },
  "available_devices": [
    { "device": "cpu", "dtype_support": ["float32", "float64"],
      "max_host_rss_mib": 7000, "state": "measured" }
  ],
  "suggestion": "re-request with device=cpu, or set allow_fallback=true to accept auto",
  "decision_record_id": "dr_..."
}
```

**三條規則：**

1. **不可用 ≠ 靜默降級。** 請求 xpu 卻回 cpu 租約，AI 會以為自己在用 xpu，
   後續所有 batch／精度／預算決策都基於錯誤前提。降級必須是**顯式選擇**
   （`allow_fallback=true`），不是預設行為。
2. **可用硬體清單必須附狀態。** 只列 device 名稱不夠——AI 需要知道「這個裝置量過沒有」
   （measured/declared），才能決定是否信任它。沒有量測的裝置，AI 不得當成可用能力。
3. **建議必須可執行。** `suggestion` 不是自然語言描述，是可直接套用的參數變更。
   這與卷十八第 5 節「一個好的拒絕，要能直接指出該用哪一條 catalog 條目」是同一條線。

**這不是禮貌，是結構。** AI 看到 `available_devices` 與 `suggestion`，就有足夠資訊
重新請求或接受降級；看不到，它就繞。防呆的核心不是「擋住繞行」，是「讓正確路徑
比繞行更容易」——而「更容易」的第一條件是「資訊足夠」。

### 11.7 I24：存取路徑的邊界

目前 I22 管「宣告與 placement 一致」，I23 管「加速要有實測」。還缺一條把**存取路徑**釘死：

> **I24 — 硬體能力只能經由計算租約取得。** 受管 job 不得直接取得裝置節點、驅動探測或
> 硬體計數器的 ambient authority；直接路徑預設無能力，例外必須顯式宣告、受策略點管制、
> 並留決策記錄。

這一條不能替代 I22／I23：I24 管「能不能碰」，I22 管「碰到的是不是宣告的那個」，
I23 管「碰了值不值得」。三條合起來才是硬體邊界；缺任何一條，AI 就能繞過去。
例外（L5 殘餘映像、除錯工具、量測代理）都是顯式例外，不是後門。

目前 I22 管「宣告與 placement 一致」，I23 管「加速要有實測」。還缺一條把**存取路徑**釘死：

> **I24 — 硬體能力只能經由計算租約取得。** 受管 job 不得直接取得裝置節點、驅動探測或
> 硬體計數器的 ambient authority；直接路徑預設無能力，例外必須顯式宣告、受策略點管制、
> 並留決策記錄。

這一條不能替代 I22／I23：I24 管「能不能碰」，I22 管「碰到的是不是宣告的那個」，
I23 管「碰了值不值得」。三條合起來才是硬體邊界；缺任何一條，AI 就能繞過去。
例外（L5 殘餘映像、除錯工具、量測代理）都是顯式例外，不是後門。

---

## 12. 這卷沒解決的

寫下來，避免被當成已解決：

1. **多 GPU 的 context 歸屬**（卷十六 Q4）。一張卡被多個 job 共享時的隔離與配額，
   本卷沒有答案，只有單一 job 的 cycle 比值。
2. **VRAM 的 per-client 讀數**。這台機器的 fdinfo 沒有 `drm-resident-vram`；換一台
   有這個欄位的機器之前，「這個 client 佔多少 VRAM」只能用
   `torch.xpu.max_memory_allocated` 近似，而那是 allocation，不是 resident。
3. **跨 ISA 的成本模型**。本卷所有數字都來自 x86 + Xe；ARM、Apple MPS、CUDA 的
   對照需要各自重測，不能推。
4. **「快」的可轉移性**。CLIP 的 10 倍不能推給任何其他模型；本卷刻意不給通用倍率，
   只給「這個功能、這台機器、這個版本」的數字。
5. **fp16 在 CPU 的實測**。`chat_qwen.py` 與 `finetune_qwen.py` 的 dtype 選擇尚未
   在 CPU 上量過，因此本卷只記「未實測」，不記「慢」。
