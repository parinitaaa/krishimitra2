import { useMemo, useState } from "react";
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { DISEASES } from "./diseases";
import { colors } from "./theme";

export function Screen({ children }) {
  return (
    <SafeAreaView style={styles.safeArea} edges={["top"]}>
      <ScrollView
        style={styles.screen}
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
      >
        {children}
      </ScrollView>
    </SafeAreaView>
  );
}

export function Title({ children, subtitle }) {
  return (
    <View style={styles.titleWrap}>
      <Text style={styles.title}>{children}</Text>
      {subtitle ? <Text style={styles.subtitle}>{subtitle}</Text> : null}
    </View>
  );
}

export function Field({ label, value, onChangeText, keyboardType, placeholder, autoCapitalize = "none" }) {
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        value={value}
        onChangeText={onChangeText}
        keyboardType={keyboardType || "default"}
        placeholder={placeholder}
        placeholderTextColor={colors.muted}
        autoCapitalize={autoCapitalize}
        style={styles.input}
      />
    </View>
  );
}

export function Button({ label, onPress, busy, tone }) {
  const background =
    tone === "ghost" ? colors.cardAlt : tone === "amber" ? "#8a5a08" : colors.accentDark;
  return (
    <Pressable
      onPress={onPress}
      disabled={busy}
      style={({ pressed }) => [styles.button, { backgroundColor: background, opacity: pressed || busy ? 0.7 : 1 }]}
    >
      {busy ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>{label}</Text>}
    </Pressable>
  );
}

export function Banner({ kind, children }) {
  const background = kind === "error" ? "#3b1515" : kind === "warn" ? "#3a2e10" : "#12331f";
  const color = kind === "error" ? colors.danger : kind === "warn" ? colors.amber : colors.accent;
  return (
    <View style={[styles.banner, { backgroundColor: background }]}>
      <Text style={{ color, lineHeight: 20 }}>{children}</Text>
    </View>
  );
}

export function Card({ title, children }) {
  return (
    <View style={styles.card}>
      {title ? <Text style={styles.cardTitle}>{title}</Text> : null}
      {children}
    </View>
  );
}

export function Row({ label, value }) {
  if (value === undefined || value === null || value === "") return null;
  return (
    <View style={styles.row}>
      <Text style={styles.rowLabel}>{label}</Text>
      <Text style={styles.rowValue}>{String(value)}</Text>
    </View>
  );
}

export function BulletList({ title, items }) {
  if (!items?.length) return null;
  return (
    <View style={{ marginTop: 10 }}>
      <Text style={styles.cardTitle}>{title}</Text>
      {items.map((item, index) => (
        <Text key={`${title}-${index}`} style={styles.bullet}>
          • {item}
        </Text>
      ))}
    </View>
  );
}

export function DiseasePicker({ value, onChange }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return DISEASES;
    return DISEASES.filter((name) => name.toLowerCase().includes(q));
  }, [query]);

  return (
    <View style={styles.field}>
      <Text style={styles.label}>Disease</Text>
      <Pressable style={styles.input} onPress={() => setOpen(true)}>
        <Text style={{ color: colors.text }}>{value}</Text>
      </Pressable>
      <Modal visible={open} animationType="slide" onRequestClose={() => setOpen(false)}>
        <View style={styles.modal}>
          <Text style={styles.title}>Choose a disease</Text>
          <TextInput
            value={query}
            onChangeText={setQuery}
            placeholder="Search"
            placeholderTextColor={colors.muted}
            style={styles.input}
          />
          <ScrollView>
            {filtered.map((name) => (
              <Pressable
                key={name}
                style={styles.option}
                onPress={() => {
                  onChange(name);
                  setOpen(false);
                }}
              >
                <Text style={{ color: name === value ? colors.accent : colors.text }}>{name}</Text>
              </Pressable>
            ))}
          </ScrollView>
          <Button label="Close" tone="ghost" onPress={() => setOpen(false)} />
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: colors.bg },
  screen: { flex: 1, backgroundColor: colors.bg },
  content: { padding: 16, paddingBottom: 40 },
  titleWrap: { marginBottom: 14 },
  title: { color: colors.text, fontSize: 26, fontWeight: "700" },
  subtitle: { color: colors.muted, marginTop: 6, lineHeight: 20 },
  field: { marginBottom: 12 },
  label: { color: colors.muted, marginBottom: 6, fontSize: 13 },
  input: {
    backgroundColor: colors.card,
    borderColor: colors.line,
    borderWidth: 1,
    borderRadius: 12,
    color: colors.text,
    paddingHorizontal: 12,
    paddingVertical: 12,
    fontSize: 16,
  },
  button: {
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center",
    minHeight: 46,
    marginTop: 8,
    paddingHorizontal: 12,
  },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  banner: { borderRadius: 12, padding: 12, marginBottom: 12 },
  card: {
    backgroundColor: colors.card,
    borderRadius: 16,
    padding: 14,
    marginTop: 12,
    borderWidth: 1,
    borderColor: colors.line,
  },
  cardTitle: { color: colors.text, fontWeight: "700", marginBottom: 6, fontSize: 16 },
  row: { flexDirection: "row", justifyContent: "space-between", gap: 12, marginTop: 6 },
  rowLabel: { color: colors.muted, flex: 1 },
  rowValue: { color: colors.text, flex: 1.4, textAlign: "right" },
  bullet: { color: colors.text, lineHeight: 20, marginTop: 4 },
  modal: { flex: 1, backgroundColor: colors.bg, padding: 16, paddingTop: 48 },
  option: { paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: colors.line },
});
