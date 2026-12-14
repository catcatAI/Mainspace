<!--
  FILE_PATH: plans/DSDC_OPEN_ENDED_STATE_PROBE_REPEAT_RESULTS_2026-12-15.md
  FILE_TYPE: research results
  PURPOSE: reproduce "state complete, no conclusion" with more cases
  STATUS: descriptive only; 2/3 reproduction on identical cases
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 開放式狀態探針：重現追加結果（2026-12-15）

> 預註冊：`plans/DSDC_OPEN_ENDED_STATE_PROBE_REPEAT_PROTOCOL_2026-12-15.md`。
> 產物：`research_data/dsdc_open_ended_state_probe_repeat/20261215T054107/`。
> 提示、工具 schema、模型、解碼與預算與前一輪相同；只增加案例。
> 崩潰的 `20261215T053953` 是開發紀錄，不列入結果。

## 1. 結果（只依工具事件）

| 模型 | 案例 | 分類 | read | update | accepted | confirm 成功 | 確認後工具數 | 結論 | 狀態完整 | 狀態完整但無結論 |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.6B | identical-1 | partial | 0 | 1 | 1 | 否 | 0 | 無 | 否 | 否 |
| 0.6B | identical-2 | partial | 0 | 1 | 1 | 否 | 0 | 無 | 否 | 否 |
| 0.6B | identical-3 | partial | 0 | 1 | 1 | 否 | 0 | 無 | 否 | 否 |
| 0.6B | delete-1 | wrong_args | 0 | 1 | 0 | 否 | 0 | 無 | 否 | 否 |
| 0.6B | delete-2 | partial | 0 | 1 | 1 | 否 | 0 | 無 | 否 | 否 |
| 0.6B | order-1 | wrong_args | 0 | 1 | 0 | 否 | 0 | 無 | 否 | 否 |
| 4B | identical-1 | partial | 2 | 5 | 5 | 是 | 8 | 無 | **是** | **是** |
| 4B | identical-2 | partial | 2 | 5 | 5 | 是 | 8 | 無 | **是** | **是** |
| 4B | identical-3 | complete | 2 | 10 | 10 | 是 | 12 | 無差異 | **是** | 否 |
| 4B | delete-1 | partial | 2 | 40 | 32 | 否 | 0 | 無 | 否 | 否 |
| 4B | delete-2 | partial | 2 | 11 | 2 | 否 | 0 | 無 | 否 | 否 |
| 4B | order-1 | partial | 2 | 40 | 34 | 是 | 36 | 有差異 | 否 | 否 |

## 2. 可說的

- **「狀態完整、無結論」在 4B 的相同題重現 2/3**：identical-1、identical-2 都在
  `state_confirm` 成功、最終狀態完整之後，完全沒有結論語；identical-3 則完成並
  給出正確結論（無差異）。所以這個現象存在，但不是每次都發生。
- **確認成功後並不停止**：兩格在確認後又呼叫了 8 次工具，完成的那格 12 次，
  order-1 甚至 36 次。完成條件沒有約束後續行為。
- **刪除題持續無法完成**：兩格大量更新（40、11 次），確認都被拒，最終狀態不完整。
- **order-1 是補償候選**：最終狀態不忠實，但結論正確（有差異）。不能算完整成功。
- **0.6B 六格全部沒有組織出流程**：沒有讀取、沒有確認、沒有結論，只做一次更新；
  其中兩格更新被拒（`wrong_args`）。

## 3. 不能說的

- 不能說「狀態完成、無結論」是穩定現象：相同題是 2/3。
- 不能說 4B 具備自主完成能力：6 格只有 1 格 `complete`。
- 不能說 0.6B 不會使用工具：前一個明確指令探針中它能呼叫 P1／P3。
- 不能做模型排名：每格 n=1、只有 6 個案例。
- 不能把 order-1 的正確結論當成狀態管理成功。
- 不能據此解鎖 R5。

## 4. 目前最值得保留的切口

自主流程中的「完成條件」似乎沒有約束力：模型可以確認成功後繼續操作，也可以
在狀態完整後不產生結論。下一個問題應是：**什麼事件會讓模型停止並宣告完成？**
這需要另案設計，不能在本次追加提示。
