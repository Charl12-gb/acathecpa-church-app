"""
Certificat de réussite en PDF (A4 paysage), avec lien et QR code de vérification.

Le PDF est dessiné directement (reportlab) : aucun HTML n'est interprété, un nom
ou un titre contenant du code est donc imprimé tel quel, sans risque.
"""
from __future__ import annotations

from io import BytesIO

from django.conf import settings
from django.utils import timezone
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

from config.academy_time import academy_localtime

from .models import CertificateSettings

GOLD = HexColor("#b8860b")
GOLD_LIGHT = HexColor("#d4a843")
DARK = HexColor("#1a2332")
BLUE = HexColor("#2453a7")
GRAY = HexColor("#6b7280")
LIGHT_GRAY = HexColor("#9ca3af")

MONTHS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def french_date(value) -> str:
    if timezone.is_aware(value):
        value = academy_localtime(value)
    day = "1er" if value.day == 1 else str(value.day)
    return f"{day} {MONTHS[value.month - 1]} {value.year}"


def verification_url(code: str | None) -> str:
    if not code:
        return ""
    return f"{settings.FRONTEND_URL.rstrip('/')}/certificates/verify/{code}"


def holder_name(user) -> str:
    return (user.name or "").strip() or user.email.split("@")[0]


def _fit_font_size(text: str, font: str, size: float, max_width: float, minimum: float) -> float:
    """Réduit la taille de police jusqu'à ce que le texte tienne sur une ligne."""
    from reportlab.pdfbase.pdfmetrics import stringWidth

    while size > minimum and stringWidth(text, font, size) > max_width:
        size -= 1
    return size


def render_certificate_pdf(certificate) -> bytes:
    width, height = landscape(A4)
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(width, height))
    institution = settings.PROJECT_NAME
    course_title = certificate.course.title
    name = holder_name(certificate.user)
    code = certificate.verification_code or ""
    url = verification_url(code)

    pdf.setTitle(f"Certificat - {course_title}")
    pdf.setAuthor(institution)
    pdf.setSubject(f"Certificat de réussite de {name}")

    # Cadre doré
    pdf.setStrokeColor(GOLD)
    pdf.setLineWidth(2)
    pdf.rect(22, 22, width - 44, height - 44)
    pdf.setStrokeColor(GOLD_LIGHT)
    pdf.setLineWidth(0.8)
    pdf.rect(31, 31, width - 62, height - 62)

    cx = width / 2
    max_text_width = width - 160

    # En-tête
    pdf.setFillColor(GOLD)
    pdf.setFont("Helvetica-Bold", 13)
    pdf.drawCentredString(cx, height - 100, "   ".join(institution.upper()) if len(institution) <= 12 else institution.upper())
    pdf.setFillColor(DARK)
    pdf.setFont("Times-Bold", 40)
    pdf.drawCentredString(cx, height - 158, "Certificat de réussite")
    pdf.setStrokeColor(GOLD)
    pdf.setLineWidth(1.5)
    pdf.line(cx - 50, height - 180, cx + 50, height - 180)

    # Titulaire
    pdf.setFillColor(LIGHT_GRAY)
    pdf.setFont("Helvetica", 13)
    pdf.drawCentredString(cx, height - 222, "Ce certificat est décerné à")
    name_size = _fit_font_size(name, "Times-Bold", 34, max_text_width, 18)
    pdf.setFillColor(DARK)
    pdf.setFont("Times-Bold", name_size)
    pdf.drawCentredString(cx, height - 272, name)

    # Cours (sur deux lignes au plus)
    pdf.setFillColor(LIGHT_GRAY)
    pdf.setFont("Helvetica", 13)
    pdf.drawCentredString(cx, height - 315, "pour avoir suivi avec succès le cours")
    pdf.setFillColor(BLUE)
    lines = simpleSplit(course_title, "Helvetica-Bold", 22, max_text_width)[:2]
    y = height - 355
    for line in lines:
        pdf.setFont("Helvetica-Bold", 22)
        pdf.drawCentredString(cx, y, line)
        y -= 28
    pdf.setFillColor(GRAY)
    pdf.setFont("Helvetica", 12)
    pdf.drawCentredString(cx, y - 8, f"Délivré le {french_date(certificate.issue_date)}")

    # Pied : signature, vérification, QR code
    footer_y = 70
    left_x = 90
    pdf.setStrokeColor(LIGHT_GRAY)
    pdf.setLineWidth(0.8)
    pdf.line(left_x, footer_y + 34, left_x + 180, footer_y + 34)
    signatory = CertificateSettings.load()
    signatory_name = signatory.signatory_name
    signatory_title = signatory.signatory_title
    if signatory_name:
        pdf.setFillColor(DARK)
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawCentredString(left_x + 90, footer_y + 18, signatory_name)
    pdf.setFillColor(GRAY)
    pdf.setFont("Helvetica", 10)
    pdf.drawCentredString(left_x + 90, footer_y + (4 if signatory_name else 18), f"{signatory_title}, {institution}")

    if url:
        pdf.setFillColor(GRAY)
        pdf.setFont("Helvetica", 9)
        pdf.drawCentredString(cx, footer_y + 26, f"Code de vérification : {code}")
        pdf.setFillColor(BLUE)
        pdf.drawCentredString(cx, footer_y + 12, url)
        link_width = 300
        pdf.linkURL(url, (cx - link_width / 2, footer_y + 8, cx + link_width / 2, footer_y + 22), relative=0)

        qr = QrCodeWidget(url)
        x0, y0, x1, y1 = qr.getBounds()
        size = 78
        drawing = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
        drawing.add(qr)
        renderPDF.draw(drawing, pdf, width - 90 - size, footer_y - 6)

    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
