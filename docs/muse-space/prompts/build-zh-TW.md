# 建置提示詞 — ARS 即時投票（中文介面）

把下面文字框整段複製（可用文字框右上角的複製按鈕），貼到你的 Muse 主聊天室。它會請 Muse
為你建置 ARS 即時投票 space：把 Simple-ARS 主控台以 hosted mode 放進
Muse，建好就能上第一堂課。

```text
請依照 Simple-ARS 的 Muse 建置程序，從零開始為我建置 ARS 即時投票 space。

1. 把 `https://github.com/samsonchen/simple-ars`
   clone 到 `~/workspace/ars-muse-space/simple-ars`。
2. 閱讀 clone 裡的 `docs/muse-space/build-procedure.md`
   並逐步照做——建置步驟只以那份文件為準。同時閱讀 `docs/for-ai-agents.md`
   的「The console for agents」與「Hosted
   mode」（主控台行為規格）。參考程式、種子檔、hook 提示詞從
   `docs/muse-space/reference/`
   複製，不要自己重寫。（文件是英文的，照原文執行；給我看的介面與訊息都要中文，見下。）

我的選擇：

- **介面語言：繁體中文（台灣用語）。** 種子 `ui_language:
  "zh-TW"`，space 名稱「ARS 即時投票」；主控台介面、host
  端訊息（toast、覆蓋提示、權限提醒）與報告全部只用繁體中文，不要中英並列。角色用語用「講者／聽眾」（講者頁、聽眾加入）。
- **Tunnel：先用 Pinggy Free。** 不需帳號或權杖。我知道免費 tunnel
  開課時可能出現權限卡、手機上可能靜默等待；交接時提醒我第一次真的開課才是 live
  測試，不要保證權限卡不會再出現。Pro／named tunnel 等我開口再說。
- **AI：用 Muse 本身**，透過本機 bridge。不用外部 AI、不需我給 API
  key。永遠不要叫我把密碼、權杖或金鑰貼到聊天室；Pro 權杖若日後要加，只能貼進主控台
  Settings 欄位，由主控台存進 `.env`。

即使略讀程序，這些也不可違反：

- **從 clone 以 editable 安裝**（`pip install -e
  ./simple-ars -e ./simple-ars/console`），絕不從
  PyPI——範例題組與 AI 出題規則靠這個。裝最新版；README
  表格是「tested with」，比它新沒關係——只有 `core_ok`
  不是 true 或 `api_version` 不是 1 才停下來，並報告實際安裝的版本。
- 主控台第一次啟動**之前**種好 `settings.json`／`.env`：複製
  `reference/settings.example.json` 與
  `reference/env.example`（之後只改 `ui_language`）；`.env`
  權限 0600，只放 AI bridge 的鍵——無外部金鑰、無 Pinggy 權杖。
- **主控台只能用 `start_console.sh` 由 agent 啟動，絕不能用
  systemd**（須繼承 egress proxy；乾淨的
  `NO_PROXY=127.0.0.1,localhost`、絕對路徑
  `--data-dir`）。systemd 只給 shim 與 AI
  bridge。**絕不能把主控台、shim、bridge 用 tunnel 公開**——只有
  engine 能經主控台自己的 tunnel 對外，讓聽眾加入、講者開講者頁。
- 依 `reference/hooks/prompts.md` 建四個
  hooks（health、wake、AI bridge、send-files），閒置／VM
  更換後自我修復，檔案送到這個主聊天室。
- space 顯示**主控台自己的頁面，bundle 逐位元組相同**，加參考程式的
  `host.js` 與兩個 actions。不要重做畫面、不要改 bundle。
- **建置期間不要做任何連線測試**——目標零張權限卡。不要開課、啟動 tunnel、跑
  gate／公開連結檢查或探測 Pinggy／Cloudflare／公開網址；AI
  不做外部測試，只查本機 bridge。無可避免的安裝／系統卡：出現前先告訴我，提醒核准最寬
  scope。
- **只做本機驗證**，照程序清單（localhost
  healthz、`api_version`／`version.json` 相符、hosted
  Settings 隱藏、種子／題組／範例、本機 AI 檢查、saveFile
  本機檔案送到這個聊天室、space audit）。第一次真的開課才是 live 測試：開課
  gate、聽眾公開投票、手機講者頁提示、權限提醒、停止後報告/zip
  在那之前都是**未驗證**——交接時逐項點名並附免費 Pinggy
  權限卡提醒；每項誠實標示通過／失敗／**未驗證**。
- **乾淨交接**：題組為零（清掉你的測試題組／紀錄／匯出；不要預加範例，歡迎畫面會提供、我自己加），tunnel
  留在 Pinggy Free，沒有課程進行中，沒有種入權杖。

其餘用程序預設值並告訴我你選了什麼；只有真的需要我決定時才問。最後給程序規定的交接報告：安裝的版本、驗證清單（未驗證逐項點名）、權限卡張數（目標零張）、乾淨交接確認。報告用繁體中文。
```
