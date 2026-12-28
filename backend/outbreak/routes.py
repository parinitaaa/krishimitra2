from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from outbreak.service import handle_new_detection
from services.db import get_db
from sqlalchemy import text
from pydantic import BaseModel, Field
from datetime import datetime, timedelta, timezone
from math import cos, floor, radians

router = APIRouter(tags=["Outbreak Radar"])


class DiseaseObservation(BaseModel):
    farmer_id: str = Field(min_length=1, max_length=128)
    disease: str = Field(min_length=2, max_length=160)
    crop: str | None = Field(default=None, max_length=100)
    confidence: float = Field(ge=0, le=1)
    severity: str = Field(default="Unknown", max_length=30)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


def ensure_observation_table(db: Session):
    dialect = db.bind.dialect.name if db.bind else ""
    if dialect == "sqlite":
        db.execute(text("""
            CREATE TABLE IF NOT EXISTS disease_observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                farmer_id TEXT NOT NULL,
                disease TEXT NOT NULL,
                crop TEXT,
                confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
                severity TEXT NOT NULL DEFAULT 'Unknown',
                latitude REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),
                longitude REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),
                detected_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
    else:
        db.execute(text("""
            CREATE TABLE IF NOT EXISTS public.disease_observations (
                id BIGSERIAL PRIMARY KEY,
                farmer_id TEXT NOT NULL,
                disease TEXT NOT NULL,
                crop TEXT,
                confidence DOUBLE PRECISION NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
                severity TEXT NOT NULL DEFAULT 'Unknown',
                latitude DOUBLE PRECISION NOT NULL CHECK (latitude BETWEEN -90 AND 90),
                longitude DOUBLE PRECISION NOT NULL CHECK (longitude BETWEEN -180 AND 180),
                detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
    db.commit()


@router.post("/outbreak/new-detection")
async def new_detection(data: dict, db: Session = Depends(get_db)):
    """
    This will be called after AI detects disease
    """

    # 1️⃣ Save detection
    db.execute(text("""
        INSERT INTO detections
        (phone, disease_name, crop_type, severity, lat, lng, spread)
        VALUES (:phone, :disease_name, :crop_type, :severity, :lat, :lng, :spread)
    """), data)

    db.commit()

    # 2️⃣ Trigger outbreak logic
    result = await handle_new_detection(db, data)

    return {
        "status": "saved",
        "outbreak_result": result
    }


@router.get("/api/outbreaks/health")
def outbreak_health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        ensure_observation_table(db)
        return {"status": "ready"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Outbreak Radar database unavailable: {exc}")


@router.post("/api/outbreaks/observations", status_code=201)
def record_observation(item: DiseaseObservation, db: Session = Depends(get_db)):
    if item.confidence < 0.70:
        return {"status": "skipped", "reason": "Confidence below 0.70 threshold"}

    ensure_observation_table(db)
    row_id = db.execute(text("""
        INSERT INTO disease_observations
            (farmer_id, disease, crop, confidence, severity, latitude, longitude)
        VALUES
            (:farmer_id, :disease, :crop, :confidence, :severity, :latitude, :longitude)
        RETURNING id
    """), {
        "farmer_id": item.farmer_id,
        "disease": item.disease.strip(),
        "crop": item.crop.strip() if item.crop else None,
        "confidence": item.confidence,
        "severity": item.severity.strip() or "Unknown",
        "latitude": item.latitude,
        "longitude": item.longitude,
    }).scalar_one()
    db.commit()
    return {"status": "recorded", "observation_id": row_id}


@router.get("/api/outbreaks")
def get_outbreak_signals(days: int = Query(default=7, ge=1, le=30), db: Session = Depends(get_db)):
    ensure_observation_table(db)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    dialect = db.bind.dialect.name if db.bind else ""
    cutoff_param = cutoff.strftime("%Y-%m-%d %H:%M:%S") if dialect == "sqlite" else cutoff
    try:
        rows = db.execute(text("""
            SELECT farmer_id, disease, crop, confidence, severity,
                   latitude, longitude, detected_at
            FROM disease_observations
            WHERE detected_at >= :cutoff
            ORDER BY detected_at DESC
            LIMIT 10000
        """), {"cutoff": cutoff_param}).mappings().all()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Unable to load outbreak signals: {exc}")

    cells = {}
    for row in rows:
        lat = float(row["latitude"])
        lon = float(row["longitude"])
        detected_at = row["detected_at"]
        if isinstance(detected_at, str):
            try:
                detected_at = datetime.fromisoformat(detected_at.replace("Z", "+00:00"))
            except ValueError:
                detected_at = datetime.now(timezone.utc)
        lat_cell = floor(lat / 0.05)
        lon_width = max(0.02, 0.05 * abs(cos(radians(lat))))
        lon_cell = floor(lon / lon_width)
        key = (row["disease"], lat_cell, lon_cell)
        cell = cells.setdefault(key, {
            "disease": row["disease"],
            "crop": row["crop"],
            "lat_sum": 0.0,
            "lon_sum": 0.0,
            "count": 0,
            "farmers": set(),
            "confidence_sum": 0.0,
            "severities": [],
            "latest": detected_at,
        })
        cell["lat_sum"] += lat
        cell["lon_sum"] += lon
        cell["count"] += 1
        cell["farmers"].add(row["farmer_id"])
        cell["confidence_sum"] += float(row["confidence"])
        cell["severities"].append(row["severity"])
        if detected_at > cell["latest"]:
            cell["latest"] = detected_at

    signals = []
    for (disease, lat_cell, lon_cell), cell in cells.items():
        unique_farmers = len(cell["farmers"])
        if unique_farmers < 3:
            continue
        severe_count = sum(1 for severity in cell["severities"] if (severity or "").lower() == "severe")
        if unique_farmers >= 10 or (unique_farmers >= 5 and severe_count >= 2):
            level = "high"
        elif unique_farmers >= 5:
            level = "moderate"
        else:
            level = "watch"
        signals.append({
            "id": f"{disease}:{lat_cell}:{lon_cell}",
            "disease": disease,
            "crop": cell["crop"],
            "latitude": round(cell["lat_sum"] / cell["count"], 2),
            "longitude": round(cell["lon_sum"] / cell["count"], 2),
            "observations": cell["count"],
            "unique_farmers": unique_farmers,
            "average_confidence": round(cell["confidence_sum"] / cell["count"], 3),
            "severe_observations": severe_count,
            "level": level,
            "latest_detection": cell["latest"].isoformat(),
            "window_days": days,
        })

    level_rank = {"high": 3, "moderate": 2, "watch": 1}
    signals.sort(
        key=lambda signal: (
            level_rank[signal["level"]],
            signal["unique_farmers"],
            signal["observations"],
        ),
        reverse=True,
    )
    return {
        "status": "success",
        "window_days": days,
        "signals": signals,
        "total_signals": len(signals),
        "message": "Signals represent clusters of model detections and require verification; they do not confirm disease spread.",
    }