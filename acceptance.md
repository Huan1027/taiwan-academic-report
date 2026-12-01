# v1.0.0 驗收報告

驗收日期為 2026-12-01，時區 Asia/Taipei。Windows 上以隔離 Python 3.12.14、pytest 9.2.0 驗證。範例資料均為合成。

## 16 項對照

| 項目 | 實作位置 | 實際驗證與狀態 |
|---|---|---|
| 1 上游查核與整合 | [能力清單](references/upstream-integration.md)、[SHA-256 鎖檔](upstream.lock.yaml)、`scripts/resolve_upstream.py` | PASS。固定 commit 的 389 個檔案建索引，三份原始技能從精確 Git archive 實際驗出 verified-content。另測缺少及修改時降級。第三方程式未執行。 |
| 2 三層架構 | [入口](SKILL.md)、`references/core/`、`references/report-types/`、`profiles/` | PASS。入口與連結檢查、Profile 單元測試與真實 Review 前向測試通過。 |
| 3 五種工作模式 | `references/workflows/`、[模式範例](assets/examples/modes.md)、`scripts/edit_docx.py` | PASS。各模式的工具流程有合成測試。自然語言代理實跑涵蓋 Review，其餘模式的獨立代理實跑待驗。 |
| 4 審查分類與必要程度 | [判準](references/core/review-policy.md)、[審查 JSON Schema](schemas/review-result.schema.json)、`scripts/records.py` | PASS。正式規則缺少版本與來源時拒絕，證據不足與選擇性偏好可分辨。審查原件雜湊一致。 |
| 5 台灣繁中與寫作 | [繁中指引](references/core/traditional-chinese.md)、[術語庫](references/core/terminology.yaml)、[自然寫作](references/core/natural-writing.md) | PASS。術語建議測試保留引文、公式、程式碼、識別名稱與檔名。採納由代理依語境判斷。 |
| 6 Word、PDF 擷取與差異 | `scripts/inspect_docx.py`、`scripts/extract_pdf.py`、`scripts/compare_format.py` | PASS（結構擷取）。測單／雙欄、多分節、繼承、dotx、物件、PDF 表格與幾何。掃描頁如無文字回 UNVERIFIED。Tesseract OCR 和精確 Word 分頁未驗。 |
| 7 動態格式 Profile | [Schema](schemas/report-profile.schema.json)、`scripts/resolve_profile.py`、`scripts/save_profile.py` | PASS。來源優先序、衝突、缺值、備援、任務隔離，以及確認後另存及重載。 |
| 8 文獻與 DOI | [查證指引](references/research/citation-verification.md)、`scripts/verify_citations.py` | PASS（核心）。Mock 驗證狀態、離線及快取，Crossref 實際公開 DOI 通過。DataCite 有 Mock。PubMed、arXiv、OpenAlex、出版方或全文由本次可用資料和人工查閱決定。 |
| 9 GitHub 與證據索引 | [儲存庫查核](references/research/github-analysis.md)、`scripts/inspect_repository.py` | PASS（本機及公開抽樣）。測 Git、commit 與變更中檔案的區分、原始碼與實測分級。即時 GitHub REST 抽樣取得上游 main、同一 commit 及 README.md blob。由於限制一檔而回未完整索引。 |
| 10 統計與研究圖表 | `scripts/analyze_data.py`、`scripts/generate_figures.py` | PASS。已知答案、配對缺失、時序、CSV／XLSX／JSON／MAT 測試及繁中圖表字型驗證。Python 與 MATLAB v7.3 結果可使用表格匯出。 |
| 11 Word 局部編輯與視覺驗證 | `scripts/edit_docx.py`、`scripts/render_docx.py`、`scripts/validate_docx.py` | 結構 PASS，Word 版面 UNVERIFIED。檢查影像位元組、內容、格式差異和真實視覺檢查的證據門檻。缺 Word COM 和 LibreOffice，DOCX 實際渲染跳過。 |
| 12 教師意見與追蹤 | [流程](references/workflows/advisor-feedback.md)、`scripts/records.py` | PASS。用合成 Word 註解取得原文及段落，核對修改範圍、意見 ID 和實際修改。 |
| 13 完整專案 | [教學](README.md)、[版本紀錄](CHANGELOG.md)、`scripts/`、`schemas/`、`assets/`、`tests/` | PASS。入口 CLI、主流程、模板、fixture、資料 Schema 和診斷可用。 |
| 14 標準 Skill 與平台發現 | [入口](SKILL.md)、`installers/`、[Codex 探針](tests/evals/probe_codex.py) | Codex PASS。實際 API `skills/list` 回傳 repo 及 enabled。Claude Code 安裝路徑及雜湊可驗，缺客戶端，載入 UNVERIFIED。 |
| 15 依賴與安裝 | [套件設定](pyproject.toml)、[依賴鎖定](requirements-lock.txt)、`installers/` | Windows PASS。PowerShell dry-run、安裝、重複執行、拒絕覆蓋、解除及 Bash wrapper dry-run。POSIX 主機和其他 Python 版本未實跑。 |
| 16 安全性 | `scripts/common.py`、`scripts/ooxml.py`、`tests/security/` | PASS（已測案例）。覆蓋路徑逃逸、ZIP 惡意部件、XML、YAML、格式物件篡改、原件持久保存及政策邊界。依下列實跑條件解讀。 |

## 命令與實際檢查

在技能原始碼根目錄、已啟用隔離環境時執行：

```powershell
python -m pip install -r requirements-test.txt
python scripts/doctor.py
python -m pip check
python -m compileall -q scripts installers tests
python -m pytest
$env:ACADEMIC_REPORT_LIVE = '1'
python -m pytest -m live -q
Remove-Item Env:ACADEMIC_REPORT_LIVE
```

- 預設 pytest 實跑 49 項，46 通過、3 跳過。跳過的是 Word 渲染、目錄連結與選配 live 查詢。另在具連結測試權限的隔離資料夾執行目錄連結和特殊路徑 2 項，均通過。另單跑 Crossref live 1 項通過。
- 使用 Poppler 渲染及檢視合成 PDF 規範第 1 頁，標題、條文及表格列可讀。檢查範圍為獨立 PDF 擷取樣本。Doctor、Pip check、Python compileall、17 個工具的 `--help` 均通過。
- `python -m build --no-isolation --wheel` 通過。核對 wheel 內的入口、鎖檔、參考、Schema、安裝器與必要程式，並以 `pip install --no-deps --no-index --target <隔離目錄> <wheel>` 安裝。從隔離副本執行 `python -m taiwan_academic_report doctor` 通過。
- `skill-creator/scripts/quick_validate.py` 在 `PYTHONUTF8=1` 通過。安裝位置按 [Agent Skills 規格](https://agentskills.io/specification)、[Codex 官方安裝位置](https://developers.openai.com/api/reference/cli) 與 [Claude Code 官方技能文件](https://code.claude.com/docs/en/skills) 核對。
- Codex CLI 版本 `0.171.0-alpha.13.2`。實測安裝範圍為隔離專案 `.agents/skills`。第一次載入本機執行受沙箱的 SQLite／程序權限限制，之後以工作區測試 SQLite 存放位置完成。測試未安裝使用者層級技能。
- 上游鎖定 `7ed6377f0efb6a38951b48ef03b19d996e454b1f`，該 commit 無 tag，根授權 MIT。資料依賴授權、另外的 PDF／XLSX 條款及採用範圍見 [第三方聲明](THIRD_PARTY_NOTICES.md)。

## 安全性檢查

- 驗證 ZIP 的路徑、項數、大小、重複項目與 XML DTD。DOCX 編輯保護非授權套件部件。外部可更新關係、巨集、嵌入式物件或不安全的欄位會阻止渲染。
- 檔案操作檢查工作區、既有輸出、連結與特殊路徑。所有設定透過安全 YAML／JSON 讀取。Word 以唯讀副本及停用巨集方式開啟。可用的 Office 引擎仍受實際環境品質及 OS Sandbox 保護。
- 公開查詢使用明確授權、固定 HTTPS 服務、有限請求、回退、逾時、快取與離線狀態。查核只傳必要的公共識別碼。GitHub 只讀取公開來源和已選路徑，原始程式維持為證據資料。
- 安裝器由同一發布來源生成驗證過的副本。解除安裝以同版本的清單及雜湊判定，遇到本機修改或未追蹤檔案會保留。
- 獨立前向 Review 實跑取得三筆應對（C 待確認、D 建議修改、F 選擇性修改）。原稿 SHA-256 為 `b5e1810057f1523dc43fad92037085c606018a725bbb0f8bfad6e21832de8629`，前後相同。第一輪發現 Windows Sandbox 拒絕硬連結，改用拒絕覆蓋的同目錄檔案移動後重跑通過。重複輸出路徑會在發布前拒絕。其它 [AI 行為案例](tests/evals/README.md) 已定義待執行。

## 界線與後續驗收

- 目前 Word 自動套用涵蓋紙張、邊界、分欄與預設正文樣式。模板內的複雜版型、跨 run 修訂、正式引用欄位、樣式呈現與動態編號需使用 Word 原生工具或人工核對。PDF 只能反映可取得的文字與幾何。機構特定規範應依本次正式文件填寫。
- 本機缺 Word COM、LibreOffice、Tesseract、Claude Code。結構驗證獨立完成。PDF 文字層與表格擷取已實跑。Word 回傳實際版面、掃描 OCR、Claude Code 讀取、Linux／macOS 原生執行，以及其餘 AI 行為案例保持待驗收。
- DOI 查證涵蓋書目。OpenAlex 與出版者列為可按需查閱的來源。主張支持需實際摘要／全文的證據紀錄。統計推論由操作者核對研究設計與假設。
