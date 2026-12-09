/**
 * OfflineModeScreen — Feature 4.
 * Sync/version view for the encrypted offline vault: manifest version,
 * local encrypted save, push changes, and conflict handling. The vault
 * itself (tickets / itinerary / hotel / emergency contacts) is encrypted
 * on-device; this screen never shows live booking as possible offline.
 * Distinct from OfflineSurvivalScreen (off-grid survival tools).
 */
import React, { useState, useMemo } from "react";
import {
  ActivityIndicator,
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
import { offlineSyncService, OfflineManifest } from "../services/offlineSyncService";

export const OfflineModeScreen: React.FC = () => {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [deviceId, setDeviceId] = useState("");
  const [manifest, setManifest] = useState<OfflineManifest | null>(null);
  const [entityId, setEntityId] = useState("");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const loadManifest = async () => {
    if (!deviceId.trim()) {
      setMessage(t("tripTools.common.fillAllFields"));
      return;
    }
    setLoading(true);
    try {
      setManifest(await offlineSyncService.getManifest(deviceId.trim()));
      setMessage(null);
    } catch {
      setMessage(t("tripTools.offline.manifestError"));
    } finally {
      setLoading(false);
    }
  };

  const saveAndSyncTicket = async () => {
    if (!deviceId.trim() || !entityId.trim()) {
      setMessage(t("tripTools.common.fillAllFields"));
      return;
    }
    setLoading(true);
    try {
      // 1) Encrypted local save (AES, key in SecureStore).
      await offlineSyncService.saveLocal("ticket", entityId.trim(), {
        pnr: entityId.trim(),
        note: t("tripTools.offline.subtitle"),
      });
      // 2) Queue the change against the server manifest version.
      const current = manifest ?? (await offlineSyncService.getManifest(deviceId.trim()));
      const result: any = await offlineSyncService.pushChanges(deviceId.trim(), [
        {
          entity_type: "ticket",
          entity_id: entityId.trim(),
          operation: "upsert",
          payload: { stored_locally_encrypted: true },
          client_version: current.version,
        },
      ]);
      setManifest(result.manifest);
      setMessage(
        result.conflicted?.length > 0
          ? t("tripTools.offline.conflict")
          : t("tripTools.offline.synced", { version: result.manifest.version }),
      );
    } catch {
      setMessage(t("tripTools.offline.syncFailed"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.title}>{t("tripTools.offline.title")}</Text>
        <Text style={styles.subtitle}>
          {t("tripTools.offline.subtitle")}
        </Text>
        <Text style={styles.label}>{t("tripTools.offline.deviceLabel")}</Text>
        <TextInput style={styles.input} value={deviceId} onChangeText={setDeviceId} placeholder={t("tripTools.offline.devicePlaceholder")} accessibilityLabel={t("tripTools.offline.deviceLabel")} />
        <TouchableOpacity style={styles.secondaryButton} onPress={loadManifest} disabled={loading} accessibilityRole="button" accessibilityLabel={t("tripTools.offline.viewManifest")} accessibilityState={{ disabled: loading }}>
          <Text style={styles.secondaryText}>{t("tripTools.offline.viewManifest")}</Text>
        </TouchableOpacity>
        {manifest ? (
          <View style={styles.card}>
            <Text style={styles.row}>{t("tripTools.offline.device", { id: manifest.device_id })}</Text>
            <Text style={styles.row}>{t("tripTools.offline.serverVersion", { version: manifest.version })}</Text>
            <Text style={styles.row}>{t("tripTools.offline.updated", { date: new Date(manifest.updated_at).toLocaleString() })}</Text>
          </View>
        ) : null}
        <Text style={styles.label}>{t("tripTools.offline.ticketLabel")}</Text>
        <TextInput style={styles.input} value={entityId} onChangeText={setEntityId} placeholder={t("tripTools.offline.ticketPlaceholder")} accessibilityLabel={t("tripTools.offline.ticketLabel")} />
        <TouchableOpacity style={[styles.button, loading && styles.buttonDisabled]} onPress={saveAndSyncTicket} disabled={loading} accessibilityRole="button" accessibilityLabel={t("tripTools.offline.saveSync")} accessibilityState={{ disabled: loading }}>
          {loading ? <ActivityIndicator color={colors.primaryForeground} /> : <Text style={styles.buttonText}>{t("tripTools.offline.saveSync")}</Text>}
        </TouchableOpacity>
        {message ? <Text style={styles.message} accessibilityLiveRegion="polite">{message}</Text> : null}
      </View>
    </SafeAreaView>
  );
};

const createStyles = (colors: ThemeColors) => StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.background },
  container: { flex: 1, padding: SPACING.base },
  title: { fontSize: TYPE_SCALE["2xl"], fontWeight: "700", color: colors.text },
  subtitle: { fontSize: TYPE_SCALE.caption, color: colors.textSecondary, marginTop: SPACING.xs },
  label: { fontSize: TYPE_SCALE.caption, fontWeight: "600", color: colors.text, marginTop: SPACING.md },
  input: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.sm, padding: spacing[2.5], marginTop: SPACING.xs, fontSize: TYPE_SCALE.sm },
  button: { backgroundColor: colors.primary, minHeight: touchTargets.min, justifyContent: "center", borderRadius: RADII.sm, padding: SPACING.md, alignItems: "center", marginTop: spacing[3.5] },
  buttonText: { color: colors.primaryForeground, fontWeight: "700", fontSize: TYPE_SCALE.sm },
  secondaryButton: { padding: spacing[2.5], alignItems: "center", minHeight: touchTargets.min, justifyContent: "center", marginTop: SPACING.sm },
  secondaryText: { color: colors.primary, fontWeight: "700" },
  card: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.md, padding: SPACING.md, marginTop: SPACING.md },
  row: { fontSize: TYPE_SCALE.caption, color: colors.textSecondary, marginTop: SPACING.xs },
  message: { marginTop: SPACING.md, fontSize: TYPE_SCALE.caption, color: colors.text },
  buttonDisabled: { opacity: 0.6 },
  actionButton: { minHeight: touchTargets.min, justifyContent: "center", paddingHorizontal: SPACING.xs },
});
