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
- AI 文字雲分組、姓名檢查、結案報告摘要都用 Muse 自己的 AI（文件裡的 bridge 做法），不要要求我提供任何外部 API key。
- 不要把任何密碼、token 或金鑰要求我貼在對話裡；真的需要時請用安全輸入方式。
- 只有真的需要我做選擇時才問我，其他用文件裡的預設值，並告訴我你選了什麼。
- 最後請實際跑完整個端到端測試（開課、投票、AI 分組、結束、報告傳到聊天室、AI 出題含 PDF 上傳），並誠實回報每一項的結果，不要只說「應該可以」。
```