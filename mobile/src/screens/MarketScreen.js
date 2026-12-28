import { useState } from "react";
import { Text } from "react-native";
import { getNearby, getPrices, predictPrice } from "../api";
import { Banner, Button, Card, Field, Row, Screen, Title } from "../components";
import { colors } from "../theme";

export default function MarketScreen() {
  const [commodity, setCommodity] = useState("Tomato");
  const [stateName, setStateName] = useState("");
  const [location, setLocation] = useState("Mysore, Karnataka");
  const [market, setMarket] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [prices, setPrices] = useState(null);
  const [nearby, setNearby] = useState(null);
  const [forecast, setForecast] = useState(null);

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

  return (
    <Screen>
      <Title subtitle="Compare current mandi prices, nearby markets, and a seven day price estimate.">
        Mandi market
      </Title>
      {error ? <Banner kind="error">{error}</Banner> : null}
      <Field label="Commodity" value={commodity} onChangeText={setCommodity} />
      <Field label="State (optional)" value={stateName} onChangeText={setStateName} placeholder="Karnataka" />
      <Button
        label="Latest prices"
        busy={busy === "prices"}
        onPress={() =>
          run("prices", async () => {
            setPrices(await getPrices(commodity.trim(), stateName.trim()));
          })
        }
      />
      {prices ? (
        <Card title={prices.status === "success" ? `${prices.commodity} · ${prices.total} markets` : prices.status}>
          {prices.summary ? (
            <>
              <Row label="Min" value={`₹${prices.summary.min_price}`} />
              <Row label="Avg" value={`₹${prices.summary.avg_price}`} />
              <Row label="Max" value={`₹${prices.summary.max_price}`} />
            </>
          ) : null}
          <Text style={{ color: colors.muted, marginTop: 8 }}>{prices.message}</Text>
          {(prices.prices || []).slice(0, 8).map((item, index) => (
            <Row
              key={`${item.market}-${index}`}
              label={item.market}
              value={`₹${item.modal_price}`}
            />
          ))}
        </Card>
      ) : null}

      <Field label="Your location" value={location} onChangeText={setLocation} />
      <Button
        label="Nearby mandis"
        tone="ghost"
        busy={busy === "nearby"}
        onPress={() =>
          run("nearby", async () => {
            setNearby(await getNearby(commodity.trim(), location.trim()));
          })
        }
      />
      {nearby ? (
        <Card title="Where to sell">
          <Text style={{ color: colors.text, lineHeight: 20 }}>{nearby.recommendation || nearby.message}</Text>
          {(nearby.top_mandis || []).map((item, index) => (
            <Row
              key={`${item.market}-${index}`}
              label={`${item.market}, ${item.state}`}
              value={`₹${item.net_price} net · ${item.distance_km} km`}
            />
          ))}
        </Card>
      ) : null}

      <Field label="Market name" value={market} onChangeText={setMarket} placeholder="Mysore" />
      <Button
        label="7-day price forecast"
        tone="amber"
        busy={busy === "forecast"}
        onPress={() =>
          run("forecast", async () => {
            if (!market.trim()) throw new Error("Enter a market name.");
            setForecast(await predictPrice(commodity.trim(), market.trim()));
          })
        }
      />
      {forecast ? (
        <Card title={`${forecast.commodity || commodity} @ ${forecast.market || market}`}>
          {forecast.error ? <Text style={{ color: colors.danger, lineHeight: 20 }}>{forecast.error}</Text> : null}
          <Text style={{ color: colors.text, lineHeight: 20 }}>{forecast.advice}</Text>
          <Row label="Today" value={forecast.current_price ? `₹${forecast.current_price}` : ""} />
          <Row label="Day 7" value={forecast.day_7_price ? `₹${forecast.day_7_price}` : ""} />
          <Row label="Trend" value={forecast.trend} />
          {(forecast.daily_predictions || []).map((item) => (
            <Row key={item.date} label={item.date} value={`₹${item.predicted_price}`} />
          ))}
        </Card>
      ) : null}
    </Screen>
  );
}
