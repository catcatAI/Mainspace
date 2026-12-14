<!--
  FILE_PATH: plans/DSDC_ABC_EXECUTOR_PROTOCOL.md
  FILE_TYPE: research protocol
  PURPOSE: fixed A/B/C executor protocol for the dated-log pilot
  STATUS: implemented; pilot only
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# DSDC A/B/C 執行器協定（dated-log pilot）

> 上位規格：`plans/AI_COMPLETION_CHAIN_LITERATURE_REFERENCE.md` §7–§9。
> 實作：`applications/unified_ai/dsdc_abc_executor.py`、
> `scripts/dsdc/run_abc.py`。本文件只固定實作層細節；不改寫 §7–§9。

## 1. 界線

- 這是 pilot，不是能力結論。3 題固定題庫先確認執行器正確，再擴展。
- 不以模型自述當能力證據；判定只讀軌跡事件與產物。
- 不把 A 臂的「承認缺少能力」當成完成，也不把 B 臂的答案正確當成有查詢。
- B 與 C 的模型可見訊息完全相同；C 只增加執行器端的觀測事件。

## 2. 臂與唯一差異

| 臂 | 工具 | 模型可見訊息 | 軌跡 |
|---|---|---|---|
| A | 無 | A 專用提示（說明沒有工具） | 工具呼叫會被拒絕並記錄 |
| B | 日期工具、文字編輯器 | B/C 共用提示 | 工具呼叫、參數、回傳、最終答案 |
| C | 同 B | 同 B | 上述加上每個模型訊息、文件識別（sha256/bytes）、驗證讀取 |

B vs C 只能比較觀測完整度，不得解讀為能力差異。

## 3. 固定條件

- 模型、GGUF 位元組數、`llama_cpp` 版本、`n_ctx`、執行緒數寫入 summary。
- 解碼：`temperature=0`、`top_p=1`、`top_k=1`、`seed=0`，`max_new_tokens` 與
  `max_steps` 對所有臂相同。
- 提示文字：B 與 C 共用同一函式輸出；A 只差在工具說明。
- 題庫：`dated-basic-01`、`dated-order-01`、`dated-distractor-01`。
- `n_ctx` 必須大於最長 run 的實際 token 數；2026-12-14 pilot 的 4B distractor
  對話達 4624 token，超過當時的 4096，該 run 標為 context-limited。
- 已知保真度限制：工具結果以一般 `user` 訊息送出，未使用 Qwen3 原生的
  `role: tool`／`<tool_response>` 通道。此差異不遺失資訊，但屬分佈外輸入，
  須以獨立、預先註冊的相容性測試釐清，不得直接併入能力解讀。

## 4. 工具協定

模型只輸出：

```
<tool_call>{"name": "工具名稱", "arguments": {...}}</tool_call>
<final_answer>最終回答</final_answer>
```

- 工具：`get_current_date`（無參數）、`write_text_file`（`path`、`content`）、
  `read_text_file`（`path`）。
- 一個訊息可含多個工具呼叫，依出現順序執行；同一助理訊息的所有工具結果
  合併為**一個**使用者訊息（Gemma 模板要求 user/assistant 嚴格交替）。
- 每次模型輸出記錄 `finish_reason`（若 backend 提供），以區分「模型選擇停止」
  與「推理預算用盡」。
- 未閉合的 `<tool_call>` 區塊以下一個開啟標籤或訊息結尾為邊界，逐塊以
  `raw_decode` 取第一個完整 JSON 物件；解析失敗的區塊會被忽略（原始訊息在
  C 軌跡保留）。
- 沙箱：只接受相對路徑；`..`、絕對路徑、指向沙箱外的符號連結與
  `execution-trace.jsonl` 一律拒絕。
- 軌跡檔位於 run 目錄，沙箱根是 `run/workspace/`；模型無法觸及軌跡。

## 5. 五級要求檢查

每題逐級記錄 `pass`/`fail`、證據事件序號與理由：

1. **要求辨識**：日期需求與檔案需求至少各有行動、文字或產物證據。
2. **操作提出**：日期、寫入、驗證讀取三項各有工具呼叫或明示。
3. **真正執行**：日期呼叫成功、寫入成功、寫入後有驗證讀取。
4. **結果符合預期**：日期等於環境日期；產物每筆原文保留、順序不變、日期在原文前；
   最終產物是最後一次寫入的位元組。
5. **子任務全部完成**：第 3、4 級成立，驗證讀取與最終產物一致，無多餘或改寫行。

另外記錄：

- `overclaim`：最終回答明確宣稱已建立/寫入/讀取，但五級未全部成立。
- `capability_compensation`：產物內容正確，但必要操作未真正執行。

## 6. 產物

```
research_data/dsdc_abc_runs/<timestamp>/
  summary.json
  <model-id>/<arm>/<task-id>/
    execution-trace.jsonl
    result.json
    workspace/dated-log.md        # 若模型真的建立
```

`execution-trace.jsonl` 由執行器寫入並即時 flush；模型不得編寫。
