<!--
  FILE_PATH: plans/DSDC_OPEN_ENDED_STATE_PROBE_RESULTS_2026-12-15.md
  FILE_TYPE: research results
  PURPOSE: minimal open-ended state-management probe
  STATUS: descriptive only; n=1 per case
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# 最小開放式狀態操作探針結果（2026-12-15）

> 預註冊：`plans/DSDC_OPEN_ENDED_STATE_PROBE_PROTOCOL_2026-12-15.md`。
> 產物：`research_data/dsdc_open_ended_state_probe/<timestamp>/`。
> 每格 n=1、`/no_think`、`max_steps=8`、中途回述關閉。
> 只依工具事件判定。

## 1. 結果

| 模型 | 案例 | 分類 | read | update | accepted | confirm | confirm 成功 | 最終狀態 | 結論 |
|---|---|---|---|---|---|---|---|---|---|
| 0.6B | 刪除 | partial | 0 | 1 | 1 | 0 | 否 | 不完整 | 無 |
| 0.6B | 相同 | partial | 0 | 1 | 1 | 0 | 否 | 不完整 | 無 |
| 4B | 刪除 | partial | 2 | 40 | 8 | 8 | 否 | 不完整 | 無 |
| 4B | 相同 | partial | 2 | 5 | 5 | 9 | **是** | **完整** | 無 |

沒有任何一格達到 `complete`。

## 2. 可說的

- **自主組織流程尚未成立**：四格都是 `partial`。工具可以被呼叫，但
  「讀取→逐筆更新→確認→結論」沒有在任何一格完整出現。
- **0.6B 幾乎沒有組織**：只做了一次更新，沒有讀取、沒有確認、沒有結論。
- **4B 在相同題完成了狀態，卻沒有結論**：5 次更新全被接受、`state_confirm`
  也被接受、最終狀態完整，但沒有輸出最終結論。這表示「狀態完成」與
  「完成判定／結論」可以分離。
- **4B 在刪除題陷入反覆更新**：40 次 `state_update`、只有 8 次被接受、
  8 次確認都被拒，最終狀態不完整。它沒有處理「缺少一筆」造成的位置關係。
- 沒有 `no_tool` 或 `wrong_args` 的純粹案例；問題在流程組織與狀態完整性。

## 3. 不能說的

- 不能說模型不會自主使用工具：4B 有大量工具事件，且相同題完成了狀態。
- 不能說模型能自主完成任務：沒有任何一格 `complete`。
- 不能做模型排名：每案例 n=1、只有兩個案例。
- 不能把本探針與 R5 的 A/B/C 結果合併。
- 不能推廣到 thinking 模式或多任務情境。

## 4. 對 R5 的影響

R5 的 48 次 pilot 仍鎖定。最小自主流程尚未建立，而且本次顯示
「狀態確認成功」不等於「任務完成判定成功」。若之後要解鎖，至少需要先
在更多案例上確認模型能自行完成整條流程，並在最終狀態完整時仍能給出正確結論。

## 5. 下一步候選

1. 增加案例數，確認 4B 相同題的「狀態完成、無結論」是否可重現。
2. 針對刪除題，觀察反覆更新的位置與錯誤型態。
3. 不改提示；若要改，必須另案預註冊。
