/**
 * TripExpensesScreen — Feature 6.
 * Multi-currency trip expenses with a frozen FX rate per expense and
 * member splits + settlement. All amounts are integer minor units;
 * the summary total never changes when the exchange rate moves later.
 */
import React, { useCallback, useState } from "react";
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
import { formatPaisaBDT, tripExpenseService, TripExpense, TripSummary } from "../services/tripExpenseService";

export const TripExpensesScreen: React.FC = () => {
  const [tripRef, setTripRef] = useState("TRIP-1");
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState("BDT");
  const [category, setCategory] = useState("food");
  const [paidBy, setPaidBy] = useState("me");
  const [expenses, setExpenses] = useState<TripExpense[]>([]);
  const [summary, setSummary] = useState<TripSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const refresh = useCallback(async (ref: string) => {
    try {
      setExpenses(await tripExpenseService.listExpenses(ref));
      setSummary(await tripExpenseService.getSummary(ref));
    } catch {
      // offline: keep current view
    }
  }, []);

  const addExpense = async () => {
    const minor = Math.round(parseFloat(amount || "0") * 100);
    if (!minor || minor <= 0) {
      setMessage("সঠিক পরিমাণ লিখুন।");
      return;
    }
    setLoading(true);
    try {
      await tripExpenseService.createExpense({
        trip_ref: tripRef.trim(),
        category,
        amount_minor: minor,
        currency: currency.trim().toUpperCase(),
        paid_by: paidBy.trim() || "me",
        spent_on: new Date().toISOString().slice(0, 10),
      });
      setAmount("");
      await refresh(tripRef.trim());
      setMessage("খরচ যোগ হয়েছে — এই খরচের রেট এখন থেকে স্থির (frozen)।");
    } catch {
      setMessage("খরচ যোগ হয়নি। বিদেশি মুদ্রা হলে আগে রেট সংরক্ষণ করুন।");
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.title}>মুদ্রা ও খরচ</Text>
        <Text style={styles.label}>ট্রিপ কোড</Text>
        <TextInput style={styles.input} value={tripRef} onChangeText={setTripRef} />
        <TouchableOpacity style={styles.secondaryButton} onPress={() => refresh(tripRef.trim())}>
          <Text style={styles.secondaryText}>খরচ ও হিসাব দেখুন</Text>
        </TouchableOpacity>
        {summary ? (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>মোট: {formatPaisaBDT(summary.total_bdt_paisa)}</Text>
            <Text style={styles.row}>{summary.expense_count}টি খরচ • সদস্য: {summary.members.join(", ") || "—"}</Text>
            {summary.settlements.map((s) => (
              <Text key={s.id} style={styles.row}>
                {s.from_member} → {s.to_member}: {formatPaisaBDT(s.amount_bdt_paisa)} ({s.status})
              </Text>
            ))}
          </View>
        ) : null}
        <Text style={styles.label}>পরিমাণ (মুদ্রার মূল এককে, যেমন ১০০.২৫)</Text>
        <TextInput style={styles.input} value={amount} onChangeText={setAmount} keyboardType="numeric" />
        <TextInput style={styles.input} value={currency} onChangeText={setCurrency} autoCapitalize="characters" placeholder="মুদ্রা (BDT / USD)" />
        <TextInput style={styles.input} value={category} onChangeText={setCategory} placeholder="খাত (food / stay / transport / activity / other)" />
        <TextInput style={styles.input} value={paidBy} onChangeText={setPaidBy} placeholder="কে দিয়েছে" />
        <TouchableOpacity style={styles.button} onPress={addExpense} disabled={loading}>
          {loading ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>খরচ যোগ করুন</Text>}
        </TouchableOpacity>
        {message ? <Text style={styles.message}>{message}</Text> : null}
        <FlatList
          data={expenses}
          keyExtractor={(e) => e.id}
          style={styles.list}
          renderItem={({ item }) => (
            <View style={styles.expenseRow}>
              <Text style={styles.row}>{item.category} • {item.currency} {(item.amount_minor / 100).toFixed(2)}</Text>
              <Text style={styles.row}>= {formatPaisaBDT(item.amount_bdt_paisa)} (রেট frozen) • {item.paid_by}</Text>
            </View>
          )}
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
  input: { borderWidth: 1, borderColor: "#ddd", borderRadius: 8, padding: 10, marginTop: 6, fontSize: 15 },
  button: { backgroundColor: "#0b5fff", borderRadius: 8, padding: 12, alignItems: "center", marginTop: 14 },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  secondaryButton: { padding: 10, alignItems: "center", marginTop: 8 },
  secondaryText: { color: "#0b5fff", fontWeight: "700" },
  card: { borderWidth: 1, borderColor: "#e3e3e3", borderRadius: 12, padding: 12, marginTop: 10 },
  cardTitle: { fontSize: 16, fontWeight: "700" },
  row: { fontSize: 13, color: "#444", marginTop: 4 },
  message: { marginTop: 10, fontSize: 13, color: "#333" },
  list: { marginTop: 12 },
  expenseRow: { borderBottomWidth: 1, borderBottomColor: "#eee", paddingVertical: 8 },
});
