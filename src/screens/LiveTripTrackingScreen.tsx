/**
 * LiveTripTrackingScreen — Feature 3.
 * Live flight tracking with an honest provider banner: no live provider
 * is configured, so the screen says BLOCKED and only offers the labelled
 * mock feed for testing. Mock events are always marked "মক (পরীক্ষামূলক)".
 * Distinct from LiveScreen (social live streaming) and the bus/train
 * tracking screens.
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
import { liveTripService, LiveTripEvent, ProviderStatus } from "../services/liveTripService";

export const LiveTripTrackingScreen: React.FC = () => {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [status, setStatus] = useState<ProviderStatus | null>(null);
  const [flightNumber, setFlightNumber] = useState("");
  const [departDate, setDepartDate] = useState("");
  const [subscriptionId, setSubscriptionId] = useState<string | null>(null);
  const [events, setEvents] = useState<LiveTripEvent[]>([]);
  const [loading, setLoading] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const checkStatus = async () => {
    const s = await liveTripService.getProviderStatus();
    setStatus(s);
  };

  const subscribeAndPoll = async () => {
    if (!flightNumber.trim() || !departDate.trim()) {
      setNote(t("tripTools.common.fillAllFields"));
      return;
    }
    setLoading(true);
    setNote(null);
    try {
      await checkStatus();
      const sub = await liveTripService.subscribe(flightNumber.trim(), departDate.trim());
      setSubscriptionId(sub.id);
      const poll = await liveTripService.poll(sub.id);
      setNote(
        poll.events_new > 0
          ? t("tripTools.liveTrip.newUpdates", { count: poll.events_new })
          : t("tripTools.liveTrip.noUpdates"),
      );
      setEvents(await liveTripService.listEvents(sub.id));
    } catch {
      setNote(t("tripTools.liveTrip.subscribeFailed"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.title}>{t("tripTools.liveTrip.title")}</Text>
        <TouchableOpacity style={styles.secondaryButton} onPress={checkStatus} accessibilityRole="button" accessibilityLabel={t("tripTools.liveTrip.checkStatus")}>
          <Text style={styles.secondaryText}>{t("tripTools.liveTrip.checkStatus")}</Text>
        </TouchableOpacity>
        {status ? (
          <View style={[styles.banner, status.configured ? styles.bannerOk : styles.bannerBlocked]}>
            <Ionicons name={status.configured ? "checkmark-circle" : "alert-circle"} size={18} color={status.configured ? colors.success : colors.warning} accessibilityLabel={status.configured ? t("tripTools.liveTrip.providerLive") : t("tripTools.liveTrip.providerBlocked", { reason: status.reason })} />
            <Text style={styles.bannerText}>
              {status.configured ? t("tripTools.liveTrip.providerLive") : t("tripTools.liveTrip.providerBlocked", { reason: status.reason })}
            </Text>
          </View>
        ) : null}

        <Text style={styles.label}>{t("tripTools.liveTrip.flightLabel")}</Text>
        <TextInput style={styles.input} value={flightNumber} onChangeText={setFlightNumber} autoCapitalize="characters" placeholder={t("tripTools.liveTrip.flightPlaceholder")} accessibilityLabel={t("tripTools.liveTrip.flightLabel")} />
        <Text style={styles.label}>{t("tripTools.liveTrip.dateLabel")}</Text>
        <TextInput style={styles.input} value={departDate} onChangeText={setDepartDate} placeholder={t("tripTools.liveTrip.datePlaceholder")} accessibilityLabel={t("tripTools.liveTrip.dateLabel")} />
        <TouchableOpacity style={[styles.button, loading && styles.buttonDisabled]} onPress={subscribeAndPoll} disabled={loading} accessibilityRole="button" accessibilityLabel={t("tripTools.liveTrip.subscribe")} accessibilityState={{ disabled: loading }}>
          {loading ? <ActivityIndicator color={colors.primaryForeground} /> : <Text style={styles.buttonText}>{t("tripTools.liveTrip.subscribe")}</Text>}
        </TouchableOpacity>
        {note ? <Text style={styles.note} accessibilityLiveRegion="polite">{note}</Text> : null}
        {subscriptionId ? <Text style={styles.row}>{t("tripTools.liveTrip.subscription", { id: subscriptionId })}</Text> : null}

        <FlatList
          data={events}
          keyExtractor={(e) => e.id}
          style={styles.list}
          renderItem={({ item }) => (
            <View style={styles.eventCard}>
              <Text style={styles.eventTitle}>{item.event_type}</Text>
              <Text style={styles.row}>{new Date(item.occurred_at).toLocaleString()}</Text>
              <Text style={styles.mockTag}>{t("tripTools.liveTrip.mockTag")}</Text>
            </View>
          )}
          ListEmptyComponent={<Text style={styles.row}>{t("tripTools.liveTrip.empty")}</Text>}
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
  button: { backgroundColor: colors.primary, minHeight: touchTargets.min, justifyContent: "center", borderRadius: RADII.sm, padding: SPACING.md, alignItems: "center", marginTop: spacing[3.5] },
  buttonText: { color: colors.primaryForeground, fontWeight: "700", fontSize: TYPE_SCALE.sm },
  secondaryButton: { padding: spacing[2.5], alignItems: "center", minHeight: touchTargets.min, justifyContent: "center", marginTop: SPACING.sm },
  secondaryText: { color: colors.primary, fontWeight: "700" },
  banner: { flexDirection: "row", gap: SPACING.sm, borderRadius: RADII.sm, padding: spacing[2.5], marginTop: SPACING.md },
  bannerBlocked: { backgroundColor: colors.warningLight },
  bannerOk: { backgroundColor: colors.successLight },
  bannerText: { flex: 1, fontSize: TYPE_SCALE.micro, color: colors.text },
  note: { marginTop: spacing[2.5], fontSize: TYPE_SCALE.caption, color: colors.text },
  row: { fontSize: TYPE_SCALE.caption, color: colors.textSecondary, marginTop: SPACING.xs },
  list: { marginTop: SPACING.md },
  eventCard: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.md, padding: SPACING.md, marginBottom: spacing[2.5] },
  eventTitle: { fontSize: TYPE_SCALE.sm, fontWeight: "700" },
  mockTag: { fontSize: TYPE_SCALE.micro, color: colors.warning, marginTop: SPACING.xs },
  buttonDisabled: { opacity: 0.6 },
  actionButton: { minHeight: touchTargets.min, justifyContent: "center", paddingHorizontal: SPACING.xs },
});
