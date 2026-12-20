import folium
from folium.plugins import Draw
import pandas as pd
import plotly.express as px
import streamlit as st
from streamlit_folium import st_folium

from backend.bill import analyze_bill
from backend.map import calculate_roof_capacity, geocode_location, render_roof_layout_image
from backend.predict import predict_generation, recommend_system
from backend.quote import generate_quote, generate_quote_pdf

st.set_page_config(page_title="SolarAI Assessment & Quote", page_icon="☀️", layout="wide")

st.title("☀️ SolarAI — Smart Solar Assessment & Quotation")
st.caption("Upload your electricity bill, map your roof, forecast generation, and export a branded PDF quotation.")

# Initialize session defaults
defaults = {
    "location": "",
    "avg_consumption": 0.0,
    "latest_bill_amount": 0.0,
    "monthly_consumption": {},
    "lat": 24.8607,
    "lon": 67.0011,
    "capacity_kw": 5.5,
    "panel_type": "550W Mono PERC",
    "system_type": "On-Grid",
    "quote_saved": False,
}
for k, v in defaults.items():
    st.session_state.setdefault(k, v)

tabs = st.tabs([
    "1️⃣ Start Assessment (Bill Upload)",
    "2️⃣ Roof Mapping & Panel Layout",
    "3️⃣ Generation Forecast & Savings",
    "4️⃣ Quotation & PDF Export",
])

# TAB 1: BILL UPLOAD FIRST
with tabs[0]:
    st.subheader("Upload Latest Electricity Bill")
    uploaded_bill = st.file_uploader(
        "Upload PDF or Image (PNG/JPG) — fields below will auto-fill",
        type=["pdf", "png", "jpg", "jpeg"],
    )
    if uploaded_bill and st.session_state.get("last_bill_name") != uploaded_bill.name:
        with st.spinner("Extracting bill data with OCR + Groq AI..."):
            bill_data = analyze_bill(uploaded_bill)
            st.session_state["location"] = bill_data.get("location", "")
            st.session_state["avg_consumption"] = float(bill_data.get("average_monthly_consumption", 0.0))
            st.session_state["latest_bill_amount"] = float(bill_data.get("latest_bill_amount", 0.0))
            st.session_state["monthly_consumption"] = bill_data.get("monthly_consumption", {})
            st.session_state["last_bill_name"] = uploaded_bill.name
            if st.session_state["location"]:
                lat, lon = geocode_location(st.session_state["location"])
                st.session_state["lat"], st.session_state["lon"] = lat, lon
        st.success("Bill analyzed successfully!")

    col1, col2, col3 = st.columns(3)
    with col1:
        st.session_state["location"] = st.text_input("Site Location", value=st.session_state["location"])
    with col2:
        st.session_state["avg_consumption"] = st.number_input(
            "Avg Monthly Units (kWh)", min_value=0.0, value=float(st.session_state["avg_consumption"])
        )
    with col3:
        st.session_state["latest_bill_amount"] = st.number_input(
            "Latest Bill Amount (PKR)", min_value=0.0, value=float(st.session_state["latest_bill_amount"])
        )

    if st.session_state["monthly_consumption"]:
        df_bill = pd.DataFrame(
            list(st.session_state["monthly_consumption"].items()), columns=["Month", "Units (kWh)"]
        )
        st.plotly_chart(px.bar(df_bill, x="Month", y="Units (kWh)", title="Past 12 Months Consumption"), use_container_width=True)

# TAB 2: ROOF MAPPING
with tabs[1]:
    st.subheader("Draw Roof Boundary & Place Solar Panels")
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        if st.button("Locate Address on Map"):
            lat, lon = geocode_location(st.session_state["location"])
            st.session_state["lat"], st.session_state["lon"] = lat, lon
    with c2:
        panel_choice = st.selectbox("Panel Type", ["550W Mono PERC", "580W N-Type Bifacial", "450W Polycrystalline"])
        st.session_state["panel_type"] = panel_choice
        panel_wattage = 580.0 if "580" in panel_choice else (450.0 if "450" in panel_choice else 550.0)
        panel_area = 2.58 if panel_wattage >= 550 else 2.15
    with c3:
        usable_factor = st.slider("Usable Roof Factor", 0.5, 0.95, 0.80, 0.05)

    m = folium.Map(location=[st.session_state["lat"], st.session_state["lon"]], zoom_start=19, tiles="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}", attr="Google Satellite")
    Draw(export=False, draw_options={"polygon": True, "rectangle": True, "polyline": False, "circle": False, "marker": False, "circlemarker": False}).add_to(m)
    map_out = st_folium(m, width=None, height=450, key="roof_map")

    if map_out and map_out.get("all_drawings"):
        geom = map_out["all_drawings"][-1].get("geometry", {})
        if geom.get("type") == "Polygon":
            coords = geom["coordinates"][0]
            roof_res = calculate_roof_capacity(coords, panel_wattage=panel_wattage, panel_area=panel_area, usable_area_factor=usable_factor)
            st.session_state["roof_res"] = roof_res
            st.session_state["capacity_kw"] = roof_res["maximum_capacity_kw"]

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Roof Area", f"{roof_res['roof_area_sqm']} m²")
            m2.metric("Usable Area", f"{roof_res['usable_area_sqm']} m²")
            m3.metric("Max Panels", f"{roof_res['maximum_panels']}")
            m4.metric("Max Capacity", f"{roof_res['maximum_capacity_kw']} kW")

            img = render_roof_layout_image(roof_res)
            st.image(img, caption=f"Estimated Panel Placement ({roof_res['maximum_panels']} panels / {roof_res['maximum_capacity_kw']} kW)", use_container_width=True)

# TAB 3: FORECAST
with tabs[2]:
    st.subheader("Solar Generation Forecast & System Recommendation")
    outage_backup = st.checkbox("Include Battery Backup for Outages?")
    rec = recommend_system(st.session_state["avg_consumption"], outage_backup_needed=outage_backup)

    col_a, col_b = st.columns(2)
    with col_a:
        capacity_kw = st.number_input("System Capacity (kW)", min_value=1.0, value=float(max(1.0, st.session_state["capacity_kw"])))
        st.session_state["capacity_kw"] = capacity_kw
    with col_b:
        system_type = st.selectbox("System Type", ["On-Grid", "Hybrid with Batteries", "Off-Grid with Batteries"], index=["On-Grid", "Hybrid with Batteries", "Off-Grid with Batteries"].index(rec["recommended_system_type"]))
        st.session_state["system_type"] = system_type

    st.info(f"Recommended minimum capacity from bill: **{rec['recommended_capacity_kw']} kW** | Recommended type: **{rec['recommended_system_type']}**")

    pred = predict_generation(st.session_state["lat"], st.session_state["lon"], capacity_kw, st.session_state["panel_type"], system_type)
    st.session_state["annual_generation_kwh"] = pred["annual_generation_kwh"]
    st.session_state["annual_savings"] = pred["annual_savings"]

    p1, p2 = st.columns(2)
    p1.metric("Annual Generation", f"{pred['annual_generation_kwh']:,.0f} kWh")
    p2.metric("Estimated Annual Savings", f"PKR {pred['annual_savings']:,.0f}")

    df_pred = pd.DataFrame(list(pred["monthly_generation"].items()), columns=["Month", "Generation (kWh)"])
    st.plotly_chart(px.bar(df_pred, x="Month", y="Generation (kWh)", title="Predicted Monthly Solar Generation"), use_container_width=True)

# TAB 4: QUOTE & PDF
with tabs[3]:
    st.subheader("Interactive Quotation & PDF Export")
    quote_cap = st.slider("Adjust System Capacity (kW)", 1.0, 50.0, float(max(1.0, st.session_state["capacity_kw"])), 0.5)
    quote = generate_quote(quote_cap, st.session_state["panel_type"], st.session_state["system_type"])
    st.session_state["current_quote"] = quote

    df_q = pd.DataFrame({
        "Component": quote["components"],
        "Quantity": quote["quantities"],
        "Unit Price (PKR)": quote["unit_prices"],
        "Line Total (PKR)": [q * p for q, p in zip(quote["quantities"], quote["unit_prices"])],
    })
    st.dataframe(df_q, use_container_width=True)
    st.metric("Total Estimated Cost", f"PKR {quote['total_cost']:,.0f}")

    if st.button("Save Quote", type="primary"):
        st.session_state["quote_saved"] = True
        st.success("Quote saved! Download your PDF below.")

    if st.session_state.get("quote_saved"):
        pdf_bytes = generate_quote_pdf(
            quote=quote,
            customer_location=st.session_state.get("location") or "Site Location",
            capacity_kw=quote_cap,
            system_type=st.session_state["system_type"],
            panel_type=st.session_state["panel_type"],
            annual_gen_kwh=st.session_state.get("annual_generation_kwh", 0.0),
            annual_savings=st.session_state.get("annual_savings", 0.0),
        )
        st.download_button(
            label="📄 Download Quotation PDF",
            data=pdf_bytes,
            file_name="SolarAI_Quotation.pdf",
            mime="application/pdf",
        )
