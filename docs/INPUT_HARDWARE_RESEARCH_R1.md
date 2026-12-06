# W6.1-R1 Input — 上游硬體／driver／依賴研究

**狀態：ACCEPTED（通用 Linux input stack 上游證據基線）**  
**研究日期：2026-12-07**  
**性質：只搜尋、下載、版本核對與靜態閱讀；不是硬體實作，也不是硬體相容性認證。**  
**證據包：** `research/input_hardware/R1_2026-12-07/`  
**來源版本、commit、license、下載路徑與 SHA-256：** `research/input_hardware/R1_2026-12-07/SOURCE_MANIFEST.md`

## 1. 研究結論

Linux 的輸入不是單一「鍵盤／滑鼠 driver」：實際路徑至少分成 transport/HID driver、kernel HID/input core、evdev/UHID/uinput、device/seat access broker、libinput、keyboard layout、IME、上層 routing。Bluetooth classic HID 與 BLE HOGP 也是不同 transport 路徑。不能把某一個 userspace library 當成整個輸入系統，更不能把 driver、device access、focus、hit testing、IME 混成同一個 owner。

本次已取得並閱讀有版本錨定的上游原始碼與官方規格：Linux stable v7.3.8、libinput 1.32.0、libevdev 1.14.0、systemd v262、BlueZ 5.86、USB HID 1.11/HID Usage Tables 1.7、Bluetooth HOGP 1.2/HID Profile 1.1.2ed2、libxkbcommon 1.13.2、xkeyboard-config 2.49、Fcitx5 5.1.12、wayland-protocols 1.49，以及 Microsoft HID over SPI 1.0。來源快照已本地保存並建立 SHA-256 清單。

**可供 W4.13-A3 使用的主要結論：**

1. Linux evdev 是通用、已正規化的 kernel input event ABI；`SYN_REPORT` 定義 event frame，`SYN_DROPPED` 表示事件遺失與狀態失同步。Adapter 必須有明確 resync/reset 路徑，不能把遺失的按鍵／觸控歷史自行補造。
2. `EVIOCSCLOCKID` 可選擇 event timestamp clock。libinput 1.32.0 以 libevdev 設定 `CLOCK_MONOTONIC`，但該呼叫的回傳值在所讀版本中沒有被檢查；未來 adapter 必須明確驗證 clock domain，不能只因使用 libinput 就假設一定成功。
3. libinput 是 compositor-facing processing layer，透過 `open_restricted()`／`close_restricted()` 由呼叫者提供 device FD，並要求呼叫者監聽其 FD、及時 `libinput_dispatch()`。它支援 udev 與 path 兩種 backend；不是裝置授權者，也不是完整的 OS input owner。
4. libinput 不處理 joystick/gamepad；它會處理 touchpad gestures，但不替 touchscreen 決定手勢，因為那需要窗口／場景上下文。`input/1` 目前也沒有 Gamepad、Tablet/Pen、Switch 等專用事件型別，這些不能被默默壓成 Pointer 或 Key。
5. systemd-logind/udev 的 seat/session/device access 是獨立安全與生命週期邊界。`TakeDevice`、`PauseDevice`、`ResumeDevice`、`uaccess` ACL 與 device FD revoke/reopen 都不是 InputRouter 的 routing policy。
6. USB HID、I2C HID、Bluetooth HIDP、Bluetooth HOGP、UHID、uinput、hidraw 的責任不同。尤其 UHID 是 userspace 建立 kernel HID device；uinput 是 userspace 建立 kernel input device；hidraw 是 raw HID report 介面，三者不能互換。
7. xkbcommon + xkeyboard-config 負責 keymap/layout/key state；Fcitx/IBus 負責 IME。Keyboard layout、dead-key/compose、CJK IME、TextComposition 必須分層，不應把硬體 keycode 直接壓成 Unicode 字元。
8. Wayland `text-input-v3` 仍屬 unstable protocol；Fcitx5 5.1.12 另帶有 input-method-v2/virtual-keyboard XML。這些是 protocol adapters，不應直接成為 Mainspace 的 canonical input contract。

## 2. 從硬體到 Mainspace 的責任分層

<pre>
USB HID ─┐
I2C HID ─┼─> HID transport/driver ─> HID core + input core ─> evdev ─┐
BT HIDP ─┘                                                         │
BT HOGP (BlueZ GATT -> UHID -> HID core -> evdev) ─────────────────┤
                                                                   v
                privileged Device/Seat Broker + FD lifecycle
                (udev/logind adapter or Mainspace-owned equivalent)
                                                                   |
                        ┌──────────────────────────────────────────┤
                        v                                          v
              libinput processing                         gamepad/controller path
              (pointer/touch/tablet)                       (evdev + controller API)
                        |                                          |
                        v                                          v
              normalized typed input                        separate controller owner
                        |
             ┌──────────┴──────────┐
             v                     v
        XKB layout owner       IME/TextInput adapter
        (xkbcommon +           (Fcitx/IBus/Wayland protocol)
         xkeyboard-config)              |
             └──────────┬───────────────┘
                        v
        FocusPolicy / DisplayMapping / Shell scope
        -> immutable InputRoutingDecision
                        |
                        v
                 InputRouter A2.1
                        |
                        v
              exact target DeliveryIntent
</pre>

這是責任切分圖，不是已完成的 runtime pipeline。A2.1 目前只實作最下方純記憶體 owner；上方任何一層都尚未被接上。

## 3. Kernel Input / evdev / loss / clock

### 3.1 Event frame 與失同步

- kernel `input_event` 提供 timestamp、type、code、value；它本身沒有 Mainspace `event_id` 或 per-device monotonic sequence。這兩個欄位必須由 adapter 在可信的 device generation 內產生。
- `EV_SYN/SYN_REPORT` 是一個硬體事件 frame 的結束標記。frame 內事件數量由裝置決定，不能假設固定長度。
- evdev client queue 溢位會丟棄未消費事件並送出 `SYN_DROPPED`。官方規則要求消費者丟棄不完整 frame，直到下一個 `SYN_REPORT`，再讀取 kernel 當前狀態並重建本地狀態。
- libevdev 的 sync mode 會回報狀態差異；對 multitouch slots，可能產生 tracking-id release/new 等 reconciliation events。這些是「現在狀態」差異，不是可還原的歷史使用者動作。不能把它們不加區分地當作正常 Touch BEGIN/END 或 Gesture 完成事件。
- 因此 A3 必須定義 `SYN_DROPPED`／upstream state resync 的語意：取消或重建舊 stream generation、重設不確定的 key/button/touch state，再以新的 baseline 開始。不得合成 key-up、IME commit 或 gesture completion。

### 3.2 Clock domain

- evdev 支援 `EVIOCSCLOCKID`；切換 clock 時，若 queue 尚有 pending events，kernel 會清空並發出 `SYN_DROPPED`。
- libinput 1.32.0 的 `evdev.c` 在建立裝置後呼叫 `libevdev_set_clock_id(..., CLOCK_MONOTONIC)`，但忽略回傳值。libevdev 1.14.0 的 `libevdev_set_clock_id()` 實際透過 `EVIOCSCLOCKID` ioctl。
- 直接 evdev adapter 應在開始讀取前選定 clock，並檢查設定結果；若無法確定 clock domain，必須拒絕混算或明確降級，不得用 wall-clock 猜測。
- `CLOCK_MONOTONIC` 不計入 suspend 時間；resume 應走 device/session lifecycle 與 stream fencing，不可假設 sleep 前後的 stream 可以無縫延續。
- A1 的 `MonotonicStamp` 與 A2.1 的 per-device sequence 是 Mainspace 自己的正規化契約，不應直接等同 kernel `timeval` 或 Bluetooth transport sequence。

## 4. HID transport 與 kernel driver

| 路徑 | 上游實作／依賴 | 已確認的邊界 | Mainspace 注意事項 |
|---|---|---|---|
| USB HID | Linux `HID` core、`USB_HID`、`HID_GENERIC`、USB transport；USB-IF HID 1.11 + Usage Tables 1.7 | `HID_GENERIC` 預設涵蓋多數 keyboard/mouse/joystick/tablet/digitizer；Report Descriptor 描述 Usage Page、Usage、Collection、Report ID、Input/Output/Feature reports；特殊設備仍可能需要 vendor driver/quirk | 必須保存 device/report descriptor 與 VID/PID/driver binding 的證據；raw feature report 走獨立裝置控制權限，不是一般 InputEvent |
| I2C HID | Linux `I2C_HID` core + ACPI/OF frontend + I2C/INPUT/HID 依賴；`hid-multitouch` 可將觸控報告映射為 MT input | 與 USB HID 是不同 transport；依賴 ACPI/Device Tree、I2C connection、interrupt/GPIO/power 描述 | 不可只因 HID report 格式相似就假設 USB driver 可用；完整 Microsoft HID-over-I2C normative spec 未從官方公開來源取得，需在目標硬體階段補齊 |
| Bluetooth Classic HID | Linux `BT_HIDP`，依賴 `BT && BT_BREDR && HID`；Bluetooth HID Profile 1.1.2ed2 | Classic BR/EDR + L2CAP HID control/interrupt channels | 與 BLE HOGP 不同；連線、bond、disconnect 及重連都要形成新的來源／stream generation |
| Bluetooth LE HOGP | Bluetooth HOGP 1.2；BlueZ 5.86 userspace GATT/HOG implementation -> `/dev/uhid` -> kernel HID core -> evdev | HOGP 1.2 以 GATT 為基礎，支援可選 HID ISO/SCI；規範包含 bonding/encryption 安全要求 | HOGP HID ISO 的 sequence number 是 8-bit、按 Report ID 維護；不能直接當成 A1 per-device monotonic sequence。Adapter 必須驗證 transport sequence，再生成 Mainspace sequence。BlueZ 5.86 部分註解仍引用 HOGP 1.0，必須對照 1.2 規範檢查，不可只靠版本號推定完全符合 |
| HID over SPI | Microsoft HID over SPI 1.0 | 是另一套 SPB transport 規格，不等於 I2C HID | 本次未在 Linux v7.3.8 upstream snapshot 中確認通用 SPI-HID transport driver；列為延後研究，不列入第一批支援 |

### 4.1 `evdev` / `hidraw` / `UHID` / `uinput` 不可混用

- `evdev`：kernel 已正規化的 input event userspace ABI，適合一般鍵盤／指標／觸控／控制器事件讀取。
- `hidraw`：raw HID report 介面，適合 vendor-specific feature/control 或診斷；不是已正規化的桌面輸入事件。
- `UHID`：userspace 建立／管理 kernel HID device 的介面。BlueZ HOGP 用它把 GATT HID report 交給 kernel HID core。
- `uinput`：userspace 建立 kernel input device 並注入 input events 的介面；這是高權限虛擬輸入入口，不是硬體 driver，也不是 UHID。
- `/dev/input/*`、`/dev/hidraw*`、`/dev/uhid`、`/dev/uinput` 都不應直接授權一般應用程式任意讀寫。它們必須經過 Device Broker、session/seat policy 與明確能力授權。

## 5. Device broker、udev、seat 與 session

- libinput 不直接開啟 device FD，而是呼叫 `open_restricted()`／`close_restricted()`。這是 Mainspace Device Broker 可插入的安全邊界。
- libinput udev backend 由 udev 通知新增／移除裝置；path backend 則由呼叫者自行管理 add/remove。libinput 只提供單一 FD，呼叫者必須監聽並及時呼叫 `libinput_dispatch()`，否則可能產生錯誤或輸入延遲。
- libinput 區分 physical seat 與 logical seat；同一 logical seat 的多個 keyboard/pointer/touch device 會聚合為一份邏輯按鍵／按鈕／觸點狀態，例如同一按鍵在兩把鍵盤同時按下時，單一裝置的 release 不代表 seat-level key 已釋放。libinput API 對 device 提供 capabilities/features，而不是單一可依賴的 device-type enum。Mainspace 需分開 per-device event sequence 與 seat-level key/button state aggregation。
- libinput 會讀取 `ID_SEAT`／`WL_SEAT` 等 seat 標記；預設 seat 名稱是邏輯分配，不是硬體唯一識別。
- systemd `uaccess` 標籤把裝置 ACL 綁定 active seat；`ID_SEAT` 未設定時通常歸屬 `seat0`。logind 的 `TakeDevice` 會交付 FD，`PauseDevice`／`ResumeDevice` 會通知裝置暫停與恢復；resume 可交付新的 FD。session 不 active 時，裝置存取會被暫停或撤銷。kernel logind code 也可對 input/HID FD 使用 revoke。
- Mainspace 可以把 systemd-logind 當成 Linux 相容 backend，但不能把它的 seat/session policy 當成 Mainspace canonical policy。若未來不用 systemd，也必須自行提供等價的 device broker、seat/session 授權、pause/resume、FD revoke/reopen 與 generation fencing。
- Pause/gone/reopen 必須在下一個事件送達前取消舊 pointer/touch/gesture/capture stream。新 FD 不代表舊 stream 可延續；應以明確 source generation 或 stream generation 隔離。

## 6. libinput 的適用範圍與限制

**已查閱版本：** libinput 1.32.0；MIT。必要 build dependencies：Meson >=0.64、`libudev`、`libevdev >=1.10.0`。可選能力包含 `mtdev >=1.1.0`、`libwacom >=0.27`、Lua 5.4 plugins 等，實際啟用由 build options 決定。

- 適合處理常見桌面裝置的 evdev 事件、裝置 quirks、pointer acceleration、touchpad、touchscreen、tablet 等；它是 compositor-facing library，不是硬體驅動，也不是 focus/hit-test owner。
- udev backend 提供 hotplug discovery；path backend 由呼叫者自行提供 device lifecycle。兩者都要由外部提供 open/close 權限。
- libinput 處理 touchpad gestures；touchscreen gesture 需要 compositor 的窗口／場景上下文，不由 libinput 直接判定。
- libinput 不支援 joystick/gamepad；遊戲控制器應走獨立 evdev/controller path，不能假設 libinput 能處理所有 input devices。
- libinput 1.32.0 使用 libevdev sync mode 處理 `SYN_DROPPED`，並將同步 frame 交給內部 dispatch。A3 必須測試失同步後的按鍵／觸控狀態，不可假設同步 frame 等同正常使用者動作。
- libinput 不提供 keyboard layout 或 CJK IME；它不能取代 xkbcommon、xkeyboard-config 或 Fcitx/IBus。

## 7. Gamepad、Tablet/Pen 與其他缺少的 modality

Linux v7.3.8 有獨立 Linux Gamepad Specification：以 `BTN_GAMEPAD`、`BTN_SOUTH/EAST/WEST/NORTH`、`BTN_DPAD_*`、`ABS_X/Y`、`ABS_RX/RY`、trigger、`FF_RUMBLE` 等描述標準化控制器。kernel `HID_GENERIC` 也明確涵蓋多數 joystick/tablet/digitizer；Xbox `xpad` 是額外專用 USB driver，Kconfig 要求 USB host controller，並要求 evdev 和／或舊 joydev 介面。`joydev` 是舊式 `/dev/input/js*` API；新程式應使用通用 evdev。`xpad.c` 有 USB `MODULE_DEVICE_TABLE`，且對不同 controller firmware version 做行為分支；本次樣本未找到外部 firmware blob 請求，但這不代表所有控制器都沒有 firmware prerequisite。不同舊 driver 仍可能違反 mapping，需要 userspace fixup。

但 A1 `InputKind` 目前只有 KEY、POINTER、WHEEL、TOUCH、GESTURE、TEXT_COMPOSITION、ASSISTIVE，沒有 Gamepad/Controller、Tablet/Pen 或 Switch。這不是 driver 小細節，而是 typed contract coverage 缺口：

- **Gamepad/Controller：** 建議獨立 `ControllerInput` contract/owner，包含 button、axis、hat、trigger、calibration/deadzone、capability 與 device layout；`FF_RUMBLE` 等輸出另由 Haptics/Actuator owner 管理。不要將類比軸硬塞成 Pointer 或將所有按鈕塞成 Key。
- **Tablet/Pen：** libinput 能辨識 tablet tool，但 A1 尚無 pressure、tilt、rotation、tool identity、tip/eraser/button 等專用 payload。需新增 typed contract，或在 MVP 明確排除。
- **Switch/Lid/Power controls：** kernel 有 `EV_SW` 等事件；這些應由 Power/Device Policy owner 處理，不應當作一般 UI pointer event。
- **Touchscreen gestures：** 保留 raw touch contacts，由具有 Shell/Window/DisplayMapping context 的 Gesture owner 判斷；不能把 libinput touchpad gesture 的語意直接套用到 touchscreen。
- **Vendor HID Feature reports：** 走受控 device-control capability，不是普通 UI InputEvent。

W4.13-A3.0 已將這些缺口列入靜態 adapter 邊界；後續 A3.1 必須逐項決定第一批 adapter 只覆蓋 input/1 已有 modality，或先開 shared-contract gate 擴充 Gamepad/Tablet/Switch。不可在沒有契約的情況下宣稱「全硬體輸入已支援」。

## 8. Keyboard layout 與 IME

### 8.1 XKB layout

- libxkbcommon 1.13.2（MIT）負責 keymap 編譯、key state 與 compose；其 Meson 要求 >=1.4.0。
- xkeyboard-config 2.49（資料套件）提供 keycodes、rules、symbols、types 等 layout data；例如 `symbols/tw` 是鍵盤 layout 資料，不是中文 IME。
- `keycodes/evdev` 中 XKB `<ESC>` 為 9，而 Linux evdev `KEY_ESC` 為 1，常見轉換是 +8。轉換只應發生在明確的 XKB adapter 邊界，避免重複 +8/-8。
- keyboard layout、layout revision、modifier/compose state 應由 KeyboardLayout owner 管理；InputRouter 仍只路由硬體語意事件，不直接產生 Unicode。
- A1 `InputPhase.REPEAT` 已存在，但 repeat 的產生者尚未定義。Wayland `wl_keyboard.repeat_info` 預設讓 client 自行 repeat；現行 protocol 也允許 compositor 關閉 client repeat 後自行送 repeated key state。Fcitx 的 keyboard-grab 路徑也有 repeat handling。Mainspace 必須選定唯一 repeat authority（kernel/adapter/OS keyboard service/IME grab owner 中擇一或明確分層），避免 kernel EV_KEY value=2、OS timer、IME timer 與應用程式 repeat 疊加。

### 8.2 IME / TextInput

- Fcitx5 5.1.12 是 input method framework，不等於一個完整的 CJK 引擎；語言引擎通常是獨立 addon。它包含 IBus D-Bus frontend 與 Wayland frontend。
- Fcitx5 的 Wayland input-method-v2 XML 由其 source tree 隨附；它不是 wayland-protocols 1.49 的正式 `unstable/` 檔案之一。`text-input-unstable-v3.xml` 則存在於 wayland-protocols 1.49，且仍標示 unstable。兩個 protocol 的方向與角色不同，不可混為一個介面。
- input-method-v2 可涉及 keyboard grab 與 virtual keyboard；這是 compositor 授權的高權限能力，不能讓任意應用或 provider 自行取得。
- text-input-v3 使用 preedit/commit/delete-surrounding-text/done 等交易式更新；surrounding text 使用 UTF-8 byte offsets，並有 `hidden_text`、`sensitive_data` 等內容提示。surrounding text 可能包含使用者正在編輯的私密內容，不能進入 InputRouter diagnostics、普通 receipts 或一般記錄。
- IME 必須綁定 FocusPolicy 的精確 focus target、seat 與 Shell scope；focus 改變時需明確停用／切換 composition session。不能只因某 provider 送來文字就接受。
- `TEXT_COMPOSITION` 應保留為獨立 modality，不可把 IME preedit/commit 扁平化成一般 KEY 或直接合併到 hardware event fingerprint/log。
- Fcitx/IBus/Wayland protocol 都應是 Mainspace TextInput adapter；Mainspace 自己的 canonical composition/session/privacy contract 才是內部 ABI。

## 9. 依賴與授權摘要

| 層 | 已核對依賴／版本下限 | License / caution |
|---|---|---|
| Kernel HID/Input | kernel config：INPUT、HID、USB_HID、I2C_HID、BT_HIDP 等依 transport 選擇 | GPL family；每個 driver/source file 依 SPDX 判斷 |
| libinput 1.32.0 | Meson >=0.64、libudev、libevdev >=1.10；可選 mtdev >=1.1、libwacom >=0.27、Lua >=5.4 | MIT/Expat |
| libevdev 1.14.0 | Meson >=0.56；核心 library 無額外 runtime library dependency，`check >=0.9.9` 用於 tests | MIT |
| systemd/logind 262 | D-Bus login1 protocol、udev/seat tags、device FD lifecycle；若採用 systemd backend 才引入其 runtime integration | 混合 LGPL/GPL，逐檔 SPDX |
| BlueZ 5.86 | GLib >=2.36、D-Bus >=1.10；HID/HOG profile build option；依功能再核對 udev/其他 optional deps | GPL-2.0-or-later sample files |
| libxkbcommon 1.13.2 | Meson >=1.4；XKB data runtime 需 xkeyboard-config 或明確指定 data root | MIT |
| xkeyboard-config 2.49 | Meson >=0.61；keymap data package | 多種 file/data notice，逐檔核對 |
| Fcitx5 5.1.12 | ECM >=1.0、CMake、PkgConfig、Expat、XKBCommon、IsoCodes、XKeyboardConfig、JsonC、fmt；Wayland build 需 Wayland client/scanner/protocols；DBus/systemd/libuv 依 options | LGPL-2.1-or-later source；bundled protocol XML 逐檔 license |
| wayland-protocols 1.49 | Wayland protocol XML；由 compositor/client build 時使用 scanner/generator | unstable protocol；不作 canonical Mainspace ABI |

上述是上游 build/runtime 依賴映射，不代表使用者主機已安裝這些版本，也沒有在本輪檢查本機 package database。實際版本與 ABI 必須在未來選定 target image/toolchain 後再鎖定。

## 10. W4.13-A3.0/A3.1 靜態 scope review 的必備決策

A3.0 已完成 typed owner-adapter 靜態邊界 review；A3.1 是 shared-contract gap scope review。兩者都不代表開始實作。至少必須處理：

1. **Device Broker：** provider/device registration 的 OS trust source；udev/path discovery；FD open/close；logind pause/resume/revoke；seat/session lifecycle；generation bump 規則。
2. **evdev/libinput：** 第一批是否採 libinput udev backend 或 path backend；libinput event loop 的 owner；`CLOCK_MONOTONIC` 設定與失敗處理；`SYN_DROPPED`/libevdev sync 的 typed resync contract。
3. **失同步契約缺口：** input/1 的 cancellation reason 沒有明確的 `UPSTREAM_STATE_RESYNC_REQUIRED`；A1 event payload 也沒有明確標示 reconciliation snapshot/delta。A3 必須決定是否先開 shared-contract revision gate，不能用 `EXPLICIT` 假裝等價。
4. **Focus/Spatial/Shell：** decision 必須來自同一個可信且版本一致的 FocusPolicy、DisplayMapping、Shell scope snapshot；無法取得 coherent decision 時 DEFER/NEUTRAL，不得混用不同 revision。
5. **KeyboardLayout/IME：** xkbcommon/xkeyboard-config 與 Fcitx/IBus/Wayland adapters 分開；keycode offset、layout generation、compose、text privacy、IME authorization、key-repeat single authority 都要有明確 owner。
6. **Modality coverage：** Gamepad、Tablet/Pen、Switch/Power、vendor HID feature reports 必須明確納入獨立 contract/owner 或明確排除第一批，不得假裝 Input/1 已涵蓋。
7. **Bluetooth：** classic HIDP 與 LE HOGP 分開；HOGP 1.2 security、transport sequence、BlueZ 5.86 實際版本相容性要獨立驗證。
8. **No hardware operations：** A3 scope review 不得 build/install/load driver，不得讀寫 device node/sysfs/ioctl，不得操作 firmware/硬體。這些仍屬很後面的 W8 hardware/driver implementation phase。

## 11. 明確未完成／延後項目

- 未取得實際目標硬體清單，因此沒有對任何特定 USB VID/PID、I2C ACPI HID、Bluetooth controller、touchpad、touchscreen、gamepad、tablet 或 vendor driver 宣稱相容。已讀取 Linux `xpad` 作為代表性 gamepad driver，檢視其 Kconfig、USB device table 與 firmware-version branches；這仍不足以替代實際控制器型號／revision／firmware matrix。
- HID-over-I2C 完整 normative spec 未從官方公開來源取得；目前只有 Microsoft 官方 overview 與 Linux v7.3.8 driver/Kconfig 證據。
- HID-over-SPI spec 已取得，但 Linux upstream SPI-HID driver 支援未建立；先列為 deferred。
- PS/2 legacy driver、serial/gameport、vendor-specific HID quirks/firmware、特殊 docking/receiver、force-feedback/haptics 的逐裝置盤點留到 target hardware matrix/W8。
- 沒有 build、install、load、run 任何 driver，也沒有硬體探測、裝置節點操作或 ioctl。

## 12. R1 決策

W6.1-R1 Input 的通用 upstream source/document/dependency evidence baseline **ACCEPTED**，可供 W4.13-A3 靜態 adapter scope review 使用。這個 ACCEPTED 不代表 Mainspace 已支援所有輸入硬體，也不代表任何目標機器已通過 driver compatibility。裝置型號、firmware、ACPI/DT、vendor quirks 與實機測試明確保留給後面的 W8。
