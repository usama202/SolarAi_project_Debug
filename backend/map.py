import io
import math
from typing import Dict, List, Tuple

import requests
import streamlit as st
from PIL import Image, ImageDraw
from pyproj import Transformer
from shapely.geometry import Polygon, box


def _coords_to_latlon(polygon_coordinates: List) -> List[Tuple[float, float]]:
    """Normalize GeoJSON [lon, lat] or (lat, lon) tuples into (lat, lon)."""
    pts = []
    for p in polygon_coordinates:
        a, b = float(p[0]), float(p[1])
        if abs(a) > 60 and abs(b) <= 60:
            pts.append((b, a))
        else:
            pts.append((a, b))
    return pts


def geocode_location(location_query: str) -> Tuple[float, float]:
    """Resolve a text location to (lat, lon) using OpenStreetMap Nominatim."""
    if not location_query.strip():
        return (24.8607, 67.0011)  # Default: Karachi
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": location_query, "format": "json", "limit": 1},
            headers={"User-Agent": "SolarAI-Hackathon-App/1.0"},
            timeout=6,
        )
        if resp.status_code == 200 and resp.json():
            item = resp.json()[0]
            return (float(item["lat"]), float(item["lon"]))
    except Exception:
        pass
    return (24.8607, 67.0011)


def calculate_roof_capacity(
    polygon_coordinates,
    panel_wattage: float = 550.0,
    panel_area: float = 2.58,
    usable_area_factor: float = 0.80,
) -> Dict:
    """
    Input:
        polygon_coordinates: Roof boundary coordinates
        panel_wattage: Panel rating in watts
        panel_area: Panel dimensions in square metres
        usable_area_factor: Estimated usable roof proportion
    """
    latlon_pts = _coords_to_latlon(polygon_coordinates)
    if len(latlon_pts) < 3:
        return {
            "roof_area_sqm": 0.0,
            "usable_area_sqm": 0.0,
            "maximum_panels": 0,
            "maximum_capacity_kw": 0.0,
            "center_lat": 24.8607,
            "center_lon": 67.0011,
            "panel_positions_m": [],
            "polygon_m": [],
        }

    avg_lat = sum(p[0] for p in latlon_pts) / len(latlon_pts)
    avg_lon = sum(p[1] for p in latlon_pts) / len(latlon_pts)
    scale = math.cos(math.radians(avg_lat))
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)

    poly_m_pts = []
    for lat, lon in latlon_pts:
        x, y = transformer.transform(lon, lat)
        poly_m_pts.append((x * scale, y * scale))

    poly_m = Polygon(poly_m_pts)
    roof_area_sqm = round(poly_m.area, 2)
    usable_area_sqm = round(roof_area_sqm * usable_area_factor, 2)

    panel_w = math.sqrt(max(panel_area, 0.5) / 2.0)
    panel_h = max(panel_area, 0.5) / panel_w
    gap = 0.15

    minx, miny, maxx, maxy = poly_m.bounds
    placed = []
    y = miny + gap
    while y + panel_h <= maxy:
        x = minx + gap
        while x + panel_w <= maxx:
            cand = box(x, y, x + panel_w, y + panel_h)
            if poly_m.contains(cand):
                placed.append((x, y, x + panel_w, y + panel_h))
            x += panel_w + gap
        y += panel_h + gap

    max_by_area = int(usable_area_sqm // panel_area) if panel_area > 0 else 0
    maximum_panels = min(len(placed), max_by_area) if placed else max_by_area
    placed = placed[:maximum_panels]
    maximum_capacity_kw = round((maximum_panels * panel_wattage) / 1000.0, 2)

    return {
        "roof_area_sqm": roof_area_sqm,
        "usable_area_sqm": usable_area_sqm,
        "maximum_panels": maximum_panels,
        "maximum_capacity_kw": maximum_capacity_kw,
        "center_lat": avg_lat,
        "center_lon": avg_lon,
        "panel_positions_m": placed,
        "polygon_m": poly_m_pts,
    }


def render_roof_layout_image(roof_result: Dict, size=(720, 480)) -> Image.Image:
    """Draws satellite background (if Google Static Maps key available), roof polygon, and solar panels."""
    poly_m = roof_result.get("polygon_m", [])
    panels = roof_result.get("panel_positions_m", [])
    W, H = size

    img = None
    api_key = st.secrets.get("GOOGLE_MAPS_API_KEY", "") if hasattr(st, "secrets") else ""
    if api_key and roof_result.get("center_lat"):
        url = (
            f"https://maps.googleapis.com/maps/api/staticmap?"
            f"center={roof_result['center_lat']},{roof_result['center_lon']}"
            f"&zoom=20&size={W}x{H}&maptype=satellite&key={api_key}"
        )
        try:
            r = requests.get(url, timeout=8)
            if r.status_code == 200:
                img = Image.open(io.BytesIO(r.content)).convert("RGBA")
        except Exception:
            pass

    if img is None:
        img = Image.new("RGBA", (W, H), (22, 30, 40, 255))

    draw = ImageDraw.Draw(img, "RGBA")
    if not poly_m:
        return img.convert("RGB")

    xs = [p[0] for p in poly_m]
    ys = [p[1] for p in poly_m]
    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    pad = 40
    scale = min((W - 2 * pad) / max(maxx - minx, 1), (H - 2 * pad) / max(maxy - miny, 1))

    def to_px(x, y):
        px = pad + (x - minx) * scale
        py = H - (pad + (y - miny) * scale)
        return (px, py)

    poly_px = [to_px(x, y) for x, y in poly_m]
    draw.polygon(poly_px, fill=(255, 200, 0, 35), outline=(255, 200, 0, 235))

    for x1, y1, x2, y2 in panels:
        p1 = to_px(x1, y2)
        p2 = to_px(x2, y1)
        draw.rectangle([p1, p2], fill=(22, 72, 145, 215), outline=(140, 200, 255, 255), width=2)

    return img.convert("RGB")
