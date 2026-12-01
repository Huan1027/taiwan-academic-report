"""Extract page text, geometry and available tables from a PDF; optional local OCR."""
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

from pypdf import PdfReader

from common import cli, read, sha, run_cmd


def reader(payload):
    document = PdfReader(io.BytesIO(payload), strict=True)
    if document.is_encrypted:
        raise ValueError("加密 PDF 需使用者先提供可讀副本")
    if len(document.pages) > 500:
        raise ValueError("單次最多 500 頁")
    return document


def ocr_page(source, number, progress, language, tools):
    poppler, tesseract = tools
    prefix = progress / f"page-{number}"
    run_cmd([poppler, "-f", str(number), "-l", str(number), "-r", "200", "-scale-to", "2200", "-png",
             "-singlefile", str(source), str(prefix)])
    result = run_cmd([tesseract, str(prefix.with_suffix(".png")), "stdout", "-l", language, "tsv"])
    import csv
    rows = csv.DictReader(io.StringIO(result.stdout.decode("utf-8")), delimiter="\t")
    groups = {}
    values = []
    for row in rows:
        if row.get("text", "").strip() and float(row["conf"]) >= 0:
            group = tuple(row[key] for key in ("block_num", "par_num", "line_num"))
            groups.setdefault(group, []).append(row["text"])
            values.append(float(row["conf"]))
    return "\n".join(" ".join(items) for items in groups.values()), (
        round(sum(values) / len(values), 2) if values else None)


def execute(args):
    payload = read(args.input)
    doc = reader(payload)
    plumber = None
    try:
        import pdfplumber
    except ImportError:
        tables_status = "缺少選配 pdfplumber"
    else:
        plumber = pdfplumber.open(io.BytesIO(payload))
        tables_status = "依可偵測邊線與排列擷取，需核對原頁"
    tools = (shutil.which("pdftoppm"), shutil.which("tesseract")) if args.ocr else (None, None)
    results = []
    try:
        from common import plain_path
        workspace = plain_path(args.workspace)
        with tempfile.TemporaryDirectory(prefix=".academic-ocr-", dir=workspace) as tmp:
            progress = Path(tmp)
            source = progress / "source.pdf"
            if all(tools):
                source.write_bytes(payload)
            for number, page in enumerate(doc.pages, 1):
                value = page.extract_text() or ""
                method = "text-layer"
                confidence = None
                failure = None
                if not value.strip():
                    method = "unresolved"
                    failure = "頁面無可讀文字層"
                    if all(tools):
                        try:
                            value, confidence = ocr_page(source, number, progress, args.language, tools)
                            if value.strip():
                                method = "OCR-unverified"
                                failure = "OCR 結果須核對原頁"
                        except (OSError, subprocess.SubprocessError):
                            failure = "OCR 執行失敗或逾時，請核對語言包"
                    elif args.ocr:
                        failure += "，缺少 pdftoppm 或 Tesseract"
                tables = None
                words = None
                if plumber is not None:
                    parsed = plumber.pages[number - 1]
                    try:
                        tables = [{"bbox_pt": list(table.bbox), "rows": table.extract()}
                                  for table in parsed.find_tables()]
                        words = parsed.extract_words()
                    finally:
                        parsed.close()
                results.append({"page": number, "text": value, "method": method, "confidence": confidence,
                                "note": failure, "media_box_pt": [float(item) for item in page.mediabox],
                                "crop_box_pt": [float(item) for item in page.cropbox], "rotation": page.rotation,
                                "tables": tables, "word_boxes": words})
    finally:
        if plumber is not None:
            plumber.close()
    return {"status": "PASS" if results and all(item["method"] == "text-layer" for item in results) else "UNVERIFIED",
            "sha256": sha(payload), "tables_status": tables_status, "pages": results,
            "unresolved": ["Word 樣式、樣式繼承、公式與欄位語意需另以 Word 或正式規範確認"]}


def setup(parser):
    parser.add_argument("input", type=Path)
    parser.add_argument("--ocr", action="store_true", help="明確允許本機 Poppler/Tesseract OCR")
    parser.add_argument("--language", choices=("chi_tra", "eng", "chi_tra+eng"), default="chi_tra+eng")


if __name__ == "__main__":
    raise SystemExit(cli(__doc__, execute, setup))
