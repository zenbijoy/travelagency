/**
 * PackingListScreen — Feature 7.
 * Weather-based packing list. The source is always labelled: "forecast"
 * when a live forecast was used, "climate" when the monthly baseline was
 * used. When a forecast is requested but no provider is configured, the
 * screen says so and still returns the climate-based list.
 */
import React, { useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Ionicons } from "@expo/vector-icons";
import { packingListService, PackingList } from "../services/packingListService";

export const PackingListScreen: React.FC = () => {
  const [destination, setDestination] = useState("Sajek");
  const [startDate, setStartDate] = useState("2026-07-10");
  const [endDate, setEndDate] = useState("2026-07-12");
  const [useForecast, setUseForecast] = useState(false);
  const [list, setList] = useState<PackingList | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const generate = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await packingListService.generate({
        destination: destination.trim(),
        start_date: startDate.trim(),
        end_date: endDate.trim(),
        use_forecast: useForecast,
      });
      setList(data);
    } catch {
      setError("তালিকা তৈরি হয়নি।");
    } finally {
      setLoading(false);
    }
  };

  const toggle = async (itemId: string, checked: boolean) => {
    if (!list) return;
    const updated = await packingListService.setChecked(list.id, itemId, !checked);
    setList({
      ...list,
      items: list.items.map((i) => (i.id === itemId ? updated : i)),
    });
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.title}>আবহাওয়া অনুযায়ী প্যাকিং</Text>
        <Text style={styles.label}>গন্তব্য</Text>
        <TextInput style={styles.input} value={destination} onChangeText={setDestination} />
        <Text style={styles.label}>শুরু (YYYY-MM-DD)</Text>
        <TextInput style={styles.input} value={startDate} onChangeText={setStartDate} />
        <Text style={styles.label}>শেষ (YYYY-MM-DD)</Text>
        <TextInput style={styles.input} value={endDate} onChangeText={setEndDate} />
        <TouchableOpacity style={styles.toggle} onPress={() => setUseForecast((v) => !v)}>
          <Ionicons name={useForecast ? "checkbox" : "square-outline"} size={20} color="#0b5fff" />
          <Text style={styles.toggleText}>লাইভ পূর্বাভাস ব্যবহার করুন (না থাকলে জলবায়ু baseline)</Text>
        </TouchableOpacity>
        <TouchableOpacity style={styles.button} onPress={generate} disabled={loading}>
          {loading ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>প্যাকিং তালিকা তৈরি করুন</Text>}
        </TouchableOpacity>
        {error ? <Text style={styles.error}>{error}</Text> : null}
        {list ? (
          <View style={[styles.banner, list.source_kind === "forecast" ? styles.bannerOk : styles.bannerClimate]}>
            <Text style={styles.bannerText}>
              উৎস: {list.source_kind === "forecast" ? "লাইভ পূর্বাভাস" : "জলবায়ু baseline (মাসিক গড়)"}
              {list.forecast_status === "blocked_no_provider" ? " — লাইভ প্রোভাইডার কনফিগার করা নেই, তাই পূর্বাভাস BLOCKED।" : ""}
            </Text>
          </View>
        ) : null}
        <FlatList
          data={list?.items ?? []}
          keyExtractor={(i) => i.id}
          style={styles.list}
          renderItem={({ item }) => (
            <TouchableOpacity style={styles.itemRow} onPress={() => toggle(item.id, item.checked)}>
              <Ionicons name={item.checked ? "checkmark-circle" : "ellipse-outline"} size={22} color={item.checked ? "#1b7a3d" : "#999"} />
              <View style={styles.itemText}>
                <Text style={[styles.itemName, item.checked && styles.itemChecked]}>{item.name}</Text>
                {item.reason ? <Text style={styles.itemReason}>{item.reason}</Text> : null}
              </View>
            </TouchableOpacity>
          )}
          ListEmptyComponent={<Text style={styles.row}>এখনো কোনো তালিকা নেই।</Text>}
        />
      </View>
    </SafeAreaView>
  );
};

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: "#fff" },
  container: { flex: 1, padding: 16 },
  title: { fontSize: 22, fontWeight: "700", color: "#111" },
  label: { fontSize: 13, fontWeight: "600", color: "#333", marginTop: 12 },
  input: { borderWidth: 1, borderColor: "#ddd", borderRadius: 8, padding: 10, marginTop: 4, fontSize: 15 },
  toggle: { flexDirection: "row", alignItems: "center", gap: 8, marginTop: 14 },
  toggleText: { flex: 1, fontSize: 13, color: "#333" },
  button: { backgroundColor: "#0b5fff", borderRadius: 8, padding: 12, alignItems: "center", marginTop: 14 },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  error: { color: "#b00020", marginTop: 10 },
  banner: { borderRadius: 8, padding: 10, marginTop: 12 },
  bannerOk: { backgroundColor: "#e6f4ea" },
  bannerClimate: { backgroundColor: "#fff8e1" },
  bannerText: { fontSize: 12, color: "#333" },
  list: { marginTop: 12 },
  itemRow: { flexDirection: "row", gap: 10, alignItems: "flex-start", borderBottomWidth: 1, borderBottomColor: "#eee", paddingVertical: 10 },
  itemText: { flex: 1 },
  itemName: { fontSize: 14, color: "#222" },
  itemChecked: { textDecorationLine: "line-through", color: "#999" },
  itemReason: { fontSize: 12, color: "#666", marginTop: 2 },
  row: { fontSize: 13, color: "#444", marginTop: 4 },
});
