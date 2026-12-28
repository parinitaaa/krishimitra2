from pathlib import Path
from functools import lru_cache
import os
import tempfile
import joblib
import pandas as pd
from sqlalchemy import text
from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field


router = APIRouter(prefix="/api/crops", tags=["Crop Recommendation"])
MODEL_PATH = Path(__file__).resolve().parent / "artifacts" / "crop_model.joblib"

class CropInput(BaseModel):
    N: float = Field(ge=0, le=300)
    P: float = Field(ge=0, le=300)
    K: float = Field(ge=0, le=400)
    temperature: float = Field(ge=-10, le=60)
    humidity: float = Field(ge=0, le=100)
    ph: float = Field(ge=0, le=14)
    rainfall: float = Field(ge=0, le=3000)


class SmartCropInput(BaseModel):
    season: str = Field(default="kharif", pattern="^(kharif|rabi|zaid)$")
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    soil_type: str | None = Field(
        default=None,
        pattern="^(black|red|sandy|loamy|clay|alluvial)$",
    )
    card_data: dict | None = None
    language: str = Field(default="english", pattern="^(english|hindi|kannada)$")

@lru_cache(maxsize=1)
def load_artifact():
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Model not found at {MODEL_PATH}. Run train_model.py first."
        )
    return joblib.load(MODEL_PATH)

@router.get("/health")
def crop_model_health():
    try:
        artifact = load_artifact()
        return {"status": "ready", "crop_classes": len(artifact["classes"])}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

@router.post("/recommend")
def recommend_crop(data: CropInput):
    try:
        artifact = load_artifact()
        model = artifact["model"]
        features = artifact["features"]
        row = pd.DataFrame([[getattr(data, f) for f in features]], columns=features)
        probabilities = model.predict_proba(row)[0]
        indices = probabilities.argsort()[::-1][:3]
        results = [
            {
                "crop": str(model.classes_[i]),
                "model_score": round(float(probabilities[i]) * 100, 2),
            }
            for i in indices
        ]
        return {
            "status": "success",
            "recommendations": results,
            "note": "Model scores are not yield or profit probabilities. Validate local suitability before planting."
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/soil-card")
async def extract_crop_soil_card(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
        raise HTTPException(status_code=400, detail="Upload a JPG, PNG, or WebP soil health card.")

    temp_path = None
    try:
        contents = await file.read()
        if not contents:
            raise HTTPException(status_code=400, detail="The uploaded file is empty.")
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
            temp_file.write(contents)
            temp_path = temp_file.name

        from services.crop_rec_service import extract_soil_card

        card_data = await extract_soil_card(temp_path)
        if card_data is None:
            return {"is_soil_card": False, "card": None}
        return {"is_soil_card": True, "card": card_data}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Soil card extraction failed: {exc}") from exc
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)


@router.post("/smart-recommend")
async def smart_crop_recommend(data: SmartCropInput):
    try:
        from services.db import SessionLocal
        with SessionLocal() as db:
            dialect = db.bind.dialect.name if db.bind else ""
            if dialect == "sqlite":
                db.execute(text("""
                    CREATE TABLE IF NOT EXISTS farmers (
                        phone TEXT PRIMARY KEY,
                        name TEXT,
                        crops TEXT,
                        location TEXT,
                        soil_type TEXT,
                        history TEXT,
                        messages TEXT,
                        language TEXT
                    )
                """))
                db.commit()

        from services.crop_rec_service import recommend_crops_for_farmer

        return await recommend_crops_for_farmer(
            phone="mobile-app-farmer",
            season=data.season,
            lat=data.lat,
            lng=data.lng,
            soil_type=data.soil_type,
            card_data=data.card_data,
            language=data.language,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Smart recommendation failed: {exc}") from exc
