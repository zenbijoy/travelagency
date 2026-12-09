/**
 * TripExpensesScreen — Feature 6.
 * Multi-currency trip expenses with a frozen FX rate per expense and
 * member splits + settlement. All amounts are integer minor units;
 * the summary total never changes when the exchange rate moves later.
 */
import React, { useCallback, useState, useMemo } from "react";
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
import { useTheme, type ThemeColors } from "../context/ThemeContext";
import { useTranslation } from "react-i18next";
import { SPACING, RADII, spacing, touchTargets } from "../theme/spacing";
import { TYPE_SCALE } from "../theme/typography";
import { formatPaisaBDT, tripExpenseService, TripExpense, TripSummary } from "../services/tripExpenseService";

export const TripExpensesScreen: React.FC = () => {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [tripRef, setTripRef] = useState("");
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
    if (!tripRef.trim()) {
      setMessage(t("tripTools.common.fillAllFields"));
      return;
    }
    const minor = Math.round(parseFloat(amount || "0") * 100);
    if (!minor || minor <= 0) {
      setMessage(t("tripTools.expenses.invalidAmount"));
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
      setMessage(t("tripTools.expenses.added"));
    } catch {
      setMessage(t("tripTools.expenses.addFailed"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.title}>{t("tripTools.expenses.title")}</Text>
        <Text style={styles.label}>{t("tripTools.expenses.tripLabel")}</Text>
        <TextInput style={styles.input} value={tripRef} onChangeText={setTripRef} placeholder={t("tripTools.expenses.tripPlaceholder")} accessibilityLabel={t("tripTools.expenses.tripLabel")} />
        <TouchableOpacity style={styles.secondaryButton} onPress={() => refresh(tripRef.trim())} accessibilityRole="button" accessibilityLabel={t("tripTools.expenses.view")}>
          <Text style={styles.secondaryText}>{t("tripTools.expenses.view")}</Text>
        </TouchableOpacity>
        {summary ? (
          <View style={styles.card}>
            <Text style={styles.cardTitle}>{t("tripTools.expenses.total", { total: formatPaisaBDT(summary.total_bdt_paisa) })}</Text>
            <Text style={styles.row}>{t("tripTools.expenses.countMembers", { count: summary.expense_count, members: summary.members.join(", ") || "—" })}</Text>
            {summary.settlements.map((s) => (
              <Text key={s.id} style={styles.row}>
                {s.from_member} → {s.to_member}: {formatPaisaBDT(s.amount_bdt_paisa)} ({t(`tripTools.expenses.status_${s.status}`, { defaultValue: s.status })})
              </Text>
            ))}
          </View>
        ) : null}
        <Text style={styles.label}>{t("tripTools.expenses.amountLabel")}</Text>
        <TextInput style={styles.input} value={amount} onChangeText={setAmount} keyboardType="numeric" accessibilityLabel={t("tripTools.expenses.amountLabel")} />
        <TextInput style={styles.input} value={currency} onChangeText={setCurrency} autoCapitalize="characters" placeholder={t("tripTools.expenses.currencyPlaceholder")} accessibilityLabel={t("tripTools.expenses.currencyPlaceholder")} />
        <TextInput style={styles.input} value={category} onChangeText={setCategory} placeholder={t("tripTools.expenses.categoryPlaceholder")} accessibilityLabel={t("tripTools.expenses.categoryPlaceholder")} />
        <TextInput style={styles.input} value={paidBy} onChangeText={setPaidBy} placeholder={t("tripTools.expenses.paidByPlaceholder")} accessibilityLabel={t("tripTools.expenses.paidByPlaceholder")} />
        <TouchableOpacity style={[styles.button, loading && styles.buttonDisabled]} onPress={addExpense} disabled={loading} accessibilityRole="button" accessibilityLabel={t("tripTools.expenses.add")} accessibilityState={{ disabled: loading }}>
          {loading ? <ActivityIndicator color={colors.primaryForeground} /> : <Text style={styles.buttonText}>{t("tripTools.expenses.add")}</Text>}
        </TouchableOpacity>
        {message ? <Text style={styles.message} accessibilityLiveRegion="polite">{message}</Text> : null}
        <FlatList
          data={expenses}
          keyExtractor={(e) => e.id}
          style={styles.list}
          renderItem={({ item }) => (
            <View style={styles.expenseRow}>
              <Text style={styles.row}>{t(`tripTools.expenses.category_${item.category}`, { defaultValue: item.category })} • {item.currency} {(item.amount_minor / 100).toFixed(2)}</Text>
              <Text style={styles.row}>= {formatPaisaBDT(item.amount_bdt_paisa)} {t("tripTools.expenses.rateFrozen")} • {item.paid_by}</Text>
            </View>
          )}
        />
      </View>
    </SafeAreaView>
  );
};

const createStyles = (colors: ThemeColors) => StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.background },
  container: { flex: 1, padding: SPACING.base },
  title: { fontSize: TYPE_SCALE["2xl"], fontWeight: "700", color: colors.text },
  label: { fontSize: TYPE_SCALE.caption, fontWeight: "600", color: colors.text, marginTop: SPACING.md },
  input: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.sm, padding: spacing[2.5], marginTop: spacing[1.5], fontSize: TYPE_SCALE.sm },
  button: { backgroundColor: colors.primary, minHeight: touchTargets.min, justifyContent: "center", borderRadius: RADII.sm, padding: SPACING.md, alignItems: "center", marginTop: spacing[3.5] },
  buttonText: { color: colors.primaryForeground, fontWeight: "700", fontSize: TYPE_SCALE.sm },
  secondaryButton: { padding: spacing[2.5], alignItems: "center", minHeight: touchTargets.min, justifyContent: "center", marginTop: SPACING.sm },
  secondaryText: { color: colors.primary, fontWeight: "700" },
  card: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.md, padding: SPACING.md, marginTop: spacing[2.5] },
  cardTitle: { fontSize: TYPE_SCALE.base, fontWeight: "700" },
  row: { fontSize: TYPE_SCALE.caption, color: colors.textSecondary, marginTop: SPACING.xs },
  message: { marginTop: spacing[2.5], fontSize: TYPE_SCALE.caption, color: colors.text },
  list: { marginTop: SPACING.md },
  expenseRow: { borderBottomWidth: 1, borderBottomColor: colors.border, paddingVertical: SPACING.sm, minHeight: touchTargets.min },
  buttonDisabled: { opacity: 0.6 },
  actionButton: { minHeight: touchTargets.min, justifyContent: "center", paddingHorizontal: SPACING.xs },
});
