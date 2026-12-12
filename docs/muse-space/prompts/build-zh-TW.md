# 建立 Simple-ARS on Muse Space（繁體中文版）

把下面整段貼到你的 Muse 對話裡即可：

---

```text
請幫我建立「Simple-ARS on Muse Space」：把 simple-ars 即時投票系統完整架在 Muse space 裡，讓我能在 space 裡出題、用 AI 產生題目組、一鍵開課讓學生用手機投票，並在結束後自動收到結案報告。

建置文件在 simple-ars repo 裡（文件是英文的，這沒問題）：
https://github.com/samsonchen/simple-ars/tree/main/docs/muse-space

請先完整閱讀該目錄下的 README.md、architecture.md、specification.md、build-procedure.md，以及 reference/ 裡的參考程式碼，然後依照 build-procedure.md 的階段一步步建置，每個階段都做完該階段的驗證清單再繼續。reference/ 是已驗證可行的基準實作，請以它為基礎複製與調整；如果 Muse 平台現在已有更好的原生做法（例如檔案下載、tunnel、hook 機制有變化），請依 build-procedure.md 的 future-proofing 原則改用原生做法，但保持 specification.md 的介面契約，並告訴我你改了什麼。

語言要求：
- space 的介面（UI）全部使用繁體中文（台灣用語），包含按鈕、面板、提示與錯誤訊息。
- 跟我溝通也請用繁體中文。
- 題目組預設語言 zh-TW、具名模式；範例題目組也用繁體中文。

其他要求：
- 執行 clone 下來的 simple-ars 引擎與 tunnel（包含端到端測試開課）是我要求的建置內容的一部分。建置期間我會在場，以防出現核准卡片；如果卡片逾時，請告訴我哪一項測試未驗證，不要宣稱已通過。
- AI 文字雲分組、姓名檢查、結案報告摘要都用 Muse 自己的 AI（文件裡的 bridge 做法），不要要求我提供任何外部 API key。
- 不要把任何密碼、token 或金鑰要求我貼在對話裡；真的需要時請用安全輸入方式。
- 只有真的需要我做選擇時才問我，其他用文件裡的預設值，並告訴我你選了什麼。
- 題目組只用 simple-ars YAML 匯入／匯出（不要 JSON 匯入／匯出）；結案報告一律傳到我的主聊天室，space 按鈕請寫「傳到主聊天室」。
- 上課中面板請顯示已進行時間，不要顯示到期倒數，因為 Pinggy Pro 沒有固定場次到期時間。
- 開課後，space 不得顯示學生 QR code 或加入碼，但仍應顯示可點選的主持人與學生 URL 供分享；必須引導我開啟原版主持人畫面，由其第一頁顯示加入資訊，並在具名模式即時顯示加入的學生（匿名模式只顯示 QR 與加入碼）。
- AI 新建題目組與修改現有題目組都要支援 prompt 加圖片／PDF 上傳，並先給我提案預覽、由我在 space 接受或不接受；我接受前不得建立或更動任何題目組；我選的新建／修改模式與目標題目組必須保持到最終接受為止，且我可以一輪一輪繼續下 prompt（含附件）修訂提案。
- 最後請實際跑完整個端到端測試（開課、開啟主持人畫面、用手機掃該頁 QR 投票、AI 分組、結束、報告與壓縮檔送達主聊天室、重傳按鈕、無投票的空場次、AI 新建提案含 PDF 上傳並測試不接受與接受、AI 修改暫時題目組提案），並誠實回報每一項的結果，不要只說「應該可以」。
```