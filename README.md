# Claude Account Panel

此 Mac 的原生選單列帳號面板。管理 Claude Code 訂閱帳號、監控額度、個別喚醒排程、自動與手動全域切換。

## 使用

開啟 `~/Applications/Claude Account Panel.app`，或執行：

```sh
claude-account open
claude-account status
claude-account use personal
claude-account use work
claude-account auto
claude-account wake personal
```

選單列 `P` 代表 personal、`B` 代表 work；後方百分比是該帳號 5 小時額度。`⏸` 代表手動指定，會維持到恢復自動。點圖示可查看兩個時段、實際 reset 時間、帳號狀態與切換紀錄。

面板像一般 macOS 選單列項目，固定從圖示下方彈出，不可拖曳或拆成獨立視窗。它會在**點擊選單列圖示的螢幕**展開；從 `claude-account open` 開啟時使用目前作用中的螢幕。高度會依該螢幕可用範圍縮小，預留原生彈出箭頭、邊框、選單列與 Dock 的空間，內容可捲動。按 Esc、再次點同螢幕圖示，或點面板外即可收起。從另一個螢幕點圖示會在該螢幕重新展開。

原本的 `claude`、`claude-personal`、`claude-work` 都可照常啟動。這些指令保留各自的登入、設定、對話存放位置；啟用全域切換後，**實際模型請求使用面板選中的帳號**。CLI 原本顯示的登入名稱仍是啟動設定目錄的帳號，實際轉送帳號以本面板與紀錄為準。

「新增帳號並登入」會建立獨立設定目錄並開啟官方瀏覽器登入。請在瀏覽器選對帳號；重新登入、同步登入狀態、移除管理都在帳號卡片的選單。移除管理不刪除登入、對話或資料夾。

## 預設規則

- 優先 personal；5 小時或 7 天任一用量達 **90%** 時，選擇已確認有額度的 work。
- personal 觸發門檻的時段 reset，且取得新的有效用量後，自動切回。
- 新增帳號依設定的遞補順序選用，也可以覆寫個別門檻。
- 手動指定會暫停自動規則，直到按「恢復自動」。
- 自動模式下，所有已確認可用帳號都達門檻時，暫停新的模型請求；可等待 reset 或明確手動指定。
- 未知、過期或查詢失敗不視為零用量；不會因網路失敗隨機選一個帳號。

只要 session 載入了此工具設定的連線位址，手動與自動切換都從**下一次請求**套用，包含同一個回合的後續請求。正在串流的回覆繼續使用原帳號，不會被中斷或重送。2.1.348 已用隔離的本機模擬請求驗證設定熱載入。使用 `--safe-mode`、忽略使用者設定的模式，或另有較高優先權轉送設定的 session，可能不受接管；遠端 SSH 主機、Claude Desktop 與網頁也不在此 Mac CLI 控制範圍。

## 即時用量

每個帳號預設每 60 秒查詢 Anthropic 的 OAuth 用量端點；模型回覆的官方額度標頭會即時更新。面板明列每個帳號的最後更新時間。這不是服務端的秒級推播，並行的其他裝置與進行中的請求也可能使 90% 門檻短暫超過。

查詢受限時遵守 `Retry-After` 並退避。OAuth 用量端點不是保證穩定的公開 API；若 Anthropic 更改格式、權限或端點，需要更新相容程式。額度由 Anthropic 決定，此工具不重設或增加額度。

「用量查詢暫時限流（HTTP 429）」表示查詢用量的服務要求延後重試，與模型對話的 5 小時／7 天額度是不同的限制。這時保留上次成功用量並顯示更新時間；新的模型回覆仍可更新用量。面板重新整理畫面只讀本機快取，不會每次都呼叫遠端查詢服務。

## 每個帳號的 wakeup

首次安裝沿用原排程：本地時間 **05:00、10:00、15:00**，兩個帳號分別啟用，可在面板獨立修改時間、星期、模型、訊息與是否略過已啟動的時段。

每次喚醒使用官方 Claude Code 發送一則 `Reply only OK.`，預設模型 `haiku`；指定帳號直接連接 Anthropic，與面板目前選用哪個帳號無關。每次會消耗少量額度。電腦睡眠時不強制喚醒、不補發錯過的排程，也不會把喚醒成功宣稱為額度 reset。原 `com.team.claudewakeup` 已備份並由本服務取代，避免重複執行。

登入憑證仍由官方 Claude Code 保存在各自的 macOS Keychain 項目（或官方檔案 fallback）。**面板本身不讀取鑰匙圈，也不要求鑰匙圈授權。** 登入同步短暫啟動已登入的官方 CLI，讓它透過私人 loopback 端點交付存取權杖；同步請求在本機結束，不送出模型推論，也不偽造模型成功回覆。存取權杖只保留在服務記憶體，最長 6 小時快取；不把 OAuth 憑證或 refresh token 寫進設定、日誌或用量紀錄。原生 CLI 負責權杖更新與自己的憑證保存。同步失敗後停止自動重試，按「同步登入狀態」或重新登入才重試。

## 安裝位置與還原

- 原始碼：`~/ClaudeAccountPanel/`
- 選單列 App：`~/Applications/Claude Account Panel.app`
- 設定、用量紀錄、備份：`~/Library/Application Support/Claude Account Panel/`
- 背景服務：`local.example.claude-account-panel.service`
- 登入時開啟面板：`local.example.claude-account-panel.ui`

服務只監聽 `127.0.0.1`，隨機的控制與轉送識別分開保存於僅本人可讀的資料夾。模型請求只透過 TLS 轉送至 `api.anthropic.com`。保留 prompts、system blocks、tools 與串流，只更新帳號認證和 metadata 的帳號識別，不記錄對話內容。除了喚醒、官方登入與短暫登入同步外，不另開 Claude 程序。

關閉面板時背景服務繼續工作。只暫停全域轉送、保留監控與排程：

```sh
claude-account disable
claude-account enable
```

停止新服務並還原原本連線與 wakeup：

```sh
claude-account uninstall
```

還原只處理本工具管理的 `ANTHROPIC_BASE_URL`，保留其他設定變更、登入、對話、程式碼與紀錄。若其他工具已改動轉送位址，會保留該變更。

## 驗證與建置

原生 macOS App，Python 標準函式庫背景服務；無第三方套件、無 Docker、無 WebMakeup 專案變更。這些是本機工具的測試，不執行 WebMakeup CI。

```sh
python3 -m unittest test_backend -v
python3 probe_reload.py
python3 probe_delegated_auth.py
bash build.sh
swiftc PanelPlacement.swift tests/PanelPlacementTests.swift -o /private/tmp/claude-panel-placement-tests
/private/tmp/claude-panel-placement-tests
```

測試涵蓋門檻、不同時段、資料過期、reset 確認、手動固定、個別覆寫、私有控制介面、metadata 範圍、gzip、串流即時傳送與 429 備援。

1.0.1 移除 1.0.0 的直接鑰匙圈讀取。1.0.0 曾造成重複系統授權視窗；升級後改由官方 CLI 同步，並增加同步失敗停止重試的驗證。

1.0.2 修正多螢幕與頂端裁切：改用可拖曳、可關閉的原生面板，開啟時依目標螢幕計算位置與大小，並避免主動切換 app 焦點導致選單列換螢幕。`panel-layout.json` 只記錄本面板的螢幕與視窗尺寸，供定位問題診斷。

1.0.3 依使用偏好改為固定在圖示下方的原生選單彈出視窗，取消拖曳並保留多螢幕定位與高度調整；將 HTTP 429 說明改為用量查詢限流，與額度用完區別。

1.0.4 依使用偏好加強使用中帳號：整張卡片改為橘色底、橘色外框與高對比使用中標籤。

1.0.5 修正 macOS 26 頂端多出半透明背景的雙層外觀：背景延伸到原生彈出範圍，外圍圓角與箭頭統一由 NSPopover 裁切。

官方參考：[多帳號登入](https://code.claude.com/docs/en/authentication#log-in-with-multiple-accounts)、[設定熱載入](https://code.claude.com/docs/en/settings#when-edits-take-effect)、[訂閱與轉送](https://code.claude.com/docs/en/llm-gateway#subscriptions-and-gateways)、[轉送協定](https://code.claude.com/docs/en/llm-gateway-protocol)。
