# Format　只改格式

1. Inspect 來源與正式規範或範本。建立 Profile 並記錄衝突。若要求更名章名、移動或重寫正文，列為待確認。
2. 使用 `edit_docx.py --mode format` 對副本變更已確認欄位。保留段落文字、圖片、公式、表格、註腳、修訂與其它物件。超出 CLI 支援的版面依 [物件保留](../formatting/layout-preservation.md) 局部處理。
3. 執行 `compare_format.py`、`validate_docx.py --original`，再按 [視覺驗證](../formatting/visual-validation.md) 逐頁核對。報告列出實際落差、待人工處理和可靠性限制。
