import {
  PlatformGmvMetrics,
  SystemHealthMetric,
  TenantAgency,
  AgencyVerificationStatus,
  KycSubmission,
  KycQueueStatus,
  TenantHotel,
  HotelStatus,
  PaymentTransaction,
  PaymentGatewayId,
  PaymentStatus,
  GatewayHealthStatus,
  RefundRequest,
  RefundStatus,
  AdminUser,
  AdminRole,
  AuditLogEntry,
  SupplierHealthMetric,
} from '@/types';
import { ApiClientError } from '@shopnojatra/api-client';
import { adminApiClient, notifyAdminSessionExpired } from '@/lib/authClient';
export { adminApiClient };

function handleAdminApiError(err: unknown): never {
  if (err instanceof ApiClientError) {
    if (err.status === 401) {
      notifyAdminSessionExpired();
      throw new Error('Administrator session expired. Please sign in again.');
    }
    if (err.status === 403) {
      throw new Error('Access denied: insufficient RBAC permission for this administrative action.');
    }
    throw new Error(err.message || `Admin API request failed (${err.status}).`);
  }
  throw err instanceof Error ? err : new Error('Admin service is currently unavailable.');
}

function mapKycStatus(raw: string): KycQueueStatus {
  const s = (raw || '').toLowerCase();
  if (s === 'approved' || s === 'verified') return 'verified';
  if (s === 'rejected') return 'rejected';
  if (s === 'changes_requested' || s === 'needs_changes') return 'needs_changes';
  if (s === 'under_review' || s === 'in_review') return 'in_review';
  return 'submitted';
}

function mapSubmission(sub: any): KycSubmission {
  const docs = Array.isArray(sub.documents) ? sub.documents : [];
  return {
    id: String(sub.id),
    agencyId: String(sub.agency_id),
    agencyName: String(sub.agency_name || 'Agency'),
    submittedAt: sub.submitted_at || sub.created_at || new Date().toISOString(),
    status: mapKycStatus(sub.status),
    documentsCount: docs.length || Number(sub.documents_count || 0),
    reviewedBy: sub.reviewed_by || undefined,
    reviewedAt: sub.reviewed_at || undefined,
    decisionReason: sub.decision_reason || undefined,
    documents: docs.map((d: any) => ({
      id: String(d.id),
      type: d.doc_type || 'trade_license',
      title: String(d.doc_type || 'document').replace(/_/g, ' ').toUpperCase(),
      fileUrl: '',
      sha256: d.sha256 || 'N/A',
      uploadedAt: sub.submitted_at || sub.created_at || new Date().toISOString(),
      extractedFields: {
        fileName: d.file_name || 'Document',
        mimeType: d.mime || 'application/octet-stream',
        sizeBytes: Number(d.size_bytes || 0),
        storageKey: d.r2_key || 'N/A',
        expiresOn: d.expires_on || 'Not specified',
      },
      checks: [
        {
          id: `chk-sha-${d.id}`,
          name: 'Cryptographic Digest Recorded',
          result: d.sha256 ? 'pass' : 'warn',
          detail: d.sha256 ? `SHA-256: ${String(d.sha256).slice(0, 16)}...` : 'Digest not provided',
        },
        {
          id: `chk-r2-${d.id}`,
          name: 'R2/S3 Object Key Verification',
          result: d.r2_key ? 'pass' : 'fail',
          detail: d.r2_key || 'Missing object key',
        },
      ],
    })),
    auditTrail: [
      {
        id: `at-sub-${sub.id}`,
        action: 'KYC_SUBMITTED',
        actor: sub.agency_name || 'Agency Owner',
        timestamp: sub.submitted_at || sub.created_at || new Date().toISOString(),
        note: `${docs.length} verification file(s) submitted`,
      },
      ...(sub.reviewed_at
        ? [
            {
              id: `at-rev-${sub.id}`,
              action: `KYC_${String(sub.status || 'REVIEWED').toUpperCase()}`,
              actor: sub.reviewed_by || 'Compliance Reviewer',
              timestamp: sub.reviewed_at,
              note: sub.decision_reason || undefined,
            },
          ]
        : []),
    ],
  };
}

class LiveAdminService {
  // 1. Platform Metrics & Telemetry
  async getPlatformMetrics(currency: 'BDT' | 'USD' = 'BDT'): Promise<PlatformGmvMetrics> {
    try {
      const res = await adminApiClient.admin.getMetrics();
      const d = res.data;
      if (!d) throw new Error('Platform metrics payload missing.');
      return {
        gmvBDT: Number(d.gmv_bdt || 0),
        gmvUSD: Number(d.gmv_usd || 0),
        activeAgencies: Number(d.active_agencies || 0),
        activeHotels: Number(d.active_hotels || 0),
        totalBookings: Number(d.total_bookings || 0),
        completedBookings: Number(d.completed_bookings || 0),
        pendingRefundsCount: Number(d.pending_refunds_count || 0),
        pendingKycCount: Number(d.pending_kyc_count || 0),
        grossMarginPercentage: Number(d.gross_margin_percentage || 0),
        currency,
        history30Days: (d.history_30_days || []).map((pt) => ({
          date: pt.date,
          gmvBDT: Number(pt.gmv_bdt || 0),
          gmvUSD: Number(pt.gmv_usd || 0),
          bookings: Number(pt.bookings || 0),
        })),
      };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getSystemHealth(): Promise<SystemHealthMetric[]> {
    try {
      const res = await adminApiClient.admin.getSystemHealth();
      return (res.data || []).map((s: any) => ({
        service: s.service,
        category: s.category || 'core',
        latencyMs: Number(s.latency_ms || 0),
        status: s.status || 'operational',
        lastChecked: s.last_checked || new Date().toISOString(),
      }));
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 2. Tenant Management: Agencies
  async getAgencies(statusFilter = 'all', search = ''): Promise<TenantAgency[]> {
    try {
      const res = await adminApiClient.admin.listAgencies({
        status: statusFilter !== 'all' ? statusFilter : undefined,
        search: search || undefined,
      });
      return (res.data || []).map((a: any) => ({
        id: String(a.id),
        name: a.name,
        tradeLicenseNumber: a.trade_license_number || 'Pending',
        ownerName: a.owner_name || a.name,
        email: a.email || '',
        phone: a.phone || '',
        city: a.city || 'Dhaka',
        tier: (a.tier || 'Standard') as TenantAgency['tier'],
        status: (a.status || 'pending') as AgencyVerificationStatus,
        commissionRate: Number(a.commission_rate || 0),
        totalBookings: Number(a.total_bookings || 0),
        totalGmvBDT: Number(a.total_gmv_bdt || 0),
        walletBalanceBDT: Number(a.wallet_balance_bdt || 0),
        createdAt: a.created_at,
        updatedAt: a.updated_at,
      }));
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async updateAgencyStatus(
    id: string,
    status: AgencyVerificationStatus,
    _actor: { id: string; name: string; role: AdminRole },
    reason: string
  ): Promise<{ id: string; status: string }> {
    try {
      const res = await adminApiClient.admin.updateAgencyStatus(id, { status, reason });
      return res.data || { id, status };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 3. Tenant Management: KYC Review Queue
  async getKycQueue(statusFilter = 'all'): Promise<KycSubmission[]> {
    try {
      const res = await adminApiClient.admin.kyc.getQueue();
      const queueItems = res.data || [];
      const detailed = await Promise.all(
        queueItems.slice(0, 25).map(async (q) => {
          try {
            const subRes = await adminApiClient.admin.kyc.getSubmission(q.id);
            return subRes.data ? mapSubmission(subRes.data) : mapSubmission(q);
          } catch {
            return mapSubmission(q);
          }
        })
      );
      return statusFilter === 'all'
        ? detailed
        : detailed.filter((s) => s.status === statusFilter);
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async reviewKycSubmission(
    id: string,
    decision: 'approve' | 'reject' | 'request_changes',
    note: string,
    _actor: { id: string; name: string; role: AdminRole }
  ): Promise<KycSubmission> {
    try {
      if (decision === 'approve') {
        const res = await adminApiClient.admin.kyc.approve(id, { admin_notes: note });
        return mapSubmission(res.data || { id, status: 'approved' });
      }
      if (decision === 'reject') {
        const res = await adminApiClient.admin.kyc.reject(id, { reason: note, admin_notes: note });
        return mapSubmission(res.data || { id, status: 'rejected' });
      }
      const res = await adminApiClient.admin.kyc.requestChanges(id, {
        requested_changes: [note],
        admin_notes: note,
      });
      return mapSubmission(res.data || { id, status: 'changes_requested' });
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 4. Tenant Management: Hotels
  async getHotels(statusFilter = 'all', search = ''): Promise<TenantHotel[]> {
    try {
      const res = await adminApiClient.admin.listHotels({
        status: statusFilter !== 'all' ? statusFilter : undefined,
        search: search || undefined,
      });
      return (res.data || []).map((h: any) => ({
        id: String(h.id),
        name: h.name,
        city: h.city,
        address: h.address || h.city,
        starRating: Number(h.star_rating || 0),
        roomsCount: Number(h.rooms_count || 0),
        status: (h.status || 'verified') as HotelStatus,
        contactPerson: h.contact_person || 'Property Manager',
        contactEmail: h.contact_email || '',
        contactPhone: h.contact_phone || '',
        commissionRate: Number(h.commission_rate || 0),
        totalBookings: Number(h.total_bookings || 0),
        totalGmvBDT: Number(h.total_gmv_bdt || 0),
        createdAt: h.created_at,
        updatedAt: h.updated_at,
      }));
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async updateHotelStatus(
    id: string,
    status: HotelStatus,
    _actor: { id: string; name: string; role: AdminRole },
    reason: string
  ): Promise<{ id: string; status: string }> {
    try {
      const res = await adminApiClient.admin.updateHotelStatus(id, { status, reason });
      return res.data || { id, status };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 5. Booking & Payment Oversight: Transactions & Gateways
  async getTransactions(
    statusFilter = 'all',
    gatewayFilter = 'all',
    search = ''
  ): Promise<PaymentTransaction[]> {
    try {
      const res = await adminApiClient.admin.listTransactions({
        status: statusFilter !== 'all' ? statusFilter : undefined,
        gateway: gatewayFilter !== 'all' ? gatewayFilter : undefined,
        search: search || undefined,
      });
      return (res.data || []).map((t: any) => ({
        id: String(t.id),
        orderId: t.order_id,
        bookingRef: t.booking_ref,
        customerName: t.customer_name,
        customerEmail: t.customer_email || '',
        serviceType: (t.service_type || 'hotel') as PaymentTransaction['serviceType'],
        amountBDT: Number(t.amount_bdt || 0),
        amountUSD: Number(t.amount_usd || 0),
        gateway: (t.gateway || 'stripe') as PaymentGatewayId,
        gatewayTransactionId: t.gateway_transaction_id,
        status: (t.status || 'pending') as PaymentStatus,
        reconciled: Boolean(t.reconciled),
        reconciledAt: t.reconciled_at || undefined,
        createdAt: t.created_at,
      }));
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async reconcileTransaction(
    id: string,
    _actor: { id: string; name: string; role: AdminRole }
  ): Promise<{ id: string; reconciled: boolean; reconciled_at: string }> {
    try {
      const res = await adminApiClient.admin.reconcileTransaction(id);
      return res.data || { id, reconciled: true, reconciled_at: new Date().toISOString() };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getGateways(): Promise<GatewayHealthStatus[]> {
    try {
      const res = await adminApiClient.admin.listGateways();
      return (res.data || []).map((g: any) => ({
        gateway: g.gateway as PaymentGatewayId,
        label: g.label,
        status: g.status || 'operational',
        uptime24h: Number(g.uptime_24h || 0),
        latencyMs: Number(g.latency_ms || 0),
        successRate: Number(g.success_rate || 0),
        lastPingAt: g.last_ping_at || new Date().toISOString(),
        activeDisputes: Number(g.active_disputes || 0),
      }));
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 6. Refunds & Disputes
  async getRefunds(statusFilter = 'all', search = ''): Promise<RefundRequest[]> {
    try {
      const res = await adminApiClient.admin.listRefunds({
        status: statusFilter !== 'all' ? statusFilter : undefined,
        search: search || undefined,
      });
      return (res.data || []).map((r: any) => ({
        id: String(r.id),
        bookingId: String(r.booking_id),
        orderId: String(r.order_id),
        customerName: r.customer_name,
        customerEmail: r.customer_email || '',
        customerPhone: r.customer_phone || '',
        serviceType: (r.service_type || 'hotel') as RefundRequest['serviceType'],
        originalAmountBDT: Number(r.original_amount_bdt || 0),
        refundAmountBDT: Number(r.refund_amount_bdt || 0),
        reasonCategory: (r.reason_category || 'other') as RefundRequest['reasonCategory'],
        reasonDetail: r.reason_detail || '',
        requestedAt: r.requested_at,
        status: (r.status || 'requested') as RefundStatus,
        slaExpiresAt: r.sla_expires_at,
        reviewedAt: r.reviewed_at || undefined,
        decisionNote: r.decision_note || undefined,
        refundMethod: r.refund_method || undefined,
      }));
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async processRefundDecision(
    id: string,
    decision: 'approve' | 'reject' | 'hold',
    note: string,
    _actor: { id: string; name: string; role: AdminRole }
  ): Promise<{ id: string; status: string }> {
    try {
      const res = await adminApiClient.admin.processRefundDecision(id, {
        action: decision,
        note,
      });
      return res.data || { id, status: decision };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 7. RBAC & Immutable Audit Logs
  async getAdminUsers(): Promise<AdminUser[]> {
    try {
      const res = await adminApiClient.admin.listRbacUsers();
      return (res.data || []).map((u: any) => ({
        id: String(u.id),
        name: u.name,
        email: u.email,
        role: (u.role === 'admin' ? 'ops_admin' : u.role) as AdminRole,
        department: u.department || 'Platform Operations',
        lastLogin: u.last_login,
        isActive: Boolean(u.is_active),
        permissions: u.permissions || [],
      }));
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async updateAdminRole(
    userId: string,
    newRole: AdminRole,
    _actor: { id: string; name: string; role: AdminRole }
  ): Promise<{ id: string; role: string; status: string }> {
    try {
      const res = await adminApiClient.admin.updateRbacUser(userId, { role: newRole });
      return res.data || { id: userId, role: newRole, status: 'active' };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createAdminUser(
    _data: { name: string; email: string; role: AdminRole; department: string },
    _actor: { id: string; name: string; role: AdminRole }
  ): Promise<AdminUser> {
    throw new Error(
      'New administrator identities must be provisioned via Supabase Auth Identity Directory first before assigning RBAC roles.'
    );
  }

  async getAuditLogs(moduleFilter = 'ALL', search = ''): Promise<AuditLogEntry[]> {
    try {
      const res = await adminApiClient.admin.listAuditLogs({
        module: moduleFilter !== 'ALL' ? moduleFilter : undefined,
        search: search || undefined,
      });
      return (res.data || []).map((l: any) => ({
        id: String(l.id),
        actorId: String(l.actor_id),
        actorName: l.actor_name,
        actorRole: (l.actor_role === 'admin' ? 'ops_admin' : l.actor_role) as AdminRole,
        action: l.action,
        module: l.module,
        entityType: l.entity_type,
        entityId: l.entity_id,
        details: l.details || {},
        ipAddress: l.ip_address || 'unknown',
        userAgent: l.user_agent || 'unknown',
        integrityHash: l.integrity_hash || undefined,
        timestamp: l.timestamp,
      }));
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 8. Supplier Telemetry
  async getSuppliers(category = 'all'): Promise<SupplierHealthMetric[]> {
    try {
      const res = await adminApiClient.admin.listSuppliers();
      return (res.data || [])
        .map((s: any) => ({
          id: String(s.id),
          name: s.name,
          category: s.category as SupplierHealthMetric['category'],
          endpoint: s.endpoint,
          status: s.status || 'healthy',
          latencyMs: Number(s.latency_ms || 0),
          uptime24h: Number(s.uptime_24h || 0),
          errorRate24h: Number(s.error_rate_24h || 0),
          p99LatencyMs: Number(s.p99_latency_ms || 0),
          lastCheckedAt: s.last_checked_at || new Date().toISOString(),
          circuitBreakerOpen: Boolean(s.circuit_breaker_open),
        }))
        .filter((s) => category === 'all' || s.category === category);
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async toggleCircuitBreaker(
    supplierId: string,
    _actor: { id: string; name: string; role: AdminRole }
  ): Promise<{ id: string; name?: string; circuitBreakerOpen: boolean; status: string }> {
    try {
      const res = await adminApiClient.admin.toggleSupplierCircuitBreaker(supplierId);
      const d = res.data || { id: supplierId, circuit_breaker_open: true, status: 'down' };
      return {
        id: d.id,
        circuitBreakerOpen: Boolean(d.circuit_breaker_open),
        status: d.status,
      };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 9. Payout Batches & Pending Marketplace Providers
  async fetchLivePayoutBatches(params?: { status?: string; page?: number; page_size?: number }) {
    try {
      return await adminApiClient.admin.getPayoutBatches(params);
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async approveLivePayoutBatch(batchId: string) {
    try {
      const res = await adminApiClient.admin.approvePayoutBatch(batchId);
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async fetchLivePendingProviders() {
    try {
      const res = await adminApiClient.admin.getPendingProviders();
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }
}

export const adminService = new LiveAdminService();
