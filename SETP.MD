# 台股 Dashboard 執行與驗證步驟手冊（SETP.md）

本手冊說明本機操作、全市場分批驗證、資料健康檢查與 GitHub Actions 上版執行的標準步驟。

---

## 零、 本機執行前環境準備

1. 開啟 PowerShell 並切換至專案根目錄：
   ```powershell
   cd "C:\Users\Chen Chia\Desktop\股市Test\tw-stock-dashboard"
   ```
2. 確認相依套件已安裝：
   ```powershell
   pip install -r requirements.txt
   ```
3. 設定模組搜尋路徑與 FinMind Token（若已有根目錄 `.env` 且含 `FINMIND_TOKEN` 可省略設定 Token；切勿將 Token 寫入版控檔案）：
   ```powershell
   $env:PYTHONPATH = "scripts"
   $env:FINMIND_TOKEN = "<你的 FinMind Token>"
   ```

---

## 一、 本機單批與全市場驗證步驟

### 1. 更新大盤概況（`data/market.json`）
```powershell
python .\scripts\update_market.py
```
- 會更新加權指數（`tw_index`）、櫃買指數（`otc_index`）、美股四大指數（`us_indices`）、多空燈號（`regime`）與近 120 個交易日走勢（`history`）。
- 若遇 `^TWOII` 暫時查無資料，腳本會自動沿用既有 `otc_index` 數值，不中斷流程。

### 2. 建置／更新盤後重點股清單（`data/priority_stocks.json`）
```powershell
python -u .\scripts\build_priority_stocks.py --top-amount 60 --top-volume 40 --max-total 150 --verbose
```
- 會整合固定核心池（`data/priority_core.json`）與 TWSE／TPEx 盤後成交金額前 `60` 名、成交張數前 `40` 名（且達最低成交金額門檻）產生 `data/priority_stocks.json`。
- 僅需離線檢查或預覽清單時，可加上 `--no-live-market` 與 `--dry-run`。

### 3. 執行重點股單批更新（`scripts/run_dashboard_batch.py`）
預設讀取 `data/priority_stocks.json`，依時段與配額安全上限分批更新個股評分與 `data/details/<symbol>.json`、`data/summary.json`：
```powershell
python -u .\scripts\run_dashboard_batch.py --phase auto --offset 0 --limit 100 --sleep 0.5 --max-hourly-calls 580
```
常用參數說明：
- `--phase`：`auto`（依時間自動分流）、`close_tech`（收盤與技術面）、`chips`（三大法人與籌碼面）、`fundamental`（基本面與財報）。
- `--only-missing`：僅針對尚未入庫或今日尚未補齊的缺漏標的進行補抓（建議安排在盤後籌碼公布完成或晚間時段使用）。
- `--force-check`：強制重抓並檢查所有標的，忽略 `data/cache/batch_state.json` 的同日已完成跳過規則。
- `--no-merge`：不合併既有 `data/summary.json`，改以本批次結果直接覆蓋（一般驗證與更新請勿加上此參數）。

### 4. 全市場分批驗證與執行（`data/stock_list_common.json`）
目前普通股全市場清單約 1,990 檔。需注意 `scripts/run_all_batches.py` 內部呼叫 `run_dashboard_batch.py` 時**預設未自動帶入 `--full-market`**，因此全市場分批執行建議採以下方式：

- **方式 A：直接使用 `run_dashboard_batch.py --full-market` 分批推進（建議）**
  搭配 `--limit 150`～`200`、`--sleep 0.45`～`0.5` 與 `--max-hourly-calls 580` 控管每小時 600 次請求上限，依序調整 `--offset`：
  ```powershell
  # 第 1 批（0 ~ 199）
  python -u .\scripts\run_dashboard_batch.py --full-market --phase auto --offset 0 --limit 200 --sleep 0.5 --max-hourly-calls 580

  # 第 2 批（200 ~ 399）
  python -u .\scripts\run_dashboard_batch.py --full-market --phase auto --offset 200 --limit 200 --sleep 0.5 --max-hourly-calls 580
  ```
  全市場首輪結束後，可改用 `--only-missing` 補齊漏抓標的：
  ```powershell
  python -u .\scripts\run_dashboard_batch.py --full-market --phase auto --only-missing --offset 0 --limit 200 --sleep 0.5 --max-hourly-calls 580
  ```

- **方式 B：使用 `scripts/run_all_batches.py` 自動連續分批（目前對應 `priority_stocks.json` 範圍）**
  ```powershell
  python -u .\scripts\run_all_batches.py --start-offset 0 --batch-size 100 --min-wait 30 --max-wait 90 --sleep 0.5 --phase auto
  ```
  可依需要加上 `--only-missing` 或 `--force-check`；若需中斷續跑，重新執行時調整 `--start-offset` 即可。

### 5. 更新 ETF 趨勢與動能摘要（`data/etf_summary.json`）
```powershell
python -u .\scripts\run_etf_batch.py --offset 0 --limit 100 --sleep 0.25
```
- 欲一次跑完全部 `data/stock_list_etf.json` 清單，可將 `--limit` 設為 `0`。

### 6. 其他輔助驗證腳本（依需要執行）
- 更新上市／上櫃普通股與 ETF 清單：
  ```powershell
  python .\scripts\fetch_stock_list.py
  ```
- 驗證 FinMind 與 TWSE／TPEx 籌碼雙軌來源：
  ```powershell
  python .\scripts\verify_chips_sources.py --symbols 2330 9958
  ```
- 抽測集保股權分散表抓取：
  ```powershell
  python .\scripts\fetch_tdcc.py
  ```
- 若要測試本機獨立分段骨架腳本 `scripts/fetch_priority_stocks.py`（輸出至 `local_output/`），請另行參閱 [code_artifact.md](code_artifact.md)。

---

## 二、 資料健康檢查與產出驗收

### 1. JSON 語法、非標準浮點數檢查與明細抽查
```powershell
python .\check_data_health.py --symbol 2330
```
- 會遞迴掃描 `data/` 底下所有 `.json` 檔案是否含語法錯誤或 `NaN` / `Infinity` / `-Infinity`（正常應為異常 `0` 個），並抽查 `data/details/2330.json` 頂層欄位。
- **注意事項**：`check_data_health.py` 的 `check_zeros_and_missing()` 僅讀取頂層 `list` 或 `dict["items"]`，而 `data/summary.json` 實際結構為 `{"updated_at": ..., "stocks": [...]}`；因此終端機顯示 `summary.json 摘要：總筆數=0` 屬鍵名差異，不代表 `stocks` 無資料。

### 2. 直接檢核 `summary.json`、`etf_summary.json` 與 `market.json` 內容
```powershell
python -c "import json; s=json.load(open('data/summary.json',encoding='utf-8')); m=json.load(open('data/market.json',encoding='utf-8')); e=json.load(open('data/etf_summary.json',encoding='utf-8')); rows=s.get('stocks',[]); print('summary:', s.get('updated_at'), '筆數=', len(rows), '高分(>=22)=', sum(1 for r in rows if (r.get('total_score') or 0)>=22 and not r.get('excluded')), '排除=', sum(1 for r in rows if r.get('excluded'))); print('etf:', e.get('updated_at'), '筆數=', len(e.get('etfs',[]))); print('market:', m.get('updated_at'), '燈號=', m.get('regime',{}).get('signal'), '美股=', len(m.get('us_indices',[])), 'history=', len(m.get('history',[])))"
```

---

## 三、 本機網頁預覽與即時代理（選用）

1. 在專案根目錄啟動本機靜態伺服器：
   ```powershell
   python -m http.server 8000
   ```
2. 瀏覽器開啟 `http://localhost:8000/index.html`（大盤總覽、高分排行榜、個股明細）與 `http://localhost:8000/etf.html`（ETF 趨勢頁），確認紅漲綠跌配色、搜尋排序與圖表正常顯示。
3. 即時報價設定位於 `app.js` 頂部的 `RT_CONFIG`（目前指向已部署之 Worker `workerBaseUrl`）；若需在本機模擬或除錯 `worker-rt-proxy.js`（設定見 `wrangler.jsonc`），可執行：
   ```powershell
   npx wrangler dev
   ```

---

## 四、 GitHub Actions 排程與手動上版執行

工作流程定義於 `.github/workflows/update-stock-dashboard.yml`。

### 1. 自動排程（`schedule`，固定使用 `priority` 範圍單批更新）
- **週一～五 15:00 CST**（`0 7 * * 1-5` UTC）：更新大盤、重點股清單與收盤／技術面（`close_tech`）。
- **週一～五 16:00 CST**（`0 8 * * 1-5` UTC）：更新三大法人與籌碼面（`chips`）。
- **每日 21:00 CST**（`0 13 * * *` UTC）：基本面檢查並自動開啟 `--only-missing` 進行晚間補漏（`fundamental`）。

### 2. 手動觸發（`workflow_dispatch`）標準步驟
1. 確認 GitHub Repository Secrets 已設定 `FINMIND_TOKEN`。
2. 進入 GitHub 專案的 **Actions** → **Update TW Stock Dashboard Data** → **Run workflow**。
3. 依需求設定參數：
   - **日常重點股快速驗證**：`market_scope = priority`、`run_mode = single_batch`（或 `full_auto_all`）、`phase = auto`、`limit = 100`、`sleep = 0.5`。
   - **全市場自動分批更新**：`market_scope = full_market`、`run_mode = full_auto_all`、`phase = auto`、`offset = 0`、`limit = 150`（或 `200`）、`sleep = 0.5`、`only_missing = auto`（補漏時可改 `true`）。
   - **重點股量額參數**：預設 `top_amount = 60`、`top_volume = 40`、`max_total = 150`（僅 `priority` 模式生效）。
4. 每次批次完成後，Workflow 會自動執行 `check_data_health.py`，並以 `git pull --rebase origin main` 衝突保護機制提交並推送 `data/` 至 `main`。

### 3. 本機修改驗證後推送至 GitHub
由於 GitHub Actions 會定時推送 `data/` 更新，本機推送前務必先同步遠端，並避免將本機測試暫存（`local_output/`）或 `.env` 推上遠端：
```powershell
git pull --rebase origin main
git status
git add data/ SETP.MD
git commit -m "chore: update dashboard data and manual"
git push origin main
```
