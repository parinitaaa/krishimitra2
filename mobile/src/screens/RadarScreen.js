import { useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { getOutbreakSignals } from "../api";
import { Banner, Screen, Title } from "../components";
import { colors } from "../theme";

const levels = {
  high: { label: "High activity", color: colors.danger },
  moderate: { label: "Moderate activity", color: "#fb923c" },
  watch: { label: "Watch", color: colors.amber },
};

export default function RadarScreen() {
  const [days, setDays] = useState(7);
  const [signals, setSignals] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function load(nextDays = days) {
    setLoading(true);
    setError("");
    try {
      const data = await getOutbreakSignals(nextDays);
      setSignals(data.signals || []);
      setMessage(data.message || "");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    getOutbreakSignals(days)
      .then((data) => {
        if (!active) return;
        setSignals(data.signals || []);
        setMessage(data.message || "");
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [days]);

  const highCount = signals.filter((signal) => signal.level === "high").length;
  const moderateCount = signals.filter((signal) => signal.level === "moderate").length;
  const farmerCount = signals.reduce((sum, signal) => sum + signal.unique_farmers, 0);

  return (
    <Screen>
      <Title subtitle="Human-review dashboard for clustered, geolocated disease detections. Signals are not confirmed outbreaks.">
        Outbreak radar
      </Title>
      {error ? <Banner kind="error">{error}</Banner> : null}

      <View style={styles.summaryGrid}>
        <View style={[styles.summaryCard, styles.summaryPrimary]}>
          <Text style={styles.summaryValue}>{signals.length}</Text>
          <Text style={styles.summaryLabel}>Potential clusters</Text>
        </View>
        <View style={styles.summaryCard}>
          <Text style={[styles.summaryValue, { color: colors.danger }]}>{highCount}</Text>
          <Text style={styles.summaryLabel}>High activity</Text>
        </View>
        <View style={styles.summaryCard}>
          <Text style={styles.summaryValue}>{moderateCount}</Text>
          <Text style={styles.summaryLabel}>Moderate</Text>
        </View>
        <View style={styles.summaryCard}>
          <Text style={styles.summaryValue}>{farmerCount}</Text>
          <Text style={styles.summaryLabel}>Farmer reports</Text>
        </View>
      </View>

      <View style={styles.filterRow}>
        {[1, 7, 14, 30].map((value) => (
          <Pressable
            key={value}
            style={[styles.filterButton, days === value && styles.filterButtonActive]}
            onPress={() => setDays(value)}
          >
            <Text style={[styles.filterText, days === value && styles.filterTextActive]}>
              {value === 1 ? "24 hours" : `${value} days`}
            </Text>
          </Pressable>
        ))}
      </View>
      <Pressable style={styles.refreshButton} disabled={loading} onPress={() => load()}>
        <Text style={styles.refreshText}>{loading ? "Refreshing…" : "Refresh radar"}</Text>
      </Pressable>

      {signals.length === 0 && !loading && !error ? (
        <View style={styles.emptyState}>
          <View style={styles.radarMark}>
            <Text style={styles.radarMarkText}>◎</Text>
          </View>
          <Text style={styles.emptyTitle}>No verified cluster threshold reached</Text>
          <Text style={styles.emptyText}>
            A signal appears only after at least three unique farmers report the same disease within an approximate 5 km grid area.
          </Text>
        </View>
      ) : null}

      {signals.map((signal) => {
        const level = levels[signal.level] || levels.watch;
        const confidence = Math.round(signal.average_confidence * 100);
        return (
          <View key={signal.id} style={styles.signalCard}>
            <View style={styles.signalHeader}>
              <View style={{ flex: 1 }}>
                <Text style={styles.diseaseName}>{signal.disease}</Text>
                <Text style={styles.cropName}>{signal.crop || "Crop not specified"} · Approximate regional cluster</Text>
              </View>
              <View style={[styles.levelBadge, { borderColor: level.color }]}>
                <View style={[styles.levelDot, { backgroundColor: level.color }]} />
                <Text style={[styles.levelText, { color: level.color }]}>{level.label}</Text>
              </View>
            </View>

            <View style={styles.metricRow}>
              <View style={styles.metric}>
                <Text style={styles.metricValue}>{signal.unique_farmers}</Text>
                <Text style={styles.metricLabel}>Farmers</Text>
              </View>
              <View style={styles.metric}>
                <Text style={styles.metricValue}>{signal.observations}</Text>
                <Text style={styles.metricLabel}>Reports</Text>
              </View>
              <View style={styles.metric}>
                <Text style={styles.metricValue}>{confidence}%</Text>
                <Text style={styles.metricLabel}>Avg confidence</Text>
              </View>
            </View>

            <View style={styles.confidenceTrack}>
              <View style={[styles.confidenceFill, { width: `${confidence}%`, backgroundColor: level.color }]} />
            </View>
            <View style={styles.signalFooter}>
              <Text style={styles.footerText}>
                Severe reports: {signal.severe_observations}
              </Text>
              <Text style={styles.footerText}>
                {signal.latest_detection ? new Date(signal.latest_detection).toLocaleString() : "Recent"}
              </Text>
            </View>
          </View>
        );
      })}
      {message ? <Text style={styles.disclaimer}>{message}</Text> : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  summaryGrid: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginBottom: 14 },
  summaryCard: {
    width: "48%",
    minWidth: 150,
    flexGrow: 1,
    backgroundColor: colors.card,
    borderColor: colors.line,
    borderWidth: 1,
    borderRadius: 14,
    padding: 12,
  },
  summaryPrimary: { borderColor: colors.accentDark },
  summaryValue: { color: colors.text, fontSize: 24, fontWeight: "800" },
  summaryLabel: { color: colors.muted, fontSize: 12, marginTop: 3 },
  filterRow: { flexDirection: "row", backgroundColor: colors.card, borderRadius: 12, padding: 4, marginBottom: 8 },
  filterButton: { flex: 1, alignItems: "center", paddingVertical: 9, borderRadius: 9 },
  filterButtonActive: { backgroundColor: colors.accentDark },
  filterText: { color: colors.muted, fontSize: 12, fontWeight: "700" },
  filterTextActive: { color: "#fff" },
  refreshButton: {
    minHeight: 44,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: colors.accentDark,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 14,
  },
  refreshText: { color: colors.accent, fontWeight: "700" },
  emptyState: {
    alignItems: "center",
    backgroundColor: colors.card,
    borderColor: colors.line,
    borderWidth: 1,
    borderRadius: 16,
    padding: 24,
    marginTop: 4,
  },
  radarMark: {
    width: 70,
    height: 70,
    borderRadius: 35,
    borderWidth: 1,
    borderColor: colors.accentDark,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 12,
  },
  radarMarkText: { color: colors.accent, fontSize: 38 },
  emptyTitle: { color: colors.text, fontSize: 16, fontWeight: "700", textAlign: "center" },
  emptyText: { color: colors.muted, fontSize: 13, lineHeight: 20, textAlign: "center", marginTop: 6 },
  signalCard: {
    backgroundColor: colors.card,
    borderColor: colors.line,
    borderWidth: 1,
    borderRadius: 16,
    padding: 14,
    marginBottom: 12,
  },
  signalHeader: { flexDirection: "row", alignItems: "flex-start", gap: 8 },
  diseaseName: { color: colors.text, fontSize: 17, fontWeight: "800" },
  cropName: { color: colors.muted, fontSize: 12, marginTop: 4 },
  levelBadge: {
    flexDirection: "row",
    alignItems: "center",
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: 8,
    paddingVertical: 5,
  },
  levelDot: { width: 7, height: 7, borderRadius: 4, marginRight: 5 },
  levelText: { fontSize: 10, fontWeight: "800" },
  metricRow: { flexDirection: "row", marginTop: 14 },
  metric: { flex: 1, borderRightWidth: 1, borderRightColor: colors.line, alignItems: "center" },
  metricValue: { color: colors.text, fontSize: 18, fontWeight: "800" },
  metricLabel: { color: colors.muted, fontSize: 10, marginTop: 3 },
  confidenceTrack: { height: 5, borderRadius: 3, backgroundColor: colors.line, marginTop: 12, overflow: "hidden" },
  confidenceFill: { height: 5, borderRadius: 3 },
  signalFooter: { flexDirection: "row", justifyContent: "space-between", marginTop: 10, gap: 8 },
  footerText: { color: colors.muted, fontSize: 10, flexShrink: 1 },
  disclaimer: { color: colors.muted, fontSize: 11, lineHeight: 18, textAlign: "center", marginTop: 4 },
});
