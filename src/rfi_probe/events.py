"""Події навколо точки: теплові аномалії NASA FIRMS (VIIRS) та бойові події ACLED.

Лише читання. Ключі з .env, у логи/повідомлення не потрапляють (URL FIRMS містить ключ, тому його не друкуємо).
Хости: окремий список, не змішується з Copernicus.
"""

from __future__ import annotations

import csv
import io
import math
import os
import re
import time
from datetime import date, timedelta
from urllib.parse import urlparse

import requests

from .config import HTTP_TIMEOUT, load_env_file, project_root

EVENT_HOSTS = frozenset({"firms.modaps.eosdis.nasa.gov", "acleddata.com", "archive-api.open-meteo.com"})
FIRMS_BASE = "https://firms.modaps.eosdis.nasa.gov/api/area/csv"
ACLED_TOKEN_URL = "https://acleddata.com/oauth/token"
ACLED_READ_URL = "https://acleddata.com/api/acled/read"

# Один і той самий супутник на всю історію: SP (архів) + NRT (свіже). NOAA-20 покриває 2018 → сьогодні.
FIRMS_SOURCES = ("VIIRS_NOAA20_SP", "VIIRS_NOAA20_NRT")
SOURCE_RE = re.compile(r"^[A-Z0-9_]{3,30}$")
KEY_RE = re.compile(r"^[A-Za-z0-9]{10,64}$")
MAX_DAYS_PER_CALL = 5  # FIRMS area API: діапазон 1..5 днів (10 дає HTTP 400)
MAX_ACLED_ROWS = 5000


def _check(url: str) -> None:
    p = urlparse(url)
    if p.scheme != "https" or p.hostname not in EVENT_HOSTS:
        raise RuntimeError(f"Заборонений хост: {p.hostname!r}")  # без query: там може бути ключ


def _get(session: requests.Session, url: str, **kw) -> requests.Response:
    _check(url)
    resp = session.get(url, timeout=HTTP_TIMEOUT, allow_redirects=False, **kw)
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code} від {urlparse(url).hostname}")
    time.sleep(0.3)
    return resp


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _env(name: str) -> str:
    load_env_file(project_root() / ".env")
    v = os.environ.get(name, "")
    if not v:
        raise SystemExit(f"Немає {name} у .env")
    return v


def fetch_firms_area(session: requests.Session, area: tuple[float, float, float, float], start: date, end: date,
                     sources=FIRMS_SOURCES) -> list[dict]:
    """Усі піксельні детекції VIIRS у прямокутнику (west, south, east, north) за [start, end).
    Один великий запит коштує лише вдвічі більше квоти за малий, тому для багатьох точок це набагато дешевше."""
    key = _env("FIRMS_MAP_KEY")
    if not KEY_RE.match(key):
        raise SystemExit("FIRMS_MAP_KEY має дивний формат")
    w, s_, e, n = area
    area_s = f"{w:.4f},{s_:.4f},{e:.4f},{n:.4f}"
    avail = {}
    for line in _get(session, f"https://firms.modaps.eosdis.nasa.gov/api/data_availability/csv/{key}/ALL").text.splitlines()[1:]:
        parts = line.split(",")
        if len(parts) == 3:
            try:
                avail[parts[0]] = (date.fromisoformat(parts[1]), date.fromisoformat(parts[2]))
            except ValueError:
                pass
    seen: set[tuple] = set()
    out: list[dict] = []
    for src in sources:
        if not SOURCE_RE.match(src):
            raise ValueError("Недопустиме ім'я джерела")
        if src not in avail:
            continue
        lo, hi = avail[src]  # запит поза діапазоном джерела дає HTTP 400
        d = max(start, lo)
        stop = min(end, hi + timedelta(days=1))
        while d < stop:
            days = min(MAX_DAYS_PER_CALL, (stop - d).days)
            text = _get(session, f"{FIRMS_BASE}/{key}/{src}/{area_s}/{days}/{d.isoformat()}").text
            for row in csv.DictReader(io.StringIO(text)):
                try:
                    rec = {
                        "date": row["acq_date"], "time": row["acq_time"], "lat": float(row["latitude"]),
                        "lon": float(row["longitude"]), "frp": float(row.get("frp") or 0),
                        "conf": row.get("confidence", ""), "daynight": row.get("daynight", ""), "src": src,
                    }
                except (KeyError, ValueError):
                    continue
                k = (rec["date"], rec["time"], round(rec["lat"], 4), round(rec["lon"], 4))
                if k not in seen:
                    seen.add(k)
                    out.append(rec)
            d += timedelta(days=days)
    out.sort(key=lambda r: (r["date"], r["time"]))
    return out


def fetch_firms(session: requests.Session, lat: float, lon: float, start: date, end: date,
                radius_km: float = 25.0, sources=FIRMS_SOURCES) -> list[dict]:
    """Детекції VIIRS у радіусі radius_km навколо однієї точки."""
    dlat = radius_km / 111.0
    dlon = radius_km / (111.0 * math.cos(math.radians(lat)))
    rows = fetch_firms_area(session, (lon - dlon, lat - dlat, lon + dlon, lat + dlat), start, end, sources)
    return [r for r in rows if haversine_km(lat, lon, r["lat"], r["lon"]) <= radius_km]


WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"


def fetch_weather(session: requests.Session, lat: float, lon: float, start: date, end: date) -> dict[str, list[float]]:
    """Погодинний вітер на 10 м (м/с) і опади (мм) за реаналізом ERA5 через Open-Meteo (без ключа).
    Повертає {"time": [...ISO UTC...], "wind": [...], "rain": [...]}. Передаємо лише координати публічної точки."""
    params = {"latitude": f"{lat:.3f}", "longitude": f"{lon:.3f}", "start_date": start.isoformat(),
              "end_date": end.isoformat(), "hourly": "wind_speed_10m,precipitation", "wind_speed_unit": "ms",
              "timezone": "UTC"}
    h = _get(session, WEATHER_URL, params=params).json().get("hourly", {})
    return {"time": h.get("time", []), "wind": h.get("wind_speed_10m", []), "rain": h.get("precipitation", [])}


def firms_daily(rows: list[dict]) -> list[dict]:
    """Підсумок по днях: кількість детекцій і максимальна потужність (МВт)."""
    days: dict[str, dict] = {}
    for r in rows:
        if r["conf"] == "l":  # низька впевненість відкидаємо
            continue
        d = days.setdefault(r["date"], {"date": r["date"], "n": 0, "frp_max": 0.0})
        d["n"] += 1
        d["frp_max"] = round(max(d["frp_max"], r["frp"]), 1)
    return [days[k] for k in sorted(days)]


def acled_token(session: requests.Session) -> str:
    resp = session.post(
        ACLED_TOKEN_URL,
        data={"username": _env("ACLED_USERNAME"), "password": _env("ACLED_PASSWORD"),
              "grant_type": "password", "client_id": "acled", "scope": "authenticated"},
        timeout=HTTP_TIMEOUT, allow_redirects=False,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"ACLED: токен не отримано (HTTP {resp.status_code})")
    return resp.json()["access_token"]


def fetch_acled(session: requests.Session, lat: float, lon: float, start: date, end: date,
                radius_km: float = 60.0, admin1: str = "Crimea") -> list[dict]:
    """Події ACLED в області admin1 у радіусі radius_km. Безкоштовний акаунт бачить лише старше 12 міс."""
    token = acled_token(session)
    params = {
        "_format": "json", "country": "Ukraine", "admin1": admin1, "admin1_where": "=",
        "event_date": f"{start.isoformat()}|{end.isoformat()}", "event_date_where": "BETWEEN",
        "fields": "event_id_cnty|event_date|event_type|sub_event_type|latitude|longitude|notes|source|fatalities",
        "limit": MAX_ACLED_ROWS,
    }
    resp = _get(session, ACLED_READ_URL, params=params, headers={"Authorization": f"Bearer {token}"})
    out = []
    for r in resp.json().get("data", []):
        try:
            rlat, rlon = float(r["latitude"]), float(r["longitude"])
        except (KeyError, ValueError, TypeError):
            continue
        dist = haversine_km(lat, lon, rlat, rlon)
        if dist <= radius_km:
            out.append({
                "id": str(r.get("event_id_cnty", ""))[:30], "date": r["event_date"],
                "type": r.get("event_type", ""), "sub": r.get("sub_event_type", ""),
                "lat": rlat, "lon": rlon, "dist_km": round(dist, 1),
                "notes": str(r.get("notes", ""))[:400], "source": str(r.get("source", ""))[:120],
            })
    out.sort(key=lambda e: e["date"])
    return out
