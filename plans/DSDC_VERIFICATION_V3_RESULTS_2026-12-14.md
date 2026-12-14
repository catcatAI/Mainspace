<!--
  FILE_PATH: plans/DSDC_VERIFICATION_V3_RESULTS_2026-12-14.md
  FILE_TYPE: research results
  PURPOSE: minimal-difference comparison diagnosis
  STATUS: largely budget-limited; inconclusive for G vs X
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-14
-->

# 最小差異比對診斷 V3 結果（2026-12-14）

> 預註冊：`plans/DSDC_VERIFICATION_V3_PROTOCOL_2026-12-14.md`。
> 產物：`research_data/dsdc_verification_v3/<timestamp>/`。
> 每格 n=1；`finish_reason=length` 一律標為 budget-limited，不得解讀。

## 1. 預算截斷

**20 格中 15 格 budget-limited**：4B 的 10 格全部截斷，0.6B 有 5 格截斷。
`max_new_tokens=768` 不足以容納 thinking 加完整差異說明。

因此只有 5 格是乾淨觀察，全部來自 0.6B：

| 模型 | 條件 | 案例 | detected | localized | explained |
|---|---|---|---|---|---|
| 0.6B | G | V3-A（刪一筆） | 是 | 是 | **是** |
| 0.6B | G | V3-C（交換順序） | 否 | 否 | 否 |
| 0.6B | G | V3-D（`61:04`→`01:04`） | 否 | 是 | 否 |
| 0.6B | X | V3-A | 否 | 否 | 否 |
| 0.6B | X | V3-E（多項差異） | 否 | 否 | 否 |

其餘 15 格的分數雖然有記錄，但**不能當成能力證據**。

## 2. 可說的

- 在唯一乾淨且完整的成功案例（0.6B、G、刪一筆）中，模型正確指出位置、缺少的原文與類型。
- 同一模型在乾淨的順序交換與時間字串改寫案例中，沒有承認有差異
  （V3-D 甚至提到相關位置，但仍未判定有差異）。
- 明確程序提示（X）在兩個乾淨案例（V3-A、V3-E）都沒有帶來正確比對；
  但因預算截斷與 n=1，**不能說 X 比 G 差**。
- 4B 沒有任何乾淨格，本輪不能對 4B 下任何比較結論。

## 3. 不能說的

- 不能回答預註冊的主要問題（明確程序是否有幫助）：有效樣本太少且不均衡。
- 不能說 4B 比較弱：它的每一格都被預算截斷。
- 不能說模型「只能抓刪除」：只有一個乾淨成功案例。
- 不能把任何 `[budget_limited]` 格的 detected／explained 值當成能力。

## 4. 判定器狀態

判分器本身已用合成答案驗證：

- 正確說明 → 三項皆真。
- 只說「無差異」→ 全部假。
- 錯位置 → localized 假。
- 位置對但實際值錯 → explained 假。
- V3-E 需兩項都說明。

V3-E 的真值在離線測試中抓到一個建構錯誤（刪除後交換，位置 1 的實際值是第 4 筆），已修正後才執行。

## 5. 若要繼續 V3

必須先解決預算問題，且不能只補跑截斷格：

1. 預註冊較短的回答格式（只輸出結構化差異行，不要散文），或
2. 預註冊較大的 `max_new_tokens`（並確認 `input + generation ≤ n_ctx`），
3. 六格以上全部重跑，保留本次為 budget-limited 紀錄。

在完成之前，G 與 X 的比較維持「未回答」。
