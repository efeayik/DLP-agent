"""
DLP Demo - Test dosya olusturucu
PDF, DOCX, XLSX icinde hassas veri iceren test dosyalari olusturur.
Bu script dashboard'dan cagrilir.

Kullanim: python generate_test_files.py <output_dir> <file_type>
file_type: pdf, docx, xlsx, image
"""

import sys
import os


def create_test_pdf(output_path):
    """Icinde hassas veri olan PDF olustur."""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        
        c = canvas.Canvas(output_path, pagesize=A4)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(2*72, 10*72, "Personel Kayit Formu - GIZLI")
        
        c.setFont("Helvetica", 11)
        y = 9*72
        lines = [
            "Ad Soyad: Ahmet Yilmaz",
            "TC Kimlik No: 12345678901",
            "Telefon: +90 532 123 45 67",
            "E-posta: ahmet.yilmaz@firma.com",
            "IBAN: TR330006100519786457841326",
            "Kredi Kart: 4532 0151 1283 0366",
            "Pasaport: U12345678",
            "",
            "Bu belge KVKK kapsaminda gizlidir.",
        ]
        for line in lines:
            c.drawString(2*72, y, line)
            y -= 20
        
        c.save()
        print(f"PDF olusturuldu: {output_path}")
        return True
    except ImportError:
        print("reportlab kurulu degil. pip install reportlab")
        return False


def create_test_docx(output_path):
    """Icinde hassas veri olan DOCX olustur."""
    try:
        from docx import Document
        
        doc = Document()
        doc.add_heading("Musteri Sozlesmesi - GIZLI", level=1)
        
        doc.add_paragraph("Musteri Bilgileri:")
        doc.add_paragraph("TC Kimlik: 98765432101")
        doc.add_paragraph("E-posta: musteri@example.com.tr")
        doc.add_paragraph("Telefon: 0532 987 65 43")
        
        doc.add_heading("Odeme Bilgileri", level=2)
        table = doc.add_table(rows=3, cols=2)
        table.style = "Light Grid Accent 1"
        cells = table.rows[0].cells
        cells[0].text = "Hesap No"
        cells[1].text = "TR760001234567890123456789"
        cells = table.rows[1].cells
        cells[0].text = "Kredi Kart"
        cells[1].text = "5425233430109903"
        cells = table.rows[2].cells
        cells[0].text = "IP Adresi"
        cells[1].text = "192.168.1.100"
        
        doc.save(output_path)
        print(f"DOCX olusturuldu: {output_path}")
        return True
    except ImportError:
        print("python-docx kurulu degil. pip install python-docx")
        return False


def create_test_xlsx(output_path):
    """Icinde hassas veri olan XLSX olustur."""
    try:
        from openpyxl import Workbook
        
        wb = Workbook()
        ws = wb.active
        ws.title = "Personel"
        
        ws.append(["Ad", "TC", "Email", "Telefon", "IBAN"])
        ws.append(["Ali Can", "11111111110", "ali@firma.com", "05321112222", "TR110006200000000123456789"])
        ws.append(["Ayse Demir", "22222222220", "ayse@firma.com", "05332223333", "TR220006200000000987654321"])
        ws.append(["Mehmet Kaya", "33333333330", "mehmet@firma.com", "05443334444", "TR330006200000000555555555"])
        
        ws2 = wb.create_sheet("API Keys")
        ws2.append(["Service", "Key"])
        ws2.append(["AWS", "AKIAIOSFODNN7EXAMPLE"])
        ws2.append(["Stripe", "sk_live_abcdef1234567890xyz9876"])
        
        wb.save(output_path)
        print(f"XLSX olusturuldu: {output_path}")
        return True
    except ImportError:
        print("openpyxl kurulu degil. pip install openpyxl")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Kullanim: python generate_test_files.py <output_dir> <file_type>")
        sys.exit(1)
    
    output_dir = sys.argv[1]
    file_type = sys.argv[2].lower()
    
    os.makedirs(output_dir, exist_ok=True)
    
    import time
    ts = int(time.time())
    
    if file_type == "pdf":
        create_test_pdf(os.path.join(output_dir, f"test_personel_{ts}.pdf"))
    elif file_type == "docx":
        create_test_docx(os.path.join(output_dir, f"test_sozlesme_{ts}.docx"))
    elif file_type == "xlsx":
        create_test_xlsx(os.path.join(output_dir, f"test_personel_{ts}.xlsx"))
    else:
        print(f"Desteklenmeyen tur: {file_type}")
        sys.exit(1)