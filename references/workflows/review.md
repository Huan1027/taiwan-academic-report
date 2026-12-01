# Review　審查

1. 建立唯讀輸入的任務 manifest。用 inspect_docx.py 或 extract_pdf.py 逐節讀取。單次無法完整讀取時記錄覆蓋範圍與不可解析頁面。外部來源僅用於本次查證。
2. 確定適用的報告類型及規範，建立獨立 Profile。無正式規範時照實標記，技能備援僅供識別。核對論證、技術、資料、學術誠信、引用及版面。
3. 依 [審查判準](../core/review-policy.md) 建立逐列 JSON。用 `records.py review` 產生 `review-result.json` 與 `review-report.md`。例外與漏讀部分另在報告開頭記錄。
4. 結案重新核對來源雜湊。審查意見留在任務輸出，原始文件繼續唯讀。
