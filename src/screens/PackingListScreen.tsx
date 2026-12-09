/**
 * PackingListScreen — Feature 7.
 * Weather-based packing list. The source is always labelled: "forecast"
 * when a live forecast was used, "climate" when the monthly baseline was
 * used. When a forecast is requested but no provider is configured, the
 * screen says so and still returns the climate-based list.
 */
import React, { useState, useMemo } from "react";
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
import { Ionicons } from "@expo/vector-icons";
import { packingListService, PackingList } from "../services/packingListService";

export const PackingListScreen: React.FC = () => {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [destination, setDestination] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [useForecast, setUseForecast] = useState(false);
  const [list, setList] = useState<PackingList | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const generate = async () => {
    if (!destination.trim() || !startDate.trim() || !endDate.trim()) {
      setError(t("tripTools.common.fillAllFields"));
      return;
    }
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
      setError(t("tripTools.packing.generateError"));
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
        <Text style={styles.title}>{t("tripTools.packing.title")}</Text>
        <Text style={styles.label}>{t("tripTools.packing.destinationLabel")}</Text>
        <TextInput style={styles.input} value={destination} onChangeText={setDestination} placeholder={t("tripTools.packing.destinationPlaceholder")} accessibilityLabel={t("tripTools.packing.destinationLabel")} />
        <Text style={styles.label}>{t("tripTools.packing.startLabel")}</Text>
        <TextInput style={styles.input} value={startDate} onChangeText={setStartDate} placeholder={t("tripTools.packing.startPlaceholder")} accessibilityLabel={t("tripTools.packing.startLabel")} />
        <Text style={styles.label}>{t("tripTools.packing.endLabel")}</Text>
        <TextInput style={styles.input} value={endDate} onChangeText={setEndDate} placeholder={t("tripTools.packing.endPlaceholder")} accessibilityLabel={t("tripTools.packing.endLabel")} />
        <TouchableOpacity style={styles.toggle} onPress={() => setUseForecast((v) => !v)} accessibilityRole="checkbox" accessibilityState={{ checked: useForecast }} accessibilityLabel={t("tripTools.packing.useForecast")}>
          <Ionicons name={useForecast ? "checkbox" : "square-outline"} size={20} color={colors.primary} />
          <Text style={styles.toggleText}>{t("tripTools.packing.useForecast")}</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[styles.button, loading && styles.buttonDisabled]} onPress={generate} disabled={loading} accessibilityRole="button" accessibilityLabel={t("tripTools.packing.generate")} accessibilityState={{ disabled: loading }}>
          {loading ? <ActivityIndicator color={colors.primaryForeground} /> : <Text style={styles.buttonText}>{t("tripTools.packing.generate")}</Text>}
        </TouchableOpacity>
        {error ? <Text style={styles.error} accessibilityLiveRegion="polite">{error}</Text> : null}
        {list ? (
          <View style={[styles.banner, list.source_kind === "forecast" ? styles.bannerOk : styles.bannerClimate]}>
            <Text style={styles.bannerText}>
              {t("tripTools.packing.sourceLabel")} {list.source_kind === "forecast" ? t("tripTools.packing.sourceForecast") : t("tripTools.packing.sourceClimate")}
              {list.forecast_status === "blocked_no_provider" ? t("tripTools.packing.blockedNote") : ""}
            </Text>
          </View>
        ) : null}
        <FlatList
          data={list?.items ?? []}
          keyExtractor={(i) => i.id}
          style={styles.list}
          renderItem={({ item }) => (
            <TouchableOpacity style={styles.itemRow} onPress={() => toggle(item.id, item.checked)} accessibilityRole="checkbox" accessibilityState={{ checked: item.checked }} accessibilityLabel={item.name}>
              <Ionicons name={item.checked ? "checkmark-circle" : "ellipse-outline"} size={22} color={item.checked ? colors.success : colors.textMuted} />
              <View style={styles.itemText}>
                <Text style={[styles.itemName, item.checked && styles.itemChecked]}>{item.name}</Text>
                {item.reason ? <Text style={styles.itemReason}>{item.reason}</Text> : null}
              </View>
            </TouchableOpacity>
          )}
          ListEmptyComponent={<Text style={styles.row}>{t("tripTools.packing.empty")}</Text>}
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
  input: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.sm, padding: spacing[2.5], marginTop: SPACING.xs, fontSize: TYPE_SCALE.sm },
  toggle: { flexDirection: "row", alignItems: "center", gap: SPACING.sm, marginTop: spacing[3.5], minHeight: touchTargets.min },
  toggleText: { flex: 1, fontSize: TYPE_SCALE.caption, color: colors.text },
  button: { backgroundColor: colors.primary, minHeight: touchTargets.min, justifyContent: "center", borderRadius: RADII.sm, padding: SPACING.md, alignItems: "center", marginTop: spacing[3.5] },
  buttonText: { color: colors.primaryForeground, fontWeight: "700", fontSize: TYPE_SCALE.sm },
  error: { color: colors.danger, marginTop: spacing[2.5] },
  banner: { borderRadius: RADII.sm, padding: spacing[2.5], marginTop: SPACING.md },
  bannerOk: { backgroundColor: colors.successLight },
  bannerClimate: { backgroundColor: colors.warningLight },
  bannerText: { fontSize: TYPE_SCALE.micro, color: colors.text },
  list: { marginTop: SPACING.md },
  itemRow: { flexDirection: "row", gap: spacing[2.5], alignItems: "center", borderBottomWidth: 1, borderBottomColor: colors.border, paddingVertical: spacing[2.5], minHeight: touchTargets.min },
  itemText: { flex: 1 },
  itemName: { fontSize: TYPE_SCALE.sm, color: colors.text },
  itemChecked: { textDecorationLine: "line-through", color: colors.textMuted },
  itemReason: { fontSize: TYPE_SCALE.micro, color: colors.textSecondary, marginTop: 2 },
  row: { fontSize: TYPE_SCALE.caption, color: colors.textSecondary, marginTop: SPACING.xs },
  buttonDisabled: { opacity: 0.6 },
  actionButton: { minHeight: touchTargets.min, justifyContent: "center", paddingHorizontal: SPACING.xs },
});
