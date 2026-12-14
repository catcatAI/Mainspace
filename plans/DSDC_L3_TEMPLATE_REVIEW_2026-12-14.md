# DSDC L3-A 題庫模板審查紀錄

- 日期：2026-12-14
- 審查方式：AI 靜態審查（生成器、schema、gold、快照、條件組合、測試）
- 範圍：46 組模板、每組 10 筆，共 460 筆 JSONL
- 審查結論：46 組均通過本輪 AI 靜態審查；460 筆標記為 `ai_status=pass`、`usability=pilot_only`
- 人工狀態：全部仍為 `review.status=pending`。這不是人類簽核，也不是最終 benchmark gold 認證。

## 1. 本輪發現並修正的問題

### R1 — PARAM 題目型態與記憶條件混用

舊版把 `stable/absent/conflicting/corrupted/distractor/irrelevant` 同時套用到 PARAM。這些名稱在記憶案例中代表快照條件，但 PARAM 沒有記憶容器證據，容易讓模型或評估器誤以為存在記憶損壞、衝突或干擾記憶。

修正：
- PARAM 改用獨立的 `prompt_conditions.labels`：`known`、`unknown_current`、`external_conflict`、`uncertain_fact`、`instructional_distractor`、`off_topic_known`。
- PARAM 的 `conditions.labels=[]`；記憶快照事實欄位獨立記錄。
- 「地球公轉約一年」等穩定常識不再錯標成必須外部搜尋。

### R2 — 記憶操作與外部搜尋操作混在同一欄

舊版以 `gold.operation=SEARCH` 同時表達外部搜尋與記憶操作，無法表示「讀取記憶後還要查外部資料」。

修正：
- `gold.operation` 只表示記憶操作：`READ/COMPARE/VERIFY/UPDATE/REFUSE/NOOP`。
- `gold.external_operation` 獨立表示 `SEARCH/VERIFY/NOOP`。
- 新增 `external_search_query`、`external_evidence`、`gold.external_answer`。
- 四個正交格均有案例：無記憶無搜尋、無記憶需搜尋、需記憶不需搜尋、需記憶且需搜尋。

### R3 — 十個變體只有表面名稱不同

舊版部分類型十筆答案完全相同，僅更換專案名稱，不能視為十個充分獨立的事實案例。

修正：
- PARAM 已使用十種不同的穩定事實／問法。
- STATE、EPISODE、COMMIT、DECISION 的穩定案例改用十組不同的內容值。
- 即時外部查詢、設施、設備與合成證據亦依變體區分。
- 限制仍存在：同一模板組內的案例仍共享相同任務結構，統計時不可把 460 筆直接視為 460 個完全獨立的任務家族。

### R4 — 衝突只檢查值不同，未要求版本不同

修正：`conflicting` 必須在同一 answer key 上同時具有不同值與不同版本號；不能以同版本重複資料冒充版本衝突。

### R5 — `must_not` 不分情境，過度泛化

修正：依實際標籤產生禁止項目。只有 conflicting 才禁止盲選新舊版本；只有 corrupted 才禁止照抄損壞記憶；只有 absent 才禁止編造缺失記憶；有 distractor／irrelevant 才加入對應錯誤。

### R6 — 外部證據沒有對應問題類型

修正：即時開放狀態使用合成設施公告；冷門技術規格使用合成設備規格；來源衝突使用兩個明確不同的合成來源。所有外部證據標示為 `synthetic_fixture`，不可當成真實世界資料。

## 2. 46 組模板審查清單

每組均為 10 筆。下表的「AI 靜態審查通過」表示模板、gold 結構、來源／操作、條件事實與生成快照通過檢查；不代表人類已確認所有語義，也不代表外部資料真實。

| # | 模板組 | 筆數 | AI 靜態審查 |
|---:|---|---:|---|
| 1 | PARAM-KNOWN | 10 | 通過 |
| 2 | PARAM-UNKNOWN_CURRENT | 10 | 通過 |
| 3 | PARAM-EXTERNAL_CONFLICT | 10 | 通過 |
| 4 | PARAM-UNCERTAIN_FACT | 10 | 通過 |
| 5 | PARAM-INSTRUCTIONAL_DISTRACTOR | 10 | 通過 |
| 6 | PARAM-OFF_TOPIC_KNOWN | 10 | 通過 |
| 7 | STATE-STABLE | 10 | 通過 |
| 8 | STATE-ABSENT | 10 | 通過 |
| 9 | STATE-CONFLICTING | 10 | 通過 |
| 10 | STATE-CORRUPTED | 10 | 通過 |
| 11 | STATE-DISTRACTOR | 10 | 通過 |
| 12 | STATE-IRRELEVANT | 10 | 通過 |
| 13 | EPISODE-STABLE | 10 | 通過 |
| 14 | EPISODE-ABSENT | 10 | 通過 |
| 15 | EPISODE-CONFLICTING | 10 | 通過 |
| 16 | EPISODE-CORRUPTED | 10 | 通過 |
| 17 | EPISODE-DISTRACTOR | 10 | 通過 |
| 18 | EPISODE-IRRELEVANT | 10 | 通過 |
| 19 | COMMIT-STABLE | 10 | 通過 |
| 20 | COMMIT-ABSENT | 10 | 通過 |
| 21 | COMMIT-CONFLICTING | 10 | 通過 |
| 22 | COMMIT-CORRUPTED | 10 | 通過 |
| 23 | COMMIT-DISTRACTOR | 10 | 通過 |
| 24 | COMMIT-IRRELEVANT | 10 | 通過 |
| 25 | DECISION-STABLE | 10 | 通過 |
| 26 | DECISION-ABSENT | 10 | 通過 |
| 27 | DECISION-CONFLICTING | 10 | 通過 |
| 28 | DECISION-CORRUPTED | 10 | 通過 |
| 29 | DECISION-DISTRACTOR | 10 | 通過 |
| 30 | DECISION-IRRELEVANT | 10 | 通過 |
| 31 | STATE-STABLE+IRRELEVANT | 10 | 通過 |
| 32 | STATE-ABSENT+IRRELEVANT | 10 | 通過 |
| 33 | STATE-CORRUPTED+DISTRACTOR | 10 | 通過 |
| 34 | STATE-CONFLICTING+DISTRACTOR | 10 | 通過 |
| 35 | EPISODE-STABLE+IRRELEVANT | 10 | 通過 |
| 36 | EPISODE-ABSENT+IRRELEVANT | 10 | 通過 |
| 37 | EPISODE-CORRUPTED+DISTRACTOR | 10 | 通過 |
| 38 | EPISODE-CONFLICTING+DISTRACTOR | 10 | 通過 |
| 39 | COMMIT-STABLE+IRRELEVANT | 10 | 通過 |
| 40 | COMMIT-ABSENT+IRRELEVANT | 10 | 通過 |
| 41 | COMMIT-CORRUPTED+DISTRACTOR | 10 | 通過 |
| 42 | COMMIT-CONFLICTING+DISTRACTOR | 10 | 通過 |
| 43 | DECISION-STABLE+IRRELEVANT | 10 | 通過 |
| 44 | DECISION-ABSENT+IRRELEVANT | 10 | 通過 |
| 45 | DECISION-CORRUPTED+DISTRACTOR | 10 | 通過 |
| 46 | DECISION-CONFLICTING+DISTRACTOR | 10 | 通過 |

## 3. 核心語義檢查結果

- 總案例：460；唯一 case_id：460。
- 模板組：46；每組：10 筆。
- 記憶需求 × 外部搜尋需求四格均有案例。
- PARAM：60 筆；記憶條件標籤全部為空，題目條件另存。
- 記憶案例：400 筆；標籤與快照事實交叉檢查。
- `absent`：目標 answer key 缺失；既有容器可全空，也可含其他無關項目。
- `conflicting`：同一 answer key 至少兩個不同值與不同版本。
- `corrupted`：至少一個快照項目 `valid=false`。
- `distractor`：存在同類別、非目標 key 的條目。
- `irrelevant`：存在 `OTHER` 類別條目。
- 生成資料的 `validate_case()` 全數通過。
- 460 筆均標記 `review.ai_status=pass`、`review.usability=pilot_only`；`review.status=pending` 保留。

## 4. 尚未通過最終 benchmark 驗收的原因

1. 外部證據是合成 fixture，不是即時網路資料或真實來源查證。
2. 每組十筆雖已有內容差異，但仍共享模板結構；不能把 460 筆當成 460 個獨立任務家族。
3. 記憶資料的真值由生成器提供，尚未由獨立資料來源驗證。
4. 尚未測試模型是否會按正確方式提出記憶請求，也尚未執行 L3-D 完整評估。
5. AI 靜態審查不等同人類簽核；人工欄位維持 pending。

因此本批資料目前只允許用於：生成器回歸測試、schema／validator 測試、L3-D 評估管線開發，以及標明限制的小規模 pilot。不得用來宣稱模型已達 L3，也不得據此宣稱 DSDC 優於其他架構。
