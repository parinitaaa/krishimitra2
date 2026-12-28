import asyncio
from services.db import SessionLocal
from outbreak.service import handle_new_detection
from sqlalchemy import text
from apscheduler.schedulers.asyncio import AsyncIOScheduler

scheduler = AsyncIOScheduler()

def start_scheduler():
    scheduler.start()

def ensure_outbreak_tables():
    with SessionLocal() as db:
        dialect = db.bind.dialect.name if db.bind else ""
        if dialect == "sqlite":
            db.execute(text("""
                CREATE TABLE IF NOT EXISTS detections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone TEXT,
                    disease_name TEXT,
                    crop_type TEXT,
                    severity INTEGER,
                    lat REAL,
                    lng REAL,
                    spread INTEGER NOT NULL DEFAULT 0,
                    processed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            db.execute(text("""
                CREATE TABLE IF NOT EXISTS farmers (
                    phone TEXT PRIMARY KEY,
                    name TEXT,
                    crops TEXT,
                    location TEXT,
                    soil_type TEXT,
                    history TEXT,
                    messages TEXT,
                    language TEXT,
                    lat REAL,
                    lng REAL,
                    last_seen TEXT
                )
            """))
            db.execute(text("""
                CREATE TABLE IF NOT EXISTS price_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone TEXT NOT NULL,
                    commodity TEXT NOT NULL,
                    target_price REAL NOT NULL,
                    direction TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """))
            db.commit()
        else:
            db.execute(text("""
                CREATE TABLE IF NOT EXISTS detections (
                    id BIGSERIAL PRIMARY KEY,
                    phone TEXT,
                    disease_name TEXT,
                    crop_type TEXT,
                    severity INTEGER,
                    lat DOUBLE PRECISION,
                    lng DOUBLE PRECISION,
                    spread BOOLEAN NOT NULL DEFAULT FALSE,
                    processed BOOLEAN NOT NULL DEFAULT FALSE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            db.commit()

def _fetch_unprocessed_outbreaks():
    with SessionLocal() as db:
        dialect = db.bind.dialect.name if db.bind else ""
        spread_value = "1" if dialect == "sqlite" else "true"
        processed_value = "0" if dialect == "sqlite" else "false"
        return db.execute(text(f"""
            SELECT * FROM detections
            WHERE severity > 5
            AND spread = {spread_value}
            AND processed = {processed_value}
        """)).mappings().all()

def _mark_detection_processed(detection_id: int):
    with SessionLocal() as db:
        dialect = db.bind.dialect.name if db.bind else ""
        processed_value = "1" if dialect == "sqlite" else "true"
        db.execute(text(f"UPDATE detections SET processed = {processed_value} WHERE id = :id"), {"id": detection_id})
        db.commit()

async def check_new_detections():
    result = await asyncio.to_thread(_fetch_unprocessed_outbreaks)
    if not result:
        return

    print(f"🔍 Found {len(result)} unprocessed outbreaks")

    with SessionLocal() as db:
        for row in result:
            print("🔥 Outbreak detected:", row["disease_name"])
            await handle_new_detection(db, dict(row))
            await asyncio.to_thread(_mark_detection_processed, row["id"])