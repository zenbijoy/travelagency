/**
 * PriceForecastScreen — Feature 1.
 * Shows the honest fare forecast (moving-average + seasonal baseline) for
 * a route. The disclaimer is always visible: this is an estimate, never
 * a promise that the price will fall or rise. Alert CRUD lives in the
 * existing PriceAlertsScreen; this screen adds forecast + evaluation.
 */
import React, { useState, useMemo } from "react";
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
import { useTheme, type ThemeColors } from "../context/ThemeContext";
import { useTranslation } from "react-i18next";
import { SPACING, RADII, spacing, touchTargets } from "../theme/spacing";
import { TYPE_SCALE } from "../theme/typography";
import { Ionicons } from "@expo/vector-icons";
import { formatPaisaBDT, priceWatchService, PriceForecast } from "../services/priceWatchService";

const VERDICT_LABEL: Record<string, string> = {
  WAIT: "verdict_WAIT",
  STABLE: "verdict_STABLE",
  BUY_NOW: "verdict_BUY_NOW",
  insufficient_data: "verdict_insufficient_data",
};

export const PriceForecastScreen: React.FC = () => {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [travelDate, setTravelDate] = useState("");
  const [currentPrice, setCurrentPrice] = useState("");
  const [forecast, setForecast] = useState<PriceForecast | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    if (!origin.trim() || !destination.trim() || !travelDate.trim() || !currentPrice.trim()) {
      setError(t("tripTools.common.fillAllFields"));
      return;
    }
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
      setError(t("tripTools.priceForecast.loadError"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <ScrollView contentContainerStyle={styles.container}>
        <Text style={styles.title}>{t("tripTools.priceForecast.title")}</Text>
        <Text style={styles.subtitle}>{t("tripTools.priceForecast.subtitle")}</Text>

        <Text style={styles.label}>{t("tripTools.priceForecast.originLabel")}</Text>
        <TextInput style={styles.input} value={origin} onChangeText={setOrigin} autoCapitalize="characters" placeholder={t("tripTools.priceForecast.originPlaceholder")} accessibilityLabel={t("tripTools.priceForecast.originLabel")} />
        <Text style={styles.label}>{t("tripTools.priceForecast.destinationLabel")}</Text>
        <TextInput style={styles.input} value={destination} onChangeText={setDestination} autoCapitalize="characters" placeholder={t("tripTools.priceForecast.destinationPlaceholder")} accessibilityLabel={t("tripTools.priceForecast.destinationLabel")} />
        <Text style={styles.label}>{t("tripTools.priceForecast.dateLabel")}</Text>
        <TextInput style={styles.input} value={travelDate} onChangeText={setTravelDate} placeholder={t("tripTools.priceForecast.datePlaceholder")} accessibilityLabel={t("tripTools.priceForecast.dateLabel")} />
        <Text style={styles.label}>{t("tripTools.priceForecast.priceLabel")}</Text>
        <TextInput style={styles.input} value={currentPrice} onChangeText={setCurrentPrice} keyboardType="numeric" placeholder={t("tripTools.priceForecast.pricePlaceholder")} accessibilityLabel={t("tripTools.priceForecast.priceLabel")} />

        <TouchableOpacity style={[styles.button, loading && styles.buttonDisabled]} onPress={load} disabled={loading} accessibilityRole="button" accessibilityLabel={t("tripTools.priceForecast.cta")} accessibilityState={{ disabled: loading }}>
          {loading ? <ActivityIndicator color={colors.primaryForeground} /> : <Text style={styles.buttonText}>{t("tripTools.priceForecast.cta")}</Text>}
        </TouchableOpacity>
        {error ? <Text style={styles.error} accessibilityLiveRegion="polite">{error}</Text> : null}

        {forecast ? (
          <View style={styles.card}>
            <Text style={styles.verdict}>{t(`tripTools.priceForecast.${VERDICT_LABEL[forecast.verdict]}`)}</Text>
            <Text style={styles.row}>{t("tripTools.priceForecast.currentPrice")} {formatPaisaBDT(forecast.current_price_paisa)}</Text>
            <Text style={styles.row}>{t("tripTools.priceForecast.estimatedPrice")} {formatPaisaBDT(forecast.estimated_price_paisa)}</Text>
            <Text style={styles.row}>
              {t("tripTools.priceForecast.range")} {formatPaisaBDT(forecast.lower_bound_paisa)} – {formatPaisaBDT(forecast.upper_bound_paisa)}
            </Text>
            <Text style={styles.row}>{t("tripTools.priceForecast.movingAverage")} {formatPaisaBDT(forecast.moving_average_paisa)}</Text>
            <Text style={styles.row}>{t("tripTools.priceForecast.seasonalBaseline")} {formatPaisaBDT(forecast.seasonal_baseline_paisa)}</Text>
            <Text style={styles.row}>{t("tripTools.priceForecast.median")} {formatPaisaBDT(forecast.median_price_paisa)}</Text>
            <Text style={styles.row}>{t("tripTools.priceForecast.samples", { count: forecast.samples_used, confidence: t(`tripTools.priceForecast.confidence_${forecast.confidence}`, { defaultValue: forecast.confidence }) })}</Text>
            <View style={styles.disclaimer}>
              <Ionicons name="information-circle-outline" size={16} color={colors.warning} />
              <Text style={styles.disclaimerText}>{forecast.disclaimer}</Text>
            </View>
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
};

const createStyles = (colors: ThemeColors) => StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.background },
  container: { padding: SPACING.base },
  title: { fontSize: TYPE_SCALE["2xl"], fontWeight: "700", color: colors.text },
  subtitle: { fontSize: TYPE_SCALE.caption, color: colors.textSecondary, marginTop: SPACING.xs, marginBottom: SPACING.base },
  label: { fontSize: TYPE_SCALE.caption, fontWeight: "600", color: colors.text, marginTop: spacing[2.5] },
  input: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.sm, padding: spacing[2.5], marginTop: SPACING.xs, fontSize: TYPE_SCALE.sm },
  button: { backgroundColor: colors.primary, minHeight: touchTargets.min, justifyContent: "center", borderRadius: RADII.sm, padding: SPACING.md, alignItems: "center", marginTop: SPACING.base },
  buttonText: { color: colors.primaryForeground, fontWeight: "700", fontSize: TYPE_SCALE.sm },
  error: { color: colors.danger, marginTop: spacing[2.5] },
  card: { marginTop: SPACING.base, borderWidth: 1, borderColor: colors.border, borderRadius: RADII.md, padding: spacing[3.5] },
  verdict: { fontSize: TYPE_SCALE.lg, fontWeight: "700", marginBottom: SPACING.sm },
  row: { fontSize: TYPE_SCALE.sm, color: colors.text, marginTop: SPACING.xs },
  disclaimer: { flexDirection: "row", gap: spacing[1.5], backgroundColor: colors.warningLight, borderRadius: RADII.sm, padding: spacing[2.5], marginTop: SPACING.md },
  disclaimerText: { flex: 1, fontSize: TYPE_SCALE.micro, color: colors.text },
  buttonDisabled: { opacity: 0.6 },
  actionButton: { minHeight: touchTargets.min, justifyContent: "center", paddingHorizontal: SPACING.xs },
});
