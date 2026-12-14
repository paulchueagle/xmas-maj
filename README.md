# 🎄 聖誕雀魂盃 2026｜Discord 群組報名表單 & 管理後台

專為 **2026/12/25（五）晚上 20:00 (UTC+8)** Discord 雀魂比賽打造的獨立報名網頁與主辦方後台，免安裝額外套件（純 Python 3.11 標準函式庫 + SQLite）。

## 功能特色

- **前台報名表單 (`/`)**
  - 聖誕 × 雀魂主題介面與開賽倒數計時器
  - 欄位：**雀魂暱稱**、**雀魂好友 ID**（5～12 位純數字驗證）、**Discord ID**、**雀魂段位**（初心 ～ 魂天）
  - 防重複報名：同一雀魂 ID 或同一 Discord ID（不分大小寫）無法重複報名
  - **64 人正取上限 + 自動候補**：超過 64 人自動轉入候補名單，並即時顯示名額進度
- **管理員後台 (`/admin`)**
  - 密碼登入保護（Cookie Session）
  - 檢視所有選手的 **雀魂 ID**、**Discord ID**（支援一鍵複製）、段位分佈與報名時間
  - 搜尋 / 篩選（正取、候補、各段位）
  - 刪除正取選手時 **自動將第一位候補遞補為正取**，亦可手動切換正取 / 候補
  - **匯出 CSV**（含 UTF-8 BOM，Windows Excel 直接開啟不會亂碼）
  - **一鍵分桌**：支援「完全隨機分桌」與「段位均衡分桌」，並可直接複製 **Discord 分桌公告** 貼進群組

---

## 本機啟動方式（Windows）

1. 直接雙擊 `start.bat`（或於資料夾內執行）：
   ```powershell
   uv run --python 3.11 server.py
   ```
2. 打開瀏覽器：
   - 前台報名頁：<http://localhost:8080/>
   - 管理員後台：<http://localhost:8080/admin>
3. 預設後台密碼為 `xmas2026`，建議正式開放報名前先修改環境變數 `ADMIN_PASSWORD`：
   ```powershell
   $env:ADMIN_PASSWORD = "你的安全密碼"
   uv run --python 3.11 server.py
   ```

### 可用環境變數

| 變數名稱 | 預設值 | 說明 |
| --- | --- | --- |
| `HOST` | `0.0.0.0` | 監聽位址 |
| `PORT` | `8080` | 監聽埠號 |
| `ADMIN_PASSWORD` | `xmas2026` | 後台登入密碼（強烈建議修改） |
| `MAX_PLAYERS` | `64` | 正取人數上限 |
| `DB_PATH` | `./data/tournament.db` | SQLite 資料庫檔案路徑 |

---

## 免費公開給 Discord 群友填寫的方式

### 方法一：Cloudflare Quick Tunnel（最快速、免上傳程式碼）

適合在自己電腦開機期間讓群友直接報名（資料會直接存在你電腦上的 `data/tournament.db`）：

1. 先執行 `start.bat` 啟動本機伺服器。
2. 安裝 [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) 後執行：
   ```powershell
   cloudflared tunnel --url http://localhost:8080
   ```
3. 終端機會顯示一個 `https://xxxx.trycloudflare.com` 網址，直接貼到 Discord 群組即可！後台則從 `https://xxxx.trycloudflare.com/admin`（或你自己的 `http://localhost:8080/admin`）進入。

### 方法二：Render / Railway 雲端免費部署（24 小時在線）

1. 將此專案資料夾推送到 GitHub Repo。
2. 在 **Render** 選擇 **New → Blueprint**（已附 `render.yaml`）或 **New → Web Service**（Docker），記得把 `ADMIN_PASSWORD` 改成你自己的密碼。
3. 提醒：Render 免費方案重啟時本地磁碟可能會重置，建議定期於後台點擊「匯出 CSV」備份名單，或掛載持久化磁碟 / 改用方法一或付費空間保存 `tournament.db`。
