"""
Official PDF Invoice & E-Ticket / Travel Voucher Generator (ReportLab + QRCode).
Generates downloadable binary PDF buffers for Admin & Partner Operations.
"""

import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.config import settings
from app.models.booking import Booking


def _safe_str(val: Any, default: str = "N/A") -> str:
    if val is None or val == "":
        return default
    return str(val)


def _make_qr_flowable(payload: str, size_inches: float = 1.35) -> Image:
    qr_img = qrcode.make(payload)
    qr_buffer = io.BytesIO()
    qr_img.save(qr_buffer, format="PNG")
    qr_buffer.seek(0)
    return Image(qr_buffer, width=size_inches * inch, height=size_inches * inch)


def _base_styles() -> Dict[str, ParagraphStyle]:
    styles = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "SJTitle",
            parent=styles["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=17,
            textColor=colors.HexColor("#0F172A"),
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "SJSubtitle",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            textColor=colors.HexColor("#475569"),
            spaceAfter=10,
        ),
        "section": ParagraphStyle(
            "SJSection",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            textColor=colors.HexColor("#0369A1"),
            spaceBefore=8,
            spaceAfter=6,
        ),
        "cell": ParagraphStyle(
            "SJCell",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            textColor=colors.HexColor("#1E293B"),
            leading=11,
        ),
        "cell_bold": ParagraphStyle(
            "SJCellBold",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            textColor=colors.HexColor("#0F172A"),
            leading=11,
        ),
        "muted": ParagraphStyle(
            "SJMuted",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            textColor=colors.HexColor("#64748B"),
            leading=10,
        ),
    }


def build_booking_invoice_pdf(
    booking: Booking,
    *,
    customer_name: str = "Valued Traveler",
    customer_email: str = "N/A",
    customer_phone: str = "N/A",
    agency_name: Optional[str] = None,
) -> bytes:
    """Render a commercial Tax Invoice PDF for any travel booking vertical."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=32, bottomMargin=32
    )
    st = _base_styles()
    story: List[Any] = []

    invoice_no = f"INV-{booking.booking_reference}"
    issued_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    currency = booking.currency or settings.DEFAULT_CURRENCY

    story.append(Paragraph(f"{settings.APP_NAME.upper()} — COMMERCIAL TAX INVOICE", st["title"]))
    story.append(Paragraph(f"{settings.COMPANY_NAME} | Support: {settings.SUPPORT_EMAIL} | {settings.SUPPORT_HELPLINE}", st["subtitle"]))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#0284C7"), spaceAfter=12))

    meta_rows = [
        [
            Paragraph("<b>Invoice Number:</b>", st["cell"]),
            Paragraph(invoice_no, st["cell_bold"]),
            Paragraph("<b>Booking Reference:</b>", st["cell"]),
            Paragraph(booking.booking_reference, st["cell_bold"]),
        ],
        [
            Paragraph("<b>Issued Date:</b>", st["cell"]),
            Paragraph(issued_at, st["cell"]),
            Paragraph("<b>Booking Status:</b>", st["cell"]),
            Paragraph(booking.status.upper().replace("_", " "), st["cell_bold"]),
        ],
        [
            Paragraph("<b>Billed To:</b>", st["cell"]),
            Paragraph(f"{customer_name}<br/>{customer_email}<br/>{customer_phone}", st["cell"]),
            Paragraph("<b>Service & Partner:</b>", st["cell"]),
            Paragraph(
                f"Vertical: {booking.product_type.upper()}<br/>"
                f"Destination: {booking.destination_city}, {booking.destination_country or settings.DEFAULT_COUNTRY}<br/>"
                f"Agency: {agency_name or 'Direct Platform'}",
                st["cell"],
            ),
        ],
    ]
    meta_table = Table(meta_rows, colWidths=[105, 165, 105, 165])
    meta_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    story.append(meta_table)
    story.append(Spacer(1, 12))

    # Line items table
    story.append(Paragraph("Itemized Charges", st["section"]))
    item_rows: List[List[Any]] = [
        [
            Paragraph("<b>#</b>", st["cell_bold"]),
            Paragraph("<b>Service / Description</b>", st["cell_bold"]),
            Paragraph("<b>Type</b>", st["cell_bold"]),
            Paragraph("<b>Qty</b>", st["cell_bold"]),
            Paragraph("<b>Unit Price</b>", st["cell_bold"]),
            Paragraph("<b>Line Total</b>", st["cell_bold"]),
        ]
    ]
    items = list(booking.items or [])
    if items:
        for idx, it in enumerate(items, start=1):
            item_rows.append([
                Paragraph(str(idx), st["cell"]),
                Paragraph(f"{it.product_name}<br/><font size='7' color='#64748B'>{_safe_str(it.description, '')}</font>", st["cell"]),
                Paragraph(it.product_type.upper(), st["cell"]),
                Paragraph(str(it.quantity), st["cell"]),
                Paragraph(f"{currency} {float(it.unit_price or 0):,.2f}", st["cell"]),
                Paragraph(f"{currency} {float(it.line_total or 0):,.2f}", st["cell_bold"]),
            ])
    else:
        item_rows.append([
            Paragraph("1", st["cell"]),
            Paragraph(f"{booking.product_type.title()} Booking — {booking.destination_city}", st["cell"]),
            Paragraph(booking.product_type.upper(), st["cell"]),
            Paragraph(str(booking.number_of_guests or 1), st["cell"]),
            Paragraph(f"{currency} {float(booking.total_price or 0):,.2f}", st["cell"]),
            Paragraph(f"{currency} {float(booking.total_price or 0):,.2f}", st["cell_bold"]),
        ])

    items_table = Table(item_rows, colWidths=[24, 216, 70, 35, 95, 100])
    items_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E0F2FE")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    story.append(items_table)
    story.append(Spacer(1, 10))

    # Financial Totals
    subtotal = float(booking.total_price or 0)
    discount = float(booking.discount_amount or 0)
    tax = float(booking.tax_amount or 0)
    fee = float(booking.service_fee or 0)
    final_total = float(booking.final_price or subtotal)
    paid_total = sum(
        float(p.amount or 0) for p in (booking.payments or []) if p.payment_status in ("completed", "paid")
    )
    balance_due = max(0.0, final_total - paid_total)

    totals_rows = [
        [Paragraph("Base Subtotal", st["cell"]), Paragraph(f"{currency} {subtotal:,.2f}", st["cell"])],
        [Paragraph("Promotional Discount", st["cell"]), Paragraph(f"- {currency} {discount:,.2f}", st["cell"])],
        [Paragraph("Taxes & VAT", st["cell"]), Paragraph(f"+ {currency} {tax:,.2f}", st["cell"])],
        [Paragraph("Platform Service Fee", st["cell"]), Paragraph(f"+ {currency} {fee:,.2f}", st["cell"])],
        [Paragraph("<b>Grand Total</b>", st["cell_bold"]), Paragraph(f"<b>{currency} {final_total:,.2f}</b>", st["cell_bold"])],
        [Paragraph("Paid Amount", st["cell"]), Paragraph(f"{currency} {paid_total:,.2f}", st["cell"])],
        [Paragraph("<b>Balance Due</b>", st["cell_bold"]), Paragraph(f"<b>{currency} {balance_due:,.2f}</b>", st["cell_bold"])],
    ]
    totals_table = Table(totals_rows, colWidths=[160, 140], hAlign="RIGHT")
    totals_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 4), (-1, 4), colors.HexColor("#F1F5F9")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    story.append(totals_table)
    story.append(Spacer(1, 14))

    qr_url = f"{settings.VERIFICATION_URL_BASE}?invoice={invoice_no}&ref={booking.booking_reference}"
    qr_box = Table(
        [[
            _make_qr_flowable(qr_url, 1.15),
            Paragraph(
                f"<b>Invoice Authenticity Verification</b><br/>"
                f"Invoice: {invoice_no} | Ref: {booking.booking_reference}<br/>"
                f"Verify online at {settings.VERIFICATION_URL_BASE}<br/>"
                f"<i>System-generated tax invoice; valid without physical signature.</i>",
                st["muted"],
            ),
        ]],
        colWidths=[1.35 * inch, 5.15 * inch],
    )
    qr_box.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(qr_box)

    doc.build(story)
    return buf.getvalue()


def build_booking_voucher_pdf(
    booking: Booking,
    *,
    customer_name: str = "Valued Traveler",
    customer_phone: str = "N/A",
    agency_name: Optional[str] = None,
    guide_name: Optional[str] = None,
    vehicle_label: Optional[str] = None,
    qr_override: Optional[str] = None,
) -> bytes:
    """Render an Official E-Ticket / Travel Voucher PDF with passenger manifest & QR verification."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=32, bottomMargin=32
    )
    st = _base_styles()
    story: List[Any] = []

    currency = booking.currency or settings.DEFAULT_CURRENCY
    route = (
        f"{booking.origin_city} -> {booking.destination_city}"
        if booking.origin_city
        else booking.destination_city
    )
    travel_window = f"{_safe_str(booking.start_date, 'Flexible')} to {_safe_str(booking.end_date, 'Flexible')}"

    story.append(Paragraph(f"{settings.APP_NAME.upper()} — E-TICKET & TRAVEL VOUCHER", st["title"]))
    story.append(Paragraph(f"Official Boarding / Check-in Authorization | {settings.COMPANY_NAME}", st["subtitle"]))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#059669"), spaceAfter=12))

    summary_rows = [
        [
            Paragraph("<b>Booking Ref:</b>", st["cell"]),
            Paragraph(booking.booking_reference, st["cell_bold"]),
            Paragraph("<b>Status:</b>", st["cell"]),
            Paragraph(booking.status.upper().replace("_", " "), st["cell_bold"]),
        ],
        [
            Paragraph("<b>Service Vertical:</b>", st["cell"]),
            Paragraph(booking.product_type.upper(), st["cell_bold"]),
            Paragraph("<b>Route / Destination:</b>", st["cell"]),
            Paragraph(f"{route} ({booking.destination_country or settings.DEFAULT_COUNTRY})", st["cell_bold"]),
        ],
        [
            Paragraph("<b>Travel Dates:</b>", st["cell"]),
            Paragraph(travel_window, st["cell"]),
            Paragraph("<b>Lead Traveler:</b>", st["cell"]),
            Paragraph(f"{customer_name} ({customer_phone})", st["cell"]),
        ],
        [
            Paragraph("<b>Assigned Agency:</b>", st["cell"]),
            Paragraph(agency_name or "Direct Platform", st["cell"]),
            Paragraph("<b>Guide / Vehicle:</b>", st["cell"]),
            Paragraph(f"Guide: {guide_name or 'N/A'} | Vehicle: {vehicle_label or 'N/A'}", st["cell"]),
        ],
    ]
    summary_table = Table(summary_rows, colWidths=[105, 165, 105, 165])
    summary_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ECFDF5")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#6EE7B7")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#A7F3D0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    story.append(summary_table)
    story.append(Spacer(1, 12))

    # Passenger Manifest
    story.append(Paragraph("Passenger / Guest Manifest", st["section"]))
    pax_rows: List[List[Any]] = [
        [
            Paragraph("<b>#</b>", st["cell_bold"]),
            Paragraph("<b>Full Name</b>", st["cell_bold"]),
            Paragraph("<b>Type</b>", st["cell_bold"]),
            Paragraph("<b>Passport / ID</b>", st["cell_bold"]),
            Paragraph("<b>Seat / Preference</b>", st["cell_bold"]),
        ]
    ]
    passengers = list(booking.passengers or [])
    if passengers:
        for idx, pax in enumerate(passengers, start=1):
            pax_rows.append([
                Paragraph(str(idx), st["cell"]),
                Paragraph(f"{pax.first_name} {pax.last_name}", st["cell_bold"]),
                Paragraph((pax.passenger_type or "adult").upper(), st["cell"]),
                Paragraph(_safe_str(pax.passport_number, "National ID / Standard"), st["cell"]),
                Paragraph(_safe_str(pax.seat_preference, "Standard"), st["cell"]),
            ])
    else:
        pax_rows.append([
            Paragraph("1", st["cell"]),
            Paragraph(customer_name, st["cell_bold"]),
            Paragraph("ADULT", st["cell"]),
            Paragraph("Standard", st["cell"]),
            Paragraph("Standard", st["cell"]),
        ])

    pax_table = Table(pax_rows, colWidths=[24, 180, 70, 140, 126])
    pax_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    story.append(pax_table)
    story.append(Spacer(1, 10))

    # Reserved Items
    if booking.items:
        story.append(Paragraph("Confirmed Supplier Reservations", st["section"]))
        svc_rows = [
            [
                Paragraph("<b>Service</b>", st["cell_bold"]),
                Paragraph("<b>Type</b>", st["cell_bold"]),
                Paragraph("<b>Supplier Ref</b>", st["cell_bold"]),
                Paragraph("<b>Qty</b>", st["cell_bold"]),
                Paragraph("<b>Amount</b>", st["cell_bold"]),
            ]
        ]
        for it in booking.items:
            meta = it.item_metadata or {}
            ref = meta.get("provider_reference") or meta.get("reference") or "-"
            svc_rows.append([
                Paragraph(it.product_name, st["cell"]),
                Paragraph(it.product_type.upper(), st["cell"]),
                Paragraph(str(ref), st["cell"]),
                Paragraph(str(it.quantity), st["cell"]),
                Paragraph(f"{currency} {float(it.line_total or 0):,.2f}", st["cell"]),
            ])
        svc_table = Table(svc_rows, colWidths=[200, 75, 115, 40, 110])
        svc_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ])
        )
        story.append(svc_table)
        story.append(Spacer(1, 12))

    qr_content = qr_override or f"{settings.VERIFICATION_URL_BASE}?ref={booking.booking_reference}&id={booking.id}"
    qr_box = Table(
        [[
            _make_qr_flowable(qr_content, 1.35),
            Paragraph(
                f"<b>Digital Boarding & Check-In Verification</b><br/><br/>"
                f"Present this QR voucher at the airline gate, hotel front desk, tour meeting point, or transport terminal.<br/>"
                f"Reference: <b>{booking.booking_reference}</b> | Total: <b>{currency} {float(booking.final_price or 0):,.2f}</b><br/>"
                f"Helpline: {settings.SUPPORT_HELPLINE} | {settings.SUPPORT_EMAIL}",
                st["cell"],
            ),
        ]],
        colWidths=[1.6 * inch, 4.9 * inch],
    )
    qr_box.setStyle(
        TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(qr_box)

    doc.build(story)
    return buf.getvalue()
