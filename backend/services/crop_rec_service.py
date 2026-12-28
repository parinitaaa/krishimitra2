"""
services/crop_rec_service.py

Crop recommendation service combining:
1. Three-tier soil nutrient & pH estimation (Soil Health Card photo, soil type, or region default)
2. Seasonal climate averages from Open-Meteo archive API (with dataset-median fallback)
3. Top-3 crop prediction via crop_recommendation/crop_api.load_artifact()
4. Median mandi modal price lookup via services/market_service.get_all_latest_prices()
5. Crop-family rotation check against farmers.crops
6. English reply composition + optional AsyncGroq translation (hindi/kannada)
"""

import base64
import calendar
import json
import os
import re
import statistics
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import asyncio
import pandas as pd
import requests
from dotenv import load_dotenv
from groq import AsyncGroq

from crop_recommendation.crop_api import load_artifact
from farmer_store import get_farmer, get_farmer_language, normalize_phone
from services.db import SessionLocal
from services.market_service import get_all_latest_prices

load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))

GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
VISION_MODEL = "meta-llama/llama-4-scout-17b-16e-instruct"

DATASET_PATH = (
    Path(__file__).resolve().parent.parent
    / "crop_recommendation"
    / "Crop_recommendation.csv"
)
DATASET_FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]

# Starter soil-type lookup values — verify with ICAR regional soil standards.
SOIL_TYPE_LOOKUP: dict[str, dict[str, Any]] = {
    "black": {"N": "low", "P": "low", "K": "high", "ph": 7.8},
    "red": {"N": "low", "P": "low", "K": "medium", "ph": 6.0},
    "sandy": {"N": "low", "P": "low", "K": "low", "ph": 6.8},
    "loamy": {"N": "medium", "P": "medium", "K": "medium", "ph": 6.8},
    "clay": {"N": "medium", "P": "medium", "K": "high", "ph": 7.2},
    "alluvial": {"N": "medium", "P": "medium", "K": "high", "ph": 7.2},
}

SOIL_TYPE_ALIASES: dict[str, tuple[str, ...]] = {
    "black": ("black", "kali", "kaali", "regur", "काली", "ಕಪ್ಪು"),
    "red": ("red", "lal", "laal", "लाल", "ಕೆಂಪು"),
    "sandy": ("sandy", "sand", "ret", "reti", "balu", "रेतीली", "बलुई"),
    "loamy": ("loamy", "loam", "domat", "दोमट"),
    "clay": ("clayey", "clay", "chikni", "चिकनी"),
    "alluvial": ("alluvial", "कछारी"),
}

UNKNOWN_SOIL_PHRASES: tuple[str, ...] = (
    "don't know",
    "dont know",
    "do not know",
    "not sure",
    "no idea",
    "pata nahi",
    "nahi pata",
    "malum nahi",
    "पता नहीं",
    "skip",
)


def _alias_matches(text: str, alias: str) -> bool:
    """Match alias as a whole word using (?<!\\w)...(?!\\w) for Latin, Devanagari, and Kannada."""
    pattern = rf"(?<!\w){re.escape(alias)}(?!\w)"
    return re.search(pattern, text) is not None


def _is_dont_know(text: str | None) -> bool:
    """Return True if text expresses unknown soil type."""
    t = " ".join((text or "").lower().split())
    if not t:
        return False
    return any(_alias_matches(t, phrase) for phrase in UNKNOWN_SOIL_PHRASES)


def _extract_soil_type(text: str | None) -> str | None:
    """
    Extract canonical soil type from English, Hindi, Hinglish, or Kannada text.
    Checks unknown phrases first (returning None so 'don't know' never matches a soil type).
    If multiple soil types appear, the first matching type in SOIL_TYPE_ALIASES order
    (black > red > sandy > loamy > clay > alluvial) wins.
    """
    t = " ".join((text or "").lower().split())
    if not t or _is_dont_know(t):
        return None
    for soil_type, aliases in SOIL_TYPE_ALIASES.items():
        if any(_alias_matches(t, alias) for alias in aliases):
            return soil_type
    return None

RATING_TO_PERCENTILE = {
    "low": 0.25,
    "medium": 0.50,
    "high": 0.75,
}

SEASON_MONTHS: dict[str, list[int]] = {
    "kharif": [6, 7, 8, 9, 10],
    "rabi": [11, 12, 1, 2, 3],
    "zaid": [3, 4, 5, 6],
}

# Mapping from Crop_recommendation.csv labels to exact mandi_prices.commodity values.
# None means no matching commodity in mandi_prices.
CROP_TO_MANDI_COMMODITY: dict[str, str | None] = {
    "apple": "Apple",
    "banana": "Banana",
    "blackgram": "Black Gram (Urd Beans)(Whole)",
    "chickpea": "Bengal Gram(Gram)(Whole)",
    "coconut": "Coconut",
    "coffee": None,
    "cotton": "Cotton",
    "grapes": "Grapes",
    "jute": None,
    "kidneybeans": None,
    "lentil": None,
    "maize": "Maize",
    "mango": "Mango",
    "mothbeans": "Mataki",
    "mungbean": "Green Gram (Moong)(Whole)",
    "muskmelon": "Karbuja(Musk Melon)",
    "orange": "Orange",
    "papaya": None,
    "pigeonpeas": "Arhar(Tur/Red Gram)(Whole)",
    "pomegranate": None,
    "rice": "Paddy(Common)",
    "watermelon": None,
}

CROP_FAMILIES: dict[str, str] = {
    # Poaceae (cereals/millets)
    "rice": "Poaceae",
    "paddy": "Poaceae",
    "wheat": "Poaceae",
    "maize": "Poaceae",
    "corn": "Poaceae",
    "jowar": "Poaceae",
    "bajra": "Poaceae",
    # Fabaceae (legumes/pulses)
    "blackgram": "Fabaceae",
    "chickpea": "Fabaceae",
    "kidneybeans": "Fabaceae",
    "lentil": "Fabaceae",
    "mothbeans": "Fabaceae",
    "mungbean": "Fabaceae",
    "pigeonpeas": "Fabaceae",
    "groundnut": "Fabaceae",
    "cowpea": "Fabaceae",
    "soybean": "Fabaceae",
    # Malvaceae
    "cotton": "Malvaceae",
    "jute": "Malvaceae",
    # Cucurbitaceae
    "muskmelon": "Cucurbitaceae",
    "watermelon": "Cucurbitaceae",
    "cucumber": "Cucurbitaceae",
    # Solanaceae (common farmer crops)
    "tomato": "Solanaceae",
    "potato": "Solanaceae",
    "brinjal": "Solanaceae",
    "chilli": "Solanaceae",
    # Fruits / plantation
    "apple": "Rosaceae",
    "banana": "Musaceae",
    "coconut": "Arecaceae",
    "coffee": "Rubiaceae",
    "grapes": "Vitaceae",
    "mango": "Anacardiaceae",
    "orange": "Rutaceae",
    "papaya": "Caricaceae",
    "pomegranate": "Lythraceae",
}


def _get_async_groq() -> AsyncGroq:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise EnvironmentError("GROQ_API_KEY not set in environment")
    return AsyncGroq(api_key=api_key)


@lru_cache(maxsize=1)
def get_dataset_percentiles() -> dict[str, dict[float, float]]:
    """Return 25th/50th/75th percentiles of each feature from Crop_recommendation.csv."""
    df = pd.read_csv(DATASET_PATH)
    df.columns = df.columns.str.strip()
    df = df[DATASET_FEATURES + ["label"]].copy()
    for col in DATASET_FEATURES:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna().drop_duplicates()

    quantiles = df[DATASET_FEATURES].quantile([0.25, 0.50, 0.75])
    return {
        col: {
            0.25: float(quantiles.loc[0.25, col]),
            0.50: float(quantiles.loc[0.50, col]),
            0.75: float(quantiles.loc[0.75, col]),
        }
        for col in DATASET_FEATURES
    }


def _rating_to_value(feature: str, rating: str | None) -> float:
    """Map low/medium/high rating to 25th/50th/75th dataset percentile."""
    pct_table = get_dataset_percentiles()
    norm = (rating or "medium").strip().lower()
    q = RATING_TO_PERCENTILE.get(norm, 0.50)
    return pct_table[feature][q]


async def extract_soil_card(image_path: str) -> dict | None:
    """
    Extract N, P, K (value, unit, rating) and pH from a Soil Health Card photo
    using Groq Vision. Returns None if the image is not a soil health card.
    """
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    image_base64 = base64.standard_b64encode(path.read_bytes()).decode("utf-8")
    ext = path.suffix.lower()
    if ext == ".png":
        media_type = "image/png"
    elif ext == ".webp":
        media_type = "image/webp"
    else:
        media_type = "image/jpeg"

    prompt = """You are reading an Indian Soil Health Card photo.
First determine if the image is actually a Soil Health Card or soil test report.
If it is NOT a Soil Health Card / soil test report, return ONLY:
{"is_soil_card": false}

If it IS a Soil Health Card, extract N (Nitrogen), P (Phosphorus), K (Potassium), and pH.
Rules:
- For anything not clearly legible, return null. NEVER guess or invent numbers.
- "rating" must be "low", "medium", "high", or null.
- Return ONLY valid JSON with no markdown or explanation:
{
  "is_soil_card": true,
  "N": {"value": number or null, "unit": string or null, "rating": "low"|"medium"|"high"|null},
  "P": {"value": number or null, "unit": string or null, "rating": "low"|"medium"|"high"|null},
  "K": {"value": number or null, "unit": string or null, "rating": "low"|"medium"|"high"|null},
  "ph": number or null
}"""

    client = _get_async_groq()
    response = await client.chat.completions.create(
        model=VISION_MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{media_type};base64,{image_base64}"},
                    },
                    {"type": "text", "text": prompt},
                ],
            }
        ],
        temperature=0.0,
        max_tokens=500,
    )

    raw = (response.choices[0].message.content or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None

    if not isinstance(data, dict) or not data.get("is_soil_card"):
        return None

    result: dict[str, Any] = {}
    for nutrient in ("N", "P", "K"):
        entry = data.get(nutrient)
        if not isinstance(entry, dict):
            result[nutrient] = {"value": None, "unit": None, "rating": None}
            continue
        rating = entry.get("rating")
        if isinstance(rating, str):
            rating = rating.strip().lower()
            if rating not in ("low", "medium", "high"):
                rating = None
        else:
            rating = None
        val = entry.get("value")
        try:
            val = float(val) if val is not None else None
        except (TypeError, ValueError):
            val = None
        unit = entry.get("unit")
        result[nutrient] = {
            "value": val,
            "unit": str(unit).strip() if unit else None,
            "rating": rating,
        }

    ph_val = data.get("ph")
    try:
        ph_val = float(ph_val) if ph_val is not None else None
        if ph_val is not None and not (0.0 <= ph_val <= 14.0):
            ph_val = None
    except (TypeError, ValueError):
        ph_val = None
    result["ph"] = ph_val
    return result


def resolve_soil_features(
    tier: str | None = None,
    card_data: dict | None = None,
    soil_type: str | None = None,
) -> tuple[dict[str, float], str]:
    """
    Resolve N, P, K, ph feature values and the effective soil tier used:
    'card', 'soil_type', or 'region'.
    """
    pct_table = get_dataset_percentiles()

    if card_data and (tier in (None, "card")):
        n_rating = (card_data.get("N") or {}).get("rating")
        p_rating = (card_data.get("P") or {}).get("rating")
        k_rating = (card_data.get("K") or {}).get("rating")
        ph_val = card_data.get("ph")
        features = {
            "N": _rating_to_value("N", n_rating),
            "P": _rating_to_value("P", p_rating),
            "K": _rating_to_value("K", k_rating),
            "ph": float(ph_val) if ph_val is not None else pct_table["ph"][0.50],
        }
        return features, "card"

    st_norm = (soil_type or "").strip().lower()
    if st_norm in SOIL_TYPE_LOOKUP and (tier in (None, "soil_type")):
        spec = SOIL_TYPE_LOOKUP[st_norm]
        features = {
            "N": _rating_to_value("N", spec["N"]),
            "P": _rating_to_value("P", spec["P"]),
            "K": _rating_to_value("K", spec["K"]),
            "ph": float(spec["ph"]),
        }
        return features, "soil_type"

    features = {
        "N": _rating_to_value("N", "medium"),
        "P": _rating_to_value("P", "medium"),
        "K": _rating_to_value("K", "medium"),
        "ph": pct_table["ph"][0.50],
    }
    return features, "region"


def _last_complete_12_month_window(today: date | None = None) -> tuple[date, date]:
    """Return (start_date, end_date) covering the last 12 complete calendar months."""
    today = today or date.today()
    end_date = today.replace(day=1) - timedelta(days=1)
    year = end_date.year
    month = end_date.month - 11
    if month <= 0:
        month += 12
        year -= 1
    start_date = date(year, month, 1)
    return start_date, end_date


async def fetch_season_climate(
    lat: float | None,
    lng: float | None,
    season: str = "kharif",
) -> dict[str, Any]:
    """
    Fetch average temperature, humidity, and mean monthly rainfall for the given
    growing season over the last 12 complete months via Open-Meteo archive.
    Falls back to dataset medians on failure or missing coordinates.
    """
    pct_table = get_dataset_percentiles()
    fallback = {
        "temperature": pct_table["temperature"][0.50],
        "humidity": pct_table["humidity"][0.50],
        "rainfall": pct_table["rainfall"][0.50],
        "climate_fallback": True,
    }

    if lat is None or lng is None:
        return fallback

    season_key = (season or "kharif").strip().lower()
    target_months = set(SEASON_MONTHS.get(season_key, SEASON_MONTHS["kharif"]))
    start_date, end_date = _last_complete_12_month_window()

    params = {
        "latitude": lat,
        "longitude": lng,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "daily": "temperature_2m_mean,relative_humidity_2m_mean,precipitation_sum",
        "timezone": "auto",
    }

    try:
        resp = await asyncio.to_thread(
            requests.get,
            "https://archive-api.open-meteo.com/v1/archive",
            params=params,
            timeout=15,
        )
        resp.raise_for_status()
        payload = resp.json()
        daily = payload.get("daily") or {}
        times = daily.get("time") or []
        temps = daily.get("temperature_2m_mean") or []
        hums = daily.get("relative_humidity_2m_mean") or []
        rains = daily.get("precipitation_sum") or []

        if not times or not temps or not rains:
            return fallback

        season_temps: list[float] = []
        season_hums: list[float] = []
        monthly_rain: dict[tuple[int, int], float] = {}
        monthly_day_count: dict[tuple[int, int], int] = {}

        for idx, day_str in enumerate(times):
            dt = date.fromisoformat(day_str)
            if dt.month not in target_months:
                continue
            ym = (dt.year, dt.month)
            t_val = temps[idx] if idx < len(temps) else None
            h_val = hums[idx] if idx < len(hums) else None
            r_val = rains[idx] if idx < len(rains) else None

            if t_val is not None:
                season_temps.append(float(t_val))
            if h_val is not None:
                season_hums.append(float(h_val))
            if r_val is not None:
                monthly_rain[ym] = monthly_rain.get(ym, 0.0) + float(r_val)
                monthly_day_count[ym] = monthly_day_count.get(ym, 0) + 1

        # Keep only complete calendar months
        complete_monthly_rains = [
            total
            for ym, total in monthly_rain.items()
            if monthly_day_count.get(ym, 0) >= calendar.monthrange(ym[0], ym[1])[1]
        ]

        if not season_temps or not complete_monthly_rains:
            return fallback

        return {
            "temperature": round(statistics.mean(season_temps), 2),
            "humidity": round(statistics.mean(season_hums), 2)
            if season_hums
            else pct_table["humidity"][0.50],
            "rainfall": round(statistics.mean(complete_monthly_rains), 2),
            "climate_fallback": False,
        }
    except Exception:
        return fallback


def _get_median_mandi_price(crop_name: str) -> float | None:
    """Return median modal_price (Rs/quintal) for a model crop, or None if unmapped/unavailable."""
    commodity = CROP_TO_MANDI_COMMODITY.get(crop_name.strip().lower())
    if not commodity:
        return None
    db = SessionLocal()
    try:
        rows = get_all_latest_prices(commodity, db)
    except Exception:
        return None
    finally:
        db.close()

    prices = [
        float(r["modal_price"])
        for r in rows
        if r.get("modal_price") is not None and float(r["modal_price"]) > 0
    ]
    if not prices:
        return None
    return round(statistics.median(prices), 2)


def get_rotation_note(last_crops: list[str] | None, top_crops: list[dict]) -> str | None:
    """Return a rotation note if the farmer's last crop shares a botanical family with top recommendations."""
    if not last_crops:
        return None
    last_crop = str(last_crops[-1]).strip().lower()
    last_family = CROP_FAMILIES.get(last_crop)
    if not last_family:
        return None

    matching = [
        c["crop"]
        for c in top_crops
        if CROP_FAMILIES.get(c["crop"].strip().lower()) == last_family
    ]
    if not matching:
        return None

    return (
        f"Rotation note: Your last crop ({last_crop.title()}) belongs to the {last_family} family, "
        f"same as {', '.join(m.title() for m in matching)}. Consider rotating with a different crop family to reduce soil pest/nutrient depletion."
    )


async def _translate_reply(english_text: str, language: str | None) -> str:
    """Translate English reply to hindi or kannada using AsyncGroq at temperature 0."""
    lang = (language or "").strip().lower()
    if lang not in ("hindi", "kannada"):
        return english_text

    lang_label = "Hindi" if lang == "hindi" else "Kannada"
    try:
        client = _get_async_groq()
        response = await client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"Translate the following agricultural advisory into natural, farmer-friendly {lang_label}. "
                        "Keep all numbers, percentages, currency amounts, and crop names unchanged. "
                        "Return ONLY the translated text."
                    ),
                },
                {"role": "user", "content": english_text},
            ],
            temperature=0,
            max_tokens=700,
        )
        translated = (response.choices[0].message.content or "").strip()
        return translated or english_text
    except Exception as exc:
        print(f"[CropRec] {lang_label} translation unavailable: {exc}")
        return english_text


def _compose_english_reply(
    recommendations: list[dict],
    tier: str,
    season: str,
    climate_fallback: bool,
    rotation_note: str | None,
) -> str:
    tier_labels = {
        "card": "Soil Health Card photo",
        "soil_type": "Soil type estimate",
        "region": "Regional default (medium nutrients)",
    }
    lines = [
        f"*Top 3 Crop Recommendations ({season.title()} season)*",
        f"Soil basis: {tier_labels.get(tier, tier)}",
    ]
    if climate_fallback:
        lines.append(
            "Note: Live historical weather was unavailable; dataset median climate values were used."
        )
    lines.append("")

    for idx, rec in enumerate(recommendations, 1):
        crop_title = rec["crop"].title()
        score = rec["model_score"]
        price = rec.get("median_modal_price")
        price_str = f" | Median mandi price: Rs.{price}/quintal" if price is not None else ""
        lines.append(f"{idx}. *{crop_title}* — Suitability score: {score}%{price_str}")

    if rotation_note:
        lines.append("")
        lines.append(rotation_note)

    lines.append("")
    lines.append(
        "Note: Mandi price per quintal is not the same as profit (input costs, yield, and local demand vary)."
    )
    lines.append("")
    lines.append("Koi aur madad chahiye? 🌾")
    return "\n".join(lines)


async def recommend_crops_for_farmer(
    phone: str,
    season: str = "kharif",
    lat: float | None = None,
    lng: float | None = None,
    soil_type: str | None = None,
    card_image_path: str | None = None,
    card_data: dict | None = None,
    language: str = "english",
) -> dict[str, Any]:
    """
    End-to-end crop recommendation for a farmer.
    Returns structured recommendations, metadata, and localized reply text.
    """
    pid = normalize_phone(phone)
    farmer = get_farmer(pid)
    saved_lang = get_farmer_language(pid) or farmer.get("language")
    requested_language = str(language or "english").strip().lower()
    effective_language = (
        requested_language
        if requested_language in ("english", "hindi", "kannada")
        else (saved_lang or "english")
    )

    if card_data is None and card_image_path:
        card_data = await extract_soil_card(card_image_path)

    effective_soil_type = soil_type or farmer.get("soil_type")
    if effective_soil_type and effective_soil_type.strip().lower() == "unknown":
        effective_soil_type = None

    soil_features, tier = resolve_soil_features(
        card_data=card_data,
        soil_type=effective_soil_type,
    )
    climate = await fetch_season_climate(lat=lat, lng=lng, season=season)

    feature_values = {
        "N": soil_features["N"],
        "P": soil_features["P"],
        "K": soil_features["K"],
        "temperature": climate["temperature"],
        "humidity": climate["humidity"],
        "ph": soil_features["ph"],
        "rainfall": climate["rainfall"],
    }

    artifact = load_artifact()
    model = artifact["model"]
    features_order = artifact["features"]
    row = pd.DataFrame([[feature_values[f] for f in features_order]], columns=features_order)

    probabilities = model.predict_proba(row)[0]
    top_indices = probabilities.argsort()[::-1][:3]

    recommendations = []
    for i in top_indices:
        crop_name = str(model.classes_[i])
        recommendations.append(
            {
                "crop": crop_name,
                "model_score": round(float(probabilities[i]) * 100, 2),
                "median_modal_price": _get_median_mandi_price(crop_name),
            }
        )

    rotation_note = get_rotation_note(farmer.get("crops"), recommendations)
    english_reply = _compose_english_reply(
        recommendations=recommendations,
        tier=tier,
        season=season,
        climate_fallback=climate["climate_fallback"],
        rotation_note=rotation_note,
    )
    reply = await _translate_reply(english_reply, effective_language)

    return {
        "status": "success",
        "tier": tier,
        "season": season,
        "climate_fallback": climate["climate_fallback"],
        "features_used": feature_values,
        "recommendations": recommendations,
        "rotation_note": rotation_note,
        "reply": reply,
    }
