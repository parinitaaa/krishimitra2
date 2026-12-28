import { Tabs } from "expo-router";
import { Text } from "react-native";
import { colors } from "../../theme";

const glyphs = {
  index: "H",
  scan: "◎",
  treatment: "+",
  crops: "C",
  market: "₹",
  radar: "!",
};

export default function TabLayout() {
  return (
    <Tabs
      screenOptions={({ route }) => ({
        headerShown: false,
        tabBarStyle: {
          backgroundColor: "#101910",
          borderTopColor: colors.line,
          height: 62,
          paddingTop: 5,
          paddingBottom: 5,
        },
        tabBarActiveTintColor: colors.accent,
        tabBarInactiveTintColor: colors.muted,
        tabBarLabelStyle: { fontSize: 11, fontWeight: "600" },
        tabBarIcon: ({ color }) => (
          <Text style={{ color, fontSize: 16, fontWeight: "700" }}>{glyphs[route.name]}</Text>
        ),
      })}
    >
      <Tabs.Screen name="index" options={{ title: "Home" }} />
      <Tabs.Screen name="scan" options={{ title: "Scan" }} />
      <Tabs.Screen name="treatment" options={{ title: "Treat" }} />
      <Tabs.Screen name="crops" options={{ title: "Crops" }} />
      <Tabs.Screen name="market" options={{ title: "Market" }} />
      <Tabs.Screen name="radar" options={{ title: "Radar" }} />
    </Tabs>
  );
}
