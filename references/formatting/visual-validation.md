# 文件版面驗證

`render_docx.py --out output/report-v001.pdf --previews renders --json-out render-result.json` 會從安全副本嘗試 Word COM 或 LibreOffice。需要本機 Poppler 才可輸出逐頁 PNG。含主動內容或需更新外部來源的套件保持 UNVERIFIED。缺少引擎時仍可執行結構比對。

逐頁讀讀者可見的圖像，核對空白頁、文字溢出或重疊、表格邊界、圖片裁切與比例、分節和雙欄、圖表說定位、頁碼頁首頁尾字型及非預期換頁。把觀察記錄和圖檔 SHA-256 寫入 [檢查表](../../assets/templates/visual-checklist.example.json)，用 `validate_docx.py --render-report … --visual-checklist …` 核對。逐項標示 PASS、FAIL、UNVERIFIED 或 N/A。
