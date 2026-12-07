import { FocusAwareStatusBar } from "../../components/ui/AppStatusBar";
import { showLocalizedAlert } from "../../utils/localizedAlert";
/**
 * Agency Management Screen - Admin Panel
 * Executive Slate Typography & 100% Pixel-Perfect HTML Alignment
 * Sub-Screens:
 * 1. Agency Management Dashboard (Quick Action "Ads" -> Overall All Agencies' Ads)
 * 2. Add Agency (Multi-Step Stepper: Basic Info, Documents, Review)
 * 3. Agency Details (Quick Action "Advertisement" -> Selected Agency's Specific Ads Only)
 * 4. Individual Agency Advertisements Screen (agency_ads)
 * 5. Platform Global Advertisements Screen (global_ads)
 * 6. Verification Center
 * 7. Contracts List
 * 8. Agency Analytics
 * 9. Document Repository
 * 10. Global Payments Screen
 * 11. Individual Agency Payment Analysis & History Screen
 * 12. Agency Bookings Management Screen
 * 13. Full Support Center Workspace Flow Screen
 */

import React, { useState } from "react";
import { openLink } from "../../utils/openLink";
import {
  View,
  ScrollView,
  Text,
  StyleSheet,
  TouchableOpacity,
  TextInput,
  Modal,
  Alert,
  Dimensions,
  StatusBar,
  Linking,
  ActivityIndicator,
  RefreshControl,
} from "react-native";
import { SafeAreaView } from 'react-native-safe-area-context';
import {
  Ionicons,
  MaterialCommunityIcons,
  FontAwesome5,
} from "@expo/vector-icons";
import Svg, {
  Defs,
  LinearGradient as SvgGradient,
  Stop,
  Line,
  Text as SvgText,
  Polygon,
  Polyline,
  Circle,
  G,
} from "react-native-svg";
import { AdminUser } from "@/types/admin";
import { supabase } from "@/utils/supabase";
import { useEffect, useCallback } from "react";
import { SupportCenterScreen } from "./SupportCenterScreen";
import {
  executeAdminCommand,
  VerifyAgencyCommand,
  SuspendAgencyCommand,
  ReactivateAgencyCommand,
  UpdateCommissionSplitCommand,
  ApprovePartnerPayoutCommand,
} from "./commands";
import { useRBAC } from "./rbac";
import { AdminPagination } from "./AdminPagination";
import { DestructiveConfirmModal } from "./DestructiveConfirmModal";
import { apiRequest } from "../../services/apiClient";
import { exportCsvOrTextFile } from "../../utils/webExport";

import { useResponsive } from "../../hooks/useResponsive";
import { RTLIcon } from "../../components/ui";

export type SubScreenType =
  | "dashboard"
  | "add_agency"
  | "details"
  | "agency_ads"
  | "global_ads"
  | "verification"
  | "contracts"
  | "analytics"
  | "documents"
  | "payments"
  | "agency_payments"
  | "bookings"
  | "support_center"
  | "commission_tiers";

export interface AgencySecurityModalState {
  visible: boolean;
  actionType: "suspend" | "revoke_license" | "ban";
  agency: AgencyItem | null;
  reason: string;
  confirmationPhrase: string;
  acknowledged: boolean;
  isSubmitting: boolean;
}

export interface AgencyPayoutItem {
  id: string;
  agency_id: string;
  agency_name: string;
  license_number: string;
  bank_name: string;
  account_name: string;
  account_number: string;
  routing_number: string;
  amount: string;
  currency: string;
  commission_fee: string;
  net_amount: string;
  commission_balance: string;
  status: "pending" | "paid_out" | "rejected";
  requested_at: string;
  reference: string;
}

export interface AgencyItem {
  id: string;
  name: string;
  avatarText: string;
  status: "Verified" | "Pending" | "Suspended" | "Inactive";
  rating: number;
  reviewsCount: number;
  location: string;
  revenue: string;
  bookings: number;
  customers: number;
  responseTime: string;
  acceptanceRate: string;
  cancellationRate: string;
  agencyId: string;
  ownerName: string;
  ownerPhone: string;
  managerName: string;
  managerPhone: string;
  supportPhone: string;
  email?: string;
  agencyType?: string;
  adminNotes?: string;
  commissionRate?: number;
  verificationStatus?: string;
}

export interface AgencyAdCard {
  id: string;
  title: string;
  adType: "Banner Ad" | "Sponsored Package" | "Video Ad";
  packageName: string;
  agencyName: string;
  status: "Active" | "Paused" | "Pending Approval" | "Expired";
  dailyBudget: string;
  impressions: string;
  clicks: string;
  ctr: string;
  totalSpent: string;
}

export interface BookingRecord {
  id: string;
  bookingRef: string;
  customerName: string;
  packageName: string;
  agencyName: string;
  date: string;
  amount: string;
  status: "Confirmed" | "Pending" | "Completed" | "Cancelled";
}

export interface GlobalPaymentItem {
  id: string;
  invoiceRef: string;
  agencyName: string;
  date: string;
  amount: string;
  status: "Pending" | "Completed" | "On Hold" | "Failed" | "Success";
  iconName: string;
}

const INITIAL_AGENCIES: AgencyItem[] = [];

const SAMPLE_AGENCY_ADS: AgencyAdCard[] = [];

const GLOBAL_PAYMENTS_DATA: GlobalPaymentItem[] = [];
const SAMPLE_BOOKINGS: BookingRecord[] = [];

const INITIAL_PAYOUT_REQUESTS: AgencyPayoutItem[] = [];

export interface AgencyManagementScreenProps {
  admin?: AdminUser | null;
  mode?: "directory" | "operations";
}

export const AgencyManagementScreen: React.FC<AgencyManagementScreenProps> = ({
  admin: propAdmin,
  mode = "directory",
}) => {
  const { width, isTablet, isDesktop } = useResponsive();
  const { admin: rbacAdmin, hasPermission } = useRBAC();
  const admin = propAdmin || rbacAdmin;
  const canVerifyAgency =
    hasPermission("agencies.verify") || admin?.role === "super_admin";
  const canEditAgency =
    hasPermission("agencies.edit") || admin?.role === "super_admin";
  const canManageCommissions =
    hasPermission("commissions.edit") ||
    hasPermission("payments.manage") ||
    admin?.role === "super_admin";
  const [agenciesList, setAgenciesList] = useState<AgencyItem[]>(INITIAL_AGENCIES);
  const [agencyPage, setAgencyPage] = useState(1);
  const AGENCY_PAGE_SIZE = 25; // 25-item cursor pagination (Requirement 4)
  const [totalAgenciesCount, setTotalAgenciesCount] = useState<number>(0);
  const [loadingAgencies, setLoadingAgencies] = useState<boolean>(false);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [agencyAdsList, setAgencyAdsList] = useState<AgencyAdCard[]>([]);
  const [agencyBookingsList, setAgencyBookingsList] = useState<BookingRecord[]>([]);
  const [currentScreen, setCurrentScreen] = useState<SubScreenType>("dashboard");
  const [screenStack, setScreenStack] = useState<SubScreenType[]>([]);
  const [selectedAgency, setSelectedAgency] = useState<AgencyItem>(null as any);
  const [statusFilter, setStatusFilter] = useState<"All" | "Verified" | "Pending" | "Suspended">("All");

  // Tabs State
  const [verificationTab, setVerificationTab] = useState<"pending" | "verified">("pending");
  const [documentTab, setDocumentTab] = useState<"all" | "required" | "uploaded">("all");
  const [bookingFilterTab, setBookingFilterTab] = useState<"All" | "Confirmed" | "Pending" | "Completed">("All");
  const [globalPaymentTab, setGlobalPaymentTab] = useState<"Pending" | "Completed" | "On Hold" | "Failed">("Pending");
  const [adFilterTab, setAdFilterTab] = useState<"All" | "Active" | "Sponsored Packages" | "Banner Ads" | "Paused">("All");
  const [paymentSearchQuery, setPaymentSearchQuery] = useState("");

  // Commission Tier Manager State (Requirement 3: 5% to 12% custom split configuration)
  const [commissionRate, setCommissionRate] = useState<number>(10.0);
  const [verticalSplits, setVerticalSplits] = useState({
    flights: "5.0%",
    hotels: "12.0%",
    tours: "10.0%",
    train: "6.0%",
  });
  const [commissionScope, setCommissionScope] = useState<"global" | "agency">("global");
  const [commissionNotes, setCommissionNotes] = useState<string>("Standard operational split matrix");
  const [payoutTab, setPayoutTab] = useState<"pending" | "processed" | "all">("pending");
  const [payoutRequests, setPayoutRequests] = useState<AgencyPayoutItem[]>(INITIAL_PAYOUT_REQUESTS);
  const [globalPayments, setGlobalPayments] = useState<GlobalPaymentItem[]>([]);
  const [agencyOverviewStats, setAgencyOverviewStats] = useState({
    active: 0,
    verified: 0,
    pending: 0,
    suspended: 0,
    inactive: 0,
    thisMonth: 0,
  });
  const [agencyDocs, setAgencyDocs] = useState<
    Array<{
      id: string;
      agency_id: string;
      document_type: string;
      file_name?: string;
      file_url?: string;
      is_verified: boolean;
      created_at?: string;
    }>
  >([]);
  const [agencyLogs, setAgencyLogs] = useState<
    Array<{
      id: string;
      agency_id: string;
      action: string;
      details: string;
      severity?: string;
      created_at: string;
    }>
  >([]);
  const [adminNotesDraft, setAdminNotesDraft] = useState<string>("");
  const [savingAdminNotes, setSavingAdminNotes] = useState<boolean>(false);
  const [walletStatement, setWalletStatement] = useState<{
    available_paisa: number;
    pending_paisa: number;
    reserved_paisa: number;
    commission_rate: number;
    statement: Array<{
      id: string;
      ref: string;
      date: string;
      amount_paisa: number;
      status: string;
      type: string;
    }>;
    staff: Array<{ id: string; full_name?: string; role?: string; email?: string }>;
  } | null>(null);
  const [commissionReport, setCommissionReport] = useState<any>(null);
  const [rejectPayoutModal, setRejectPayoutModal] = useState<{
    visible: boolean;
    payout: AgencyPayoutItem | null;
    reason: string;
    submitting: boolean;
  }>({ visible: false, payout: null, reason: "", submitting: false });
  const [submittingNewAgency, setSubmittingNewAgency] = useState<boolean>(false);

  // Double-Confirmation Security Modal State (Requirement 2: Suspend Agency, Ban User/Agency, Revoke License)
  const [securityModal, setSecurityModal] = useState<AgencySecurityModalState>({
    visible: false,
    actionType: "suspend",
    agency: null,
    reason: "",
    confirmationPhrase: "",
    acknowledged: false,
    isSubmitting: false,
  });

  // Server-Side 25-Item Cursor Pagination with Full-Text Search (Requirement 4)
  const loadAgenciesFromSupabase = useCallback(
    async (pageIndex: number, queryText: string, isPullToRefresh: boolean = false) => {
      try {
        if (isPullToRefresh) setRefreshing(true);
        else setLoadingAgencies(true);

        const from = (pageIndex - 1) * AGENCY_PAGE_SIZE;
        const to = from + AGENCY_PAGE_SIZE - 1;

        let query = supabase.from("agencies").select("*", { count: "exact" });
        const trimmed = queryText.trim();
        if (trimmed) {
          query = query.or(
            `name.ilike.%${trimmed}%,email.ilike.%${trimmed}%,license_number.ilike.%${trimmed}%`
          );
        }

        const [agenciesRes, allStatusRes, bookingsRes, payoutsRes, adsRes] =
          await Promise.all([
            query.order("created_at", { ascending: false }).range(from, to),
            supabase
              .from("agencies")
              .select("id, status, is_verified, verification_status, created_at"),
            supabase
              .from("bookings")
              .select(
                "id, agency_id, customer_id, user_id, booking_reference, final_price, total_price, amount, status, check_in_date, travel_date, created_at, hotel:hotels(name)"
              )
              .order("created_at", { ascending: false })
              .limit(300),
            supabase
              .from("agency_commissions")
              .select("*")
              .order("created_at", { ascending: false })
              .limit(100),
            supabase
              .from("advertisements")
              .select("*")
              .order("created_at", { ascending: false }),
          ]);

        const allAgencyRows = allStatusRes.data || [];
        const monthAgo = new Date();
        monthAgo.setDate(monthAgo.getDate() - 30);
        const verifiedCnt = allAgencyRows.filter(
          (r: any) => r.is_verified || r.verification_status === "verified"
        ).length;
        const suspendedCnt = allAgencyRows.filter(
          (r: any) => r.status === "suspended"
        ).length;
        const inactiveCnt = allAgencyRows.filter(
          (r: any) => r.status === "inactive"
        ).length;
        const pendingCnt = allAgencyRows.filter(
          (r: any) =>
            !r.is_verified &&
            r.verification_status !== "verified" &&
            r.status !== "suspended" &&
            r.status !== "inactive"
        ).length;
        const thisMonthCnt = allAgencyRows.filter(
          (r: any) => r.created_at && new Date(r.created_at) >= monthAgo
        ).length;

        setAgencyOverviewStats({
          active: Math.max(0, allAgencyRows.length - suspendedCnt - inactiveCnt),
          verified: verifiedCnt,
          pending: pendingCnt,
          suspended: suspendedCnt,
          inactive: inactiveCnt,
          thisMonth: thisMonthCnt,
        });

        const bookingRows = bookingsRes.data || [];
        const agencyNameById = new Map<string, string>();
        for (const r of agenciesRes.data || []) {
          agencyNameById.set(r.id, r.name);
        }

        const bookingAgg = new Map<
          string,
          { count: number; revenue: number; customers: Set<string>; cancelled: number }
        >();
        for (const b of bookingRows) {
          if (!b.agency_id) continue;
          const cur = bookingAgg.get(b.agency_id) || {
            count: 0,
            revenue: 0,
            customers: new Set<string>(),
            cancelled: 0,
          };
          cur.count += 1;
          cur.revenue += Number(b.final_price ?? b.total_price ?? b.amount ?? 0);
          const cid = b.customer_id || b.user_id;
          if (cid) cur.customers.add(String(cid));
          if (b.status === "cancelled") cur.cancelled += 1;
          bookingAgg.set(b.agency_id, cur);
        }

        if (!agenciesRes.error && agenciesRes.data && agenciesRes.data.length > 0) {
          const mapped: AgencyItem[] = agenciesRes.data.map((a: any) => {
            const agg = bookingAgg.get(a.id);
            const realBookings = agg ? agg.count : Number(a.total_bookings || 0);
            const realRevenue = agg ? agg.revenue : 0;
            const realCustomers = agg ? agg.customers.size : 0;
            const cancelPct =
              agg && agg.count > 0
                ? `${((agg.cancelled / agg.count) * 100).toFixed(1)}%`
                : "0.0%";

            return {
              id: a.id,
              name: a.name,
              avatarText:
                a.name
                  .split(" ")
                  .map((w: string) => w[0])
                  .slice(0, 2)
                  .join("")
                  .toUpperCase() || "AG",
              status: a.is_verified || a.verification_status === "verified"
                ? "Verified"
                : a.status === "suspended"
                ? "Suspended"
                : a.status === "inactive"
                ? "Inactive"
                : "Pending",
              rating: Number(a.rating || 0),
              reviewsCount: Number(a.total_reviews || 0),
              location: [a.city, a.country].filter(Boolean).join(", ") || "Unspecified",
              revenue: `৳${Math.round(realRevenue).toLocaleString()}`,
              bookings: realBookings,
              customers: realCustomers,
              responseTime: a.response_time || "N/A",
              acceptanceRate: a.acceptance_rate || "100%",
              cancellationRate: cancelPct,
              agencyId: a.license_number || a.id.slice(0, 8).toUpperCase(),
              ownerName: a.contact_person || a.name,
              ownerPhone: a.phone || "N/A",
              managerName: a.manager_name || "Operations Desk",
              managerPhone: a.phone || "N/A",
              supportPhone: a.phone || "N/A",
              email: a.email || "",
              agencyType: a.type || "Travel Agency",
              adminNotes: a.admin_notes || "",
              commissionRate: Number(a.commission_rate ?? 10),
              verificationStatus: a.verification_status || (a.is_verified ? "verified" : "pending"),
            };
          });
          setAgenciesList(mapped);
          setTotalAgenciesCount(agenciesRes.count ?? mapped.length);
          if (!selectedAgency && mapped.length > 0) {
            setSelectedAgency(mapped[0]);
          }
        } else {
          setAgenciesList([]);
          setTotalAgenciesCount(agenciesRes.count ?? 0);
        }

        if (adsRes.data && adsRes.data.length > 0) {
          setAgencyAdsList(
            adsRes.data.map((ad: any) => ({
              id: ad.id,
              title: ad.title,
              adType: ad.placement === "banner" ? "Banner Ad" : "Sponsored Package",
              packageName: ad.title,
              agencyName: agencyNameById.get(ad.agency_id) || "Agency Partner",
              status: ad.status === "active" ? "Active" : "Paused",
              dailyBudget: `৳${Number(ad.daily_budget || 0).toLocaleString()}/day`,
              impressions: String(ad.impression_count || 0),
              clicks: String(ad.click_count || 0),
              ctr: ad.impression_count
                ? `${(((ad.click_count || 0) / ad.impression_count) * 100).toFixed(1)}%`
                : "0.0%",
              totalSpent: `৳${Number(ad.total_spent || 0).toLocaleString()}`,
            }))
          );
        } else {
          setAgencyAdsList([]);
        }

        setAgencyBookingsList(
          bookingRows.map((b: any) => ({
            id: b.id,
            bookingRef: b.booking_reference || `BK-${String(b.id).slice(0, 6).toUpperCase()}`,
            customerName: b.customer_id ? `Customer ${String(b.customer_id).slice(0, 6)}` : "Traveler",
            packageName: b.hotel?.name || "Travel Booking",
            agencyName: agencyNameById.get(b.agency_id) || "Partner Agency",
            date: (b.check_in_date || b.travel_date || b.created_at || "").slice(0, 10),
            amount: `৳${Number(b.final_price ?? b.total_price ?? b.amount ?? 0).toLocaleString()}`,
            status:
              b.status === "confirmed"
                ? "Confirmed"
                : b.status === "cancelled"
                ? "Cancelled"
                : b.status === "pending"
                ? "Pending"
                : "Completed",
          }))
        );

        const commRows = payoutsRes.data || [];
        const mappedPayouts: AgencyPayoutItem[] = commRows.map((row: any) => {
          const gross = Number(row.gross_amount ?? row.amount ?? 0);
          const fee = Number(row.commission_amount ?? row.platform_fee ?? 0);
          const net = Number(row.net_payout ?? Math.max(0, gross - fee));
          const normalizedStatus: "pending" | "paid_out" | "rejected" =
            row.status === "paid_out" || row.status === "settled" || row.status === "completed"
              ? "paid_out"
              : row.status === "reversed" || row.status === "rejected"
              ? "rejected"
              : "pending";
          return {
            id: row.id,
            agency_id: row.agency_id,
            agency_name: agencyNameById.get(row.agency_id) || row.agency_name || "Agency Partner",
            license_number: row.license_number || "REG",
            bank_name: row.bank_name || "Bank Transfer / BEFTN",
            account_name: row.account_name || agencyNameById.get(row.agency_id) || "Beneficiary",
            account_number: row.account_number || "On file",
            routing_number: row.routing_number || "N/A",
            amount: `৳${Math.round(gross).toLocaleString()}`,
            currency: row.currency || "BDT",
            commission_fee: `৳${Math.round(fee).toLocaleString()}`,
            net_amount: `৳${Math.round(net).toLocaleString()}`,
            commission_balance: `৳${Math.round(net).toLocaleString()}`,
            status: normalizedStatus,
            requested_at: row.created_at || new Date().toISOString(),
            reference: row.reference || `PY-${String(row.id).slice(0, 6).toUpperCase()}`,
          };
        });
        setPayoutRequests(mappedPayouts);

        setGlobalPayments(
          commRows.map((row: any) => {
            const st: GlobalPaymentItem["status"] =
              row.status === "paid_out" || row.status === "completed"
                ? "Completed"
                : row.status === "on_hold" || row.status === "hold"
                ? "On Hold"
                : row.status === "reversed" || row.status === "failed"
                ? "Failed"
                : "Pending";
            return {
              id: row.id,
              invoiceRef: row.reference || `INV-${String(row.id).slice(0, 6).toUpperCase()}`,
              agencyName: agencyNameById.get(row.agency_id) || row.agency_name || "Agency Partner",
              date: (row.created_at || "").slice(0, 10),
              amount: `৳${Number(row.net_payout ?? row.amount ?? 0).toLocaleString()}`,
              status: st,
              iconName: st === "Completed" ? "check-circle" : st === "Failed" ? "times-circle" : "clock",
            };
          })
        );

        // Load FastAPI commission reports (best-effort; stays non-fatal if offline)
        try {
          const rep = await apiRequest<any>("/admin/commissions/reports", { retries: 0, timeoutMs: 4000 });
          setCommissionReport(rep);
        } catch {
          // Backend optional on standalone mobile preview
        }
      } catch (err) {
        console.warn("AgencyManagementScreen Supabase fetch:", err);
      } finally {
        setLoadingAgencies(false);
        setRefreshing(false);
      }
    },
    [selectedAgency]
  );

  // Load selected agency's documents, activity logs, and FastAPI wallet statement
  useEffect(() => {
    if (!selectedAgency?.id) {
      setAgencyDocs([]);
      setAgencyLogs([]);
      setWalletStatement(null);
      return;
    }
    setAdminNotesDraft(selectedAgency.adminNotes || "");
    let cancelled = false;

    const loadDetailsForAgency = async () => {
      try {
        const [docsRes, logsRes] = await Promise.all([
          supabase
            .from("agency_documents")
            .select("*")
            .eq("agency_id", selectedAgency.id)
            .order("created_at", { ascending: false }),
          supabase
            .from("agency_activity_logs")
            .select("*")
            .eq("agency_id", selectedAgency.id)
            .order("created_at", { ascending: false })
            .limit(20),
        ]);
        if (!cancelled) {
          setAgencyDocs(docsRes.data || []);
          setAgencyLogs(logsRes.data || []);
        }
      } catch (e) {
        console.warn("Agency doc/log load failed:", e);
      }

      try {
        const res = await apiRequest<any>(
          `/admin/agencies/${selectedAgency.id}/wallet-statement`,
          { retries: 0, timeoutMs: 4000 }
        );
        const stmt = res?.data ?? res;
        if (!cancelled && stmt) {
          setWalletStatement({
            available_paisa: Number(stmt.wallet?.available_paisa ?? Math.round((stmt.wallet?.available_bdt ?? 0) * 100)),
            pending_paisa: Number(stmt.wallet?.pending_paisa ?? Math.round((stmt.wallet?.pending_escrow_bdt ?? stmt.wallet?.pending_bdt ?? 0) * 100)),
            reserved_paisa: Number(stmt.wallet?.reserved_paisa ?? Math.round((stmt.wallet?.commission_earned_bdt ?? 0) * 100)),
            commission_rate: Number(stmt.agency?.commission_rate ?? selectedAgency.commissionRate ?? 10),
            statement: Array.isArray(stmt.statement)
              ? stmt.statement.map((row: any) => ({
                  id: row.id,
                  ref: row.reference || row.ref || String(row.id).slice(0, 8).toUpperCase(),
                  date: row.created_at || row.date || "",
                  amount_paisa: Math.round(Number(row.amount_bdt ?? 0) * 100),
                  status: row.status || "posted",
                  type: row.source || row.direction || "ledger",
                }))
              : [],
            staff: Array.isArray(stmt.staff) ? stmt.staff : [],
          });
        }
      } catch {
        if (!cancelled) setWalletStatement(null);
      }
    };

    loadDetailsForAgency();
    return () => {
      cancelled = true;
    };
  }, [selectedAgency?.id]);

  useEffect(() => {
    loadAgenciesFromSupabase(agencyPage, searchQuery);
  }, [agencyPage, loadAgenciesFromSupabase]);

  // Debounced search
  useEffect(() => {
    const timer = setTimeout(() => {
      setAgencyPage(1);
      loadAgenciesFromSupabase(1, searchQuery);
    }, 350);

    return () => clearTimeout(timer);
  }, [searchQuery, loadAgenciesFromSupabase]);

  // Realtime changes listener
  useEffect(() => {
    const channel = supabase
      .channel(`admin-agencies-${Math.random().toString(36).substring(2, 7)}`)
      .on("postgres_changes", { event: "*", schema: "public", table: "agencies" }, () => {
        loadAgenciesFromSupabase(agencyPage, searchQuery);
      })
      .subscribe();

    return () => {
      supabase.removeChannel(channel);
    };
  }, [agencyPage, searchQuery, loadAgenciesFromSupabase]);

  // Helper to open Double-Confirmation Security Modal
  const openSecurityModal = (
    actionType: "suspend" | "revoke_license" | "ban",
    targetAgency?: AgencyItem
  ) => {
    const ag = targetAgency || selectedAgency;
    if (!ag) return;
    setSecurityModal({
      visible: true,
      actionType,
      agency: ag,
      reason: "",
      confirmationPhrase: "",
      acknowledged: false,
      isSubmitting: false,
    });
  };

  const closeSecurityModal = () => {
    setSecurityModal((prev) => ({
      ...prev,
      visible: false,
      reason: "",
      confirmationPhrase: "",
      acknowledged: false,
      isSubmitting: false,
    }));
  };

  // Execute Destructive Action with mandatory audit logging (Requirement 2)
  const handleExecuteSecurityAction = async () => {
    const { actionType, agency, reason, acknowledged, confirmationPhrase } = securityModal;
    if (!agency || !admin) return;

    if (!reason.trim() || reason.trim().length < 5) {
      showLocalizedAlert(
        "Reason Required",
        "Please provide a detailed compliance/regulatory rationale (at least 5 characters)."
      );
      return;
    }

    if (!acknowledged) {
      showLocalizedAlert("Acknowledgement Required", "You must confirm compliance governance responsibility.");
      return;
    }

    if (confirmationPhrase.trim().toUpperCase() !== "CONFIRM") {
      showLocalizedAlert("Confirmation Phrase Required", "Please type 'CONFIRM' to authorize this critical action.");
      return;
    }

    setSecurityModal((prev) => ({ ...prev, isSubmitting: true }));
    const timestamp = new Date().toISOString();

    try {
      if (actionType === "suspend") {
        const cmdRes = await executeAdminCommand(
          new SuspendAgencyCommand(agency.id, reason.trim()),
          admin
        );
        if (!cmdRes.success) {
          showLocalizedAlert("Governance Block", cmdRes.error || "Failed to suspend agency.");
          return;
        }

        setAgenciesList((prev) =>
          prev.map((a) => (a.id === agency.id ? { ...a, status: "Suspended" } : a))
        );
        if (selectedAgency?.id === agency.id) {
          setSelectedAgency((prev) => (prev ? { ...prev, status: "Suspended" } : prev));
        }

        closeSecurityModal();
        showLocalizedAlert(
          "Agency Suspended",
          `${agency.name} operational privileges suspended. Atomic audit event logged to admin_activity_logs.`
        );
      } else if (actionType === "revoke_license") {
        const cmdRes = await executeAdminCommand(
          new SuspendAgencyCommand(agency.id, `Trade License Revoked: ${reason.trim()}`),
          admin
        );
        if (!cmdRes.success) {
          showLocalizedAlert("Governance Block", cmdRes.error || "Failed to revoke trade license.");
          return;
        }

        const { error: docErr } = await supabase
          .from("agency_documents")
          .update({
            is_verified: false,
          })
          .eq("agency_id", agency.id);
        if (docErr) {
          console.warn("Agency document update warning:", docErr.message);
        }

        setAgenciesList((prev) =>
          prev.map((a) => (a.id === agency.id ? { ...a, status: "Pending" } : a))
        );
        if (selectedAgency?.id === agency.id) {
          setSelectedAgency((prev) => (prev ? { ...prev, status: "Pending" } : prev));
        }

        closeSecurityModal();
        showLocalizedAlert(
          "Trade License Revoked",
          `Trade license for ${agency.name} has been REVOKED under compliance governance. Audit record persisted in admin_activity_logs.`
        );
      } else if (actionType === "ban") {
        const cmdRes = await executeAdminCommand(
          new SuspendAgencyCommand(agency.id, `PERMANENT BAN: ${reason.trim()}`),
          admin
        );
        if (!cmdRes.success) {
          showLocalizedAlert("Governance Block", cmdRes.error || "Failed to ban agency.");
          return;
        }

        await supabase
          .from("agency_admin_details")
          .update({
            is_banned: true,
            ban_reason: reason.trim(),
            ban_date: timestamp,
            verification_status: "banned",
            updated_at: timestamp,
          })
          .eq("agency_id", agency.id);

        setAgenciesList((prev) =>
          prev.map((a) => (a.id === agency.id ? { ...a, status: "Inactive" } : a))
        );
        if (selectedAgency?.id === agency.id) {
          setSelectedAgency((prev) => (prev ? { ...prev, status: "Inactive" } : prev));
        }

        closeSecurityModal();
        showLocalizedAlert("Agency Banned", `${agency.name} permanently banned and logged to admin_activity_logs.`);
      }
    } catch (err: any) {
      showLocalizedAlert("Mutation Error", err.message || "Failed to execute security mutation.");
    } finally {
      setSecurityModal((prev) => ({ ...prev, isSubmitting: false }));
    }
  };

  // Commission Tier Manager Handlers (Requirement 3)
  const handleSaveCommissionSplits = async () => {
    if (!admin || !canManageCommissions) {
      showLocalizedAlert("Governance Block", "Missing commission edit permission.");
      return;
    }
    const timestamp = new Date().toISOString();
    try {
      // Persist to FastAPI commission engine (versioned rules table) if available
      try {
        await apiRequest("/admin/commissions/rules", {
          method: "POST",
          retries: 0,
          timeoutMs: 4000,
          body: JSON.stringify({
            name:
              commissionScope === "global"
                ? `Global Base Split (${commissionRate.toFixed(1)}%)`
                : `${selectedAgency?.name || "Agency"} Custom Split (${commissionRate.toFixed(1)}%)`,
            rule_scope: commissionScope === "global" ? "global" : "agency",
            agency_id: commissionScope === "agency" ? selectedAgency?.id : null,
            percentage_rate: commissionRate,
            priority: commissionScope === "agency" ? 200 : 100,
            notes: commissionNotes,
            is_active: true,
          }),
        });
      } catch {
        // Fallback to Supabase settings/agency details when FastAPI is unavailable
      }

      if (commissionScope === "global") {
        await supabase.from("system_settings").upsert({
          setting_key: "commission_splits",
          setting_value: JSON.stringify({
            rate: `${commissionRate.toFixed(1)}%`,
            splits: verticalSplits,
            updated_by: admin.name || "Super Admin",
            updated_at: timestamp,
          }),
          updated_at: timestamp,
        });
      } else if (selectedAgency) {
        await supabase.from("agency_admin_details").upsert({
          agency_id: selectedAgency.id,
          commission_rate: commissionRate,
          updated_at: timestamp,
        });
      }

      await executeAdminCommand(
        new UpdateCommissionSplitCommand(
          {
            default_rate: `${commissionRate.toFixed(1)}%`,
            ...verticalSplits,
          },
          `Commission split updated to ${commissionRate.toFixed(1)}% (${commissionScope})`
        ),
        admin
      );

      showLocalizedAlert(
        "Commission Splits Saved",
        `Custom split ${commissionRate.toFixed(1)}% applied (${commissionScope === "global" ? "All Agencies" : selectedAgency?.name}) and logged.`
      );
    } catch (err: any) {
      showLocalizedAlert("Error", err.message || "Failed to persist commission configuration.");
    }
  };

  // Approve Agency Bank Payout Request (Requirement 3)
  const handleApprovePayout = async (payout: AgencyPayoutItem) => {
    if (!admin || !canManageCommissions) {
      showLocalizedAlert("Governance Block", "Missing payout approval permission.");
      return;
    }
    const timestamp = new Date().toISOString();
    try {
      await supabase
        .from("agency_commissions")
        .update({ status: "paid_out", updated_at: timestamp })
        .eq("id", payout.id);

      await supabase.from("agency_activity_logs").insert({
        agency_id: payout.agency_id,
        action: "payout_approved",
        details: `Settlement ${payout.reference} (${payout.net_amount}) approved by ${admin.name || "Admin"}`,
        severity: "info",
      });

      await executeAdminCommand(
        new ApprovePartnerPayoutCommand(payout.id, payout.net_amount, payout.agency_name),
        admin
      );

      setPayoutRequests((prev) =>
        prev.map((p) => (p.id === payout.id ? { ...p, status: "paid_out" } : p))
      );

      showLocalizedAlert(
        "Payout Disbursed",
        `Settlement of ${payout.net_amount} for ${payout.agency_name} approved for ${payout.bank_name} transfer.`
      );
    } catch (err: any) {
      showLocalizedAlert("Payout Error", err.message || "Failed to process bank settlement.");
    }
  };

  // Open cross-platform modal to reject Agency Bank Payout Request (replaces iOS-only Alert.prompt)
  const handleRejectPayout = (payout: AgencyPayoutItem) => {
    if (!admin || !canManageCommissions) {
      showLocalizedAlert("Governance Block", "Missing payout governance permission.");
      return;
    }
    setRejectPayoutModal({
      visible: true,
      payout,
      reason: "",
      submitting: false,
    });
  };

  const handleConfirmRejectPayout = async () => {
    const { payout, reason } = rejectPayoutModal;
    if (!payout) return;
    const auditReason = reason.trim() || "Compliance verification discrepancy";
    const timestamp = new Date().toISOString();
    setRejectPayoutModal((prev) => ({ ...prev, submitting: true }));
    try {
      await supabase
        .from("agency_commissions")
        .update({ status: "reversed", updated_at: timestamp })
        .eq("id", payout.id);

      await Promise.all([
        supabase.from("admin_activity_logs").insert({
          admin_id: admin?.id || null,
          action: "PARTNER_PAYOUT_REJECT",
          module: "commissions",
          entity_type: "agency_payout",
          entity_id: payout.id,
          details: {
            agency_name: payout.agency_name,
            amount: payout.amount,
            reason: auditReason,
            bank: payout.bank_name,
            timestamp,
          },
          created_at: timestamp,
        }),
        supabase.from("agency_activity_logs").insert({
          agency_id: payout.agency_id,
          action: "payout_rejected",
          details: `Payout ${payout.reference} rejected: ${auditReason}`,
          severity: "warning",
        }),
      ]);

      setPayoutRequests((prev) =>
        prev.map((p) => (p.id === payout.id ? { ...p, status: "rejected" } : p))
      );
      setRejectPayoutModal({ visible: false, payout: null, reason: "", submitting: false });
      showLocalizedAlert("Payout Rejected", "Request marked rejected and logged to audit logs.");
    } catch (err: any) {
      setRejectPayoutModal((prev) => ({ ...prev, submitting: false }));
      showLocalizedAlert("Error", err.message || "Failed to record rejection.");
    }
  };

  const handleSaveAdminNotes = async () => {
    if (!selectedAgency || !canEditAgency) {
      showLocalizedAlert("Governance Block", "Missing edit permission.");
      return;
    }
    setSavingAdminNotes(true);
    try {
      try {
        await apiRequest(`/admin/agencies/${selectedAgency.id}`, {
          method: "PATCH",
          retries: 0,
          timeoutMs: 4000,
          body: JSON.stringify({ admin_notes: adminNotesDraft }),
        });
      } catch {
        const { error } = await supabase
          .from("agencies")
          .update({ admin_notes: adminNotesDraft })
          .eq("id", selectedAgency.id);
        if (error) throw error;
      }
      await supabase.from("agency_activity_logs").insert({
        agency_id: selectedAgency.id,
        action: "admin_notes_updated",
        details: `Admin notes updated by ${admin?.name || "Admin"}`,
        severity: "info",
      });
      setSelectedAgency((prev) => (prev ? { ...prev, adminNotes: adminNotesDraft } : prev));
      setAgenciesList((prev) =>
        prev.map((a) => (a.id === selectedAgency.id ? { ...a, adminNotes: adminNotesDraft } : a))
      );
      showLocalizedAlert("Saved", "Admin notes saved and logged.");
    } catch (err: any) {
      showLocalizedAlert("Error", err.message || "Failed to save admin notes.");
    } finally {
      setSavingAdminNotes(false);
    }
  };

  const handleCreateAgencySubmit = async () => {
    if (!canEditAgency) {
      showLocalizedAlert("Governance Block", "Missing agency creation permission.");
      return;
    }
    if (!formAgencyName.trim() || !formEmailAddress.trim()) {
      showLocalizedAlert("Validation", "Agency Name and Email Address are required.");
      return;
    }
    setSubmittingNewAgency(true);
    try {
      try {
        await apiRequest("/admin/agencies", {
          method: "POST",
          retries: 0,
          timeoutMs: 5000,
          body: JSON.stringify({
            name: formAgencyName.trim(),
            email: formEmailAddress.trim(),
            phone: formContactNumber.trim() || undefined,
            country: formCountry,
            city: "Dhaka",
            tier: "Standard",
            verification_status: "pending",
          }),
        });
      } catch {
        const { data: created, error } = await supabase
          .from("agencies")
          .insert({
            name: formAgencyName.trim(),
            email: formEmailAddress.trim(),
            phone: formContactNumber.trim() || null,
            country: formCountry,
            type: formAgencyType,
            status: "pending",
            verification_status: licenseUploaded ? "under_review" : "pending",
          })
          .select("id")
          .single();
        if (error) throw error;
        if (created?.id) {
          await supabase.from("agency_activity_logs").insert({
            agency_id: created.id,
            action: "agency_created",
            details: `Agency onboarded by ${admin?.name || "Admin"}`,
            severity: "info",
          });
        }
      }

      setFormAgencyName("");
      setFormEmailAddress("");
      setFormContactNumber("");
      setLicenseUploaded(false);
      setAddStep(1);
      await loadAgenciesFromSupabase(1, searchQuery);
      showLocalizedAlert("Agency Created", "Partner agency persisted and queued for verification.");
      goBack();
    } catch (err: any) {
      showLocalizedAlert("Creation Error", err.message || "Failed to create agency.");
    } finally {
      setSubmittingNewAgency(false);
    }
  };

  // Add Agency Form State
  const [addStep, setAddStep] = useState<1 | 2 | 3>(1);
  const [formAgencyName, setFormAgencyName] = useState("");
  const [formEmailAddress, setFormEmailAddress] = useState("");
  const [formContactNumber, setFormContactNumber] = useState("");
  const [formCountry, setFormCountry] = useState("ae");
  const [formAgencyType, setFormAgencyType] = useState("travel");
  const [licenseUploaded, setLicenseUploaded] = useState(false);

  // New Ad Campaign Form State
  const [createAdModalVisible, setCreateAdModalVisible] = useState(false);
  const [newAdTitle, setNewAdTitle] = useState("");
  const [newAdType, setNewAdType] = useState<"Banner Ad" | "Sponsored Package" | "Video Ad">("Banner Ad");
  const [newAdBudget, setNewAdBudget] = useState("$100/day");
  const [newAdTargetPackage, setNewAdTargetPackage] = useState("");

  // Modals state
  const [addAgencyModalVisible, setAddAgencyModalVisible] = useState(false);
  const [suspendModalVisible, setSuspendModalVisible] = useState(false);
  const [filterModalVisible, setFilterModalVisible] = useState(false);
  const [countryPickerVisible, setCountryPickerVisible] = useState(false);
  const [typePickerVisible, setTypePickerVisible] = useState(false);
  const [supportModalVisible, setSupportModalVisible] = useState(false);

  // Form states for Modal
  const [newAgencyName, setNewAgencyName] = useState("");
  const [newAgencyLocation, setNewAgencyLocation] = useState("");
  const [newAgencyOwner, setNewAgencyOwner] = useState("");
  const [newAgencyPhone, setNewAgencyPhone] = useState("");
  const [suspendReason, setSuspendReason] = useState("");

  const navigateTo = (screen: SubScreenType, agency?: AgencyItem) => {
    setScreenStack((prev) => [...prev, currentScreen]);
    if (agency) setSelectedAgency(agency);
    setCurrentScreen(screen);
  };

  const goBack = () => {
    if (screenStack.length > 0) {
      const prev = screenStack[screenStack.length - 1];
      setScreenStack((stack) => stack.slice(0, stack.length - 1));
      setCurrentScreen(prev);
    } else {
      setCurrentScreen("dashboard");
    }
  };

  const handleCall = (phone: string) => {
    openLink(`tel:${phone}`, { label: "ফোন নম্বর", copyValue: phone });
  };

  const handleConfirmSuspend = async () => {
    if (!suspendReason.trim()) {
      showLocalizedAlert("Required", "Please provide a reason for suspension.");
      return;
    }
    if (!admin) {
      showLocalizedAlert("Error", "No active administrative context.");
      return;
    }

    const cmdResult = await executeAdminCommand(
      new SuspendAgencyCommand(selectedAgency.id, suspendReason),
      admin
    );

    if (cmdResult.success) {
      setAgenciesList((prev) =>
        prev.map((a) => (a.id === selectedAgency.id ? { ...a, status: "Suspended" } : a))
      );
      setSelectedAgency((prev) => ({ ...prev, status: "Suspended" }));
      setSuspendModalVisible(false);
      setSuspendReason("");
      showLocalizedAlert("Audit Logged", `${selectedAgency.name} suspended and logged to admin_activity_logs.`);
    } else {
      showLocalizedAlert("Governance Block", cmdResult.error || "Failed to suspend agency.");
    }
  };

  const handleVerifyAgency = async (agency: AgencyItem) => {
    if (!admin) return;
    const cmdResult = await executeAdminCommand(
      new VerifyAgencyCommand(agency.id),
      admin
    );

    if (cmdResult.success) {
      setAgenciesList((prev) =>
        prev.map((a) => (a.id === agency.id ? { ...a, status: "Verified" } : a))
      );
      if (selectedAgency?.id === agency.id) {
        setSelectedAgency((prev) => ({ ...prev, status: "Verified" }));
      }
      showLocalizedAlert("Audit Logged", `${agency.name} verified and logged to admin_activity_logs.`);
    } else {
      showLocalizedAlert("Governance Block", cmdResult.error || "Failed to verify agency.");
    }
  };

  const handleReactivateAgency = async (agency: AgencyItem) => {
    if (!admin) return;
    const cmdResult = await executeAdminCommand(
      new ReactivateAgencyCommand(agency.id),
      admin
    );

    if (cmdResult.success) {
      setAgenciesList((prev) =>
        prev.map((a) => (a.id === agency.id ? { ...a, status: "Verified" } : a))
      );
      if (selectedAgency?.id === agency.id) {
        setSelectedAgency((prev) => ({ ...prev, status: "Verified" }));
      }
      showLocalizedAlert("Audit Logged", `${agency.name} reactivated and logged to admin_activity_logs.`);
    } else {
      showLocalizedAlert("Governance Block", cmdResult.error || "Failed to reactivate agency.");
    }
  };

  const handleCreateAdCampaign = () => {
    if (!newAdTitle.trim()) {
      showLocalizedAlert("Required", "Please enter a campaign title.");
      return;
    }

    const newAd: AgencyAdCard = {
      id: `ad-${Date.now()}`,
      title: newAdTitle.trim(),
      adType: newAdType,
      packageName: newAdTargetPackage.trim() || `${selectedAgency.name} Featured Package`,
      agencyName: selectedAgency.name,
      status: "Active",
      dailyBudget: newAdBudget,
      impressions: "1,200",
      clicks: "140",
      ctr: "11.6%",
      totalSpent: "$100.00",
    };

    setAgencyAdsList((prev) => [newAd, ...prev]);
    setCreateAdModalVisible(false);
    setNewAdTitle("");
    setNewAdTargetPackage("");
    showLocalizedAlert("Ad Campaign Created", `'${newAd.title}' is now active for ${selectedAgency.name}.`);
  };

  const handleToggleAdStatus = (adId: string) => {
    setAgencyAdsList((prev) =>
      prev.map((ad) =>
        ad.id === adId
          ? { ...ad, status: ad.status === "Active" ? "Paused" : "Active" }
          : ad
      )
    );
  };

  // --------------------------------------------------------------------------
  // 1. DASHBOARD SCREEN (QUICK ACTION "ADS" -> OVERALL ALL AGENCIES' ADS)
  // --------------------------------------------------------------------------
  const renderDashboard = () => {
    const totalAgencyPages = Math.max(1, Math.ceil(totalAgenciesCount / AGENCY_PAGE_SIZE));
    const paginatedAgencies = agenciesList;

    return (
      <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
        {/* Header with Add Agency Button */}
        <View style={styles.headerWithBtn}>
          <View>
            <Text style={styles.headerTitle}>
              {mode === "operations" ? "Agency Operations & Wallets" : "Agency Management"}
            </Text>
            <Text style={styles.headerSubtitle}>
              {mode === "operations"
                ? "Unified B2B Wallets, Activity Logs & Payout Queue"
                : "Partner Operations Center"}
            </Text>
          </View>

          {canEditAgency && (
            <TouchableOpacity
              style={styles.primaryAddBtnHeader}
              onPress={() => navigateTo("add_agency")}
            >
              <FontAwesome5 name="plus" size={12} color="#ffffff" style={{ marginEnd: 6 }} />
              <Text style={styles.primaryAddBtnHeaderText}>Add Agency</Text>
            </TouchableOpacity>
          )}
        </View>

        {/* Stats Overview */}
        <View style={styles.statsSection}>
          <View style={styles.statsGrid}>
            <View style={styles.mainStatCard}>
              <View>
                <Text style={styles.statLabel}>Active Agencies</Text>
                <Text style={styles.mainStatValue}>{agencyOverviewStats.active}</Text>
              </View>
              <View style={styles.trendRow}>
                <Ionicons name="trending-up" size={14} color="#047857" />
                <Text style={styles.trendText}> {agencyOverviewStats.thisMonth} This Month</Text>
              </View>
            </View>

            <View style={styles.smallStatsColumn}>
              <TouchableOpacity
                style={styles.smallStatCard}
                onPress={() => setStatusFilter("Verified")}
              >
                <View style={styles.statIconRow}>
                  <Ionicons name="checkmark-circle-outline" size={16} color="#047857" />
                  <Text style={styles.smallStatLabel}>Verified</Text>
                </View>
                <Text style={styles.smallStatValue}>{agencyOverviewStats.verified}</Text>
              </TouchableOpacity>

              <TouchableOpacity
                style={styles.smallStatCard}
                onPress={() => setStatusFilter("Pending")}
              >
                <View style={styles.statIconRow}>
                  <Ionicons name="time-outline" size={16} color="#f97316" />
                  <Text style={styles.smallStatLabel}>Pending</Text>
                </View>
                <Text style={styles.smallStatValue}>{agencyOverviewStats.pending}</Text>
              </TouchableOpacity>
            </View>
          </View>

          <View style={[styles.statsGrid, { marginTop: 10 }]}>
            <TouchableOpacity
              style={[styles.smallStatCard, { flex: 1, marginEnd: 6 }]}
              onPress={() => setStatusFilter("Suspended")}
            >
              <View style={styles.statIconRow}>
                <Ionicons name="close-circle-outline" size={16} color="#ef4444" />
                <Text style={styles.smallStatLabel}>Suspended</Text>
              </View>
              <Text style={styles.smallStatValue}>{agencyOverviewStats.suspended}</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.smallStatCard, { flex: 1, marginStart: 6 }]}
              onPress={() => setStatusFilter("All")}
            >
              <View style={styles.statIconRow}>
                <Ionicons name="pause-circle-outline" size={16} color="#94a3b8" />
                <Text style={styles.smallStatLabel}>Inactive</Text>
              </View>
              <Text style={styles.smallStatValue}>{agencyOverviewStats.inactive}</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Quick Actions Bar */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Quick Governance Actions</Text>
          <View style={styles.quickActionsGrid}>
            <TouchableOpacity
              style={styles.quickActionBtn}
              onPress={() => navigateTo("commission_tiers")}
            >
              <View style={[styles.quickActionIconCircle, { backgroundColor: "#fef3c7" }]}>
                <FontAwesome5 name="percentage" size={16} color="#b45309" />
              </View>
              <Text style={styles.quickActionLabel}>Commissions</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.quickActionBtn}
              onPress={() => navigateTo("verification")}
            >
              <View style={[styles.quickActionIconCircle, { backgroundColor: "#d1fae5" }]}>
                <FontAwesome5 name="user-check" size={16} color="#047857" />
              </View>
              <Text style={styles.quickActionLabel}>Vetting</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.quickActionBtn}
              onPress={() => navigateTo("contracts")}
            >
              <View style={[styles.quickActionIconCircle, { backgroundColor: "#f3e8ff" }]}>
                <FontAwesome5 name="file-contract" size={16} color="#7e22ce" />
              </View>
              <Text style={styles.quickActionLabel}>Contracts</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.quickActionBtn}
              onPress={() => {
                setPayoutTab("pending");
                navigateTo("commission_tiers");
              }}
            >
              <View style={[styles.quickActionIconCircle, { backgroundColor: "#ffedd5" }]}>
                <FontAwesome5 name="university" size={16} color="#c2410c" />
              </View>
              <Text style={styles.quickActionLabel}>Payouts</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.quickActionBtn}
              onPress={() => navigateTo("support_center")}
            >
              <View style={[styles.quickActionIconCircle, { backgroundColor: "#e0e7ff" }]}>
                <FontAwesome5 name="headset" size={16} color="#4338ca" />
              </View>
              <Text style={styles.quickActionLabel}>Support</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Top Priority Section */}
        <View style={styles.section}>
          <View style={styles.sectionHeaderRow}>
            <Text style={styles.sectionTitle}>Top Governance Priority</Text>
            <TouchableOpacity onPress={() => navigateTo("verification")}>
              <Text style={styles.linkText}>View All</Text>
            </TouchableOpacity>
          </View>

          <View style={styles.priorityCard}>
            <TouchableOpacity
              style={styles.priorityItem}
              onPress={() => {
                setPayoutTab("pending");
                navigateTo("commission_tiers");
              }}
            >
              <View style={styles.priorityLeft}>
                <View style={[styles.priorityIconCircle, { backgroundColor: "#ecfdf5" }]}>
                  <FontAwesome5 name="university" size={14} color="#047857" />
                </View>
                <Text style={styles.priorityBoldCount}>
                  {payoutRequests.filter((p) => p.status === "pending").length}
                </Text>
                <Text style={styles.priorityText}>Agency Bank Payouts Awaiting Review</Text>
              </View>
              <RTLIcon name="chevron-forward" size={18} color="#94a3b8" />
            </TouchableOpacity>

            <View style={styles.divider} />

            <TouchableOpacity
              style={styles.priorityItem}
              onPress={() => navigateTo("verification")}
            >
              <View style={styles.priorityLeft}>
                <View style={[styles.priorityIconCircle, { backgroundColor: "#ffedd5" }]}>
                  <FontAwesome5 name="shield-alt" size={14} color="#c2410c" />
                </View>
                <Text style={styles.priorityBoldCount}>
                  {agenciesList.filter((a) => a.status === "Pending").length}
                </Text>
                <Text style={styles.priorityText}>Agencies Waiting Trade License Vetting</Text>
              </View>
              <RTLIcon name="chevron-forward" size={18} color="#94a3b8" />
            </TouchableOpacity>

            <View style={styles.divider} />

            <TouchableOpacity
              style={styles.priorityItem}
              onPress={() => {
                if (selectedAgency) openSecurityModal("suspend", selectedAgency);
                else showLocalizedAlert("Select Agency", "Select an agency from the directory.");
              }}
            >
              <View style={styles.priorityLeft}>
                <View style={[styles.priorityIconCircle, { backgroundColor: "#fee2e2" }]}>
                  <FontAwesome5 name="ban" size={14} color="#ef4444" />
                </View>
                <Text style={styles.priorityBoldCount}>
                  {agenciesList.filter((a) => a.status === "Suspended").length}
                </Text>
                <Text style={styles.priorityText}>Suspended Agencies Monitored</Text>
              </View>
              <RTLIcon name="chevron-forward" size={18} color="#94a3b8" />
            </TouchableOpacity>
          </View>
        </View>

        {/* Agency Directory */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>Agency Directory</Text>

          {/* Search & Filter */}
          <View style={styles.searchFilterRow}>
            <View style={styles.searchContainer}>
              <Ionicons name="search-outline" size={18} color="#94a3b8" style={{ marginEnd: 8 }} />
              <TextInput
                style={styles.searchInput}
                placeholder="Search by name, email, or trade license #..."
                placeholderTextColor="#94a3b8"
                value={searchQuery}
                onChangeText={setSearchQuery}
              />
            </View>
            <TouchableOpacity
              style={styles.filterBtn}
              onPress={() => setFilterModalVisible(true)}
            >
              <Ionicons name="filter-outline" size={16} color="#334155" />
              <Text style={styles.filterBtnText}> Filter</Text>
            </TouchableOpacity>
          </View>

          {/* Active Filter Badge */}
          {statusFilter !== "All" && (
            <View style={styles.activeFilterContainer}>
              <Text style={styles.activeFilterText}>Filter: {statusFilter}</Text>
              <TouchableOpacity onPress={() => setStatusFilter("All")}>
                <Ionicons name="close-circle" size={16} color="#047857" />
              </TouchableOpacity>
            </View>
          )}

          {/* Agency Cards */}
          {paginatedAgencies.map((agency) => (
            <TouchableOpacity
              key={agency.id}
              style={styles.agencyDirectoryCard}
              onPress={() => navigateTo("details", agency)}
            >
              <View style={styles.agencyCardHeader}>
                <View style={styles.agencyAvatarContainer}>
                  <View style={styles.agencyAvatarBg}>
                    <Text style={styles.agencyAvatarChar}>{agency.avatarText}</Text>
                  </View>
                  <View>
                    <View style={styles.nameBadgeRow}>
                      <Text style={styles.agencyDirectoryName}>{agency.name}</Text>
                      <View
                        style={[
                          styles.statusBadge,
                          {
                            backgroundColor:
                              agency.status === "Verified"
                                ? "#d1fae5"
                                : agency.status === "Suspended"
                                ? "#fee2e2"
                                : "#ffedd5",
                          },
                        ]}
                      >
                        <Text
                          style={[
                            styles.statusBadgeText,
                            {
                              color:
                                agency.status === "Verified"
                                  ? "#047857"
                                  : agency.status === "Suspended"
                                  ? "#ef4444"
                                  : "#c2410c",
                            },
                          ]}
                        >
                          {agency.status}
                        </Text>
                      </View>
                    </View>

                    <View style={styles.ratingRow}>
                      <Ionicons name="star" size={12} color="#eab308" />
                      <Text style={styles.ratingText}> {agency.rating}</Text>
                    </View>

                    <View style={styles.locationRow}>
                      <Ionicons name="location-outline" size={12} color="#64748b" />
                      <Text style={styles.locationText}> {agency.location}</Text>
                    </View>
                  </View>
                </View>
                <RTLIcon name="chevron-forward" size={18} color="#94a3b8" />
              </View>

              <View style={styles.agencyCardMetricsRow}>
                <View>
                  <Text style={styles.metricLabel}>Revenue</Text>
                  <Text style={styles.metricValue}>{agency.revenue}</Text>
                </View>
                <View>
                  <Text style={styles.metricLabel}>Bookings</Text>
                  <Text style={styles.metricValue}>{agency.bookings}</Text>
                </View>
              </View>
            </TouchableOpacity>
          ))}

          <View style={styles.cursorMetaRow}>
            <Text style={styles.cursorMetaText}>
              25-Item Cursor • Showing {(agencyPage - 1) * AGENCY_PAGE_SIZE + 1} -{" "}
              {Math.min(agencyPage * AGENCY_PAGE_SIZE, totalAgenciesCount || agenciesList.length)} of{" "}
              {totalAgenciesCount || agenciesList.length}
            </Text>
          </View>

          <AdminPagination
            currentPage={agencyPage}
            totalPages={totalAgencyPages}
            totalItems={totalAgenciesCount || agenciesList.length}
            pageSize={AGENCY_PAGE_SIZE}
            onPageChange={(p) => setAgencyPage(p)}
          />

          <TouchableOpacity
            style={styles.viewAllDarkBtn}
            onPress={() => {
              setStatusFilter("All");
              setSearchQuery("");
              showLocalizedAlert("Agencies Directory", `Showing all ${agenciesList.length} partner agencies.`);
            }}
          >
            <Text style={styles.viewAllDarkBtnText}>View All Agencies</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    );
  };

  // --------------------------------------------------------------------------
  // 5. GLOBAL PLATFORM ADVERTISEMENTS SCREEN (OVERALL ALL AGENCIES)
  // --------------------------------------------------------------------------
  const renderGlobalAds = () => {
    const filteredAds = agencyAdsList.filter((ad) => {
      if (adFilterTab === "Active") return ad.status === "Active";
      if (adFilterTab === "Sponsored Packages") return ad.adType === "Sponsored Package";
      if (adFilterTab === "Banner Ads") return ad.adType === "Banner Ad";
      if (adFilterTab === "Paused") return ad.status === "Paused";
      return true;
    });

    return (
      <View style={{ flex: 1, backgroundColor: "#fff" }}>
        {/* Header */}
        <View style={styles.subHeader}>
          <TouchableOpacity onPress={goBack} style={styles.backBtn}>
            <RTLIcon name="arrow-back" size={20} color="#0f172a" />
          </TouchableOpacity>
          <View>
            <Text style={styles.subHeaderTitle}>Platform Advertisements</Text>
            <Text style={{ fontSize: 12, color: "#64748b" }}>Overall All Partner Agencies</Text>
          </View>
          <TouchableOpacity
            style={styles.moreBtn}
            onPress={() => setCreateAdModalVisible(true)}
          >
            <Ionicons name="add-circle-outline" size={22} color="#7e22ce" />
          </TouchableOpacity>
        </View>

        <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
          {/* Overall Platform Metrics Grid */}
          <View style={styles.keyMetricsGrid}>
            <View style={[styles.keyMetricCard, { backgroundColor: "#f3e8ff" }]}>
              <Text style={[styles.keyMetricLabel, { color: "#7e22ce" }]}>Total Active Ads</Text>
              <Text style={styles.keyMetricValue}>{agencyAdsList.length} Campaigns</Text>
            </View>
            <View style={[styles.keyMetricCard, { backgroundColor: "#ecfdf5" }]}>
              <Text style={[styles.keyMetricLabel, { color: "#047857" }]}>Platform Impressions</Text>
              <Text style={styles.keyMetricValue}>450.2K</Text>
            </View>
            <View style={[styles.keyMetricCard, { backgroundColor: "#eff6ff" }]}>
              <Text style={[styles.keyMetricLabel, { color: "#1d4ed8" }]}>Total Ad Revenue</Text>
              <Text style={styles.keyMetricValue}>$12,450.00</Text>
            </View>
          </View>

          {/* Filter Pills */}
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 16 }}>
            {(["All", "Active", "Sponsored Packages", "Banner Ads", "Paused"] as const).map((tab) => (
              <TouchableOpacity
                key={tab}
                style={[
                  styles.filterChip,
                  adFilterTab === tab && { backgroundColor: "#7e22ce" },
                ]}
                onPress={() => setAdFilterTab(tab)}
              >
                <Text
                  style={[
                    styles.filterChipText,
                    adFilterTab === tab && { color: "#ffffff" },
                  ]}
                >
                  {tab}
                </Text>
              </TouchableOpacity>
            ))}
          </ScrollView>

          {/* All Agency Advertisement Cards */}
          {filteredAds.map((ad) => (
            <View key={ad.id} style={styles.agencyDirectoryCard}>
              <View style={styles.agencyCardHeader}>
                <View style={{ flex: 1 }}>
                  <View style={styles.nameBadgeRow}>
                    <Text style={styles.agencyDirectoryName}>{ad.title}</Text>
                    <View
                      style={[
                        styles.statusBadge,
                        {
                          backgroundColor: ad.status === "Active" ? "#d1fae5" : "#fee2e2",
                        },
                      ]}
                    >
                      <Text
                        style={[
                          styles.statusBadgeText,
                          {
                            color: ad.status === "Active" ? "#047857" : "#ef4444",
                          },
                        ]}
                      >
                        {ad.status}
                      </Text>
                    </View>
                  </View>

                  <View style={{ flexDirection: "row", alignItems: "center", marginTop: 4 }}>
                    <Ionicons name="business" size={12} color="#047857" style={{ marginEnd: 4 }} />
                    <Text style={{ fontSize: 12, fontWeight: "600", color: "#047857" }}>
                      {ad.agencyName}
                    </Text>
                  </View>

                  <Text style={{ fontSize: 12, color: "#7e22ce", fontWeight: "600", marginTop: 2 }}>
                    Type: {ad.adType} • Budget: {ad.dailyBudget}
                  </Text>
                  <Text style={{ fontSize: 12, color: "#64748b", marginTop: 2 }}>
                    Target Package: {ad.packageName}
                  </Text>
                </View>
              </View>

              {/* Metrics Row */}
              <View style={styles.agencyCardMetricsRow}>
                <View>
                  <Text style={styles.metricLabel}>Impressions</Text>
                  <Text style={styles.metricValue}>{ad.impressions}</Text>
                </View>
                <View>
                  <Text style={styles.metricLabel}>Clicks / CTR</Text>
                  <Text style={styles.metricValue}>
                    {ad.clicks} ({ad.ctr})
                  </Text>
                </View>
                <View>
                  <Text style={styles.metricLabel}>Total Spent</Text>
                  <Text style={styles.metricValue}>{ad.totalSpent}</Text>
                </View>
              </View>

              {/* Action Buttons */}
              <View style={{ flexDirection: "row", gap: 8, marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: "#f8fafc" }}>
                <TouchableOpacity
                  style={{
                    flex: 1,
                    backgroundColor: ad.status === "Active" ? "#fee2e2" : "#d1fae5",
                    paddingVertical: 8,
                    borderRadius: 8,
                    alignItems: "center",
                  }}
                  onPress={() => handleToggleAdStatus(ad.id)}
                >
                  <Text style={{ fontSize: 12, fontWeight: "600", color: ad.status === "Active" ? "#ef4444" : "#047857" }}>
                    {ad.status === "Active" ? "Pause Campaign" : "Resume Campaign"}
                  </Text>
                </TouchableOpacity>

                <TouchableOpacity
                  style={{
                    flex: 1,
                    backgroundColor: "#f1f5f9",
                    paddingVertical: 8,
                    borderRadius: 8,
                    alignItems: "center",
                  }}
                  onPress={() => showLocalizedAlert("Edit Ad", `Editing parameters for ${ad.title}`)}
                >
                  <Text style={{ fontSize: 12, fontWeight: "600", color: "#334155" }}>
                    Edit Ad
                  </Text>
                </TouchableOpacity>
              </View>
            </View>
          ))}
        </ScrollView>

        <View style={styles.bottomFixedBtnContainer}>
          <TouchableOpacity
            style={[styles.bottomFixedBtn, { backgroundColor: "#7e22ce" }]}
            onPress={() => setCreateAdModalVisible(true)}
          >
            <Text style={styles.bottomFixedBtnText}>+ Create Platform Ad Campaign</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  };

  // --------------------------------------------------------------------------
  // 12. FULL SUPPORT CENTER SCREEN FLOW
  // --------------------------------------------------------------------------
  const renderSupportCenterFlow = () => (
    <View style={{ flex: 1, backgroundColor: "#ffffff" }}>
      <View style={styles.subHeader}>
        <TouchableOpacity onPress={goBack} style={styles.backBtn}>
          <RTLIcon name="arrow-back" size={20} color="#0f172a" />
        </TouchableOpacity>
        <Text style={styles.subHeaderTitle}>Support Center Flow</Text>
        <TouchableOpacity style={styles.moreBtn}>
          <Ionicons name="ellipsis-horizontal" size={20} color="#0f172a" />
        </TouchableOpacity>
      </View>
      <View style={{ flex: 1 }}>
        <SupportCenterScreen />
      </View>
    </View>
  );

  // --------------------------------------------------------------------------
  // 2. AGENCY DETAILS SCREEN
  // --------------------------------------------------------------------------
  const renderDetails = () => (
    <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
      <View style={styles.subHeader}>
        <TouchableOpacity onPress={goBack} style={styles.backBtn}>
          <RTLIcon name="arrow-back" size={20} color="#0f172a" />
        </TouchableOpacity>
        <Text style={styles.subHeaderTitle}>Agency Details</Text>
        <TouchableOpacity
          style={styles.moreBtn}
          onPress={() =>
            showLocalizedAlert("Agency Actions", `Manage settings for ${selectedAgency.name}`, [
              { text: "Edit Profile", onPress: () => setAddAgencyModalVisible(true) },
              { text: "View Documents", onPress: () => navigateTo("documents") },
              { text: "View Advertisements", onPress: () => navigateTo("agency_ads") },
              { text: "Close", style: "cancel" },
            ])
          }
        >
          <Ionicons name="ellipsis-horizontal" size={20} color="#0f172a" />
        </TouchableOpacity>
      </View>

      {/* Profile Header */}
      <View style={styles.profileSection}>
        <View style={styles.profileAvatarLarge}>
          <Text style={styles.profileAvatarText}>{selectedAgency.avatarText}</Text>
        </View>
        <View style={styles.profileInfo}>
          <Text style={styles.profileName}>{selectedAgency.name}</Text>
          <View style={styles.ratingRow}>
            <Ionicons name="star" size={14} color="#eab308" />
            <Text style={styles.profileRatingText}>
              {" "}
              {selectedAgency.rating}{" "}
              <Text style={styles.profileReviewCount}>
                ({selectedAgency.reviewsCount} Reviews)
              </Text>
            </Text>
          </View>
          <View
            style={[
              styles.verifiedBadgeInline,
              {
                backgroundColor:
                  selectedAgency.status === "Verified"
                    ? "#d1fae5"
                    : selectedAgency.status === "Suspended"
                    ? "#fee2e2"
                    : "#ffedd5",
              },
            ]}
          >
            <Ionicons
              name={selectedAgency.status === "Verified" ? "checkmark-circle" : "alert-circle"}
              size={12}
              color={selectedAgency.status === "Verified" ? "#047857" : "#ef4444"}
            />
            <Text
              style={[
                styles.verifiedBadgeInlineText,
                { color: selectedAgency.status === "Verified" ? "#047857" : "#ef4444" },
              ]}
            >
              {" "}
              {selectedAgency.status} Agency
            </Text>
          </View>
          <Text style={styles.profileLocation}>
            <Ionicons name="location-outline" size={12} color="#64748b" />{" "}
            {selectedAgency.location}
          </Text>
          <Text style={styles.profileIdText}>ID: {selectedAgency.agencyId}</Text>
        </View>
        <TouchableOpacity
          style={styles.editBtn}
          onPress={() => {
            setNewAgencyName(selectedAgency.name);
            setNewAgencyLocation(selectedAgency.location);
            setNewAgencyOwner(selectedAgency.ownerName);
            setNewAgencyPhone(selectedAgency.ownerPhone);
            setAddAgencyModalVisible(true);
          }}
        >
          <Text style={styles.editBtnText}>Edit</Text>
        </TouchableOpacity>
      </View>

      {/* Key Metrics Grid */}
      <View style={styles.keyMetricsGrid}>
        <View style={styles.keyMetricCard}>
          <Text style={styles.keyMetricLabel}>Revenue</Text>
          <Text style={styles.keyMetricValue}>{selectedAgency.revenue}</Text>
          <Text style={styles.keyMetricTrend}>
            <Ionicons name="arrow-up" size={10} color="#047857" /> 18%
          </Text>
        </View>

        <View style={styles.keyMetricCard}>
          <Text style={styles.keyMetricLabel}>Bookings</Text>
          <Text style={styles.keyMetricValue}>{selectedAgency.bookings}</Text>
          <Text style={styles.keyMetricTrend}>
            <Ionicons name="arrow-up" size={10} color="#047857" /> 12%
          </Text>
        </View>

        <View style={styles.keyMetricCard}>
          <Text style={styles.keyMetricLabel}>Customers</Text>
          <Text style={styles.keyMetricValue}>{selectedAgency.customers}</Text>
          <Text style={styles.keyMetricTrend}>
            <Ionicons name="arrow-up" size={10} color="#047857" /> 16%
          </Text>
        </View>
      </View>

      {/* Performance Stats */}
      <View style={styles.performanceRow}>
        <View style={styles.performanceCol}>
          <Text style={styles.perfLabel}>Response Time</Text>
          <Text style={styles.perfVal}>{selectedAgency.responseTime}</Text>
        </View>
        <View style={styles.performanceCol}>
          <Text style={styles.perfLabel}>Acceptance Rate</Text>
          <Text style={styles.perfVal}>{selectedAgency.acceptanceRate}</Text>
        </View>
        <View style={styles.performanceCol}>
          <Text style={styles.perfLabel}>Cancellation Rate</Text>
          <Text style={styles.perfVal}>{selectedAgency.cancellationRate}</Text>
        </View>
      </View>

      {/* Quick Governance & Compliance Actions */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Operations & Analytics</Text>
        <View style={styles.quickActions4Grid}>
          <TouchableOpacity
            style={styles.quickAction4Btn}
            onPress={() => navigateTo("commission_tiers")}
          >
            <View style={[styles.quickAction4Icon, { backgroundColor: "#fef3c7" }]}>
              <FontAwesome5 name="percentage" size={16} color="#b45309" />
            </View>
            <Text style={styles.quickAction4Text}>Commissions</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.quickAction4Btn}
            onPress={() => navigateTo("agency_payments")}
          >
            <View style={[styles.quickAction4Icon, { backgroundColor: "#ffedd5" }]}>
              <FontAwesome5 name="credit-card" size={16} color="#c2410c" />
            </View>
            <Text style={styles.quickAction4Text}>Payments</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.quickAction4Btn}
            onPress={() => navigateTo("analytics")}
          >
            <View style={[styles.quickAction4Icon, { backgroundColor: "#dbeafe" }]}>
              <FontAwesome5 name="chart-bar" size={16} color="#1d4ed8" />
            </View>
            <Text style={styles.quickAction4Text}>Analytics</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.quickAction4Btn}
            onPress={() => navigateTo("agency_ads")}
          >
            <View style={[styles.quickAction4Icon, { backgroundColor: "#f3e8ff" }]}>
              <FontAwesome5 name="ad" size={16} color="#7e22ce" />
            </View>
            <Text style={styles.quickAction4Text}>Advertisement</Text>
          </TouchableOpacity>
        </View>
      </View>

      {/* Compliance Sanctions & Security Controls (Double-Confirmation Modal Trigger) */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Compliance & Security Sanctions</Text>
        <View style={styles.quickActions4Grid}>
          <TouchableOpacity
            style={styles.quickAction4Btn}
            onPress={() => openSecurityModal("suspend", selectedAgency)}
          >
            <View style={[styles.quickAction4Icon, { backgroundColor: "#ffedd5" }]}>
              <FontAwesome5 name="pause-circle" size={16} color="#c2410c" />
            </View>
            <Text style={styles.quickAction4Text}>
              {selectedAgency.status === "Suspended" ? "Suspended" : "Suspend"}
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.quickAction4Btn}
            onPress={() => openSecurityModal("revoke_license", selectedAgency)}
          >
            <View style={[styles.quickAction4Icon, { backgroundColor: "#fee2e2" }]}>
              <FontAwesome5 name="file-excel" size={16} color="#b91c1c" />
            </View>
            <Text style={styles.quickAction4Text}>Revoke Lic</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.quickAction4Btn}
            onPress={() => openSecurityModal("ban", selectedAgency)}
          >
            <View style={[styles.quickAction4Icon, { backgroundColor: "#fee2e2" }]}>
              <FontAwesome5 name="ban" size={16} color="#ef4444" />
            </View>
            <Text style={styles.quickAction4Text}>Ban Agency</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.quickAction4Btn}
            onPress={() => handleVerifyAgency(selectedAgency)}
          >
            <View style={[styles.quickAction4Icon, { backgroundColor: "#d1fae5" }]}>
              <FontAwesome5 name="check-double" size={16} color="#047857" />
            </View>
            <Text style={styles.quickAction4Text}>Verify</Text>
          </TouchableOpacity>
        </View>
      </View>

      {/* Business Information */}
      <View style={styles.section}>
        <View style={styles.sectionHeaderRow}>
          <Text style={styles.sectionTitle}>Business Information</Text>
          <TouchableOpacity onPress={() => navigateTo("documents")}>
            <Text style={styles.linkText}>Documents</Text>
          </TouchableOpacity>
        </View>
        <View style={styles.bizCard}>
          <View style={styles.bizRow}>
            <Text style={styles.bizLabel}>License</Text>
            <Text style={styles.bizVerifiedText}>
              Verified <Ionicons name="checkmark-circle" size={14} color="#047857" />
            </Text>
          </View>
          <View style={styles.bizRow}>
            <Text style={styles.bizLabel}>Tax ID</Text>
            <Text style={styles.bizVerifiedText}>
              Verified <Ionicons name="checkmark-circle" size={14} color="#047857" />
            </Text>
          </View>
          <View style={styles.bizRow}>
            <Text style={styles.bizLabel}>Insurance</Text>
            <Text style={styles.bizVerifiedText}>
              Active <Ionicons name="checkmark-circle" size={14} color="#047857" />
            </Text>
          </View>
          <TouchableOpacity
            style={[styles.bizRow, { borderBottomWidth: 0 }]}
            onPress={() => navigateTo("contracts")}
          >
            <Text style={styles.bizLabel}>Agreement</Text>
            <Text style={styles.bizValueText}>
              Until Dec 2027 <RTLIcon name="chevron-forward" size={12} color="#94a3b8" />
            </Text>
          </TouchableOpacity>
        </View>
      </View>

      {/* Contacts */}
      <View style={styles.section}>
        <View style={styles.sectionHeaderRow}>
          <Text style={styles.sectionTitle}>Contacts</Text>
          <TouchableOpacity onPress={() => showLocalizedAlert("Contacts List", "All contacts active.")}>
            <Text style={styles.linkText}>View All</Text>
          </TouchableOpacity>
        </View>
        <View style={styles.contactList}>
          <View style={styles.contactItem}>
            <Text style={styles.contactRole}>Owner</Text>
            <Text style={styles.contactNamePhone}>
              {selectedAgency.ownerName} ({selectedAgency.ownerPhone})
            </Text>
            <TouchableOpacity
              style={styles.callCircle}
              onPress={() => handleCall(selectedAgency.ownerPhone)}
            >
              <Ionicons name="call-outline" size={14} color="#047857" />
            </TouchableOpacity>
          </View>

          <View style={styles.contactItem}>
            <Text style={styles.contactRole}>Manager</Text>
            <Text style={styles.contactNamePhone}>
              {selectedAgency.managerName} ({selectedAgency.managerPhone})
            </Text>
            <TouchableOpacity
              style={styles.callCircle}
              onPress={() => handleCall(selectedAgency.managerPhone)}
            >
              <Ionicons name="call-outline" size={14} color="#047857" />
            </TouchableOpacity>
          </View>

          <View style={styles.contactItem}>
            <Text style={styles.contactRole}>Support</Text>
            <Text style={styles.contactNamePhone}>
              24/7 Support Hotline ({selectedAgency.supportPhone})
            </Text>
            <TouchableOpacity
              style={styles.callCircle}
              onPress={() => handleCall(selectedAgency.supportPhone)}
            >
              <Ionicons name="call-outline" size={14} color="#047857" />
            </TouchableOpacity>
          </View>
        </View>
      </View>

      {/* Admin Governance Notes (merged from AgenAgencyManagementScreen) */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Admin Governance Notes</Text>
        <View style={styles.bizCard}>
          <TextInput
            style={{
              minHeight: 72,
              backgroundColor: "#f8fafc",
              borderRadius: 10,
              borderWidth: 1,
              borderColor: "#e2e8f0",
              padding: 10,
              fontSize: 13,
              color: "#0f172a",
              textAlignVertical: "top",
            }}
            multiline
            placeholder="Record verification, credit limit, or compliance notes..."
            placeholderTextColor="#94a3b8"
            value={adminNotesDraft}
            onChangeText={setAdminNotesDraft}
          />
          {canEditAgency && (
            <TouchableOpacity
              style={{
                marginTop: 10,
                backgroundColor: "#114b3d",
                paddingVertical: 10,
                borderRadius: 10,
                alignItems: "center",
                opacity: savingAdminNotes ? 0.6 : 1,
              }}
              onPress={handleSaveAdminNotes}
              disabled={savingAdminNotes}
            >
              <Text style={{ color: "#ffffff", fontWeight: "600", fontSize: 13 }}>
                {savingAdminNotes ? "Saving..." : "Save Admin Notes"}
              </Text>
            </TouchableOpacity>
          )}
        </View>
      </View>

      {/* Agency Activity Logs Timeline (merged from AgenAgencyManagementScreen) */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>Agency Activity Logs</Text>
        <View style={styles.bizCard}>
          {agencyLogs.length === 0 ? (
            <Text style={{ fontSize: 12, color: "#64748b", paddingVertical: 8 }}>
              No recorded activity events for this agency yet.
            </Text>
          ) : (
            agencyLogs.slice(0, 8).map((log) => (
              <View key={log.id} style={[styles.bizRow, { alignItems: "flex-start" }]}>
                <View style={{ flex: 1 }}>
                  <Text style={{ fontSize: 12, fontWeight: "600", color: "#0f172a" }}>
                    {log.action}
                  </Text>
                  <Text style={{ fontSize: 12, color: "#475569", marginTop: 2 }}>
                    {log.details}
                  </Text>
                </View>
                <Text style={{ fontSize: 11, color: "#94a3b8", marginStart: 8 }}>
                  {log.created_at ? log.created_at.slice(0, 10) : ""}
                </Text>
              </View>
            ))
          )}
        </View>
      </View>
    </ScrollView>
  );

  // --------------------------------------------------------------------------
  // 4. INDIVIDUAL AGENCY ADVERTISEMENTS & CAMPAIGNS SCREEN (STRICTLY SELECTED AGENCY)
  // --------------------------------------------------------------------------
  const renderAgencyAds = () => {
    const agencySpecificAds = agencyAdsList.filter((ad) => ad.agencyName === selectedAgency.name);
    const filteredAds = agencySpecificAds.filter((ad) => {
      if (adFilterTab === "Active") return ad.status === "Active";
      if (adFilterTab === "Sponsored Packages") return ad.adType === "Sponsored Package";
      if (adFilterTab === "Banner Ads") return ad.adType === "Banner Ad";
      if (adFilterTab === "Paused") return ad.status === "Paused";
      return true;
    });

    return (
      <View style={{ flex: 1, backgroundColor: "#fff" }}>
        {/* Header */}
        <View style={styles.subHeader}>
          <TouchableOpacity onPress={goBack} style={styles.backBtn}>
            <RTLIcon name="arrow-back" size={20} color="#0f172a" />
          </TouchableOpacity>
          <View>
            <Text style={styles.subHeaderTitle}>Advertisements & Campaigns</Text>
            <Text style={{ fontSize: 12, color: "#64748b" }}>{selectedAgency.name}</Text>
          </View>
          <TouchableOpacity
            style={styles.moreBtn}
            onPress={() => setCreateAdModalVisible(true)}
          >
            <Ionicons name="add-circle-outline" size={22} color="#7e22ce" />
          </TouchableOpacity>
        </View>

        <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
          {/* Ad Performance Metrics Grid */}
          <View style={styles.keyMetricsGrid}>
            <View style={[styles.keyMetricCard, { backgroundColor: "#f3e8ff" }]}>
              <Text style={[styles.keyMetricLabel, { color: "#7e22ce" }]}>Agency Ads</Text>
              <Text style={styles.keyMetricValue}>{agencySpecificAds.length} Campaigns</Text>
            </View>
            <View style={[styles.keyMetricCard, { backgroundColor: "#ecfdf5" }]}>
              <Text style={[styles.keyMetricLabel, { color: "#047857" }]}>Impressions</Text>
              <Text style={styles.keyMetricValue}>77.3K</Text>
            </View>
            <View style={[styles.keyMetricCard, { backgroundColor: "#eff6ff" }]}>
              <Text style={[styles.keyMetricLabel, { color: "#1d4ed8" }]}>Monthly Spend</Text>
              <Text style={styles.keyMetricValue}>$2,400.00</Text>
            </View>
          </View>

          {/* Filter Pills */}
          <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 16 }}>
            {(["All", "Active", "Sponsored Packages", "Banner Ads", "Paused"] as const).map((tab) => (
              <TouchableOpacity
                key={tab}
                style={[
                  styles.filterChip,
                  adFilterTab === tab && { backgroundColor: "#7e22ce" },
                ]}
                onPress={() => setAdFilterTab(tab)}
              >
                <Text
                  style={[
                    styles.filterChipText,
                    adFilterTab === tab && { color: "#ffffff" },
                  ]}
                >
                  {tab}
                </Text>
              </TouchableOpacity>
            ))}
          </ScrollView>

          {/* Agency Specific Advertisement Cards */}
          {filteredAds.length > 0 ? (
            filteredAds.map((ad) => (
              <View key={ad.id} style={styles.agencyDirectoryCard}>
                <View style={styles.agencyCardHeader}>
                  <View style={{ flex: 1 }}>
                    <View style={styles.nameBadgeRow}>
                      <Text style={styles.agencyDirectoryName}>{ad.title}</Text>
                      <View
                        style={[
                          styles.statusBadge,
                          {
                            backgroundColor: ad.status === "Active" ? "#d1fae5" : "#fee2e2",
                          },
                        ]}
                      >
                        <Text
                          style={[
                            styles.statusBadgeText,
                            {
                              color: ad.status === "Active" ? "#047857" : "#ef4444",
                            },
                          ]}
                        >
                          {ad.status}
                        </Text>
                      </View>
                    </View>

                    <Text style={{ fontSize: 12, color: "#7e22ce", fontWeight: "600", marginTop: 2 }}>
                      Type: {ad.adType} • Budget: {ad.dailyBudget}
                    </Text>
                    <Text style={{ fontSize: 12, color: "#64748b", marginTop: 2 }}>
                      Target Package: {ad.packageName}
                    </Text>
                  </View>
                </View>

                {/* Metrics Row */}
                <View style={styles.agencyCardMetricsRow}>
                  <View>
                    <Text style={styles.metricLabel}>Impressions</Text>
                    <Text style={styles.metricValue}>{ad.impressions}</Text>
                  </View>
                  <View>
                    <Text style={styles.metricLabel}>Clicks / CTR</Text>
                    <Text style={styles.metricValue}>
                      {ad.clicks} ({ad.ctr})
                    </Text>
                  </View>
                  <View>
                    <Text style={styles.metricLabel}>Total Spent</Text>
                    <Text style={styles.metricValue}>{ad.totalSpent}</Text>
                  </View>
                </View>

                {/* Action Buttons */}
                <View style={{ flexDirection: "row", gap: 8, marginTop: 12, paddingTop: 10, borderTopWidth: 1, borderTopColor: "#f8fafc" }}>
                  <TouchableOpacity
                    style={{
                      flex: 1,
                      backgroundColor: ad.status === "Active" ? "#fee2e2" : "#d1fae5",
                      paddingVertical: 8,
                      borderRadius: 8,
                      alignItems: "center",
                    }}
                    onPress={() => handleToggleAdStatus(ad.id)}
                  >
                    <Text style={{ fontSize: 12, fontWeight: "600", color: ad.status === "Active" ? "#ef4444" : "#047857" }}>
                      {ad.status === "Active" ? "Pause Campaign" : "Resume Campaign"}
                    </Text>
                  </TouchableOpacity>

                  <TouchableOpacity
                    style={{
                      flex: 1,
                      backgroundColor: "#f1f5f9",
                      paddingVertical: 8,
                      borderRadius: 8,
                      alignItems: "center",
                    }}
                    onPress={() => showLocalizedAlert("Edit Ad", `Editing parameters for ${ad.title}`)}
                  >
                    <Text style={{ fontSize: 12, fontWeight: "600", color: "#334155" }}>
                      Edit Ad
                    </Text>
                  </TouchableOpacity>
                </View>
              </View>
            ))
          ) : (
            <View style={{ alignItems: "center", paddingVertical: 40 }}>
              <FontAwesome5 name="ad" size={36} color="#cbd5e1" />
              <Text style={{ fontSize: 14, fontWeight: "500", color: "#64748b", marginTop: 10 }}>
                No active advertisements found for {selectedAgency.name}.
              </Text>
            </View>
          )}
        </ScrollView>

        <View style={styles.bottomFixedBtnContainer}>
          <TouchableOpacity
            style={[styles.bottomFixedBtn, { backgroundColor: "#7e22ce" }]}
            onPress={() => setCreateAdModalVisible(true)}
          >
            <Text style={styles.bottomFixedBtnText}>+ Create Ad Campaign for {selectedAgency.name}</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  };

  // --------------------------------------------------------------------------
  // 6. ADD AGENCY MULTI-STEP SCREEN
  // --------------------------------------------------------------------------
  const renderAddAgency = () => {
    const countryLabels: Record<string, string> = {
      us: "United States",
      uk: "United Kingdom",
      ae: "United Arab Emirates",
      sg: "Singapore",
    };

    const typeLabels: Record<string, string> = {
      travel: "Travel",
      realestate: "Real Estate",
      recruitment: "Recruitment",
    };

    return (
      <View style={{ flex: 1, backgroundColor: "#ffffff" }}>
        <View
          style={{
            flexDirection: "row",
            alignItems: "center",
            justifyContent: "space-between",
            paddingHorizontal: 16,
            paddingVertical: 12,
            backgroundColor: "#ffffff",
          }}
        >
          <TouchableOpacity onPress={goBack} style={{ padding: 4 }}>
            <RTLIcon name="arrow-back" size={20} color="#1f2937" />
          </TouchableOpacity>

          <Text style={{ fontSize: 17, fontWeight: "600", color: "#111827", letterSpacing: -0.3 }}>
            Add Agency
          </Text>

          <TouchableOpacity style={{ padding: 4 }}>
            <Ionicons name="ellipsis-horizontal" size={20} color="#1f2937" />
          </TouchableOpacity>
        </View>

        <ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingBottom: 20 }}>
          <View style={{ paddingHorizontal: 32, paddingVertical: 24, marginBottom: 8, alignItems: "center" }}>
            <View style={{ width: 260, position: "relative", flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start" }}>
              <View
                style={{
                  position: "absolute",
                  top: 15,
                  left: 0,
                  right: 0,
                  height: 2,
                  backgroundColor: "#e5e7eb",
                  zIndex: 0,
                }}
              />

              {/* Step 1 */}
              <TouchableOpacity onPress={() => setAddStep(1)} style={{ alignItems: "center", backgroundColor: "#ffffff", paddingHorizontal: 4, zIndex: 1 }}>
                <View
                  style={{
                    width: 30,
                    height: 30,
                    borderRadius: 15,
                    backgroundColor: addStep >= 1 ? "#114b3d" : "#f9fafb",
                    borderWidth: addStep >= 1 ? 0 : 1,
                    borderColor: "#e5e7eb",
                    alignItems: "center",
                    justifyContent: "center",
                    marginBottom: 6,
                  }}
                >
                  <Text style={{ fontSize: 12, fontWeight: "600", color: addStep >= 1 ? "#ffffff" : "#9ca3af" }}>
                    1
                  </Text>
                </View>
                <Text style={{ fontSize: 12, fontWeight: "500", color: addStep >= 1 ? "#114b3d" : "#9ca3af" }}>
                  Basic Info
                </Text>
              </TouchableOpacity>

              {/* Step 2 */}
              <TouchableOpacity onPress={() => setAddStep(2)} style={{ alignItems: "center", backgroundColor: "#ffffff", paddingHorizontal: 4, zIndex: 1 }}>
                <View
                  style={{
                    width: 30,
                    height: 30,
                    borderRadius: 15,
                    backgroundColor: addStep >= 2 ? "#114b3d" : "#f9fafb",
                    borderWidth: addStep >= 2 ? 0 : 1,
                    borderColor: "#e5e7eb",
                    alignItems: "center",
                    justifyContent: "center",
                    marginBottom: 6,
                  }}
                >
                  <Text style={{ fontSize: 12, fontWeight: "600", color: addStep >= 2 ? "#ffffff" : "#9ca3af" }}>
                    2
                  </Text>
                </View>
                <Text style={{ fontSize: 12, fontWeight: "500", color: addStep >= 2 ? "#114b3d" : "#9ca3af" }}>
                  Documents
                </Text>
              </TouchableOpacity>

              {/* Step 3 */}
              <TouchableOpacity onPress={() => setAddStep(3)} style={{ alignItems: "center", backgroundColor: "#ffffff", paddingHorizontal: 4, zIndex: 1 }}>
                <View
                  style={{
                    width: 30,
                    height: 30,
                    borderRadius: 15,
                    backgroundColor: addStep >= 3 ? "#114b3d" : "#f9fafb",
                    borderWidth: addStep >= 3 ? 0 : 1,
                    borderColor: "#e5e7eb",
                    alignItems: "center",
                    justifyContent: "center",
                    marginBottom: 6,
                  }}
                >
                  <Text style={{ fontSize: 12, fontWeight: "600", color: addStep >= 3 ? "#ffffff" : "#9ca3af" }}>
                    3
                  </Text>
                </View>
                <Text style={{ fontSize: 12, fontWeight: "500", color: addStep >= 3 ? "#114b3d" : "#9ca3af" }}>
                  Review
                </Text>
              </TouchableOpacity>
            </View>
          </View>

          {addStep === 1 && (
            <View style={{ paddingHorizontal: 20 }}>
              <View style={{ marginBottom: 18 }}>
                <Text style={{ fontSize: 13, fontWeight: "500", color: "#374151", marginBottom: 6, marginStart: 4 }}>
                  Agency Name
                </Text>
                <TextInput
                  style={{
                    width: "100%",
                    paddingHorizontal: 16,
                    paddingVertical: 14,
                    backgroundColor: "rgba(249, 250, 251, 0.7)",
                    borderWidth: 1,
                    borderColor: "#e5e7eb",
                    borderRadius: 12,
                    fontSize: 14,
                    color: "#111827",
                  }}
                  placeholder="Enter agency name"
                  placeholderTextColor="#9ca3af"
                  value={formAgencyName}
                  onChangeText={setFormAgencyName}
                />
              </View>

              <View style={{ marginBottom: 18 }}>
                <Text style={{ fontSize: 13, fontWeight: "500", color: "#374151", marginBottom: 6, marginStart: 4 }}>
                  Email Address
                </Text>
                <TextInput
                  style={{
                    width: "100%",
                    paddingHorizontal: 16,
                    paddingVertical: 14,
                    backgroundColor: "rgba(249, 250, 251, 0.7)",
                    borderWidth: 1,
                    borderColor: "#e5e7eb",
                    borderRadius: 12,
                    fontSize: 14,
                    color: "#111827",
                  }}
                  placeholder="Enter email address"
                  placeholderTextColor="#9ca3af"
                  keyboardType="email-address"
                  value={formEmailAddress}
                  onChangeText={setFormEmailAddress}
                />
              </View>

              <View style={{ marginBottom: 18 }}>
                <Text style={{ fontSize: 13, fontWeight: "500", color: "#374151", marginBottom: 6, marginStart: 4 }}>
                  Contact Number
                </Text>
                <TextInput
                  style={{
                    width: "100%",
                    paddingHorizontal: 16,
                    paddingVertical: 14,
                    backgroundColor: "rgba(249, 250, 251, 0.7)",
                    borderWidth: 1,
                    borderColor: "#e5e7eb",
                    borderRadius: 12,
                    fontSize: 14,
                    color: "#111827",
                  }}
                  placeholder="Enter contact number"
                  placeholderTextColor="#9ca3af"
                  keyboardType="phone-pad"
                  value={formContactNumber}
                  onChangeText={setFormContactNumber}
                />
              </View>

              <View style={{ marginBottom: 18 }}>
                <Text style={{ fontSize: 13, fontWeight: "500", color: "#374151", marginBottom: 6, marginStart: 4 }}>
                  Country
                </Text>
                <TouchableOpacity
                  style={{
                    flexDirection: "row",
                    justifyContent: "space-between",
                    alignItems: "center",
                    width: "100%",
                    paddingHorizontal: 16,
                    paddingVertical: 14,
                    backgroundColor: "rgba(249, 250, 251, 0.7)",
                    borderWidth: 1,
                    borderColor: "#e5e7eb",
                    borderRadius: 12,
                  }}
                  onPress={() => setCountryPickerVisible(true)}
                >
                  <Text style={{ fontSize: 14, color: formCountry ? "#111827" : "#9ca3af" }}>
                    {countryLabels[formCountry] || "Select country"}
                  </Text>
                  <Ionicons name="chevron-down" size={16} color="#6b7280" />
                </TouchableOpacity>
              </View>

              <View style={{ marginBottom: 18 }}>
                <Text style={{ fontSize: 13, fontWeight: "500", color: "#374151", marginBottom: 6, marginStart: 4 }}>
                  Type
                </Text>
                <TouchableOpacity
                  style={{
                    flexDirection: "row",
                    justifyContent: "space-between",
                    alignItems: "center",
                    width: "100%",
                    paddingHorizontal: 16,
                    paddingVertical: 14,
                    backgroundColor: "rgba(249, 250, 251, 0.7)",
                    borderWidth: 1,
                    borderColor: "#e5e7eb",
                    borderRadius: 12,
                  }}
                  onPress={() => setTypePickerVisible(true)}
                >
                  <Text style={{ fontSize: 14, color: formAgencyType ? "#111827" : "#9ca3af" }}>
                    {typeLabels[formAgencyType] || "Select agency type"}
                  </Text>
                  <Ionicons name="chevron-down" size={16} color="#6b7280" />
                </TouchableOpacity>
              </View>
            </View>
          )}

          {addStep === 2 && (
            <View style={{ paddingHorizontal: 20 }}>
              <Text style={{ fontSize: 15, fontWeight: "600", color: "#111827", marginBottom: 12 }}>
                Upload Compliance Documents
              </Text>

              <TouchableOpacity
                style={{
                  padding: 16,
                  borderRadius: 12,
                  borderWidth: 1,
                  borderColor: licenseUploaded ? "#10b981" : "#e5e7eb",
                  backgroundColor: licenseUploaded ? "#ecfdf5" : "#f9fafb",
                  marginBottom: 12,
                  flexDirection: "row",
                  alignItems: "center",
                  justifyContent: "space-between",
                }}
                onPress={() => {
                  setLicenseUploaded(!licenseUploaded);
                  showLocalizedAlert("File Upload", licenseUploaded ? "File removed." : "Trade License uploaded successfully.");
                }}
              >
                <View style={{ flexDirection: "row", alignItems: "center" }}>
                  <FontAwesome5 name="file-contract" size={18} color="#114b3d" style={{ marginEnd: 12 }} />
                  <View>
                    <Text style={{ fontSize: 14, fontWeight: "600", color: "#111827" }}>
                      Trade License / Registration
                    </Text>
                    <Text style={{ fontSize: 12, color: "#6b7280" }}>
                      {licenseUploaded ? "License_2026.pdf (Uploaded)" : "PDF or JPG max 10MB"}
                    </Text>
                  </View>
                </View>
                <Ionicons
                  name={licenseUploaded ? "checkmark-circle" : "cloud-upload-outline"}
                  size={22}
                  color={licenseUploaded ? "#10b981" : "#114b3d"}
                />
              </TouchableOpacity>
            </View>
          )}

          {addStep === 3 && (
            <View style={{ paddingHorizontal: 20 }}>
              <Text style={{ fontSize: 15, fontWeight: "600", color: "#111827", marginBottom: 12 }}>
                Review Agency Registration
              </Text>

              <View
                style={{
                  backgroundColor: "#f9fafb",
                  borderRadius: 14,
                  padding: 16,
                  borderWidth: 1,
                  borderColor: "#e5e7eb",
                }}
              >
                <View style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: "#e5e7eb" }}>
                  <Text style={{ fontSize: 13, color: "#6b7280" }}>Agency Name</Text>
                  <Text style={{ fontSize: 13, fontWeight: "600", color: "#111827" }}>
                    {formAgencyName || "Atlas Travel Group"}
                  </Text>
                </View>

                <View style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: "#e5e7eb" }}>
                  <Text style={{ fontSize: 13, color: "#6b7280" }}>Email Address</Text>
                  <Text style={{ fontSize: 13, fontWeight: "600", color: "#111827" }}>
                    {formEmailAddress || "contact@atlastravel.com"}
                  </Text>
                </View>

                <View style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: "#e5e7eb" }}>
                  <Text style={{ fontSize: 13, color: "#6b7280" }}>Contact Number</Text>
                  <Text style={{ fontSize: 13, fontWeight: "600", color: "#111827" }}>
                    {formContactNumber || "01863054816"}
                  </Text>
                </View>

                <View style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 8, borderBottomWidth: 1, borderBottomColor: "#e5e7eb" }}>
                  <Text style={{ fontSize: 13, color: "#6b7280" }}>Country</Text>
                  <Text style={{ fontSize: 13, fontWeight: "600", color: "#111827" }}>
                    {countryLabels[formCountry] || "United Arab Emirates"}
                  </Text>
                </View>

                <View style={{ flexDirection: "row", justifyContent: "space-between", paddingVertical: 8 }}>
                  <Text style={{ fontSize: 13, color: "#6b7280" }}>Agency Type</Text>
                  <Text style={{ fontSize: 13, fontWeight: "600", color: "#114b3d" }}>
                    {typeLabels[formAgencyType] || "Travel"}
                  </Text>
                </View>
              </View>
            </View>
          )}
        </ScrollView>

        <View style={{ padding: 20, backgroundColor: "#ffffff" }}>
          {addStep < 3 ? (
            <TouchableOpacity
              style={{
                width: "100%",
                backgroundColor: "#114b3d",
                paddingVertical: 16,
                borderRadius: 12,
                alignItems: "center",
              }}
              onPress={() => setAddStep((prev) => (prev + 1) as 1 | 2 | 3)}
            >
              <Text style={{ color: "#ffffff", fontSize: 15, fontWeight: "500" }}>Next Step</Text>
            </TouchableOpacity>
          ) : (
            <TouchableOpacity
              style={{
                width: "100%",
                backgroundColor: "#114b3d",
                paddingVertical: 16,
                borderRadius: 12,
                alignItems: "center",
                opacity: submittingNewAgency ? 0.6 : 1,
              }}
              disabled={submittingNewAgency}
              onPress={handleCreateAgencySubmit}
            >
              <Text style={{ color: "#ffffff", fontSize: 15, fontWeight: "600" }}>
                {submittingNewAgency ? "Submitting..." : "Submit Agency"}
              </Text>
            </TouchableOpacity>
          )}
        </View>
      </View>
    );
  };

  // --------------------------------------------------------------------------
  // 7. VERIFICATION CENTER SCREEN
  // --------------------------------------------------------------------------
  const renderVerification = () => {
    const pendingCount = agenciesList.filter((a) => a.status === "Pending").length;
    const verifiedCount = agenciesList.filter((a) => a.status === "Verified").length;

    const verifications = [
      { id: "1", title: "Business License", count: `${pendingCount} Pending`, icon: "file-alt", color: pendingCount > 0 ? "#c2410c" : "#047857" },
      { id: "2", title: "Trade License", count: `${pendingCount} Pending`, icon: "file-invoice", color: pendingCount > 0 ? "#c2410c" : "#047857" },
      { id: "3", title: "Tax Certificate", count: `${pendingCount} Pending`, icon: "file-contract", color: "#047857" },
      { id: "4", title: "Identity Verification", count: `${pendingCount} Pending`, icon: "id-card", color: "#047857" },
      { id: "5", title: "Bank Account", count: `${pendingCount} Pending`, icon: "university", color: "#047857" },
      { id: "6", title: "Insurance Document", count: `${pendingCount} Pending`, icon: "shield-alt", color: "#047857" },
    ];

    return (
      <View style={{ flex: 1, backgroundColor: "#fff" }}>
        <View style={styles.subHeader}>
          <TouchableOpacity onPress={goBack} style={styles.backBtn}>
            <RTLIcon name="arrow-back" size={20} color="#0f172a" />
          </TouchableOpacity>
          <Text style={styles.subHeaderTitle}>Verification Center</Text>
          <TouchableOpacity style={styles.moreBtn}>
            <Ionicons name="ellipsis-horizontal" size={20} color="#0f172a" />
          </TouchableOpacity>
        </View>

        <View style={styles.tabsHeader}>
          <TouchableOpacity
            style={[styles.tabBtn, verificationTab === "pending" && styles.tabBtnActive]}
            onPress={() => setVerificationTab("pending")}
          >
            <Text
              style={[
                styles.tabBtnText,
                verificationTab === "pending" && styles.tabBtnTextActive,
              ]}
            >
              Pending ({pendingCount})
            </Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.tabBtn, verificationTab === "verified" && styles.tabBtnActive]}
            onPress={() => setVerificationTab("verified")}
          >
            <Text
              style={[
                styles.tabBtnText,
                verificationTab === "verified" && styles.tabBtnTextActive,
              ]}
            >
              Verified ({verifiedCount})
            </Text>
          </TouchableOpacity>
        </View>

        <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
          {pendingCount === 0 && verificationTab === "pending" ? (
            <View style={{ alignItems: "center", justifyContent: "center", paddingVertical: 40 }}>
              <Ionicons name="checkmark-done-circle-outline" size={44} color="#047857" />
              <Text style={{ marginTop: 8, fontSize: 15, color: "#334155", fontWeight: "600" }}>All Verifications Cleared</Text>
              <Text style={{ marginTop: 4, fontSize: 13, color: "#64748b" }}>There are no agency documents currently awaiting review.</Text>
            </View>
          ) : (
            verifications.map((item) => (
              <TouchableOpacity
                key={item.id}
                style={styles.verificationRow}
                onPress={() => navigateTo("documents")}
              >
                <View style={styles.verificationLeft}>
                  <View
                    style={[
                      styles.verificationIconCircle,
                      { backgroundColor: item.color === "#c2410c" ? "#ffedd5" : "#d1fae5" },
                    ]}
                  >
                    <FontAwesome5 name={item.icon} size={16} color={item.color} />
                  </View>
                  <View>
                    <Text style={styles.verificationTitle}>{item.title}</Text>
                    <Text style={[styles.verificationCount, { color: item.color }]}>
                      {item.count}
                    </Text>
                  </View>
                </View>
                <RTLIcon name="chevron-forward" size={18} color="#cbd5e1" />
              </TouchableOpacity>
            ))
          )}
        </ScrollView>

        <View style={styles.bottomFixedBtnContainer}>
          <TouchableOpacity
            style={styles.bottomFixedBtn}
            onPress={() => showLocalizedAlert("Review All", `Processing ${pendingCount} pending verifications...`)}
          >
            <Text style={styles.bottomFixedBtnText}>Review All</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  };

  // --------------------------------------------------------------------------
  // 8. CONTRACTS LIST SCREEN
  // --------------------------------------------------------------------------
  const renderContracts = () => {
    const activeCount = agenciesList.filter((a: AgencyItem) => a.status === "Verified").length;
    const pendingCount = agenciesList.filter((a: AgencyItem) => a.status === "Pending").length;

    const contracts = agenciesList.map((a: AgencyItem) => ({
      id: a.id,
      name: a.name,
      expiry: "Standard Operating Agreement",
      status: a.status === "Verified" ? "Active" : "Draft",
      statusColor: a.status === "Verified" ? "#047857" : "#1d4ed8",
      bg: a.status === "Verified" ? "#d1fae5" : "#eff6ff",
      icon: (a.name?.[0] || "A").toUpperCase(),
    }));

    return (
      <View style={{ flex: 1, backgroundColor: "#fff" }}>
        <View style={styles.subHeader}>
          <TouchableOpacity onPress={goBack} style={styles.backBtn}>
            <RTLIcon name="arrow-back" size={20} color="#0f172a" />
          </TouchableOpacity>
          <Text style={styles.subHeaderTitle}>Contracts</Text>
          <TouchableOpacity style={styles.moreBtn}>
            <Ionicons name="ellipsis-horizontal" size={20} color="#0f172a" />
          </TouchableOpacity>
        </View>

        <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
          <View style={styles.contractStatusGrid}>
            <View style={[styles.contractStatusCard, { backgroundColor: "#ecfdf5" }]}>
              <Text style={[styles.contractStatusLabel, { color: "#047857" }]}>Active</Text>
              <Text style={styles.contractStatusVal}>{activeCount}</Text>
            </View>

            <View style={[styles.contractStatusCard, { backgroundColor: "#fffbeb" }]}>
              <Text style={[styles.contractStatusLabel, { color: "#b45309" }]}>Expiring Soon</Text>
              <Text style={styles.contractStatusVal}>0</Text>
            </View>

            <View style={[styles.contractStatusCard, { backgroundColor: "#fef2f2" }]}>
              <Text style={[styles.contractStatusLabel, { color: "#b91c1c" }]}>Expired</Text>
              <Text style={styles.contractStatusVal}>0</Text>
            </View>

            <View style={[styles.contractStatusCard, { backgroundColor: "#eff6ff" }]}>
              <Text style={[styles.contractStatusLabel, { color: "#1d4ed8" }]}>Draft</Text>
              <Text style={styles.contractStatusVal}>{pendingCount}</Text>
            </View>
          </View>

          <View style={styles.section}>
            <View style={styles.sectionHeaderRow}>
              <Text style={styles.sectionTitle}>Recent Contracts</Text>
              <TouchableOpacity>
                <Text style={styles.linkText}>View All</Text>
              </TouchableOpacity>
            </View>

            {contracts.length === 0 ? (
              <View style={{ alignItems: "center", justifyContent: "center", paddingVertical: 32 }}>
                <Ionicons name="document-text-outline" size={40} color="#94a3b8" />
                <Text style={{ marginTop: 8, fontSize: 14, color: "#64748b", fontWeight: "500" }}>No contracts found</Text>
                <Text style={{ marginTop: 4, fontSize: 12, color: "#94a3b8" }}>Agency partner agreements will appear here</Text>
              </View>
            ) : (
              contracts.map((item) => (
                <View key={item.id} style={styles.contractItemRow}>
                  <View style={styles.contractItemLeft}>
                    <View style={styles.contractAvatarCircle}>
                      <Text style={styles.contractAvatarText}>{item.icon}</Text>
                    </View>
                    <View>
                      <Text style={styles.contractName}>{item.name}</Text>
                      <Text style={styles.contractExpiry}>{item.expiry}</Text>
                    </View>
                  </View>
                  <View style={[styles.contractStatusPill, { backgroundColor: item.bg }]}>
                    <Text style={[styles.contractStatusPillText, { color: item.statusColor }]}>
                      {item.status}
                    </Text>
                  </View>
                </View>
              ))
            )}
          </View>
        </ScrollView>

        <View style={styles.bottomFixedBtnContainer}>
          <TouchableOpacity
            style={styles.bottomFixedBtn}
            onPress={() => showLocalizedAlert("New Contract", "Opening new agency contract wizard...")}
          >
            <Text style={styles.bottomFixedBtnText}>Add New Contract</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  };

  // --------------------------------------------------------------------------
  // 9. AGENCY ANALYTICS SCREEN (Real Supabase & FastAPI Metrics)
  // --------------------------------------------------------------------------
  const renderAnalytics = () => {
    const agBookings = agencyBookingsList.filter(
      (b) => !selectedAgency?.name || b.agencyName === selectedAgency.name
    );
    const totalCount = agBookings.length || selectedAgency?.bookings || 0;
    const numericAmounts = agBookings.map((b) =>
      Number(String(b.amount).replace(/[^\d.-]/g, "")) || 0
    );
    const totalRevNum = numericAmounts.reduce((acc, v) => acc + v, 0);
    const avgBookingVal = totalCount > 0 ? Math.round(totalRevNum / totalCount) : 0;
    const customerCounts = new Map<string, number>();
    for (const b of agBookings) {
      customerCounts.set(b.customerName, (customerCounts.get(b.customerName) || 0) + 1);
    }
    const uniqueCustomers = customerCounts.size || selectedAgency?.customers || 0;
    const repeatCustomers = Array.from(customerCounts.values()).filter((c) => c > 1).length;
    const repeatPct =
      uniqueCustomers > 0 ? `${Math.round((repeatCustomers / uniqueCustomers) * 100)}%` : "0%";

    // Build 7 SVG buckets from recent booking amounts
    const bucketSums = [0, 0, 0, 0, 0, 0, 0];
    agBookings.forEach((b, idx) => {
      const val = Number(String(b.amount).replace(/[^\d.-]/g, "")) || 0;
      bucketSums[idx % 7] += val;
    });
    const maxBucket = Math.max(1, ...bucketSums);
    const xs = [0, 53, 106, 159, 212, 265, 318];
    const coords = xs.map((x, idx) => ({
      x,
      y: Math.round(145 - (bucketSums[idx] / maxBucket) * 125),
    }));
    const polylinePoints = coords.map((c) => `${c.x},${c.y}`).join(" ");
    const polygonPoints = `0,150 ${polylinePoints} 318,150`;

    const handleExportAnalyticsCsv = async () => {
      const rows = [
        ["Metric", "Value"],
        ["Agency", selectedAgency?.name || "All Agencies"],
        ["Total Bookings", String(totalCount)],
        ["Total Revenue", selectedAgency?.revenue || `৳${totalRevNum.toLocaleString()}`],
        ["Unique Customers", String(uniqueCustomers)],
        ["Repeat Customer Rate", repeatPct],
        ["Average Booking Value", `৳${avgBookingVal.toLocaleString()}`],
      ];
      const csv = rows.map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
      await exportCsvOrTextFile({
        filename: `agency-analytics-${selectedAgency?.agencyId || "report"}.csv`,
        content: csv,
        title: "Agency Analytics Report",
      });
    };

    return (
      <View style={{ flex: 1, backgroundColor: "#fff" }}>
        <View style={styles.subHeader}>
          <TouchableOpacity onPress={goBack} style={styles.backBtn}>
            <RTLIcon name="arrow-back" size={20} color="#0f172a" />
          </TouchableOpacity>
          <Text style={styles.subHeaderTitle}>Agency Analytics</Text>
          <TouchableOpacity style={styles.moreBtn} onPress={handleExportAnalyticsCsv}>
            <Ionicons name="download-outline" size={20} color="#0f172a" />
          </TouchableOpacity>
        </View>

        <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
          <View style={styles.revenueHeaderRow}>
            <View>
              <Text style={styles.revenueLabel}>Revenue ({selectedAgency?.name || "Partner"})</Text>
              <Text style={styles.revenueBigValue}>
                {selectedAgency?.revenue || `৳${Math.round(totalRevNum).toLocaleString()}`}
              </Text>
            </View>
            <View style={styles.revenueTrendTag}>
              <Ionicons name="analytics" size={12} color="#047857" />
              <Text style={styles.revenueTrendText}> Live Ledger</Text>
            </View>
          </View>

          <View style={styles.chartContainer}>
            <Svg width={width - 40} height={180} viewBox="0 0 350 180">
              <Defs>
                <SvgGradient id="gradientEmerald" x1="0" y1="0" x2="0" y2="1">
                  <Stop offset="0%" stopColor="#10b981" stopOpacity="0.8" />
                  <Stop offset="100%" stopColor="#10b981" stopOpacity="0.0" />
                </SvgGradient>
              </Defs>

              <Line x1="30" y1="15" x2="350" y2="15" stroke="#e2e8f0" strokeDasharray="4 4" />
              <SvgText x="0" y="19" fontSize="9" fill="#64748b">
                {`${Math.round(maxBucket / 1000)}K`}
              </SvgText>
              <Line x1="30" y1="80" x2="350" y2="80" stroke="#e2e8f0" strokeDasharray="4 4" />
              <SvgText x="0" y="84" fontSize="9" fill="#64748b">
                {`${Math.round(maxBucket / 2000)}K`}
              </SvgText>
              <Line x1="30" y1="150" x2="350" y2="150" stroke="#e2e8f0" strokeDasharray="4 4" />
              <SvgText x="0" y="154" fontSize="9" fill="#64748b">
                0
              </SvgText>

              <G transform="translate(30, 0)">
                <Polygon points={polygonPoints} fill="url(#gradientEmerald)" />
                <Polyline points={polylinePoints} fill="none" stroke="#10b981" strokeWidth="2" />
                {coords.map((pt, idx) => (
                  <Circle key={idx} cx={pt.x} cy={pt.y} r="4" fill="#10b981" stroke="#fff" strokeWidth="2" />
                ))}
              </G>
            </Svg>
          </View>

          <View style={styles.divider} />

          <View style={styles.metricsList}>
            <View style={styles.metricListItem}>
              <Text style={styles.metricListLabel}>Total Bookings</Text>
              <View style={styles.metricListRight}>
                <Text style={styles.metricListVal}>{totalCount}</Text>
              </View>
            </View>

            <View style={styles.metricListItem}>
              <Text style={styles.metricListLabel}>Unique Customers</Text>
              <View style={styles.metricListRight}>
                <Text style={styles.metricListVal}>{uniqueCustomers}</Text>
              </View>
            </View>

            <View style={styles.metricListItem}>
              <Text style={styles.metricListLabel}>Repeat Customers</Text>
              <View style={styles.metricListRight}>
                <Text style={styles.metricListVal}>{repeatPct}</Text>
              </View>
            </View>

            <View style={styles.metricListItem}>
              <Text style={styles.metricListLabel}>Average Booking Value</Text>
              <View style={styles.metricListRight}>
                <Text style={styles.metricListVal}>৳{avgBookingVal.toLocaleString()}</Text>
              </View>
            </View>
          </View>
        </ScrollView>

        <View style={styles.bottomFixedBtnContainer}>
          <TouchableOpacity style={styles.bottomFixedBtn} onPress={handleExportAnalyticsCsv}>
            <Text style={styles.bottomFixedBtnText}>Export Analytics CSV</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  };

  // --------------------------------------------------------------------------
  // 10. DOCUMENT REPOSITORY SCREEN (Real agency_documents rows)
  // --------------------------------------------------------------------------
  const renderDocuments = () => {
    const filteredDocs = agencyDocs.filter((d) => {
      if (documentTab === "uploaded") return Boolean(d.file_url);
      if (documentTab === "required") return !d.is_verified;
      return true;
    });

    const handleToggleDocVerify = async (docId: string, nextVerified: boolean) => {
      if (!canVerifyAgency) {
        showLocalizedAlert("Governance Block", "Missing document verification permission.");
        return;
      }
      try {
        const { error } = await supabase
          .from("agency_documents")
          .update({ is_verified: nextVerified })
          .eq("id", docId);
        if (error) throw error;
        setAgencyDocs((prev) =>
          prev.map((d) => (d.id === docId ? { ...d, is_verified: nextVerified } : d))
        );
      } catch (err: any) {
        showLocalizedAlert("Error", err.message || "Failed to update document status.");
      }
    };

    return (
      <View style={{ flex: 1, backgroundColor: "#fff" }}>
        <View style={styles.subHeader}>
          <TouchableOpacity onPress={goBack} style={styles.backBtn}>
            <RTLIcon name="arrow-back" size={20} color="#0f172a" />
          </TouchableOpacity>
          <Text style={styles.subHeaderTitle}>Documents ({selectedAgency?.name || "Agency"})</Text>
          <View style={styles.moreBtn} />
        </View>

        <View style={styles.tabsHeader}>
          {(["all", "required", "uploaded"] as const).map((tab) => (
            <TouchableOpacity
              key={tab}
              style={[styles.tabBtn, documentTab === tab && styles.tabBtnActive]}
              onPress={() => setDocumentTab(tab)}
            >
              <Text style={[styles.tabBtnText, documentTab === tab && styles.tabBtnTextActive]}>
                {tab.charAt(0).toUpperCase() + tab.slice(1)}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
          {filteredDocs.length === 0 ? (
            <View style={{ alignItems: "center", justifyContent: "center", paddingVertical: 40 }}>
              <Ionicons name="folder-open-outline" size={44} color="#94a3b8" />
              <Text style={{ marginTop: 8, fontSize: 15, color: "#334155", fontWeight: "600" }}>
                No Documents Found
              </Text>
              <Text style={{ marginTop: 4, fontSize: 13, color: "#64748b" }}>
                No matching rows in agency_documents for this filter.
              </Text>
            </View>
          ) : (
            filteredDocs.map((doc) => (
              <TouchableOpacity
                key={doc.id}
                style={styles.docRow}
                onPress={() => handleToggleDocVerify(doc.id, !doc.is_verified)}
              >
                <View style={styles.docLeft}>
                  <View style={styles.docIconCircle}>
                    <FontAwesome5 name="file-contract" size={16} color="#047857" />
                  </View>
                  <View>
                    <Text style={styles.docTitle}>
                      {doc.document_type || doc.file_name || "Compliance Document"}
                    </Text>
                    <Text style={styles.docStatusText}>
                      {doc.is_verified ? "Verified (tap to revoke)" : "Pending Review (tap to verify)"}
                    </Text>
                  </View>
                </View>
                <Ionicons
                  name={doc.is_verified ? "checkmark-circle" : "time-outline"}
                  size={22}
                  color={doc.is_verified ? "#10b981" : "#f59e0b"}
                />
              </TouchableOpacity>
            ))
          )}
        </ScrollView>
      </View>
    );
  };

  // --------------------------------------------------------------------------
  // 11. GLOBAL PAYMENTS SCREEN (Real agency_commissions & payouts data)
  // --------------------------------------------------------------------------
  const renderGlobalPayments = () => {
    const countFor = (k: "Pending" | "Completed" | "On Hold" | "Failed") =>
      globalPayments.filter((p) =>
        k === "Completed" ? p.status === "Completed" || p.status === "Success" : p.status === k
      ).length;

    const tabs: { key: "Pending" | "Completed" | "On Hold" | "Failed"; label: string }[] = [
      { key: "Pending", label: `Pending (${countFor("Pending")})` },
      { key: "Completed", label: `Completed (${countFor("Completed")})` },
      { key: "On Hold", label: `On Hold (${countFor("On Hold")})` },
      { key: "Failed", label: `Failed (${countFor("Failed")})` },
    ];

    const filteredPayments = globalPayments.filter((p) => {
      const isMatchTab =
        globalPaymentTab === "Pending"
          ? p.status === "Pending"
          : globalPaymentTab === "Completed"
          ? p.status === "Completed" || p.status === "Success"
          : globalPaymentTab === "On Hold"
          ? p.status === "On Hold"
          : p.status === "Failed";

      const matchesSearch =
        p.agencyName.toLowerCase().includes(paymentSearchQuery.toLowerCase()) ||
        p.invoiceRef.toLowerCase().includes(paymentSearchQuery.toLowerCase());
      return isMatchTab && matchesSearch;
    });

    return (
      <View style={{ flex: 1, backgroundColor: "#f8f9ff" }}>
        <View
          style={{
            flexDirection: "row",
            alignItems: "center",
            justifyContent: "space-between",
            paddingHorizontal: 20,
            paddingVertical: 16,
            borderBottomWidth: 1,
            borderBottomColor: "rgba(191, 201, 195, 0.3)",
            backgroundColor: "#ffffff",
          }}
        >
          <View style={{ flexDirection: "row", alignItems: "center" }}>
            <TouchableOpacity onPress={goBack} style={{ padding: 6, marginEnd: 10 }}>
              <FontAwesome5 name="arrow-left" size={18} color="#0b1c30" />
            </TouchableOpacity>
            <Text style={{ fontSize: 20, fontWeight: "700", color: "#0b1c30" }}>Payments</Text>
          </View>
          <TouchableOpacity style={{ padding: 6 }}>
            <FontAwesome5 name="ellipsis-h" size={18} color="#404944" />
          </TouchableOpacity>
        </View>

        <View style={{ paddingHorizontal: 16, marginVertical: 14 }}>
          <ScrollView horizontal showsHorizontalScrollIndicator={false}>
            {tabs.map((tab) => (
              <TouchableOpacity
                key={tab.key}
                style={{
                  paddingHorizontal: 16,
                  paddingVertical: 8,
                  borderRadius: 20,
                  backgroundColor: globalPaymentTab === tab.key ? "#003527" : "#eff4ff",
                  marginEnd: 8,
                }}
                onPress={() => setGlobalPaymentTab(tab.key)}
              >
                <Text
                  style={{
                    fontSize: 13,
                    fontWeight: "600",
                    color: globalPaymentTab === tab.key ? "#ffffff" : "#404944",
                  }}
                >
                  {tab.label}
                </Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
        </View>

        <View style={{ flexDirection: "row", paddingHorizontal: 16, marginBottom: 14, gap: 10 }}>
          <View
            style={{
              flex: 1,
              flexDirection: "row",
              alignItems: "center",
              backgroundColor: "#ffffff",
              borderWidth: 1,
              borderColor: "rgba(191, 201, 195, 0.4)",
              borderRadius: 12,
              paddingHorizontal: 12,
              height: 42,
            }}
          >
            <FontAwesome5 name="search" size={14} color="#707974" style={{ marginEnd: 8 }} />
            <TextInput
              style={{ flex: 1, fontSize: 13, color: "#0b1c30" }}
              placeholder="Search payments..."
              placeholderTextColor="#707974"
              value={paymentSearchQuery}
              onChangeText={setPaymentSearchQuery}
            />
          </View>
          <TouchableOpacity
            style={{
              width: 42,
              height: 42,
              backgroundColor: "#ffffff",
              borderWidth: 1,
              borderColor: "rgba(191, 201, 195, 0.4)",
              borderRadius: 12,
              alignItems: "center",
              justifyContent: "center",
            }}
            onPress={() => showLocalizedAlert("Filter", "Filter parameters active.")}
          >
            <FontAwesome5 name="sliders-h" size={16} color="#404944" />
          </TouchableOpacity>
        </View>

        <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
          {filteredPayments.length > 0 ? (
            filteredPayments.map((item) => (
              <TouchableOpacity
                key={item.id}
                style={{
                  flexDirection: "row",
                  justifyContent: "space-between",
                  alignItems: "center",
                  backgroundColor: "#ffffff",
                  borderRadius: 16,
                  padding: 16,
                  marginBottom: 10,
                  borderWidth: 1,
                  borderColor: "rgba(191, 201, 195, 0.2)",
                }}
                onPress={() => {
                  const targetAgency = agenciesList.find((a) => a.name === item.agencyName) || selectedAgency;
                  navigateTo("agency_payments", targetAgency);
                }}
              >
                <View style={{ flexDirection: "row", alignItems: "center" }}>
                  <View
                    style={{
                      width: 48,
                      height: 48,
                      borderRadius: 24,
                      backgroundColor: "#d3e4fe",
                      alignItems: "center",
                      justifyContent: "center",
                      marginEnd: 14,
                    }}
                  >
                    <FontAwesome5 name={item.iconName} size={18} color="#003527" />
                  </View>
                  <View>
                    <Text style={{ fontSize: 15, fontWeight: "700", color: "#0b1c30" }}>
                      {item.agencyName}
                    </Text>
                    <Text style={{ fontSize: 12, color: "#404944", marginTop: 2 }}>
                      {item.invoiceRef} • {item.date}
                    </Text>
                  </View>
                </View>

                <View style={{ alignItems: "flex-end" }}>
                  <Text
                    style={{
                      fontSize: 15,
                      fontWeight: "700",
                      color: "#0b1c30",
                    }}
                  >
                    {item.amount}
                  </Text>
                  <View
                    style={{
                      backgroundColor:
                        item.status === "Completed" || item.status === "Success"
                          ? "#b0f0d6"
                          : item.status === "On Hold"
                          ? "#ffdad6"
                          : "#b0f0d6",
                      paddingHorizontal: 8,
                      paddingVertical: 2,
                      borderRadius: 10,
                      marginTop: 4,
                    }}
                  >
                    <Text
                      style={{
                        fontSize: 12,
                        fontWeight: "700",
                        color:
                          item.status === "Completed" || item.status === "Success"
                            ? "#0b513d"
                            : item.status === "On Hold"
                            ? "#93000a"
                            : "#0b513d",
                      }}
                    >
                      {item.status}
                    </Text>
                  </View>
                </View>
              </TouchableOpacity>
            ))
          ) : (
            <View style={{ alignItems: "center", paddingVertical: 40 }}>
              <FontAwesome5 name="receipt" size={36} color="#bfc9c3" />
              <Text style={{ fontSize: 14, fontWeight: "500", color: "#707974", marginTop: 10 }}>
                No {globalPaymentTab} payments found.
              </Text>
            </View>
          )}
        </ScrollView>
      </View>
    );
  };

  // --------------------------------------------------------------------------
  // 12. INDIVIDUAL AGENCY PAYMENT ANALYSIS & HISTORY SCREEN (Real Wallet & Statement)
  // --------------------------------------------------------------------------
  const renderAgencyPayments = () => {
    const agencyPayouts = payoutRequests.filter(
      (p) => p.agency_id === selectedAgency?.id
    );
    const statementItems =
      walletStatement && walletStatement.statement.length > 0
        ? walletStatement.statement.map((s) => ({
            ref: s.ref || s.id.slice(0, 8).toUpperCase(),
            date: s.date ? s.date.slice(0, 10) : "",
            amt: `৳${Math.round((s.amount_paisa || 0) / 100).toLocaleString()}`,
            st:
              s.status === "paid_out" || s.status === "completed" || s.status === "posted"
                ? "Completed"
                : s.status === "reversed" || s.status === "hold"
                ? "Hold"
                : "Pending",
          }))
        : agencyPayouts.map((p) => ({
            ref: p.reference,
            date: p.requested_at ? p.requested_at.slice(0, 10) : "",
            amt: p.net_amount,
            st: p.status === "paid_out" ? "Completed" : p.status === "rejected" ? "Hold" : "Pending",
          }));

    const availableText = walletStatement
      ? `৳${Math.round(walletStatement.available_paisa / 100).toLocaleString()}`
      : selectedAgency?.revenue || "৳0";
    const pendingText = walletStatement
      ? `৳${Math.round(walletStatement.pending_paisa / 100).toLocaleString()}`
      : `${agencyPayouts.filter((p) => p.status === "pending").length} Pending`;
    const reserveText = walletStatement
      ? `৳${Math.round(walletStatement.reserved_paisa / 100).toLocaleString()}`
      : `${agencyPayouts.filter((p) => p.status === "rejected").length} Holds`;
    const activeCommissionPct =
      walletStatement?.commission_rate ?? selectedAgency?.commissionRate ?? commissionRate;

    const handleExportAgencyStatementCsv = async () => {
      const rows = [
        ["Reference", "Agency", "Date", "Amount", "Status"],
        ...statementItems.map((it) => [it.ref, selectedAgency?.name || "", it.date, it.amt, it.st]),
      ];
      const csv = rows.map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
      await exportCsvOrTextFile({
        filename: `agency-statement-${selectedAgency?.agencyId || "wallet"}.csv`,
        content: csv,
        title: `${selectedAgency?.name || "Agency"} Statement`,
      });
    };

    return (
      <View style={{ flex: 1, backgroundColor: "#fff" }}>
        <View style={styles.subHeader}>
          <TouchableOpacity onPress={goBack} style={styles.backBtn}>
            <RTLIcon name="arrow-back" size={20} color="#0f172a" />
          </TouchableOpacity>
          <View>
            <Text style={styles.subHeaderTitle}>Payment Analysis & Wallet</Text>
            <Text style={{ fontSize: 12, color: "#64748b" }}>{selectedAgency?.name}</Text>
          </View>
          <TouchableOpacity style={styles.moreBtn} onPress={handleExportAgencyStatementCsv}>
            <Ionicons name="download-outline" size={20} color="#0f172a" />
          </TouchableOpacity>
        </View>

        <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
          <View style={styles.keyMetricsGrid}>
            <View style={[styles.keyMetricCard, { backgroundColor: "#ecfdf5" }]}>
              <Text style={[styles.keyMetricLabel, { color: "#047857" }]}>Available</Text>
              <Text style={styles.keyMetricValue}>{availableText}</Text>
            </View>
            <View style={[styles.keyMetricCard, { backgroundColor: "#fffbeb" }]}>
              <Text style={[styles.keyMetricLabel, { color: "#b45309" }]}>Pending Payout</Text>
              <Text style={styles.keyMetricValue}>{pendingText}</Text>
            </View>
            <View style={[styles.keyMetricCard, { backgroundColor: "#fef2f2" }]}>
              <Text style={[styles.keyMetricLabel, { color: "#b91c1c" }]}>Reserved / Hold</Text>
              <Text style={styles.keyMetricValue}>{reserveText}</Text>
            </View>
          </View>

          <View style={styles.bizCard}>
            <View style={styles.bizRow}>
              <Text style={styles.bizLabel}>Commission Tier</Text>
              <Text style={styles.bizValueText}>{Number(activeCommissionPct).toFixed(1)}%</Text>
            </View>
            <View style={styles.bizRow}>
              <Text style={styles.bizLabel}>Staff Accounts</Text>
              <Text style={styles.bizValueText}>
                {walletStatement ? `${walletStatement.staff.length} Staff` : "Ledger Linked"}
              </Text>
            </View>
            <View style={[styles.bizRow, { borderBottomWidth: 0 }]}>
              <Text style={styles.bizLabel}>Verification</Text>
              <Text style={styles.bizVerifiedText}>
                {selectedAgency?.status || "Pending"}{" "}
                <Ionicons
                  name={selectedAgency?.status === "Verified" ? "checkmark-circle" : "time-outline"}
                  size={14}
                  color={selectedAgency?.status === "Verified" ? "#047857" : "#d97706"}
                />
              </Text>
            </View>
          </View>

          <View style={[styles.section, { marginTop: 16 }]}>
            <View style={styles.sectionHeaderRow}>
              <Text style={styles.sectionTitle}>Payout History & Statements</Text>
              <TouchableOpacity onPress={handleExportAgencyStatementCsv}>
                <Text style={styles.linkText}>Export CSV</Text>
              </TouchableOpacity>
            </View>

            {statementItems.length === 0 ? (
              <View style={{ alignItems: "center", paddingVertical: 32 }}>
                <Ionicons name="receipt-outline" size={40} color="#94a3b8" />
                <Text style={{ marginTop: 8, fontSize: 14, color: "#475569", fontWeight: "600" }}>
                  No Ledger Statements Yet
                </Text>
                <Text style={{ marginTop: 4, fontSize: 12, color: "#94a3b8" }}>
                  Completed payouts and ledger settlements will appear here.
                </Text>
              </View>
            ) : (
              statementItems.map((item, idx) => (
                <View key={item.ref || `payout-${idx}`} style={styles.contractItemRow}>
                  <View style={styles.contractItemLeft}>
                    <View
                      style={[
                        styles.contractAvatarCircle,
                        {
                          backgroundColor:
                            item.st === "Completed"
                              ? "#d1fae5"
                              : item.st === "Hold"
                              ? "#fee2e2"
                              : "#ffedd5",
                        },
                      ]}
                    >
                      <FontAwesome5
                        name="credit-card"
                        size={16}
                        color={
                          item.st === "Completed"
                            ? "#047857"
                            : item.st === "Hold"
                            ? "#ef4444"
                            : "#c2410c"
                        }
                      />
                    </View>
                    <View>
                      <Text style={styles.contractName}>
                        {item.ref} • {selectedAgency?.name}
                      </Text>
                      <Text style={styles.contractExpiry}>{item.date}</Text>
                    </View>
                  </View>
                  <View style={{ alignItems: "flex-end" }}>
                    <Text style={{ fontSize: 15, fontWeight: "600", color: "#0f172a" }}>
                      {item.amt}
                    </Text>
                    <Text
                      style={{
                        fontSize: 12,
                        fontWeight: "600",
                        color:
                          item.st === "Completed"
                            ? "#047857"
                            : item.st === "Hold"
                            ? "#ef4444"
                            : "#c2410c",
                      }}
                    >
                      {item.st}
                    </Text>
                  </View>
                </View>
              ))
            )}
          </View>
        </ScrollView>

        <View style={styles.bottomFixedBtnContainer}>
          <TouchableOpacity
            style={styles.bottomFixedBtn}
            onPress={() => {
              setPayoutTab("pending");
              navigateTo("commission_tiers");
            }}
          >
            <Text style={styles.bottomFixedBtnText}>Open Payout Queue & Commissions</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  };

  // --------------------------------------------------------------------------
  // 13. BOOKINGS SCREEN
  // --------------------------------------------------------------------------
  const renderBookings = () => {
    const filteredBookings = agencyBookingsList.filter((b) => {
      if (bookingFilterTab === "All") return true;
      return b.status === bookingFilterTab;
    });

    return (
      <View style={{ flex: 1, backgroundColor: "#fff" }}>
        <View style={styles.subHeader}>
          <TouchableOpacity onPress={goBack} style={styles.backBtn}>
            <RTLIcon name="arrow-back" size={20} color="#0f172a" />
          </TouchableOpacity>
          <Text style={styles.subHeaderTitle}>Agency Bookings</Text>
          <TouchableOpacity style={styles.moreBtn}>
            <Ionicons name="ellipsis-horizontal" size={20} color="#0f172a" />
          </TouchableOpacity>
        </View>

        <View style={styles.tabsHeader}>
          {(["All", "Confirmed", "Pending", "Completed"] as const).map((tab) => (
            <TouchableOpacity
              key={tab}
              style={[styles.tabBtn, bookingFilterTab === tab && styles.tabBtnActive]}
              onPress={() => setBookingFilterTab(tab)}
            >
              <Text
                style={[
                  styles.tabBtnText,
                  bookingFilterTab === tab && styles.tabBtnTextActive,
                ]}
              >
                {tab}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
          {filteredBookings.length > 0 ? (
            filteredBookings.map((b) => (
              <View key={b.id} style={styles.agencyDirectoryCard}>
                <View style={styles.agencyCardHeader}>
                  <View style={{ flex: 1 }}>
                    <View style={styles.nameBadgeRow}>
                      <Text style={styles.agencyDirectoryName}>{b.bookingRef}</Text>
                    <View
                      style={[
                        styles.statusBadge,
                        {
                          backgroundColor:
                            b.status === "Confirmed"
                              ? "#d1fae5"
                              : b.status === "Completed"
                              ? "#dbeafe"
                              : "#ffedd5",
                        },
                      ]}
                    >
                      <Text
                        style={[
                          styles.statusBadgeText,
                          {
                            color:
                              b.status === "Confirmed"
                                ? "#047857"
                                : b.status === "Completed"
                                ? "#1d4ed8"
                                : "#c2410c",
                          },
                        ]}
                      >
                        {b.status}
                      </Text>
                    </View>
                  </View>
                  <Text style={{ fontSize: 13, fontWeight: "500", color: "#334155", marginTop: 4 }}>
                    {b.packageName}
                  </Text>
                  <Text style={{ fontSize: 12, color: "#64748b", marginTop: 2 }}>
                    Customer: {b.customerName} • Agency: {b.agencyName}
                  </Text>
                </View>

                <Text style={{ fontSize: 15, fontWeight: "600", color: "#0f172a" }}>
                  {b.amount}
                </Text>
              </View>
            </View>
          ))
        ) : (
          <View style={{ padding: 32, alignItems: "center" }}>
            <Ionicons name="receipt-outline" size={44} color="#94A3B8" />
            <Text style={{ fontSize: 16, fontWeight: "700", color: "#1E293B", marginTop: 10 }}>
              No Agency Bookings Found
            </Text>
            <Text style={{ fontSize: 13, color: "#64748B", textAlign: "center", marginTop: 4 }}>
              There are no {bookingFilterTab !== "All" ? bookingFilterTab.toLowerCase() : ""} bookings currently in this filter.
            </Text>
          </View>
        )}
        </ScrollView>

        <View style={styles.bottomFixedBtnContainer}>
          <TouchableOpacity
            style={styles.bottomFixedBtn}
            onPress={() => showLocalizedAlert("Manual Booking", "Opening manual booking entry form...")}
          >
            <Text style={styles.bottomFixedBtnText}>Create Manual Booking</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  };

  // --------------------------------------------------------------------------
  // 14. AGENCY COMMISSION TIER MANAGER & BANK PAYOUTS (REQUIREMENT 3)
  // --------------------------------------------------------------------------
  const renderCommissionTiers = () => {
    const pendingPayouts = payoutRequests.filter((p) => p.status === "pending");
    const processedPayouts = payoutRequests.filter((p) => p.status === "paid_out");
    const activePayouts =
      payoutTab === "pending"
        ? pendingPayouts
        : payoutTab === "processed"
        ? processedPayouts
        : payoutRequests;

    return (
      <View style={{ flex: 1, backgroundColor: "#ffffff" }}>
        {/* Header */}
        <View style={styles.subHeader}>
          <TouchableOpacity onPress={goBack} style={styles.backBtn}>
            <RTLIcon name="arrow-back" size={20} color="#0f172a" />
          </TouchableOpacity>
          <View style={{ flex: 1 }}>
            <Text style={styles.subHeaderTitle}>Commission & Payout Manager</Text>
            <Text style={{ fontSize: 12, color: "#64748b" }}>
              Configure custom splits (5% - 12%) & review bank payouts
            </Text>
          </View>
          <TouchableOpacity
            style={styles.moreBtn}
            onPress={async () => {
              const rows = [
                ["Reference", "Agency", "License", "Gross", "Commission Fee", "Net Payout", "Status", "Requested At"],
                ...payoutRequests.map((p) => [
                  p.reference,
                  p.agency_name,
                  p.license_number,
                  p.amount,
                  p.commission_fee,
                  p.net_amount,
                  p.status,
                  p.requested_at,
                ]),
              ];
              const csv = rows
                .map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(","))
                .join("\n");
              await exportCsvOrTextFile({
                filename: "agency-commissions-payouts.csv",
                content: csv,
                title: "Agency Commissions & Payouts Ledger",
              });
            }}
          >
            <Ionicons name="download-outline" size={20} color="#0f172a" />
          </TouchableOpacity>
        </View>

        {/* Section Tabs */}
        <View style={styles.tabsHeader}>
          <TouchableOpacity
            style={[styles.tabBtn, payoutTab === "pending" && styles.tabBtnActive]}
            onPress={() => setPayoutTab("pending")}
          >
            <Text style={[styles.tabBtnText, payoutTab === "pending" && styles.tabBtnTextActive]}>
              Bank Payouts ({pendingPayouts.length})
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.tabBtn, payoutTab === "processed" && styles.tabBtnActive]}
            onPress={() => setPayoutTab("processed")}
          >
            <Text style={[styles.tabBtnText, payoutTab === "processed" && styles.tabBtnTextActive]}>
              Disbursed History
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.tabBtn, payoutTab === "all" && styles.tabBtnActive]}
            onPress={() => setPayoutTab("all")}
          >
            <Text style={[styles.tabBtnText, payoutTab === "all" && styles.tabBtnTextActive]}>
              Commission Splits (5%-12%)
            </Text>
          </TouchableOpacity>
        </View>

        <ScrollView style={styles.container} contentContainerStyle={styles.scrollContent}>
          {payoutTab === "all" ? (
            /* TAB 1: COMMISSION SPLITS & TIER MANAGER */
            <View>
              {/* Active Tier Summary Card */}
              <View style={styles.commSummaryCard}>
                <View style={styles.commSummaryHeader}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.commSummaryTitle}>Platform Base Commission</Text>
                    <Text style={styles.commSummarySub}>
                      Applicable to gross booking volume across connected channels
                    </Text>
                  </View>
                  <View style={styles.commRateCircle}>
                    <Text style={styles.commRateBigText}>{commissionRate.toFixed(1)}%</Text>
                    <Text style={styles.commRateSmallText}>Platform Fee</Text>
                  </View>
                </View>

                {/* Visual Ratio Progress Bar */}
                <View style={styles.ratioBarContainer}>
                  <View
                    style={[
                      styles.ratioBarPlatform,
                      { width: `${Math.min(100, Math.max(10, commissionRate * 4))}%` },
                    ]}
                  />
                  <View style={styles.ratioBarPartner} />
                </View>
                <View style={styles.ratioLegendRow}>
                  <Text style={styles.ratioLegendText}>
                    Platform Retained:{" "}
                    <Text style={{ fontWeight: "700", color: "#047857" }}>
                      {commissionRate.toFixed(1)}%
                    </Text>
                  </Text>
                  <Text style={styles.ratioLegendText}>
                    Agency Payout Share:{" "}
                    <Text style={{ fontWeight: "700", color: "#2563eb" }}>
                      {(100 - commissionRate).toFixed(1)}%
                    </Text>
                  </Text>
                </View>
              </View>

              {/* Preset Tier Selector (5% to 12%) */}
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>Commission Tier Presets (5% - 12%)</Text>
                <View style={styles.tierGrid}>
                  {[
                    { label: "Starter", rate: 5.0, desc: "High Volume / Strategic Partners", color: "#047857" },
                    { label: "Bronze", rate: 8.0, desc: "Standard Regional Tour Operator", color: "#b45309" },
                    { label: "Gold", rate: 10.0, desc: "Default Marketplace Rate", color: "#d97706" },
                    { label: "Platinum", rate: 12.0, desc: "Full-Service Managed Listing", color: "#7e22ce" },
                  ].map((tier) => {
                    const isSelected = Math.abs(commissionRate - tier.rate) < 0.1;
                    return (
                      <TouchableOpacity
                        key={tier.label}
                        style={[
                          styles.tierCard,
                          isSelected && { borderColor: tier.color, backgroundColor: "#f8fafc" },
                        ]}
                        onPress={() => setCommissionRate(tier.rate)}
                      >
                        <View
                          style={{
                            flexDirection: "row",
                            justifyContent: "space-between",
                            alignItems: "center",
                          }}
                        >
                          <Text style={[styles.tierCardTitle, isSelected && { color: tier.color }]}>
                            {tier.label}
                          </Text>
                          <Text style={[styles.tierCardRate, isSelected && { color: tier.color }]}>
                            {tier.rate.toFixed(1)}%
                          </Text>
                        </View>
                        <Text style={styles.tierCardDesc}>{tier.desc}</Text>
                        {isSelected && (
                          <View style={[styles.tierActivePill, { backgroundColor: tier.color }]}>
                            <Text style={styles.tierActivePillText}>SELECTED</Text>
                          </View>
                        )}
                      </TouchableOpacity>
                    );
                  })}
                </View>
              </View>

              {/* Custom Commission Split Stepper (5% to 12%) */}
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>Custom Split Stepper</Text>
                <View style={styles.stepperContainer}>
                  <Text style={styles.stepperHelpText}>
                    Configure custom commission split between 5.0% and 12.0% in 0.5% increments
                  </Text>
                  <View style={styles.stepperRow}>
                    <TouchableOpacity
                      style={[styles.stepperBtn, commissionRate <= 5.0 && styles.stepperBtnDisabled]}
                      onPress={() => setCommissionRate((prev) => Math.max(5.0, prev - 0.5))}
                      disabled={commissionRate <= 5.0}
                    >
                      <Ionicons
                        name="remove"
                        size={20}
                        color={commissionRate <= 5.0 ? "#cbd5e1" : "#0f172a"}
                      />
                    </TouchableOpacity>

                    <View style={styles.stepperDisplay}>
                      <Text style={styles.stepperValueText}>{commissionRate.toFixed(1)}%</Text>
                      <Text style={styles.stepperSubText}>Target Commission Rate</Text>
                    </View>

                    <TouchableOpacity
                      style={[styles.stepperBtn, commissionRate >= 12.0 && styles.stepperBtnDisabled]}
                      onPress={() => setCommissionRate((prev) => Math.min(12.0, prev + 0.5))}
                      disabled={commissionRate >= 12.0}
                    >
                      <Ionicons
                        name="add"
                        size={20}
                        color={commissionRate >= 12.0 ? "#cbd5e1" : "#0f172a"}
                      />
                    </TouchableOpacity>
                  </View>
                </View>
              </View>

              {/* Vertical Category Splits */}
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>Vertical Category Matrix</Text>
                <View style={styles.verticalSplitCard}>
                  <View style={styles.verticalRow}>
                    <View style={{ flexDirection: "row", alignItems: "center" }}>
                      <FontAwesome5 name="plane" size={14} color="#2563eb" style={{ marginEnd: 8 }} />
                      <Text style={styles.verticalName}>Flight Bookings</Text>
                    </View>
                    <TextInput
                      style={styles.verticalInput}
                      value={verticalSplits.flights}
                      onChangeText={(t) => setVerticalSplits((prev) => ({ ...prev, flights: t }))}
                    />
                  </View>

                  <View style={styles.verticalRow}>
                    <View style={{ flexDirection: "row", alignItems: "center" }}>
                      <FontAwesome5 name="hotel" size={14} color="#047857" style={{ marginEnd: 8 }} />
                      <Text style={styles.verticalName}>Hotel Reservations</Text>
                    </View>
                    <TextInput
                      style={styles.verticalInput}
                      value={verticalSplits.hotels}
                      onChangeText={(t) => setVerticalSplits((prev) => ({ ...prev, hotels: t }))}
                    />
                  </View>

                  <View style={styles.verticalRow}>
                    <View style={{ flexDirection: "row", alignItems: "center" }}>
                      <FontAwesome5 name="map-marked-alt" size={14} color="#7e22ce" style={{ marginEnd: 8 }} />
                      <Text style={styles.verticalName}>Tour Packages</Text>
                    </View>
                    <TextInput
                      style={styles.verticalInput}
                      value={verticalSplits.tours}
                      onChangeText={(t) => setVerticalSplits((prev) => ({ ...prev, tours: t }))}
                    />
                  </View>

                  <View style={[styles.verticalRow, { borderBottomWidth: 0 }]}>
                    <View style={{ flexDirection: "row", alignItems: "center" }}>
                      <FontAwesome5 name="train" size={14} color="#c2410c" style={{ marginEnd: 8 }} />
                      <Text style={styles.verticalName}>Intercity Transit & Rail</Text>
                    </View>
                    <TextInput
                      style={styles.verticalInput}
                      value={verticalSplits.train}
                      onChangeText={(t) => setVerticalSplits((prev) => ({ ...prev, train: t }))}
                    />
                  </View>
                </View>
              </View>

              {/* Target Scope */}
              <View style={styles.section}>
                <Text style={styles.sectionTitle}>Application Scope</Text>
                <View style={{ flexDirection: "row", gap: 8 }}>
                  <TouchableOpacity
                    style={[
                      styles.scopeBtn,
                      commissionScope === "global" && styles.scopeBtnActive,
                    ]}
                    onPress={() => setCommissionScope("global")}
                  >
                    <Ionicons
                      name="globe-outline"
                      size={16}
                      color={commissionScope === "global" ? "#ffffff" : "#475569"}
                    />
                    <Text
                      style={[
                        styles.scopeBtnText,
                        commissionScope === "global" && styles.scopeBtnTextActive,
                      ]}
                    >
                      Global (All Agencies)
                    </Text>
                  </TouchableOpacity>

                  <TouchableOpacity
                    style={[
                      styles.scopeBtn,
                      commissionScope === "agency" && styles.scopeBtnActive,
                    ]}
                    onPress={() => setCommissionScope("agency")}
                  >
                    <Ionicons
                      name="business-outline"
                      size={16}
                      color={commissionScope === "agency" ? "#ffffff" : "#475569"}
                    />
                    <Text
                      style={[
                        styles.scopeBtnText,
                        commissionScope === "agency" && styles.scopeBtnTextActive,
                      ]}
                      numberOfLines={1}
                    >
                      {selectedAgency ? selectedAgency.name : "Selected Agency"}
                    </Text>
                  </TouchableOpacity>
                </View>
              </View>

              {/* Save Commission CTA */}
              <TouchableOpacity
                style={styles.saveCommissionBtn}
                onPress={handleSaveCommissionSplits}
              >
                <Ionicons name="save-outline" size={18} color="#ffffff" style={{ marginEnd: 8 }} />
                <Text style={styles.saveCommissionBtnText}>
                  Save & Apply Commission Configuration
                </Text>
              </TouchableOpacity>
            </View>
          ) : (
            /* TAB 2: REVIEW AGENCY BANK PAYOUT REQUESTS */
            <View>
              {activePayouts.length === 0 ? (
                <View style={{ alignItems: "center", paddingVertical: 48 }}>
                  <Ionicons name="card-outline" size={48} color="#94a3b8" />
                  <Text style={{ marginTop: 10, fontSize: 15, fontWeight: "600", color: "#334155" }}>
                    No Payout Requests
                  </Text>
                  <Text style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>
                    There are no {payoutTab} settlement requests in the queue.
                  </Text>
                </View>
              ) : (
                activePayouts.map((payout) => (
                  <View key={payout.id} style={styles.payoutCard}>
                    <View style={styles.payoutCardHeader}>
                      <View style={{ flex: 1 }}>
                        <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
                          <Text style={styles.payoutAgencyName}>{payout.agency_name}</Text>
                          <View
                            style={[
                              styles.payoutStatusBadge,
                              {
                                backgroundColor:
                                  payout.status === "paid_out"
                                    ? "#d1fae5"
                                    : payout.status === "rejected"
                                    ? "#fee2e2"
                                    : "#ffedd5",
                              },
                            ]}
                          >
                            <Text
                              style={[
                                styles.payoutStatusBadgeText,
                                {
                                  color:
                                    payout.status === "paid_out"
                                      ? "#047857"
                                      : payout.status === "rejected"
                                      ? "#b91c1c"
                                      : "#c2410c",
                                },
                              ]}
                            >
                              {payout.status === "paid_out"
                                ? "Disbursed"
                                : payout.status === "rejected"
                                ? "Rejected"
                                : "Pending Review"}
                            </Text>
                          </View>
                        </View>
                        <Text style={styles.payoutLicenseText}>
                          Trade License: #{payout.license_number} • Ref: {payout.reference}
                        </Text>
                      </View>
                      <Text style={styles.payoutAmountBig}>{payout.amount}</Text>
                    </View>

                    {/* Bank Details Strip */}
                    <View style={styles.payoutBankDetailsBox}>
                      <View style={styles.payoutBankRow}>
                        <View style={{ flexDirection: "row", alignItems: "center" }}>
                          <FontAwesome5 name="university" size={14} color="#0f172a" style={{ marginEnd: 6 }} />
                          <Text style={styles.payoutBankName}>{payout.bank_name}</Text>
                        </View>
                        <Text style={styles.payoutAccountNum}>{payout.account_number}</Text>
                      </View>
                      <View style={styles.payoutBankRowSub}>
                        <Text style={styles.payoutAccountTitle}>Account: {payout.account_name}</Text>
                        <Text style={styles.payoutRouting}>Routing: {payout.routing_number}</Text>
                      </View>
                    </View>

                    {/* Financial Reconciliation Breakdown */}
                    <View style={styles.payoutFinancialsRow}>
                      <View style={styles.financialCol}>
                        <Text style={styles.financialLabel}>Commission Retained</Text>
                        <Text style={styles.financialValue}>{payout.commission_fee}</Text>
                      </View>
                      <View style={styles.financialCol}>
                        <Text style={styles.financialLabel}>Net Bank Settlement</Text>
                        <Text style={[styles.financialValue, { color: "#047857", fontWeight: "700" }]}>
                          {payout.net_amount}
                        </Text>
                      </View>
                      <View style={styles.financialCol}>
                        <Text style={styles.financialLabel}>Ledger Balance</Text>
                        <Text style={styles.financialValue}>{payout.commission_balance}</Text>
                      </View>
                    </View>

                    {/* Actions if pending */}
                    {payout.status === "pending" && (
                      <View style={styles.payoutActionRow}>
                        <TouchableOpacity
                          style={styles.payoutRejectBtn}
                          onPress={() => handleRejectPayout(payout)}
                        >
                          <Ionicons name="close-circle-outline" size={16} color="#b91c1c" style={{ marginEnd: 4 }} />
                          <Text style={styles.payoutRejectBtnText}>Reject Payout</Text>
                        </TouchableOpacity>

                        <TouchableOpacity
                          style={styles.payoutApproveBtn}
                          onPress={() => handleApprovePayout(payout)}
                        >
                          <Ionicons name="checkmark-done" size={16} color="#ffffff" style={{ marginEnd: 4 }} />
                          <Text style={styles.payoutApproveBtnText}>Approve Settlement</Text>
                        </TouchableOpacity>
                      </View>
                    )}
                  </View>
                ))
              )}
            </View>
          )}
        </ScrollView>
      </View>
    );
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <FocusAwareStatusBar style="dark" backgroundColor="#ffffff" />
      {currentScreen === "dashboard" && renderDashboard()}
      {currentScreen === "add_agency" && renderAddAgency()}
      {currentScreen === "details" && renderDetails()}
      {currentScreen === "agency_ads" && renderAgencyAds()}
      {currentScreen === "global_ads" && renderGlobalAds()}
      {currentScreen === "verification" && renderVerification()}
      {currentScreen === "contracts" && renderContracts()}
      {currentScreen === "analytics" && renderAnalytics()}
      {currentScreen === "documents" && renderDocuments()}
      {currentScreen === "payments" && renderGlobalPayments()}
      {currentScreen === "agency_payments" && renderAgencyPayments()}
      {currentScreen === "bookings" && renderBookings()}
      {currentScreen === "support_center" && renderSupportCenterFlow()}
      {currentScreen === "commission_tiers" && renderCommissionTiers()}

      {/* Partner Support Quick Modal */}
      <Modal
        visible={supportModalVisible}
        transparent
        animationType="slide"
        onRequestClose={() => setSupportModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <View style={styles.modalHeader}>
              <View style={{ flexDirection: "row", alignItems: "center" }}>
                <FontAwesome5 name="headset" size={18} color="#4338ca" style={{ marginEnd: 8 }} />
                <Text style={styles.modalTitle}>Partner Support & Help</Text>
              </View>
              <TouchableOpacity onPress={() => setSupportModalVisible(false)}>
                <Ionicons name="close" size={22} color="#0f172a" />
              </TouchableOpacity>
            </View>

            <View style={styles.modalBody}>
              <Text style={{ fontSize: 13, color: "#475569", marginBottom: 14 }}>
                Contact admin support operations or launch the full Support Center workspace.
              </Text>

              <TouchableOpacity
                style={styles.supportOptionBtn}
                onPress={() => {
                  setSupportModalVisible(false);
                  navigateTo("support_center");
                }}
              >
                <View style={[styles.supportOptionIcon, { backgroundColor: "#e0e7ff" }]}>
                  <Ionicons name="document-text" size={18} color="#4338ca" />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.supportOptionTitle}>Open Support Center Workspace</Text>
                  <Text style={styles.supportOptionSub}>Full Live Feed & Response Editor</Text>
                </View>
                <RTLIcon name="chevron-forward" size={16} color="#94a3b8" />
              </TouchableOpacity>

              <TouchableOpacity
                style={styles.supportOptionBtn}
                onPress={() => {
                  setSupportModalVisible(false);
                  handleCall("01863054816");
                }}
              >
                <View style={[styles.supportOptionIcon, { backgroundColor: "#ecfdf5" }]}>
                  <Ionicons name="call" size={18} color="#047857" />
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.supportOptionTitle}>24/7 Phone Support Hotline</Text>
                  <Text style={styles.supportOptionSub}>Dial 01863054816 directly</Text>
                </View>
                <RTLIcon name="chevron-forward" size={16} color="#94a3b8" />
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Create New Ad Campaign Modal */}
      <Modal
        visible={createAdModalVisible}
        transparent
        animationType="slide"
        onRequestClose={() => setCreateAdModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Create New Ad Campaign</Text>
              <TouchableOpacity onPress={() => setCreateAdModalVisible(false)}>
                <Ionicons name="close" size={22} color="#0f172a" />
              </TouchableOpacity>
            </View>

            <View style={styles.modalBody}>
              <Text style={{ fontSize: 13, color: "#64748b", marginBottom: 12 }}>
                Agency: <Text style={{ fontWeight: "600", color: "#0f172a" }}>{selectedAgency.name}</Text>
              </Text>

              <Text style={styles.inputLabel}>Campaign Title</Text>
              <TextInput
                style={styles.modalInput}
                placeholder="e.g. Autumn Luxury Escape Banner"
                placeholderTextColor="#94a3b8"
                value={newAdTitle}
                onChangeText={setNewAdTitle}
              />

              <Text style={styles.inputLabel}>Ad Type</Text>
              <View style={{ flexDirection: "row", gap: 8, marginBottom: 12 }}>
                {(["Banner Ad", "Sponsored Package", "Video Ad"] as const).map((t) => (
                  <TouchableOpacity
                    key={t}
                    style={{
                      flex: 1,
                      paddingVertical: 8,
                      borderRadius: 8,
                      borderWidth: 1,
                      borderColor: newAdType === t ? "#7e22ce" : "#e2e8f0",
                      backgroundColor: newAdType === t ? "#f3e8ff" : "#f8fafc",
                      alignItems: "center",
                    }}
                    onPress={() => setNewAdType(t)}
                  >
                    <Text style={{ fontSize: 12, fontWeight: "600", color: newAdType === t ? "#7e22ce" : "#475569" }}>
                      {t}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <Text style={styles.inputLabel}>Daily Budget</Text>
              <TextInput
                style={styles.modalInput}
                placeholder="e.g. $100/day"
                placeholderTextColor="#94a3b8"
                value={newAdBudget}
                onChangeText={setNewAdBudget}
              />

              <Text style={styles.inputLabel}>Target Package Name</Text>
              <TextInput
                style={styles.modalInput}
                placeholder="e.g. Dubai Desert Safari VIP"
                placeholderTextColor="#94a3b8"
                value={newAdTargetPackage}
                onChangeText={setNewAdTargetPackage}
              />

              <TouchableOpacity
                style={[styles.modalSubmitBtn, { backgroundColor: "#7e22ce" }]}
                onPress={handleCreateAdCampaign}
              >
                <Text style={styles.modalSubmitBtnText}>Launch Campaign</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Add Agency Quick Modal */}
      <Modal
        visible={addAgencyModalVisible}
        transparent
        animationType="slide"
        onRequestClose={() => setAddAgencyModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Quick Add Agency</Text>
              <TouchableOpacity onPress={() => setAddAgencyModalVisible(false)}>
                <Ionicons name="close" size={22} color="#0f172a" />
              </TouchableOpacity>
            </View>

            <View style={styles.modalBody}>
              <Text style={styles.inputLabel}>Agency Name</Text>
              <TextInput
                style={styles.modalInput}
                placeholder="e.g. Acme Tours"
                placeholderTextColor="#94a3b8"
                value={newAgencyName}
                onChangeText={setNewAgencyName}
              />

              <Text style={styles.inputLabel}>Location / Country</Text>
              <TextInput
                style={styles.modalInput}
                placeholder="e.g. Dubai, UAE"
                placeholderTextColor="#94a3b8"
                value={newAgencyLocation}
                onChangeText={setNewAgencyLocation}
              />

              <TouchableOpacity
                style={styles.modalSubmitBtn}
                onPress={() => {
                  setAddAgencyModalVisible(false);
                  navigateTo("add_agency");
                }}
              >
                <Text style={styles.modalSubmitBtnText}>Open Full Add Stepper Wizard</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* DOUBLE-CONFIRMATION SECURITY MODAL (REQUIREMENT 2: SUSPEND AGENCY, REVOKE LICENSE, BAN AGENCY) */}
      <Modal
        visible={securityModal.visible}
        transparent
        animationType="fade"
        onRequestClose={closeSecurityModal}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalCardLarge}>
            {/* Security Banner Header */}
            <View
              style={[
                styles.securityModalBanner,
                {
                  backgroundColor:
                    securityModal.actionType === "ban" || securityModal.actionType === "revoke_license"
                      ? "#fee2e2"
                      : "#ffedd5",
                },
              ]}
            >
              <FontAwesome5
                name={
                  securityModal.actionType === "revoke_license"
                    ? "file-excel"
                    : securityModal.actionType === "ban"
                    ? "exclamation-triangle"
                    : "shield-alt"
                }
                size={22}
                color={
                  securityModal.actionType === "ban" || securityModal.actionType === "revoke_license"
                    ? "#b91c1c"
                    : "#c2410c"
                }
                style={{ marginEnd: 10 }}
              />
              <View style={{ flex: 1 }}>
                <Text
                  style={[
                    styles.securityModalBannerTitle,
                    {
                      color:
                        securityModal.actionType === "ban" || securityModal.actionType === "revoke_license"
                          ? "#991b1b"
                          : "#9a3412",
                    },
                  ]}
                >
                  {securityModal.actionType === "revoke_license"
                    ? "REGULATORY SANCTION: REVOKE LICENSE"
                    : securityModal.actionType === "ban"
                    ? "EXECUTIVE SANCTION: PERMANENT BAN"
                    : "OPERATIONAL ACTION: SUSPEND AGENCY"}
                </Text>
                <Text style={styles.securityModalBannerSub}>
                  Double-confirmation required. All actions logged to admin_activity_logs.
                </Text>
              </View>
              <TouchableOpacity onPress={closeSecurityModal}>
                <Ionicons name="close" size={22} color="#0f172a" />
              </TouchableOpacity>
            </View>

            <ScrollView style={{ padding: 16 }}>
              {/* Target Agency Summary */}
              <View style={styles.targetAccountBox}>
                <Text style={styles.targetAccountLabel}>Target Agency Partner:</Text>
                <Text style={styles.targetAccountName}>{securityModal.agency?.name}</Text>
                <Text style={styles.targetAccountDetails}>
                  Trade License: #{securityModal.agency?.agencyId} • Status: {securityModal.agency?.status}
                </Text>
              </View>

              {/* Consequence Box */}
              <View style={styles.consequenceBox}>
                <Ionicons name="information-circle-outline" size={18} color="#475569" style={{ marginEnd: 8 }} />
                <Text style={styles.consequenceText}>
                  {securityModal.actionType === "revoke_license"
                    ? "Revoking trade license invalidates certified partner status, freezes pending settlement payouts, delists published packages, and mandates full regulatory re-vetting."
                    : securityModal.actionType === "ban"
                    ? "Permanently blacklists agency credentials, terminates team member dashboard sessions, and closes affiliate pipelines."
                    : "Suspends new booking acceptance and pauses active promotional campaigns until administratively resolved."}
                </Text>
              </View>

              {/* Input Step 1: Mandatory Admin Confirmation Reason */}
              <Text style={styles.securityInputLabel}>
                1. Admin Confirmation Reason <Text style={{ color: "#b91c1c" }}>*</Text>
              </Text>
              <TextInput
                style={styles.securityInput}
                placeholder="Enter detailed administrative/compliance justification (min 5 chars)..."
                placeholderTextColor="#94a3b8"
                multiline
                numberOfLines={3}
                value={securityModal.reason}
                onChangeText={(t) => setSecurityModal((prev) => ({ ...prev, reason: t }))}
              />

              {/* Input Step 2: Compliance Acknowledgement Checkbox */}
              <TouchableOpacity
                style={styles.checkboxRow}
                activeOpacity={0.8}
                onPress={() =>
                  setSecurityModal((prev) => ({ ...prev, acknowledged: !prev.acknowledged }))
                }
              >
                <Ionicons
                  name={securityModal.acknowledged ? "checkbox" : "square-outline"}
                  size={20}
                  color={securityModal.acknowledged ? "#0f172a" : "#94a3b8"}
                  style={{ marginEnd: 8 }}
                />
                <Text style={styles.checkboxLabel}>
                  I confirm that I have verified the operational breach and authorize this sanction
                  under company compliance governance for audit logging.
                </Text>
              </TouchableOpacity>

              {/* Input Step 3: Type 'CONFIRM' */}
              {(securityModal.actionType === "revoke_license" || securityModal.actionType === "ban") && (
                <View style={{ marginTop: 12 }}>
                  <Text style={styles.securityInputLabel}>
                    2. Type &quot;CONFIRM&quot; to authorize irreversible sanction:
                  </Text>
                  <TextInput
                    style={styles.confirmTextInput}
                    placeholder="CONFIRM"
                    placeholderTextColor="#94a3b8"
                    autoCapitalize="characters"
                    value={securityModal.confirmationPhrase}
                    onChangeText={(t) =>
                      setSecurityModal((prev) => ({ ...prev, confirmationPhrase: t }))
                    }
                  />
                </View>
              )}
            </ScrollView>

            {/* Modal Actions Footer */}
            <View style={styles.securityModalFooter}>
              <TouchableOpacity
                style={styles.securityCancelBtn}
                onPress={closeSecurityModal}
                disabled={securityModal.isSubmitting}
              >
                <Text style={styles.securityCancelBtnText}>Cancel</Text>
              </TouchableOpacity>

              <TouchableOpacity
                style={[
                  styles.securityExecuteBtn,
                  {
                    backgroundColor:
                      securityModal.actionType === "ban" || securityModal.actionType === "revoke_license"
                        ? "#b91c1c"
                        : "#c2410c",
                    opacity:
                      !securityModal.reason.trim() ||
                      securityModal.reason.trim().length < 5 ||
                      !securityModal.acknowledged ||
                      ((securityModal.actionType === "revoke_license" || securityModal.actionType === "ban") &&
                        securityModal.confirmationPhrase.trim().toUpperCase() !== "CONFIRM") ||
                      securityModal.isSubmitting
                        ? 0.5
                        : 1,
                  },
                ]}
                onPress={handleExecuteSecurityAction}
                disabled={
                  !securityModal.reason.trim() ||
                  securityModal.reason.trim().length < 5 ||
                  !securityModal.acknowledged ||
                  ((securityModal.actionType === "revoke_license" || securityModal.actionType === "ban") &&
                    securityModal.confirmationPhrase.trim().toUpperCase() !== "CONFIRM") ||
                  securityModal.isSubmitting
                }
              >
                {securityModal.isSubmitting ? (
                  <ActivityIndicator size="small" color="#ffffff" />
                ) : (
                  <Text style={styles.securityExecuteBtnText}>
                    {securityModal.actionType === "revoke_license"
                      ? "Authorize License Revocation"
                      : securityModal.actionType === "ban"
                      ? "Authorize Agency Ban"
                      : "Authorize Suspension"}
                  </Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Filter Directory Modal */}
      <Modal
        visible={filterModalVisible}
        transparent
        animationType="slide"
        onRequestClose={() => setFilterModalVisible(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Filter Directory</Text>
              <TouchableOpacity onPress={() => setFilterModalVisible(false)}>
                <Ionicons name="close" size={22} color="#0f172a" />
              </TouchableOpacity>
            </View>

            <View style={styles.modalBody}>
              <Text style={styles.inputLabel}>Filter by Status</Text>
              <View style={{ flexDirection: "row", flexWrap: "wrap", marginBottom: 16 }}>
                {(["All", "Verified", "Pending", "Suspended"] as const).map((st) => (
                  <TouchableOpacity
                    key={st}
                    style={{
                      paddingHorizontal: 14,
                      paddingVertical: 8,
                      borderRadius: 10,
                      backgroundColor: statusFilter === st ? "#047857" : "#f1f5f9",
                      marginEnd: 8,
                      marginBottom: 8,
                    }}
                    onPress={() => setStatusFilter(st)}
                  >
                    <Text
                      style={{
                        fontSize: 13,
                        fontWeight: "500",
                        color: statusFilter === st ? "#ffffff" : "#334155",
                      }}
                    >
                      {st}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>

              <TouchableOpacity
                style={styles.modalSubmitBtn}
                onPress={() => setFilterModalVisible(false)}
              >
                <Text style={styles.modalSubmitBtnText}>Apply Filter</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>

      {/* Cross-Platform Reject Payout Reason Modal (replaces iOS-only Alert.prompt) */}
      <Modal
        visible={rejectPayoutModal.visible}
        transparent
        animationType="fade"
        onRequestClose={() =>
          setRejectPayoutModal({ visible: false, payout: null, reason: "", submitting: false })
        }
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <View style={styles.modalHeader}>
              <Text style={styles.modalTitle}>Reject Payout Request</Text>
              <TouchableOpacity
                onPress={() =>
                  setRejectPayoutModal({ visible: false, payout: null, reason: "", submitting: false })
                }
              >
                <Ionicons name="close" size={22} color="#0f172a" />
              </TouchableOpacity>
            </View>
            <View style={styles.modalBody}>
              <Text style={{ fontSize: 13, color: "#475569", marginBottom: 10 }}>
                Enter compliance rejection note for {rejectPayoutModal.payout?.agency_name}:
              </Text>
              <TextInput
                style={{
                  borderWidth: 1,
                  borderColor: "#cbd5e1",
                  borderRadius: 10,
                  padding: 12,
                  minHeight: 80,
                  fontSize: 13,
                  color: "#0f172a",
                  marginBottom: 14,
                  textAlignVertical: "top",
                }}
                multiline
                placeholder="Reason for payout hold/rejection..."
                placeholderTextColor="#94a3b8"
                value={rejectPayoutModal.reason}
                onChangeText={(text) =>
                  setRejectPayoutModal((prev) => ({ ...prev, reason: text }))
                }
              />
              <TouchableOpacity
                style={[styles.modalSubmitBtn, { backgroundColor: "#b91c1c" }]}
                disabled={rejectPayoutModal.submitting}
                onPress={handleConfirmRejectPayout}
              >
                <Text style={styles.modalSubmitBtnText}>
                  {rejectPayoutModal.submitting ? "Rejecting..." : "Confirm Rejection"}
                </Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
};

const styles: any = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: "#ffffff",
  },
  container: {
    flex: 1,
    backgroundColor: "#f8fafc",
  },
  scrollContent: {
    padding: 16,
    paddingBottom: 40,
  },
  headerWithBtn: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingBottom: 16,
    borderBottomWidth: 1,
    borderBottomColor: "#f1f5f9",
    marginBottom: 16,
  },
  headerTitle: {
    fontSize: 22,
    fontWeight: "600",
    color: "#0f172a",
    letterSpacing: -0.3,
  },
  headerSubtitle: {
    fontSize: 13,
    color: "#64748b",
    marginTop: 2,
  },
  primaryAddBtnHeader: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#114b3d",
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderRadius: 10,
    elevation: 2,
  },
  primaryAddBtnHeaderText: {
    color: "#ffffff",
    fontSize: 13,
    fontWeight: "600",
  },
  subHeader: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: "#f1f5f9",
    backgroundColor: "#ffffff",
  },
  subHeaderTitle: {
    fontSize: 18,
    fontWeight: "600",
    color: "#0f172a",
  },
  backBtn: {
    padding: 4,
  },
  moreBtn: {
    padding: 4,
  },
  statsSection: {
    marginBottom: 20,
  },
  statsGrid: {
    flexDirection: "row",
  },
  mainStatCard: {
    flex: 1,
    backgroundColor: "#ffffff",
    borderRadius: 14,
    padding: 16,
    marginEnd: 6,
    borderWidth: 1,
    borderColor: "#e2e8f0",
    justifyContent: "space-between",
  },
  statLabel: {
    fontSize: 13,
    color: "#64748b",
    fontWeight: "500",
  },
  mainStatValue: {
    fontSize: 28,
    fontWeight: "600",
    color: "#0f172a",
    letterSpacing: -0.5,
    marginTop: 4,
  },
  trendRow: {
    flexDirection: "row",
    alignItems: "center",
    marginTop: 12,
  },
  trendText: {
    fontSize: 12,
    fontWeight: "500",
    color: "#047857",
  },
  smallStatsColumn: {
    flex: 1,
    marginStart: 6,
    justifyContent: "space-between",
  },
  smallStatCard: {
    backgroundColor: "#ffffff",
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: "#e2e8f0",
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 6,
  },
  statIconRow: {
    flexDirection: "row",
    alignItems: "center",
  },
  smallStatLabel: {
    fontSize: 12,
    color: "#64748b",
    fontWeight: "500",
    marginStart: 6,
  },
  smallStatValue: {
    fontSize: 14,
    fontWeight: "600",
    color: "#0f172a",
  },
  section: {
    marginBottom: 24,
  },
  sectionTitle: {
    fontSize: 16,
    fontWeight: "600",
    color: "#0f172a",
    marginBottom: 12,
  },
  sectionHeaderRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 12,
  },
  linkText: {
    fontSize: 13,
    color: "#2563eb",
    fontWeight: "500",
  },
  quickActionsGrid: {
    flexDirection: "row",
    justifyContent: "space-between",
  },
  quickActionBtn: {
    alignItems: "center",
    width: "18.5%",
  },
  quickActionIconCircle: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 6,
  },
  quickActionLabel: {
    fontSize: 12,
    fontWeight: "500",
    color: "#334155",
    textAlign: "center",
  },
  priorityCard: {
    backgroundColor: "#ffffff",
    borderRadius: 14,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  priorityItem: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    padding: 14,
  },
  priorityLeft: {
    flexDirection: "row",
    alignItems: "center",
  },
  priorityIconCircle: {
    width: 32,
    height: 32,
    borderRadius: 16,
    alignItems: "center",
    justifyContent: "center",
    marginEnd: 10,
  },
  priorityBoldCount: {
    fontSize: 14,
    fontWeight: "600",
    color: "#0f172a",
    marginEnd: 6,
  },
  priorityText: {
    fontSize: 13,
    color: "#334155",
    fontWeight: "500",
  },
  divider: {
    height: 1,
    backgroundColor: "#f1f5f9",
  },
  searchFilterRow: {
    flexDirection: "row",
    marginBottom: 10,
  },
  searchContainer: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#ffffff",
    borderWidth: 1,
    borderColor: "#cbd5e1",
    borderRadius: 10,
    paddingHorizontal: 12,
    height: 42,
    marginEnd: 8,
  },
  searchInput: {
    flex: 1,
    fontSize: 13,
    color: "#0f172a",
  },
  filterBtn: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#ffffff",
    borderWidth: 1,
    borderColor: "#cbd5e1",
    borderRadius: 10,
    paddingHorizontal: 14,
    height: 42,
  },
  filterBtnText: {
    fontSize: 13,
    color: "#334155",
    fontWeight: "500",
  },
  activeFilterContainer: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#d1fae5",
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
    marginBottom: 10,
  },
  activeFilterText: {
    fontSize: 12,
    fontWeight: "600",
    color: "#047857",
  },
  agencyDirectoryCard: {
    backgroundColor: "#ffffff",
    borderRadius: 14,
    padding: 14,
    borderWidth: 1,
    borderColor: "#e2e8f0",
    marginBottom: 10,
  },
  agencyCardHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-start",
  },
  agencyAvatarContainer: {
    flexDirection: "row",
  },
  agencyAvatarBg: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: "#f1f5f9",
    alignItems: "center",
    justifyContent: "center",
    marginEnd: 12,
  },
  agencyAvatarChar: {
    fontSize: 18,
    fontWeight: "600",
    color: "#047857",
  },
  nameBadgeRow: {
    flexDirection: "row",
    alignItems: "center",
  },
  agencyDirectoryName: {
    fontSize: 15,
    fontWeight: "600",
    color: "#0f172a",
    marginEnd: 6,
  },
  statusBadge: {
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4,
  },
  statusBadgeText: {
    fontSize: 12,
    fontWeight: "600",
  },
  ratingRow: {
    flexDirection: "row",
    alignItems: "center",
    marginTop: 2,
  },
  ratingText: {
    fontSize: 12,
    color: "#64748b",
    fontWeight: "600",
  },
  locationRow: {
    flexDirection: "row",
    alignItems: "center",
    marginTop: 2,
  },
  locationText: {
    fontSize: 12,
    color: "#64748b",
  },
  agencyCardMetricsRow: {
    flexDirection: "row",
    justifyContent: "space-around",
    marginTop: 12,
    paddingTop: 10,
    borderTopWidth: 1,
    borderTopColor: "#f8fafc",
  },
  metricLabel: {
    fontSize: 12,
    color: "#64748b",
    marginBottom: 2,
  },
  metricValue: {
    fontSize: 14,
    fontWeight: "600",
    color: "#0f172a",
  },
  viewAllDarkBtn: {
    backgroundColor: "#0F3F34",
    borderRadius: 10,
    paddingVertical: 13,
    alignItems: "center",
    marginTop: 10,
  },
  viewAllDarkBtnText: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "600",
  },
  profileSection: {
    flexDirection: "row",
    alignItems: "flex-start",
    backgroundColor: "#ffffff",
    padding: 16,
    borderRadius: 14,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  profileAvatarLarge: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: "#d1fae5",
    alignItems: "center",
    justifyContent: "center",
    marginEnd: 14,
  },
  profileAvatarText: {
    fontSize: 22,
    fontWeight: "600",
    color: "#047857",
  },
  profileInfo: {
    flex: 1,
  },
  profileName: {
    fontSize: 18,
    fontWeight: "600",
    color: "#0f172a",
  },
  profileRatingText: {
    fontSize: 13,
    fontWeight: "600",
    color: "#334155",
  },
  profileReviewCount: {
    fontWeight: "400",
    color: "#64748b",
  },
  verifiedBadgeInline: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
    alignSelf: "flex-start",
    marginTop: 6,
  },
  verifiedBadgeInlineText: {
    fontSize: 12,
    fontWeight: "600",
  },
  profileLocation: {
    fontSize: 12,
    color: "#64748b",
    marginTop: 6,
  },
  profileIdText: {
    fontSize: 12,
    color: "#94a3b8",
    marginTop: 2,
  },
  editBtn: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: "#cbd5e1",
  },
  editBtnText: {
    fontSize: 12,
    fontWeight: "500",
    color: "#334155",
  },
  keyMetricsGrid: {
    flexDirection: "row",
    justifyContent: "space-between",
    marginBottom: 16,
  },
  keyMetricCard: {
    flex: 1,
    backgroundColor: "#ffffff",
    borderRadius: 12,
    padding: 12,
    marginHorizontal: 3,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  keyMetricLabel: {
    fontSize: 12,
    color: "#64748b",
  },
  keyMetricValue: {
    fontSize: 16,
    fontWeight: "600",
    color: "#0f172a",
    marginTop: 4,
  },
  keyMetricTrend: {
    fontSize: 12,
    color: "#047857",
    fontWeight: "500",
    marginTop: 4,
  },
  performanceRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    backgroundColor: "#ffffff",
    padding: 14,
    borderRadius: 12,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  performanceCol: {
    alignItems: "center",
  },
  perfLabel: {
    fontSize: 12,
    color: "#64748b",
    marginBottom: 2,
  },
  perfVal: {
    fontSize: 14,
    fontWeight: "600",
    color: "#0f172a",
  },
  quickActions4Grid: {
    flexDirection: "row",
    justifyContent: "space-around",
  },
  quickAction4Btn: {
    alignItems: "center",
  },
  quickAction4Icon: {
    width: 44,
    height: 44,
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 4,
  },
  quickAction4Text: {
    fontSize: 12,
    fontWeight: "500",
    color: "#334155",
  },
  bizCard: {
    backgroundColor: "#ffffff",
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  bizRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: "#f8fafc",
  },
  bizLabel: {
    fontSize: 13,
    color: "#475569",
  },
  bizVerifiedText: {
    fontSize: 13,
    fontWeight: "600",
    color: "#047857",
  },
  bizValueText: {
    fontSize: 13,
    fontWeight: "500",
    color: "#0f172a",
  },
  contactList: {
    backgroundColor: "#ffffff",
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  contactItem: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingVertical: 10,
  },
  contactRole: {
    fontSize: 13,
    color: "#64748b",
    width: 70,
  },
  contactNamePhone: {
    flex: 1,
    fontSize: 13,
    fontWeight: "500",
    color: "#0f172a",
  },
  callCircle: {
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: "#d1fae5",
    alignItems: "center",
    justifyContent: "center",
  },
  tabsHeader: {
    flexDirection: "row",
    borderBottomWidth: 1,
    borderBottomColor: "#e2e8f0",
    backgroundColor: "#ffffff",
  },
  tabBtn: {
    flex: 1,
    paddingVertical: 12,
    alignItems: "center",
  },
  tabBtnActive: {
    borderBottomWidth: 2,
    borderBottomColor: "#047857",
  },
  tabBtnText: {
    fontSize: 14,
    color: "#64748b",
    fontWeight: "500",
  },
  tabBtnTextActive: {
    color: "#047857",
    fontWeight: "600",
  },
  verificationRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#ffffff",
    borderRadius: 14,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  verificationLeft: {
    flexDirection: "row",
    alignItems: "center",
  },
  verificationIconCircle: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: "center",
    justifyContent: "center",
    marginEnd: 12,
  },
  verificationTitle: {
    fontSize: 15,
    fontWeight: "600",
    color: "#0f172a",
  },
  verificationCount: {
    fontSize: 12,
    fontWeight: "500",
    marginTop: 2,
  },
  bottomFixedBtnContainer: {
    padding: 16,
    backgroundColor: "#ffffff",
    borderTopWidth: 1,
    borderTopColor: "#e2e8f0",
  },
  bottomFixedBtn: {
    backgroundColor: "#0d4f3b",
    borderRadius: 12,
    paddingVertical: 13,
    alignItems: "center",
  },
  bottomFixedBtnText: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "600",
  },
  contractStatusGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    justifyContent: "space-between",
    marginBottom: 16,
  },
  contractStatusCard: {
    width: "48%",
    padding: 14,
    borderRadius: 14,
    marginBottom: 10,
  },
  contractStatusLabel: {
    fontSize: 13,
    fontWeight: "500",
    marginBottom: 4,
  },
  contractStatusVal: {
    fontSize: 24,
    fontWeight: "600",
    color: "#0f172a",
  },
  contractItemRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#ffffff",
    borderRadius: 14,
    padding: 14,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: "#e2e8f0",
  },
  contractItemLeft: {
    flexDirection: "row",
    alignItems: "center",
  },
  contractAvatarCircle: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: "#f1f5f9",
    alignItems: "center",
    justifyContent: "center",
    marginEnd: 12,
  },
  contractAvatarText: {
    fontSize: 16,
    fontWeight: "600",
    color: "#047857",
  },
  contractName: {
    fontSize: 14,
    fontWeight: "600",
    color: "#0f172a",
  },
  contractExpiry: {
    fontSize: 12,
    color: "#64748b",
    marginTop: 2,
  },
  contractStatusPill: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 10,
  },
  contractStatusPillText: {
    fontSize: 12,
    fontWeight: "600",
  },
  filterChip: {
    paddingHorizontal: 14,
    paddingVertical: 7,
    borderRadius: 6,
    backgroundColor: "#f1f5f9",
    marginEnd: 8,
  },
  filterChipText: {
    fontSize: 12,
    color: "#475569",
    fontWeight: "500",
  },
  periodSelectorRow: {
    flexDirection: "row",
    justifyContent: "flex-end",
    marginBottom: 12,
  },
  periodSelectorBtn: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#ffffff",
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: "#cbd5e1",
  },
  periodSelectorText: {
    fontSize: 13,
    color: "#475569",
    fontWeight: "500",
  },
  revenueHeaderRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-end",
    marginBottom: 16,
  },
  revenueLabel: {
    fontSize: 13,
    color: "#64748b",
  },
  revenueBigValue: {
    fontSize: 26,
    fontWeight: "600",
    color: "#0f172a",
    marginTop: 2,
  },
  revenueTrendTag: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#d1fae5",
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 6,
  },
  revenueTrendText: {
    fontSize: 12,
    color: "#047857",
    fontWeight: "500",
  },
  chartContainer: {
    alignItems: "center",
    marginVertical: 10,
  },
  metricsList: {
    marginTop: 10,
  },
  metricListItem: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingVertical: 12,
  },
  metricListLabel: {
    fontSize: 14,
    color: "#334155",
    fontWeight: "500",
  },
  metricListRight: {
    flexDirection: "row",
    alignItems: "center",
  },
  metricListVal: {
    fontSize: 14,
    fontWeight: "600",
    color: "#0f172a",
    marginEnd: 8,
  },
  metricTrendBadge: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#d1fae5",
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4,
  },
  metricTrendBadgeText: {
    fontSize: 12,
    color: "#047857",
    fontWeight: "600",
  },
  docRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    backgroundColor: "#ffffff",
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: "#f1f5f9",
  },
  docLeft: {
    flexDirection: "row",
    alignItems: "center",
  },
  docIconCircle: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: "#d1fae5",
    alignItems: "center",
    justifyContent: "center",
    marginEnd: 12,
  },
  docTitle: {
    fontSize: 14,
    fontWeight: "600",
    color: "#0f172a",
  },
  docStatusText: {
    fontSize: 12,
    color: "#64748b",
    marginTop: 2,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.5)",
    justifyContent: "center",
    alignItems: "center",
    padding: 20,
  },
  modalCard: {
    width: "100%",
    backgroundColor: "#ffffff",
    borderRadius: 16,
    padding: 20,
  },
  modalHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginBottom: 16,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: "600",
    color: "#0f172a",
  },
  modalBody: {
    marginTop: 4,
  },
  inputLabel: {
    fontSize: 12,
    fontWeight: "500",
    color: "#475569",
    marginBottom: 4,
  },
  modalInput: {
    backgroundColor: "#f8fafc",
    borderWidth: 1,
    borderColor: "#cbd5e1",
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    color: "#0f172a",
    marginBottom: 12,
  },
  modalSubmitBtn: {
    backgroundColor: "#047857",
    borderRadius: 10,
    paddingVertical: 12,
    alignItems: "center",
    marginTop: 8,
  },
  modalSubmitBtnText: {
    color: "#ffffff",
    fontSize: 14,
    fontWeight: "400",
  },
  supportOptionBtn: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#f8fafc",
    padding: 14,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#e2e8f0",
    marginBottom: 10,
  },
  supportOptionIcon: {
    width: 42,
    height: 42,
    borderRadius: 21,
    alignItems: "center",
    justifyContent: "center",
    marginEnd: 12,
  },
  supportOptionTitle: {
    fontSize: 14,
    fontWeight: "600",
    color: "#0f172a",
  },
  supportOptionSub: {
    fontSize: 12,
    color: "#64748b",
    marginTop: 2,
  },
  securityInputLabel: {
    fontSize: 12,
    fontWeight: "500",
    color: "#0f172a",
    marginBottom: 6,
  },
  securityInput: {
    borderWidth: 1,
    borderColor: "#cbd5e1",
    borderRadius: 8,
    padding: 10,
    fontSize: 12,
    color: "#0f172a",
    backgroundColor: "#ffffff",
    minHeight: 65,
    textAlignVertical: "top",
  },
  checkboxRow: {
    flexDirection: "row",
    alignItems: "center",
    marginTop: 14,
    paddingEnd: 10,
  },
  checkboxLabel: {
    fontSize: 12,
    color: "#475569",
    flex: 1,
    lineHeight: 16,
  },
  confirmTextInput: {
    borderWidth: 1,
    borderColor: "#ef4444",
    borderRadius: 8,
    padding: 10,
    fontSize: 13,
    color: "#b91c1c",
    fontWeight: "500",
    backgroundColor: "#fff5f5",
  },
  securityModalFooter: {
    flexDirection: "row",
    padding: 16,
    gap: 10,
    borderTopWidth: 1,
    borderTopColor: "#f1f5f9",
    backgroundColor: "#ffffff",
  },
  securityCancelBtn: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 8,
    backgroundColor: "#f1f5f9",
    alignItems: "center",
  },
  securityCancelBtnText: {
    fontSize: 13,
    fontWeight: "600",
    color: "#475569",
  },
  securityExecuteBtn: {
    flex: 1.5,
    paddingVertical: 12,
    borderRadius: 8,
    alignItems: "center",
    justifyContent: "center",
  },
  securityExecuteBtnText: {
    fontSize: 13,
    fontWeight: "500",
    color: "#ffffff",
  },
  securityModalBanner: {
    flexDirection: "row",
    alignItems: "center",
    padding: 16,
    borderTopLeftRadius: 16,
    borderTopRightRadius: 16,
  },
  securityModalBannerTitle: {
    fontSize: 14,
    fontWeight: "700",
    letterSpacing: 0.5,
  },
  securityModalBannerSub: {
    fontSize: 12,
    color: "#64748b",
    marginTop: 2,
  },
  targetAccountBox: {
    backgroundColor: "#f8fafc",
    padding: 12,
    borderRadius: 8,
    marginBottom: 12,
  },
  targetAccountLabel: {
    fontSize: 11,
    color: "#64748b",
    fontWeight: "600",
    textTransform: "uppercase",
  },
  targetAccountName: {
    fontSize: 16,
    fontWeight: "700",
    color: "#0f172a",
    marginTop: 2,
    marginBottom: 4,
  },
  targetAccountDetails: {
    backgroundColor: "#f8fafc",
    padding: 12,
    borderRadius: 8,
    marginBottom: 12,
  },
  consequenceBox: {
    backgroundColor: "#fff1f2",
    padding: 12,
    borderRadius: 8,
    borderLeftWidth: 3,
    borderLeftColor: "#ef4444",
    marginBottom: 12,
  },
  consequenceText: {
    fontSize: 12,
    color: "#991b1b",
    lineHeight: 18,
  },
});

export default AgencyManagementScreen;
