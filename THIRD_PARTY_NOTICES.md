# 第三方來源與授權

本技能的程式與指引為獨立編寫，採 MIT。沒有隨附上游腳本、上游素材、字型、商用軟體或資料快照。

| 來源 | 查核與處理 |
|---|---|
| [上游固定快照](https://github.com/zLanqing/codex-claude-academic-skills/tree/7ed6377f0efb6a38951b48ef03b19d996e454b1f) | 根 MIT 著作權為 zLanqing。鎖檔追蹤三個獨立技能及授權文件的雜湊。 |
| 上游 README 認列 SNL-UCSB paper-writing、zouchenzhen thesis-defense-pptx、tfriedel claude-office-skills、K-Dense scientific-agent-skills 與 Gabberflast academic-pptx | 上游 README 的歸屬保留為來源線索。根 MIT 不代表對外部改編檔案、XSD、圖像或模板享有再散布權。 |
| 上游 scientific-toolkit 內的 pdf、xlsx | 兩份 LICENSE.txt 各明載專有條款。未重製、安裝或執行。 |
| 上游 office-academic 指出的 academic-pptx | 上游列為 proprietary 僅供觀念參考。未轉載其文章、指令或模板。 |

## Python Runtime

依賴個別安裝。常用直接依賴授權以發行版中 LICENSE 與 metadata 為準。

| 依賴 | 授權 |
|---|---|
| python-docx、PyYAML、jsonschema、openpyxl | MIT |
| lxml | BSD 類授權，wheel 內附 libxml2、libxslt 等條款 |
| pypdf、pandas、scipy | BSD-3-Clause，SciPy 發行版另記隨附元件的條款 |
| pdfplumber | 依發行版及[專案授權](https://github.com/jsvine/pdfplumber/blob/stable/LICENSE.txt) |
| numpy | BSD-3-Clause。Windows wheel metadata 並列 0BSD、MIT、Zlib 及 CC0-1.0 |
| defusedxml | Python Software Foundation License 2.0 |
| tzdata | Apache-2.0，時區資料有其來源條款 |
| matplotlib | Matplotlib 授權，源自 PSF 授權 |
| pywin32、pytest、reportlab | pywin32 為 PSF，pytest 為 MIT，ReportLab 為 BSD 類。詳見各發行版或 [PyPI 選配版](https://pypi.org/project/pywin32/311/) |

LibreOffice、Poppler、Tesseract、Microsoft Word 或字型屬環境選配，各按原授權取得。圖表內容與引用資料權利依原來源處理。
