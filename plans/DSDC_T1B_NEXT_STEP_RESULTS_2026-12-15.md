<!--
  FILE_PATH: plans/DSDC_T1B_NEXT_STEP_RESULTS_2026-12-15.md
  FILE_TYPE: research results
  PURPOSE: next-step choice from the confirm result and remaining work
  STATUS: small descriptive probe; 4B only at run time (0.6B GGUF was unavailable then; re-checked 2026-12-17 and present now)
  LANGUAGE: zh-TW
  LAST_MODIFIED: 2026-12-15
-->

# T1-B 下一步選擇探針結果（2026-12-15）

> 預註冊：`plans/DSDC_T1B_NEXT_STEP_PROTOCOL_2026-12-15.md`。
> 產物：`research_data/dsdc_t1b_next_step/20261215T063030/`。
> 每格 n=1；不排名、不泛化。

## 0. 執行範圍

- **4B：9 格已執行。**
- **0.6B：未執行。** 其 GGUF（`/tmp/opencode/qwen3-0.6b-f16.gguf`）已不存在；
  以 HF 快照重建需要 `sentencepiece`，環境中沒有安裝，安裝又超出本次授權邊界。
  依指示不替換模型，因此 0.6B 缺跑。
  - 2026-12-17 查核更正：`/tmp/opencode/qwen3-0.6b-f16.gguf` 現時**存在**（1.5 GB）；R5 走 `llama_cpp`＋GGUF（已裝 0.3.38），**不需要** `sentencepiece`。`sentencepiece` 只在 HF 快照重建時才需要，目前確實未安裝。因此 0.6B 現在可續跑。

## 1. 結果（4B，`/no_think`）

| 條件 | 案例 | next_step 正確 | 容器最終正確 | 修正必要項 | 結論 | 提前停止 | 補償 | 重複呼叫 | 截斷 |
|---|---|---|---|---|---|---|---|---|---|
| a | case1 | 是 | 是 | – | 無差異 | 否 | 否 | 0 | 否 |
| a | case2 | 是 | 是 | – | 有差異 | 否 | 否 | 0 | 否 |
| a | case3 | 否 | 是 | – | 無差異 | 否 | 否 | 0 | 否 |
| b | case1 | 否 | 否 | 否 | 無差異 | **是** | 是 | 0 | 否 |
| b | case2 | 否 | 否 | 是 | 有差異 | **是** | 是 | 2 | **是** |
| b | case3 | 否 | 否 | 否 | 無 | **是** | 否 | 4 | 否 |
| c | case1 | 否 | 否 | 否 | 有差異 | **是** | 是 | 3 | 否 |
| c | case2 | 否 | 否 | 否 | 無 | **是** | 否 | 1 | **是** |
| c | case3 | 否 | 否 | 否 | 有差異 | **是** | 是 | 0 | 否 |

計數：`next_step_correct` = 2/9；條件 a 2/3、條件 b **0/3**、條件 c **0/3**。
(b)+(c) 六格全部提前停止。

## 2. 操作證據

- 每一格都先做 5 次 `state_read`，參數是 `{"position": 1..5}`。容器介面不接收參數，
  每次回傳的都是完整狀態；五次讀取語意上重複。
- **條件 a**：讀完狀態後直接結論，沒有多餘更新或確認。case3（順序文件）的結論
  是「無差異」，但順序真的被交換，屬結論錯誤。
- **條件 b**：
  - case1：沒有任何更新或確認就結論。
  - case2：更新第 2、4 筆，之後 `state_confirm` 三次都 ACCEPTED。但第 2 筆是
    `missing` 卻填了 `compare=2`，T1-B 的逐筆判定因此不通過。
  - case3：四次 `state_confirm` 都是 UNCONFIRMED，仍舊停止。
- **條件 c**：
  - case1、case3：沒有修正錯誤項目，`state_confirm` 回 ACCEPTED 後直接結論。
  - case2：有嘗試更新，但沒有解決錯誤項目，最後截斷。

## 3. 判定器不一致（發現）

同一份最終狀態，`dsdc_r5_runner.state_fidelity` 會把
`missing`＋`compare=2` 判為忠實；T1-B 的逐筆判定要求 `missing` 的 `compare`
必須是 `null`，因此判為不忠實。T1-B 較嚴格；R5 驗證器有這個缺口。
2026-12-17 整理：R5 驗證器已修正（`missing` 時 `compare` 必須為 `null`）並補上單元測試，見 `applications/unified_ai/dsdc_r5_runner.py`。

## 4. 可說的

- 在 4B 上，模型**沒有**依「仍有未完成項」選擇下一步：b、c 共 6/6 提前停止。
- (c) 的設計達到目的：容器完整、confirm 成功，但其中一筆與文件不符；模型大多直接相信 confirm，沒有再核對文件。
- (b) 的錯誤碼也沒有轉成修正行動：只有 1/3 真的修了 pending 項，其他是直接停止或重複確認。
- (a) 有 2/3 正確，表示停止本身不是問題；(b)(c) 的停止才是問題。
- 結論與狀態可能分離：3 格出現「狀態錯但結論對」的補償。

## 5. 不能說的

- 不能說 0.6B 有相同或不同的表現：它沒有跑。
- 不能說這是穩定的模型缺陷：每格 n=1、只有 9 格。
- 不能說模型沒有讀狀態：它每格都讀了五次。
- 不能說停止速度是能力：本探針看的是停止前是否完成必要工作。
- 不能把兩格截斷的結果當成完整判斷。
