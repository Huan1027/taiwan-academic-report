# Revise　指定範圍修訂

以 manifest 保護原稿。先讀原稿與指定意見，圈定可改段落及處理理由。教師意見使用 [追蹤表](advisor-feedback.md)。發現可能與規範或證據衝突時，附條文或資料定位並標記需確認。

`inspect_docx.py` 的段落 ID 與確認的原文片段可用於 [替換計畫](../../assets/templates/revise-plan.example.json)。`edit_docx.py --mode revise` 只修改同一純文字 run 的唯一目標，保留其它部件。跨 run 或欄位、修訂物件用原生 Word 工具並另核對。編輯完成逐項記錄原文、修改後內容、位置、意見 ID 與理由，驗證後封存版本。
