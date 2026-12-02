# 主空間作業系統 — 網頁操作介面

不需安裝任何套件（僅 Python 標準函式庫）。

## 啟動

```bash
PYTHONPATH=. python3 ui/server.py --root .runtime-state --port 8765
```

瀏覽器開啟：http://127.0.0.1:8765/

## 參數
- `--root`：runtime 狀態目錄（預設 `.runtime-state`）
- `--host`：綁定位址（預設 127.0.0.1）
- `--port`：埠號（預設 8765）

## 提供的操作
啟動 / 停止 / 重啟 / 狀態 / 自檢 / Demo（fs round-trip）。所有輸出為 JSON，顯示在頁面下方。