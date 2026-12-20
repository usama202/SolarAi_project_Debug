from typing import Dict


MONTHLY_FACTORS = {
    "January": 0.72,
    "February": 0.80,
    "March": 0.90,
    "April": 0.95,
    "May": 1.00,
    "June": 0.92,
    "July": 0.88,
    "August": 0.85,
    "September": 0.88,
    "October": 0.90,
    "November": 0.78,
    "December": 0.72,
}


def predict_generation(
    latitude: float,
    longitude: float,
    capacity_kw: float,
    panel_type: str = "Mono PERC",
    system_type: str = "On-Grid",
    tariff_pkr_per_kwh: float = 55.0,
) -> Dict:
    """Estimate monthly/annual solar generation (kWh) and financial savings."""
    efficiency_mult = 1.05 if "Bifacial" in panel_type or "N-Type" in panel_type else 1.0
    lat_adj = max(0.85, min(1.12, 1.0 + (30.0 - abs(latitude)) * 0.008))
    daily_peak_sun_hours = 5.2 * lat_adj * efficiency_mult
    pr = 0.80 if system_type == "On-Grid" else (0.76 if system_type == "Hybrid with Batteries" else 0.72)

    monthly_generation = {}
    for month, factor in MONTHLY_FACTORS.items():
        kwh = capacity_kw * daily_peak_sun_hours * 30.0 * factor * pr
        monthly_generation[month] = round(kwh, 1)

    annual_generation_kwh = round(sum(monthly_generation.values()), 1)
    annual_savings = round(annual_generation_kwh * tariff_pkr_per_kwh, 0)

    return {
        "monthly_generation": monthly_generation,
        "annual_generation_kwh": annual_generation_kwh,
        "annual_savings": annual_savings,
    }


def recommend_system(avg_monthly_kwh: float, outage_backup_needed: bool = False) -> Dict:
    min_capacity_kw = round(max(1.0, avg_monthly_kwh / 120.0), 1)
    if outage_backup_needed:
        system_type = "Hybrid with Batteries"
    elif avg_monthly_kwh > 0:
        system_type = "On-Grid"
    else:
        system_type = "On-Grid"

    return {
        "recommended_capacity_kw": min_capacity_kw,
        "recommended_system_type": system_type,
    }
