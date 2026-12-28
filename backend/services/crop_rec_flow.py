"""
services/crop_rec_flow.py

In-memory state machine for the multi-turn WhatsApp crop recommendation flow.
Keyed by normalized phone with a 30-minute inactivity expiry.
"""

import time
from datetime import date
from typing import Any

import pandas as pd

from crop_recommendation.crop_api import load_artifact
from farmer_store import (
    get_farmer,
    get_farmer_language,
    get_farmer_location,
    normalize_phone,
)
from services.crop_rec_service import (
    SEASON_DISPLAY_NAMES,
    SOIL_TYPE_LOOKUP,
    _alias_matches,
    _compose_english_reply,
    _extract_soil_type,
    _get_median_mandi_price,
    _is_dont_know,
    _translate_reply,
    extract_soil_card,
    fetch_season_climate,
    get_rotation_note,
    recommend_crops_for_farmer,
    resolve_soil_features,
)
from services.location_state import _pending_location

SESSION_TTL_SECONDS = 30 * 60  # 30 minutes

# In-memory session store keyed by normalized phone
_sessions: dict[str, dict[str, Any]] = {}

INTENT_PHRASES = (
    "which crop should i grow",
    "what to grow",
    "kaun si fasal",
    "kya ugau",
)

CANCEL_WORDS = {"cancel", "stop", "ruko"}
CONFIRM_WORDS = {"yes", "y", "haan", "ha", "han", "ok", "okay", "confirm", "sahi", "theek"}
REJECT_WORDS = {"no", "n", "nahi", "na", "galat", "wrong"}
DONT_KNOW_PHRASES = (
    "don't know",
    "dont know",
    "do not know",
    "no idea",
    "pata nahi",
    "nahi pata",
    "malum nahi",
    "skip",
)


def is_intent(text: str | None) -> bool:
    """Return True only when text contains an explicit crop-recommendation trigger phrase."""
    if not text:
        return False
    t = " ".join(text.lower().split())
    return any(phrase in t for phrase in INTENT_PHRASES)


def _cleanup_if_expired(pid: str) -> dict[str, Any] | None:
    session = _sessions.get(pid)
    if not session:
        return None
    if time.time() - session["updated_at"] > SESSION_TTL_SECONDS:
        _clear_session(pid)
        return None
    return session


def _clear_session(pid: str) -> None:
    _sessions.pop(pid, None)
    pending = _pending_location.get(pid)
    if isinstance(pending, dict) and pending.get("waiting") == "crop_rec":
        _pending_location.pop(pid, None)


def active(phone: str) -> bool:
    """Return True if a non-expired crop recommendation session is active for phone."""
    pid = normalize_phone(phone)
    return _cleanup_if_expired(pid) is not None


SEASON_ALIASES: dict[str, tuple[str, ...]] = {
    "kharif": ("kharif", "monsoon", "rainy", "barsaat", "barsat", "खरीफ", "मानसून", "बरसात"),
    "rabi": ("rabi", "winter", "cold", "sardi", "thand", "रबी", "सर्दी", "ठंड"),
    "zaid": ("zaid", "summer", "hot", "garmi", "जायद", "गर्मी"),
}


def _detect_season(text: str | None) -> str:
    t = " ".join((text or "").lower().split())
    for season, aliases in SEASON_ALIASES.items():
        if any(_alias_matches(t, alias) for alias in aliases):
            return season
    month = date.today().month
    if 6 <= month <= 10:
        return "kharif"
    if month in (11, 12, 1, 2):
        return "rabi"
    return "zaid"


def _is_cancel(text: str | None) -> bool:
    t = " ".join((text or "").lower().split())
    return t in CANCEL_WORDS


async def _translate_for_phone(pid: str, english_text: str) -> str:
    lang = get_farmer_language(pid)
    return await _translate_reply(english_text, lang)


def _soil_prompt_english(season: str) -> str:
    season_label = SEASON_DISPLAY_NAMES.get(season, season.title())
    return (
        f"Got it — planning for *{season_label}*.\n"
        "To suggest the best crops, please send any one of these:\n"
        "1. A *photo of your Soil Health Card*\n"
        "2. Your *soil type* — black (kaali), red (laal), sandy (retili), loamy (domat), clay (chikni), or alluvial (kachari)\n"
        "3. Reply *don't know* (or *pata nahi*) to use regional defaults."
    )


def _format_card_readback_english(card_data: dict) -> str:
    parts = []
    for key in ("N", "P", "K"):
        entry = card_data.get(key) or {}
        val = entry.get("value")
        unit = entry.get("unit") or ""
        rating = entry.get("rating")
        val_str = f"{val} {unit}".strip() if val is not None else "not legible"
        rat_str = f" ({rating})" if rating else ""
        parts.append(f"- {key}: {val_str}{rat_str}")
    ph = card_data.get("ph")
    parts.append(f"- pH: {ph if ph is not None else 'not legible'}")
    return (
        "I read these values from your Soil Health Card:\n"
        + "\n".join(parts)
        + "\n\nReply *YES* to confirm and get recommendations, or reply with your *soil type* (e.g. black, red, loamy) or *NO* to upload a clearer photo."
    )


async def _run_with_confirmed_card(
    pid: str,
    season: str,
    lat: float | None,
    lng: float | None,
    card_data: dict,
) -> str:
    farmer = get_farmer(pid)
    saved_lang = get_farmer_language(pid) or farmer.get("language")

    soil_features, tier = resolve_soil_features(tier="card", card_data=card_data)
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

    recommendations = [
        {
            "crop": str(model.classes_[i]),
            "model_score": round(float(probabilities[i]) * 100, 2),
            "median_modal_price": _get_median_mandi_price(str(model.classes_[i])),
        }
        for i in top_indices
    ]

    rotation_note = get_rotation_note(farmer.get("crops"), recommendations)
    english_reply = _compose_english_reply(
        recommendations=recommendations,
        tier=tier,
        season=season,
        climate_fallback=climate["climate_fallback"],
        rotation_note=rotation_note,
    )
    return await _translate_reply(english_reply, saved_lang)


async def start(phone: str, text: str) -> str:
    """Start the crop recommendation flow for phone."""
    pid = normalize_phone(phone)
    season = _detect_season(text)
    loc = get_farmer_location(pid)

    if not loc:
        _sessions[pid] = {
            "state": "awaiting_location",
            "season": season,
            "lat": None,
            "lng": None,
            "card_data": None,
            "updated_at": time.time(),
        }
        _pending_location[pid] = {"waiting": "crop_rec"}
        msg = (
            "To check your local climate for crop recommendations, please share your *WhatsApp location*.\n"
            "(Attachment > Location > Send Current Location)\n\n"
            "You can reply *cancel* anytime to stop."
        )
        return await _translate_for_phone(pid, msg)

    _sessions[pid] = {
        "state": "awaiting_soil",
        "season": season,
        "lat": loc["lat"],
        "lng": loc["lng"],
        "card_data": None,
        "updated_at": time.time(),
    }
    return await _translate_for_phone(pid, _soil_prompt_english(season))


async def after_location(phone: str, lat: float, lng: float) -> str:
    """Continue the crop recommendation flow after receiving WhatsApp location."""
    pid = normalize_phone(phone)
    session = _cleanup_if_expired(pid)
    season = session["season"] if session else _detect_season(None)

    _sessions[pid] = {
        "state": "awaiting_soil",
        "season": season,
        "lat": lat,
        "lng": lng,
        "card_data": None,
        "updated_at": time.time(),
    }
    return await _translate_for_phone(pid, _soil_prompt_english(season))


async def handle(phone: str, body: str, image_path: str | None = None) -> str:
    """Handle all text and image messages while the crop recommendation flow is active."""
    pid = normalize_phone(phone)
    session = _cleanup_if_expired(pid)
    if not session:
        return await start(pid, body)

    session["updated_at"] = time.time()

    if _is_cancel(body):
        _clear_session(pid)
        return await _translate_for_phone(
            pid, "Crop recommendation cancelled. Koi aur madad chahiye? 🌾"
        )

    state = session["state"]
    season = session["season"]
    lat = session["lat"]
    lng = session["lng"]

    if state == "awaiting_location":
        return await _translate_for_phone(
            pid,
            "Please share your *WhatsApp location* (Attachment > Location > Send Current Location), or reply *cancel* to stop.",
        )

    if image_path:
        card_data = await extract_soil_card(image_path)
        if not card_data:
            session["state"] = "awaiting_soil"
            session["card_data"] = None
            return await _translate_for_phone(
                pid,
                "I could not clearly read a Soil Health Card from that photo. Please send a clearer photo, or reply with your *soil type* (black, red, sandy, loamy, clay, alluvial) or *don't know*.",
            )
        session["card_data"] = card_data
        session["state"] = "awaiting_card_confirm"
        return await _translate_for_phone(pid, _format_card_readback_english(card_data))

    if state == "awaiting_card_confirm":
        tokens = set((body or "").lower().split())
        if tokens & CONFIRM_WORDS:
            card_data = session.get("card_data")
            _clear_session(pid)
            return await _run_with_confirmed_card(pid, season, lat, lng, card_data)

        soil_type = _extract_soil_type(body)
        if soil_type or _is_dont_know(body):
            _clear_session(pid)
            result = await recommend_crops_for_farmer(
                phone=pid,
                season=season,
                lat=lat,
                lng=lng,
                soil_type=soil_type,
            )
            return result["reply"]

        if tokens & REJECT_WORDS:
            session["card_data"] = None
            session["state"] = "awaiting_soil"
            return await _translate_for_phone(
                pid,
                "Okay, discarded those values. Please send a clearer Soil Health Card photo, reply with your *soil type* (black, red, sandy, loamy, clay, alluvial), or reply *don't know*.",
            )

        return await _translate_for_phone(
            pid,
            "Please reply *YES* to confirm the card values, *NO* to re-upload, or enter your *soil type* (black, red, sandy, loamy, clay, alluvial).",
        )

    # state == "awaiting_soil"
    soil_type = _extract_soil_type(body)
    if soil_type or _is_dont_know(body):
        _clear_session(pid)
        result = await recommend_crops_for_farmer(
            phone=pid,
            season=season,
            lat=lat,
            lng=lng,
            soil_type=soil_type,
        )
        return result["reply"]

    return await _translate_for_phone(
        pid,
        "Please send a *Soil Health Card photo*, reply with a *soil type* (black, red, sandy, loamy, clay, alluvial), or reply *don't know*.",
    )
