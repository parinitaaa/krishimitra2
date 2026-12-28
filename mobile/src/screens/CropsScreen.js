import { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import * as ImagePicker from "expo-image-picker";
import * as Location from "expo-location";
import {
  extractSoilCard,
  recommendCrops,
  smartRecommendCrops,
} from "../api";
import { Banner, Button, Card, Field, Screen, Title } from "../components";
import { colors } from "../theme";

const SOIL_TYPES = ["black", "red", "sandy", "loamy", "clay", "alluvial"];
const SEASONS = [
  { value: "kharif", label: "Monsoon", months: "Jun–Oct" },
  { value: "rabi", label: "Winter", months: "Nov–Mar" },
  { value: "zaid", label: "Summer", months: "Mar–Jun" },
];

const MANUAL_INITIAL = {
  N: "90",
  P: "42",
  K: "43",
  temperature: "20.8",
  humidity: "82",
  ph: "6.5",
  rainfall: "202",
};

function fileFromAsset(asset) {
  return {
    uri: asset.uri,
    name: asset.fileName || "soil-card.jpg",
    type: asset.mimeType || "image/jpeg",
  };
}

function tierLabel(tier) {
  if (tier === "card") return "Soil Health Card photo";
  if (tier === "soil_type") return "Soil type estimate";
  return "Regional default";
}

export default function CropsScreen() {
  const [season, setSeason] = useState("kharif");
  const [soilChoice, setSoilChoice] = useState("soil_type");
  const [soilType, setSoilType] = useState("loamy");
  const [card, setCard] = useState(null);
  const [cardImage, setCardImage] = useState(null);
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [manualOpen, setManualOpen] = useState(false);
  const [manual, setManual] = useState(MANUAL_INITIAL);

  async function run(label, action) {
    setBusy(label);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err.message);
      setResult(null);
    } finally {
      setBusy("");
    }
  }

  async function pickCard() {
    await run("card", async () => {
      const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!permission.granted) throw new Error("Photo library permission is required.");
      const picked = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ["images"],
        quality: 0.8,
      });
      if (picked.canceled) return;
      const asset = picked.assets?.[0];
      if (!asset) return;
      setCardImage(asset);
      setCard(null);
      const data = await extractSoilCard(fileFromAsset(asset));
      if (!data.is_soil_card) {
        throw new Error("This image was not recognized as a Soil Health Card. Re-upload or choose a soil type.");
      }
      setCard(data.card);
      setSoilChoice("card");
    });
  }

  async function useLocation() {
    await run("location", async () => {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (!permission.granted) throw new Error("Location permission is required.");
      const position = await Location.getCurrentPositionAsync({});
      setLatitude(position.coords.latitude.toFixed(5));
      setLongitude(position.coords.longitude.toFixed(5));
    });
  }

  async function recommend() {
    await run("recommend", async () => {
      const lat = latitude.trim() === "" ? null : Number(latitude);
      const lng = longitude.trim() === "" ? null : Number(longitude);
      if (lat !== null && (!Number.isFinite(lat) || lat < -90 || lat > 90)) {
        throw new Error("Enter a valid latitude.");
      }
      if (lng !== null && (!Number.isFinite(lng) || lng < -180 || lng > 180)) {
        throw new Error("Enter a valid longitude.");
      }
      setResult(await smartRecommendCrops({
        season,
        lat,
        lng,
        soil_type: soilChoice === "soil_type" ? soilType : null,
        card_data: soilChoice === "card" ? card : null,
        language: "english",
      }));
    });
  }

  async function recommendManual() {
    await run("manual", async () => {
      const payload = Object.fromEntries(
        Object.entries(manual).map(([key, value]) => [key, Number(value)])
      );
      if (Object.values(payload).some((value) => Number.isNaN(value))) {
        throw new Error("Every numeric field needs a number.");
      }
      setResult(await recommendCrops(payload));
    });
  }

  return (
    <Screen>
      <Title subtitle="Choose your season and soil basis. KrishiMitra adds weather, mandi prices, and rotation guidance.">
        Smart crop recommendation
      </Title>
      {error ? <Banner kind="error">{error}</Banner> : null}

      <Card title="1 · Season">
        <View style={styles.optionRow}>
          {SEASONS.map((item) => (
            <Pressable
              key={item.value}
              style={[styles.seasonOption, season === item.value && styles.optionActive]}
              onPress={() => setSeason(item.value)}
            >
              <Text style={[styles.optionTitle, season === item.value && styles.optionTitleActive]}>{item.label}</Text>
              <Text style={styles.optionMeta}>{item.months}</Text>
            </Pressable>
          ))}
        </View>
      </Card>

      <Card title="2 · Location">
        <View style={styles.inlineFields}>
          <View style={styles.inlineField}>
            <Field label="Latitude" value={latitude} onChangeText={setLatitude} keyboardType="decimal-pad" placeholder="12.9716" />
          </View>
          <View style={styles.inlineField}>
            <Field label="Longitude" value={longitude} onChangeText={setLongitude} keyboardType="decimal-pad" placeholder="77.5946" />
          </View>
        </View>
        <Button label="Use my location" tone="ghost" busy={busy === "location"} onPress={useLocation} />
      </Card>

      <Card title="3 · Soil basis">
        <View style={styles.choiceRow}>
          <Pressable style={[styles.choice, soilChoice === "card" && styles.choiceActive]} onPress={() => setSoilChoice("card")}>
            <Text style={[styles.choiceText, soilChoice === "card" && styles.choiceTextActive]}>Health card photo</Text>
          </Pressable>
          <Pressable style={[styles.choice, soilChoice === "soil_type" && styles.choiceActive]} onPress={() => setSoilChoice("soil_type")}>
            <Text style={[styles.choiceText, soilChoice === "soil_type" && styles.choiceTextActive]}>Soil type</Text>
          </Pressable>
          <Pressable style={[styles.choice, soilChoice === "region" && styles.choiceActive]} onPress={() => setSoilChoice("region")}>
            <Text style={[styles.choiceText, soilChoice === "region" && styles.choiceTextActive]}>I don&apos;t know</Text>
          </Pressable>
        </View>

        {soilChoice === "card" ? (
          <>
            <Button label={cardImage ? "Replace soil health card" : "Upload soil health card"} tone="amber" busy={busy === "card"} onPress={pickCard} />
            {card ? (
              <View style={styles.cardData}>
                {["N", "P", "K"].map((nutrient) => {
                  const item = card[nutrient];
                  return (
                    <View key={nutrient} style={styles.nutrientRow}>
                      <Text style={styles.nutrientName}>{nutrient}</Text>
                      <Text style={styles.nutrientValue}>
                        {item?.value ?? "Not legible"} {item?.unit || ""}
                      </Text>
                      <Text style={[styles.ratingBadge, item?.rating && styles[`rating_${item.rating}`]]}>
                        {item?.rating || "unknown"}
                      </Text>
                    </View>
                  );
                })}
                <Text style={styles.cardPh}>Soil pH: {card.ph ?? "Not legible"}</Text>
              </View>
            ) : (
              <Text style={styles.helpText}>Upload a clear JPG, PNG, or WebP soil health card.</Text>
            )}
          </>
        ) : null}

        {soilChoice === "soil_type" ? (
          <View style={styles.soilGrid}>
            {SOIL_TYPES.map((item) => (
              <Pressable
                key={item}
                style={[styles.soilChip, soilType === item && styles.soilChipActive]}
                onPress={() => setSoilType(item)}
              >
                <Text style={[styles.soilChipText, soilType === item && styles.optionTitleActive]}>{item}</Text>
              </Pressable>
            ))}
          </View>
        ) : null}

        {soilChoice === "region" ? (
          <Banner kind="warn">Regional median soil values will be used.</Banner>
        ) : null}
      </Card>

      <Button label="Get smart crop recommendations" busy={busy === "recommend"} onPress={recommend} />

      {result?.recommendations ? (
        <>
          {result.status === "success" ? (
            <View style={[styles.tierBadge, result.tier === "card" && { borderColor: colors.accent }]}>
              <Text style={styles.tierText}>{tierLabel(result.tier)}</Text>
            </View>
          ) : null}
          {result.climate_fallback ? (
            <Banner kind="warn">Live historical weather was unavailable. Dataset median climate values were used.</Banner>
          ) : null}
          <Card title="Top 3 crops">
            {result.recommendations.map((item, index) => (
              <View key={`${item.crop}-${index}`} style={styles.recommendation}>
                <View style={styles.rankCircle}>
                  <Text style={styles.rankText}>{index + 1}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.cropName}>{item.crop}</Text>
                  <Text style={styles.scoreText}>{item.model_score}% model score</Text>
                  {item.median_modal_price != null ? (
                    <Text style={styles.priceText}>₹{Number(item.median_modal_price).toLocaleString("en-IN")} / quintal</Text>
                  ) : null}
                </View>
              </View>
            ))}
          </Card>
          {result.rotation_note ? (
            <Banner kind="warn">{result.rotation_note}</Banner>
          ) : null}
          {result.reply ? (
            <Card title="Summary">
              <Text style={styles.summaryText}>{result.reply}</Text>
            </Card>
          ) : null}
          <Banner kind="warn">
            Mandi price per quintal is not profit. Model scores are not yield or profit probabilities; validate local suitability before planting.
          </Banner>
        </>
      ) : null}

      <Pressable style={styles.advancedToggle} onPress={() => setManualOpen((open) => !open)}>
        <Text style={styles.advancedText}>{manualOpen ? "Hide numeric model inputs" : "Use numeric model inputs"}</Text>
      </Pressable>
      {manualOpen ? (
        <Card title="Advanced numeric recommendation">
          {Object.entries(MANUAL_INITIAL).map(([key, label]) => (
            <Field
              key={key}
              label={key === "temperature" ? "Temperature °C" : key === "humidity" ? "Humidity %" : key === "rainfall" ? "Rainfall mm" : key === "ph" ? "Soil pH" : key}
              value={manual[key]}
              keyboardType="decimal-pad"
              onChangeText={(value) => setManual((prev) => ({ ...prev, [key]: value }))}
            />
          ))}
          <Button label="Run numeric model" tone="amber" busy={busy === "manual"} onPress={recommendManual} />
        </Card>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  optionRow: { flexDirection: "row", gap: 8 },
  seasonOption: { flex: 1, borderWidth: 1, borderColor: colors.line, borderRadius: 12, padding: 10, alignItems: "center" },
  optionActive: { borderColor: colors.accent, backgroundColor: "#12331f" },
  optionTitle: { color: colors.muted, fontWeight: "700", textTransform: "capitalize" },
  optionTitleActive: { color: colors.accent },
  optionMeta: { color: colors.muted, fontSize: 10, marginTop: 3 },
  inlineFields: { flexDirection: "row", gap: 8 },
  inlineField: { flex: 1 },
  choiceRow: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 8 },
  choice: { borderWidth: 1, borderColor: colors.line, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 8 },
  choiceActive: { borderColor: colors.accent, backgroundColor: "#12331f" },
  choiceText: { color: colors.muted, fontSize: 12, textTransform: "capitalize" },
  choiceTextActive: { color: colors.accent, fontWeight: "700" },
  soilGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 4 },
  soilChip: { borderWidth: 1, borderColor: colors.line, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9 },
  soilChipActive: { borderColor: colors.accent, backgroundColor: "#12331f" },
  soilChipText: { color: colors.muted, textTransform: "capitalize" },
  helpText: { color: colors.muted, lineHeight: 20, marginTop: 8 },
  cardData: { marginTop: 10 },
  nutrientRow: { flexDirection: "row", alignItems: "center", borderBottomWidth: 1, borderBottomColor: colors.line, paddingVertical: 8 },
  nutrientName: { color: colors.text, width: 28, fontWeight: "800" },
  nutrientValue: { color: colors.text, flex: 1 },
  ratingBadge: { color: colors.muted, borderWidth: 1, borderColor: colors.line, borderRadius: 999, paddingHorizontal: 8, paddingVertical: 3, textTransform: "capitalize" },
  rating_low: { color: colors.amber, borderColor: colors.amber },
  rating_medium: { color: colors.blue, borderColor: colors.blue },
  rating_high: { color: colors.accent, borderColor: colors.accent },
  cardPh: { color: colors.text, marginTop: 10 },
  tierBadge: { alignSelf: "flex-start", borderWidth: 1, borderColor: colors.blue, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 6, marginVertical: 8 },
  tierText: { color: colors.accent, fontSize: 12, fontWeight: "700" },
  recommendation: { flexDirection: "row", alignItems: "center", borderBottomWidth: 1, borderBottomColor: colors.line, paddingVertical: 10 },
  rankCircle: { width: 34, height: 34, borderRadius: 17, backgroundColor: colors.accentDark, alignItems: "center", justifyContent: "center", marginRight: 10 },
  rankText: { color: "#fff", fontWeight: "800" },
  cropName: { color: colors.text, fontSize: 17, fontWeight: "800", textTransform: "capitalize" },
  scoreText: { color: colors.muted, marginTop: 2 },
  priceText: { color: colors.accent, fontWeight: "700", marginTop: 4 },
  summaryText: { color: colors.text, lineHeight: 21 },
  advancedToggle: { alignItems: "center", paddingVertical: 14 },
  advancedText: { color: colors.muted, textDecorationLine: "underline" },
});
