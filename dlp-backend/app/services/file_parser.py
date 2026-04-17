"""
DLP Backend - Dosya ve Olay Parser Servisi
Farkli dosya ve olay turlerini isler:
- Dosya: .txt, .pdf, .docx, .xlsx, resim (OCR)
- Olay: USB, Clipboard, Network (metin olarak gelir)
"""

import base64
import io
import logging
import os

logger = logging.getLogger("dlp.parser")

TEXT_EXTENSIONS = {".txt", ".csv", ".log", ".json", ".xml", ".html", ".md", ".py", ".go", ".js"}
PDF_EXTENSIONS = {".pdf"}
DOCX_EXTENSIONS = {".docx"}
XLSX_EXTENSIONS = {".xlsx", ".xls"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff"}

# Olay turleri (dosya degil)
EVENT_PREFIXES = ("USB://", "CLIPBOARD://", "NETWORK://")


def get_file_type(file_path: str) -> str:
    """Dosya yolu veya olay URI'sine gore tur belirle."""
    if file_path.startswith("USB://"):
        return "USB_EVENT"
    if file_path.startswith("CLIPBOARD://"):
        return "CLIPBOARD"
    if file_path.startswith("NETWORK://"):
        return "NETWORK_EVENT"
    
    ext = os.path.splitext(file_path)[1].lower()
    if ext in TEXT_EXTENSIONS:
        return "TEXT"
    elif ext in PDF_EXTENSIONS:
        return "PDF"
    elif ext in DOCX_EXTENSIONS:
        return "DOCX"
    elif ext in XLSX_EXTENSIONS:
        return "XLSX"
    elif ext in IMAGE_EXTENSIONS:
        return "IMAGE"
    return "UNKNOWN"


def extract_text_from_pdf(binary_data: bytes) -> str:
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(binary_data))
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
        logger.info(f"[PARSER] PDF parsed: {len(reader.pages)} sayfa, {len(text)} karakter")
        return text
    except ImportError:
        logger.error("[PARSER] pypdf kurulu degil")
        return ""
    except Exception as e:
        logger.error(f"[PARSER] PDF parse hatasi: {e}")
        return ""


def extract_text_from_docx(binary_data: bytes) -> str:
    try:
        from docx import Document
        doc = Document(io.BytesIO(binary_data))
        parts = []
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text)
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        parts.append(cell.text)
        text = "\n".join(parts)
        logger.info(f"[PARSER] DOCX parsed: {len(doc.paragraphs)} paragraf, {len(doc.tables)} tablo")
        return text
    except ImportError:
        logger.error("[PARSER] python-docx kurulu degil")
        return ""
    except Exception as e:
        logger.error(f"[PARSER] DOCX parse hatasi: {e}")
        return ""


def extract_text_from_xlsx(binary_data: bytes) -> str:
    try:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(binary_data), data_only=True, read_only=True)
        parts = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            parts.append(f"--- Sheet: {sheet_name} ---")
            for row in ws.iter_rows(values_only=True):
                row_text = " | ".join(str(cell) for cell in row if cell is not None)
                if row_text.strip():
                    parts.append(row_text)
        text = "\n".join(parts)
        logger.info(f"[PARSER] XLSX parsed: {len(wb.sheetnames)} sheet")
        return text
    except ImportError:
        logger.error("[PARSER] openpyxl kurulu degil")
        return ""
    except Exception as e:
        logger.error(f"[PARSER] XLSX parse hatasi: {e}")
        return ""


def extract_text_from_image(binary_data: bytes) -> str:
    try:
        from PIL import Image
        import pytesseract
        tesseract_path = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        if os.path.exists(tesseract_path):
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
        image = Image.open(io.BytesIO(binary_data))
        try:
            text = pytesseract.image_to_string(image, lang="tur+eng")
        except Exception:
            text = pytesseract.image_to_string(image)
        logger.info(f"[PARSER] OCR completed: {len(text)} karakter")
        return text
    except ImportError:
        logger.error("[PARSER] pytesseract/PIL kurulu degil")
        return ""
    except Exception as e:
        logger.error(f"[PARSER] OCR hatasi: {e}")
        return ""


def parse_file(file_path: str, content: str, is_binary: bool = False) -> str:
    """Dosya/olay parse edip metin donder."""
    file_type = get_file_type(file_path)
    logger.info(f"[PARSER] Tur: {file_type} - {file_path}")

    # Olaylar (USB, Clipboard, Network) dogrudan text
    if file_path.startswith(EVENT_PREFIXES):
        return content

    # Text dosyalari
    if file_type == "TEXT":
        if is_binary:
            try:
                binary = base64.b64decode(content)
                return binary.decode("utf-8", errors="ignore")
            except Exception as e:
                logger.error(f"[PARSER] Text decode hatasi: {e}")
                return content
        return content

    # Binary gerektiren turler
    if not is_binary:
        logger.warning(f"[PARSER] {file_type} icin binary gerekli")
        return content

    try:
        binary = base64.b64decode(content)
    except Exception as e:
        logger.error(f"[PARSER] Base64 decode hatasi: {e}")
        return ""

    if file_type == "PDF":
        return extract_text_from_pdf(binary)
    elif file_type == "DOCX":
        return extract_text_from_docx(binary)
    elif file_type == "XLSX":
        return extract_text_from_xlsx(binary)
    elif file_type == "IMAGE":
        return extract_text_from_image(binary)
    else:
        try:
            return binary.decode("utf-8", errors="ignore")
        except Exception:
            return ""