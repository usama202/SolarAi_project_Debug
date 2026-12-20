import io
import math
import os
from datetime import datetime
from typing import Dict

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


CATALOG_PATH = os.path.join(os.path.dirname(__file__), "solar_catalog.xlsx")


def _load_catalog() -> pd.DataFrame:
    if os.path.exists(CATALOG_PATH):
        try:
            return pd.read_excel(CATALOG_PATH)
        except Exception:
            pass
    return pd.DataFrame([
        {"Component": "Solar Panel (550W Tier-1)", "Category": "Panel", "Unit_Price_PKR": 22000},
        {"Component": "Inverter (On-Grid/Hybrid)", "Category": "Inverter", "Unit_Price_PKR": 280000},
        {"Component": "Lithium Battery (5 kWh)", "Category": "Battery", "Unit_Price_PKR": 420000},
        {"Component": "Mounting Structure (per panel)", "Category": "Structure", "Unit_Price_PKR": 5500},
        {"Component": "Cables, Breakers & Earthing", "Category": "BOS", "Unit_Price_PKR": 120000},
        {"Component": "Installation & Commissioning", "Category": "Labor", "Unit_Price_PKR": 85000},
    ])


def generate_quote(
    capacity_kw: float,
    panel_type: str = "550W Mono PERC",
    system_type: str = "On-Grid",
    panel_wattage: float = 550.0,
) -> Dict:
    """
    Output:
        Dictionary containing:
        components
        quantities
        unit_prices
        total_cost
    """
    num_panels = max(1, math.ceil((capacity_kw * 1000.0) / max(panel_wattage, 100.0)))
    panel_unit_price = 25000 if "Bifacial" in panel_type or "N-Type" in panel_type else 22000
    inverter_price = 320000 if system_type == "Hybrid with Batteries" else (260000 if system_type == "On-Grid" else 220000)
    battery_qty = 0 if system_type == "On-Grid" else max(1, math.ceil(capacity_kw / 5.0))

    components = [
        f"Solar Panels ({panel_type})",
        f"{system_type} Inverter ({math.ceil(capacity_kw)} kW)",
        "Mounting Structure & Hardware",
        "DC/AC Cabling, Breakers & Earthing",
        "Installation & Commissioning",
    ]
    quantities = [num_panels, 1, num_panels, 1, 1]
    unit_prices = [panel_unit_price, inverter_price, 5500, 110000 + int(capacity_kw * 8000), 75000 + int(capacity_kw * 5000)]

    if battery_qty > 0:
        components.insert(2, "Lithium Battery Pack (5 kWh)")
        quantities.insert(2, battery_qty)
        unit_prices.insert(2, 420000)

    total_cost = sum(q * p for q, p in zip(quantities, unit_prices))
    return {
        "components": components,
        "quantities": quantities,
        "unit_prices": unit_prices,
        "total_cost": total_cost,
    }


def generate_quote_pdf(
    quote: Dict,
    customer_location: str = "Site Location",
    capacity_kw: float = 0.0,
    system_type: str = "On-Grid",
    panel_type: str = "550W Mono PERC",
    annual_gen_kwh: float = 0.0,
    annual_savings: float = 0.0,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elements = []

    title_style = ParagraphStyle("BannerTitle", parent=styles["Heading1"], textColor=colors.white, fontSize=20, leading=24)
    sub_style = ParagraphStyle("BannerSub", parent=styles["Normal"], textColor=colors.HexColor("#D8E6F3"), fontSize=10)
    banner = Table(
        [
            [Paragraph("<b>SolarAI Quotation</b>", title_style)],
            [Paragraph(f"Prepared for: {customer_location} &nbsp;|&nbsp; Date: {datetime.now().strftime('%B %d, %Y')}", sub_style)],
        ],
        colWidths=[520],
    )
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#0F2C4C")),
        ("TOPPADDING", (0, 0), (-1, 0), 16),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 16),
        ("LEFTPADDING", (0, 0), (-1, -1), 18),
    ]))
    elements.append(banner)
    elements.append(Spacer(1, 16))

    summary_data = [
        ["System Size", "System Type", "Panel Type", "Est. Annual Gen.", "Est. Annual Savings"],
        [f"{capacity_kw:.2f} kW", system_type, panel_type, f"{annual_gen_kwh:,.0f} kWh", f"PKR {annual_savings:,.0f}"],
    ]
    summary_tbl = Table(summary_data, colWidths=[90, 95, 115, 105, 115])
    summary_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8F1F8")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F2C4C")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#C5D6E5")),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    elements.append(summary_tbl)
    elements.append(Spacer(1, 18))

    elements.append(Paragraph("<b>Itemized Bill of Quantities (BOQ)</b>", styles["Heading3"]))
    rows = [["Component", "Qty", "Unit Price (PKR)", "Line Total (PKR)"]]
    for comp, qty, price in zip(quote.get("components", []), quote.get("quantities", []), quote.get("unit_prices", [])):
        rows.append([str(comp), str(qty), f"{float(price):,.0f}", f"{float(qty) * float(price):,.0f}"])
    rows.append(["", "", "TOTAL ESTIMATE", f"PKR {float(quote.get('total_cost', 0)):,.0f}"])

    boq_tbl = Table(rows, colWidths=[240, 60, 110, 110])
    boq_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F2C4C")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F5F8FB")]),
        ("GRID", (0, 0), (-1, -2), 0.4, colors.HexColor("#D0DCE6")),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FFF3CD")),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    elements.append(boq_tbl)
    elements.append(Spacer(1, 20))
    elements.append(Paragraph("<i>Note: Estimate generated from SolarAI catalog data. Valid for 15 days.</i>", styles["Normal"]))

    doc.build(elements)
    buf.seek(0)
    return buf.getvalue()
