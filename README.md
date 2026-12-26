# 嵐屋拉麵（Arashi Ramen）內用掃碼點餐系統

使用 **Python Flask + Jinja2** 開發，專為 **GitHub → Vercel Serverless** 部署設計的真實營運型餐廳內用掃碼點餐系統。

## 核心特色

- **內用掃碼點餐（QR Code 帶桌號）**：支援 `?table=01` 桌號參數與桌號選擇防呆。
- **完整客製化選項**：湯頭濃淡、麵條硬度、辣度、加料加價、替玉與單品備註。
- **獨立當日單號**：每送出一筆訂單配發獨立流水單號（`A001`、`A002`…，採 `Asia/Taipei` 時區切日），憑單號櫃檯結帳，**免服務費**。
- **安全防護**：
  - 後端重新計算所有金額（不信任前端價格）
  - `idempotency_key` 防止連點或網路重試重複出單
  - 訂單憑單頁需帶隨機短碼 `?k=` 防止窮舉
  - 訂單品項 `snapshot` 保留當時價格與客製化文字
- **雲端出單佇列 + 模擬出單機**：解決 Vercel 無法直連店內 USB/LAN 印表機的限制，內建 58mm 熱感紙預覽與標準 Bearer Token 輪詢 API。
- **桌號 QR Code 產生器**：後台一鍵下載單張 PNG 或直接瀏覽器列印全部桌貼。
- **菜單即時「售完 / 供應」切換**：缺料時立即關閉，前台同步顯示售完印章。

---

## 本機啟動

```powershell
# 1. 建立並啟動虛擬環境（若已建立可略過）
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. 安裝套件
python -m pip install -r requirements.txt

# 3. 複製環境變數範本（可依需求修改密碼）
Copy-Item .env.example .env

# 4. 啟動網站
python run.py
```

啟動後瀏覽：
- **前台點餐（桌號 01）**：`http://127.0.0.1:5000/?table=01`
- **店家後台**：`http://127.0.0.1:5000/admin`（本機預設密碼：`arashi-admin`）
- **模擬出單機**：`http://127.0.0.1:5000/admin/print-queue`
- **桌號 QR 產生器**：`http://127.0.0.1:5000/admin/qr`

> 提示：本機未設定 `DATABASE_URL` 時會自動建立並使用 `instance/arashi.db`（SQLite），首次啟動自動建表並載入日式拉麵居酒屋範例菜單與 `01`～`08`、`B1`～`B4` 桌號。

---

## 推送至 GitHub

```powershell
git add .
git commit -m "Initial commit: Arashi Ramen QR ordering system"
git branch -M main
git remote add origin https://github.com/<你的帳號>/<你的倉庫名>.git
git push -u origin main
```

> `.gitignore` 已自動排除 `.env`、`.venv/` 與 `instance/*.db`，不會外洩密鑰或測試資料。

---

## 部署至 Vercel（正式營運必讀）

1. 登入 [Vercel](https://vercel.com/) → **Add New Project** → 匯入剛剛推送的 GitHub Repository。
2. **連接雲端 PostgreSQL（重要！）**：Vercel 無法長期寫入本機 SQLite。建議在 Vercel 專案的 **Storage** 直接加入 **Neon Postgres**（免費額度足夠起步），或自行建立 **Supabase Postgres**，取得 **Pooled Connection String**。
3. 到 **Settings → Environment Variables** 設定以下變數：

| 變數名稱 | 說明 |
| --- | --- |
| `DATABASE_URL` | Neon / Supabase 的 PostgreSQL 連線字串（建議使用 Pooled URL） |
| `SECRET_KEY` | 高強度隨機字串（Session 簽章用） |
| `ADMIN_PASSWORD` | 店家後台登入密碼（**請勿使用預設值**） |
| `PRINT_AGENT_TOKEN` | 未來店內出單機 API 專用 Bearer Token |
| `PUBLIC_BASE_URL` | （選填）正式網域，如 `https://arashi-ramen.vercel.app` |
| `RESTAURANT_NAME` | （選填）餐廳名稱 |

4. 按下 **Deploy**，部署完成後首次請求即會自動建表並匯入範例菜單。

---

## 未來硬體出單機串接 API

所有端點皆需帶 Header：`Authorization: Bearer <PRINT_AGENT_TOKEN>`

- `GET /api/print-jobs/pending?limit=10` — 輪詢待列印任務（含 58mm 等寬純文字 `payload_text` 與結構化 `payload`）
- `POST /api/print-jobs/<id>/ack` — 回報出紙完成
- `POST /api/print-jobs/<id>/fail` — 回報失敗（可帶 `{"error": "缺紙", "retry": true}`）

---

## 替換成真實餐廳資料

- 修改菜單與桌號：編輯 `app/seed.py`（若本機要重跑範例資料，刪除 `instance/arashi.db` 後重啟即可）。
- 修改餐廳名稱/地址/電話/營業時間：直接在環境變數設定 `RESTAURANT_NAME`、`RESTAURANT_ADDRESS`、`RESTAURANT_PHONE`。
- 未來接金流（綠界 ECPay / LINE Pay）：`orders` 資料表已預留 `payment_method` 與 `external_trade_no` 欄位。
