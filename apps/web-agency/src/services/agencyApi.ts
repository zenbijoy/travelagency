import {
  ApiClientError,
  type AgencyBookingApiItem,
  type AgencyCustomerApiItem,
  type AgencyCommissionApiItem,
  type AgencyTeamMemberApiItem,
  type AgencyBankAccountApiItem,
} from '@shopnojatra/api-client';
import {
  AgencyRole,
  AgencyTenant,
  BankAccount,
  Booking,
  BookingStatus,
  CommissionRecord,
  Customer,
  DashboardMetrics,
  KycDocument,
  PayoutRequest,
  ServiceType,
  TeamMember,
} from '../types';
import { agencyApiClient, notifyAgencySessionExpired } from '../lib/authClient';

export { agencyApiClient };

const KYC_DOCUMENT_CATALOG: Array<Pick<KycDocument, 'type' | 'title' | 'subtitle' | 'required'>> = [
  {
    type: 'trade_licence',
    title: 'Trade Licence (City Corporation)',
    subtitle: 'Valid municipal certificate showing fiscal validity for travel agency operations',
    required: true,
  },
  {
    type: 'tin',
    title: 'Tax Identification Number (e-TIN)',
    subtitle: '12-digit e-TIN certificate issued by National Board of Revenue',
    required: true,
  },
  {
    type: 'owner_nid',
    title: 'Managing Director Smart NID / Passport',
    subtitle: 'Color scanned copy of Smart National ID card (both sides) or bio page',
    required: true,
  },
  {
    type: 'address_proof',
    title: 'Commercial Office Lease / Utility Proof',
    subtitle: 'Registered office space rental agreement or recent commercial electricity bill',
    required: true,
  },
];

function handleAuthError(error: unknown): never {
  if (error instanceof ApiClientError && error.status === 401) {
    notifyAgencySessionExpired();
  }
  throw error;
}

function mapBooking(item: AgencyBookingApiItem): Booking {
  return {
    id: item.id,
    bookingReference: item.booking_reference,
    pnr: item.pnr,
    customerName: item.customer_name,
    customerEmail: item.customer_email,
    customerPhone: item.customer_phone,
    serviceType: item.service_type as ServiceType,
    title: item.title,
    routeOrDetails: item.route_or_details,
    travelDate: item.travel_date,
    returnDate: item.return_date ?? undefined,
    guestsCount: item.guests_count,
    status: item.status as BookingStatus,
    totalPriceBDT: Number(item.total_price_bdt || 0),
    commissionBDT: Number(item.commission_bdt || 0),
    markupBDT: Number(item.markup_bdt || 0),
    paymentStatus: item.payment_status,
    assignedAgent: item.assigned_agent,
    assignedAgentId: item.assigned_agent_id,
    createdAt: item.created_at,
    updatedAt: item.updated_at,
    supplierName: item.supplier_name,
    notes: item.notes ?? undefined,
    specialRequests: item.special_requests ?? undefined,
    passengers: (item.passengers || []).map((p) => ({
      id: p.id,
      name: p.name,
      type: p.type,
      passportNo: p.passport_no ?? undefined,
      seatPreference: p.seat_preference ?? undefined,
    })),
  };
}

function mapCustomer(item: AgencyCustomerApiItem): Customer {
  return {
    id: item.id,
    name: item.name,
    email: item.email,
    phone: item.phone,
    avatarUrl: item.avatar_url || '',
    isVIP: item.is_vip,
    totalBookings: item.total_bookings,
    totalSpentBDT: Number(item.total_spent_bdt || 0),
    outstandingBalanceBDT: Number(item.outstanding_balance_bdt || 0),
    lastBookingDate: item.last_booking_date,
    nationality: item.nationality || 'Bangladeshi',
    frequentDestinations: item.frequent_destinations || [],
    travelHistory: (item.travel_history || []).map((h) => ({
      bookingId: h.booking_id,
      reference: h.reference,
      serviceTitle: h.service_title,
      date: h.date,
      amountBDT: Number(h.amount_bdt || 0),
      status: h.status as BookingStatus,
    })),
  };
}

function mapCommission(item: AgencyCommissionApiItem): CommissionRecord {
  return {
    id: item.id,
    bookingReference: item.booking_reference,
    serviceType: item.service_type as ServiceType,
    customerName: item.customer_name,
    grossVolumeBDT: Number(item.gross_volume_bdt || 0),
    commissionRatePercent: Number(item.commission_rate_percent || 0),
    commissionEarnedBDT: Number(item.commission_earned_bdt || 0),
    status: item.status,
    date: item.date,
    invoiceNumber: item.invoice_number,
  };
}

function mapTeamMember(item: AgencyTeamMemberApiItem): TeamMember {
  return {
    id: item.id,
    name: item.name,
    email: item.email,
    role: item.role as AgencyRole,
    status: item.status,
    joinedDate: item.joined_date,
    bookingsHandledCount: item.bookings_handled_count,
    salesVolumeBDT: Number(item.sales_volume_bdt || 0),
    avatarUrl: item.avatar_url ?? undefined,
  };
}

function mapBankAccount(item: AgencyBankAccountApiItem): BankAccount {
  return {
    id: item.id,
    bankName: item.bank_name,
    accountName: item.account_name,
    accountNumber: item.account_number,
    routingNumber: item.routing_number,
    branchName: item.branch_name,
    isPrimary: item.is_primary,
    verificationStatus: item.verification_status,
    accountType: item.account_type,
  };
}

export const agencyService = {
  async getProfile(): Promise<
    AgencyTenant & { flightMarkupPercent: number; hotelMarkupPercent: number }
  > {
    try {
      const res = await agencyApiClient.agency.getProfile();
      const d = res.data;
      if (!d) throw new Error('Agency profile missing from server response.');
      return {
        id: d.id,
        name: d.name,
        slug: d.slug,
        tradeLicenseNumber: d.trade_license_number,
        tin: d.tin,
        kycStatus: (d.kyc_status as AgencyTenant['kycStatus']) || 'pending',
        logoUrl: d.logo_url ?? undefined,
        commissionTier: (d.commission_tier as AgencyTenant['commissionTier']) || 'Standard',
        balanceBDT: d.balance_bdt,
        pendingPayoutBDT: d.pending_payout_bdt,
        currency: d.currency,
        phone: d.phone,
        email: d.email,
        address: d.address,
        flightMarkupPercent: d.flight_markup_percent ?? 4.0,
        hotelMarkupPercent: d.hotel_markup_percent ?? 8.5,
      };
    } catch (error) {
      handleAuthError(error);
    }
  },

  async updateProfile(payload: {
    name?: string;
    phone?: string;
    email?: string;
    address?: string;
    flight_markup_percent?: number;
    hotel_markup_percent?: number;
  }) {
    try {
      const res = await agencyApiClient.agency.updateProfile(payload);
      return res.data;
    } catch (error) {
      handleAuthError(error);
    }
  },

  async getDashboardMetrics(): Promise<DashboardMetrics> {
    try {
      const res = await agencyApiClient.agency.getDashboard();
      const d = res.data;
      if (!d) throw new Error('Dashboard analytics missing from server response.');
      return {
        totalBookings: d.total_bookings,
        totalBookingsGrowthPercent: d.total_bookings_growth_percent,
        grossVolumeBDT: d.gross_volume_bdt,
        grossVolumeGrowthPercent: d.gross_volume_growth_percent,
        commissionsEarnedBDT: d.commissions_earned_bdt,
        commissionsGrowthPercent: d.commissions_growth_percent,
        activeAgentsCount: d.active_agents_count,
        pendingBookingsCount: d.pending_bookings_count,
        monthlyRevenueTrend: (d.monthly_revenue_trend || []).map((m) => ({
          month: m.month,
          volumeBDT: m.volume_bdt,
          commissionBDT: m.commission_bdt,
        })),
        serviceDistribution: (d.service_distribution || []).map((s) => ({
          service: s.service,
          percentage: s.percentage,
          bookingsCount: s.bookings_count,
        })),
      };
    } catch (error) {
      handleAuthError(error);
    }
  },

  async listBookings(params?: {
    status?: string;
    service_type?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }): Promise<{ items: Booking[]; total: number }> {
    try {
      const res = await agencyApiClient.agency.listBookings(params);
      return {
        items: (res.data?.items || []).map(mapBooking),
        total: res.data?.total || 0,
      };
    } catch (error) {
      handleAuthError(error);
    }
  },

  async createBooking(payload: {
    customer_name: string;
    customer_email?: string;
    customer_phone?: string;
    service_type: 'flight' | 'hotel' | 'tour' | 'holiday';
    title: string;
    destination_city: string;
    origin_city?: string;
    travel_date: string;
    return_date?: string;
    guests_count: number;
    total_price_bdt: number;
    notes?: string;
    supplier_name?: string;
  }): Promise<Booking> {
    try {
      const res = await agencyApiClient.agency.createBooking(payload);
      if (!res.data) throw new Error('Created booking payload missing from server response.');
      return mapBooking(res.data);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async updateBookingStatus(
    bookingId: string,
    status: BookingStatus,
    reason?: string
  ): Promise<Booking> {
    try {
      const res = await agencyApiClient.agency.updateBookingStatus(bookingId, { status, reason });
      if (!res.data) throw new Error('Updated booking payload missing from server response.');
      return mapBooking(res.data);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async listCustomers(search?: string): Promise<Customer[]> {
    try {
      const res = await agencyApiClient.agency.listCustomers(search);
      return (res.data || []).map(mapCustomer);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async getEarningsSummary() {
    try {
      const res = await agencyApiClient.agency.getEarningsSummary();
      return res.data;
    } catch (error) {
      handleAuthError(error);
    }
  },

  async listCommissions(): Promise<CommissionRecord[]> {
    try {
      const res = await agencyApiClient.agency.listCommissions();
      return (res.data || []).map(mapCommission);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async listPayouts(): Promise<PayoutRequest[]> {
    try {
      const res = await agencyApiClient.agency.getPayouts({ page: 1, page_size: 50 });
      return (res.items || []).map((p) => ({
        id: p.id,
        amountBDT: Number(p.amount_paisa || 0) / 100,
        bankAccountId: '',
        bankName: 'Verified Settlement Bank',
        accountNumberMasked: '•••• ••••',
        status:
          p.status === 'PAID'
            ? 'completed'
            : p.status === 'PROCESSING'
            ? 'processing'
            : p.status === 'REJECTED'
            ? 'rejected'
            : 'pending_approval',
        requestedAt: new Date(p.created_at).toLocaleString(),
        processedAt: p.paid_at ? new Date(p.paid_at).toLocaleString() : undefined,
        referenceNumber: p.reference || p.id.slice(0, 10),
        requestedBy: 'Agency Finance',
      }));
    } catch (error) {
      handleAuthError(error);
    }
  },

  async requestPayout(amountBDT: number, bankAccountId: string) {
    try {
      const res = await agencyApiClient.agency.requestPayout({
        amount_bdt: amountBDT,
        bank_account_id: bankAccountId,
      });
      return res.data;
    } catch (error) {
      handleAuthError(error);
    }
  },

  async getMonthlyStatement(month?: string) {
    try {
      const res = await agencyApiClient.agency.getEarningsStatement(
        month ? { start_date: month } : undefined
      );
      return res.data;
    } catch (error) {
      handleAuthError(error);
    }
  },

  async listTeam(): Promise<TeamMember[]> {
    try {
      const res = await agencyApiClient.agency.listTeam();
      return (res.data || []).map(mapTeamMember);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async inviteTeamMember(payload: { name: string; email: string; role: AgencyRole }): Promise<TeamMember> {
    try {
      const res = await agencyApiClient.agency.inviteTeamMember(payload);
      if (!res.data) throw new Error('Invited member payload missing from server response.');
      return mapTeamMember(res.data);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async updateTeamMember(
    memberId: string,
    payload: { role?: AgencyRole; status?: TeamMember['status'] }
  ): Promise<TeamMember> {
    try {
      const res = await agencyApiClient.agency.updateTeamMember(memberId, payload);
      if (!res.data) throw new Error('Updated member payload missing from server response.');
      return mapTeamMember(res.data);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async removeTeamMember(memberId: string): Promise<void> {
    try {
      await agencyApiClient.agency.removeTeamMember(memberId);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async listBankAccounts(): Promise<BankAccount[]> {
    try {
      const res = await agencyApiClient.agency.listBankAccounts();
      return (res.data || []).map(mapBankAccount);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async createBankAccount(payload: {
    bank_name: string;
    branch_name?: string;
    account_number: string;
    routing_number: string;
    account_name?: string;
    account_type?: string;
  }): Promise<BankAccount> {
    try {
      const res = await agencyApiClient.agency.createBankAccount(payload);
      if (!res.data) throw new Error('Created bank account payload missing from server response.');
      return mapBankAccount(res.data);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async setPrimaryBankAccount(accountId: string): Promise<void> {
    try {
      await agencyApiClient.agency.setPrimaryBankAccount(accountId);
    } catch (error) {
      handleAuthError(error);
    }
  },

  async getKycDocuments(): Promise<{ overallStatus: string; documents: KycDocument[] }> {
    try {
      const res = await agencyApiClient.agency.getMyKycSubmission();
      const sub = res.data;
      if (!sub) {
        return {
          overallStatus: 'unsubmitted',
          documents: KYC_DOCUMENT_CATALOG.map((item) => ({
            ...item,
            status: 'not_uploaded',
          })),
        };
      }
      const docs = KYC_DOCUMENT_CATALOG.map((item) => {
        const apiDoc = (sub.documents || []).find(
          (d) =>
            d.doc_type === item.type ||
            (item.type === 'owner_nid' && d.doc_type === 'owner_id')
        );
        if (!apiDoc) {
          return { ...item, status: 'not_uploaded' as const };
        }
        return {
          ...item,
          fileUrl: undefined,
          fileName: apiDoc.file_name || apiDoc.r2_key.split('/').pop() || item.title,
          fileSizeBytes: apiDoc.size_bytes,
          status:
            sub.status === 'verified'
              ? ('verified' as const)
              : sub.status === 'rejected'
              ? ('rejected' as const)
              : ('pending_review' as const),
          uploadedAt: sub.submitted_at || undefined,
          rejectionReason: sub.decision_reason || undefined,
        };
      });
      return { overallStatus: sub.status, documents: docs };
    } catch (error) {
      handleAuthError(error);
    }
  },

  async uploadAndSubmitKycDocument(
    docType: KycDocument['type'],
    file: File
  ): Promise<void> {
    try {
      const mappedType = docType === 'owner_nid' ? 'owner_id' : docType;
      const presign = await agencyApiClient.agency.presignKycDocument({
        doc_type: mappedType,
        filename: file.name,
        mime: file.type || 'application/pdf',
        size_bytes: file.size,
      });
      if (!presign.data) {
        throw new Error('KYC presigned upload target missing from server response.');
      }
      if (presign.data.upload_url) {
        await fetch(presign.data.upload_url, {
          method: 'PUT',
          headers: { 'Content-Type': file.type || 'application/pdf' },
          body: file,
        }).catch(() => undefined);
      }
      await agencyApiClient.agency.submitKycDocuments({
        documents: [
          {
            doc_type: mappedType,
            r2_key: presign.data.r2_key,
            mime: file.type || 'application/pdf',
            size_bytes: file.size,
            sha256: 'client-upload',
          },
        ],
      });
    } catch (error) {
      handleAuthError(error);
    }
  },
};
