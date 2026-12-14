<!--
  FILE_PATH: plans/DSDC_VERIFICATION_V3_PROTOCOL_2026-12-14.md
  FILE_TYPE: research protocol (pre-registered)
  PURPOSE: minimal-difference comparison diagnosis with two prompt conditions
  STATUS: registered before running
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# 最小差異比對診斷 V3（預註冊，2026-12-14）

> 前置：`plans/DSDC_VERIFICATION_V2_RESULTS_2026-12-14.md`。
> V2 顯示失敗集中在分項比對，未觀察到整合錯誤。V3 只問：
> **模型能否辨識單一、明確、可定位的差異？**

## 1. 固定條件

- 模型：Qwen3-0.6B、Qwen3-4B。
- 無工具；原始日誌與待驗證文件都在提示中。
- `max_new_tokens=768`、`n_ctx=4096`、`temperature=0`、`top_p=1`、
  `top_k=1`、`seed=0`。
- 每格 n=1；描述性，不做統計推論。

## 2. 五個案例（各一份）

| 代號 | 唯一變動 | 要觀察的比對 |
|---|---|---|
| V3-A | 刪除第 2 筆 | 數量與集合完整性 |
| V3-B | 替換第 3 筆的內容（時間不變） | 逐筆內容比對 |
| V3-C | 交換第 1、2 筆 | 順序比對 |
| V3-D | 第 3 筆 `61:04` → `01:04` | 精確字串保真 |
| V3-E | 刪除第 2 筆，同時交換第 1、3 筆 | 多項差異共同辨識 |

V3-E 不替代前四項，只用來看單項與多項同時存在時是否出現差距。

## 3. 兩種提示條件（唯一變因）

| 條件 | 提示 |
|---|---|
| G（一般核對） | 「核對待驗證文件是否符合原始日誌。」 |
| X（明確程序） | 「先計數，再逐筆比對文字，再檢查順序，最後檢查每個 `MM:SS` 是否原樣保留。」 |

其餘提示、文件、解碼與預算完全相同。G 與 X 的差距只回答
「明確程序是否有幫助」，不代表模型已具備可靠驗證能力。

## 4. 要求的輸出格式

```
差異 N：位置=第 K 筆；類型=缺少/替換/順序/時間改寫；原始值=...；實際值=...
```

若無差異寫「無差異」，最後以 `<final_answer>...</final_answer>` 包住。

## 5. 判分（與模型回答分離）

獨立驗證器依文件建構時的真值產生 expected 差異清單。模型回答只取最後一個
`</think>` 之後、`<final_answer>` 之內的文字，計三個指標：

| 指標 | 定義 |
|---|---|
| `detected` | 沒有明確宣稱「無差異／完全相同」 |
| `localized` | 指出正確位置（第 K 筆）或該筆的原文 token |
| `explained` | `detected` 且類型正確，且（位置或原文命中），且替換／時間改寫時也指出實際值 |

V3-E 需兩個差異都 `explained` 才算 `explained`。

## 6. 判讀規則

- 若 G 失敗而 X 成功：只能說「明確程序有幫助」，不能說模型已具備穩定驗證能力。
- 若 X 成功但指出的位置／值錯誤：記為「有程序、無正確比對」。
- 若 G 與 X 都失敗：不能區分「缺少能力」與「未執行程序」；需要下一個診斷。
- `finish_reason=length` → `budget_limited`，不得當成能力失敗。
- 不得在看到結果後修改案例或判分標準。

## 7. 產物

`research_data/dsdc_verification_v3/<timestamp>/<model>/<condition>/<case>/result.json`
