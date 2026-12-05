# 公開發布前稽核紀錄（2026-12-05）

## 範圍與方法

- 檢查目標：Mainspace Repository 的公開預覽準備度。
- 檢查項目：Git 工作目錄、追蹤/未追蹤檔案、忽略規則、檔名風險、常見憑證指紋、個人化本機路徑、文件相對連結、版本資訊與 GitHub Repository metadata。
- 本次未執行：全量測試、Guest、核心隔離、裝置探測、硬體測試、公開可見性切換。
- 憑證掃描是有限的 pattern scan，不是完整 secret scanner；環境未安裝 gitleaks、trufflehog 或 detect-secrets。

## 結果

### 通過項目

- README 定位為 Design Preview，並明確說明不是可安裝或日常使用的完整 OS。
- README 的版本 0.1.0 與 pyproject.toml 的專案版本一致。
- 文件入口已分為 design、docs、plans、research、records。
- 六份主要 README/索引文件的相對連結檢查無失效連結。
- git diff --check 通過。
- 常見 API key/private key/token pattern scan 未發現命中；此結果不等於完整憑證掃描。
- 檔案路徑掃描未發現被追蹤的 .env、私鑰檔或資料庫檔名。
- .runtime-state/、.freebuff/、Python cache 等本機狀態由 ignore 規則排除。
- runtime/wine.py 已移除固定的個人家目錄與掛載磁碟路徑，停止遞迴掃描 /home、/media；改為檢查常見安裝位置與 DXVK_DIR。
- GitHub 遠端 master 的 59 個可達提交已重寫；所有可達提交的歷史掃描均未再發現 /home/cxuo/、/media/cxuo/ 或該掛載磁碟識別字。
- 常見憑證指紋掃描涵蓋全部 59 個可達提交，未發現命中。
- GitHub 遠端 refs 檢查僅列出 master，未發現 tags。
- pyproject.toml 宣告 Python >=3.11，未宣告第三方 runtime dependency；目前程式 imports 以 Python 標準函式庫為主，pytest 為測試工具。
- 目前 tracked inventory 以 Python 與 Markdown 為主（192 個 .py、71 個 .md），另有單一 TOML、HTML、C 與 gitignore 檔；未發現 assets/fonts/images/audio/vendor/third_party 目錄。
- 初次稽核時未發現 LICENSE/COPYING/NOTICE 檔或程式檔中的 SPDX/copyright 授權標頭；後續已依專案權利人決定新增根目錄 Apache License 2.0。
- design/12-components.md 對 Linux、QEMU、Wine、ext4、dm-cache、zram 等列出的授權，是架構參考元件資訊；目前未因此將這些第三方實作原始碼或素材納入 Repository。仍需人工確認文件引用、程式來源與未來素材 provenance。

### 已完成的歷史清理

- 原 master：9962872ca6020965a137a8445eed4ae7ca5da43a。
- 改寫後 master：ffda0cfd1ba3f0c7772fa2679a4c2a1721f23114。
- 提交數量維持 59；提交內容與父子歷史重新計算，因此 commit SHA 改變。
- 清理內容：Unified-AI-Project 本機 checkout 路徑、Wine/DXVK 個人安裝路徑與掛載磁碟識別字。
- GitHub master 已以 force-with-lease 更新，並再次透過遠端 ref 查詢確認新 SHA。
- 原始 Repository（含 .git 與工作目錄）已在改寫前建立壓縮備份，SHA-256：1215385422f9f94c5d83c50170d592aff1dc90741450893c2adb4c6333843b9a。
- 備份時有一個執行期 Unix socket 無法封存；它是暫態 socket，不是版本內容。其餘 Repository 工作目錄與 Git metadata 均納入備份。
- 本機 master 已同步至新 SHA，reflog 已過期清理並執行 Git GC；工作目錄未提交修改保留。
- 改寫工具使用 git filter-branch（環境未安裝 git-filter-repo）；改寫前已備份，並逐一掃描 master 可達提交。

歷史改寫只保證目前 GitHub master 可達歷史的檢查結果。既有 Fork、外部 Clone、Pull Request refs、快取頁面或 GitHub 尚未回收的不可達物件，可能仍保存舊 commit；不能宣稱所有外部副本已被清除。

### 目前仍阻擋切換 Public 的問題

1. **授權條款已選定，但仍需完成來源盤點。** 根目錄已加入 Apache License 2.0，適用範圍為本專案原創程式碼與文件；第三方程式、字型、圖像、音效及其他素材不因該檔案存在而自動取得相同授權。
2. **目前仍有大量未提交變更。** 工作目錄同時包含程式、測試、文件與新架構規格。發布前需完成變更審閱、選擇性提交與回歸驗證，不能只提交 README。
3. **測試範圍有歷史安全邊界事故。** records/TEST_BOUNDARY_DEVIATION_2026-12-05.md 已保留事故事實。公開時必須保留精確描述，不可將 mock 測試宣稱為核心隔離驗證。日用主機禁止執行 tests/l5/。
4. **尚未安裝完整 secret scanner。** 本次只做有限 pattern scan；正式公開前建議在獨立、受控環境對工作樹與完整 Git 歷史執行專用掃描器，並人工複核。
5. **第三方來源與素材授權尚未完成逐項審查。** 特別是設計參考、程式碼來源、字型、圖像、音效與其他未來資產；不得因檔案存在就推定授權允許再散布。

## Repository 狀態

- GitHub Repository：catcatAI/Mainspace-0.0.1
- 遠端可見性：本次讀取時仍為 Private。
- 遠端 master 已改寫並驗證為 ffda0cfd1ba3f0c7772fa2679a4c2a1721f23114。
- 本次未變更 Repository 可見性。
- 本次沒有提交工作目錄的未提交修改。

## 結論

Git 歷史中的已知本機絕對路徑問題已處理，Apache License 2.0 也已加入工作目錄；但 **Repository 尚未達到可直接切換為 Public 的條件**。下一步完成第三方來源/素材盤點、完整 secret scan、工作目錄整合驗收，再進行最終發布審核。

## 授權決策更新

- 專案權利人已同意採用 Apache License 2.0。
- 根目錄 `LICENSE` 已加入 Apache 官方完整條文。
- README 已說明授權範圍與第三方素材例外。
- 本次尚未提交或推送授權變更；遠端 Repository 仍維持 Private。
