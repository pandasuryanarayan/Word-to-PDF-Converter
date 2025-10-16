import os
import zipfile
import tempfile
import xml.etree.ElementTree as ET
from flask import Flask, render_template, request, send_from_directory, jsonify
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT, TA_JUSTIFY
from reportlab.lib.units import inch
from reportlab.lib import colors

# Flask setup
app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['CONVERTED_FOLDER'] = 'converted'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['CONVERTED_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'docx'}

# Namespaces
NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def docx_to_pdf(docx_path, pdf_path, title="Converted Document"):
    """Custom DOCX → PDF engine"""
    with zipfile.ZipFile(docx_path) as docx:
        # document.xml
        document_xml = docx.read("word/document.xml").decode("utf-8")

        # Relationships for images
        rels = {}
        if "word/_rels/document.xml.rels" in docx.namelist():
            rels_xml = docx.read("word/_rels/document.xml.rels").decode("utf-8")
            rels_root = ET.fromstring(rels_xml)
            for rel in rels_root.findall("Relationship", {"": "http://schemas.openxmlformats.org/package/2006/relationships"}):
                r_id = rel.attrib.get("Id")
                target = rel.attrib.get("Target")
                if r_id and target.startswith("media/"):
                    rels[r_id] = "word/" + target

        # Media files
        media_files = {f: docx.read(f) for f in docx.namelist() if f.startswith("word/media/")}

    root = ET.fromstring(document_xml)
    styles = getSampleStyleSheet()
    normal = styles["Normal"]

    story = []

    # Walk body
    for child in root.findall(".//w:body/*", NS):
        if child.tag.endswith("p"):  # Paragraph
            runs = []
            align = child.find(".//w:jc", NS)
            alignment = TA_LEFT
            if align is not None:
                val = align.attrib.get(f"{{{NS['w']}}}val")
                if val == "center": alignment = TA_CENTER
                elif val == "right": alignment = TA_RIGHT
                elif val == "both": alignment = TA_JUSTIFY

            style = ParagraphStyle("custom", parent=normal, alignment=alignment)

            for run in child.findall(".//w:r", NS):
                txt = "".join([t.text for t in run.findall(".//w:t", NS) if t.text])
                if not txt:
                    continue
                bold = run.find(".//w:b", NS) is not None
                italic = run.find(".//w:i", NS) is not None
                underline = run.find(".//w:u", NS) is not None

                frag = txt
                if bold: frag = f"<b>{frag}</b>"
                if italic: frag = f"<i>{frag}</i>"
                if underline: frag = f"<u>{frag}</u>"
                runs.append(frag)

            if runs:
                story.append(Paragraph(" ".join(runs), style))
                story.append(Spacer(1, 6))

        elif child.tag.endswith("tbl"):  # Table
            rows = []
            for row in child.findall(".//w:tr", NS):
                cells = []
                for cell in row.findall(".//w:tc", NS):
                    texts = []
                    for para in cell.findall(".//w:p", NS):
                        runs = []
                        for run in para.findall(".//w:r", NS):
                            txt = "".join([t.text for t in run.findall(".//w:t", NS) if t.text])
                            if txt:
                                runs.append(txt)
                        if runs:
                            texts.append(" ".join(runs))
                    cells.append("\n".join(texts))
                rows.append(cells)

            if rows:
                table = Table(rows)
                table.setStyle(TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                    ("VALIGN", (0, 0), (-1, -1), "TOP")
                ]))
                story.append(table)
                story.append(Spacer(1, 12))

        # Images
        drawings = child.findall(".//w:drawing", NS)
        for drawing in drawings:
            blip = drawing.find(".//a:blip", NS)
            if blip is not None:
                embed_id = blip.attrib.get(f"{{{NS['r']}}}embed")
                if embed_id in rels:
                    img_path = rels[embed_id]
                    if img_path in media_files:
                        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
                            tmp.write(media_files[img_path])
                            tmp_path = tmp.name
                        story.append(Image(tmp_path, width=2*inch, height=2*inch))
                        story.append(Spacer(1, 12))

    # Build PDF
    doc = SimpleDocTemplate(pdf_path, title=title, author="Word to PDF Converter", subject="DOCX to PDF Conversion")
    doc.build(story)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400

    if file and allowed_file(file.filename):
        # ✅ Keep original filename (spaces & parentheses allowed)
        filename = file.filename  

        # Save DOCX in uploads folder
        upload_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(upload_path)

        # Same base name, change extension to .pdf
        output_name = os.path.splitext(filename)[0] + ".pdf"
        output_path = os.path.join(app.config['CONVERTED_FOLDER'], output_name)

        try:
            # Pass PDF metadata title = base name
            docx_to_pdf(upload_path, output_path, title=os.path.splitext(filename)[0])
        except Exception as e:
            return jsonify({'error': str(e)}), 500

        # ✅ Return original-style filename in download URL
        return jsonify({'download_url': f"/download/{output_name}"})

    return jsonify({'error': 'Invalid file format'}), 400

@app.route('/download/<path:filename>')
def download_file(filename):
    return send_from_directory(app.config['CONVERTED_FOLDER'], filename, as_attachment=True)

if __name__ == '__main__':
    app.run(debug=True)
