import io
import json
import re
from typing import Any, Dict

import streamlit as st
from groq import Groq

try:
    import pypdf
except ImportError:
    pypdf = None

try:
    import pdfplumber
except ImportError:
    pdfplumber = None


MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
]


def _parse_number(val: Any) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = re.sub(r"[^\d.]", "", str(val))
    try:
        return float(cleaned) if cleaned else 0.0
    except ValueError:
        return 0.0


def _extract_text_from_pdf(file_bytes: bytes) -> str:
    text_parts = []
    if pdfplumber is not None:
        try:
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                for page in pdf.pages:
                    t = page.extract_text() or ""
                    if t.strip():
                        text_parts.append(t)
        except Exception:
            pass

    if not text_parts and pypdf is not None:
        try:
            reader = pypdf.PdfReader(io.BytesIO(file_bytes))
            for page in reader.pages:
                t = page.extract_text() or ""
                if t.strip():
                    text_parts.append(t)
        except Exception:
            pass

    return "\n".join(text_parts)


def extract_text_from_file(uploaded_file) -> str:
    """Extract text from uploaded PDF or image electricity bill."""
    file_bytes = uploaded_file.getvalue()
    name = (uploaded_file.name or "").lower()

    if name.endswith(".pdf"):
        text = _extract_text_from_pdf(file_bytes)
        if text.strip():
            return text
        return "Scanned PDF uploaded (OCR fallback required)."

    # Optional pytesseract OCR for PNG/JPG if installed in environment
    try:
        import pytesseract
        from PIL import Image
        img = Image.open(io.BytesIO(file_bytes))
        return pytesseract.image_to_string(img)
    except Exception:
        return "Image uploaded (install pytesseract or upload text-based PDF for local OCR)."


def _fallback_regex_extract(raw_text: str) -> Dict[str, Any]:
    monthly = {m: 0.0 for m in MONTHS}
    for m in MONTHS:
        short = m[:3]
        pattern = rf"(?:{m}|{short})[\s:/-]*(\d{{2,5}}(?:\.\d+)?)"
        match = re.search(pattern, raw_text, re.IGNORECASE)
        if match:
            monthly[m] = _parse_number(match.group(1))

    valid_units = [u for u in monthly.values() if u > 0]
    avg_monthly = round(sum(valid_units) / len(valid_units), 2) if valid_units else 0.0
    annual = round(sum(valid_units), 2) if len(valid_units) > 1 else round(avg_monthly * 12, 2)

    amount_match = re.search(r"(?:payable|amount|total)[^\d]{0,20}([\d,]{3,10})", raw_text, re.IGNORECASE)
    latest_amount = _parse_number(amount_match.group(1)) if amount_match else 0.0

    return {
        "location": "",
        "latest_bill_amount": latest_amount,
        "monthly_consumption": monthly,
        "annual_consumption": annual,
        "average_monthly_consumption": avg_monthly,
    }


def analyze_bill(uploaded_file) -> Dict[str, Any]:
    """
    Input:
        PDF or image uploaded by user

    Output:
        Dictionary containing:
        location
        latest_bill_amount
        monthly_consumption
        annual_consumption
        average_monthly_consumption
    """
    raw_text = extract_text_from_file(uploaded_file)
    api_key = st.secrets.get("GROQ_API_KEY", "") if hasattr(st, "secrets") else ""

    if not api_key:
        return _fallback_regex_extract(raw_text)

    try:
        client = Groq(api_key=api_key)
        prompt = f"""
Extract electricity bill data and return ONLY valid JSON with these exact keys:
{{
  "location": "full service address or city, empty string if not found",
  "latest_bill_amount": 0,
  "monthly_consumption": {{
    "January": 0, "February": 0, "March": 0, "April": 0,
    "May": 0, "June": 0, "July": 0, "August": 0,
    "September": 0, "October": 0, "November": 0, "December": 0
  }}
}}
Rules:
- Put kWh/units (NOT monetary amounts) in monthly_consumption.
- If a month is missing from the 12-month history, set it to 0.
- Do not include markdown fences or extra commentary.

Bill Text:
{raw_text[:8000]}
"""
        resp = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            response_format={"type": "json_object"},
        )
        data = json.loads(resp.choices[0].message.content)

        monthly_raw = data.get("monthly_consumption", {}) or {}
        monthly_clean = {m: round(_parse_number(monthly_raw.get(m, 0)), 2) for m in MONTHS}

        # Average strictly over non-zero reported months
        valid_units = [u for u in monthly_clean.values() if u > 0]
        annual_consumption = round(sum(valid_units), 2)
        avg_monthly = round(annual_consumption / len(valid_units), 2) if valid_units else 0.0

        if len(valid_units) == 1:
            annual_consumption = round(avg_monthly * 12, 2)

        return {
            "location": str(data.get("location", "")).strip(),
            "latest_bill_amount": round(_parse_number(data.get("latest_bill_amount")), 2),
            "monthly_consumption": monthly_clean,
            "annual_consumption": annual_consumption,
            "average_monthly_consumption": avg_monthly,
        }
    except Exception:
        return _fallback_regex_extract(raw_text)
