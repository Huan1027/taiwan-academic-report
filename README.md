# taiwan-academic-report v1.0.0

適用 Codex 與 Claude Code 的台灣繁體中文學術報告技能。從整理研究證據、撰寫或審查報告，到套用格式與查證引用，保留資料來源、原稿雜湊和修訂紀錄。

支援專題成果書、競賽報告、課程報告、碩士論文、期刊論文、技術報告、研究計畫及實驗報告。[技能入口](SKILL.md) · [五種使用情境](assets/examples/modes.md) · [實測驗收](acceptance.md)

## 快速開始

```sh
git clone https://github.com/Huan1027/taiwan-academic-report.git
cd taiwan-academic-report
```

### 安裝到研究專案

以下指令在剛下載的技能目錄執行。請先指定一個已存在的研究專案資料夾。驗收環境為 Windows、Python 3.12 及 Codex CLI。若 `python` 指向其他版本，請改用你的 Python 3.12 執行檔。[相容性與待驗項目](acceptance.md)

**Windows PowerShell**

```powershell
python -m venv .venv
$AcademicPython = (Resolve-Path .venv\Scripts\python.exe).Path
$ResearchProject = 'C:\Research\my-report'
& $AcademicPython -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File installers/install.ps1 -Platform both -Scope project -Project $ResearchProject -Python $AcademicPython -DryRun
powershell -ExecutionPolicy Bypass -File installers/install.ps1 -Platform both -Scope project -Project $ResearchProject -Python $AcademicPython
& $AcademicPython scripts/doctor.py --workspace $ResearchProject
```

**Linux／macOS**

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
ACADEMIC_REPORT_PYTHON="$PWD/.venv/bin/python" sh installers/install.sh --platform both --scope project --project /path/to/research --dry-run
ACADEMIC_REPORT_PYTHON="$PWD/.venv/bin/python" sh installers/install.sh --platform both --scope project --project /path/to/research
.venv/bin/python scripts/doctor.py
```

單平台選 `codex` 或 `claude`。專案層級安裝至專案中的 `.agents/skills` 或 `.claude/skills`。明確需要使用者層級時指定 `-Scope user` 或 `--scope user`，目錄改為使用者家目錄下相同相對位置。從專案啟動新工作階段。Codex 可用 `$taiwan-academic-report` 選取，Claude Code 可用 `/taiwan-academic-report`。 [Agent Skills 規格](https://agentskills.io/specification) · [Codex 安裝位置](https://developers.openai.com/api/reference/cli) · [Claude Code 技能](https://code.claude.com/docs/en/skills)

安裝器使用同一發布來源，複製後逐檔核對 SHA-256。相同版本重跑會辨識已安裝。授權更新用 `-Replace` 或 `--replace`。本機已改或非本套件安裝時先保留現況。上游獨立存在，可用 `resolve_upstream.py` 檢查內容。解除安裝使用同版本的原始發布來源與 `installers/uninstall.ps1`，或 `python installers/manage_skill.py uninstall`，沿用平台、範圍和專案參數並先做 dry-run。解除時已變更或未追蹤檔案會保留。

選配功能可使用 `python -m pip install -c requirements-lock.txt ".[pdf,science]"`，或在 Windows 自行允許 Word COM 時用 `python -m pip install -c requirements-lock.txt ".[word]"`。Microsoft Word、LibreOffice、Poppler、Tesseract 與字型由環境自行提供。可在已安裝 Python 套件時執行 `python -m taiwan_academic_report doctor`。技能讀取位置和套件安裝機制各自運作。

## 在 Codex 或 Claude Code 叫用

安裝完成後，從安裝時指定的研究專案資料夾開啟工作階段。以下提示貼到 AI 的對話輸入框。檔名請換成你專案裡的實際路徑。

### Codex

1. 在 Codex 桌面版或 VS Code 的 Codex 擴充套件開啟研究專案。若用終端機，在研究專案目錄執行 `codex`。
2. 在對話開頭輸入 `$taiwan-academic-report`。Codex CLI 或 VS Code 擴充套件也可輸入 `$` 選取技能，或用 `/skills` 查看清單。
3. 接著寫下要做的事、來源檔案和交付物，再送出。

```text
$taiwan-academic-report 請用 Review 模式審查 report.docx 的論證、證據與引用。保留原稿，交付審查結果與優先修正清單。
```

[Codex 官方技能叫用說明](https://learn.chatgpt.com/docs/build-skills)

### Claude Code

1. 在原本的研究專案目錄啟動 `claude`。
2. 在 Claude Code 輸入 `/taiwan-academic-report`，空一格接上任務描述。也可以先輸入 `/`，在選單中搜尋技能名稱。

```text
/taiwan-academic-report 請用 Write 模式，依 research-notes.md 和 系所格式.pdf 起草繁體中文專題報告。缺少的證據請標待補充，交付 Word 與 Markdown。
```

[Claude Code 官方技能叫用說明](https://code.claude.com/docs/en/skills)

### 提示裡要交代什麼

附上來源檔案路徑、報告用途、允許修改的範圍和你要的輸出格式。有學校規範或教師意見時一併指定。可以直接說明需求，也可以明示模式。

| 想做的事 | 提示重點 |
| --- | --- |
| `Review` 審查 | 指定要檢查的論證、證據、引用或格式，交代是否保留原稿。 |
| `Write` 寫作 | 提供研究筆記、資料和格式要求，指定 Word 或 Markdown 等輸出。 |
| `Revise` 修訂 | 提供原稿和教師意見，列明哪些章節可改。 |
| `Format` 排版 | 提供 Word 範本或規範，說明需保留的文字、圖片及表格。 |
| `Full` 完整處理 | 列出資料和寫作範圍，說明是否要查證文獻、套用格式與交付驗證紀錄。 |

任務輸出預設放在研究專案的 `.academic-report/runs/<task-id>/`。找不到技能時，確認相應的 `.agents/skills/taiwan-academic-report/SKILL.md` 或 `.claude/skills/taiwan-academic-report/SKILL.md` 位於研究專案，再重新開啟工作階段。

## 任務操作

在研究工作目錄啟動指令或透過 `--workspace` 指定該目錄。每種模式先以 `create_manifest.py ID --mode <mode> --input <file>` 建立 `.academic-report/runs/ID/`。可重複列輸入。先使用 `--help` 查工具參數。下列 `<scripts>` 為技能的 scripts 目錄，`<run>` 為該任務目錄。可將 `python` 替換成隔離環境直譯器。

| 模式 | 可執行流程 |
|---|---|
| Review | `python <scripts>/inspect_docx.py report.docx`。依結果填寫 [審查 JSON](assets/examples/review.example.json)，執行 `python <scripts>/records.py review findings.json --out <run>/review-result.json --markdown <run>/review-report.md` |
| Write | `python <scripts>/resolve_profile.py --mode write --report-type capstone --name Capstone --out <run>/report-profile.yaml`。填寫 [草稿](assets/templates/draft.example.json)，執行 `python <scripts>/edit_docx.py --mode write --draft draft.json --profile <run>/report-profile.yaml --out <run>/output/report-v001.docx` |
| Revise | `python <scripts>/records.py advisor-extract report.docx --out <run>/advisor.json`。核對意見與段落後，以 `python <scripts>/edit_docx.py --mode revise --input report.docx --plan plan.json --out <run>/output/report-v001.docx` 套用 [局部計畫](assets/templates/revise-plan.example.json) |
| Format | `python <scripts>/resolve_profile.py --mode format --report-type technical-report --name Design --template school.docx --existing report.docx --out <run>/report-profile.yaml`。用 `edit_docx.py --mode format --input report.docx --profile <run>/report-profile.yaml --out <run>/output/report-v001.docx` 後執行 `compare_format.py` 與 `validate_docx.py --original report.docx` |
| Full | 從 [整合流程](references/workflows/full.md) 依序做證據、審查及核准修訂。以 `python <scripts>/edit_docx.py --mode full --input report.docx --profile <run>/report-profile.yaml --plan plan.json --out <run>/output/report-v001.docx` 套用。若為新稿，改用 `--draft draft.json` 搭配 Profile。 |

`verify_citations.py` 預設離線。公開識別碼可用 `--online --public-bibliography`，網路結果與主張支持會分別記錄。用 `analyze_data.py` 與 `generate_figures.py` 處理統計和圖表。研究證據在 `evidence-index.json`。新稿可加 `edit_docx.py --markdown <run>/output/report-v001.md`，修訂可加 `--change-log <run>/change-log.md`。PDF 透過 `render_docx.py` 產生，受渲染器環境限制。用 `create_manifest.py ID --finalize --output output/report-v001.docx` 結案，輸出路徑相對任務目錄。

所有自動化的報告寫作內容由代理依研究證據建立，CLI 負責資料契約及確定性產出。複雜 Word 格式或跨 run 修訂採原生 Word 操作，再依 [文件保留](references/formatting/layout-preservation.md) 及 [版面驗證](references/formatting/visual-validation.md) 核對。學校及第三方授權記錄見 [上游查核](references/upstream-integration.md) 與 [授權](THIRD_PARTY_NOTICES.md)。

### 用內建範例產生一份 Word 報告

在技能目錄執行以下 PowerShell 指令。範例會在指定的研究專案建立一個獨立任務，輸出合成資料的 Word 與 Markdown。

```powershell
$DemoId = 'write-demo-' + [guid]::NewGuid().ToString('N')
$Draft = (Resolve-Path 'assets/templates/draft.example.json').Path
$Task = & $AcademicPython scripts/create_manifest.py --workspace $ResearchProject $DemoId --mode write --input $Draft | ConvertFrom-Json
$Profile = Join-Path $Task.run_dir 'report-profile.yaml'
$Word = Join-Path $Task.run_dir 'output/report-v001.docx'
$Markdown = Join-Path $Task.run_dir 'output/report-v001.md'
& $AcademicPython scripts/resolve_profile.py --workspace $ResearchProject --mode write --report-type capstone --name '合成示範' --out $Profile
& $AcademicPython scripts/edit_docx.py --workspace $ResearchProject --mode write --draft $Draft --profile $Profile --out $Word --markdown $Markdown
& $AcademicPython scripts/validate_docx.py --workspace $ResearchProject $Word
& $AcademicPython scripts/create_manifest.py --workspace $ResearchProject $DemoId --finalize --output output/report-v001.docx --output output/report-v001.md
```

## 功能與資料範圍

- **格式優先序**依正式規範、相容的明確要求、Word 範本、既有稿件、已確認 Profile、通用備援決定。衝突與待確認欄位保留來源。
- **文獻和資料**可在本機處理。只有明確開啟查詢時才向書目服務送出公開識別碼。統計與圖表輸出保留資料性質及來源。
- **PDF 與掃描文件**的能力依本機工具而定。Word／LibreOffice 提供 DOCX 渲染，Tesseract 提供選配 OCR，版面仍需逐頁檢查。
- **工作檔與原件**建議放在研究專案。此儲存庫中的範例採合成資料。

## 驗證指令

```powershell
& $AcademicPython -m pip install -r requirements-test.txt
& $AcademicPython -m pytest
& $AcademicPython -m pip check
& $AcademicPython -m compileall -q scripts installers tests
```

在 POSIX 將 `& $AcademicPython` 改成 `.venv/bin/python`。離線 pytest 預設無對外請求。要跑選配公開書目煙霧測試，先設定 `ACADEMIC_REPORT_LIVE=1`，再跑 `python -m pytest -m live`。代理行為評估具體輸入及預期保護條件見 [測例](tests/evals/README.md)，安裝同時檢查 CLI 與實際客戶端的可用性。

## 授權

本專案採 MIT 授權。[LICENSE](LICENSE) · [第三方來源與授權](THIRD_PARTY_NOTICES.md) · [版本紀錄](CHANGELOG.md)
