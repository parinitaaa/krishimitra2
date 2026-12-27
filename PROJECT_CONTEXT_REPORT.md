# KrishiMitra Project Context Report

Generated for adding the **Crop Recommendation** feature to KrishiMitra.

---

## 1. PROJECT STRUCTURE

### Folder Tree (3–4 levels deep, ignoring `venv`, `node_modules`, `__pycache__`, `.git`, `*.pyc`)

```text
.gitignore
README.md
bugs.md
diff.txt
documentation.txt
backend/
  config.py
  create_tables.py
  farmer_store.py
  main.py
  requirements copy.txt
  requirements.txt
  scheduler.py
  test_whatsapp_chat.py
  agent/
    __init__.py
    agent.py
    diagnose.py
    guardrails.py
    main.py
    scheduler.py
    tools.py
    voice.py
  crop_recommendation/
    Crop_recommendation.csv
    __init__.py
    crop_api.py
    train_model.py
    artifacts/
      crop_model.joblib
      metrics.json
  data/
    disease_db.json
    mandi_coordinates.json
    progression_db.json
  db/
    connection.py
    crud.py
    database.py
    deps.py
    init_db.py
    models.py
  models/
    __init__.py
    diagnosis_model.py
    price.py
  outbreak/
    __init__.py
    db_queries.py
    routes.py
    scheduler.py
    service.py
  routes/
    __init__.py
    detect.py
    diagnose.py
    market.py
    progression.py
    severity.py
    soil.py
    treatment.py
    whatsapp.py
  scripts/
    build_mandi_coordinates.py
    scrape_karnataka_napanta.py
    test_insert_karnataka.py
  services/
    __init__.py
    db.py
    disease_service.py
    file_service.py
    geocode_service.py
    language_onboarding.py
    location_state.py
    market_service.py
    name_onboarding.py
    prediction_service.py
    price_fetcher.py
    profile_state.py
    progression_service.py
    severity_service.py
    twilio_media_download.py
    whatsapp_service.py
    yolo_service.py
cropdoc-diagrams/
  eslint.config.js
  index.html
  package-lock.json
  package.json
  vite.config.js
  public/
    vite.svg
  src/
    App.css
    App.jsx
    index.css
    main.jsx
    assets/
      react.svg
frontend/
  app.js
  index.html
  style.css
krishimitra_crop_recommendation_starter/
  krishimitra_crop_recommendation_starter/
    README.md
    backend/
      requirements.txt
      crop_recommendation/
        __init__.py
        crop_api.py
        train_model.py
    frontend/
      src/
        components/
krishimitra_outbreak_radar/
  README.md
  backend/
    outbreak_api.py
    outbreak_schema.sql
  frontend/
    OutbreakRadar.jsx
```

### Server Start Command & Main Entry File
- **Main entry file:** `backend/main.py`
- **Start command (from `README.md`):**
  ```powershell
  cd backend
  uvicorn main:app --reload --port 8000
  ```
- *(Note: `backend/agent/main.py` is an older/legacy entry point that imports `agent.whatsapp`, which does not exist.)*

### Python Version & `.env` Status
- **Python version in use:** `Python 3.10.0` (system Python). A `venv/` directory exists in the repo root, but its `pyvenv.cfg` / launcher points to a missing `C:\Python312\python.exe`.
- **`.env` files in repo:** **NOT FOUND** in the repository root or `backend/`.

### Full Contents of `backend/requirements.txt`
```text
fastapi
uvicorn[standard]
python-multipart
pillow
sqlalchemy
psycopg2-binary
python-dotenv
numpy
opencv-python
apscheduler
requests
twilio
asyncpg
beautifulsoup4
groq
onnxruntime
ultralytics
python-dotenv
psycopg
pandas
scikit-learn
joblib
```

### ML / Data Packages Status (Listed in `requirements.txt` & Installed in `Python 3.10.0`)
| Package | Listed in `backend/requirements.txt` | Installed Version |
| :--- | :--- | :--- |
| `scikit-learn` | Yes | `1.7.2` |
| `joblib` | Yes | `1.5.3` |
| `pandas` | Yes | `2.3.3` |
| `numpy` | Yes | `1.26.4` |
| `onnxruntime` | Yes | `1.23.2` |
| `Pillow` | Yes (`pillow`) | `12.1.1` (`PIL`) |

---

## 2. DATABASE

### SQLAlchemy Model Files

#### `backend/db/models.py`
```python
from sqlalchemy import Column, String, Integer, ForeignKey, DateTime
from sqlalchemy.sql import func
from db.database import Base


class Farmer(Base):
    __tablename__ = "farmers"

    phone_number = Column(String, primary_key=True, index=True)
    name = Column(String)
    location = Column(String)
    language = Column(String, default="Hindi")
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class FarmerCrop(Base):
    __tablename__ = "farmer_crops"

    id = Column(Integer, primary_key=True, index=True)
    farmer_id = Column(String, ForeignKey("farmers.phone_number"))
    crop_name = Column(String)


class FarmerDisease(Base):
    __tablename__ = "farmer_diseases"

    id = Column(Integer, primary_key=True, index=True)
    farmer_id = Column(String, ForeignKey("farmers.phone_number"))
    disease_name = Column(String)
    detected_at = Column(DateTime(timezone=True), server_default=func.now())
```

#### `backend/models/price.py`
```python
from sqlalchemy import Column, Integer, String, Float, Date, DateTime, UniqueConstraint
from datetime import datetime
from services.db import Base

class MandiPrice(Base):
    __tablename__ = "mandi_prices"

    id           = Column(Integer, primary_key=True, index=True)
    state        = Column(String, nullable=False, index=True)
    district     = Column(String, nullable=False)
    market       = Column(String, nullable=False, index=True)
    commodity    = Column(String, nullable=False, index=True)
    variety      = Column(String)
    min_price    = Column(Float)
    max_price    = Column(Float)
    modal_price  = Column(Float)
    arrival_date = Column(Date, nullable=False)
    fetched_at   = Column(DateTime, default=datetime.utcnow)

    # Prevent duplicate records for same market+commodity+date
    __table_args__ = (
        UniqueConstraint("market", "commodity", "variety", "arrival_date",
                         name="uq_market_commodity_date"),
    )
```

*(Note: `backend/models/diagnosis_model.py` contains only Pydantic schemas `BBox`, `Detection`, `DiagnosisResponse`, not SQLAlchemy models.)*

### Table Breakdown (Models vs. Raw SQL in Production Code)

1. **`farmers`**
   - **In `backend/db/models.py` (async/legacy):** `phone_number` (String, PK, indexed), `name` (String), `location` (String), `language` (String, default `"Hindi"`), `created_at` (DateTime with tz, server_default `now()`).
   - **In `backend/farmer_store.py` (production raw SQL):** Queries and updates columns `phone` (used in `ON CONFLICT (phone)`), `name`, `crops` (JSONB/array), `location`, `soil_type`, `history` (JSONB), `messages` (JSONB), `language`, `last_detection` (JSONB), `lat` (float), `lng` (float), `last_seen` (timestamp).
2. **`farmer_crops`** (`backend/db/models.py`): `id` (Integer, PK, indexed), `farmer_id` (String, FK -> `farmers.phone_number`), `crop_name` (String).
3. **`farmer_diseases`** (`backend/db/models.py`): `id` (Integer, PK, indexed), `farmer_id` (String, FK -> `farmers.phone_number`), `disease_name` (String), `detected_at` (DateTime with tz, server_default `now()`).
4. **`mandi_prices`** (`backend/models/price.py`): `id` (Integer, PK, indexed), `state` (String, NOT NULL, indexed), `district` (String, NOT NULL), `market` (String, NOT NULL, indexed), `commodity` (String, NOT NULL, indexed), `variety` (String), `min_price` (Float), `max_price` (Float), `modal_price` (Float), `arrival_date` (Date, NOT NULL), `fetched_at` (DateTime, default `datetime.utcnow`), UniqueConstraint `uq_market_commodity_date` on `("market", "commodity", "variety", "arrival_date")`.
5. **`price_alerts`** (raw SQL only in `backend/farmer_store.py`; no SQLAlchemy model): columns used are `id`, `phone`, `commodity`, `target_price`, `direction`, `active`.
6. **`detections`** (raw SQL only in `backend/farmer_store.py`, `backend/outbreak/routes.py`, `backend/outbreak/scheduler.py`; no SQLAlchemy model): columns used are `id`, `phone`, `disease_name`, `crop_type`, `severity`, `lat`, `lng`, `spread`, `processed`.

### Farmer Profile Data & Source of Truth
- **Places where farmer data is stored:**
  1. **Supabase / PostgreSQL `farmers` table** via `backend/farmer_store.py` (raw SQL on `SessionLocal`).
  2. **In-memory Python dicts** (`agent.py`'s `memory_store` for chat history, `services/location_state.py`'s `_pending_location`, `services/profile_state.py`'s `_pending_name`).
  3. **`backend/db/models.py` + `backend/db/crud.py`** (only referenced by the legacy `backend/agent/scheduler.py`, not by `backend/main.py` or `whatsapp_service.py`).
- **Source of truth:** **Supabase/PostgreSQL via `backend/farmer_store.py`** is the production source of truth.

### Database Sessions (Sync vs. Async)
- **Production (`backend/services/db.py`):** **Synchronous** SQLAlchemy (`create_engine`, `sessionmaker`, `SessionLocal`, `get_db()`). Reads `SUPABASE_DB_URL` or `SUPABASE_DATABASE_URL` or `DATABASE_URL` from `.env`, adding `sslmode=require` for `supabase.co` hosts.
- **Legacy/Unused (`backend/db/database.py`, `backend/db/deps.py`):** **Asynchronous** SQLAlchemy (`create_async_engine`, `AsyncSessionLocal`, `async def get_db()`) with a hardcoded local URL `<REDACTED>`.
- **Raw psycopg2 (`backend/db/connection.py`):** `get_connection()` using `DATABASE_URL` and `RealDictCursor`.

### Live `information_schema` Query Result
- **Could not complete:** No `.env` file exists inside the workspace (`backend/` or repo root). Running `services/db.py` triggered `load_dotenv()` to walk up to `C:\Users\Dell\.env`, which failed with `PermissionError: [Errno 13] Permission denied` in the sandbox. Therefore, live database columns could not be compared against the models.

---

## 3. AGENT AND TOOLS

### `backend/agent/agent.py` (with secrets redacted)
```python
# backend/agent/agent.py
import os
from groq import AsyncGroq
from dotenv import load_dotenv
from agent.tools import (
    get_weather,
    get_mandi_price,
    get_treatment,
    get_govt_schemes,
    get_disease_progression,
    get_nearby_mandis,
)
from services.location_state import _pending_location
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
# Fallback to backend/.env when running from project root.
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
from farmer_store import get_farmer_location, get_farmer_language, normalize_phone
from services.market_service import extract_state_filter
client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))

memory_store = {}


def get_history(farmer_id: str) -> list:
    if farmer_id not in memory_store:
        memory_store[farmer_id] = []
    return memory_store[farmer_id]


def save_message(farmer_id: str, role: str, content: str):
    history = get_history(farmer_id)
    history.append({"role": role, "content": content})
    if len(history) > 10:
        memory_store[farmer_id] = history[-10:]


SYSTEM_PROMPT = """
You are KrishiMitra, a friendly AI farming assistant for Indian farmers.

IMPORTANT: Never mention tool names like get_treatment or get_nearby_mandis
in your reply. Just use the data they return naturally in your response.

When farmer sends crop photo with diagnosis:
1. Tell disease name and severity clearly
2. Give specific treatment with medicine names and dosage
3. Warn how fast it spreads if untreated
4. Give urgency level
5. For chemical names, add a short line with example online search (Amazon.in / Ugaoo / local agri store) using the product name — do not invent fake URLs

When farmer asks about prices:
1. Give current rates
2. Suggest nearest mandi to sell

When farmer asks about schemes:
1. List schemes with how to apply

Rules:
- Always reply in SAME language as farmer
- Hindi → Hindi reply
- English → English reply  
- Keep replies SHORT and PRACTICAL
- Never mention tool names in reply
-format the replays in clean way
- Always end with: 'Koi aur madad chahiye? 🌾'
"""


async def process_message(
    farmer_id: str, message: str, disease_result: dict = None
) -> str:
    try:
        if disease_result and not disease_result.get("error"):
            disease = disease_result.get("disease", "")
            conf = disease_result.get("confidence", "")
            severity = disease_result.get("severity", {})
            urgency = disease_result.get("urgency", "")
            prog = disease_result.get("progression", {})

            context = (
                f"CROP PHOTO ANALYSIS RESULT:\n"
                f"Disease   : {disease}\n"
                f"Confidence: {conf}\n"
                f"Severity  : {severity.get('level', 'Unknown')} — {severity.get('description', '')}\n"
                f"Urgency   : {urgency}\n"
            )
            if prog:
                context += (
                    f"If untreated: {prog.get('day_7_spread', '?')} crop affected in 7 days\n"
                    f"Warning: {prog.get('warning', '')}\n"
                )
            message = f"{context}\nFarmer message: {message or 'Please help me'}"

        history = get_history(farmer_id)
        system_prompt = SYSTEM_PROMPT
        pref = get_farmer_language(normalize_phone(farmer_id))
        if pref:
            lang_names = {"hindi": "Hindi", "kannada": "Kannada", "english": "English"}
            system_prompt += (
                f"\n\nFarmer registered language preference: {lang_names.get(pref, pref)}. "
                "Reply in this language."
            )
        messages = (
            [{"role": "system", "content": system_prompt}]
            + history
            + [{"role": "user", "content": message}]
        )

        tool_result = await use_tools(message, disease_result, farmer_id)

        # Sentinel: location needed
        if tool_result == "__LOCATION_REQUESTED__":
            msg_lower = message.lower()
            explicit_crop = None
            for c in ["tomato","potato","onion","wheat","rice","cotton","corn","grape","pepper","mango","banana"]:
                if c in msg_lower:
                    explicit_crop = c
                    break
            crop_str = f"*{explicit_crop}*" if explicit_crop else "mandis"
            return (
                f"Aapki location save karni hai taaki agle baar seedha jawab de sakoon!\n"
                f"Please apni *WhatsApp location share karein* 📍\n\n"
                f"(Attachment > Location > Send Current Location)\n\n"
                f"Koi aur madad chahiye? 🌾"
            )

        # Sentinel: mandi result already computed
        if tool_result and tool_result.startswith("__DIRECT_REPLY__"):
            return tool_result.replace("__DIRECT_REPLY__", "", 1)

        # Normal LLM flow
        if tool_result:
            messages.append({"role": "user", "content": f"Additional data:\n{tool_result}"})

        response = await client.chat.completions.create(
            model=GROQ_MODEL,
            messages=messages,
            temperature=0.3,
            max_tokens=600,
        )

        reply = response.choices[0].message.content
        save_message(farmer_id, "user", message)
        save_message(farmer_id, "assistant", reply)
        return reply

    except Exception as e:
        return f"Sorry, please try again. Error: {str(e)}"


# Pass farmer_id into use_tools
async def use_tools(message: str, disease_result: dict = None, farmer_id: str = None) -> str:
    msg_lower = message.lower()
    results = []

    # Auto-use treatment tool if disease detected
    if disease_result and not disease_result.get("error"):
        disease = disease_result.get("disease", "")
        if disease and disease != "Could not analyze":
            results.append(get_treatment.run(disease))
            results.append(get_disease_progression.run(disease))

    # Weather tool
    if any(w in msg_lower for w in ["weather", "rain", "spray", "mausam", "barish", "humid"]):
        location = extract_location(message)
        results.append(get_weather.run(location))

    # ── NEW: Price alert subscription ─────────────────────────────────────────
    alert_match = _parse_price_alert(msg_lower)
    if alert_match:
        from farmer_store import save_price_alert
        save_price_alert(
            phone=farmer_id,
            commodity=alert_match["commodity"],
            target_price=alert_match["price"],
            direction=alert_match["direction"],
        )
        return (
            f"__DIRECT_REPLY__✅ Alert set!\n\n"
            f"Jab *{alert_match['commodity'].title()}* ka bhav "
            f"Rs.*{alert_match['price']}*/quintal se "
            f"{'upar' if alert_match['direction'] == 'above' else 'neeche'} "
            f"jayega, main aapko turant bata dunga! 🔔\n\n"
            f"Koi aur madad chahiye? 🌾"
        )

    # ── NEW: Price prediction ─────────────────────────────────────────────────
    if any(w in msg_lower for w in ["predict", "forecast", "rise", "fall",
                                     "badhega", "ghategaa", "trend", "future"]):
        crop = _extract_crop_explicit(msg_lower)
        if crop:
            return await _get_price_prediction(crop, farmer_id)

    # Price tool — keep this separate from nearby
    if any(w in msg_lower for w in ["price", "rate", "bhav"]):
        crop = extract_crop(message)
        state_f = extract_state_filter(message)
        if state_f:
            from services.db import SessionLocal
            from services.market_service import get_latest_prices

            db = SessionLocal()
            try:
                rows = get_latest_prices(crop, state_f, db)
            finally:
                db.close()
            if rows:
                lines = f"*{state_f}* — *{crop.title()}* bhav:\n\n"
                for r in rows[:5]:
                    lines += f"• {r['market']}: Rs.{r['modal_price']}/q\n"
                return (
                    f"__DIRECT_REPLY__{lines}\n"
                    f"Koi aur madad chahiye? 🌾"
                )
        results.append(get_mandi_price.run(crop))

    # Nearby mandi block — replace entirely
    if any(w in msg_lower for w in ["nearby", "nearest", "closest", "paas", "kahan", "mandi", "sell", "market"]):
        explicit_crop = None
        for c in ["tomato","potato","onion","wheat","rice","cotton","corn","grape","pepper","mango","banana"]:
            if c in msg_lower:
                explicit_crop = c
                break

        state_f = extract_state_filter(message)
        saved = get_farmer_location(farmer_id)
        if saved:
            from services.whatsapp_service import handle_location_for_mandi
            mandi_reply = await handle_location_for_mandi(
                phone=farmer_id,
                lat=saved["lat"],
                lng=saved["lng"],
                commodity=explicit_crop,
                state_filter=state_f,
            )
            return f"__DIRECT_REPLY__{mandi_reply}"

        # No saved location — ask for it
        _pending_location[farmer_id] = {
            "waiting": "mandi",
            "commodity": explicit_crop,
            "state_filter": state_f,
        }
        return "__LOCATION_REQUESTED__"

    # Schemes
    if any(w in msg_lower for w in ["scheme", "subsidy", "insurance", "yojana", "sarkar"]):
        results.append(get_govt_schemes.run("India"))

    return "\n\n".join(results) if results else ""
```
*(Helper functions `extract_location`, `extract_crop`, `_extract_crop_explicit`, `_parse_price_alert`, `_get_price_prediction` are also in `backend/agent/agent.py`.)*

### `backend/agent/tools.py`
```python
# backend/agent/tools.py
import os
import json
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

ROOT = Path(__file__).parent.parent.parent
DISEASE_DB = (
    json.loads((ROOT / "backend" / "data" / "disease_db.json").read_text())
    if (ROOT / "backend" / "data" / "disease_db.json").exists()
    else {}
)
PROGRESSION_DB = (
    json.loads((ROOT / "backend" / "data" / "progression_db.json").read_text())
    if (ROOT / "backend" / "data" / "progression_db.json").exists()
    else {}
)
MANDI_COORDS = (
    json.loads((ROOT / "backend" / "data" / "mandi_coordinates.json").read_text())
    if (ROOT / "backend" / "data" / "mandi_coordinates.json").exists()
    else {}
)

print(f"✅ Tools loaded: {len(DISEASE_DB)} diseases, {len(MANDI_COORDS)} mandis")


class tool:
    def __init__(self, func):
        self.func = func
        self.name = func.__name__
        self.__doc__ = func.__doc__

    def run(self, arg: str) -> str:
        return self.func(arg)

    def __call__(self, *args, **kwargs):
        return self.func(*args, **kwargs)
```
*(Contains `@tool` definitions `get_weather`, `get_mandi_price`, `get_treatment`, `get_disease_progression`, `get_nearby_mandis`, `get_govt_schemes`.)*

### Tools & Functions the Agent Can Call
1. `get_weather(location: str) -> str`: Calls OpenWeatherMap API; returns temperature, humidity, condition, and fungal spray risk.
2. `get_mandi_price(crop: str) -> str`: Calls `ensure_commodity_prices_fresh` + `get_all_latest_prices` from DB (with static fallback dict); returns top 4 market rates.
3. `get_treatment(disease: str) -> str`: Looks up `disease_db.json`; returns organic/chemical remedies and urgency.
4. `get_disease_progression(disease: str) -> str`: Looks up `progression_db.json`; returns daily spread rate, 7-day spread %, and warning.
5. `get_nearby_mandis(location: str) -> str`: Imported in `agent.py` (not called in `use_tools`, which uses `handle_location_for_mandi` instead).
6. `get_govt_schemes(state: str) -> str`: Returns 4 hardcoded government schemes (PM Fasal Bima Yojana, PM Kisan, KCC, Soil Health Card).
7. `_parse_price_alert` -> `farmer_store.save_price_alert(...)`: Saves price alert in `price_alerts` table.
8. `_get_price_prediction(crop, farmer_id)`: Calls `services.prediction_service.predict_prices` for a 7-day forecast.

### Intent Detection & Entity Extraction
- **Intent detection:** Hardcoded keyword matching (`any(w in msg_lower for w in [...])`) and regex (`_parse_price_alert`) in `use_tools()` inside `backend/agent/agent.py`. No LLM function-calling/tool-routing is used.
- **Crop extraction:** Substring check against a hardcoded 11-crop list (`tomato, potato, onion, wheat, rice, cotton, corn, grape, pepper, mango, banana`). `extract_crop()` defaults to `"tomato"`, while `_extract_crop_explicit()` returns `None`.
- **Location extraction:** `extract_location()` checks a hardcoded 20-city list and defaults to `"Pune"`. `extract_state_filter()` in `market_service.py` matches Indian state names.

### Language Detection, Storage, and Passing to Replies
- **Onboarding:** `services/language_onboarding.py` prompts new farmers (without a `farmers.language` value) on simple greetings to reply `1` (Hindi), `2` (Kannada), or `3` (English), saving via `set_farmer_language()`.
- **Auto-extraction:** `whatsapp_service.py` calls `extract_farmer_data(body)` (Groq LLM) and saves `language` if `farmers.language` is not yet set.
- **Passing to replies:** `agent.py` fetches `get_farmer_language(...)` and appends `"Farmer registered language preference: <Lang>. Reply in this language."` to `SYSTEM_PROMPT`.

### Conversation History
- **Where stored:** In-memory Python dict `memory_store` in `backend/agent/agent.py`.
- **Turns kept:** `history[-10:]` (10 messages = **5 user/assistant turns**). Lost on server restart.
- *(Note: `farmer_store.save_message()` writes to `farmers.messages` JSONB in Postgres, but it is never called in `agent.py` or `whatsapp_service.py`.)*

### Groq Model Names & Vision Usage
- **Text/Chat LLM:** `os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")` used in `agent/agent.py`, `services/whatsapp_service.py`, `services/disease_service.py`, `outbreak/service.py`, and `agent/scheduler.py`.
- **Vision LLM:** `"meta-llama/llama-4-scout-17b-16e-instruct"` is used in `backend/routes/soil.py` (`POST /soil/`) to analyze uploaded plant images for nutrient deficiencies. Vision is **not** currently used in the WhatsApp pipeline.

---

## 4. WHATSAPP HANDLING

### Webhook Route (`backend/routes/whatsapp.py`)
```python
from fastapi import APIRouter, Form
from fastapi.responses import Response
from services.whatsapp_service import handle_incoming_message

router = APIRouter()


@router.post("/webhook/whatsapp")
@router.post("/whatsapp")
async def whatsapp_webhook(
    From:              str = Form(...),
    Body:              str = Form(""),
    NumMedia:          str = Form("0"),
    MediaUrl0:         str = Form(None),
    MediaContentType0: str = Form(None),
    Latitude:          str = Form(None),   # NEW
    Longitude:         str = Form(None),   # NEW
    Address:           str = Form(None),   # NEW
):
    form_data = {
        "From": From, "Body": Body,
        "NumMedia": NumMedia,
        "MediaUrl0": MediaUrl0, "MediaContentType0": MediaContentType0,
        "Latitude": Latitude, "Longitude": Longitude, "Address": Address,
    }
    twiml_xml = await handle_incoming_message(form_data)
    return Response(content=twiml_xml, media_type="text/xml")


@router.get("/whatsapp/test")
def test_webhook():
    return {"status": "WhatsApp webhook running ✅"}
```

### Incoming Message Branching (`backend/services/whatsapp_service.py`)
1. **Shared Location (`latitude and longitude` present):** Saves lat/lng via `save_farmer_location`, pops `_pending_location[phone]`, calls `handle_location_for_mandi(...)`, returns TwiML immediately.
2. **Photo / Media (`num_media > 0 and media_url`):**
   - Calls `check_image(content_type)` in `agent/guardrails.py`. Only `image/jpeg`, `image/jpg`, `image/png`, `image/webp` are allowed.
   - **Voice / Video / Other Media:** Rejected by `check_image()` with `"Bhai, sirf photo bhejo (JPG/PNG/WEBP).\nVoice note aur video abhi support nahi hai."`
   - Allowed images are downloaded via `_download_image()` to `TEMP_DIR`.
3. **Plain Text (`num_media == 0`):**
   - `check_message(body)` guardrail (self-harm / out-of-scope check).
   - `maybe_handle_language_onboarding(phone, body)`.
   - `maybe_handle_name_onboarding(phone, body)`.
4. **Image Processing & Agent Flow:**
   - Currently, **all** uploaded images are assumed to be crop photos and passed to `from services.detect_service import run_detection` (NOTE: `services/detect_service.py` does not exist — broken import; `diagnose_image` is imported at line 16 but not called).
   - If `disease_result` is truthy, calls `save_farmer_diagnosis()` and `record_detection_if_outbreak()`.
   - Calls `extract_farmer_data(body)` via Groq, then `process_message(farmer_id=phone, message=body or "Hello", disease_result=disease_result)`.

### Adding a Second Image Type (Soil Health Card Photo) Without Breaking Crop-Photo Flow
- **Recommended approach:**
  1. **Explicit caption/keyword routing or pending state:** Before running crop disease detection on `image_path`, check if the farmer has a pending soil-card upload state (e.g. `_pending_soil_card[phone] = True` set when they ask for crop/soil recommendation) OR if `body` contains soil/card keywords (`"soil"`, `"mitti"`, `"card"`, `"shc"`, `"npk"`).
  2. **Vision classification fallback:** If ambiguous, pass the image (or thumbnail) to Groq Vision (`meta-llama/llama-4-scout-17b-16e-instruct`) to classify `"crop_leaf"` vs `"soil_health_card"` (and directly extract N, P, K, pH JSON if it is a Soil Health Card).
  3. **Branch cleanly:** If Soil Health Card -> extract NPK/pH -> call `crop_recommendation` model -> return TwiML directly (skipping `save_farmer_diagnosis` and `record_detection_if_outbreak`). Otherwise -> existing crop disease flow.

### State Across Messages & Persistence
- `_pending_location` (`backend/services/location_state.py`): in-memory `dict`.
- `_pending_name` (`backend/services/profile_state.py`): in-memory `dict[str, bool]`.
- `memory_store` (`backend/agent/agent.py`): in-memory `dict`.
- **Survives server restart?** **No** — all pending states and conversation history are lost on restart. (Only `farmers.language`, `farmers.name`, `farmers.lat`/`lng`, `farmers.crops`, `farmers.last_detection`, `price_alerts`, and `detections` persist in Postgres.)

### Reply Mechanism & Twilio Signature Validation
- **Replies:** Incoming webhook replies return **TwiML XML** (`MessagingResponse()`). Proactive/scheduled messages use the **Twilio REST API** (`twilio_client.messages.create(...)` in `send_proactive_message`).
- **Twilio Request Signature Validation:** **NOT IMPLEMENTED** (`RequestValidator` is not used in `backend/routes/whatsapp.py`).

---

## 5. DISEASE AND ML ASSETS

### Model Files in Repository
- `classifier.onnx`: **NOT FOUND** in the repository (`whatsapp_service.py` looks in `backend/agent/model/classifier.onnx` or `backend/agent/models/classifier.onnx`).
- `detector.onnx`: **NOT FOUND** in the repository.
- `best.pt` (YOLO): **NOT FOUND** in the repository (`yolo_service.py` defaults to `"best.pt"`, `config.py` defaults to `"weights/best.pt"`).
- `crop_model.joblib`: Found at `backend/crop_recommendation/artifacts/crop_model.joblib` (8,555,451 bytes).

### `backend/agent/diagnose.py`
- **Class names:** **Hardcoded** in `CLASS_NAMES` list (38 PlantVillage classes, lines 22–61). `CLASSIFIER_TO_DB` maps 20 of those keys to `disease_db.json` keys.
- **Pipeline:** `diagnose_image(image_path, classifier_path, detector_path=None)` preprocesses to `224x224` for `classifier.onnx` (using `onnxruntime`), computes severity (`get_severity`), optionally runs `detector.onnx` at `640x640`, and fetches progression (`get_progression`).
- **Actual ONNX output shape:** **UNSURE / Cannot determine** because `classifier.onnx` does not exist on disk in the repo.

### JSON Knowledge Bases (`backend/data/`)
- `disease_db.json`: JSON `dict` with **33** entries. Sample top-level keys: `'Tomato leaf'`, `'Tomato Early blight leaf'`, `'Tomato Late blight leaf'`, `'Tomato leaf bacterial spot'`, `'Tomato leaf mosaic virus'`.
- `progression_db.json`: JSON `dict` with **22** entries. Sample top-level keys: `'Tomato Early blight leaf'`, `'Tomato late blight leaf'`, `'Tomato leaf bacterial spot'`, `'Tomato leaf mosaic virus'`, `'Tomato leaf yellow virus'`.
- `mandi_coordinates.json`: JSON `list` with **15** market coordinate objects.

---

## 6. SCHEDULER AND MARKET DATA

### Scheduled Jobs (Registered in `backend/main.py` & `backend/scheduler.py`)
1. `daily_price_fetch` (`main.py`): Cron `00:00` daily — runs `run_daily_fetch()` in a `ThreadPoolExecutor` for 20 `COMMODITIES`.
2. `outbreak_monitor` (`main.py`): Interval every `100` seconds — runs `check_new_detections()` to send nearby farmer outbreak alerts.
3. `morning_briefing_job` (`scheduler.py`): Cron `07:00` IST daily — sends morning briefing with weather/mandi price to all farmers in `farmers` table.
4. `daily_karnataka_scrape` (`scheduler.py`): Cron `10:20` IST daily — runs `scripts/scrape_karnataka_napanta.py` to scrape Karnataka mandi prices.
5. `price_alerts_job` (`scheduler.py`): Cron every hour at `:00` — checks `price_alerts` against nearest mandi modal prices and sends proactive alerts.
6. Dynamic `disease_fu_{phone}_{round_idx}` (`scheduler.py`): One-off `date` trigger (+2 days, up to 3 rounds) scheduled when `record_detection_if_outbreak()` fires.
*(Note: `backend/agent/scheduler.py` defines an unused `morning_briefing` at 08:00 IST using the legacy async DB models.)*

### Mandi Price Ingestion & Freshness
- **Sources:**
  1. Official `data.gov.in` API (`fetch_and_store` using `DATA_GOV_API_KEY`).
  2. Live fallback web scraper for `napanta.com` (`scrape_napanta_karnataka` in `price_fetcher.py` and `scripts/scrape_karnataka_napanta.py`).
- **Freshness:** `get_mandi_price` calls `ensure_commodity_prices_fresh(crop, db)`, which checks `is_commodity_fetched_today()` (`MandiPrice.fetched_at >= today_start` UTC) and triggers `fetch_with_fallback()` if missing.

### Market Ranking
- `find_best_mandi_for_commodity()` and `find_nearby_mandis()` in `backend/services/market_service.py` rank markets in descending order of **`net_price`**:
  - `transport_cost = round(distance_km * 2.5, 2)` (`TRANSPORT_COST_PER_KM = 2.5`)
  - `net_price = round(modal_price - transport_cost, 2)`
- `find_nearest_from_json()` (when no commodity is given) sorts ascending by `distance_km`.

---

## 7. SOIL AND CROP DATA

### Existing Soil & Crop Recommendation Files
- `backend/crop_recommendation/`:
  - `Crop_recommendation.csv`: Dataset present.
  - `train_model.py`: Trains a `RandomForestClassifier` (`n_estimators=250`, `min_samples_leaf=2`, `class_weight="balanced"`) on 7 features: `["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]`.
  - `artifacts/crop_model.joblib`: Trained model artifact already exists.
  - `artifacts/metrics.json`: 2,200 rows after cleaning, 22 crop classes, **99.32% test accuracy** (`macro_f1 = 0.9932`).
  - `crop_api.py`: FastAPI router (`POST /api/crops/recommend`, `GET /api/crops/health`), **already mounted** in `backend/main.py` (`app.include_router(crop_router)`).
- `backend/routes/soil.py`: `POST /soil/` endpoint using Groq Vision (`meta-llama/llama-4-scout-17b-16e-instruct`) to detect nutrient deficiencies (N, P, K, Fe, Mg, Ca, S, Zn, Mn, B) from plant photos.
- `backend/farmer_store.py`: `farmers` table includes a `soil_type` column (currently defaults to `"unknown"` and is not populated by onboarding).
- `backend/agent/tools.py`: `get_govt_schemes` mentions `"Soil Health Card"`.
- `krishimitra_crop_recommendation_starter/`: Duplicate starter template directory outside `backend/`.

---

## 8. GAPS AND RISKS

### Code & Architecture Issues Affecting New Tools
- **Broken image detection import in WhatsApp (`backend/services/whatsapp_service.py:162`):** Calls `from services.detect_service import run_detection`, which does not exist in `backend/services/`. Meanwhile `diagnose_image` is imported at line 16 but never called.
- **Missing vision/disease model files:** `classifier.onnx`, `detector.onnx`, and `best.pt` are missing from the repo.
- **Dual conflicting `farmers` schemas:** `backend/db/models.py` (`phone_number` PK) conflicts with `backend/farmer_store.py` (`phone` PK + `lat`, `lng`, `crops`, `last_detection`, `messages`, `history`, `soil_type`).
- **Missing SQLAlchemy models for `detections` and `price_alerts`:** `Base.metadata.create_all(bind=engine)` in `backend/main.py` does not create `detections` or `price_alerts`.
- **Hardcoded local DB credentials:** `backend/db/database.py` contains a hardcoded localhost Postgres URL (`<REDACTED>`).
- **Conversation history mismatch:** `agent/agent.py` stores chat history in in-memory `memory_store` (lost on restart), while `farmer_store.save_message()` (which persists to DB) is never called.
- **In-memory pending states:** `_pending_location` and `_pending_name` are lost on server restart.
- **Keyword-only intent routing:** `agent/agent.py` `use_tools()` uses substring checks (`any(w in msg_lower ...)`), which can collide as more tools (like crop recommendation) are added, and `extract_crop()` / `extract_location()` silently fall back to `"tomato"` and `"Pune"`.
- **Legacy/dead files:** `backend/agent/main.py` (imports non-existent `agent.whatsapp`), `backend/agent/scheduler.py` (uses legacy `db/models.py`), and `backend/agent/voice.py` (unused, imports `whisper` which is not in `requirements.txt`).
- **No `.env` in repo:** Running from `backend/` without a `.env` file causes `python-dotenv` to search parent directories.

### Resume Claims vs. Codebase Reality
- **Blockchain:** **NOT FOUND** anywhere in the codebase.
- **Redis:** **NOT FOUND** in active code (`REDIS_URL` is only read in unused `backend/config.py`; `redis` is not in `requirements.txt`; state is in-memory dicts).
- **Voice messages:** **Not supported in WhatsApp** (`guardrails.check_image` explicitly rejects voice notes; `agent/voice.py` using `whisper` is dead code).
- **Insurance PDF:** **NOT FOUND** (only mentioned as a text bullet for PM Fasal Bima Yojana in `get_govt_schemes`).
- **Outbreak detection:** **Implemented** in `backend/outbreak/` (`scheduler.py`, `service.py`, `db_queries.py`, `routes.py`) and wired into `backend/main.py`.
