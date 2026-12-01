"""Isolated Word/LibreOffice PDF rendering and local preview generation."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from common import plain_path, read, run_cmd, save, sha, target
from extract_pdf import reader
from ooxml import docx_package, risk_items


def word_available():
    if os.name != "nt":
        return False
    import importlib.util
    import winreg
    if importlib.util.find_spec("win32com") is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application\CLSID"):
            return True
    except OSError:
        return False


def libreoffice():
    for name in ("soffice", "libreoffice", "soffice.com"):
        if found := shutil.which(name):
            return found
    common = [Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")]
    if os.name == "nt":
        for env in ("ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(env):
                common.append(Path(os.environ[env]) / "LibreOffice/program/soffice.com")
    return next((str(path) for path in common if path.is_file()), None)


def word_export(source, destination):
    import win32com.client
    application = win32com.client.DispatchEx("Word.Application")
    document = None
    update = None
    try:
        application.AutomationSecurity = 3
        application.DisplayAlerts = 0
        application.Visible = False
        update = application.Options.UpdateLinksAtOpen
        application.Options.UpdateLinksAtOpen = False
        document = application.Documents.Open(FileName=str(source), ConfirmConversions=False, ReadOnly=True,
                                              AddToRecentFiles=False, Visible=False, NoEncodingDialog=True)
        document.ExportAsFixedFormat(OutputFileName=str(destination), ExportFormat=17)
    finally:
        try:
            if document is not None:
                document.Close(SaveChanges=0)
        finally:
            try:
                if update is not None:
                    application.Options.UpdateLinksAtOpen = update
            finally:
                application.Quit(SaveChanges=0)


def lo_export(executable, source, work):
    profile = work / "profile"
    user = profile / "user"
    user.mkdir(parents=True)
    (user / "registrymodifications.xcu").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
        '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
        '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item>'
        '<item oor:path="/org.openoffice.Office.Writer/Content/Update">'
        '<prop oor:name="Link" oor:op="fuse"><value>0</value></prop></item></oor:items>',
        encoding="utf-8")
    run_cmd([executable, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--nologo",
             "--nodefault", "--norestore", "--convert-to", "pdf:writer_pdf_Export", "--outdir",
             str(work), str(source)], timeout=120)


def render(path, output, workspace, engine="auto", previews=None):
    data, parts = docx_package(path)
    blockers = risk_items(parts)
    if blockers:
        return {"status": "UNVERIFIED", "reason": "套件含主動內容、外部更新來源或未知欄位",
                "blocked": blockers, "visual_status": "UNVERIFIED"}
    dest = target(output, workspace)
    if dest.suffix.lower() != ".pdf":
        raise ValueError("渲染輸出須為 .pdf")
    if dest.exists():
        raise FileExistsError(dest)
    poppler = shutil.which("pdftoppm") if previews else None
    if previews:
        target(previews, workspace)
    available = {"word": word_available(), "libreoffice": libreoffice()}
    choices = ("word", "libreoffice") if engine == "auto" else (engine,)
    problems = {}
    with tempfile.TemporaryDirectory(prefix=".academic-render-", dir=plain_path(workspace)) as directory:
        work = Path(directory)
        source = work / "source.docx"
        source.write_bytes(data)
        pdf = source.with_suffix(".pdf")
        for choice in choices:
            if not available[choice]:
                problems[choice] = "渲染器或選配依賴未安裝"
                continue
            try:
                if choice == "word":
                    run_cmd([sys.executable, str(Path(__file__).resolve()), str(source), str(pdf)], timeout=120)
                else:
                    lo_export(available[choice], source, work)
                pdf_data = read(pdf)
                pages = len(reader(pdf_data).pages)
                if not pages:
                    raise ValueError("渲染結果沒有頁面")
                break
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                problems[choice] = f"{type(error).__name__} {error}"
                pdf.unlink(missing_ok=True)
        else:
            return {"status": "UNVERIFIED", "reason": "未產生可讀 PDF", "engines": problems,
                    "visual_status": "UNVERIFIED"}
        images = []
        notes = None
        if poppler:
            try:
                run_cmd([poppler, "-r", "120", "-scale-to", "1600", "-png", str(pdf), str(work / "page")],
                        timeout=120)
                files = sorted(work.glob("page-*.png"), key=lambda p: int(p.stem.partition("-")[2]))
                if len(files) != pages:
                    raise ValueError("頁面圖檔數量與 PDF 不符")
                for index, image in enumerate(files, 1):
                    candidate = target(previews / f"page-{index:03d}.png", workspace)
                    if candidate.exists():
                        raise FileExistsError(candidate)
                images = [{"page": index, "path": save(previews / f"page-{index:03d}.png", read(image), workspace),
                           "sha256": sha(read(image))} for index, image in enumerate(files, 1)]
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                notes = str(error)
        elif previews:
            notes = "缺少 Poppler pdftoppm"
        return {"status": "PASS", "rendered_pdf": save(dest, pdf_data, workspace), "engine": choice,
                "input_sha256": sha(data), "pdf_sha256": sha(pdf_data), "page_count": pages,
                "previews": images, "preview_note": notes, "engine_notes": problems,
                "visual_status": "UNVERIFIED"}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Internal Word COM worker needs input and output")
    source = plain_path(sys.argv[1])
    destination = plain_path(sys.argv[2])
    if (source.name != "source.docx" or destination != source.with_suffix(".pdf") or destination.exists()
        or not source.parent.name.startswith(".academic-render-") or risk_items(docx_package(source)[1])):
        raise SystemExit("Invalid or unsafe request for internal Word COM worker")
    word_export(source, destination)
