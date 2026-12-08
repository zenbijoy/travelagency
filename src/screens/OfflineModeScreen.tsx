/**
 * OfflineModeScreen — Feature 4.
 * Sync/version view for the encrypted offline vault: manifest version,
 * local encrypted save, push changes, and conflict handling. The vault
 * itself (tickets / itinerary / hotel / emergency contacts) is encrypted
 * on-device; this screen never shows live booking as possible offline.
 * Distinct from OfflineSurvivalScreen (off-grid survival tools).
 */
import React, { useState } from "react";
import {
  ActivityIndicator,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { offlineSyncService, OfflineManifest } from "../services/offlineSyncService";

export const OfflineModeScreen: React.FC = () => {
  const [deviceId, setDeviceId] = useState("my-phone-1");
  const [manifest, setManifest] = useState<OfflineManifest | null>(null);
  const [entityId, setEntityId] = useState("T-1");
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const loadManifest = async () => {
    setLoading(true);
    try {
      setManifest(await offlineSyncService.getManifest(deviceId.trim()));
      setMessage(null);
    } catch {
      setMessage("ম্যানিফেস্ট আনা যায়নি — ইন্টারনেট সংযোগ যাচাই করুন।");
    } finally {
      setLoading(false);
    }
  };

  const saveAndSyncTicket = async () => {
    setLoading(true);
    try {
      // 1) Encrypted local save (AES, key in SecureStore).
      await offlineSyncService.saveLocal("ticket", entityId.trim(), {
        pnr: "DEMO",
        note: "অফলাইন ভল্টে এনক্রিপ্ট করে রাখা টিকিট",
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
          ? "সংঘাত (conflict): সার্ভারের সংস্করণ বহাল আছে, আপনার পরিবর্তন সংরক্ষিত আছে।"
          : `সিঙ্ক সম্পন্ন — সার্ভার সংস্করণ v${result.manifest.version}।`,
      );
    } catch {
      setMessage("সিঙ্ক হয়নি। লাইভ বুকিং অফলাইনে করা যায় না; শুধু আগে বুক করা তথ্য সিঙ্ক হয়।");
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safe}>
      <View style={styles.container}>
        <Text style={styles.title}>অফলাইন মোড</Text>
        <Text style={styles.subtitle}>
          টিকিট, itinerary, হোটেল ও জরুরি যোগাযোগ এনক্রিপ্ট করে ফোনে থাকে। লাইভ বুকিং অফলাইনে করা যায় না।
        </Text>
        <Text style={styles.label}>ডিভাইস আইডি</Text>
        <TextInput style={styles.input} value={deviceId} onChangeText={setDeviceId} />
        <TouchableOpacity style={styles.secondaryButton} onPress={loadManifest} disabled={loading}>
          <Text style={styles.secondaryText}>ম্যানিফেস্ট দেখুন</Text>
        </TouchableOpacity>
        {manifest ? (
          <View style={styles.card}>
            <Text style={styles.row}>ডিভাইস: {manifest.device_id}</Text>
            <Text style={styles.row}>সার্ভার সংস্করণ: v{manifest.version}</Text>
            <Text style={styles.row}>আপডেট: {new Date(manifest.updated_at).toLocaleString()}</Text>
          </View>
        ) : null}
        <Text style={styles.label}>টিকিট আইডি (পরীক্ষার জন্য)</Text>
        <TextInput style={styles.input} value={entityId} onChangeText={setEntityId} />
        <TouchableOpacity style={styles.button} onPress={saveAndSyncTicket} disabled={loading}>
          {loading ? <ActivityIndicator color="#fff" /> : <Text style={styles.buttonText}>এনক্রিপ্ট করে সংরক্ষণ ও সিঙ্ক করুন</Text>}
        </TouchableOpacity>
        {message ? <Text style={styles.message}>{message}</Text> : null}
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
  button: { backgroundColor: "#0b5fff", borderRadius: 8, padding: 12, alignItems: "center", marginTop: 14 },
  buttonText: { color: "#fff", fontWeight: "700", fontSize: 15 },
  secondaryButton: { padding: 10, alignItems: "center", marginTop: 8 },
  secondaryText: { color: "#0b5fff", fontWeight: "700" },
  card: { borderWidth: 1, borderColor: "#e3e3e3", borderRadius: 12, padding: 12, marginTop: 12 },
  row: { fontSize: 13, color: "#444", marginTop: 4 },
  message: { marginTop: 12, fontSize: 13, color: "#333" },
});
