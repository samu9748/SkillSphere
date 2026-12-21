"""PDF certificate generation with reportlab."""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas


def build_certificate_pdf(certificate):
    buffer = BytesIO()
    width, height = landscape(A4)
    pdf = canvas.Canvas(buffer, pagesize=(width, height))
    pdf.setTitle(f"Certificate {certificate.certificate_no}")
    pdf.setStrokeColor(colors.HexColor("#172554"))
    pdf.setLineWidth(6)
    pdf.rect(25, 25, width - 50, height - 50)
    pdf.setLineWidth(1)
    pdf.rect(40, 40, width - 80, height - 80)

    pdf.setFillColor(colors.HexColor("#172554"))
    pdf.setFont("Helvetica-Bold", 38)
    pdf.drawCentredString(width / 2, height - 130, "Certificate of Completion")
    pdf.setFillColor(colors.black)
    pdf.setFont("Helvetica", 16)
    pdf.drawCentredString(width / 2, height - 180, "This is to certify that")
    pdf.setFont("Helvetica-Bold", 30)
    pdf.drawCentredString(width / 2, height - 230, certificate.student.full_name)
    pdf.setFont("Helvetica", 16)
    pdf.drawCentredString(width / 2, height - 275, "has successfully completed the course")
    pdf.setFont("Helvetica-Bold", 24)
    pdf.drawCentredString(width / 2, height - 315, certificate.course.course_name)
    pdf.setFont("Helvetica", 12)
    pdf.drawString(80, 90, f"Issued on: {certificate.issued_on:%d %B %Y}")
    pdf.drawRightString(width - 80, 90, f"Certificate No: {certificate.certificate_no}")
    pdf.drawCentredString(width / 2, 60, "SkillSphere - verify at /api/v1/certificates/verify/")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
