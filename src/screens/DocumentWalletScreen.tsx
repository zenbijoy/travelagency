/**
 * DocumentWalletScreen — Feature 5.
 * Metadata-only document wallet: passport / visa / ticket / NID entries,
 * short-lived signed download links, sharing with revoke, and an audit
 * trail. Document numbers are never typed into this screen's metadata
 * and never appear in logs. Distinct from DigitalPassportScreen
 * (gamified travel stamps, not a document store).
 */
import React, { useCallback, useEffect, useState, useMemo } from "react";
import {
  ActivityIndicator,
  Alert,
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
import { SPACING, RADII, spacing, touchTargets, hitSlopPresets } from "../theme/spacing";
import { TYPE_SCALE } from "../theme/typography";
import { documentWalletService, DocumentItem, DocType } from "../services/documentWalletService";

const DOC_TYPE_LABEL: Record<DocType, string> = {
  passport: "type_passport",
  visa: "type_visa",
  ticket: "type_ticket",
  nid: "type_nid",
  other: "type_other",
};

export const DocumentWalletScreen: React.FC = () => {
  const { t } = useTranslation();
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);
  const [items, setItems] = useState<DocumentItem[]>([]);
  const [title, setTitle] = useState("");
  const [docType, setDocType] = useState<DocType>("passport");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setItems(await documentWalletService.listItems());
    } catch {
      // offline: keep current list
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const create = async () => {
    if (!title.trim()) return;
    setLoading(true);
    try {
      await documentWalletService.createItem({ doc_type: docType, title: title.trim() });
      setTitle("");
      await refresh();
      setMessage(t("tripTools.docWallet.saved"));
    } catch {
      setMessage(t("tripTools.docWallet.saveFailed"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.title}>{t("tripTools.docWallet.title")}</Text>
        <Text style={styles.subtitle}>{t("tripTools.docWallet.subtitle")}</Text>
        <Text style={styles.label}>{t("tripTools.docWallet.titleLabel")}</Text>
        <TextInput style={styles.input} value={title} onChangeText={setTitle} placeholder={t("tripTools.docWallet.titlePlaceholder")} accessibilityLabel={t("tripTools.docWallet.titleLabel")} />
        <View style={styles.chips}>
          {(Object.keys(DOC_TYPE_LABEL) as DocType[]).map((t) => (
            <TouchableOpacity
              key={t}
              style={[styles.chip, docType === t && styles.chipActive]}
              onPress={() => setDocType(t)}
              accessibilityRole="button"
              accessibilityState={{ selected: docType === t }}
              accessibilityLabel={t(`tripTools.docWallet.${DOC_TYPE_LABEL[t]}`)}
              hitSlop={hitSlopPresets.md}
            >
              <Text style={docType === t ? styles.chipTextActive : styles.chipText}>{t(`tripTools.docWallet.${DOC_TYPE_LABEL[t]}`)}</Text>
            </TouchableOpacity>
          ))}
        </View>
        <TouchableOpacity style={[styles.button, loading && styles.buttonDisabled]} onPress={create} disabled={loading} accessibilityRole="button" accessibilityLabel={t("tripTools.docWallet.add")} accessibilityState={{ disabled: loading }}>
          {loading ? <ActivityIndicator color={colors.primaryForeground} /> : <Text style={styles.buttonText}>{t("tripTools.docWallet.add")}</Text>}
        </TouchableOpacity>
        {message ? <Text style={styles.message} accessibilityLiveRegion="polite">{message}</Text> : null}
        <FlatList
          data={items}
          keyExtractor={(i) => i.id}
          style={styles.list}
          renderItem={({ item }) => (
            <View style={styles.card}>
              <Text style={styles.cardTitle}>{item.title}</Text>
              <Text style={styles.row}>{t(`tripTools.docWallet.${DOC_TYPE_LABEL[item.doc_type]}`)} • {new Date(item.created_at).toLocaleDateString()}</Text>
              <View style={styles.actions}>
                <TouchableOpacity
                  style={styles.actionButton}
                  onPress={async () => {
                    await documentWalletService.getDownloadUrl(item.id);
                    setMessage(t("tripTools.docWallet.downloadReady"));
                  }}
                  accessibilityRole="button"
                  accessibilityLabel={t("tripTools.docWallet.download")}
                  hitSlop={hitSlopPresets.md}
                >
                  <Text style={styles.actionText}>{t("tripTools.docWallet.download")}</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={styles.actionButton}
                  onPress={() => {
                    Alert.alert(
                      t("tripTools.docWallet.deleteConfirmTitle"),
                      t("tripTools.docWallet.deleteConfirmBody"),
                      [
                        { text: t("tripTools.common.cancel"), style: "cancel" },
                        {
                          text: t("tripTools.docWallet.confirmDelete"),
                          style: "destructive",
                          onPress: async () => { await documentWalletService.deleteItem(item.id); await refresh(); },
                        },
                      ],
                    );
                  }}
                  accessibilityRole="button"
                  accessibilityLabel={t("tripTools.docWallet.delete")}
                  hitSlop={hitSlopPresets.md}
                >
                  <Text style={[styles.actionText, styles.danger]}>{t("tripTools.docWallet.delete")}</Text>
                </TouchableOpacity>
              </View>
            </View>
          )}
          ListEmptyComponent={<Text style={styles.row}>{t("tripTools.docWallet.empty")}</Text>}
        />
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
  chips: { flexDirection: "row", flexWrap: "wrap", gap: SPACING.sm, marginTop: spacing[2.5] },
  chip: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.lg, paddingHorizontal: SPACING.md, paddingVertical: SPACING.md, minHeight: touchTargets.min, justifyContent: "center" },
  chipActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  chipText: { color: colors.text },
  chipTextActive: { color: colors.primaryForeground, fontWeight: "700" },
  button: { backgroundColor: colors.primary, minHeight: touchTargets.min, justifyContent: "center", borderRadius: RADII.sm, padding: SPACING.md, alignItems: "center", marginTop: spacing[3.5] },
  buttonText: { color: colors.primaryForeground, fontWeight: "700", fontSize: TYPE_SCALE.sm },
  message: { marginTop: spacing[2.5], fontSize: TYPE_SCALE.caption, color: colors.text },
  list: { marginTop: SPACING.md },
  card: { borderWidth: 1, borderColor: colors.border, borderRadius: RADII.md, padding: SPACING.md, marginBottom: spacing[2.5] },
  cardTitle: { fontSize: TYPE_SCALE.sm, fontWeight: "700" },
  row: { fontSize: TYPE_SCALE.caption, color: colors.textSecondary, marginTop: SPACING.xs },
  actions: { flexDirection: "row", gap: SPACING.base, marginTop: SPACING.sm },
  actionText: { color: colors.primary, fontWeight: "700" },
  danger: { color: colors.danger },
  buttonDisabled: { opacity: 0.6 },
  actionButton: { minHeight: touchTargets.min, justifyContent: "center", paddingHorizontal: SPACING.xs },
});
