/**
 * DocumentWalletScreen — Feature 5.
 * Metadata-only document wallet: passport / visa / ticket / NID entries,
 * short-lived signed download links, sharing with revoke, and an audit
 * trail. Document numbers are never typed into this screen's metadata
 * and never appear in logs. Distinct from DigitalPassportScreen
 * (gamified travel stamps, not a document store).
 */
import React, { useCallback, useEffect, useState } from "react";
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
import { documentWalletService, DocumentItem, DocType } from "../services/documentWalletService";

const DOC_TYPE_LABEL: Record<DocType, string> = {
  passport: "পাসপোর্ট",
  visa: "ভিসা",
  ticket: "টিকিট",
  nid: "এনআইডি",
  other: "অন্যান্য",
};

export const DocumentWalletScreen: React.FC = () => {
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
      setMessage("নথির তথ্য সংরক্ষিত হয়েছে। ফাইল আপলোডের জন্য signed URL ব্যবহার করুন।");
    } catch {
      setMessage("সংরক্ষণ হয়নি।");
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.title}>ডকুমেন্ট ওয়ালেট</Text>
        <Text style={styles.subtitle}>শুধু তথ্য (metadata) থাকে; ফাইল signed URL দিয়ে খোলে। নথির নম্বর এখানে লিখবেন না।</Text>
        <Text style={styles.label}>নথির শিরোনাম</Text>
        <TextInput style={styles.input} value={title} onChangeText={setTitle} placeholder="যেমন: পাসপোর্ট (মেয়াদ ২০৩০)" />
        <View style={styles.chips}>
          {(Object.keys(DOC_TYPE_LABEL) as DocType[]).map((t) => (
            <TouchableOpacity
              key={t}
              style={[styles.chip, docType === t && styles.chipActive]}
              onPress={() => setDocType(t)}
            >
              <Text style={docType === t ? styles.chipTextActive : styles.chipText}>{DOC_TYPE_LABEL[t]}</Text>
            </TouchableOpacity>
          ))}
        </View>
        <TouchableOpacity style={styles.button} onPress={create} disabled={loading}>
          {loading ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>নথি যোগ করুন</Text>}
        </TouchableOpacity>
        {message ? <Text style={styles.message}>{message}</Text> : null}
        <FlatList
          data={items}
          keyExtractor={(i) => i.id}
          style={styles.list}
          renderItem={({ item }) => (
            <View style={styles.card}>
              <Text style={styles.cardTitle}>{item.title}</Text>
              <Text style={styles.row}>{DOC_TYPE_LABEL[item.doc_type]} • {new Date(item.created_at).toLocaleDateString()}</Text>
              <View style={styles.actions}>
                <TouchableOpacity
                  onPress={async () => {
                    const res = await documentWalletService.getDownloadUrl(item.id);
                    setMessage(`ডাউনলোড লিংক তৈরি হয়েছে (১৫ মিনিটের জন্য বৈধ)।`);
                  }}
                >
                  <Text style={styles.actionText}>ডাউনলোড লিংক</Text>
                </TouchableOpacity>
                <TouchableOpacity onPress={async () => { await documentWalletService.deleteItem(item.id); await refresh(); }}>
                  <Text style={[styles.actionText, styles.danger]}>মুছুন</Text>
                </TouchableOpacity>
              </View>
            </View>
          )}
          ListEmptyComponent={<Text style={styles.row}>এখনো কোনো নথি নেই।</Text>}
        />
      </View>
    </SafeAreaView>
  );
};

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: "#fff" },
  container: { flex: 1, padding: 16 },
  title: { fontSize: 22, fontWeight: "700", color: "#111" },
  subtitle: { fontSize: 13, color: "#666", marginTop: 4 },
  label: { fontSize: 13, fontWeight: "600", color: "#333", marginTop: 12 },
  input: { borderWidth: 1, borderColor: "#ddd", borderRadius: 8, padding: 10, marginTop: 4, fontSize: 15 },
  chips: { flexDirection: "row", flexWrap: "wrap", gap: 8, marginTop: 10 },
  chip: { borderWidth: 1, borderColor: "#ccc", borderRadius: 16, paddingHorizontal: 12, paddingVertical: 6 },
  chipActive: { backgroundColor: "#0b5fff", borderColor: "#0b5fff" },
  chipText: { color: "#333" },
  chipTextActive: { color: "#fff", fontWeight: "700" },
  button: { backgroundColor: "#0b5fff", borderRadius: 8, padding: 12, alignItems: "center", marginTop: 14 },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  message: { marginTop: 10, fontSize: 13, color: "#333" },
  list: { marginTop: 12 },
  card: { borderWidth: 1, borderColor: "#e3e3e3", borderRadius: 12, padding: 12, marginBottom: 10 },
  cardTitle: { fontSize: 15, fontWeight: "700" },
  row: { fontSize: 13, color: "#444", marginTop: 4 },
  actions: { flexDirection: "row", gap: 16, marginTop: 8 },
  actionText: { color: "#0b5fff", fontWeight: "700" },
  danger: { color: "#b00020" },
});
