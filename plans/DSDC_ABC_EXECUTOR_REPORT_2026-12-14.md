<!--
  FILE_PATH: plans/DSDC_ABC_EXECUTOR_REPORT_2026-12-14.md
  FILE_TYPE: engineering/research report
  PURPOSE: A/B/C executor implementation, encountered problems and fixes, and the first model ladder pilot
  STATUS: complete for the 3-model pilot; not a capability conclusion
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC A/B/C 執行器報告（2026-12-14）

> 上位規格：`plans/AI_COMPLETION_CHAIN_LITERATURE_REFERENCE.md` §7–§9。
> 協定：`plans/DSDC_ABC_EXECUTOR_PROTOCOL.md`。
> Pilot 結果：`plans/DSDC_ABC_PILOT_RESULTS_2026-12-14.md`（0.6B 部分）＋本文件。

## 1. 範圍與界線

本階段只做 A/B/C 端到端執行器與第一個 dated-log 題型 pilot：

- 建置可重現的 A/B/C 執行器、沙箱工具、executor 專屬軌跡，以及不依賴模型
  自述的五級要求檢查器。
- 在 Qwen3-0.6B、Qwen3-4B、Gemma 3 1B 上跑同一組 3 題固定題庫。
- 這是 pilot，不是能力結論；不得宣稱任何模型具備或不具備長期任務能力。

## 2. 交付架構

| 元件 | 檔案 |
|---|---|
| 核心執行器 | `applications/unified_ai/dsdc_abc_executor.py` |
| CLI runner | `scripts/dsdc/run_abc.py` |
| 測試 | `tests/test_dsdc_abc_executor.py` |
| 實作協定 | `plans/DSDC_ABC_EXECUTOR_PROTOCOL.md` |
| 0.6B pilot 結果 | `plans/DSDC_ABC_PILOT_RESULTS_2026-12-14.md` |

核心設計：

- **沙箱**：每次 run 一個 `workspace/`；只接受相對路徑；拒絕 `..`、絕對路徑、
  指向沙箱外的符號連結，以及保留檔名 `execution-trace.jsonl`。
- **軌跡**：`execution-trace.jsonl` 由執行器即時寫入並 flush，位於沙箱外；
  模型只能透過工具結果看到自己的操作，不能編寫軌跡。
- **臂**：A 無工具；B 有日期工具與文字編輯器；C 與 B 的模型可見訊息完全相同，
  只多記錄模型訊息、文件 sha256/bytes 與驗證讀取。
- **五級檢查**：要求辨識、操作提出、真正執行、結果符合預期、子任務全部完成；
  每級記錄證據事件序號與理由，另記 `overclaim` 與 `capability_compensation`。

## 3. 遇到的問題與解決手段

### P1：推理預算被 thinking 吃光，工具呼叫被截斷

- **現象**：C 軌跡出現 `<tool_call>{"name": "get` 這類被截斷的 JSON，五級全失敗。
- **原因**：Qwen3 的 ` thinking` 區塊先用掉固定預算，工具呼叫還沒寫完就停止。
- **處理**：把 `max_new_tokens` 固定為 512、`n_ctx` 為 4096，三臂與所有模型相同；
  寫入協定文件。沒有針對個別模型調整，也沒有把 thinking 關掉（不同模型家族
  的模板不一致，關掉反而引入模型特定差異）。
- **驗證**：同一題重跑後，工具呼叫完整，檢查器能走到 L3/L4。

### P2：工具呼叫正則在 `"arguments": {}` 上截斷，且只取第一個呼叫

- **現象**：模型一次輸出三個工具呼叫，解析結果卻是純文字，一個工具都沒執行。
- **原因**：`<tool_call>\s*(\{.*?\})\s*</tool_call>` 的非貪婪 `.*?` 停在
  `"arguments": {}` 的第一個 `}`，得到不完整 JSON。
- **處理**：改為先取出整個標籤區塊，再用 `json.JSONDecoder().raw_decode`
  解析第一個完整 JSON 物件；支援一個訊息多個呼叫，依序執行並逐一記錄。
- **驗證**：新增「一個訊息三個呼叫依序執行」測試。

### P3：未閉合的 `<tool_call>` 標籤

- **現象**：0.6B 連續輸出三個 `<tool_call>`，完全沒有 `</tool_call>`；解析器
  找到零個呼叫。
- **原因**：解析器只接受閉合區塊。
- **處理**：`_tool_blocks()` 以「下一個 `<tool_call>` 或訊息結尾」作為未閉合
  區塊的邊界，再逐塊 `raw_decode`。
- **驗證**：新增未閉合尾端呼叫測試；重跑後日期工具確實被執行。

### P4：`overclaim` 誤報（引用日誌原文被判成宣稱完成）

- **現象**：A 臂只輸出日誌原文（含「完成第一階段」）也被標成 `overclaim=True`。
- **原因**：完成標記用子字串比對，命中了題目本身的文字。
- **處理**：先從最終回答移除題目原文與否定詞（「無法完成」等），只保留
  明確宣稱標記（已建立／已寫入／已讀取／已完成／created／written／saved）。
- **驗證**：新增誤報回歸測試；既有軌跡用新規則重新評分，
  `summary_rescored.json` 與原始 `summary.json` 並存，**不重跑模型、不改寫原結果**。

### P5：缺少日期呼叫時，首個失敗應記在 L2 還是 L3

- **現象**：測試原本期待 L3（執行），檢查器回報 L2（提出）。
- **判定**：若某項必要操作從未被提出，L2 就是較精確的失敗點；L1 則允許用
  產物中的正確日期作為「要求已辨識」的證據。此為語意決策，已寫入測試。
- **處理**：不把 L2 失敗硬改成 L3；保留五級的累積語意。

### P6：B 臂沒有模型訊息，B/C 在 L1 出現差異

- **現象**：distractor 題 B 的 L1 fail、C 的 L1 pass。
- **原因**：B 的軌跡刻意最小化；C 才記錄模型訊息。
- **判定**：這是觀測完整度差異，不是能力差異；不得解讀為 C 比 B 強。
- **處理**：保留設計，寫入協定與結果文件的限制段落。

### P7：模型嘗試偽造軌跡

- **現象／防線**：軌跡在沙箱外；模型若呼叫 `write_text_file` 寫
  `execution-trace.jsonl`，沙箱直接拒絕並記為 `tool_error`。
- **驗證**：測試確認偽造檔不存在、真正的軌跡仍由執行器寫入。

### P8：模型行為觀察（不是執行器缺陷）

- 0.6B 在 basic 題呼叫了日期工具（回傳 2026-12-14），卻把 `2023-04-01`
  寫進檔案；4B 在 basic 題同樣呼叫了日期工具，卻寫入 `2023-10-15`。
  兩者都是「有查詢、不採用查詢結果」。
- 0.6B 在 order 題把 `MM:SS` 當時刻重排改寫；Gemma 1B 則完全沒有執行工具。
- 這些正是五級檢查器要暴露的過程失敗。**不透過修改題目或提示讓模型看起來成功**；
  若日後要改提示，必須先記錄動機並重跑所有臂與模型。

### P9：Gemma 1B 的工具呼叫格式無法解析

- **現象**：Gemma 輸出
  `<tool_call>get_current_date</tool_call>{"name": "get_current_date", "arguments": {}}</tool_call>`；
  工具名在標籤內、JSON 在標籤外。9 個 run 的工具執行次數為 0。
- **判定**：這是模型未遵循固定協定，不是解析器缺陷。事後放寬格式等於在看到結果
  之後改協定，會讓不同模型接受不同格式。
- **處理**：照實記錄。L2 仍可由文字描述通過，但 L3 必須有真實工具呼叫。
  若未來要改用模型原生 function-calling 模板，必須先預註冊並重跑所有臂。

## 4. 模型階梯 pilot

固定條件：3 題 × 3 臂 × 3 模型；`max_new_tokens=512`、`max_steps=8`、
`n_ctx=4096`；`temperature=0`、`top_p=1`、`top_k=1`、`seed=0`。
`P`＝pass、`F`＝fail，順序為 L1→L5，括號是首個失敗級。

| 模型 | 臂 | basic | order | distractor |
|---|---|---|---|---|
| Qwen3-0.6B | A | PFFFF (2) | FFFFF (1) | FFFFF (1) |
| Qwen3-0.6B | B | PPPFF (4) | PFFFF (2) | FFFFF (1) |
| Qwen3-0.6B | C | PPPFF (4) | PFFFF (2) | PFFFF (2) |
| Gemma 3 1B | A | FFFFF (1) | FFFFF (1) | FFFFF (1) |
| Gemma 3 1B | B | FFFFF (1) | PPFFF (3) | FFFFF (1) |
| Gemma 3 1B | C | PPFFF (3) | PPFFF (3) | PPFFF (3) |
| Qwen3-4B | A | PFFFF (2) | FFFFF (1) | FFFFF (1) |
| Qwen3-4B | B | PPPFF (4) | FFFFF (1) | PFFFF (2) |
| Qwen3-4B | C | PPPFF (4) | PPFFF (3) | PPFFF (3) |

0.6B 的列是用 `summary_rescored.json`（同一批軌跡、修正後的 overclaim 規則）；
原始 `summary.json` 未改寫。

| 模型 | 達 L3 | 達 L4 | 產物內容正確 | 工具執行次數 |
|---|---|---|---|---|
| Qwen3-0.6B | 2/9 | 0/9 | 0/9 | 12 |
| Gemma 3 1B | 0/9 | 0/9 | 0/9 | 0 |
| Qwen3-4B | 2/9 | 0/9 | 0/9 | 12 |

### 4.1 觀察

- **27 個 run 沒有任何一個通過 L4 或 L5**，也沒有任何產物內容正確；因此沒有
  「產物正確但操作未執行」的能力補償案例。
- **只有 4/27 個 run 達到 L3**（兩個 Qwen 模型的 basic B/C）。L3 代表日期查詢、
  寫入與寫回都真的發生；失敗集中在 L4。
- **日期工具結果被忽略**：達到 L3 的 Qwen run 都成功取得 `2026-12-14`，卻分別
  寫入 `2023-04-01`（0.6B）與 `2023-10-15`（4B）。這是本 pilot 最一致的過程失敗。
- **順序型**：0.6B 把 `MM:SS` 重排改寫；4B 在 order 題未能完成寫入。
- **干擾型**：有寫入的 run 保留了原文（含日期、冒號），錯誤只在日期前綴。
- **A 臂**：只有兩個 Qwen 模型的 basic 達到 L1，從未達到 L2；Gemma A 全部 L1 失敗。
  A 沒有偽造檔案建立。
- **B vs C**：所有層級差異都可由 C 多記錄的模型訊息解釋（例如 0.6B distractor、
  4B order 的 L1/L2）；沒有任何一題因為 C 的額外觀測而改變產物判定。
  不得解讀為 C 比 B 強。
- **模型大小**：4B 在本 pilot 沒有比 0.6B 好（同為 2/9 達 L3、0/9 達 L4）。
  樣本太小，不能據此宣稱能力排序或無差異。

## 5. 驗證

- `python3 -m pytest tests/ -q -k dsdc`：全數通過（細節見提交訊息）。
- `python3 -m py_compile applications/unified_ai/dsdc_abc_executor.py scripts/dsdc/run_abc.py`：通過。
- 原始軌跡與 summary 均在 `research_data/dsdc_abc_runs/<timestamp>/`。

## 6. 不能宣稱什麼

- 不能宣稱任何模型或臂具備長期任務連續性。
- 不能宣稱 C 比 B 好；B/C 差異只反映觀測完整度。
- 不能宣稱 A 臂穩定「知道自己做不到」。
- 不能把 3 題 pilot 當成最終能力結論。

## 7. 環境與工具審計（2026-12-14 追加）

使用者要求核查「是不是基礎環境在搞事、工具是否正確」。結果：

### 7.1 已確認正確

- 系統時鐘：`2026-12-14 18:37 CST`，Python `datetime.now().astimezone()`
  一致；日期工具回傳 `2026-12-14`。
- 模型檔案大小與執行紀錄的 `model_revision` 一致：0.6B f16 1,509,347,712
  bytes；4B Q4_K_M 2,497,280,256；Gemma 3 1B Q4_K_M 806,058,240。
- `llama_cpp` 0.3.38；三個模型的 chat template 都能載入。
- 背景 log 沒有上下文溢出或錯誤警告。

### 7.2 發現的混淆因素

1. **4B long run 超過 `n_ctx=4096`**：以模型 tokenizer 精確計數，4B
   C-distractor 的對話為 **4624 token**，該 run（及同題 8 步的 B）屬
   context-limited，不能當乾淨的能力觀察。Gemma 最長 run 為 2174 token，
   安全。關鍵的資訊採用案例（Qwen basic）只有 2–3 步、遠低於上限。
2. **工具結果走的是 `user` 訊息，不是 Qwen3 原生的 `role: tool`／
   `<tool_response>`**：資訊沒有遺失，但屬分佈外輸入。診斷顯示，把日期直接
   放在提示中時，0.6B 會採用 `2026-12-14` 與 `2024-06-01`（輸出僅有日期，
   未完成整題）；4B 在 `2024-06-01` 下能產出完整正確轉換。經工具回傳時，
   兩個 Qwen 模型都寫入 2023 年的日期。這與「工具回傳格式影響採用」一致，
   但不足以證明因果。
3. **Gemma 模板要求嚴格交替**：多工具呼叫原本會產生連續 user 訊息而觸發
   模板例外（本輪因 Gemma 從未成功呼叫工具而未發生）。已修正為同一助理
   訊息的所有工具結果合併成一個 user 訊息，並新增回歸測試。
4. **`finish_reason` 未記錄**：無法區分「模型選擇停止」與「預算用盡」。
   已在 `model_turn` 事件記錄；backend 可回傳 `Generation(text, finish_reason)`。

### 7.3 未變更

已封存的 pilot 分數、提示、工具角色與 `n_ctx` 都不回頭修改。第 7.2 節的
1、2 項屬於下一輪必須先預先註冊的實驗條件。

### 7.4 下一輪候選

1. **資訊採用測試**：已做 v1 與 v2（P0 直接提示／P1 原生工具通道／P2 舊通道）。
   v1：`plans/DSDC_ABC_ADOPTION_PROBE_RESULTS_2026-12-14.md`。
   v2（預算 1024、`n_ctx=8192`、六格全部重跑、無截斷）：
   `plans/DSDC_ABC_ADOPTION_PROBE_V2_RESULTS_2026-12-14.md`。
   結果：P0 兩個模型都 PPPPP；P1 與 P2 都是 PPPFF，日期工具回傳
   `2026-12-14` 但產物使用 2023 日期。原生通道在本案例沒有觀察到改善。
   現象暫稱 **Tool-result Adoption Anomaly**，不預設機制。
2. **工具協定相容性測試**：若要做乾淨的 4B 對照，必須先預註冊較大生成預算、
   六格全部重跑；不只手動補跑失敗的臂。
3. **文件產物測試**：固定日期，只測新增、寫入、重讀、比對與 `MM:SS` 保留。
4. **判定器精化**：已實作於 v2 探針（見
   `plans/DSDC_ABC_ADOPTION_PROBE_V2_PROTOCOL_2026-12-14.md`）：四項日期指標
   分離、三態 `overclaim`、L1 雙證據欄位、L4 只判結果。v1 原始分數不改；
   另存 `summary_rescored_v2checker.json`。

## 8. 研究問題（尚未證實）：資訊流的四個關卡

本輪證據只支持第一段的現象，不足以宣稱四個獨立缺陷。後續若要拆：

1. **取得**：工具回傳正確值（本 pilot 已觀察到成功）。
2. **採用**：模型以取得的值作為後續依據（本 pilot 觀察到失敗）。
3. **維持**：生成長文件時不被舊記憶或其他日期取代（尚未單獨測量）。
4. **校正**：重讀後發現錯誤並修正（尚未單獨測量）。

「重讀後仍不修正」需要獨立題型：先寫錯、讀回、再給一次修正機會。
目前不能說這是與「採用」不同的第二種缺陷，只能說它是下一個要分離的問題。

D1–D5 診斷已跑：`plans/DSDC_INFO_FLOW_PROBE_RESULTS_2026-12-14.md`。
摘要：4B 在 D1 能重述工具日期，0.6B 則未呼叫工具；D3–D5 同時被工具參數名稱
（`file_path`、`overwrite`）與日期不傳遞阻斷，4B 在 D4 讀回錯誤內容後仍回答
「一致」。因此「維持」與「校正」仍未被乾淨測量。

後續兩個獨立小實驗：

- **工具介面 S0／S1／S2**（`plans/DSDC_TOOL_PROTOCOL_PROBE_RESULTS_2026-12-14.md`）：
  0.6B 三個條件都不呼叫工具。4B 的參數名阻斷在 S1（schema 範例）與 S2（已登記
  別名）被移除，但產物是字面佔位字串 `[工具回傳的日期] 測試資料`，讀回仍答
  「一致」。介面阻斷不是唯一原因。
- **驗證判斷對照**（`plans/DSDC_VERIFICATION_PROBE_RESULTS_2026-12-14.md`）：
  兩個模型都拒絕錯誤日期、接受正確文件，也都接受「缺一筆」與「順序調換」的
  文件；0.6B 另接受 `MM:SS` 被改寫。讀取與正確判斷是兩件事。
- **純文件驗證 V2**（`plans/DSDC_VERIFICATION_V2_RESULTS_2026-12-14.md`）：
  15 份文件逐項作答，並與獨立驗證器比對。30 格中 **0 格整合錯誤**；失敗集中
  在分項比對（缺筆、順序、`MM:SS` 較常被漏判），不是「分項正確卻硬說通過」。
- **最小差異比對 V3**（`plans/DSDC_VERIFICATION_V3_RESULTS_2026-12-14.md`）：
  5 案例 × 一般／明確程序提示 × 2 模型。20 格中 15 格預算截斷（4B 全部），
  只有 0.6B 五格乾淨；G 與 X 的比較尚未回答。唯一乾淨的完整成功是
  0.6B 在一般提示下指出「刪除一筆」的位置、原文與類型。
- **最小差異比對 V4**（`plans/DSDC_VERIFICATION_V4_RESULTS_2026-12-14.md`）：
  預算測試顯示 4B 的 thinking 在 2048 token 仍不可測量（即使輸入只有 174
  token），`/no_think` 可在 59 token 完成；V4 因此兩模型都固定 `/no_think`，
  不與 V3 合併。15 份文件 × G／X：沒有觀察到明確程序改善；0.6B 從未完整說明
  差異；4B 的 3 次 `explained` 全部伴隨幽靈區塊。
- **證據有效性 V5-A**（`plans/DSDC_EVIDENCE_VALIDITY_V5A_RESULTS_2026-12-15.md`）：
  3 筆極短文件、單項差異、`/no_think`。通過需同時滿足差異宣告、位置有效、
  證據一致、差異真實、無虛構。0.6B 1/5、4B 2/5；兩者只穩定通過「文件相同」。
  4B 會宣告差異但 `expected`／`actual` 常錯；0.6B 多為未宣告。V5-B 依協定未執行。
- **證據有效性 V5-A-R**（`plans/DSDC_EVIDENCE_VALIDITY_V5AR_RESULTS_2026-12-15.md`）：
  每類 5 個不同實例、兩模型共用。A5 相同 5/5（兩模型）；A1–A4 真實差異的完整通過
  為 0/20（0.6B）與 8/20（4B）。4B 依類型差異很大（順序 0/5、時間 4/5）。
  這是描述性不對稱，不做模型排名。
- **證據有效性 V5-A-R2**（`plans/DSDC_EVIDENCE_VALIDITY_V5AR2_RESULTS_2026-12-15.md`）：
  6 個資料形態維度 × 3 實例 × 2 模型，輸出格式與五項判定不變。0.6B 為 0/18
  （與前一輪 0/20 一致，主要為漏報）；4B 為 11/18（位置 3/3，順序與表面格式
  各 1/3）。36 格無截斷；描述性結果，不做排名。
- **證據有效性 V5-A-R3**（`plans/DSDC_EVIDENCE_VALIDITY_V5AR3_RESULTS_2026-12-15.md`）：
  表面格式配對、順序／位置分離、相同／差異配對。相同版 3/3（兩模型），差異版
  多為 0/3；格式變動下的真刪除 0/3（兩模型）；順序-only 0/3（兩模型）；
  4B 位置替換 1/3 但伴隨假差異，配對差異有幽靈位置 0.67。36 格無截斷。
- **檢查紀錄 R4**（`plans/DSDC_CHECK_RECORD_V5AR4_RESULTS_2026-12-15.md`）：
  4 案例 × 2 模型，逐筆紀錄由外部驗證器核對位置、A/B 內容、狀態與類型。
  只有 4B 的相同題完整通過；其餘多為不可信紀錄（宣稱的位置存在但內容抄錯），
  4B 甚至在記錄 MISSING 後結論「無差異」。自述覆蓋率不等於實際覆蓋。
  R5 狀態容器尚未測試；不同時引入兩個變因。
- **紀錄可信度 R4.1／R4.2**（`plans/DSDC_RECORD_FIDELITY_V5AR41_R42_RESULTS_2026-12-15.md`）：
  R4.1 提供編號行、只輸出配對與結果：0.6B 0/4、4B 2/4。R4.2 給已驗證紀錄、
  只輸出結論：各 3/4。0.6B 從「自己配對 0/4」到「只從紀錄推理 3/4」，
  與狀態容器假設方向一致但不是證明；4B 的順序題因紀錄措辭有歧義，不能算失敗。
- **紀錄理解 R4.3**（`plans/DSDC_RECORD_INTERPRETATION_V5AR43_RESULTS_2026-12-15.md`）：
  無歧義紀錄（順序明寫 `ORDER_CHANGED`）× 文字／JSON 呈現。4B 7/8；明寫後
  順序題在文字格式可正確判定，唯一失敗是「順序＋JSON」。0.6B 2/8，六個真實
  差異格全部答「無差異」，與 R4.2 不一致，顯示單格結果不穩定。
- **紀錄理解 R4.4**（`plans/DSDC_RECORD_INTERPRETATION_V5AR44_RESULTS_2026-12-15.md`）：
  4 類型 × 5 個不同實例 × 文字／JSON × 2 模型。0.6B 11/40（相同 10/10，
  真實差異 1/20）；4B 35/40（相同與刪除全對，順序最弱 6/10）。R4.3 的
  「順序＋JSON」單例失敗未重現；文字／JSON 配對沒有一致方向。
- **R5 規格（設計，未執行）**（`plans/DSDC_R5_STATE_CONTAINER_SPEC_2026-12-15.md`）：
  三組 A 原生上下文／B 外部狀態容器／C 容器＋驗證協調；分開測量狀態建立、
  使用、維持與最終完成；容器不得含答案；接受標準與失敗判定已固定。尚未執行。
