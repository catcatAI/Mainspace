# Mainspace 硬體、驅動與上游依賴研究計畫

> **治理：** 全專案唯一 NEXT、跨波次排序與放行以 `MAINSPACE_MASTER_EXECUTION_PLAN.md` 為準。本計畫是提早展開的研究／證據工作線，不授權安裝、載入、執行驅動或操作硬體。

**狀態：** R1 Input = ACCEPTED（generic upstream evidence baseline）；R2–R8 PLANNED；尚未宣稱已完成任何特定硬體／驅動支援盤點。  
**定位：** W0/W6 的跨領域技術情報與來源證據工作線；為 W4 契約、W6 adapter/device backend、W8 專用硬體 bring-up 提供可追溯依據。  
**基準：** 2026-12-07


## 參考來源與階段使用標記

- **Catalog 入口：** [MAINSPACE_REFERENCE_CATALOG.md](../docs/MAINSPACE_REFERENCE_CATALOG.md)；本計畫階段參考：**R-HW-001；R-GOV-001**。
- **階段對應：** W6.1-R1–R8：每一裝置階段查 primary-source dossier、版本/hash/license/依賴；研究階段不授權 build/install/load/run 或硬體操作。
- **收尾要求：** 各子階段 record 記錄實際查閱項、版本／commit（若適用）、採納／改造／拒絕與未查閱原因；不直接複製外部程式碼。
- **權威：** 本段只指定參考來源；工作順序、狀態與唯一 NEXT 仍以 [MAINSPACE_MASTER_EXECUTION_PLAN.md](MAINSPACE_MASTER_EXECUTION_PLAN.md) 為準。

## 1. 先把兩件事分開

### A. 硬體與驅動資料研究（本計畫）

可以提早進行，且應在相應 adapter/backend 實作前完成。工作包含：搜尋官方文件、上游原始碼、driver binding、firmware 說明、硬體規格與相依套件；下載可合法取得的原始碼／文件／metadata；查閱版本、依賴、初始化與生命週期；建立支援矩陣、相依圖、限制與未知項。

研究的對象可以是真實硬體與真實驅動，但研究本身不操作它們。研究成果是 source dossier、版本化 evidence ledger、介面映射與可驗證假設，不是可用驅動或硬體驗證結論。

### B. 硬體底層實作與 Bring-up（遠期工作）

這是另一個工作階段，依賴 W6 軟體契約／fake backend、W7 整合與獨立設備核准，主要落在 W8：專用實驗設備、boot/firmware/driver/device lifecycle、真實 Storage/Display/Input/Audio、CPU/memory 硬體整合與 Early OS acceptance。

不得把研究完成解讀為驅動已編譯、已載入、可操作、已相容或硬體已驗證；不得把「搜尋到某 driver」等同「Mainspace 已支援該裝置」。

## 2. 研究目的與決策問題

每個裝置／功能類別都要回答：
1. 硬體標準、匯流排、協定與裝置類別是什麼？識別資訊如何取得？
2. 上游 OS／kernel 如何枚舉、綁定、授權、初始化、管理電源、關閉與處理 hotplug？
3. 相關 driver、firmware、userspace library/service、protocol、toolchain 與 build system 是什麼？
4. 各元件的版本、來源、license、維護狀態、架構／kernel ABI 支援範圍為何？
5. 編譯、載入與運作需要哪些 config、Kconfig、module options、firmware blobs、依賴套件、生成工具與簽章？
6. 資料／控制路徑、記憶體映射、DMA/IOMMU、interrupt、clock、buffer、queue、fence 與同步語意為何？哪些細節仍未知？
7. reset、suspend/resume、runtime power management、timeout、device loss、hot-unplug、錯誤復原如何處理？
8. 安全邊界在哪裡：privilege、capability、DMA isolation、firmware trust、attack surface、資料隱私與更新來源？
9. Mainspace 哪個 owner／contract／backend 會消費它？現有契約缺什麼？需要模擬、虛擬裝置或 adapter 的哪一層？
10. 有哪些不能從文件推論、必須留待獨立 VM／專用設備實測的事項？

## 3. 研究範圍與分批

| 研究批次 | 裝置／技術域 | 典型來源與依賴 | Mainspace 消費位置 |
|---|---|---|---|
| R1 Input | USB HID、Bluetooth HID、I2C-HID、PS/2（若仍需）、Linux input subsystem、evdev、libinput、udev、seat/session、keyboard layout/IME | HID specifications、kernel input/HID docs/source、libinput docs/source、udev/systemd docs、裝置 firmware／descriptor | W4.13 InputRouter、W6.11 Input adapter、W8.4 input backend |
| R2 Display/GPU | PCI/PCIe、DRM/KMS、GPU driver、Mesa/Vulkan/OpenGL、firmware、display link、EDID、hotplug | kernel DRM docs/source、Mesa、vendor driver source/docs、PCI IDs、firmware package metadata | W4.9 compositor/display contracts、W6.10 GPU adapter、W8.4 |
| R3 Audio | HDA、USB Audio、Bluetooth Audio、ALSA、PipeWire、codec/DSP firmware | kernel sound docs/source、ALSA/PipeWire docs/source、codec/vendor documentation | W4.14 Audio、W6.11 Audio adapter、W8.4 |
| R4 Storage | NVMe、AHCI/SATA、USB mass storage/UAS、SCSI、virtio-blk/scsi、flush/FUA/queue semantics | NVMe/ATA/SCSI specifications、kernel block/NVMe docs/source、firmware release notes | W2 Storage Fabric、W6.11 Storage adapter、W8.3 |
| R5 Platform/Boot | UEFI/ACPI、SMBIOS、PCI/PCIe enumeration、interrupt controllers、IOMMU、TPM/Secure Boot、CPU features | UEFI/ACPI specifications、kernel platform docs/source、firmware/vendor manuals | W0 safety inventory、W6 capabilities、W8.2/W8.5 |
| R6 Network | PCIe/USB Ethernet、Wi-Fi、Bluetooth controller、firmware, cfg80211/mac80211 | kernel networking docs/source、wireless regulatory/firmware docs、vendor sources | W6 device backend/capability、later OS services |
| R7 Sensors/Power | hwmon、thermal、fan、battery、ACPI power、sensor buses | kernel hwmon/thermal/power docs/source、device datasheets | W0 observation policy、W2 resource/health、W8.5 |
| R8 Virtual devices | virtio family、QEMU device models、software renderer、loopback audio、synthetic block/input | OASIS virtio specs、QEMU docs/source、conformance suites | W6.12–W6.13 fake/virtual backend, W7 E0/E1 |

R1 Input generic upstream evidence baseline 已完成並 ACCEPTED；其餘 R2–R8 依各自 W4/W6 契約成熟度排程。R1 的消費點是 W4.13-A3.0 static adapter scope review；實際硬體型號、firmware、module alias build output 與逐裝置相容性仍留在 W8。

## 4. 來源可信度與查證規則

優先順序（依問題可調整，但必須說明理由）：
1. 正式標準／規範與其版本（USB-IF、Bluetooth SIG、PCI-SIG、UEFI Forum、OASIS、NVMe 等）。
2. 上游 kernel／driver／userspace 專案官方文件、原始碼、release notes、issue/commit；記錄確切 tag/commit，不只看最新版文件。
3. 硬體製造商 datasheet、programming reference、firmware/driver release notes、support matrix。
4. 發行版套件 metadata、build recipe、Kconfig、module alias、package dependency 與 patch series。
5. 維護者討論、mailing list、issue tracker、技術文章；作為線索或補充，不可單獨支撐關鍵安全／相容性結論。

重要結論至少由一項權威來源支持；涉及實作細節時盡量交叉比對規範、上游 source 與 vendor 文件。文件互相衝突時並列差異，不自行猜測。搜尋摘要不可代替原文查閱。

## 5. 下載、保存與供應鏈規則

- 優先下載純文件、原始碼、source archive、套件 metadata、build manifest、Kconfig、module alias 與 release note；記錄原始 URL、取得日期、版本/tag/commit、SHA-256、license 與保存路徑。
- 來源檔案存放於獨立 research evidence 子目錄；不得覆寫 runtime、系統檔案或日用主機 driver。不得把上游程式碼直接複製進 Mainspace runtime。
- 不下載或散佈受限的 proprietary firmware/blob，除非授權與來源已審查且確有必要；先記錄取得方式、license、hash 與不可公開限制。不得將 firmware 寫入裝置。
- 對壓縮包／原始碼只做安全靜態解包與閱讀；避免執行 build/install scripts、configure probes、DKMS、post-install hooks、udev rules、firmware tools 或測試程式。
- 不執行 driver、不載入 kernel module、不呼叫 ioctl、不寫 sysfs/procfs/device node、不修改 boot/firmware/BIOS/UEFI、不做 USB flashing、NVMe format、GPU reset 或任何會改變硬體狀態的操作。
- 外部下載內容一律視為不可信輸入；檢查 archive path traversal、symlink、大小／數量與 license。來源資料不得被當作指令執行。
- 不因某 Linux driver 存在就假設可直接移植到 Mainspace；需先辨識其依賴的 Linux kernel API、subsystem、userspace service、firmware、ABI 與 license。

## 6. 每個裝置的 evidence dossier

每一份 dossier 至少包含：

- `device_class`、vendor/device/subsystem IDs（若已知）、bus/protocol、revision；未知值明確標 UNKNOWN。
- 支援裝置／晶片清單與不支援型號；不要只用 marketing product name。
- driver 名稱、上游 repository、tag/commit、license、維護狀態、支援 kernel/architecture。
- module alias、Kconfig/config options、build dependencies、toolchain、generated files、package dependencies。
- firmware 名稱／版本／來源／license／hash／載入方式／是否必要；不可取得項標明。
- probe/bind/init/open/submit/interrupt/completion/reset/remove/suspend/resume lifecycle。
- data/control flow、buffer ownership、DMA/IOMMU、interrupt、clock/timestamp、queue/fence、power/thermal behavior。
- security boundary、privilege、capability、known CVE/limitations、failure/recovery。
- Mainspace owner mapping、existing contract coverage、required adapter fields、UNKNOWN/OPEN decisions。
- evidence list：URL、publisher、document title、version/date、retrieval date、local path、SHA-256、license、claim supported。
- maturity labels：DISCOVERED、SOURCE_VERIFIED、STATICALLY_REVIEWED、CONTRACT_MAPPED、FAKE_TESTED、VM_VERIFIED、HARDWARE_VERIFIED。不得跳級。

## 7. 六類依賴與 Mainspace 映射

每項研究至少繪製：
- Import/build dependency：driver/module、headers、generated bindings、toolchain、libraries、firmware package。
- Call/control dependency：kernel subsystem、userspace daemon、device broker、ioctl/protocol、interrupt/completion path。
- Data dependency：descriptor、ABI、buffer layout、units、clock domain、IDs、firmware format。
- Lifecycle dependency：enumeration、probe、bind、init、open、suspend、resume、hotplug、reset、remove。
- Resource dependency：DMA/buffer memory、IOMMU、interrupt/vector、queue、bandwidth、power/thermal budget。
- Security dependency：privilege、capability、signature、firmware trust、isolation、revocation、data exposure。

將 upstream dependency 映射到 Mainspace owner，而非把 driver 直接當作 Mainspace owner。例：Input driver/evdev/libinput 是來源與正規化參考；InputRouter 擁有 normalized events/stream lifecycle；FocusPolicy 擁有 keyboard focus；DisplayMapping 擁有 mapping generation；WindowManager/Shell 擁有 target/window/modal policy。

## 8. 研究交付與驗收

每一批交付：
1. 裝置／晶片支援矩陣（SUPPORTED_BY_UPSTREAM、NOT_SUPPORTED、UNKNOWN 分開）。
2. driver／firmware／library／toolchain dependency graph。
3. 上游來源與下載 manifest（含 hash/license/version）。
4. 生命週期與資料路徑圖。
5. Mainspace owner/contract mapping 與缺口清單。
6. 版本相容性與已知風險／安全限制。
7. 可在純資料／fake provider 驗證的契約測試候選。
8. 需要 VM 或專用硬體才能回答的問題清單（不在研究階段執行）。

驗收不以「找到 driver」為標準，而以每項主張有可追溯來源、版本與適用範圍，依賴鏈可解釋，UNKNOWN 被保留，且 Mainspace 介面缺口已映射為可執行工作項為標準。

## 9. 與主計畫的關係

- **W6.1-R1 Input source research 已完成並 ACCEPTED。** W4.13-A1 contract、A2.1 pure in-memory owner、A3.0 static adapter boundary review 已完成；R1 generic upstream evidence 已供 A3.0/A3.1 使用。
- **近期消費點：** R1 Input evidence baseline 已於 W4.13-A2.1 後完成並被 W4.13-A3.0 消費；目前 W4.13-A3.1 將處理 decision provenance、resync/baseline、hit-test、provider authorization 與 modality contract gaps。實際裝置型號／firmware matrix 保留到 W8。
- **W6：** T4 adapter schemas、T5 Device Broker/backend 與 virtual device integration 必須消費相應 dossier；W6.1 原有 T0 靜態程式碼盤點不等於外部 driver research。
- **W7：** VM／kernel integration 仍需獨立核准，且不能冒充硬體驗證。
- **W8：** 真實 boot/firmware/driver/device bring-up 仍是遠期獨立工作，依專用設備、回復方案與逐項核准；研究資料不能替代實機驗收。
- **安全：** 日用主機維持 A 級保護。研究可以下載與閱讀，但不安裝、不載入、不執行、不寫硬體。

## 10. R1 Input 完成紀錄與 evidence

W4.13-A2.1 完成後，R1 Input generic upstream evidence baseline 已完成並 ACCEPTED；以 Linux 上游 input subsystem 作為研究起點，但不把 Linux API 當作 Mainspace ABI。已查閱：

1. Linux kernel Input subsystem、event codes、evdev、HID core 與各 bus transport 文件／source。
2. libinput 的 device discovery、seat、pointer/keyboard/touch event semantics、gesture、suspend/resume、device removal 與 quirks。
3. udev/systemd-logind 的 device node permissions、seat assignment、device lifecycle；辨識哪些是 Linux userspace policy，不應照搬成 Mainspace authority。
4. USB HID、Bluetooth HID、I2C-HID 規格與典型 descriptor/report 解析路徑。
5. IME／keyboard layout 的 userspace protocol、composition lifecycle 與 privacy implications。
6. 代表性開源 driver 的 Kconfig、source `MODULE_DEVICE_TABLE`、firmware-version branches、build metadata 與 license；本輪以 generic HID、I2C-HID、HID multitouch、Bluetooth HIDP/HOGP 與 xpad 為樣本。實際 module alias 生成結果、firmware blob 與逐晶片相容性仍留到 W8 target hardware matrix，不在未 build 的情況下宣稱已驗證。

R1 證據已回答通用路徑的 report-to-event、clock/sequence、hotplug/disconnect、seat/session access、keyboard layout/IME 與主要 build/runtime dependencies。實際目標硬體型號、VID/PID、ACPI/DT、firmware、vendor quirks 與逐裝置 driver binding 尚未盤點，明確留到 W8 target hardware matrix；R1 的 ACCEPTED 只允許進入 W4.13-A3.0 靜態 adapter scope review，不代表硬體支援。
