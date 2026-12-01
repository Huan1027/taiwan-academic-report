"""Generate clearly synthetic, no-personal-data test documents."""
import io

from docx import Document
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from ooxml import archive_bytes, docx_package, xml
from docx_tools import serialize


def element(tag, attributes=None, value=None):
    item = OxmlElement(tag)
    for key, data in (attributes or {}).items():
        item.set(qn(key), data)
    item.text = value
    return item


def docx_fixture(path, multi=False, complex_objects=False, template=False):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21)
    sec.page_height = Cm(29.7)
    sec.left_margin = Cm(2.54)
    sec.right_margin = Cm(2.54)
    sec.top_margin = Cm(2.54)
    sec.bottom_margin = Cm(2.54)
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.paragraph_format.line_spacing = 1.5
    fonts = normal.element.get_or_add_rPr().get_or_add_rFonts()
    fonts.set(qn("w:eastAsia"), "新細明體")
    doc.add_heading("Synthetic laboratory example", 1)
    methods = doc.add_paragraph("Scope target describes source evidence.")
    doc.add_paragraph("Sibling paragraph must remain unchanged.")
    if complex_objects:
        sec.header.paragraphs[0].text = "SYNTHETIC HEADER"
        footer = sec.footer.paragraphs[0]
        footer.add_run("Page ")
        footer._p.append(element("w:fldSimple", {"w:instr": "PAGE"}))
        img = io.BytesIO()
        Image.new("RGB", (80, 48), (25, 102, 122)).save(img, format="PNG")
        img.seek(0)
        doc.add_picture(img, width=Cm(2))
        doc.add_paragraph("Figure 1. Synthetic sample", "Caption")
        math = doc.add_paragraph()
        math._p.append(parse_xml(f'<m:oMath {nsdecls("m")}><m:r><m:t>x=2</m:t></m:r></m:oMath>'))
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).merge(table.cell(0, 1)).text = "Synthetic table heading"
        table.cell(1, 0).text = "Volume (mL)"
        table.cell(1, 1).text = "2"
        table.rows[0]._tr.get_or_add_trPr().append(element("w:tblHeader"))
        comment = doc.add_comment(methods.runs[0], "Clarify the sample scope.", author="Synthetic advisor", initials="SA")
        assert comment.comment_id == 0
    if multi:
        next_sec = doc.add_section(WD_SECTION.NEW_PAGE)
        cols = next_sec._sectPr.find(qn("w:cols"))
        cols.set(qn("w:num"), "2")
        doc.add_paragraph("Two-column follow-up.")
    doc.save(path)
    if template:
        # .dotx carries a template content type. python-docx inspection falls back to raw OOXML.
        _, contents = docx_package(path)
        content = xml(contents["[Content_Types].xml"])
        for item in content:
            if item.get("PartName") == "/word/document.xml":
                item.set("ContentType", "application/vnd.openxmlformats-officedocument.wordprocessingml.template.main+xml")
        contents["[Content_Types].xml"] = serialize(content)
        path.write_bytes(archive_bytes(contents))
    return path


def pdf_fixture(path):
    canvas = Canvas(str(path), pagesize=A4, invariant=1)
    canvas.setFont("Helvetica-Bold", 18)
    canvas.drawString(56, 776, "Synthetic Formatting Guide")
    canvas.setFont("Helvetica", 12)
    canvas.drawString(56, 750, "Section 1. Use A4 and a 2.54 cm page margin.")
    canvas.drawString(56, 726, "Demonstration requirements for automated tests.")
    for x in (56, 230, 330):
        canvas.line(x, 630, x, 692)
    for y in (630, 661, 692):
        canvas.line(56, y, 330, y)
    for xy, value in [((69, 673), "Field"), ((244, 673), "Value"), ((69, 642), "Body font"),
                      ((244, 642), "12 pt")]:
        canvas.drawString(*xy, value)
    canvas.showPage()
    canvas.save()
    return path
