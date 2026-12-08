/**
 * LiveTripTrackingScreen — Feature 3.
 * Live flight tracking with an honest provider banner: no live provider
 * is configured, so the screen says BLOCKED and only offers the labelled
 * mock feed for testing. Mock events are always marked "মক (পরীক্ষামূলক)".
 * Distinct from LiveScreen (social live streaming) and the bus/train
 * tracking screens.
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
import { liveTripService, LiveTripEvent, ProviderStatus } from "../services/liveTripService";

export const LiveTripTrackingScreen: React.FC = () => {
  const [status, setStatus] = useState<ProviderStatus | null>(null);
  const [flightNumber, setFlightNumber] = useState("BG101");
  const [departDate, setDepartDate] = useState("2026-12-20");
  const [subscriptionId, setSubscriptionId] = useState<string | null>(null);
  const [events, setEvents] = useState<LiveTripEvent[]>([]);
  const [loading, setLoading] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const checkStatus = async () => {
    const s = await liveTripService.getProviderStatus();
    setStatus(s);
  };

  const subscribeAndPoll = async () => {
    setLoading(true);
    setNote(null);
    try {
      await checkStatus();
      const sub = await liveTripService.subscribe(flightNumber.trim(), departDate.trim());
      setSubscriptionId(sub.id);
      const poll = await liveTripService.poll(sub.id);
      setNote(
        poll.events_new > 0
          ? `${poll.events_new}টি নতুন আপডেট পাওয়া গেছে (মক ডেটা)।`
          : "নতুন কোনো আপডেট নেই (আগের ইভেন্ট ডুপ্লিকেট হিসেবে বাদ গেছে)।",
      );
      setEvents(await liveTripService.listEvents(sub.id));
    } catch {
      setNote("সাবস্ক্রিপশন করা যায়নি। লাইভ প্রোভাইডার কনফিগার করা নেই।");
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.title}>লাইভ ট্রিপ ট্র্যাকিং</Text>
        <TouchableOpacity style={styles.secondaryButton} onPress={checkStatus}>
          <Text style={styles.secondaryText}>প্রোভাইডার স্ট্যাটাস যাচাই করুন</Text>
        </TouchableOpacity>
        {status ? (
          <View style={[styles.banner, status.configured ? styles.bannerOk : styles.bannerBlocked]}>
            <Ionicons name={status.configured ? "checkmark-circle" : "alert-circle"} size={18} color={status.configured ? "#1b7a3d" : "#8a6d00"} />
            <Text style={styles.bannerText}>
              {status.configured ? "লাইভ প্রোভাইডার যুক্ত আছে।" : `লাইভ প্রোভাইডার: BLOCKED — ${status.reason}`}
            </Text>
          </View>
        ) : null}

        <Text style={styles.label}>ফ্লাইট নম্বর</Text>
        <TextInput style={styles.input} value={flightNumber} onChangeText={setFlightNumber} autoCapitalize="characters" />
        <Text style={styles.label}>যাত্রার তারিখ (YYYY-MM-DD)</Text>
        <TextInput style={styles.input} value={departDate} onChangeText={setDepartDate} />
        <TouchableOpacity style={styles.button} onPress={subscribeAndPoll} disabled={loading}>
          {loading ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>মক ফিডে সাবস্ক্রাইব ও পোল করুন</Text>}
        </TouchableOpacity>
        {note ? <Text style={styles.note}>{note}</Text> : null}
        {subscriptionId ? <Text style={styles.row}>সাবস্ক্রিপশন: {subscriptionId}</Text> : null}

        <FlatList
          data={events}
          keyExtractor={(e) => e.id}
          style={styles.list}
          renderItem={({ item }) => (
            <View style={styles.eventCard}>
              <Text style={styles.eventTitle}>{item.event_type}</Text>
              <Text style={styles.row}>{new Date(item.occurred_at).toLocaleString()}</Text>
              <Text style={styles.mockTag}>মক (পরীক্ষামূলক ডেটা) — আসল গেট/স্ট্যাটাস নয়</Text>
            </View>
          )}
          ListEmptyComponent={<Text style={styles.row}>এখনো কোনো ইভেন্ট নেই।</Text>}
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
  button: { backgroundColor: "#0b5fff", borderRadius: 8, padding: 12, alignItems: "center", marginTop: 14 },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  secondaryButton: { padding: 10, alignItems: "center", marginTop: 8 },
  secondaryText: { color: "#0b5fff", fontWeight: "700" },
  banner: { flexDirection: "row", gap: 8, borderRadius: 8, padding: 10, marginTop: 12 },
  bannerBlocked: { backgroundColor: "#fff8e1" },
  bannerOk: { backgroundColor: "#e6f4ea" },
  bannerText: { flex: 1, fontSize: 12, color: "#333" },
  note: { marginTop: 10, fontSize: 13, color: "#333" },
  row: { fontSize: 13, color: "#444", marginTop: 4 },
  list: { marginTop: 12 },
  eventCard: { borderWidth: 1, borderColor: "#e3e3e3", borderRadius: 12, padding: 12, marginBottom: 10 },
  eventTitle: { fontSize: 15, fontWeight: "700" },
  mockTag: { fontSize: 12, color: "#8a6d00", marginTop: 4 },
});
