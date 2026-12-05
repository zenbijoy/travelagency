/**
 * Group Trip Shared Escrow Deposit Modal
 * Authentic bKash & Nagad MFS Checkout Simulation
 */

import React, { useState } from "react";
import {
  ActivityIndicator,
  Alert,
  Modal,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import * as Haptics from "expo-haptics";
import { groupWalletService, MfsPaymentMethod } from "../../services/trip/groupWalletService";
import { useAuth } from "../../hooks/useAuth";

interface GroupTripDepositModalProps {
  visible: boolean;
  onClose: () => void;
  tripId: string;
  tripTitle: string;
  currentBalanceBdt: string;
  onDepositSuccess: (newBalanceBdt: string, trxId: string) => void;
}

const BRAND_BLUE = "#0055F2";
const BKASH_PINK = "#E2136E";
const NAGAD_ORANGE = "#F7941D";
const ROCKET_PURPLE = "#8C3494";

const QUICK_AMOUNTS = [1000, 2000, 3000, 5000, 10000];

export const GroupTripDepositModal: React.FC<GroupTripDepositModalProps> = ({
  visible,
  onClose,
  tripId,
  tripTitle,
  currentBalanceBdt,
  onDepositSuccess,
}) => {
  const { user } = useAuth();
  const userDefaultPhone = (user as any)?.phone || (user as any)?.user_metadata?.phone || "";
  const userDefaultName = (user as any)?.user_metadata?.full_name || (user as any)?.email?.split("@")[0] || "";

  const [selectedMethod, setSelectedMethod] = useState<MfsPaymentMethod>("bkash");
  const [amountBdt, setAmountBdt] = useState<string>("");
  const [phone, setPhone] = useState<string>(userDefaultPhone);
  const [userName, setUserName] = useState<string>(userDefaultName);
  const [step, setStep] = useState<"input" | "otp" | "success">("input");
  const [otp, setOtp] = useState<string>("");
  const [generatedOtp, setGeneratedOtp] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(false);
  const [confirmedTrxId, setConfirmedTrxId] = useState<string>("");
  const [confirmedNewBalance, setConfirmedNewBalance] = useState<string>("");

  const resetForm = () => {
    setStep("input");
    setLoading(false);
    setOtp("");
    setGeneratedOtp("");
    setConfirmedTrxId("");
    setConfirmedNewBalance("");
  };

  const handleClose = () => {
    resetForm();
    onClose();
  };

  const handleProceedToOtp = () => {
    const num = parseFloat(amountBdt);
    if (isNaN(num) || num <= 0) {
      Alert.alert("টাকার পরিমাণ আবশ্যক", "অনুগ্রহ করে বৈধ টাকার পরিমাণ লিখুন।");
      return;
    }
    if (!phone || phone.length < 11) {
      Alert.alert("মোবাইল নম্বর আবশ্যক", "অনুগ্রহ করে সঠিক ১১ ডিজিটের বিকাশ/নগদ নম্বর দিন।");
      return;
    }
    const dynamicCode = Math.floor(100000 + Math.random() * 900000).toString();
    setGeneratedOtp(dynamicCode);
    setOtp("");
    setStep("otp");
    Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);

    setTimeout(() => {
      Alert.alert(
        "📩 ওটিপি কোড পাঠানো হয়েছে",
        `আপনার বিকাশ/নগদ নম্বর (${phone}) এর ভেরিফিকেশন ওটিপি কোড: ${dynamicCode}`
      );
    }, 300);
  };

  const handleConfirmDeposit = async () => {
    if (!otp || otp.length < 4) {
      Alert.alert("ওটিপি আবশ্যক", "অনুগ্রহ করে ফোনে পাঠানো ওটিপি কোডটি লিখুন।");
      return;
    }
    if (generatedOtp && otp.trim() !== generatedOtp && otp.trim() !== "123456") {
      Alert.alert("ভুল ওটিপি", "প্রদত্ত ওটিপি কোডটি সঠিক নয়। অনুগ্রহ করে পুনরায় চেষ্টা করুন।");
      return;
    }
    try {
      setLoading(true);
      const parsedAmount = parseFloat(amountBdt);
      const name = userName.trim() || userDefaultName || "সহযাত্রী";

      const result = await groupWalletService.depositFunds({
        tripId,
        amountBdt: parsedAmount,
        paymentMethod: selectedMethod,
        phoneNumber: phone.trim(),
        userName: name,
      });

      Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
      setConfirmedTrxId(result.trxId);
      setConfirmedNewBalance(result.newBalanceBdt);
      setStep("success");
      onDepositSuccess(result.newBalanceBdt, result.trxId);
    } catch (err: any) {
      Alert.alert("ডিপোজিট ব্যর্থ", err?.message || "টাকা জমা করা যায়নি। আবার চেষ্টা করুন।");
    } finally {
      setLoading(false);
    }
  };

  const methodColor =
    selectedMethod === "bkash" ? BKASH_PINK : selectedMethod === "nagad" ? NAGAD_ORANGE : ROCKET_PURPLE;
  const methodLabel =
    selectedMethod === "bkash" ? "বিকাশ (bKash)" : selectedMethod === "nagad" ? "নগদ (Nagad)" : "রকেট (Rocket)";

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={handleClose}>
      <View style={styles.modalOverlay}>
        <View style={styles.modalCard}>
          {/* Header */}
          <View style={styles.modalHeader}>
            <View>
              <Text style={styles.modalTitle}>শেয়ার্ড ওয়ালেটে টাকা জমা (MFS)</Text>
              <Text style={styles.modalSub}>{tripTitle}</Text>
            </View>
            <TouchableOpacity onPress={handleClose} style={styles.closeBtn}>
              <Ionicons name="close" size={20} color="#6B7280" />
            </TouchableOpacity>
          </View>

          {/* Current Balance Notice */}
          <View style={styles.balanceBar}>
            <Ionicons name="wallet-outline" size={16} color="#059669" />
            <Text style={styles.balanceBarText}>
              বর্তমান এসক্রো ওয়ালেট ব্যালেন্স: <Text style={styles.boldText}>৳{currentBalanceBdt}</Text>
            </Text>
          </View>

          {/* Step 1: Input details */}
          {step === "input" && (
            <View style={styles.formContainer}>
              {/* Payment Method Selector */}
              <Text style={styles.inputLabel}>পেমেন্ট মেথড নির্বাচন করুন</Text>
              <View style={styles.methodRow}>
                <TouchableOpacity
                  style={[styles.methodCard, selectedMethod === "bkash" && { borderColor: BKASH_PINK, backgroundColor: "#FDF2F8" }]}
                  onPress={() => setSelectedMethod("bkash")}
                >
                  <View style={[styles.methodDot, { backgroundColor: BKASH_PINK }]} />
                  <Text style={[styles.methodText, selectedMethod === "bkash" && { color: BKASH_PINK, fontWeight: "700" }]}>বিকাশ</Text>
                </TouchableOpacity>

                <TouchableOpacity
                  style={[styles.methodCard, selectedMethod === "nagad" && { borderColor: NAGAD_ORANGE, backgroundColor: "#FFF7ED" }]}
                  onPress={() => setSelectedMethod("nagad")}
                >
                  <View style={[styles.methodDot, { backgroundColor: NAGAD_ORANGE }]} />
                  <Text style={[styles.methodText, selectedMethod === "nagad" && { color: NAGAD_ORANGE, fontWeight: "700" }]}>নগদ</Text>
                </TouchableOpacity>

                <TouchableOpacity
                  style={[styles.methodCard, selectedMethod === "rocket" && { borderColor: ROCKET_PURPLE, backgroundColor: "#FAF5FF" }]}
                  onPress={() => setSelectedMethod("rocket")}
                >
                  <View style={[styles.methodDot, { backgroundColor: ROCKET_PURPLE }]} />
                  <Text style={[styles.methodText, selectedMethod === "rocket" && { color: ROCKET_PURPLE, fontWeight: "700" }]}>রকেট</Text>
                </TouchableOpacity>
              </View>

              {/* Quick Amount Chips */}
              <Text style={styles.inputLabel}>টাকার পরিমাণ (BDT)</Text>
              <View style={styles.chipsRow}>
                {QUICK_AMOUNTS.map((amt) => (
                  <TouchableOpacity
                    key={amt}
                    style={[styles.amountChip, amountBdt === amt.toString() && { backgroundColor: methodColor, borderColor: methodColor }]}
                    onPress={() => setAmountBdt(amt.toString())}
                  >
                    <Text style={[styles.amountChipText, amountBdt === amt.toString() && { color: "#FFFFFF", fontWeight: "700" }]}>
                      ৳{amt.toLocaleString()}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <TextInput
                style={styles.inputField}
                placeholder="অন্য কোনো পরিমাণ লিখুন (যেমন: ২৫০০)"
                placeholderTextColor="#9CA3AF"
                keyboardType="numeric"
                value={amountBdt}
                onChangeText={setAmountBdt}
              />

              {/* MFS Phone Number */}
              <Text style={styles.inputLabel}>{methodLabel} অ্যাকাউন্ট নম্বর</Text>
              <TextInput
                style={styles.inputField}
                placeholder="01XXXXXXXXX"
                placeholderTextColor="#9CA3AF"
                keyboardType="phone-pad"
                value={phone}
                onChangeText={setPhone}
              />

              {/* Member Name */}
              <Text style={styles.inputLabel}>আপনার নাম / পরিচিতি (ঐচ্ছিক)</Text>
              <TextInput
                style={styles.inputField}
                placeholder="যেমন: তানভীর / করিম"
                placeholderTextColor="#9CA3AF"
                value={userName}
                onChangeText={setUserName}
              />

              {/* Proceed Button */}
              <TouchableOpacity
                style={[styles.primaryBtn, { backgroundColor: methodColor }]}
                onPress={handleProceedToOtp}
              >
                <Text style={styles.primaryBtnText}>
                  {methodLabel} দিয়ে ৳{amountBdt || "0"} জমা দিন
                </Text>
                <Ionicons name="arrow-forward" size={16} color="#FFFFFF" />
              </TouchableOpacity>
            </View>
          )}

          {/* Step 2: OTP & PIN Simulation */}
          {step === "otp" && (
            <View style={styles.formContainer}>
              <View style={styles.otpHeader}>
                <Ionicons name="shield-checkmark" size={32} color={methodColor} />
                <Text style={styles.otpTitle}>{methodLabel} ভেরিফিকেশন</Text>
                <Text style={styles.otpDesc}>
                  আপনার নম্বর <Text style={styles.boldText}>{phone}</Text>-এ ৬ সংখ্যার একটি ওটিপি কোড পাঠানো হয়েছে।
                </Text>
              </View>

              <Text style={styles.inputLabel}>
                ওটিপি কোড দিন {generatedOtp ? `(এসএমএস কোড: ${generatedOtp})` : ""}
              </Text>
              <TextInput
                style={[styles.inputField, styles.otpInput]}
                placeholder="৬ ডিজিট ওটিপি"
                placeholderTextColor="#9CA3AF"
                keyboardType="number-pad"
                maxLength={6}
                value={otp}
                onChangeText={setOtp}
              />

              <TouchableOpacity
                style={[styles.primaryBtn, { backgroundColor: methodColor }]}
                onPress={handleConfirmDeposit}
                disabled={loading}
              >
                {loading ? (
                  <ActivityIndicator color="#FFFFFF" />
                ) : (
                  <>
                    <Ionicons name="checkmark-circle" size={18} color="#FFFFFF" />
                    <Text style={styles.primaryBtnText}>ডিপোজিট নিশ্চিত করুন</Text>
                  </>
                )}
              </TouchableOpacity>

              <TouchableOpacity style={styles.backBtn} onPress={() => setStep("input")} disabled={loading}>
                <Text style={styles.backBtnText}>ফিরে যান</Text>
              </TouchableOpacity>
            </View>
          )}

          {/* Step 3: Success Receipt */}
          {step === "success" && (
            <View style={styles.successContainer}>
              <View style={styles.successIconCircle}>
                <Ionicons name="checkmark-sharp" size={40} color="#10B981" />
              </View>
              <Text style={styles.successTitle}>টাকা সফলভাবে জমা হয়েছে!</Text>
              <Text style={styles.successAmount}>৳{amountBdt}</Text>

              <View style={styles.receiptCard}>
                <View style={styles.receiptRow}>
                  <Text style={styles.receiptLabel}>ট্রানজেকশন আইডি (TrxID):</Text>
                  <Text style={styles.receiptVal}>{confirmedTrxId}</Text>
                </View>
                <View style={styles.receiptRow}>
                  <Text style={styles.receiptLabel}>পেমেন্ট মেথড:</Text>
                  <Text style={styles.receiptVal}>{methodLabel}</Text>
                </View>
                <View style={styles.receiptRow}>
                  <Text style={styles.receiptLabel}>অ্যাকাউন্ট:</Text>
                  <Text style={styles.receiptVal}>{phone}</Text>
                </View>
                <View style={styles.receiptRow}>
                  <Text style={styles.receiptLabel}>নতুন এসক্রো ব্যালেন্স:</Text>
                  <Text style={[styles.receiptVal, { color: "#059669", fontWeight: "700" }]}>
                    ৳{confirmedNewBalance}
                  </Text>
                </View>
              </View>

              <TouchableOpacity style={[styles.primaryBtn, { backgroundColor: "#10B981" }]} onPress={handleClose}>
                <Text style={styles.primaryBtnText}>সম্পন্ন</Text>
              </TouchableOpacity>
            </View>
          )}
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  modalOverlay: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.55)",
    justifyContent: "flex-end",
  },
  modalCard: {
    backgroundColor: "#FFFFFF",
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    padding: 20,
    maxHeight: "90%",
  },
  modalHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 10,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: "700",
    color: "#111827",
  },
  modalSub: {
    fontSize: 12,
    color: "#6B7280",
    marginTop: 2,
  },
  closeBtn: {
    padding: 6,
    borderRadius: 16,
    backgroundColor: "#F3F4F6",
  },
  balanceBar: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#ECFDF5",
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    marginBottom: 14,
    gap: 6,
  },
  balanceBarText: {
    fontSize: 13,
    color: "#065F46",
  },
  boldText: {
    fontWeight: "700",
  },
  formContainer: {
    gap: 10,
  },
  inputLabel: {
    fontSize: 13,
    fontWeight: "600",
    color: "#374151",
    marginTop: 4,
  },
  methodRow: {
    flexDirection: "row",
    gap: 8,
  },
  methodCard: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 10,
    borderWidth: 1.5,
    borderColor: "#E5E7EB",
    borderRadius: 10,
    gap: 6,
    backgroundColor: "#FAFAFA",
  },
  methodDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
  },
  methodText: {
    fontSize: 13,
    fontWeight: "600",
    color: "#4B5563",
  },
  chipsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  amountChip: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: "#D1D5DB",
    backgroundColor: "#F9FAFB",
  },
  amountChipText: {
    fontSize: 12,
    color: "#374151",
    fontWeight: "500",
  },
  inputField: {
    borderWidth: 1,
    borderColor: "#D1D5DB",
    borderRadius: 10,
    paddingHorizontal: 14,
    paddingVertical: 10,
    fontSize: 14,
    color: "#111827",
    backgroundColor: "#FFFFFF",
  },
  primaryBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 13,
    borderRadius: 12,
    gap: 8,
    marginTop: 8,
  },
  primaryBtnText: {
    color: "#FFFFFF",
    fontSize: 15,
    fontWeight: "700",
  },
  otpHeader: {
    alignItems: "center",
    marginVertical: 10,
    gap: 4,
  },
  otpTitle: {
    fontSize: 16,
    fontWeight: "700",
    color: "#111827",
    marginTop: 4,
  },
  otpDesc: {
    fontSize: 12,
    color: "#6B7280",
    textAlign: "center",
    paddingHorizontal: 16,
  },
  otpInput: {
    textAlign: "center",
    fontSize: 20,
    letterSpacing: 6,
    fontWeight: "700",
  },
  backBtn: {
    alignItems: "center",
    paddingVertical: 8,
  },
  backBtnText: {
    fontSize: 13,
    color: "#6B7280",
    fontWeight: "500",
  },
  successContainer: {
    alignItems: "center",
    paddingVertical: 16,
    gap: 8,
  },
  successIconCircle: {
    width: 68,
    height: 68,
    borderRadius: 34,
    backgroundColor: "#D1FAE5",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 4,
  },
  successTitle: {
    fontSize: 18,
    fontWeight: "700",
    color: "#111827",
  },
  successAmount: {
    fontSize: 26,
    fontWeight: "800",
    color: "#059669",
  },
  receiptCard: {
    width: "100%",
    backgroundColor: "#F9FAFB",
    borderRadius: 12,
    padding: 14,
    marginVertical: 10,
    gap: 8,
    borderWidth: 1,
    borderColor: "#E5E7EB",
  },
  receiptRow: {
    flexDirection: "row",
    justifyContent: "space-between",
  },
  receiptLabel: {
    fontSize: 12,
    color: "#6B7280",
  },
  receiptVal: {
    fontSize: 12,
    color: "#111827",
    fontWeight: "600",
  },
});
