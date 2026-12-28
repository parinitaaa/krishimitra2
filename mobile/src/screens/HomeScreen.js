import { useCallback, useEffect, useState } from "react";
import { Text } from "react-native";
import { checkHealth, DEFAULT_API_BASE, getBaseUrl, setBaseUrl } from "../api";
import { Banner, Button, Card, Field, Screen, Title } from "../components";
import { colors } from "../theme";

const FEATURES = [
  ["Scan", "Leaf photo to /detect, then diagnosis, severity, 7-day spread, and soil check."],
  ["Treat", "Looks up remedies in the local disease database."],
  ["Crops", "Ranks crops from nitrogen, phosphorus, potassium, weather, pH, and rainfall."],
  ["Market", "Mandi prices, nearby markets, and a 7-day price forecast."],
];

export default function HomeScreen() {
  const [apiBase, setApiBase] = useState(DEFAULT_API_BASE);
  const [draft, setDraft] = useState(apiBase);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);

  const ping = useCallback(async (url) => {
    setBusy(true);
    setError("");
    setBaseUrl(url);
    try {
      const data = await checkHealth();
      setStatus(data);
    } catch (err) {
      setStatus(null);
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    checkHealth()
      .then((data) => {
        if (active) setStatus(data);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <Screen>
      <Title subtitle="Farm assistant for disease, crops, and mandi prices. The phone talks to the FastAPI server already running on this computer.">
        KrishiMitra
      </Title>
      <Field label="Backend address" value={draft} onChangeText={setDraft} autoCapitalize="url" placeholder="http://192.168.1.20:8000" />
      <Button
        label="Save and check /health"
        busy={busy}
        onPress={() => {
          const next = draft.trim().replace(/\/$/, "");
          setApiBase(next);
          setBaseUrl(next);
          ping(next);
        }}
      />
      {status ? (
        <Banner>
          {status.service} {status.version} is {status.status} at {getBaseUrl()}
        </Banner>
      ) : null}
      {error ? <Banner kind="error">{error}</Banner> : null}
      <Card title="What you can use">
        {FEATURES.map(([name, copy]) => (
          <Text key={name} style={{ color: colors.text, marginBottom: 10, lineHeight: 20 }}>
            <Text style={{ color: colors.accent, fontWeight: "700" }}>{name}. </Text>
            {copy}
          </Text>
        ))}
      </Card>
      <Card title="On a phone">
        <Text style={{ color: colors.muted, lineHeight: 20 }}>
          Use this computer&apos;s Wi-Fi address, for example http://192.168.1.20:8000. Android emulator uses http://10.0.2.2:8000. The web preview uses http://127.0.0.1:8000.
        </Text>
      </Card>
    </Screen>
  );
}
