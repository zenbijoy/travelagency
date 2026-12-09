/**
 * MultiCityPlannerScreen — Feature 2.
 * Build an ordered multi-city chain (each leg starts where the previous
 * one ended), see the integer-paisa total, and open the version history.
 * Distinct from TripPlannerScreen (single-trip planner) and GroupTripScreen.
 */
import React, { useCallback, useEffect, useState, useMemo } from "react";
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
import { useTheme, type ThemeColors } from "../context/ThemeContext";
import { useTranslation } from "react-i18next";
import { SPACING, RADII, spacing, touchTargets } from "../theme/spacing";
import { TYPE_SCALE } from "../theme/typography";
import { multiCityService, MultiCityLeg, MultiCityTrip } from "../services/multiCityService";
import { formatPaisaBDT } from "../services/priceWatchService";

const emptyLeg = (seq: number): MultiCityLeg => ({
  seq,
  origin: "",
  destination: "",
  depart_date: "",
  transport_type: "flight",
  transport_price_paisa: 0,
  hotel_price_paisa_per_night: 0,
  nights: 0,
});

export const MultiCityPlannerScreen: React.FC = () => {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [title, setTitle] = useState("");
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
      await multiCityService.createTrip(title.trim() || t("tripTools.multiCity.defaultTitle"), parsed);
      await refresh();
    } catch {
      setError(t("tripTools.multiCity.createError"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <ScrollView contentContainerStyle={styles.container}>
        <Text style={styles.title}>{t("tripTools.multiCity.title")}</Text>
        <Text style={styles.label}>{t("tripTools.multiCity.nameLabel")}</Text>
        <TextInput style={styles.input} value={title} onChangeText={setTitle} placeholder={t("tripTools.multiCity.namePlaceholder")} accessibilityLabel={t("tripTools.multiCity.nameLabel")} />
        {legs.map((leg, i) => (
          <View key={leg.seq} style={styles.legCard}>
            <Text style={styles.legTitle}>{t("tripTools.multiCity.legTitle", { seq: leg.seq })}</Text>
            <TextInput style={styles.input} placeholder={t("tripTools.multiCity.originPlaceholder")} value={leg.origin} onChangeText={(v) => setLeg(i, { origin: v })} />
            <TextInput style={styles.input} placeholder={t("tripTools.multiCity.destinationPlaceholder")} value={leg.destination} onChangeText={(v) => setLeg(i, { destination: v })} />
            <TextInput style={styles.input} placeholder={t("tripTools.multiCity.datePlaceholder")} value={leg.depart_date} onChangeText={(v) => setLeg(i, { depart_date: v })} />
            <TextInput style={styles.input} placeholder={t("tripTools.multiCity.transportPlaceholder")} keyboardType="numeric" value={String(leg.transport_price_paisa)} onChangeText={(v) => setLeg(i, { transport_price_paisa: Number(v) || 0 })} />
            <TextInput style={styles.input} placeholder={t("tripTools.multiCity.hotelPlaceholder")} keyboardType="numeric" value={String(leg.hotel_price_paisa_per_night)} onChangeText={(v) => setLeg(i, { hotel_price_paisa_per_night: Number(v) || 0 })} />
            <TextInput style={styles.input} placeholder={t("tripTools.multiCity.nightsPlaceholder")} keyboardType="numeric" value={String(leg.nights)} onChangeText={(v) => setLeg(i, { nights: Number(v) || 0 })} />
          </View>
        ))}
        <TouchableOpacity style={styles.addButton} onPress={() => setLegs((prev) => [...prev, emptyLeg(prev.length + 1)])} accessibilityRole="button" accessibilityLabel={t("tripTools.multiCity.addLeg")}>
          <Text style={styles.addButtonText}>{t("tripTools.multiCity.addLeg")}</Text>
        </TouchableOpacity>
        <TouchableOpacity style={[styles.button, loading && styles.buttonDisabled]} onPress={create} disabled={loading} accessibilityRole="button" accessibilityLabel={t("tripTools.multiCity.save")} accessibilityState={{ disabled: loading }}>
          {loading ? <ActivityIndicator color={colors.primaryForeground} /> : <Text style={styles.buttonText}>{t("tripTools.multiCity.save")}</Text>}
        </TouchableOpacity>
        {error ? <Text style={styles.error} accessibilityLiveRegion="polite">{error}</Text> : null}

        <Text style={styles.sectionTitle}>{t("tripTools.multiCity.myTrips")}</Text>
        <FlatList
          data={trips}
          scrollEnabled={false}
          keyExtractor={(t) => t.id}
          renderItem={({ item }) => (
            <View style={styles.tripCard}>
              <Text style={styles.tripTitle}>{item.title}</Text>
              <Text style={styles.row}>{t("tripTools.multiCity.total", { total: formatPaisaBDT(item.total_price_paisa), version: item.version_no, status: t(`tripTools.multiCity.status_${item.status}`, { defaultValue: item.status }) })}</Text>
              {item.legs.map((leg) => (
                <Text key={leg.seq} style={styles.row}>
                  {leg.seq}. {leg.origin} → {leg.destination} ({leg.depart_date})
                </Text>
              ))}
            </View>
          )}
          ListEmptyComponent={<Text style={styles.row}>{t("tripTools.multiCity.empty")}</Text>}
        />
      </ScrollView>
    </SafeAreaView>
  );
};

const createStyles = (colors: ThemeColors) => StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.background },
  container: { padding: SPACING.base },
  title: { fontSize: TYPE_SCALE["2xl"], fontWeight: "700", color: colors.text },
  label: { fontSize: TYPE_SCALE.caption, fontWeight: "600", color: colors.text, marginTop: SPACING.md },
  input: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.sm, padding: spacing[2.5], marginTop: spacing[1.5], fontSize: TYPE_SCALE.sm },
  legCard: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.md, padding: SPACING.md, marginTop: SPACING.md },
  legTitle: { fontSize: TYPE_SCALE.sm, fontWeight: "700" },
  addButton: { padding: spacing[2.5], alignItems: "center", minHeight: touchTargets.min, justifyContent: "center", marginTop: spacing[2.5] },
  addButtonText: { color: colors.primary, fontWeight: "700" },
  button: { backgroundColor: colors.primary, minHeight: touchTargets.min, justifyContent: "center", borderRadius: RADII.sm, padding: SPACING.md, alignItems: "center", marginTop: SPACING.sm },
  buttonText: { color: colors.primaryForeground, fontWeight: "700", fontSize: TYPE_SCALE.sm },
  error: { color: colors.danger, marginTop: spacing[2.5] },
  sectionTitle: { fontSize: TYPE_SCALE.lg, fontWeight: "700", marginTop: SPACING.lg, marginBottom: SPACING.sm },
  tripCard: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.md, padding: SPACING.md, marginBottom: spacing[2.5] },
  tripTitle: { fontSize: TYPE_SCALE.sm, fontWeight: "700" },
  row: { fontSize: TYPE_SCALE.caption, color: colors.textSecondary, marginTop: SPACING.xs },
  buttonDisabled: { opacity: 0.6 },
  actionButton: { minHeight: touchTargets.min, justifyContent: "center", paddingHorizontal: SPACING.xs },
});
