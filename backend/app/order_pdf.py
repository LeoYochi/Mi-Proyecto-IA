"""Render the printable original from authorized, already-finalized order data."""

from html import escape
from io import BytesIO
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import KeepTogether, LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


INK = colors.HexColor('#17283B')
ACCENT = colors.HexColor('#1D5276')
MUTED = colors.HexColor('#526578')
LINE = colors.HexColor('#CAD6E0')
PALE = colors.HexColor('#F0F5F9')
MARGIN = 46
WIDTH = letter[0] - 2 * MARGIN

BODY = ParagraphStyle('Body', fontName='Helvetica', fontSize=10, leading=14, textColor=INK)
TITLE = ParagraphStyle('Title', parent=BODY, fontName='Helvetica-Bold', fontSize=25, leading=30)
SECTION = ParagraphStyle('Section', parent=BODY, fontName='Helvetica-Bold', fontSize=12,
                         leading=16, textColor=ACCENT, spaceBefore=13, spaceAfter=5, keepWithNext=True)
SMALL = ParagraphStyle('Small', parent=BODY, fontSize=9, leading=12, textColor=MUTED)
MONEY = ParagraphStyle('Money', parent=BODY, alignment=TA_RIGHT)
COLUMN = ParagraphStyle('Column', parent=BODY, fontName='Helvetica-Bold', textColor=colors.white)


def text(value, style=BODY):
    content = '' if value is None else str(value)
    content = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', content)
    content = content.replace('\r\n', '\n').replace('\r', '\n')
    return Paragraph(escape(content).replace('\n', '<br/>'), style)


def details(entries):
    return [text(f'{label}: {value}') for label, value in entries if value is not None and value != '']


def date(value):
    return value.strftime('%d/%m/%Y %H:%M UTC')


def pesos(value):
    return f'${value:,.2f}'


def render_order_pdf(*, order, workshop, client, vehicle, receiver_name, mechanic_name,
                     resolution, pricing, administrator_name, issued_at):
    folio = f'{order.folio:06d}'
    stream = BytesIO()
    document = SimpleDocTemplate(stream, pagesize=letter, leftMargin=MARGIN, rightMargin=MARGIN,
                                 topMargin=58, bottomMargin=52, title=f'Orden de trabajo {folio}')

    def page_marks(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.line(MARGIN, letter[1] - 41, letter[0] - MARGIN, letter[1] - 41)
        canvas.line(MARGIN, 38, letter[0] - MARGIN, 38)
        canvas.setFont('Helvetica', 9)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN, 24, f'Orden de trabajo · Folio {folio}')
        canvas.drawRightString(letter[0] - MARGIN, 24, f'Página {doc.page}')
        canvas.restoreState()

    story = [
        text('Orden de trabajo', TITLE), Spacer(1, 5), text(workshop.name),
        *details([('RFC', workshop.rfc)]),
        text(f'Folio: {folio} · Fecha de emisión: {date(issued_at)} · Estado: Completada', SMALL),
    ]
    customer_block = [text('Datos del cliente', SECTION),
                      *details([('Nombre', client.name), ('Teléfono', client.phone), ('Correo electrónico', client.email)])]
    vehicle_block = [text('Datos del vehículo', SECTION),
                     *details([('Marca', vehicle.brand), ('Modelo', vehicle.model), ('Año', vehicle.year),
                               ('Placas', vehicle.plate), ('VIN', vehicle.vin),
                               ('Kilometraje de ingreso', f'{order.intake_mileage:,} km')])]
    parties = Table([[customer_block, vehicle_block]], colWidths=[WIDTH / 2] * 2, hAlign='LEFT')
    parties.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0)]))
    story.extend([
        parties,
        text('Recepción', SECTION),
        *details([('Fecha y hora de ingreso', date(order.intake_at)), ('Recibió', receiver_name),
                  ('Motivo de ingreso', order.reason), ('Observaciones', order.observations or 'Sin observaciones')]),
        text('Diagnóstico técnico', SECTION),
        *details([('Mecánico responsable', mechanic_name), ('Fecha del diagnóstico', date(resolution.created_at))]),
        text(resolution.note), Spacer(1, 10),
    ])

    rows = [[text('Conceptos de reparación y refacciones', SECTION), '', ''],
            [text('Núm.', COLUMN), text('Descripción', COLUMN), text('Costo (MXN)', COLUMN)]]
    rows.extend([text(index), text(item['description']), text(pesos(item['cost']), MONEY)]
                for index, item in enumerate(pricing['concepts'], 1))
    if not pricing['concepts']:
        rows.append([text(''), text('Diagnóstico sin cargo'), text('')])
    concepts = LongTable(rows, colWidths=[45, WIDTH - 157, 112], repeatRows=2, splitInRow=1, hAlign='LEFT')
    concepts.setStyle(TableStyle([
        ('SPAN', (0, 0), (-1, 0)),
        ('BACKGROUND', (0, 1), (-1, 1), ACCENT),
        ('ROWBACKGROUNDS', (0, 2), (-1, -1), [colors.white, PALE]),
        ('LINEBELOW', (0, 1), (-1, -1), 0.5, LINE),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(concepts)

    rate = format((pricing['tax_rate'] * 100).normalize(), 'f')
    totals = Table([[text(label), text(pesos(pricing[key]), MONEY)] for label, key in
                    [('Subtotal', 'subtotal'), (f'IVA ({rate} %)', 'tax'), ('Total (MXN)', 'total')]],
                   colWidths=[126, 112], hAlign='RIGHT')
    totals.setStyle(TableStyle([('BACKGROUND', (0, 2), (-1, 2), PALE), ('LINEABOVE', (0, 2), (-1, 2), 0.8, ACCENT)]))

    half = (WIDTH - 28) / 2
    signatures = Table([
        [text('Firma del administrador', SMALL), '', text('Firma del cliente', SMALL)],
        ['', '', ''], [text(administrator_name), '', text(client.name)],
    ], colWidths=[half, 28, half], rowHeights=[None, 35, None])
    signatures.setStyle(TableStyle([
        ('LINEABOVE', (0, 2), (0, 2), 0.8, INK), ('LINEABOVE', (2, 2), (2, 2), 0.8, INK),
        ('TOPPADDING', (0, 2), (-1, 2), 5),
    ]))
    story.append(KeepTogether([Spacer(1, 10), totals, text('Firmas', SECTION), signatures]))
    document.build(story, onFirstPage=page_marks, onLaterPages=page_marks)
    return stream.getvalue()
