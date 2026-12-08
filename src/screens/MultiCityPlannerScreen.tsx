/**
 * MultiCityPlannerScreen — Feature 2.
 * Build an ordered multi-city chain (each leg starts where the previous
 * one ended), see the integer-paisa total, and open the version history.
 * Distinct from TripPlannerScreen (single-trip planner) and GroupTripScreen.
 */
import React, { useCallback, useEffect, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { multiCityService, MultiCityLeg, MultiCityTrip } from "../services/multiCityService";

const emptyLeg = (seq: number): MultiCityLeg => ({
  seq,
  origin: "",
  destination: "",
  depart_date: "2026-12-20",
  transport_type: "flight",
  transport_price_paisa: 0,
  hotel_price_paisa_per_night: 0,
  nights: 0,
});

export const MultiCityPlannerScreen: React.FC = () => {
  const [title, setTitle] = useState("ঢাকা → কক্সবাজার → সিলেট");
  const [legs, setLegs] = useState<MultiCityLeg[]>([emptyLeg(1), emptyLeg(2)]);
  const [trips, setTrips] = useState<MultiCityTrip[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setTrips(await multiCityService.listTrips());
    } catch {
      // offline / server unavailable: list stays as-is
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const setLeg = (index: number, patch: Partial<MultiCityLeg>) => {
    setLegs((prev) => prev.map((leg, i) => (i === index ? { ...leg, ...patch } : leg)));
  };

  const create = async () => {
    setLoading(true);
    setError(null);
    try {
      const parsed = legs.map((leg) => ({
        ...leg,
        transport_price_paisa: Number(leg.transport_price_paisa) || 0,
        hotel_price_paisa_per_night: Number(leg.hotel_price_paisa_per_night) || 0,
        nights: Number(leg.nights) || 0,
      }));
      await multiCityService.createTrip(title.trim() || "মাল্টি-সিটি ভ্রমণ", parsed);
      await refresh();
    } catch {
      setError("ভ্রমণপথ তৈরি হয়নি — লেগগুলো ধারাবাহিক কিনা যাচাই করুন (পরের লেগ আগের গন্তব্য থেকে শুরু হতে হবে, তারিখ বাড়তে হবে)।");
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <ScrollView contentContainerStyle={styles.container}>
        <Text style={styles.title}>মাল্টি-সিটি ভ্রমণপথ</Text>
        <Text style={styles.label}>ভ্রমণের নাম</Text>
        <TextInput style={styles.input} value={title} onChangeText={setTitle} />
        {legs.map((leg, i) => (
          <View key={leg.seq} style={styles.legCard}>
            <Text style={styles.legTitle}>লেগ {leg.seq}</Text>
            <TextInput style={styles.input} placeholder="শুরু (যেমন Dhaka)" value={leg.origin} onChangeText={(v) => setLeg(i, { origin: v })} />
            <TextInput style={styles.input} placeholder="গন্তব্য (যেমন Cox's Bazar)" value={leg.destination} onChangeText={(v) => setLeg(i, { destination: v })} />
            <TextInput style={styles.input} placeholder="তারিখ YYYY-MM-DD" value={leg.depart_date} onChangeText={(v) => setLeg(i, { depart_date: v })} />
            <TextInput style={styles.input} placeholder="পরিবহন ভাড়া (পয়সা)" keyboardType="numeric" value={String(leg.transport_price_paisa)} onChangeText={(v) => setLeg(i, { transport_price_paisa: Number(v) || 0 })} />
            <TextInput style={styles.input} placeholder="হোটেল / রাত (পয়সা)" keyboardType="numeric" value={String(leg.hotel_price_paisa_per_night)} onChangeText={(v) => setLeg(i, { hotel_price_paisa_per_night: Number(v) || 0 })} />
            <TextInput style={styles.input} placeholder="রাতের সংখ্যা" keyboardType="numeric" value={String(leg.nights)} onChangeText={(v) => setLeg(i, { nights: Number(v) || 0 })} />
          </View>
        ))}
        <TouchableOpacity style={styles.addButton} onPress={() => setLegs((prev) => [...prev, emptyLeg(prev.length + 1)])}>
          <Text style={styles.addButtonText}>+ আরেকটি লেগ যোগ করুন</Text>
        </TouchableOpacity>
        <TouchableOpacity style={styles.button} onPress={create} disabled={loading}>
          {loading ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>ভ্রমণপথ সংরক্ষণ করুন</Text>}
        </TouchableOpacity>
        {error ? <Text style={styles.error}>{error}</Text> : null}

        <Text style={styles.sectionTitle}>আমার ভ্রমণপথ</Text>
        <FlatList
          data={trips}
          scrollEnabled={false}
          keyExtractor={(t) => t.id}
          renderItem={({ item }) => (
            <View style={styles.tripCard}>
              <Text style={styles.tripTitle}>{item.title}</Text>
              <Text style={styles.row}>মোট: ৳{(item.total_price_paisa / 100).toLocaleString("en-IN")} • সংস্করণ v{item.version_no} • {item.status}</Text>
              {item.legs.map((leg) => (
                <Text key={leg.seq} style={styles.row}>
                  {leg.seq}. {leg.origin} → {leg.destination} ({leg.depart_date})
                </Text>
              ))}
            </View>
          )}
          ListEmptyComponent={<Text style={styles.row}>এখনো কোনো ভ্রমণপথ নেই।</Text>}
        />
      </ScrollView>
    </SafeAreaView>
  );
};

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: "#fff" },
  container: { padding: 16 },
  title: { fontSize: 22, fontWeight: "700", color: "#111" },
  label: { fontSize: 13, fontWeight: "600", color: "#333", marginTop: 12 },
  input: { borderWidth: 1, borderColor: "#ddd", borderRadius: 8, padding: 10, marginTop: 6, fontSize: 15 },
  legCard: { borderWidth: 1, borderColor: "#e3e3e3", borderRadius: 12, padding: 12, marginTop: 12 },
  legTitle: { fontSize: 15, fontWeight: "700" },
  addButton: { padding: 10, alignItems: "center", marginTop: 10 },
  addButtonText: { color: "#0b5fff", fontWeight: "700" },
  button: { backgroundColor: "#0b5fff", borderRadius: 8, padding: 12, alignItems: "center", marginTop: 8 },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  error: { color: "#b00020", marginTop: 10 },
  sectionTitle: { fontSize: 17, fontWeight: "700", marginTop: 20, marginBottom: 8 },
  tripCard: { borderWidth: 1, borderColor: "#e3e3e3", borderRadius: 12, padding: 12, marginBottom: 10 },
  tripTitle: { fontSize: 15, fontWeight: "700" },
  row: { fontSize: 13, color: "#444", marginTop: 4 },
});
