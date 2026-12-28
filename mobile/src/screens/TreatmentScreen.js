import { useState } from "react";
import { Text } from "react-native";
import { getTreatment } from "../api";
import { Banner, BulletList, Button, Card, DiseasePicker, Field, Row, Screen, Title } from "../components";
import { colors } from "../theme";

export default function TreatmentScreen() {
  const [disease, setDisease] = useState("Tomato Early blight leaf");
  const [location, setLocation] = useState("Karnataka");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  return (
    <Screen>
      <Title subtitle="Looks up remedies in the disease database, with an AI fallback for unknown names.">
        Treatment
      </Title>
      {error ? <Banner kind="error">{error}</Banner> : null}
      <DiseasePicker value={disease} onChange={setDisease} />
      <Field label="Location" value={location} onChangeText={setLocation} />
      <Button
        label="Look up treatment"
        busy={busy}
        onPress={async () => {
          setBusy(true);
          setError("");
          try {
            setResult(await getTreatment(disease, location));
          } catch (err) {
            setResult(null);
            setError(err.message);
          } finally {
            setBusy(false);
          }
        }}
      />
      {result ? (
        <Card title={result.display_name}>
          <Row label="Crop" value={result.crop} />
          <Row label="Source" value={result.source} />
          <Row label="Pathogen" value={result.pathogen} />
          <Text style={{ color: colors.text, marginTop: 8, lineHeight: 20 }}>{result.symptoms}</Text>
          <Text style={{ color: colors.muted, marginTop: 8, lineHeight: 20 }}>{result.spread}</Text>
          <Text style={{ color: colors.amber, marginTop: 8, lineHeight: 20 }}>{result.urgency}</Text>
          <BulletList title="Organic" items={result.remedies?.organic} />
          <BulletList title="Chemical" items={result.remedies?.chemical} />
          <BulletList title="Prevention" items={result.remedies?.prevention} />
          {result.regional_note ? (
            <Text style={{ color: colors.muted, marginTop: 10, lineHeight: 20 }}>{result.regional_note}</Text>
          ) : null}
        </Card>
      ) : null}
    </Screen>
  );
}
