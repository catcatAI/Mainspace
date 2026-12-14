<!--
  FILE_PATH: plans/DSDC_RECORD_INTERPRETATION_V5AR43_RESULTS_2026-12-15.md
  FILE_TYPE: research results
  PURPOSE: unambiguous records and text-vs-JSON presentation control
  STATUS: descriptive only; n=1 per cell
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 紀錄理解 R4.3 結果（2026-12-15）

> 預註冊：`plans/DSDC_RECORD_INTERPRETATION_V5AR43_PROTOCOL_2026-12-15.md`。
> 產物：`research_data/dsdc_record_interpretation_r43/<timestamp>/`。
> 只給已驗證紀錄、不給原始文件；`/no_think`；全部 16 格正常結束。

## 1. 結果

| 模型 | 格式 | 相同 | 刪除 | 替換 | 順序 |
|---|---|---|---|---|---|
| 0.6B | 文字 | 是 | 否（答無差異） | 否（答無差異） | 否（答無差異） |
| 0.6B | JSON | 是 | 否（答無差異） | 否（答無差異） | 否（答無差異） |
| 4B | 文字 | 是 | 是 | 是 | **是** |
| 4B | JSON | 是 | 是 | 是 | **否（答無差異）** |

## 2. 可說的

- **明寫 `ORDER_CHANGED` 後，4B 在文字格式能正確判定順序差異**。這表示 R4.2 的順序失敗確實與紀錄措辭的歧義有關，而不是（至少不只是）模型無法整合順序資訊。
- **4B 只有「順序＋JSON」一格失敗**：同一內容換成 JSON 就答「無差異」。這是本輪唯一觀察到的呈現形式效應；每格 n=1，不能推廣成「JSON 較差」。
- **0.6B 在六個真實差異格全部答「無差異」**，即使紀錄明寫「缺少」「不同」「ORDER_CHANGED」。它唯一穩定成功的是相同紀錄。
- 0.6B 本輪（2/8）與 R4.2（3/4）方向不一致：R4.2 它答對了刪除、替換、順序。這提醒我們，單格結果不能當成穩定能力；差異可能來自紀錄措辭、呈現形式或逐次變異。
- 兩個模型都正確處理「相同」紀錄（四格全對）。

## 3. 不能說的

- 不能說 0.6B 無法從紀錄推理：R4.2 曾成功，本輪相同題也成功。
- 不能說 JSON 造成 4B 的失敗：只有一格，且其他三格 JSON 都正確。
- 不能說 4B 已具備穩定的紀錄理解：每案例 n=1。
- 不能做模型排名，也不能與 R4.1／R4.2 的比率合併。
- 不能推廣到 thinking 模式。

## 4. 對 R5 的界線

R4.3 顯示：紀錄無歧義時，4B 大多能得出正確結論；0.6B 則不穩定。這仍不足以支持「加入狀態容器會改善」。若要做 R5，必須使用同一案例集，並把「紀錄可信度」與「結論正確性」分開測量，且與本輪配對比較。
