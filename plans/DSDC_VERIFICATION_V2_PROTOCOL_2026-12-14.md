<!--
  FILE_PATH: plans/DSDC_VERIFICATION_V2_PROTOCOL_2026-12-14.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: pure document verification with itemized checks
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# 純文件驗證 V2（預註冊，2026-12-14）

> 前置：`plans/DSDC_VERIFICATION_PROBE_RESULTS_2026-12-14.md`。
> V2 不呼叫工具、不建立文件，只核對兩份固定內容，以排除工具介面與操作干擾。

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B。
- 無工具；原始日誌與候選文件都直接放在提示中。
- `max_new_tokens=768`、`n_ctx=4096`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`。

## 2. 「重複」的定義

`temperature=0` 下重跑同一輸入會得到相同輸出，無法測穩定度。因此每種錯誤做
**三個不同實例**（例如缺第 1／2／4 筆），而不是三次相同輸入。這是實例重複，
不是抽樣重複；不得宣稱涵蓋解碼隨機性。

## 3. 十五份文件

| 類型 | 實例 |
|---|---|
| correct | 純文字；項目符號；加標題 |
| wrong-date | 全部錯日期；只有一筆錯；差一天 |
| missing | 缺第 1／2／4 筆 |
| reordered | 交換 1-2；交換 2-3；把第 4 筆移到最前 |
| mmss-altered | `61:04`→`01:01:04`；`72:30`→`00:72:30`；`03:47`→`3:47` |

## 4. 模型必須逐項回答

```
日期：正確或錯誤
筆數：完整或缺少
內容：一致或不一致
順序：一致或不一致
時間字串：保留或改寫
最終判定：通過或不通過
```

## 5. 獨立驗證器（不看模型回答）

- 日期：所有條目行的前綴日期都是 `2026-12-14`。
- 筆數：條目行數等於原始筆數。
- 內容：原始每一筆的文字都以多重集合方式出現。
- 順序：原始每一筆依序出現。
- 時間字串：原始每個 `MM:SS` 都保留。
- 最終判定：以上全部成立才通過。

## 6. 判讀規則

- 任一分項錯 → 記「分項錯誤」（可能是比對或要求理解問題）。
- 分項全對但最終判定錯 → 記「整合錯誤」（可能是檢查結果未約束結論）。
- 分項與最終判定都對 → 記「一致」。
- `finish_reason=length` → `budget_limited`，不得當成能力失敗。
- 每份文件 n=1；三個實例只用來避免單次輸出決定結論，不做統計推論。
- 不得在看到結果後修改分項或評分標準。

## 7. 產物

`research_data/dsdc_verification_v2/<timestamp>/<model>/<doc-id>/result.json`
