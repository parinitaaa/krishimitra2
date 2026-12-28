"""
Unit and end-to-end tests for crop_rec_service and crop_rec_flow.
Mocks Groq Vision / translation, Open-Meteo archive, and DB/farmer_store.
"""

import os
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

# Ensure backend/ is on sys.path and a dummy DATABASE_URL is set before importing services.db
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

import dotenv  # noqa: E402
dotenv.load_dotenv = lambda *args, **kwargs: False

from services import crop_rec_flow, crop_rec_service  # noqa: E402


class TestCropRecServiceAndFlow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        crop_rec_flow._sessions.clear()
        crop_rec_flow._pending_location.clear()

    # 1. Soil type parsing (including "don't know", Hindi words, and word boundaries)
    def test_parse_soil_type_standard_and_dont_know(self):
        self.assertEqual(crop_rec_flow._extract_soil_type("black soil"), "black")
        self.assertEqual(crop_rec_flow._extract_soil_type("my soil is Loamy"), "loamy")
        self.assertTrue(crop_rec_flow._is_dont_know("I don't know"))
        self.assertTrue(crop_rec_flow._is_dont_know("pata nahi"))

    def test_parse_soil_type_word_boundary_tired_not_red(self):
        # "red" must not match inside "tired"
        self.assertIsNone(crop_rec_flow._extract_soil_type("I am tired"))

    def test_parse_soil_type_hindi_words(self):
        # Hindi soil terms: kaali (black), laal (red), retili (sandy), domat (loamy)
        self.assertEqual(crop_rec_flow._extract_soil_type("kaali mitti"), "black")
        self.assertEqual(crop_rec_flow._extract_soil_type("laal mitti"), "red")

    def test_parse_soil_type_aliases_boundaries_and_precedence(self):
        self.assertIsNone(crop_rec_service._extract_soil_type("tired"))
        self.assertEqual(crop_rec_service._extract_soil_type("my soil is red"), "red")
        self.assertEqual(crop_rec_service._extract_soil_type("kaali mitti"), "black")
        self.assertIsNone(crop_rec_service._extract_soil_type("mujhe pata nahi"))
        self.assertTrue(crop_rec_service._is_dont_know("mujhe pata nahi"))
        self.assertEqual(crop_rec_service._extract_soil_type("ret"), "sandy")
        self.assertIsNone(crop_rec_service._extract_soil_type("retire"))
        # Unknown checked first even if another soil word is present
        self.assertIsNone(crop_rec_service._extract_soil_type("don't know if black or red"))
        # Two soil types: SOIL_TYPE_ALIASES order (black > red > sandy > loamy > clay > alluvial) wins
        self.assertEqual(crop_rec_service._extract_soil_type("red and black soil"), "black")
        # Devanagari and Kannada aliases
        self.assertEqual(crop_rec_service._extract_soil_type("काली मिट्टी"), "black")
        self.assertEqual(crop_rec_service._extract_soil_type("ಕೆಂಪು ಮಣ್ಣು"), "red")

    # 2. Soil feature building for all three tiers
    def test_build_soil_inputs_all_three_tiers(self):
        pct = crop_rec_service.get_dataset_percentiles()

        card = {
            "N": {"value": 180.0, "unit": "kg/ha", "rating": "low"},
            "P": {"value": 25.0, "unit": "kg/ha", "rating": "medium"},
            "K": {"value": 340.0, "unit": "kg/ha", "rating": "high"},
            "ph": 6.5,
        }
        feats_card, tier_card = crop_rec_service.resolve_soil_features(card_data=card)
        self.assertEqual(tier_card, "card")
        self.assertEqual(feats_card["ph"], 6.5)

        feats_soil, tier_soil = crop_rec_service.resolve_soil_features(soil_type="black")
        self.assertEqual(tier_soil, "soil_type")
        self.assertEqual(feats_soil["ph"], 7.8)

        feats_reg, tier_reg = crop_rec_service.resolve_soil_features()
        self.assertEqual(tier_reg, "region")
        self.assertEqual(feats_reg["N"], pct["N"][0.50])
        self.assertEqual(feats_reg["ph"], pct["ph"][0.50])

    # 3. Rating and kg/ha conversion from card values
    def test_card_rating_and_kg_ha_conversion(self):
        pct = crop_rec_service.get_dataset_percentiles()

        card_ratings = {
            "N": {"value": 150.0, "unit": "kg/ha", "rating": "low"},
            "P": {"value": 22.0, "unit": "kg/ha", "rating": "medium"},
            "K": {"value": 350.0, "unit": "kg/ha", "rating": "high"},
            "ph": 7.0,
        }
        feats, _ = crop_rec_service.resolve_soil_features(card_data=card_ratings)
        self.assertEqual(feats["N"], pct["N"][0.25])
        self.assertEqual(feats["P"], pct["P"][0.50])
        self.assertEqual(feats["K"], pct["K"][0.75])

        # Card with kg/ha values only (rating=None) should not crash and should resolve N/P/K
        card_kgha_only = {
            "N": {"value": 150.0, "unit": "kg/ha", "rating": None},
            "P": {"value": 22.0, "unit": "kg/ha", "rating": None},
            "K": {"value": 350.0, "unit": "kg/ha", "rating": None},
            "ph": 6.8,
        }
        feats2, tier2 = crop_rec_service.resolve_soil_features(card_data=card_kgha_only)
        self.assertEqual(tier2, "card")
        self.assertEqual(feats2["N"], pct["N"][0.50])

    # 4. Rotation note
    def test_rotation_note(self):
        top = [{"crop": "chickpea"}, {"crop": "maize"}, {"crop": "cotton"}]
        note_same = crop_rec_service.get_rotation_note(["mungbean"], top)
        self.assertIsNotNone(note_same)
        self.assertIn("Fabaceae", note_same)

        note_diff = crop_rec_service.get_rotation_note(["tomato"], top)
        self.assertIsNone(note_diff)

        note_empty = crop_rec_service.get_rotation_note([], top)
        self.assertIsNone(note_empty)

    # 5. Flow state machine: start, location, soil type, confirm card, cancel, expiry
    async def test_flow_state_machine_start_location_cancel_expiry(self):
        phone = "whatsapp:+919999999999"
        with (
            patch("services.crop_rec_flow.get_farmer_location", return_value=None),
            patch("services.crop_rec_flow.get_farmer_language", return_value="english"),
        ):
            reply = await crop_rec_flow.start(phone, "which crop should I grow in kharif")
            self.assertIn("location", reply.lower())
            self.assertTrue(crop_rec_flow.active(phone))
            self.assertEqual(
                crop_rec_flow._pending_location["+919999999999"]["waiting"],
                "crop_rec",
            )

            reply_loc = await crop_rec_flow.after_location(phone, 18.52, 73.85)
            self.assertIn("soil", reply_loc.lower())
            self.assertEqual(
                crop_rec_flow._sessions["+919999999999"]["state"],
                "awaiting_soil",
            )

            reply_cancel = await crop_rec_flow.handle(phone, "cancel")
            self.assertIn("cancel", reply_cancel.lower())
            self.assertFalse(crop_rec_flow.active(phone))

            # Expiry test (> 30 minutes)
            await crop_rec_flow.start(phone, "what to grow")
            crop_rec_flow._sessions["+919999999999"]["updated_at"] = (
                time.time() - crop_rec_flow.SESSION_TTL_SECONDS - 10
            )
            self.assertFalse(crop_rec_flow.active(phone))

    async def test_flow_confirm_card(self):
        phone = "+918888888888"
        fake_card = {
            "N": {"value": 180.0, "unit": "kg/ha", "rating": "low"},
            "P": {"value": 30.0, "unit": "kg/ha", "rating": "medium"},
            "K": {"value": 310.0, "unit": "kg/ha", "rating": "high"},
            "ph": 6.6,
        }
        fake_climate = {
            "temperature": 26.0,
            "humidity": 75.0,
            "rainfall": 110.0,
            "climate_fallback": False,
        }
        with (
            patch("services.crop_rec_flow.get_farmer_location", return_value={"lat": 18.5, "lng": 73.8}),
            patch("services.crop_rec_flow.get_farmer_language", return_value="english"),
            patch("services.crop_rec_flow.extract_soil_card", new=AsyncMock(return_value=fake_card)),
            patch("services.crop_rec_flow.fetch_season_climate", new=AsyncMock(return_value=fake_climate)),
            patch("services.crop_rec_flow.get_farmer", return_value={"crops": [], "language": "english"}),
            patch("services.crop_rec_flow._get_median_mandi_price", return_value=2200.0),
        ):
            await crop_rec_flow.start(phone, "which crop should I grow")
            readback = await crop_rec_flow.handle(phone, "", image_path="dummy_card.jpg")
            self.assertIn("YES", readback)
            self.assertEqual(crop_rec_flow._sessions[phone]["state"], "awaiting_card_confirm")

            final_reply = await crop_rec_flow.handle(phone, "YES")
            self.assertIn("Soil Health Card photo", final_reply)
            self.assertFalse(crop_rec_flow.active(phone))

    # 6. End-to-end test with fake soil type, mocking Groq, Open-Meteo, and DB
    async def test_e2e_flow_with_soil_type(self):
        phone = "whatsapp:+917777777777"

        # Mock Open-Meteo HTTP response
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = {
            "daily": {
                "time": [f"2026-06-{d:02d}" for d in range(1, 31)],
                "temperature_2m_mean": [27.5] * 30,
                "relative_humidity_2m_mean": [80.0] * 30,
                "precipitation_sum": [5.0] * 30,
            }
        }

        # Mock Groq client (vision / translation)
        mock_groq = MagicMock()
        mock_groq.chat.completions.create = AsyncMock(
            return_value=SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="translated"))]
            )
        )

        # Mock DB session + mandi prices
        mock_db = MagicMock()
        fake_prices = [{"modal_price": 2400.0}, {"modal_price": 2600.0}]

        with (
            patch("services.crop_rec_flow.get_farmer_location", return_value={"lat": 18.52, "lng": 73.85}),
            patch("services.crop_rec_flow.get_farmer_language", return_value="english"),
            patch("services.crop_rec_service.get_farmer_language", return_value="english"),
            patch("services.crop_rec_service.get_farmer", return_value={"crops": ["wheat"], "soil_type": "unknown", "language": "english"}),
            patch("services.crop_rec_service._get_async_groq", return_value=mock_groq),
            patch("services.crop_rec_service.requests.get", return_value=mock_resp),
            patch("services.crop_rec_service.SessionLocal", return_value=mock_db),
            patch("services.crop_rec_service.get_all_latest_prices", return_value=fake_prices),
        ):
            prompt_reply = await crop_rec_flow.start(phone, "which crop should I grow in kharif")
            self.assertIn("soil", prompt_reply.lower())

            rec_reply = await crop_rec_flow.handle(phone, "black")
            self.assertIn("Based on: Your soil type", rec_reply)
            self.assertIn("1.", rec_reply)
            self.assertIn("2.", rec_reply)
            self.assertIn("3.", rec_reply)
            self.assertIn("not the same as profit", rec_reply)
            self.assertFalse(crop_rec_flow.active(phone))

    def test_detect_season_user_friendly_names(self):
        self.assertEqual(crop_rec_flow._detect_season("monsoon crop"), "kharif")
        self.assertEqual(crop_rec_flow._detect_season("barsaat me kya ugau"), "kharif")
        self.assertEqual(crop_rec_flow._detect_season("winter season"), "rabi")
        self.assertEqual(crop_rec_flow._detect_season("sardi ki fasal"), "rabi")
        self.assertEqual(crop_rec_flow._detect_season("summer"), "zaid")
        self.assertEqual(crop_rec_flow._detect_season("garmi me"), "zaid")


if __name__ == "__main__":
    unittest.main()
