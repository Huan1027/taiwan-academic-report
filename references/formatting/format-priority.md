# 格式配置與溯源

1. 本次適用的正式規範。
2. 相容的教師與使用者明確要求。
3. 本次提供的 Word 範本。
4. 既有報告的實際格式。
5. 已確認且明確選用的 Profile。
6. 技能通用備援。

依 [來源範例](../../profiles/custom.example.yaml) 將解讀後的要求逐欄正規化，並用 `provenance` 對應每個點分隔欄名的來源位置、方法和狀態。同順位矛盾、最高順位未核可和缺值保留 null。不同順位衝突保存所有候選與理由。確認後以新 Profile 更新，保留原紀錄。

`resolve_profile.py --source` 可重複提供，Word 可用 `--template` 或 `--existing`。草稿 Profile 可引用 [備援](../../profiles/default.yaml)，是技能自行提供的一般 A4 格式。既有文件的自動修改跳過備援欄位。任務輸出為 `report-profile.yaml` 和 `format-sources.json`。
