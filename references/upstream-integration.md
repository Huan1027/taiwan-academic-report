# 上游整合與能力清單

來源為 GitHub `zLanqing/codex-claude-academic-skills`，固定 commit `7ed6377f0efb6a38951b48ef03b19d996e454b1f`，未見該 commit 的 tag。根授權 MIT，內含第三方條款。以工作樹空白的 Git 快照盤點 389 個檔案及 SHA-256。分別讀取三份 SKILL.md、根 README 與 LICENSE，檢視相關 references、scripts、assets，並盤點文件、程式、授權及二進位資源。以 [鎖檔](../upstream.lock.yaml) 為完整路徑索引。[GitHub 固定快照](https://github.com/zLanqing/codex-claude-academic-skills/tree/7ed6377f0efb6a38951b48ef03b19d996e454b1f)

| 類別 | research-writing-skill | office-academic-skill | scientific-toolkit-skill |
|---|---|---|---|
| 可用指引 | `references/paper-writing/` 的論證、章節目的與自查提問 | `references/report-structure.md` 的文獻來源標註和原稿副本策略 | 統計方法前提、MATLAB 種子與變數記錄、圖表軸單位及實測限制 |
| 跨平台調整 | LaTeX/Overleaf 與出版環境由任務決定 | PowerShell／PowerPoint COM 的 clone、export、overflow 限 Windows。Word 採獨立渲染工具 | MATLAB／Octave 依賴和程式環境須獨立驗證。圖表字型依平台查核 |
| 需額外實作 | zh-TW 術語、審查 A–F、教師意見處理和改稿範圍 | 任務 Profile、來源衝突、PDF 規範與 Word 物件完整性 | 本機版控證據、註冊資料比對、渲染證據與報告來源索引 |
| 不直接採用 | `author_profile/` 的作者偏好與固定壓縮幅度。消融方案依情境 | 簡中預設字型、雙份雙語／中文交付與固定答辯結構 | 光電／光纖為領域假設，TimesFM 或特定期刊樣式並非通用預設 |
| 需關注資源 | TikZ、期刊樣式及改編內容的授權與作者歸屬 | OOXML 腳本有 extractall，JS 轉檔與 PowerShell COM 保留關閉。academic-pptx 僅概念參考 | pdf 與 xlsx 目錄具專有授權。預測範例、外連查詢、套件自動安裝、授權不明圖片不納入 |

執行 `resolve_upstream.py` 檢查三份獨立技能是否存在且與鎖檔各部件相符。任務需讀哪個上游才核對並載入哪個入口：寫作可讀 research-writing，再選章節提問。Office 可讀 office-academic 的證據地圖及 OOXML 說明。統計可讀 scientific-toolkit 的統計與視覺化說明。依台灣用語、資料權限及任務模式解讀。這是條件式讀取參考文件，沒有跨代理呼叫或原生繼承。

鎖檔使用 Git blob 的精確位元組。若從已審查的本機 Git 複本取得來源，Windows 可用 `git -c core.autocrlf=false archive --format=zip --output reviewed-upstream.zip 7ed6377f0efb6a38951b48ef03b19d996e454b1f` 保留換行，再以 `resolve_upstream.py --root` 指向展開結果。請先核對授權及必要性。

本版僅採用工作流程概念，無自動執行第三方腳本，也未隨附上游內容。若要直接使用第三方腳本，需針對該版本另核對授權、來源與實際程式，再依本次授權執行。上游無法載入時，Word、PDF、研究與分析流程由本套件工具和參考指引完成。
