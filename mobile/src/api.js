import { Platform } from "react-native";
import Constants from "expo-constants";
import { File } from "expo-file-system";

const expoHost = Constants.expoConfig?.hostUri?.split(":")[0];
const configuredApi = process.env.EXPO_PUBLIC_API_URL?.trim();
export const DEFAULT_API_BASE = configuredApi ||
  (Platform.OS === "web"
    ? "http://127.0.0.1:8000"
    : expoHost
      ? `http://${expoHost}:8000`
      : "http://127.0.0.1:8000");

let baseUrl = DEFAULT_API_BASE.replace(/\/$/, "");

export function setBaseUrl(url) {
  baseUrl = String(url || "").trim().replace(/\/$/, "");
}

export function getBaseUrl() {
  return baseUrl;
}

function explain(message) {
  const text = String(message || "Request failed");
  if (/OperationalError|ENOTFOUND|could not connect|could not translate host|tenant\/user|connection refused/i.test(text)) {
    return "This endpoint needs a reachable Postgres database configured in backend/.env.";
  }
  if (/Model not found|best\.pt/i.test(text)) {
    return "The YOLO weights file best.pt is missing. Detection and full diagnosis need that file in the backend folder, or YOLO_MODEL_PATH in .env.";
  }
  if (/Invalid API Key|GROQ_API_KEY/i.test(text)) {
    return "Optional Groq translation is unavailable. Set a valid GROQ_API_KEY in backend/.env or choose English.";
  }
  return text.length > 320 ? `${text.slice(0, 320)}…` : text;
}

async function parse(res) {
  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { error: text || `HTTP ${res.status}` };
  }
  if (!res.ok) {
    const detail = data.error || data.detail || `HTTP ${res.status}`;
    throw new Error(explain(typeof detail === "string" ? detail : JSON.stringify(detail)));
  }
  return data;
}

export async function apiGet(path) {
  let res;
  try {
    res = await fetch(`${baseUrl}${path}`);
  } catch {
    throw new Error(
      `Cannot reach ${baseUrl}. Start the backend with uvicorn, and on a phone use this computer's LAN address.`
    );
  }
  return parse(res);
}

export async function apiJson(path, body) {
  let res;
  try {
    res = await fetch(`${baseUrl}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error(`Cannot reach ${baseUrl}.`);
  }
  return parse(res);
}

export async function apiForm(path, fields, file) {
  const form = new FormData();
  Object.entries(fields).forEach(([key, value]) => {
    if (value !== undefined && value !== null) form.append(key, String(value));
  });
  if (file) {
    const name = file.name || "leaf.jpg";
    if (Platform.OS === "web") {
      const response = await fetch(file.uri);
      const blob = await response.blob();
      form.append("file", blob, name);
    } else {
      form.append("file", new File(file.uri));
    }
  }
  let res;
  try {
    res = await fetch(`${baseUrl}${path}`, { method: "POST", body: form });
  } catch (err) {
    console.error(`Photo upload to ${baseUrl}${path} failed:`, err);
    throw new Error(`Cannot reach ${baseUrl}: ${err?.message || String(err)}`);
  }
  return parse(res);
}

export function checkHealth() {
  return apiGet("/health");
}

export function getTreatment(diseaseName, location) {
  return apiForm("/treatment/", { disease_name: diseaseName, location });
}

export function detectLeaf(file) {
  return apiForm("/detect/", {}, file);
}

export function diagnoseFull(file, diseaseName, location) {
  return apiForm("/diagnose/full", { disease_name: diseaseName, location }, file);
}

export function analyseSoil(file, crop, location) {
  return apiForm("/soil/", { crop, location }, file);
}

export function calculateSeverity(payload) {
  return apiJson("/severity/", payload);
}

export function predictProgression(diseaseName, currentBboxPct) {
  return apiJson("/progression/", {
    disease_name: diseaseName,
    current_bbox_pct: currentBboxPct,
  });
}

export function recommendCrops(input) {
  return apiJson("/api/crops/recommend", input);
}

export function extractSoilCard(file) {
  return apiForm("/api/crops/soil-card", {}, file);
}

export function smartRecommendCrops(input) {
  return apiJson("/api/crops/smart-recommend", input);
}

export function getPrices(commodity, state) {
  const query = new URLSearchParams({ commodity });
  if (state) query.set("state", state);
  return apiGet(`/market/prices?${query.toString()}`);
}

export function getNearby(commodity, location) {
  return apiJson("/market/nearby", {
    commodity,
    location,
    radius_km: 300,
    top_n: 3,
  });
}

export function predictPrice(commodity, market) {
  const query = new URLSearchParams({ commodity, market });
  return apiGet(`/market/predict?${query.toString()}`);
}

export function getOutbreakSignals(days = 7) {
  return apiGet(`/api/outbreaks?days=${days}`);
}

export function recordOutbreakObservation(payload) {
  return apiJson("/api/outbreaks/observations", payload);
}
