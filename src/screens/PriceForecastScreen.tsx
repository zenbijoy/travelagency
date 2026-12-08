/**
 * PriceForecastScreen — Feature 1.
 * Shows the honest fare forecast (moving-average + seasonal baseline) for
 * a route. The disclaimer is always visible: this is an estimate, never
 * a promise that the price will fall or rise. Alert CRUD lives in the
 * existing PriceAlertsScreen; this screen adds forecast + evaluation.
 */
import React, { useState } from "react";
import {
  ActivityIndicator,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { formatPaisaBDT, priceWatchService, PriceForecast } from "../services/priceWatchService";

const VERDICT_LABEL: Record<string, string> = {
  WAIT: "অপেক্ষা করা যেতে পারে",
  STABLE: "দাম মোটামুটি স্থিতিশীল",
  BUY_NOW: "এখন কেনার ইঙ্গিত",
  insufficient_data: "পর্যাপ্ত তথ্য নেই",
};

export const PriceForecastScreen: React.FC = () => {
  const [origin, setOrigin] = useState("DAC");
  const [destination, setDestination] = useState("CXB");
  const [travelDate, setTravelDate] = useState("2026-12-20");
  const [currentPrice, setCurrentPrice] = useState("5200");
  const [forecast, setForecast] = useState<PriceForecast | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const routeKey = `flight:${origin.trim().toUpperCase()}-${destination.trim().toUpperCase()}`;
      const data = await priceWatchService.getForecast(
        routeKey,
        travelDate.trim(),
        Math.round(parseFloat(currentPrice || "0") * 100),
      );
      setForecast(data);
    } catch (e) {
      setError("পূর্বাভাস আনা যায়নি। পরে আবার চেষ্টা করুন।");
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <ScrollView contentContainerStyle={styles.container}>
        <Text style={styles.title}>দামের পূর্বাভাস</Text>
        <Text style={styles.subtitle}>অতীত ভাড়ার গড় থেকে অনুমান — নিশ্চিত ভবিষ্যদ্বাণী নয়</Text>

        <Text style={styles.label}>যাত্রা শুরুর শহর (কোড)</Text>
        <TextInput style={styles.input} value={origin} onChangeText={setOrigin} autoCapitalize="characters" />
        <Text style={styles.label}>গন্তব্য (কোড)</Text>
        <TextInput style={styles.input} value={destination} onChangeText={setDestination} autoCapitalize="characters" />
        <Text style={styles.label}>ভ্রমণের তারিখ (YYYY-MM-DD)</Text>
        <TextInput style={styles.input} value={travelDate} onChangeText={setTravelDate} />
        <Text style={styles.label}>বর্তমান ভাড়া (টাকা)</Text>
        <TextInput style={styles.input} value={currentPrice} onChangeText={setCurrentPrice} keyboardType="numeric" />

        <TouchableOpacity style={styles.button} onPress={load} disabled={loading}>
          {loading ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>পূর্বাভাস দেখুন</Text>}
        </TouchableOpacity>
        {error ? <Text style={styles.error}>{error}</Text> : null}

        {forecast ? (
          <View style={styles.card}>
            <Text style={styles.verdict}>{VERDICT_LABEL[forecast.verdict]}</Text>
            <Text style={styles.row}>বর্তমান ভাড়া: {formatPaisaBDT(forecast.current_price_paisa)}</Text>
            <Text style={styles.row}>আনুমানিক ভাড়া: {formatPaisaBDT(forecast.estimated_price_paisa)}</Text>
            <Text style={styles.row}>
              সম্ভাব্য সীমা: {formatPaisaBDT(forecast.lower_bound_paisa)} – {formatPaisaBDT(forecast.upper_bound_paisa)}
            </Text>
            <Text style={styles.row}>৭ দিনের গড়: {formatPaisaBDT(forecast.moving_average_paisa)}</Text>
            <Text style={styles.row}>মৌসুমি baseline: {formatPaisaBDT(forecast.seasonal_baseline_paisa)}</Text>
            <Text style={styles.row}>মধ্যমা (median): {formatPaisaBDT(forecast.median_price_paisa)}</Text>
            <Text style={styles.row}>নমুনা: {forecast.samples_used}টি • আস্থা: {forecast.confidence}</Text>
            <View style={styles.disclaimer}>
              <Ionicons name="information-circle-outline" size={16} color="#8a6d00" />
              <Text style={styles.disclaimerText}>{forecast.disclaimer}</Text>
            </View>
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
};

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: "#fff" },
  container: { padding: 16 },
  title: { fontSize: 22, fontWeight: "700", color: "#111" },
  subtitle: { fontSize: 13, color: "#666", marginTop: 4, marginBottom: 16 },
  label: { fontSize: 13, fontWeight: "600", color: "#333", marginTop: 10 },
  input: { borderWidth: 1, borderColor: "#ddd", borderRadius: 8, padding: 10, marginTop: 4, fontSize: 15 },
  button: { backgroundColor: "#0b5fff", borderRadius: 8, padding: 12, alignItems: "center", marginTop: 16 },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  error: { color: "#b00020", marginTop: 10 },
  card: { marginTop: 16, borderWidth: 1, borderColor: "#e3e3e3", borderRadius: 12, padding: 14 },
  verdict: { fontSize: 17, fontWeight: "700", marginBottom: 8 },
  row: { fontSize: 14, color: "#333", marginTop: 4 },
  disclaimer: { flexDirection: "row", gap: 6, backgroundColor: "#fff8e1", borderRadius: 8, padding: 10, marginTop: 12 },
  disclaimerText: { flex: 1, fontSize: 12, color: "#6d5700" },
});
