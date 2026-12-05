# T0 轉譯與硬體 Bring-up 現況盤點

**日期：** 2026-12-05  
**類型：** 靜態程式碼與文件盤點（RESEARCH）  
**範圍：** Adapter、Gate/Mainspace、Graph Runtime、Presentation、Audio/Input、Storage Fabric、L4/L5  
**限制：** 僅讀取原始碼與文件；未匯入或執行 runtime 模組、未跑測試、未啟動 guest、未開啟 device node、未執行 ioctl、未探測硬體。

## 1. 結論摘要

目前 Mainspace 已有若干**可用於後續適配的軟體契約與模擬模型**，但尚未形成完整的相容性執行鏈。

最重要的現況區分：

- Gate/Mainspace：已有 GateCall/GateResult ABI 資料結構、序列化與服務分發；這是軟體契約/管理器，不是已完成的硬體 trap 或跨 ISA 執行環境。
- L5 Translator：目前是帶有真實 Linux syscall/檔案系統邊界的路徑監督與部分 syscall 處理原型；不是通用 syscall-to-Gate translator。其實際 OS 邊界不可在日用主機執行。
- Wine：有外部 Wine 呼叫封裝與 API dispatch 類程式碼；run_wine() 會啟動宿主 wine 子程序，並可能建立/修改 WINEPREFIX。這不等於 Mainspace 自己的 HLE Runtime，也不應在本輪執行。
- Decomposer：有 Capstone 反組譯、函式邊界啟發式與 trap byte 插入/回復；未見完整 IR lowering、DBT code generation、重定位、例外/ABI 保真與可執行回導鏈。
- L4：runtime/l4.py 直接包含 /dev/kvm open/ioctl、VM/vCPU 建立與執行路徑；雖然存在程式碼，不代表可在日用主機使用或已完成安全隔離。
- Presentation/Audio/Input：已具備 CPU/記憶體內模型，包括 DisplayBroker、SceneGraph、CPU rasterizer、Presentation Supervisor、MockAudioSink、InputRouter；沒有實際 DRM/GPU/音訊/evdev 裝置後端。
- Storage：Storage Fabric 已有純記憶體 inventory/placement/reservation/migration simulation；CAS 仍是單一 root filesystem 假設，尚無多裝置 backend 或實體裝置管理。

因此，現在最合理的下一步不是開始做硬體，而是先凍結 T0 支援矩陣與契約缺口，再進 T1 ABI/語意契約。

## 2. 元件現況矩陣

| 領域 | 已觀察到的實作 | 成熟度判斷 | 主要缺口 |
|---|---|---|---|
| Gate ABI | runtime/contract/gate.py：GateCall/Result、Desc/Iovec、pack/unpack、上限常數 | IMPLEMENTED（軟體資料契約） | ABI major/minor 演進、指標/buffer 安全、跨 ABI 呼叫邊界、真實 trap integration |
| Mainspace manager | runtime/mainspace/manager.py：job、object、handle table、service registry、policy、gate dispatch | IMPLEMENTED（Python 管理器） | 穩定跨語言 ABI、外部 Guest 邊界、process isolation、持久化與 kernel integration |
| L5 Translator | runtime/l5/translator.py：seccomp notification FD injection、process_vm_readv/writev、path policy、部分 FS syscall handler | IMPLEMENTED（OS 整合原型；禁止日用主機執行） | 不是通用 syscall table；多個 read/write/close/fstat/lseek/getdents handler 直接 CONTINUE；host FS 語意與 TOCTOU/dirfd 邊界仍需獨立審查 |
| L5 Supervisor | runtime/l5/supervisor.py：seccomp notification、process control 等路徑（由靜態引用確認） | IMPLEMENTED（OS 整合原型；未驗證核心隔離） | 真實 kernel isolation、namespace/cgroup 行為未驗證；依 A 級政策禁止在日用主機執行 |
| Wine/HLE | runtime/wine.py：Wine availability、prefix/DXVK setup、subprocess runner、NT API dispatch | IMPLEMENTED（外部 Wine 整合/軟體 wrapper） | 不是 Mainspace 原生 HLE runtime；需把程序啟動、檔案寫入、環境繼承與隔離政策納入安全審查 |
| Decomposer | runtime/decomposer.py：Capstone disassembly、function heuristic、trap insertion/restore、manifest 類工具 | IMPLEMENTED（拆解工具原型） | 無完整可執行 DBT backend、機器碼重定位、unwind/TLS/exception、code signing 與執行期回導整合 |
| DBT | 設計提及 FEX/QEMU TCG/LLVM | RESEARCH / PLANNED | 尚未發現成熟引擎整合、ISA 支援矩陣、cache lifecycle 或 conformance pipeline |
| L4/KVM | runtime/l4.py：/dev/kvm、ioctl、VM/vCPU、KVM_RUN 路徑 | IMPLEMENTED（低階原型程式碼存在） | 不代表完整 VM manager、guest isolation 或可安全運行；不得在日用主機呼叫 |
| Graph Runtime | runtime/graph.py、graph_store.py、graph_supervisor.py：typed graph、ExecutionPlan、CAS catalog、in-process supervisor | IMPLEMENTED / TESTED（軟體層） | 通用二進位/語言 loader、OS process isolation、執行 ABI 與 translator artifact binding |
| Presentation | display.py、scene.py、presentation_supervisor.py、rasterizer.py、assets.py | IMPLEMENTED / TESTED（軟體模型） | 真實 compositor、DRM/KMS、GPU command backend、decoder/font shaping/color pipeline |
| Audio | runtime/audio.py：AudioMixer + MockAudioSink | IMPLEMENTED / TESTED（mock） | PCM/device stream、clock、latency、hotplug/device-loss |
| Input | runtime/inputrouting.py：focus/grab/event queue | IMPLEMENTED / TESTED（軟體路由） | evdev/libinput backend、device identity、timestamp normalization、hotplug |
| Storage | Storage Fabric SF0–SF8；純記憶體 inventory/planner/ledger/migration simulator | SPECIFIED / IMPLEMENTED（模擬器） | 真正多裝置 CAS、block backend、flush/barrier、裝置故障與實體遷移 |
| Device Broker/Manager | 未發現可作為正式硬體授權邊界的統一實作 | GAP IDENTIFIED | device enumeration、capability grant/revoke、reservation、submit/fence/reset/quiesce |

## 3. 重要靜態發現

### 3.1 L5 Translator 目前的真實邊界

runtime/l5/translator.py 靜態可見：
- 載入 libc，使用 process_vm_readv/process_vm_writev 讀寫 tracee 記憶體。
- 使用 ioctl(SECCOMP_IOCTL_NOTIF_ADDFD) 注入 FD。
- 使用 /proc/<pid>/fd 與宿主路徑函式處理 dirfd/path。
- 使用宿主 os.open、os.stat、os.unlink 等檔案操作。
- 部分 syscall handler 只回傳 CONTINUE，將操作交回 Linux 核心。

所以它目前是**有限的 Linux syscall mediation/path policy 原型**，不能在文件或產品說明中稱為完整 syscall translation layer，更不能宣稱已把 Guest syscall 全部轉成 Mainspace Gate。此發現只根據靜態程式碼，不代表執行測試。

### 3.2 Wine wrapper 與原生 HLE 的區別

runtime/wine.py 包含 subprocess.run(["wine", ...]) 路徑；DXVK setup 可能複製 DLL 到指定 prefix。這可用於宿主 Wine 整合研究，但不是已由 Mainspace Supervisor 管理的隔離 Guest runtime。呼叫前必須有獨立執行環境、安全策略與使用者資料保護審查。

### 3.3 Decomposer 與 DBT 的區別

runtime/decomposer.py 的函式級拆解、反組譯和 trap slot 是分析/改寫原型。插入 int3 不等於可執行函式翻譯；尚需成熟 DBT backend、完整 relocation/ABI/unwind/TLS/exception 支援、快取與安全政策。不得將目前 decomposer 描述成已能把 x86 程式轉成 ARM64 可執行碼。

### 3.4 KVM 原型與硬體風險

runtime/l4.py 含直接開啟 /dev/kvm 與 KVM ioctl 的函式。靜態存在即足以把它列為高風險入口；本次沒有呼叫它。任何未來 L4 工作必須沿用獨立 VM 安全審查，不得在日用主機執行。

### 3.5 Presentation、Audio、Input 的成熟度

已有完整度不同的軟體模型，但其資料流仍止於記憶體內。尤其：
- DisplayBroker 管理 surface/frame，不是 DRM/KMS compositor。
- SoftwareRasterizer 產生 CPU pixel buffer，不是 GPU backend。
- MockAudioSink 不輸出聲音。
- InputRouter 接受軟體事件，不讀取 evdev。
因此 T4 必須從契約與 fake backend 開始，不能直接接宿主裝置。

## 4. T1 前必須解決的契約缺口

1. **ABI identity**：明確定義 source ABI、target ABI、word size、endianness、calling convention、structure packing、alignment 與 version negotiation。
2. **Guest address safety**：客體指標不能直接成為 host pointer；需要 bounded copy descriptors、generation/lease 與明確的 read/write direction。
3. **Handle identity**：Guest FD/HANDLE、Mainspace Handle、Graph NodeHandle、host FD 必須有不同型別與生命週期；禁止整數碰巧相等就視為同一物件。
4. **Error/exception mapping**：errno、NTSTATUS、HRESULT、signal、SEH、POSIX signal 與 Mainspace error 的映射要版本化。
5. **Thread/sync semantics**：thread lifecycle、TLS、futex/WaitOnAddress、signals、APC、async I/O completion、memory ordering 不能只靠 syscall 名稱對照。
6. **Time semantics**：monotonic/realtime clocks、timer resolution、wait timeout、clock drift 與 timestamp domain。
7. **Resource accounting**：translator/JIT/cache/guest buffers/device queues 都要有 CPU/RAM/storage/IO budget，不能藏在 adapter 私有資源。
8. **Capability mapping**：每一項 API/syscall/device command 明確映射 capability 與 policy point；未知項預設拒絕。
9. **Device lifecycle**：initialize/negotiate/submit/fence/cancel/reset/quiesce/shutdown 與 hotplug/device loss 的契約。
10. **Deterministic trace**：同一輸入與版本組合應可重播；trace 不可洩漏敏感 guest memory。

## 5. 目標支援矩陣（初始候選，不代表承諾）

| 目標 | 優先級 | 第一個可驗證範圍 | 暫不承諾 |
|---|---:|---|---|
| Linux x86_64 syscall→Gate | 高 | 純資料 decode + in-memory Gate fake；先選少量 FS/clock/process metadata 呼叫 | 真實 seccomp guest、完整 POSIX 相容 |
| Win32 API/HLE | 中高 | 先建立 API inventory 與 error/handle mapping；使用 fake service | 完整 Windows 應用/遊戲相容 |
| x86_64→ARM64 DBT | 中 | 成熟外部引擎評估、fixture/conformance harness | 自研 DBT、效能承諾 |
| GPU API/command translation | 中 | feature/capability schema、command validation fake | Vulkan/D3D 全面相容、GPU passthrough |
| Audio | 中 | format/clock/buffer/device-loss contract + fake sink | 真實聲卡/microphone |
| Input | 中 | normalized event/device identity schema + replay | evdev/libinput 實際裝置 |
| Storage | 高 | block/object semantics、durability/flush/error contract + synthetic backend | 實體磁碟接管、RAID/format/migration |
| L4 | 低（最後逃生艙） | 靜態契約與 fake VM lifecycle | 日用主機 KVM、VFIO passthrough |

## 6. 下一個工作包

**T1-A：Guest/Host ABI 與 Handle/Buffer Boundary Contract。**

建議先把以下型別和 schema 寫成純資料契約：
- GuestAbiDescriptor
- CallDescriptor
- BufferDescriptor
- HandleTranslation
- ErrorTranslation
- CapabilityRequirement
- TranslationResult
- TranslationTrace

第一個切片只涵蓋 Linux x86_64 的少量、可純資料測試 syscall（例如 read-only metadata、有限 FS request），不接真實 tracee、不呼叫 process_vm_*、不使用 seccomp，不執行 runtime/l5。

**本盤點未審查所有 adapter、所有 syscall handler、所有 ABI 版本，也未做完整安全審計。結論只代表上述列明檔案與搜尋範圍。**
