/**
 * Group Trip Shared Escrow Wallet Hub & Direct Booking Catalog
 *
 * Implements:
 * 1. Shared Digital Wallet (Escrow balance, target, collection percentage)
 * 2. Instant bKash / Nagad deposit launcher
 * 3. Automated Hotel & Vehicle booking from shared funds (Sajek & Cox's Bazar)
 * 4. Insufficient balance warnings with quick top-up shortcut
 * 5. End-of-tour remaining balance refund to friends
 */

import React, { useState, useEffect, useCallback } from "react";
import {
  ActivityIndicator,
  Alert,
  Image,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import * as Haptics from "expo-haptics";
import {
  groupWalletService,
  GroupWalletSummary,
  BookableTravelService,
  GroupBookingItem,
} from "../../services/trip/groupWalletService";
import { GroupTripDepositModal } from "./GroupTripDepositModal";

interface GroupTripWalletHubProps {
  tripId: string;
  tripTitle: string;
  destination: string;
  isOwner: boolean;
  onBookingAdded?: () => void;
}

const BRAND_BLUE = "#0055F2";
const SUCCESS_GREEN = "#10B981";
const WARNING_AMBER = "#F59E0B";
const DANGER_RED = "#EF4444";
const BKASH_PINK = "#E2136E";

export const GroupTripWalletHub: React.FC<GroupTripWalletHubProps> = ({
  tripId,
  tripTitle,
  destination,
  isOwner,
  onBookingAdded,
}) => {
  const [wallet, setWallet] = useState<GroupWalletSummary | null>(null);
  const [bookings, setBookings] = useState<GroupBookingItem[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [bookingInProgress, setBookingInProgress] = useState<string | null>(null);

  // Filter state for catalog: all | hotel | vehicle
  const [serviceFilter, setServiceFilter] = useState<"all" | "hotel" | "vehicle">("all");
  const [services, setServices] = useState<BookableTravelService[]>([]);
  const [servicesLoading, setServicesLoading] = useState<boolean>(true);

  // Deposit Modal State
  const [showDepositModal, setShowDepositModal] = useState<boolean>(false);

  // Load dynamic bookable services matching destination
  const loadServices = useCallback(async () => {
    setServicesLoading(true);
    try {
      const list = await groupWalletService.fetchBookableServices(destination, serviceFilter);
      setServices(list);
    } catch (err) {
      setServices(groupWalletService.getServicesForDestination(destination, serviceFilter));
    } finally {
      setServicesLoading(false);
    }
  }, [destination, serviceFilter]);

  useEffect(() => {
    loadServices();
  }, [loadServices]);

  // Load wallet data & bookings
  const loadData = useCallback(async () => {
    try {
      const [wData, bList] = await Promise.all([
        groupWalletService.getWalletSummary(tripId),
        groupWalletService.listBookings(tripId),
      ]);
      setWallet(wData);
      setBookings(bList);
    } catch (err) {
      console.warn("Error loading wallet hub data:", err);
    } finally {
      setLoading(false);
    }
  }, [tripId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Handle successful deposit
  const handleDepositSuccess = (newBalanceBdt: string, trxId: string) => {
    loadData();
  };

  // Handle direct booking from shared wallet
  const handleBookService = async (service: BookableTravelService) => {
    const currentBalanceNum = parseFloat(wallet?.balanceBdt || "0");
    if (currentBalanceNum < service.costBdt) {
      const deficit = (service.costBdt - currentBalanceNum).toFixed(2);
      Alert.alert(
        "অপর্যাপ্ত ওয়ালেট ব্যালেন্স!",
        `এই সার্ভিসটি বুক করতে ৳${service.costBdt.toLocaleString()} প্রয়োজন। ওয়ালেটে আছে ৳${currentBalanceNum.toLocaleString()}।\n\nবাকি ৳${deficit} সংগ্রহ করতে বিকাশ/নগদ দিয়ে ওয়ালেটে জমা দিন।`,
        [
          { text: "বাতিল", style: "cancel" },
          {
            text: "টাকা জমা দিন",
            onPress: () => setShowDepositModal(true),
          },
        ]
      );
      return;
    }

    Alert.alert(
      "শেয়ার্ড ওয়ালেট দিয়ে বুকিং নিশ্চিতকরণ",
      `আপনি কি শেয়ার্ড এসক্রো ফান্ড থেকে "${service.title}" বুক করতে চান?\n\nখরচ: ৳${service.costBdt.toLocaleString()}\nওয়ালেট থেকে সরাসরি কর্তন করা হবে।`,
      [
        { text: "না", style: "cancel" },
        {
          text: "হ্যাঁ, বুক করুন",
          onPress: async () => {
            try {
              setBookingInProgress(service.id);
              Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);

              await groupWalletService.bookFromSharedWallet({
                tripId,
                bookingType: service.type,
                destination: service.destination,
                title: service.title,
                providerName: service.providerName,
                costBdt: service.costBdt,
                details: {
                  capacity: service.capacity,
                  amenities: service.amenities,
                  bookedAt: new Date().toISOString(),
                },
              });

              Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
              Alert.alert(
                "বুকিং সফল!",
                `"${service.title}" সফলভাবে বুক করা হয়েছে এবং টাকা শেয়ার্ড এসক্রো ওয়ালেট থেকে প্রদান করা হয়েছে।`
              );
              await loadData();
              onBookingAdded?.();
            } catch (err: any) {
              Alert.alert("বুকিং ব্যর্থ", err?.message || "বুকিং সম্পন্ন করা যায়নি।");
            } finally {
              setBookingInProgress(null);
            }
          },
        },
      ]
    );
  };

  // Handle end tour refund
  const handleRefundEscrow = async () => {
    if (!wallet || parseFloat(wallet.balanceBdt) <= 0) {
      Alert.alert("ফান্ড খালি", "ওয়ালেটে রিফান্ড করার মতো কোনো অবশিষ্ট ব্যালেন্স নেই।");
      return;
    }

    Alert.alert(
      "ট্যুর সমাপ্ত ও ফান্ড রিফান্ড",
      `ট্যুর শেষে ওয়ালেটের অবশিষ্ট ৳${wallet.balanceBdt} টাকা বন্ধুদের বিকাশ/নগদে সমহারে রিফান্ড করা হবে। আপনি কি নিশ্চিত?`,
      [
        { text: "বাতিল", style: "cancel" },
        {
          text: "রিফান্ড সম্পন্ন করুন",
          style: "destructive",
          onPress: async () => {
            try {
              Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
              const res = await groupWalletService.refundRemainingEscrow(tripId);
              Alert.alert("রিফান্ড সফল!", res.message);
              await loadData();
            } catch (err: any) {
              Alert.alert("রিফান্ড ব্যর্থ", err?.message);
            }
          },
        },
      ]
    );
  };

  const filteredServices = services.filter((s) => (serviceFilter === "all" ? true : s.type === serviceFilter));
  const currentBalanceNum = parseFloat(wallet?.balanceBdt || "0");

  if (loading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="small" color={BRAND_BLUE} />
        <Text style={styles.loadingText}>শেয়ার্ড ওয়ালেট লোড হচ্ছে...</Text>
      </View>
    );
  }

  return (
    <View style={styles.container}>
      {/* ─── 1. Shared Escrow Wallet Card ─────────────────────────────── */}
      <View style={styles.escrowCard}>
        <View style={styles.escrowTopRow}>
          <View>
            <View style={styles.escrowBadge}>
              <Ionicons name="shield-checkmark" size={13} color="#059669" />
              <Text style={styles.escrowBadgeText}>শেয়ার্ড ডিজিটাল এসক্রো ওয়ালেট</Text>
            </View>
            <Text style={styles.balanceLabel}>মোট সংগৃহীত ব্যালেন্স</Text>
            <Text style={styles.balanceValue}>৳{wallet?.balanceBdt || "0.00"}</Text>
          </View>

          <TouchableOpacity style={styles.depositBtn} onPress={() => setShowDepositModal(true)}>
            <Ionicons name="add-circle" size={16} color="#FFFFFF" />
            <Text style={styles.depositBtnText}>টাকা জমা দিন</Text>
          </TouchableOpacity>
        </View>

        {/* Progress Bar towards Target Budget */}
        <View style={styles.progressContainer}>
          <View style={styles.progressLabelsRow}>
            <Text style={styles.progressLabel}>
              লক্ষ্যমাত্রা: ৳{wallet?.targetAmountBdt || "২০,০০০"}
            </Text>
            <Text style={styles.progressPct}>{wallet?.collectionPercentage || 0}% সংগৃহীত</Text>
          </View>
          <View style={styles.progressBarTrack}>
            <View style={[styles.progressBarFill, { width: `${Math.min(100, wallet?.collectionPercentage || 0)}%` }]} />
          </View>
        </View>

        {/* Quick Stats Grid */}
        <View style={styles.statsRow}>
          <View style={styles.statBox}>
            <Text style={styles.statLabel}>মোট জমা</Text>
            <Text style={styles.statVal}>৳{wallet?.totalDepositedBdt || "0"}</Text>
          </View>
          <View style={styles.statDivider} />
          <View style={styles.statBox}>
            <Text style={styles.statLabel}>বুকিংয়ে খরচ</Text>
            <Text style={[styles.statVal, { color: BRAND_BLUE }]}>৳{wallet?.totalSpentOnBookingsBdt || "0"}</Text>
          </View>
          <View style={styles.statDivider} />
          <View style={styles.statBox}>
            <Text style={styles.statLabel}>অবশিষ্ট ফান্ড</Text>
            <Text style={[styles.statVal, { color: SUCCESS_GREEN }]}>৳{wallet?.balanceBdt || "0"}</Text>
          </View>
        </View>

        {/* Member Deposits List */}
        {wallet?.depositsByMember && wallet.depositsByMember.length > 0 && (
          <View style={styles.contributorsSection}>
            <Text style={styles.contributorsTitle}>বন্ধুদের জমা দেওয়ার হিসাব ({wallet.depositsByMember.length} জন):</Text>
            <View style={styles.contributorsList}>
              {wallet.depositsByMember.map((m, idx) => (
                <View key={idx} style={styles.contributorChip}>
                  <Ionicons name="person-circle-outline" size={14} color="#4B5563" />
                  <Text style={styles.contributorName}>{m.userName}:</Text>
                  <Text style={styles.contributorAmt}>৳{m.totalDepositedBdt}</Text>
                </View>
              ))}
            </View>
          </View>
        )}
      </View>

      {/* ─── 2. Confirmed Bookings Section (If any) ────────────────────── */}
      {bookings.length > 0 && (
        <View style={styles.sectionWrap}>
          <View style={styles.sectionHeader}>
            <Ionicons name="checkbox" size={18} color={SUCCESS_GREEN} />
            <Text style={styles.sectionTitle}>
              শেয়ার্ড ফান্ড থেকে কনফার্মড বুকিং ({bookings.length}টি)
            </Text>
          </View>

          {bookings.map((b) => (
            <View key={b.id} style={styles.bookingVoucherCard}>
              <View style={styles.voucherTop}>
                <View style={styles.voucherTypeIcon}>
                  <Ionicons
                    name={b.bookingType === "hotel" ? "bed-outline" : "car-sport-outline"}
                    size={20}
                    color={BRAND_BLUE}
                  />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.voucherTitle}>{b.title}</Text>
                  <Text style={styles.voucherProvider}>{b.providerName}</Text>
                </View>
                <View style={styles.confirmedPill}>
                  <Text style={styles.confirmedPillText}>পরিশোধিত</Text>
                </View>
              </View>

              <View style={styles.voucherBottom}>
                <Text style={styles.voucherRef}>ভাউচার নং: {b.bookingReference}</Text>
                <Text style={styles.voucherCost}>৳{b.costBdt}</Text>
              </View>
            </View>
          ))}
        </View>
      )}

      {/* ─── 3. Hotel & Vehicle Auto-Booking Catalog ──────────────────── */}
      <View style={styles.sectionWrap}>
        <View style={styles.sectionHeaderBetween}>
          <View style={styles.rowAlign}>
            <Ionicons name="cart-outline" size={18} color={BRAND_BLUE} />
            <Text style={styles.sectionTitle}>
              {destination} বুকিং ক্যাটালগ
            </Text>
          </View>
          <Text style={styles.catalogSub}>শেয়ার্ড ফান্ড থেকে অটো-বুক</Text>
        </View>

        {/* Catalog Filter Chips */}
        <View style={styles.filterRow}>
          <TouchableOpacity
            style={[styles.filterChip, serviceFilter === "all" && styles.filterChipActive]}
            onPress={() => setServiceFilter("all")}
          >
            <Text style={[styles.filterChipText, serviceFilter === "all" && styles.filterChipTextActive]}>
              সব সার্ভিস
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.filterChip, serviceFilter === "hotel" && styles.filterChipActive]}
            onPress={() => setServiceFilter("hotel")}
          >
            <Ionicons
              name="bed-outline"
              size={13}
              color={serviceFilter === "hotel" ? "#FFFFFF" : "#4B5563"}
            />
            <Text style={[styles.filterChipText, serviceFilter === "hotel" && styles.filterChipTextActive]}>
              হোটেল ও রিসোর্ট
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.filterChip, serviceFilter === "vehicle" && styles.filterChipActive]}
            onPress={() => setServiceFilter("vehicle")}
          >
            <Ionicons
              name="car-sport-outline"
              size={13}
              color={serviceFilter === "vehicle" ? "#FFFFFF" : "#4B5563"}
            />
            <Text style={[styles.filterChipText, serviceFilter === "vehicle" && styles.filterChipTextActive]}>
              চাঁদের গাড়ি ও গাড়ি
            </Text>
          </TouchableOpacity>
        </View>

        {/* Services List */}
        {filteredServices.map((item) => {
          const canAfford = currentBalanceNum >= item.costBdt;
          const isProcessing = bookingInProgress === item.id;
          const deficit = (item.costBdt - currentBalanceNum).toFixed(0);

          return (
            <View key={item.id} style={styles.serviceCard}>
              {item.imageUrl && (
                <Image source={{ uri: item.imageUrl }} style={styles.serviceImg} resizeMode="cover" />
              )}
              {item.badge && (
                <View style={styles.serviceBadge}>
                  <Text style={styles.serviceBadgeText}>{item.badge}</Text>
                </View>
              )}

              <View style={styles.serviceBody}>
                <View style={styles.serviceRowBetween}>
                  <Text style={styles.serviceTitle}>{item.title}</Text>
                  <View style={styles.ratingBox}>
                    <Ionicons name="star" size={12} color="#F59E0B" />
                    <Text style={styles.ratingText}>{item.rating}</Text>
                  </View>
                </View>

                <Text style={styles.serviceSubtitle}>{item.subtitle}</Text>
                <Text style={styles.serviceDesc}>{item.description}</Text>

                {/* Amenities Chips */}
                <View style={styles.amenitiesRow}>
                  {item.amenities.map((am, i) => (
                    <View key={i} style={styles.amenityChip}>
                      <Text style={styles.amenityText}>• {am}</Text>
                    </View>
                  ))}
                  {item.capacity && (
                    <View style={[styles.amenityChip, { backgroundColor: "#EFF6FF" }]}>
                      <Ionicons name="people-outline" size={10} color={BRAND_BLUE} />
                      <Text style={[styles.amenityText, { color: BRAND_BLUE }]}>{item.capacity}</Text>
                    </View>
                  )}
                </View>

                {/* Price and Action Button */}
                <View style={styles.serviceFooter}>
                  <View>
                    <Text style={styles.priceLabel}>মোট খরচ</Text>
                    <Text style={styles.priceValue}>৳{item.costBdt.toLocaleString()}</Text>
                  </View>

                  <TouchableOpacity
                    style={[
                      styles.bookBtn,
                      canAfford ? styles.bookBtnAffordable : styles.bookBtnDisabled,
                    ]}
                    onPress={() => handleBookService(item)}
                    disabled={isProcessing}
                  >
                    {isProcessing ? (
                      <ActivityIndicator color="#FFFFFF" size="small" />
                    ) : canAfford ? (
                      <>
                        <Ionicons name="shield-checkmark" size={15} color="#FFFFFF" />
                        <Text style={styles.bookBtnText}>শেয়ার্ড ওয়ালেট দিয়ে বুক করুন</Text>
                      </>
                    ) : (
                      <>
                        <Ionicons name="alert-circle-outline" size={15} color="#B91C1C" />
                        <Text style={styles.bookBtnTextDisabled}>
                          আরও ৳{deficit} প্রয়োজন
                        </Text>
                      </>
                    )}
                  </TouchableOpacity>
                </View>
              </View>
            </View>
          );
        })}
      </View>

      {/* ─── 4. End Tour Escrow Refund Option (For Owner) ─────────────── */}
      {isOwner && currentBalanceNum > 0 && (
        <View style={styles.refundContainer}>
          <TouchableOpacity style={styles.refundBtn} onPress={handleRefundEscrow}>
            <Ionicons name="return-down-back" size={16} color="#DC2626" />
            <Text style={styles.refundBtnText}>
              ট্যুর শেষ ও অবশিষ্ট ৳{wallet?.balanceBdt} টাকা বন্ধুদের রিফান্ড করুন
            </Text>
          </TouchableOpacity>
        </View>
      )}

      {/* ─── Deposit Flow Modal ────────────────────────────────────────── */}
      <GroupTripDepositModal
        visible={showDepositModal}
        onClose={() => setShowDepositModal(false)}
        tripId={tripId}
        tripTitle={tripTitle}
        currentBalanceBdt={wallet?.balanceBdt || "0.00"}
        onDepositSuccess={handleDepositSuccess}
      />
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    gap: 16,
  },
  loadingContainer: {
    padding: 24,
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
  },
  loadingText: {
    fontSize: 13,
    color: "#6B7280",
  },
  escrowCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: "#E5E7EB",
    shadowColor: "#000",
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.05,
    shadowRadius: 6,
    elevation: 2,
    gap: 12,
  },
  escrowTopRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
  },
  escrowBadge: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#D1FAE5",
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 12,
    alignSelf: "flex-start",
    gap: 4,
    marginBottom: 6,
  },
  escrowBadgeText: {
    fontSize: 11,
    fontWeight: "700",
    color: "#065F46",
  },
  balanceLabel: {
    fontSize: 12,
    color: "#6B7280",
  },
  balanceValue: {
    fontSize: 26,
    fontWeight: "800",
    color: "#111827",
  },
  depositBtn: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: BKASH_PINK,
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderRadius: 10,
    gap: 6,
    shadowColor: BKASH_PINK,
    shadowOffset: { width: 0, height: 2 },
    shadowOpacity: 0.25,
    shadowRadius: 4,
    elevation: 3,
  },
  depositBtnText: {
    color: "#FFFFFF",
    fontSize: 13,
    fontWeight: "700",
  },
  progressContainer: {
    gap: 4,
  },
  progressLabelsRow: {
    flexDirection: "row",
    justifyContent: "space-between",
  },
  progressLabel: {
    fontSize: 11,
    color: "#4B5563",
  },
  progressPct: {
    fontSize: 11,
    fontWeight: "700",
    color: BRAND_BLUE,
  },
  progressBarTrack: {
    height: 8,
    backgroundColor: "#F3F4F6",
    borderRadius: 4,
    overflow: "hidden",
  },
  progressBarFill: {
    height: "100%",
    backgroundColor: BRAND_BLUE,
    borderRadius: 4,
  },
  statsRow: {
    flexDirection: "row",
    backgroundColor: "#F9FAFB",
    borderRadius: 10,
    paddingVertical: 8,
    paddingHorizontal: 10,
    alignItems: "center",
  },
  statBox: {
    flex: 1,
    alignItems: "center",
  },
  statLabel: {
    fontSize: 11,
    color: "#6B7280",
  },
  statVal: {
    fontSize: 13,
    fontWeight: "700",
    color: "#111827",
    marginTop: 2,
  },
  statDivider: {
    width: 1,
    height: 24,
    backgroundColor: "#E5E7EB",
  },
  contributorsSection: {
    gap: 6,
    paddingTop: 4,
    borderTopWidth: 1,
    borderTopColor: "#F3F4F6",
  },
  contributorsTitle: {
    fontSize: 11,
    fontWeight: "600",
    color: "#4B5563",
  },
  contributorsList: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 6,
  },
  contributorChip: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#F3F4F6",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 12,
    gap: 4,
  },
  contributorName: {
    fontSize: 11,
    color: "#374151",
    fontWeight: "500",
  },
  contributorAmt: {
    fontSize: 11,
    fontWeight: "700",
    color: "#059669",
  },
  sectionWrap: {
    gap: 10,
  },
  sectionHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  sectionHeaderBetween: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  rowAlign: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: "700",
    color: "#111827",
  },
  catalogSub: {
    fontSize: 12,
    color: "#059669",
    fontWeight: "600",
  },
  filterRow: {
    flexDirection: "row",
    gap: 6,
  },
  filterChip: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 20,
    backgroundColor: "#F3F4F6",
    gap: 4,
  },
  filterChipActive: {
    backgroundColor: BRAND_BLUE,
  },
  filterChipText: {
    fontSize: 12,
    color: "#4B5563",
    fontWeight: "600",
  },
  filterChipTextActive: {
    color: "#FFFFFF",
  },
  bookingVoucherCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: "#D1FAE5",
    gap: 8,
    borderLeftWidth: 4,
    borderLeftColor: SUCCESS_GREEN,
  },
  voucherTop: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
  },
  voucherTypeIcon: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: "#EFF6FF",
    alignItems: "center",
    justifyContent: "center",
  },
  voucherTitle: {
    fontSize: 14,
    fontWeight: "700",
    color: "#111827",
  },
  voucherProvider: {
    fontSize: 11,
    color: "#6B7280",
  },
  confirmedPill: {
    backgroundColor: "#D1FAE5",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 10,
  },
  confirmedPillText: {
    fontSize: 10,
    fontWeight: "700",
    color: "#065F46",
  },
  voucherBottom: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingTop: 6,
    borderTopWidth: 1,
    borderTopColor: "#F3F4F6",
  },
  voucherRef: {
    fontSize: 11,
    color: "#6B7280",
    fontFamily: "monospace",
  },
  voucherCost: {
    fontSize: 14,
    fontWeight: "700",
    color: "#111827",
  },
  serviceCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    overflow: "hidden",
    borderWidth: 1,
    borderColor: "#E5E7EB",
    marginBottom: 8,
  },
  serviceImg: {
    width: "100%",
    height: 140,
  },
  serviceBadge: {
    position: "absolute",
    top: 10,
    left: 10,
    backgroundColor: "rgba(0,0,0,0.75)",
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 8,
  },
  serviceBadgeText: {
    color: "#FFFFFF",
    fontSize: 11,
    fontWeight: "600",
  },
  serviceBody: {
    padding: 14,
    gap: 6,
  },
  serviceRowBetween: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  serviceTitle: {
    fontSize: 16,
    fontWeight: "700",
    color: "#111827",
    flex: 1,
  },
  ratingBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 3,
    backgroundColor: "#FEF3C7",
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 6,
  },
  ratingText: {
    fontSize: 11,
    fontWeight: "700",
    color: "#92400E",
  },
  serviceSubtitle: {
    fontSize: 12,
    color: "#4B5563",
    fontWeight: "500",
  },
  serviceDesc: {
    fontSize: 12,
    color: "#6B7280",
    lineHeight: 17,
  },
  amenitiesRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 4,
    marginVertical: 4,
  },
  amenityChip: {
    backgroundColor: "#F3F4F6",
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 6,
    flexDirection: "row",
    alignItems: "center",
    gap: 3,
  },
  amenityText: {
    fontSize: 10,
    color: "#4B5563",
  },
  serviceFooter: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginTop: 8,
    paddingTop: 8,
    borderTopWidth: 1,
    borderTopColor: "#F3F4F6",
  },
  priceLabel: {
    fontSize: 10,
    color: "#6B7280",
  },
  priceValue: {
    fontSize: 18,
    fontWeight: "800",
    color: "#111827",
  },
  bookBtn: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 12,
    paddingVertical: 9,
    borderRadius: 10,
    gap: 6,
  },
  bookBtnAffordable: {
    backgroundColor: BRAND_BLUE,
  },
  bookBtnDisabled: {
    backgroundColor: "#FEE2E2",
    borderWidth: 1,
    borderColor: "#FECACA",
  },
  bookBtnText: {
    color: "#FFFFFF",
    fontSize: 12,
    fontWeight: "700",
  },
  bookBtnTextDisabled: {
    color: "#B91C1C",
    fontSize: 11,
    fontWeight: "700",
  },
  refundContainer: {
    marginTop: 6,
    marginBottom: 20,
  },
  refundBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#FEF2F2",
    borderWidth: 1,
    borderColor: "#FCA5A5",
    paddingVertical: 12,
    borderRadius: 12,
    gap: 8,
  },
  refundBtnText: {
    color: "#DC2626",
    fontSize: 13,
    fontWeight: "700",
  },
});
