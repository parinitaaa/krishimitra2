"""
Regression tests for crop_rec_flow wiring in whatsapp_service.py and agent.py.
Mocks Twilio, Groq, Open-Meteo, and the database.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.setdefault("TWILIO_ACCOUNT_SID", "ACtest")
os.environ.setdefault("TWILIO_AUTH_TOKEN", "test-token")
os.environ.setdefault("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886")

import dotenv  # noqa: E402
dotenv.load_dotenv = lambda *args, **kwargs: False

from agent import agent  # noqa: E402
from services import crop_rec_flow, whatsapp_service  # noqa: E402


class TestCropRecWiring(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        crop_rec_flow._sessions.clear()
        crop_rec_flow._pending_location.clear()
        agent.memory_store.clear()

    # 1. Location with _pending_location[phone] = {"waiting": "mandi"} goes to handle_location_for_mandi
    async def test_location_mandi_still_routes_to_handle_location_for_mandi(self):
        phone = "+919999999999"
        crop_rec_flow._pending_location[phone] = {"waiting": "mandi", "commodity": "tomato"}

        with (
            patch("services.whatsapp_service.save_farmer_location") as mock_save_loc,
            patch(
                "services.whatsapp_service.handle_location_for_mandi",
                new=AsyncMock(return_value="Mandi reply"),
            ) as mock_mandi,
            patch(
                "services.crop_rec_flow.after_location",
                new=AsyncMock(return_value="Crop rec reply"),
            ) as mock_crop_after,
        ):
            twiml = await whatsapp_service.handle_incoming_message(
                {
                    "From": f"whatsapp:{phone}",
                    "Latitude": "18.52",
                    "Longitude": "73.85",
                }
            )

        mock_save_loc.assert_called_once_with(phone, 18.52, 73.85)
        mock_mandi.assert_awaited_once()
        mock_crop_after.assert_not_awaited()
        self.assertIn("Mandi reply", twiml)

    # 2. Location with {"waiting": "crop_rec"} goes to crop_rec_flow.after_location
    async def test_location_crop_rec_routes_to_after_location(self):
        phone = "+919999999999"
        crop_rec_flow._pending_location[phone] = {"waiting": "crop_rec"}

        with (
            patch("services.whatsapp_service.save_farmer_location") as mock_save_loc,
            patch(
                "services.whatsapp_service.handle_location_for_mandi",
                new=AsyncMock(return_value="Mandi reply"),
            ) as mock_mandi,
            patch(
                "services.crop_rec_flow.after_location",
                new=AsyncMock(return_value="Share soil type or card"),
            ) as mock_crop_after,
        ):
            twiml = await whatsapp_service.handle_incoming_message(
                {
                    "From": f"whatsapp:{phone}",
                    "Latitude": "18.52",
                    "Longitude": "73.85",
                }
            )

        mock_save_loc.assert_called_once_with(phone, 18.52, 73.85)
        mock_crop_after.assert_awaited_once_with(phone, 18.52, 73.85)
        mock_mandi.assert_not_awaited()
        self.assertIn("Share soil type or card", twiml)

    # 3. With no active flow, an image takes the normal path and never touches crop_rec_flow
    async def test_inactive_flow_image_takes_normal_path(self):
        phone = "+918888888888"
        tmp_img = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
        tmp_img.close()

        with (
            patch(
                "services.whatsapp_service._download_image",
                new=AsyncMock(return_value=tmp_img.name),
            ),
            patch("services.crop_rec_flow.handle", new=AsyncMock()) as mock_flow_handle,
            patch("services.crop_rec_flow.start", new=AsyncMock()) as mock_flow_start,
            patch(
                "services.whatsapp_service.extract_farmer_data",
                new=AsyncMock(return_value={}),
            ),
            patch(
                "services.whatsapp_service.process_message",
                new=AsyncMock(return_value="Normal image reply"),
            ) as mock_process,
        ):
            twiml = await whatsapp_service.handle_incoming_message(
                {
                    "From": f"whatsapp:{phone}",
                    "Body": "check my leaf",
                    "NumMedia": "1",
                    "MediaUrl0": "https://example.com/leaf.jpg",
                    "MediaContentType0": "image/jpeg",
                }
            )

        mock_flow_handle.assert_not_awaited()
        mock_flow_start.assert_not_awaited()
        mock_process.assert_awaited_once()
        self.assertIn("Normal image reply", twiml)

    # 4. With active flow, text containing "rain" and "price" goes to flow, not weather/mandi tools
    async def test_active_flow_captures_rain_and_price_text(self):
        phone = "+917777777777"
        with (
            patch("services.crop_rec_flow.get_farmer_location", return_value={"lat": 18.5, "lng": 73.8}),
            patch("services.crop_rec_flow.get_farmer_language", return_value="english"),
        ):
            await crop_rec_flow.start(phone, "which crop should I grow")

        with (
            patch("agent.agent.get_weather") as mock_weather,
            patch("agent.agent.get_mandi_price") as mock_mandi_price,
            patch(
                "services.whatsapp_service.process_message",
                new=AsyncMock(return_value="Should not run"),
            ) as mock_process,
            patch(
                "services.crop_rec_flow.get_farmer_language",
                return_value="english",
            ),
        ):
            twiml = await whatsapp_service.handle_incoming_message(
                {
                    "From": f"whatsapp:{phone}",
                    "Body": "my soil gets rain, price is fine",
                    "NumMedia": "0",
                }
            )

        mock_weather.run.assert_not_called()
        mock_mandi_price.run.assert_not_called()
        mock_process.assert_not_awaited()
        self.assertIn("Soil Health Card photo", twiml)
        self.assertTrue(crop_rec_flow.active(phone))

    # 5. "cancel" ends the flow and the next message goes through the normal agent
    async def test_cancel_ends_flow_and_next_message_uses_normal_agent(self):
        phone = "+916666666666"
        with (
            patch("services.crop_rec_flow.get_farmer_location", return_value={"lat": 18.5, "lng": 73.8}),
            patch("services.crop_rec_flow.get_farmer_language", return_value="english"),
        ):
            await crop_rec_flow.start(phone, "what to grow")
            self.assertTrue(crop_rec_flow.active(phone))

            cancel_twiml = await whatsapp_service.handle_incoming_message(
                {
                    "From": f"whatsapp:{phone}",
                    "Body": "cancel",
                    "NumMedia": "0",
                }
            )

        self.assertIn("cancel", cancel_twiml.lower())
        self.assertFalse(crop_rec_flow.active(phone))

        with (
            patch("services.whatsapp_service.maybe_handle_language_onboarding", return_value=None),
            patch("services.whatsapp_service.maybe_handle_name_onboarding", return_value=None),
            patch("services.whatsapp_service.extract_farmer_data", new=AsyncMock(return_value={})),
            patch("agent.agent.get_farmer_language", return_value="english"),
            patch("agent.agent.get_mandi_price.run", return_value="Tomato Rs.2000/q") as mock_price,
            patch.object(
                agent.client.chat.completions,
                "create",
                new=AsyncMock(
                    return_value=SimpleNamespace(
                        choices=[SimpleNamespace(message=SimpleNamespace(content="Normal agent price reply"))]
                    )
                ),
            ),
        ):
            next_twiml = await whatsapp_service.handle_incoming_message(
                {
                    "From": f"whatsapp:{phone}",
                    "Body": "tomato price",
                    "NumMedia": "0",
                }
            )

        mock_price.assert_called_once()
        self.assertIn("Normal agent price reply", next_twiml)


if __name__ == "__main__":
    unittest.main()
