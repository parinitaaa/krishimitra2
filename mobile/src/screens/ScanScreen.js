import { useState } from "react";
import { Image, Text, View } from "react-native";
import * as ImagePicker from "expo-image-picker";
import {
  calculateSeverity,
  detectLeaf,
  diagnoseFull,
  predictProgression,
} from "../api";
import {
  Banner,
  BulletList,
  Button,
  Card,
  DiseasePicker,
  Field,
  Row,
  Screen,
  Title,
} from "../components";
import { colors } from "../theme";

function fileFromAsset(asset) {
  const name = asset.fileName || asset.uri.split("/").pop() || "leaf.jpg";
  return {
    uri: asset.uri,
    name,
    type: asset.mimeType || "image/jpeg",
  };
}

export default function ScanScreen() {
  const [image, setImage] = useState(null);
  const [disease, setDisease] = useState("Tomato Early blight leaf");
  const [location, setLocation] = useState("Karnataka");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [detection, setDetection] = useState(null);
  const [diagnosis, setDiagnosis] = useState(null);
  const [severity, setSeverity] = useState(null);
  const [spread, setSpread] = useState(null);

  async function pick(fromCamera) {
    setError("");
    try {
      const permission = fromCamera
        ? await ImagePicker.requestCameraPermissionsAsync()
        : await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!permission.granted) {
        setError(fromCamera ? "Camera permission is required." : "Photo library permission is required.");
        return;
      }
      const result = fromCamera
        ? await ImagePicker.launchCameraAsync({ quality: 0.7 })
        : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], quality: 0.7 });
      if (!result.canceled && result.assets?.[0]) {
        setImage(result.assets[0]);
        setDetection(null);
        setDiagnosis(null);
        setSeverity(null);
        setSpread(null);
      }
    } catch (err) {
      setError(err.message || "Could not open the camera or photo library.");
    }
  }

  async function run(label, action) {
    setBusy(label);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  const firstBox = detection?.detections?.[0];

  return (
    <Screen>
      <Title subtitle="Upload a leaf. Detection draws boxes. Diagnosis and severity use the disease name plus that photo.">
        Scan a leaf
      </Title>
      {error ? <Banner kind="error">{error}</Banner> : null}
      {image ? (
        <Image source={{ uri: image.uri }} style={{ width: "100%", height: 220, borderRadius: 16, marginBottom: 8 }} />
      ) : (
        <Banner kind="warn">Choose a leaf photo to begin.</Banner>
      )}
      <View style={{ flexDirection: "row", gap: 8 }}>
        <View style={{ flex: 1 }}>
          <Button label="Gallery" tone="ghost" onPress={() => pick(false)} />
        </View>
        <View style={{ flex: 1 }}>
          <Button label="Camera" tone="ghost" onPress={() => pick(true)} />
        </View>
      </View>
      <Button
        label="Detect disease regions"
        busy={busy === "detect"}
        onPress={() =>
          run("detect", async () => {
            if (!image) throw new Error("Choose a photo first.");
            const data = await detectLeaf(fileFromAsset(image));
            setDetection(data);
            const label = data.detections?.[0]?.yolo_label;
            if (label) setDisease(label);
          })
        }
      />
      {detection ? (
        <Card title={detection.status === "detected" ? `${detection.total} region(s)` : "No region detected"}>
          <Text style={{ color: colors.muted }}>{detection.message || `Image ${detection.image_size?.width}×${detection.image_size?.height}`}</Text>
          {(detection.detections || []).map((item, index) => (
            <View key={index} style={{ marginTop: 10 }}>
              <Row label="Label" value={item.yolo_label} />
              <Row label="Confidence" value={item.confidence} />
              <Row label="Area" value={`${item.bbox_pct}%`} />
            </View>
          ))}
        </Card>
      ) : null}

      <DiseasePicker value={disease} onChange={setDisease} />
      <Field label="Location" value={location} onChangeText={setLocation} />
      <Button
        label="Full diagnosis"
        busy={busy === "diagnose"}
        onPress={() =>
          run("diagnose", async () => {
            if (!image) throw new Error("Choose a photo first.");
            setDiagnosis(await diagnoseFull(fileFromAsset(image), disease, location));
          })
        }
      />
      {diagnosis ? (
        <Card title={diagnosis.display_name || diagnosis.disease_name}>
          <Row label="Crop" value={diagnosis.crop} />
          <Row label="Source" value={diagnosis.source} />
          <Row label="Pathogen" value={diagnosis.disease_info?.pathogen} />
          <Row label="Urgency" value={diagnosis.disease_info?.urgency} />
          <Row label="Severity" value={diagnosis.detection?.overall_severity?.level} />
          <Text style={{ color: colors.text, marginTop: 8, lineHeight: 20 }}>{diagnosis.disease_info?.symptoms}</Text>
          <BulletList title="Organic" items={diagnosis.disease_info?.remedies?.organic} />
          <BulletList title="Chemical" items={diagnosis.disease_info?.remedies?.chemical} />
          <BulletList title="Prevention" items={diagnosis.disease_info?.remedies?.prevention} />
        </Card>
      ) : null}

      <Button
        label="Severity from boxes"
        tone="amber"
        busy={busy === "severity"}
        onPress={() =>
          run("severity", async () => {
            if (!detection?.detections?.length) {
              throw new Error("Run detection first so there are boxes to score.");
            }
            setSeverity(
              await calculateSeverity({
                disease_name: disease,
                image_size: detection.image_size,
                detections: detection.detections.map((item) => ({
                  bbox: item.bbox,
                  confidence: item.confidence,
                })),
              })
            );
          })
        }
      />
      {severity?.overall_severity ? (
        <Card title={severity.overall_severity.level}>
          <Text style={{ color: colors.text, lineHeight: 20 }}>{severity.overall_severity.description}</Text>
        </Card>
      ) : null}

      <Button
        label="7-day spread"
        tone="ghost"
        busy={busy === "spread"}
        onPress={() =>
          run("spread", async () => {
            const pct = firstBox?.bbox_pct;
            if (pct === undefined) throw new Error("Run detection first. Spread uses the first box area.");
            setSpread(await predictProgression(disease, pct));
          })
        }
      />
      {spread?.progression ? (
        <Card title="If untreated">
          <Text style={{ color: colors.text, lineHeight: 20 }}>{spread.progression.summary}</Text>
          {(spread.progression.daily_projections || []).map((day) => (
            <Row key={day.day} label={`Day ${day.day}`} value={`${day.infected_pct}% · ${day.severity}`} />
          ))}
        </Card>
      ) : null}

    </Screen>
  );
}
