import React, { useState } from "react";
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { useTheme } from "../../context/ThemeContext";
import { useLanguage } from "../../context/LanguageContext";
import { useSettingsStore } from "../../store/settingsStore";
import {
  type ScheduledNotificationCreatePayload,
  type ScheduledReminderType,
  type ScheduledScheduleType,
} from "../../services/personalizationService";

export interface ScheduleNotificationModalProps {
  visible: boolean;
  onClose: () => void;
  onSubmit: (payload: ScheduledNotificationCreatePayload) => Promise<boolean>;
  bookingId?: string;
}

const TIME_PRESETS: Array<{ labelEn: string; labelBn: string; minutesFromNow: number }> = [
  { labelEn: "In 15 min", labelBn: "১৫ মিনিট পর", minutesFromNow: 15 },
  { labelEn: "In 1 hour", labelBn: "১ ঘণ্টা পর", minutesFromNow: 60 },
  { labelEn: "In 3 hours", labelBn: "৩ ঘণ্টা পর", minutesFromNow: 180 },
  { labelEn: "Tomorrow 9 AM", labelBn: "আগামীকাল সকাল ৯টা", minutesFromNow: -1 },
];

const REMINDER_TEMPLATES: Array<{
  type: ScheduledReminderType;
  en: string;
  bn: string;
  titleEn: string;
  titleBn: string;
  msgEn: string;
  msgBn: string;
}> = [
  {
    type: "flight_checkin",
    en: "Flight Check-in",
    bn: "ফ্লাইট চেক-ইন",
    titleEn: "Online Flight Check-In Reminder",
    titleBn: "অনলাইন ফ্লাইট চেক-ইন রিমাইন্ডার",
    msgEn: "Complete web check-in and download your e-boarding pass.",
    msgBn: "ওয়েব চেক-ইন সম্পন্ন করুন এবং ই-বোর্ডিং পাস প্রস্তুত রাখুন।",
  },
  {
    type: "packing",
    en: "Packing List",
    bn: "প্যাকিং তালিকা",
    titleEn: "Trip Packing Checklist",
    titleBn: "ভ্রমণের প্যাকিং চেকলিস্ট",
    msgEn: "Pack NID/Passport, chargers, tickets, and essentials before departure.",
    msgBn: "যাত্রার আগে এনআইডি/পাসপোর্ট, চার্জার, টিকিট ও প্রয়োজনীয় সামগ্রী গুছিয়ে নিন।",
  },
  {
    type: "hotel_checkin",
    en: "Hotel Check-in",
    bn: "হোটেল চেক-ইন",
    titleEn: "Hotel Check-In Reminder",
    titleBn: "হোটেল চেক-ইন রিমাইন্ডার",
    msgEn: "Keep your booking reference and photo ID ready at the front desk.",
    msgBn: "হোটেল রিসেপশনে বুকিং রেফারেন্স ও পরিচয়পত্র প্রস্তুত রাখুন।",
  },
  {
    type: "custom",
    en: "Custom",
    bn: "কাস্টম",
    titleEn: "",
    titleBn: "",
    msgEn: "",
    msgBn: "",
  },
];

function computePresetDate(minutesFromNow: number): Date {
  if (minutesFromNow === -1) {
    const d = new Date();
    d.setDate(d.getDate() + 1);
    d.setHours(9, 0, 0, 0);
    return d;
  }
  return new Date(Date.now() + minutesFromNow * 60 * 1000);
}

function toIsoDateInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export const ScheduleNotificationModal: React.FC<ScheduleNotificationModalProps> = ({
  visible,
  onClose,
  onSubmit,
  bookingId,
}) => {
  const { colors } = useTheme();
  const storeLang = useSettingsStore((s) => s.language);
  let isBn = storeLang === "bn";
  try {
    isBn = useLanguage().language === "bn";
  } catch {
    // fallback
  }

  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [reminderType, setReminderType] = useState<ScheduledReminderType>("custom");
  const [scheduleType, setScheduleType] = useState<ScheduledScheduleType>("once");
  const [dateTimeText, setDateTimeText] = useState(() =>
    toIsoDateInput(new Date(Date.now() + 60 * 60 * 1000))
  );
  const [channels, setChannels] = useState<Array<"in_app" | "push" | "email" | "sms">>([
    "in_app",
    "push",
  ]);
  const [bypassQuiet, setBypassQuiet] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const toggleChannel = (ch: "in_app" | "push" | "email" | "sms") => {
    setChannels((prev) =>
      prev.includes(ch)
        ? prev.length > 1
          ? prev.filter((c) => c !== ch)
          : prev
        : [...prev, ch]
    );
  };

  const handleSave = async () => {
    if (!title.trim() || !message.trim()) {
      setErrorMsg(
        isBn
          ? "অনুগ্রহ করে শিরোনাম ও বার্তা লিখুন।"
          : "Please enter a reminder title and message."
      );
      return;
    }

    const parsedDate = new Date(dateTimeText.replace(" ", "T"));
    if (Number.isNaN(parsedDate.getTime())) {
      setErrorMsg(
        isBn
          ? "সঠিক তারিখ ও সময় লিখুন (যেমন: 2026-12-05 09:00)।"
          : "Enter a valid date/time (e.g. 2026-12-05 09:00)."
      );
      return;
    }

    setSubmitting(true);
    setErrorMsg(null);
    const ok = await onSubmit({
      title: title.trim(),
      message: message.trim(),
      reminder_type: reminderType,
      schedule_type: scheduleType,
      scheduled_for: parsedDate.toISOString(),
      channels,
      bypass_quiet_hours: bypassQuiet,
      booking_id: bookingId,
    });
    setSubmitting(false);

    if (ok) {
      setTitle("");
      setMessage("");
      onClose();
    } else {
      setErrorMsg(
        isBn
          ? "নির্ধারিত নোটিফিকেশন সেট করা যায়নি। পুনরায় চেষ্টা করুন।"
          : "Could not schedule notification. Please verify the future date/time."
      );
    }
  };

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View
          style={[
            styles.sheet,
            { backgroundColor: colors.card, borderColor: colors.border },
          ]}
        >
          <View style={[styles.header, { borderBottomColor: colors.borderSubtle }]}>
            <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
              <Ionicons name="alarm-outline" size={20} color={colors.primary} />
              <Text style={[styles.headerTitle, { color: colors.text }]}>
                {isBn ? "নির্ধারিত নোটিফিকেশন সেট করুন" : "Set Timed Notification"}
              </Text>
            </View>
            <Pressable onPress={onClose} hitSlop={8}>
              <Ionicons name="close" size={22} color={colors.subtext} />
            </Pressable>
          </View>

          <ScrollView contentContainerStyle={styles.body}>
            <Text style={[styles.label, { color: colors.subtext }]}>
              {isBn ? "দ্রুত টেমপ্লেট" : "Quick Templates"}
            </Text>
            <View style={styles.chipRow}>
              {REMINDER_TEMPLATES.map((tpl) => {
                const active = reminderType === tpl.type;
                return (
                  <Pressable
                    key={tpl.type}
                    onPress={() => {
                      setReminderType(tpl.type);
                      if (tpl.titleEn) {
                        setTitle(isBn ? tpl.titleBn : tpl.titleEn);
                        setMessage(isBn ? tpl.msgBn : tpl.msgEn);
                      }
                    }}
                    style={[
                      styles.chip,
                      {
                        backgroundColor: active ? colors.primary : colors.surface,
                        borderColor: active ? colors.primary : colors.border,
                      },
                    ]}
                  >
                    <Text
                      style={[
                        styles.chipText,
                        { color: active ? "#FFFFFF" : colors.text },
                      ]}
                    >
                      {isBn ? tpl.bn : tpl.en}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            <Text style={[styles.label, { color: colors.subtext }]}>
              {isBn ? "শিরোনাম" : "Title"}
            </Text>
            <TextInput
              value={title}
              onChangeText={setTitle}
              placeholder={isBn ? "যেমন: ফ্লাইট চেক-ইন" : "e.g., Check in for flight"}
              placeholderTextColor={colors.textMuted}
              style={[
                styles.input,
                {
                  backgroundColor: colors.surface,
                  borderColor: colors.border,
                  color: colors.text,
                },
              ]}
            />

            <Text style={[styles.label, { color: colors.subtext }]}>
              {isBn ? "রিমাইন্ডার বার্তা" : "Reminder Message"}
            </Text>
            <TextInput
              value={message}
              onChangeText={setMessage}
              multiline
              numberOfLines={3}
              placeholder={
                isBn ? "কী মনে করিয়ে দিতে চান?" : "What should we remind you about?"
              }
              placeholderTextColor={colors.textMuted}
              style={[
                styles.input,
                styles.textArea,
                {
                  backgroundColor: colors.surface,
                  borderColor: colors.border,
                  color: colors.text,
                },
              ]}
            />

            <Text style={[styles.label, { color: colors.subtext }]}>
              {isBn ? "সময় নির্বাচন করুন" : "Quick Time"}
            </Text>
            <View style={styles.chipRow}>
              {TIME_PRESETS.map((p) => (
                <Pressable
                  key={p.labelEn}
                  onPress={() =>
                    setDateTimeText(toIsoDateInput(computePresetDate(p.minutesFromNow)))
                  }
                  style={[
                    styles.chip,
                    { backgroundColor: colors.surface, borderColor: colors.border },
                  ]}
                >
                  <Text style={[styles.chipText, { color: colors.text }]}>
                    {isBn ? p.labelBn : p.labelEn}
                  </Text>
                </Pressable>
              ))}
            </View>

            <Text style={[styles.label, { color: colors.subtext }]}>
              {isBn ? "তারিখ ও সময় (YYYY-MM-DD HH:MM)" : "Date & Time (YYYY-MM-DD HH:MM)"}
            </Text>
            <TextInput
              value={dateTimeText}
              onChangeText={setDateTimeText}
              placeholder="2026-12-05 09:00"
              placeholderTextColor={colors.textMuted}
              style={[
                styles.input,
                {
                  backgroundColor: colors.surface,
                  borderColor: colors.border,
                  color: colors.text,
                },
              ]}
            />

            <Text style={[styles.label, { color: colors.subtext }]}>
              {isBn ? "পুনরাবৃত্তি" : "Repeat"}
            </Text>
            <View style={styles.chipRow}>
              {(["once", "daily", "weekly", "monthly"] as ScheduledScheduleType[]).map(
                (st) => {
                  const active = scheduleType === st;
                  return (
                    <Pressable
                      key={st}
                      onPress={() => setScheduleType(st)}
                      style={[
                        styles.chip,
                        {
                          backgroundColor: active ? colors.primary : colors.surface,
                          borderColor: active ? colors.primary : colors.border,
                        },
                      ]}
                    >
                      <Text
                        style={[
                          styles.chipText,
                          { color: active ? "#FFFFFF" : colors.text },
                        ]}
                      >
                        {st.toUpperCase()}
                      </Text>
                    </Pressable>
                  );
                }
              )}
            </View>

            <Text style={[styles.label, { color: colors.subtext }]}>
              {isBn ? "চ্যানেল" : "Channels"}
            </Text>
            <View style={styles.chipRow}>
              {(["in_app", "push", "email", "sms"] as const).map((ch) => {
                const active = channels.includes(ch);
                return (
                  <Pressable
                    key={ch}
                    onPress={() => toggleChannel(ch)}
                    style={[
                      styles.chip,
                      {
                        backgroundColor: active ? colors.primary : colors.surface,
                        borderColor: active ? colors.primary : colors.border,
                      },
                    ]}
                  >
                    <Text
                      style={[
                        styles.chipText,
                        { color: active ? "#FFFFFF" : colors.text },
                      ]}
                    >
                      {ch.replace("_", " ").toUpperCase()}
                    </Text>
                  </Pressable>
                );
              })}
            </View>

            <View style={styles.switchRow}>
              <Text style={[styles.switchLabel, { color: colors.text }]}>
                {isBn
                  ? "কোয়ায়েট আওয়ারেও নির্দিষ্ট সময়ে পাঠান"
                  : "Bypass Quiet Hours at exact time"}
              </Text>
              <Switch value={bypassQuiet} onValueChange={setBypassQuiet} />
            </View>

            {errorMsg && (
              <Text style={[styles.errorText, { color: colors.danger }]}>
                {errorMsg}
              </Text>
            )}

            <Pressable
              onPress={handleSave}
              disabled={submitting}
              style={[styles.saveBtn, { backgroundColor: colors.primary }]}
            >
              {submitting ? (
                <ActivityIndicator color="#FFFFFF" />
              ) : (
                <Text style={styles.saveBtnText}>
                  {isBn ? "টাইমড নোটিফিকেশন সেট করুন" : "Schedule Notification"}
                </Text>
              )}
            </Pressable>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(15, 23, 42, 0.55)",
    justifyContent: "flex-end",
  },
  sheet: {
    borderTopLeftRadius: 22,
    borderTopRightRadius: 22,
    borderWidth: 1,
    maxHeight: "88%",
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 18,
    paddingVertical: 14,
    borderBottomWidth: 1,
  },
  headerTitle: { fontSize: 16, fontWeight: "700" },
  body: { padding: 18, gap: 10, paddingBottom: 32 },
  label: { fontSize: 12, fontWeight: "700", marginTop: 4 },
  input: {
    borderWidth: 1,
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
  },
  textArea: { minHeight: 76, textAlignVertical: "top" },
  chipRow: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  chip: {
    paddingHorizontal: 11,
    paddingVertical: 6,
    borderRadius: 999,
    borderWidth: 1,
  },
  chipText: { fontSize: 11, fontWeight: "700" },
  switchRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginTop: 4,
  },
  switchLabel: { fontSize: 13, fontWeight: "600", flex: 1, paddingRight: 12 },
  errorText: { fontSize: 12, fontWeight: "600" },
  saveBtn: {
    marginTop: 8,
    borderRadius: 12,
    paddingVertical: 13,
    alignItems: "center",
  },
  saveBtnText: { color: "#FFFFFF", fontSize: 14, fontWeight: "700" },
});
