# 外部 Mainspace 架構評析：核對、誤報排除與文件處置

**日期：** 2026-12-08  
**性質：** 外部評析靜態核對與設計 disposition；不是實作驗收，不改變目前全域 NEXT。  
**來源：** 使用者提供的外部代理評析與後續對話。  
**核對基線：** 本機目前工作樹；外部代理 clone、測試環境、分支與統計數字不視為本機工作樹的直接證據。

## 1. 結論摘要

最有價值的主線是：Mainspace 的長期差異化可能不是「AI 專用」，而是**可追溯的狀態權威**——狀態有明確 owner、identity、generation、revision、provenance；變更有 ChangeSet／驗證／發布邊界；決策有可追溯記錄。AI 與人類應操作同一份權威狀態，使用不同預設工作流，而非維護兩份同步資料。

這與 DESIGN.md 的 AI 確定性邊界、Graph Text 的同一份 Graph／不同工作流原則相容。但目前證據只足以支持「值得成為跨域架構主線」，不足以宣稱它已是完整、統一或已驗證的跨域模型。

本紀錄不批准：改成 AI-only／AI-native OS；重排全域執行順序；撤銷或降級已接受的 W4.13；抽取或遷移所有版本欄位；引用外部測試數字作本機驗收；啟動 CI、Graph Text、跨域原語或硬體實作。

## 2. 本機核對事實

### 2.1 已確認

1. Repo 根目錄沒有 .github/，亦未見其他 CI workflow；自動化驗證確有缺口。
2. PROJECT_STATUS.md 約 191,861 bytes、640 行。外部評析所稱 168 KB 不是本機精確數字，但狀態摘要過重的方向成立。
3. MAINSPACE_MASTER_EXECUTION_PLAN.md 明定自己是唯一全域排序權威，PROJECT_STATUS.md 只應是簡短摘要與證據索引；但主計畫後段也累積大量逐次進度敘述，應檢討歷史紀錄與現行狀態的分工。
4. 本機 runtime/ 有 149 個 Python 檔，與外部代理統計的 148 個不同。外部 clone 與本機工作樹可能有版本差異，外部行數／詞頻不能直接當成本機基線。
5. 已存在 OwnerRevisionStamp(owner_id, generation, revision)，目前定義在 runtime/input_contracts.py，並被 Input adapter／Scene 等使用。它證明已有局部共用基元，但其所在位置與依賴方向尚不足以證明它是全系統中立基礎契約。
6. docs/GRAPH_TEXT_ARCHITECTURE.md 明確寫出 AI 與人類操作同一份 Graph Text；差別在介面與預設工作流。Graph Text 仍是 PROPOSAL / DESIGN BASELINE，schema 尚未凍結、尚未實作。
7. plans/MAINSPACE_GRAPH_TEXT_PLAN.md 已把工作拆成 W3.12 schema/runtime/read-write contracts、W4.18 Human Workbench、W5.11 Unified AI adapter，並明定子計畫不得改變全域 NEXT。
8. W4.13 已在本機主計畫標為 ACCEPTED，範圍限定於 bounded in-process synthetic Input/Scene/Router；F-01–F-04 已完成，244 個明確列舉測試通過。這不是實體裝置／OS input loop／driver 驗收，但也不是未完成或應撤銷的工作。
9. 現行全域 NEXT 候選是 W4.14-A1 fake Audio engine，尚待授權。W4.14-A0 靜態審查已完成。外部評析不能自動覆蓋此排序。
10. 專案已有 examples/engineering_calculator/ 等程式樣本；「完全沒有應用程式」過度概括。更精確的缺口是尚無足夠證據證明大型、第三方、真實工作負載已完成端到端相容性驗證。

### 2.2 尚未核實，不得當成事實

- 外部代理所稱 26 個檔案同時使用多種版本詞彙、各詞出現次數、runtime 行數與完整測試數字，未在本紀錄重新全量重算。
- OwnerRevisionStamp 是否可成為全域基元、是否有其他中立 stamp／revision／generation 型別，需先做 import/call/data/lifecycle 靜態盤點。
- L4 Guest 內部資料能否被語意分層治理，須依 Guest FS、host mount、共享資料、guest agent 與資源帳本逐項核對。
- I24 的具體強制機制（device broker、fd mediation、namespace／LSM／cgroup 等）需要威脅模型與 Linux 上游研究；不能直接斷言必須自行實作 ioctl 攔截或 mini-hypervisor。

## 3. 評析分類與處置

### A. 採納為架構方向

**A1 — 可追溯的狀態權威**

跨域共同關注點包括權威 owner、物件／owner identity、generation、revision、provenance、變更／決策紀錄、撤銷／失效邊界。共同點是「可驗證的狀態沿革」，不是所有 domain 都必須共用同一個大型資料結構。

後續先建立 STATE_CONTRACT_EXTRACTION_SCOPE 靜態盤點，分類：
- 真正跨域一致的 identity／owner stamp；
- revision、source_revision、sequence、epoch、cursor、fence 等不同語義；
- domain-specific generation（owner instance、device、stream、target object）；
- provenance、decision record 與 ChangeSet 的不同責任。

抽取原則：
1. 先證明語義等價，再抽共同型別；名稱相似不等於生命週期相同。
2. 中立基礎層不得反向 import Input、Spatial、Window、ResMgr、Graph 等 domain。
3. domain-specific refs、序列、fence、交易與生命週期仍由各自 owner 保有。
4. 先保留 legacy 入口／相容 adapter，逐域遷移；不做全 repo 一次性改名。
5. 以跨域契約測試證明 exact identity、stale generation、revision freshness、provenance 與 replay 行為，不以欄位同名作成功標準。

**A2 — 人類與 Agent 共用同一份狀態**

採納 Graph Text 已有方向：同一份 canonical state、不同工作流與投影；AI 變更先形成 ChangeSet，經 deterministic validation、revision check、conflict detection 與原子發布。這是互動／資料層原則，不是將 AI 放入 OS 確定性執行路徑。

**A3 — miss／語意未知要能保守處理並可測量**

相容性契約不能只記錄命中／未命中。至少應研究並量測：
- 明確命中且語義已驗證；
- 明確 miss；
- 語義未知／證據不足；
- 表面命中但可能存在未建模隱含行為（wrong-but-looks-hit）；
- 保守退化至 L4／拒絕執行。

未知或不確定不可偽裝成 hit；遇到未建模語義時，應有明確保守路徑。未來以固定版本的真實應用 corpus 量測各類比例、退化原因與回歸，不以契約表大小代替覆蓋率。這應排入相容性／W6 研究，不插入當前 W4.14 實作白名單。

**A4 — 觀測契約需與決策語義分開**

I5（核心只提供 mechanism）與 I13（意圖＋觀測）之間值得正式說清楚：核心／平台可提供有界、可追溯、具 freshness／coverage 的觀測資料；Mainspace policy owner 解釋資料並作語義決策。觀測提供者不應替代 Mainspace 決定資料是否可丟棄、是否可再生或屬於誰。是否需要獨立觀測契約，待 W2／W6 上游研究與現有 ResMgr contract 盤點後決定。

**A5 — 資源治理需有 Guest 邊界矩陣**

明確區分：
- Mainspace 原生 owner 可完整治理的資源；
- Guest 外部、由 Mainspace 管理的 mount／save／cache／quota；
- Guest 內部檔案系統，若沒有可信 guest agent／明確協定，Mainspace 只能做外層計量或不可見；
- 受限 ambient authority 的殘餘映像與 L4 Guest。

不得宣稱對 Guest 內部資料具有完整語意治理，除非有對應權威資料與一致性協定。

### B. 修正後採納／不能照原文推論

**B1 — I1 與 I18 的張力**

外部評析把「權威狀態在 Mainspace」與「顯示／輸入不進 Mainspace 熱路徑」視為結構互斥，證據不足。必須區分：
- canonical authority：誰能發布／撤銷狀態；
- hot-path execution owner：誰在低延遲路徑持有即時狀態並執行操作；
- projection/cache：是否存在副本、可否寫入、如何更新；
- revocation/fencing：authority 如何讓熱路徑狀態失效。

只有在現有設計要求同一個同步呼叫同時滿足互斥責任時，才是實際矛盾。不可未審先引入第二份權威狀態或一律複製狀態。

**B2 — Wine／上游重用不是「重寫或價值歸零」二選一**

應分離語義權威與機制／實作重用：Mainspace 可重用成熟上游元件或 HLE 庫存，但需經受控 adapter、版本鎖定、來源／license provenance、明確行為差異與 conformance tests；Mainspace 自己的 policy、資源語義與 gate contract 仍由單一權威擁有。

**B3 — I24 不等於必須自寫 ioctl 攔截器或 mini-hypervisor**

I24 是能力取得與 ambient authority 邊界。具體強制方式需比較 Linux 現有隔離與授權機制、broker、fd passing、namespace／LSM／cgroup 等方案；除非研究證明不足，不應先認定要走 gVisor 式完整 syscall interception。

**B4 — Input 不應因外部評析而降為最後一格**

W4.13 bounded software pipeline 已完成並接受；其產物是其他 Presentation 子系統可依賴的明確契約與測試基線。外部評析沒有證明已完成工作應撤銷，也沒有證明後續 Input 工作必須全面停擺。尚未驗證的真實相容性風險留在 W6／真實 backend gate，不反向抹除 W4.13 軟體成果。全域排序仍由唯一主計畫決定。

**B5 — 容量面公式是設計契約，不是單靠代數即可證明的寫入保證**

design/04-resources.md 將 PO_RESERVE 通過後必須能完成寫入列為「可承諾」要求；A = C − U − R − P 與不計入 X 的設計提供保守容量模型。但公式本身不等於實作已保證：仍須驗證所有寫入入口都先取得同一權威 reservation、P 的生命週期與取消／失敗回滾正確、backend 不會被未受管外部寫入改變，以及實際落地容量與帳本一致。外部評析把設計性質直接表述成已保證結果，應降回待實作／待驗收條件。

### C. 修正「AI 專用」的層次：設計共用、使用形態可能 AI 主導

使用者補充：「AI 專用」不是指設計上只允許 AI 使用，而是推測人們可能因既有作業系統習慣與使用方式差異，不願直接使用 Mainspace，反而把它當成與 AI 溝通的界面；AI 再經由 Mainspace 操作底層系統。於是它可能在**社會採用／實際使用形態**上成為 AI 主導的系統入口，儘管**架構與資料契約**仍由人類和 AI 共用。

這個假設不應當作已發生的市場事實，但值得納入產品與架構設計：
- 不把 Mainspace 設計成 AI-only，也不要求人類直接操作所有底層機制。
- 保留人類可直接使用的原生工作介面，同時提供自然語言／Agent 委派入口。
- AI 透過與人類相同的 canonical state、權限、ChangeSet、驗證與發布契約操作；不得建立一套繞過人類契約的 AI 私有權威。
- 允許使用者把 AI 當作主要日常入口，但需確保可檢視、可中止、可追溯、可接管，且不因委派而隱藏系統狀態。
- 後續以實際採用研究驗證人類直接操作比例、AI 委派比例、任務完成率、理解／接管能力與錯誤恢復，而不是預先把「AI 專用」寫成產品定位。

這與 A2「人類與 Agent 共用同一份狀態」相容；差別是補上**入口／工作流採用層**，不能只討論資料層共用。

### D. 誤報、過度概括或不作為本機事實

1. **「AI 寫程式」與 I20 衝突：誤報。** I20 約束產品 runtime 中 AI 是否進入 syscall、安全、容量等確定性執行路徑；AI 作為開發工具產生程式碼，經同一套測試／審查驗證，是不同層次。
2. **「Mainspace 在設計上必須是 AI-only」：不採納。** 這與使用者補充的實際意思不同；設計應共用，實際入口可能由 AI 主導。
3. **「沒有任何應用程式」：過度概括。** repo 有 Engineering Calculator 等程式樣本；正確缺口是缺少大型第三方真實應用 corpus 的端到端驗證。
4. **外部代理跑出的 2213 passed／18 failed、2377 passed／1 failed 等數字：不作本機驗收證據。** 執行環境、檔案版本、依賴安裝與測試邊界不同；本專案禁止未篩選全測試命令及 tests/l5。
5. **外部 clone 的 commit 數、行數、詞頻與檔案數：只可作外部快照觀察。** 本機 runtime Python 檔數已是 149，與其 148 不同；需重新盤點才能形成基線。
6. **「重用 Wine 就使差異化歸零」：錯誤二分法。** 重用機制不必交出語義權威。
7. **「I1/I18 必然互斥」「I24 必須自寫 ioctl broker」「Guest 內部一定無法治理」：尚未證明。** 分別列入架構邊界、威脅模型與 Guest 資源矩陣研究，不得寫成既定缺陷。
8. **「211 個 commit 帶 Codebuff co-author，因此開發流程 100% 由 AI 代理驅動」：推論過度。** co-author metadata 能證明部分提交有該署名，不能單獨證明全部程式碼由 AI 產生、每個變更都由代理主導，或人類審查比例。

## 4. 應修改／新增的文件位置

| 文件 | 處置 | 要寫入的內容 |
|---|---|---|
| DESIGN.md | 後續修訂提案，非本輪直接改定位 | 加入「可追溯狀態權威」作跨域設計主線；說明 AI／人類共用 canonical state，AI 不因此進入確定性執行路徑 |
| design/15-risks.md | 後續增補 | wrong-but-looks-hit、保守退化率、Guest 資源治理邊界、觀測契約、跨域狀態版本語義分裂 |
| docs/GRAPH_TEXT_ARCHITECTURE.md | 本輪補充採用形態假設；跨域原語仍待 A0 | 加入人類直接使用與 AI 委派雙入口；保留共用 canonical state 與相同驗證契約 |
| plans/MAINSPACE_GRAPH_TEXT_PLAN.md | 後續調整依賴欄 | W3.12 GT0 前置已接受的 state-contract inventory／抽取決策；不提前開始 W4.18／W5.11 |
| 新增 docs/STATE_CONTRACT_EXTRACTION_SCOPE.md | 建議建立，先做靜態審查 | 全域 owner／identity／generation／revision／sequence／fence／provenance inventory、語義分類、import direction、候選中立基元、legacy 相容策略與驗收矩陣 |
| docs/SPATIAL_OWNER_CONTRACT_EXTRACTION_SCOPE.md | 不直接改既有空間契約 | 作已驗證先例參考；不可把 Spatial 專用欄位直接升格成全域欄位 |
| docs/INPUT_PIPELINE_INTEGRATION_SCOPE.md | 保留 W4.13 已接受結論 | 未來共用原語抽取時增列相容性／遷移說明，不回頭擴大 W4.13 |
| design/04-resources.md、design/09-contract.md | 後續專項修訂 | 前者加入 Guest 治理矩陣與觀測資料來源；後者加入語義未知／wrong-hit／保守退化與 corpus 指標 |
| plans/MAINSPACE_HARDWARE_DRIVER_RESEARCH_PLAN.md | 未來 W6.1-R3 等研究時更新 | Audio／device broker／觀測介面依官方上游資料與依賴證據核實 |
| plans/MAINSPACE_MASTER_EXECUTION_PLAN.md | 本輪只登錄 disposition | 不改全域 NEXT；將跨域 state-contract inventory 列為未排程候選 |
| PROJECT_STATUS.md | 治理性精簡提案 | 收斂為現況快照、全域 NEXT、成熟度邊界、權威連結；詳細歷史移回既有 records |
| records/README.md | 本輪更新索引 | 登錄本核對紀錄 |

## 5. 建議後續工作包（未排程、未授權）

**候選：STATE-CONTRACT-A0 — 全域狀態契約靜態盤點**

目的：回答哪些欄位真正同義、哪些只是同名／近似名、哪些是 domain-specific，不實作、不遷移。

建議步驟：
1. 列舉 runtime/docs/plans 中 owner、identity、instance、generation、revision、source_revision、sequence、epoch、cursor、fence、receipt、provenance、decision record。
2. 對每一項記錄 canonical owner、scope、建立者、單調性、失效條件、可否重用、跨程序持久性、相容性入口與消費者。
3. 對照 OwnerRevisionStamp、Spatial owner contract、Input/2、WindowManager、ResMgr、Graph/CAS、Unified AI；不以名稱推定可合併。
4. 產出語義分類、候選中立 leaf module、禁止抽取清單、import DAG、legacy adapter 策略與測試矩陣。
5. 靜態盤點完成後，才提出 A1 shared primitive contract；A2 先挑一個低風險 consumer 遷移，不批次改 26 個檔案。
6. Graph Text 作後續 consumer／真實 corpus 驗證入口，但須先滿足 W2 CAS/storage 與 W3.12 schema/read-write dependencies。

**排序建議：** 不覆蓋現行 W4.14-A1 全域 NEXT 候選。可先保留候選，於 W4.14-A1 完成或主計畫下一次整體依賴審查時，評估是否插入 W3.12 GT0 前置。若要提前，需比較其對 W4.14、W1.13、W2/W3 依賴的影響，並更新唯一主計畫。

## 6. CI 與狀態文件治理建議

### CI

先做 W0.2 靜態 scope review，再建立最小安全 CI：
- 明確列舉可在一般 runner 執行的測試白名單；不得直接以 pytest 全 repo 或只加 --ignore=tests/l5 代替風險盤點。
- py_compile／import smoke 依安全模組清單執行。
- Markdown 相對連結檢查先限定文件樹與允許的外部連結格式。
- 禁止 CI 自動執行 L5、namespace、kernel、device、VM、hardware 或未分類 subprocess 測試。
- mutation testing 作後續獨立 gate：先選定關鍵不變式與可重現 mutation，證明測試會失敗，再決定是否納入必跑 CI。

### 狀態文件

PROJECT_STATUS.md 應縮成短快照，不是第二本工作日誌。主計畫保留唯一排序與狀態表；每個工作包的細節、命令與結果保留在 records。主計畫後段目前累積的逐次測試敘述，也應在核對每段已有對應 record 後，逐步轉成 record 引用，避免一次刪除造成證據遺失。

## 7. 本輪變更與非變更

本輪建立外部評析核對紀錄與 STATE-CONTRACT-A0 靜態盤點範圍提案，並補充 Graph Text 的「設計共用、實際使用可能 AI 主導」採用形態假設；A0 仍未排程、未授權。沒有 Runtime、測試、Graph Text schema、Audio 或硬體程式變更；沒有執行全 repo pytest；沒有觸碰 tests/l5；沒有 commit／push。

**最終判斷：** 外部評析最值得留下的是「可追溯狀態權威」與「以真實 corpus 衡量保守退化」兩條主線。其餘建議必須拆成可驗證的責任邊界與依賴工作包，不可把外部推論直接升格為 Mainspace 已確認的設計缺陷。
