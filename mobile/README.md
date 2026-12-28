# KrishiMitra mobile app

Expo React Native client for the KrishiMitra FastAPI backend.

## Run it

```bash
npm install
npm run start
```

Open the QR code with Expo Go. A phone and the development computer must be on the same Wi-Fi network. The app uses the Expo development host as its initial backend address; if the backend is on another machine, change the address on the Home tab.

Run the backend from the repository root:

```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000
```

Android emulator users can enter `http://10.0.2.2:8000`. The web preview uses `http://127.0.0.1:8000`. A fixed backend URL can be set with `EXPO_PUBLIC_API_URL` when building the app. This variable is public in the client bundle and must never contain credentials.

## Screens

- **Home** checks `/health` and lets you change the backend address.
- **Scan** selects or captures a leaf photo, then calls `/detect/`, `/diagnose/full`, `/severity/`, `/progression/`, and `/soil/`.
- **Treat** looks up `/treatment/`.
- **Crops** posts soil and weather measurements to `/api/crops/recommend`.
- **Market** calls `/market/prices`, `/market/nearby`, and `/market/predict`.

The backend needs its own private `backend/.env`. Detection and full diagnosis need the configured YOLO weights; soil analysis needs a working Groq key; market features need a reachable Postgres database. Keep all provider credentials on the backend and rotate any credentials that have been shared outside that private environment.
