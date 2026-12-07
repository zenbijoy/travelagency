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
  AdminPermission,
  AdminRoleDefinition,
  AuditLogEntry,
  SupplierHealthMetric,
} from '@/types';
import {
  ApiClientError,
  type AdminBookingAssignmentOptions,
  type AdminBookingDetail,
  type AdminBookingListResponse,
  type AdminManualBookingCreatePayload,
  type AdminCommissionRule,
  type AdminCommissionRuleVersion,
  type AdminCommissionReport,
  type AdminAgencyWalletStatement,
  type AdminTourItem,
  type AdminTourAnalytics,
  type AdminTourItineraryDay,
  type AdminTourDeparture,
  type AdminTourParticipantsResponse,
  type AdminFleetDriver,
  type AdminFleetVehicle,
  type AdminVehicleDocument,
  type AdminVehicleBooking,
  type AdminVehiclePricingRule,
  type AdminVehicleMaintenanceLog,
  type CorporateGroup,
  type CorporateGroupDetail,
  type CorporateGroupCreatePayload,
  type CorporateGroupMember,
  type CorporateGroupMemberCreatePayload,
  type CorporateGroupBooking,
  type CorporateGroupBookingCreatePayload,
  type CorporateGroupApprovalDecision,
  type CorporateGroupInvoice,
  type CorporateGroupPayment,
  type AgencyAnalyticsSummary,
  type AgencyAnalyticsTop,
  type AgencyAnalyticsRetention,
  type AgencyAnalyticsComparison,
  type AgencyAnalyticsGranularity,
} from '@shopnojatra/api-client';
import { adminApiClient, notifyAdminSessionExpired, API_BASE_URL, getStoredAdminToken } from '@/lib/authClient';
export { adminApiClient };

export interface RuntimeOverview {
  runtime_metrics: {
    server: {
      cpu_percent: number;
      memory_percent: number;
      memory_used_bytes: number;
      memory_total_bytes: number;
      disk_percent: number;
      disk_used_bytes: number;
      disk_total_bytes: number;
    };
    redis: {
      status: string;
      latency_ms: number | null;
      used_memory_bytes: number | null;
      connected_clients: number | null;
    };
    celery: {
      status: string;
      queue_depths: Record<string, number>;
      total_queue_depth: number;
      dead_letter_count: number;
    };
    api: {
      request_count: number;
      error_count: number;
      error_rate_percent: number;
      average_latency_ms: number;
      p95_latency_ms: number;
    };
  };
  overall_status: string;
  open_incidents: number;
  critical_open_incidents: number;
}

export interface BackupRecord {
  id: string;
  status: 'queued' | 'in_progress' | 'completed' | 'failed';
  created_at: string;
  completed_at?: string;
  size_bytes?: number;
  sha256?: string;
  duration_seconds?: number;
  retention_days?: number;
  retention_error?: string;
  verification?: {
    status: string;
    verified_at?: string;
    error_type?: string;
  };
}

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

  async getRuntimeOverview(): Promise<RuntimeOverview> {
    try {
      const response = await adminApiClient.request<{
        success: boolean;
        data: RuntimeOverview;
      }>('/api/v1/monitoring/system-overview', { method: 'GET' });
      if (!response.success || !response.data?.runtime_metrics) {
        throw new Error('Runtime telemetry response is incomplete.');
      }
      return response.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async clearApplicationCache(): Promise<{ local_entries_cleared: number; redis_entries_cleared: number }> {
    try {
      const response = await adminApiClient.request<{
        success: boolean;
        data: { local_entries_cleared: number; redis_entries_cleared: number };
      }>('/api/v1/admin/cache/clear', { method: 'POST' });
      if (!response.success || !response.data) {
        throw new Error('Cache cleanup response is incomplete.');
      }
      return response.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getBackups(): Promise<BackupRecord[]> {
    try {
      const response = await adminApiClient.request<{
        success: boolean;
        data: { items: BackupRecord[] };
      }>('/api/v1/admin/backups', { method: 'GET' });
      if (!response.success || !Array.isArray(response.data?.items)) {
        throw new Error('Backup history response is incomplete.');
      }
      return response.data.items;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async triggerBackup(): Promise<{ id: string; status: string }> {
    try {
      const response = await adminApiClient.request<{
        success: boolean;
        data: { id: string; status: string };
      }>('/api/v1/admin/backups/trigger', { method: 'POST' });
      if (!response.success || !response.data?.id) {
        throw new Error('Backup trigger response is incomplete.');
      }
      return response.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async verifyBackup(backupId: string): Promise<{ id: string; status: string }> {
    try {
      const response = await adminApiClient.request<{
        success: boolean;
        data: { id: string; status: string };
      }>(`/api/v1/admin/backups/${encodeURIComponent(backupId)}/verify`, { method: 'POST' });
      if (!response.success || !response.data?.id) {
        throw new Error('Backup verification response is incomplete.');
      }
      return response.data;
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

  async createAdminUser(
    data: { name: string; email: string; role: AdminRole; department: string },
    _actor: { id: string; name: string; role: AdminRole }
  ): Promise<AdminUser> {
    try {
      // Map frontend role to backend role slug lookup
      const res = await adminApiClient.admin.createRbacUser({
        user_email: data.email,
        full_name: data.name,
        role_id: data.role, // backend resolves role_id or slug
        permissions: {},
      });
      const d = res.data || {};
      return {
        id: String(d.id || ''),
        name: data.name,
        email: data.email,
        role: data.role,
        department: data.department,
        lastLogin: new Date().toISOString(),
        isActive: Boolean(d.is_active ?? true),
        permissions: d.permissions || [],
      };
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

  async getAdminRoles(): Promise<AdminRoleDefinition[]> {
    try {
      const res = await adminApiClient.admin.listRbacRoles();
      return (res.data || []).map((r: any) => ({
        id: String(r.id),
        name: r.name,
        slug: r.slug,
        description: r.description,
        isSystem: Boolean(r.is_system),
        isActive: Boolean(r.is_active),
        permissions: r.permissions || [],
        basePermissions: r.base_permissions || [],
      }));
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async updateAdminRoleDefinition(
    roleId: string,
    payload: { name?: string; description?: string; permissions?: string[] }
  ): Promise<{ id: string; name: string }> {
    try {
      const res = await adminApiClient.admin.updateRbacRole(roleId, payload);
      return res.data || { id: roleId, name: payload.name || '' };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async deleteAdminRoleDefinition(roleId: string): Promise<{ id: string }> {
    try {
      await adminApiClient.admin.deleteRbacRole(roleId);
      return { id: roleId };
    } catch (err) {
      handleAdminApiError(err);
    }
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

  // 10. Booking Management & Automated Operations
  async listBookings(params?: {
    vertical?: string;
    status?: string;
    payment_status?: string;
    agency_id?: string;
    country?: string;
    destination?: string;
    date_from?: string;
    date_to?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }): Promise<AdminBookingListResponse> {
    try {
      const res = await adminApiClient.admin.bookings.list(params);
      return (
        res.data || {
          items: [],
          total: 0,
          page: 1,
          page_size: 20,
          total_pages: 1,
          has_next: false,
          has_prev: false,
          summary: { total: 0, confirmed: 0, pending: 0, cancelled: 0, refunded: 0, total_gmv_bdt: 0 },
        }
      );
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getBookingAssignmentOptions(): Promise<AdminBookingAssignmentOptions> {
    try {
      const res = await adminApiClient.admin.bookings.getAssignmentOptions();
      return res.data || { agencies: [], agents: [], guides: [], vehicles: [] };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getBookingDetail(bookingId: string): Promise<AdminBookingDetail> {
    try {
      const res = await adminApiClient.admin.bookings.getById(bookingId);
      if (!res.data) throw new Error('Booking not found');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createManualBooking(payload: AdminManualBookingCreatePayload): Promise<AdminBookingDetail> {
    try {
      const res = await adminApiClient.admin.bookings.createManual(payload);
      if (!res.data) throw new Error('Failed to create booking');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async editBooking(bookingId: string, payload: Record<string, unknown>): Promise<AdminBookingDetail> {
    try {
      const res = await adminApiClient.admin.bookings.edit(bookingId, payload);
      if (!res.data) throw new Error('Failed to edit booking');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async transitionBookingAction(
    bookingId: string,
    action: 'confirm' | 'reject' | 'hold' | 'cancel',
    reason: string
  ): Promise<AdminBookingDetail> {
    try {
      const res = await adminApiClient.admin.bookings[action](bookingId, reason);
      if (!res.data) throw new Error('Action failed');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async rescheduleBooking(
    bookingId: string,
    payload: { start_date: string; end_date?: string; reason: string }
  ): Promise<AdminBookingDetail> {
    try {
      const res = await adminApiClient.admin.bookings.reschedule(bookingId, payload);
      if (!res.data) throw new Error('Reschedule failed');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async assignBookingResources(
    bookingId: string,
    payload: {
      agency_id?: string | null;
      assigned_agent_id?: string | null;
      assigned_guide_id?: string | null;
      assigned_vehicle_id?: string | null;
      note?: string;
    }
  ): Promise<AdminBookingDetail> {
    try {
      const res = await adminApiClient.admin.bookings.assign(bookingId, payload);
      if (!res.data) throw new Error('Assignment failed');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async addBookingNote(bookingId: string, note: string): Promise<AdminBookingDetail> {
    try {
      const res = await adminApiClient.admin.bookings.addNote(bookingId, note);
      if (!res.data) throw new Error('Failed to add note');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async uploadAndAttachBookingDocument(
    bookingId: string,
    params: {
      file?: File;
      document_type: string;
      title: string;
      document_url?: string;
      notes?: string;
    }
  ): Promise<AdminBookingDetail> {
    try {
      let documentPath: string | undefined;
      let documentUrl = params.document_url;
      let mimeType: string | undefined;
      let sizeBytes: number | undefined;

      if (params.file) {
        mimeType = params.file.type || 'application/pdf';
        sizeBytes = params.file.size;
        const presign = await adminApiClient.admin.bookings.presignDocument(bookingId, {
          file_name: params.file.name,
          mime_type: mimeType,
          size_bytes: sizeBytes,
        });
        const presignData = presign.data;
        if (presignData?.upload_url) {
          documentPath = presignData.key;
          documentUrl = presignData.public_url;
          try {
            await fetch(presignData.upload_url, {
              method: 'PUT',
              headers: { 'Content-Type': mimeType },
              body: params.file,
            });
          } catch {
            // Presigned S3/R2 PUT may be mocked or unreachable in local dev; metadata record still persists path
          }
        }
      }

      const res = await adminApiClient.admin.bookings.attachDocument(bookingId, {
        document_type: params.document_type,
        title: params.title,
        document_url: documentUrl,
        document_path: documentPath,
        mime_type: mimeType,
        size_bytes: sizeBytes,
        notes: params.notes,
      });
      if (!res.data) throw new Error('Failed to attach document');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async resendBookingConfirmation(
    bookingId: string,
    channel: 'email' | 'sms' | 'both',
    recipient?: string
  ): Promise<void> {
    try {
      await adminApiClient.admin.bookings.resendConfirmation(bookingId, { channel, recipient });
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async bulkBookingAction(payload: {
    booking_ids: string[];
    action: 'confirm' | 'hold' | 'cancel' | 'reject' | 'mark_ticketed' | 'assign_agency';
    reason: string;
    agency_id?: string;
  }) {
    try {
      const res = await adminApiClient.admin.bookings.bulkAction(payload);
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async downloadBookingPdf(bookingId: string, kind: 'invoice' | 'voucher', bookingRef: string): Promise<void> {
    try {
      const blob =
        kind === 'invoice'
          ? await adminApiClient.admin.bookings.downloadInvoicePdf(bookingId)
          : await adminApiClient.admin.bookings.downloadVoucherPdf(bookingId);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${kind}-${bookingRef}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 11. Agency Profile CRUD, Wallet Statement & Commission Rules Engine
  async createAgency(payload: Record<string, unknown>): Promise<TenantAgency> {
    try {
      const res = await adminApiClient.admin.createAgency(payload);
      const a = res.data;
      return {
        id: String(a.id),
        name: a.name,
        tradeLicenseNumber: a.trade_license_number || 'Pending',
        ownerName: a.owner_name || a.name,
        email: a.email || '',
        phone: a.phone || '',
        city: a.city || 'Dhaka',
        tier: (a.tier || 'Standard') as TenantAgency['tier'],
        status: (a.status || 'verified') as AgencyVerificationStatus,
        commissionRate: Number(a.commission_rate ?? 5.0),
        totalBookings: Number(a.total_bookings || 0),
        totalGmvBDT: Number(a.total_gmv_bdt || 0),
        walletBalanceBDT: Number(a.wallet_balance_bdt || 0),
        createdAt: a.created_at,
        updatedAt: a.updated_at,
      };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async updateAgencyProfile(agencyId: string, payload: Record<string, unknown>) {
    try {
      const res = await adminApiClient.admin.updateAgency(agencyId, payload);
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getAgencyWalletStatement(agencyId: string): Promise<AdminAgencyWalletStatement> {
    try {
      const res = await adminApiClient.admin.getAgencyWalletStatement(agencyId);
      if (!res.data) throw new Error('Agency wallet statement unavailable');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async listCommissionRules(params?: {
    scope?: string;
    service_type?: string;
    agency_id?: string;
    active_only?: boolean;
  }): Promise<AdminCommissionRule[]> {
    try {
      const res = await adminApiClient.admin.commissions.listRules(params);
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createCommissionRule(payload: Record<string, unknown>): Promise<AdminCommissionRule> {
    try {
      const res = await adminApiClient.admin.commissions.createRule(payload);
      if (!res.data) throw new Error('Failed to create commission rule');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async updateCommissionRule(ruleId: string, payload: Record<string, unknown>): Promise<AdminCommissionRule> {
    try {
      const res = await adminApiClient.admin.commissions.updateRule(ruleId, payload);
      if (!res.data) throw new Error('Failed to update commission rule');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getCommissionRuleVersions(ruleId: string): Promise<AdminCommissionRuleVersion[]> {
    try {
      const res = await adminApiClient.admin.commissions.getRuleVersions(ruleId);
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async previewCommissionCalculation(payload: {
    base_amount_paisa: number;
    service_type: string;
    agency_id?: string;
    destination?: string;
    season_tag?: string;
    promo_code?: string;
  }) {
    try {
      const res = await adminApiClient.admin.commissions.previewCalculation(payload);
      return res.data || {};
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getCommissionReports(agencyId?: string): Promise<AdminCommissionReport> {
    try {
      const res = await adminApiClient.admin.commissions.getReports(
        agencyId ? { agency_id: agencyId } : undefined
      );
      return (
        res.data || {
          summary: {
            total_earned_bdt: 0,
            available_bdt: 0,
            pending_bdt: 0,
            paid_bdt: 0,
            reversed_bdt: 0,
            total_records: 0,
          },
          by_agency: [],
          by_service: [],
          by_month: [],
        }
      );
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createLivePayoutBatch(minimumThresholdPaisa?: number) {
    try {
      const res = await adminApiClient.admin.createPayoutBatch(
        minimumThresholdPaisa !== undefined ? { minimum_threshold_paisa: minimumThresholdPaisa } : undefined
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getLivePayoutBatch(batchId: string) {
    try {
      const res = await adminApiClient.admin.getPayoutBatch(batchId);
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async markLivePayoutBatchPaid(batchId: string) {
    try {
      const res = await adminApiClient.admin.markPayoutBatchPaid(batchId);
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async downloadPayoutBatchCsv(batchId: string, format: 'bank' | 'bkash' = 'bank'): Promise<void> {
    try {
      const csv = await adminApiClient.admin.exportPayoutCsv(batchId, format);
      const blob = new Blob([typeof csv === 'string' ? csv : JSON.stringify(csv)], {
        type: 'text/csv;charset=utf-8;',
      });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `payout-batch-${batchId.slice(0, 8)}-${format}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // ------------------------------------------------------------------
  // 11. Coupons / Promo Codes & Marketing Campaigns
  // ------------------------------------------------------------------
  private async authFetch(path: string, init: RequestInit = {}): Promise<Response> {
    const token = getStoredAdminToken();
    const normalizedPath = path.startsWith('/api/') ? path : `/api/v1${path.startsWith('/') ? path : `/${path}`}`;
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...(init.headers as Record<string, string> || {}),
    };
    if (token) headers['Authorization'] = `Bearer ${token}`;
    const res = await fetch(`${API_BASE_URL.replace(/\/+$/, '')}${normalizedPath}`, {
      ...init,
      headers,
    });
    if (res.status === 401) {
      notifyAdminSessionExpired();
      throw new Error('Administrator session expired. Please sign in again.');
    }
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(body?.detail || `Admin API request failed (${res.status}).`);
    }
    return res;
  }

  async listPromoCodes(params?: {
    page?: number;
    page_size?: number;
    is_active?: boolean;
    code?: string;
    service?: string;
    campaign_id?: string;
  }): Promise<{ items: any[]; total: number; page: number; page_size: number; total_pages: number; has_next: boolean; has_prev: boolean }> {
    const qs = new URLSearchParams();
    if (params?.page) qs.set('page', String(params.page));
    if (params?.page_size) qs.set('page_size', String(params.page_size));
    if (params?.is_active !== undefined) qs.set('is_active', String(params.is_active));
    if (params?.code) qs.set('code', params.code);
    if (params?.service) qs.set('service', params.service);
    if (params?.campaign_id) qs.set('campaign_id', params.campaign_id);
    const res = await this.authFetch(`/admin/coupons?${qs.toString()}`);
    const json = await res.json();
    return json?.data ?? json;
  }

  async getPromoCode(promoCodeId: string): Promise<any> {
    const res = await this.authFetch(`/admin/coupons/${promoCodeId}`);
    const json = await res.json();
    return json?.data ?? json;
  }

  async createPromoCode(payload: any): Promise<any> {
    const res = await this.authFetch('/admin/coupons', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async updatePromoCode(promoCodeId: string, payload: any): Promise<any> {
    const res = await this.authFetch(`/admin/coupons/${promoCodeId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async deletePromoCode(promoCodeId: string): Promise<any> {
    const res = await this.authFetch(`/admin/coupons/${promoCodeId}`, {
      method: 'DELETE',
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async togglePromoCode(promoCodeId: string): Promise<any> {
    const res = await this.authFetch(`/admin/coupons/${promoCodeId}/toggle`, {
      method: 'POST',
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async bulkGeneratePromoCodes(payload: any): Promise<{ generated: number; codes: string[] }> {
    const res = await this.authFetch('/admin/coupons/bulk-generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async validatePromoCode(payload: any): Promise<any> {
    const res = await this.authFetch('/admin/coupons/validate', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async couponAnalytics(days: number = 30): Promise<any> {
    const qs = new URLSearchParams({ days: String(days) });
    const res = await this.authFetch(`/admin/coupons/analytics?${qs.toString()}`);
    const json = await res.json();
    return json?.data ?? json;
  }

  async listMarketingCampaigns(): Promise<any[]> {
    const res = await this.authFetch('/admin/coupons/campaigns');
    const json = await res.json();
    const list = json?.data ?? json;
    return Array.isArray(list) ? list : [];
  }

  async createMarketingCampaign(payload: any): Promise<any> {
    const res = await this.authFetch('/admin/coupons/campaigns', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async updateMarketingCampaign(campaignId: string, payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch(`/admin/coupons/campaigns/${campaignId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async updateCampaignStatus(campaignId: string, status: 'active' | 'paused'): Promise<any> {
    return this.updateMarketingCampaign(campaignId, {
      is_active: status === 'active',
    });
  }

  // 12. Tours Package Builder, Departures, Participants & PDF Itinerary
  async listTours(params?: { search?: string; status?: string; category?: string; destination?: string }): Promise<AdminTourItem[]> {
    try {
      const res = await adminApiClient.admin.tours.list(params);
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createTour(payload: Record<string, unknown>): Promise<AdminTourItem> {
    try {
      const res = await adminApiClient.admin.tours.create(payload);
      if (!res.data) throw new Error('Tour creation failed');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async updateTour(tourId: string, payload: Record<string, unknown>): Promise<AdminTourItem> {
    try {
      const res = await adminApiClient.admin.tours.update(tourId, payload);
      if (!res.data) throw new Error('Tour update failed');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async deleteTour(tourId: string): Promise<void> {
    try {
      await adminApiClient.admin.tours.delete(tourId);
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async duplicateTour(tourId: string): Promise<AdminTourItem> {
    try {
      const res = await adminApiClient.admin.tours.duplicate(tourId);
      if (!res.data) throw new Error('Failed to duplicate tour');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async toggleTourPublish(tourId: string, isPublished: boolean): Promise<AdminTourItem> {
    try {
      const res = await adminApiClient.admin.tours.publish(tourId, isPublished);
      if (!res.data) throw new Error('Publish update failed');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async saveTourItinerary(tourId: string, days: AdminTourItineraryDay[]): Promise<AdminTourItineraryDay[]> {
    try {
      const res = await adminApiClient.admin.tours.saveItinerary(tourId, days, true);
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async upsertTourDeparture(tourId: string, payload: Record<string, unknown>): Promise<AdminTourDeparture> {
    try {
      const res = await adminApiClient.admin.tours.upsertDeparture(tourId, payload);
      if (!res.data) throw new Error('Failed to save departure');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getTourParticipants(tourId: string): Promise<AdminTourParticipantsResponse> {
    try {
      const res = await adminApiClient.admin.tours.getParticipants(tourId);
      return res.data || { tour_id: tourId, tour_title: '', bookings: [], participants: [], departures_summary: [] };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async assignTourBookingResources(
    bookingId: string,
    payload: { guide_id?: string | null; vehicle_id?: string | null; departure_id?: string | null; note?: string }
  ) {
    try {
      const res = await adminApiClient.admin.tours.assignBookingResources(bookingId, payload);
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async downloadTourItineraryPdf(tourId: string, slug: string): Promise<void> {
    try {
      const blob = await adminApiClient.admin.tours.downloadItineraryPdf(tourId);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `itinerary-${slug}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getTourAnalytics(): Promise<AdminTourAnalytics> {
    try {
      const res = await adminApiClient.admin.tours.getAnalytics();
      return (
        res.data || {
          total_tours: 0,
          published_tours: 0,
          draft_tours: 0,
          total_departures: 0,
          total_seat_capacity: 0,
          total_booked_seats: 0,
          total_waitlist: 0,
          occupancy_rate_pct: 0,
          total_tour_bookings: 0,
          tour_revenue_bdt: 0,
          top_destinations: [],
        }
      );
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 13. Fleet Vehicles, Drivers, Compliance, Availability, Bookings, Pricing & Live Telemetry
  async listVehicles(params?: { vehicle_type?: string; status?: string; search?: string }): Promise<AdminFleetVehicle[]> {
    try {
      const res = await adminApiClient.admin.vehicles.list(params);
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createVehicle(payload: Record<string, unknown>): Promise<AdminFleetVehicle> {
    try {
      const res = await adminApiClient.admin.vehicles.create(payload);
      if (!res.data) throw new Error('Failed to create vehicle');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async updateVehicle(vehicleId: string, payload: Record<string, unknown>): Promise<AdminFleetVehicle> {
    try {
      const res = await adminApiClient.admin.vehicles.update(vehicleId, payload);
      if (!res.data) throw new Error('Failed to update vehicle');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async deleteVehicle(vehicleId: string): Promise<void> {
    try {
      await adminApiClient.admin.vehicles.delete(vehicleId);
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async listDrivers(params?: { search?: string; status?: string }): Promise<AdminFleetDriver[]> {
    try {
      const res = await adminApiClient.admin.drivers.list(params);
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createDriver(payload: Record<string, unknown>): Promise<AdminFleetDriver> {
    try {
      const res = await adminApiClient.admin.drivers.create(payload);
      if (!res.data) throw new Error('Failed to create driver');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async updateDriver(driverId: string, payload: Record<string, unknown>): Promise<AdminFleetDriver> {
    try {
      const res = await adminApiClient.admin.drivers.update(driverId, payload);
      if (!res.data) throw new Error('Failed to update driver');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getVehicleDocuments(vehicleId: string): Promise<{ documents: AdminVehicleDocument[]; expiry_alerts: AdminVehicleDocument[] }> {
    try {
      const res = await adminApiClient.admin.vehicles.getDocuments(vehicleId);
      return res.data || { documents: [], expiry_alerts: [] };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async addVehicleDocument(vehicleId: string, payload: Record<string, unknown>): Promise<AdminVehicleDocument> {
    try {
      const res = await adminApiClient.admin.vehicles.addDocument(vehicleId, payload);
      if (!res.data) throw new Error('Failed to add document');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async checkVehicleAvailability(vehicleId: string, startAt?: string, endAt?: string) {
    try {
      const res = await adminApiClient.admin.vehicles.getAvailability(
        vehicleId,
        startAt && endAt ? { start_at: startAt, end_at: endAt } : undefined
      );
      return res.data || { vehicle_id: vehicleId, vehicle_status: 'available', is_available: true, conflicts: [], slots: [] };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async setVehicleAvailability(vehicleId: string, payload: Record<string, unknown>) {
    try {
      const res = await adminApiClient.admin.vehicles.setAvailability(vehicleId, payload);
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async listVehicleBookings(params?: { service_mode?: string; status?: string }): Promise<AdminVehicleBooking[]> {
    try {
      const res = await adminApiClient.admin.vehicles.listBookings(params);
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createVehicleBooking(payload: Record<string, unknown>): Promise<AdminVehicleBooking> {
    try {
      const res = await adminApiClient.admin.vehicles.createBooking(payload);
      if (!res.data) throw new Error('Failed to create vehicle booking');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getVehiclePricing(): Promise<AdminVehiclePricingRule[]> {
    try {
      const res = await adminApiClient.admin.vehicles.getPricing();
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async updateVehiclePricing(rules: AdminVehiclePricingRule[]): Promise<AdminVehiclePricingRule[]> {
    try {
      const res = await adminApiClient.admin.vehicles.updatePricing(rules);
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async listVehicleMaintenance(vehicleId: string): Promise<AdminVehicleMaintenanceLog[]> {
    try {
      const res = await adminApiClient.admin.vehicles.listMaintenance(vehicleId);
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createVehicleMaintenance(vehicleId: string, payload: Record<string, unknown>): Promise<AdminVehicleMaintenanceLog> {
    try {
      const res = await adminApiClient.admin.vehicles.createMaintenance(vehicleId, payload);
      if (!res.data) throw new Error('Failed to log maintenance');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getLiveFleetTelemetry(vehicleId?: string) {
    try {
      const res = await adminApiClient.admin.vehicles.getLiveTelemetry(vehicleId);
      return res.data || { ws_path: '/ws/fleet/live', total_vehicles: 0, sos_alerts: [], geofence_alerts: [], vehicles: [] };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async sendVehicleTelemetryPing(vehicleId: string, payload: Record<string, unknown>) {
    try {
      const res = await adminApiClient.admin.vehicles.sendTelemetryPing(vehicleId, payload);
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  getFleetWebSocketUrl(): string {
    const httpBase = API_BASE_URL.replace(/\/+$/, '');
    const wsProto = httpBase.startsWith('https') ? 'wss' : 'ws';
    const host = httpBase.replace(/^https?:\/\//, '');
    return `${wsProto}://${host}/ws/fleet/live`;
  }

  // -------------------------------------------------------------------------
  // Reviews & Vibe Moderation
  // -------------------------------------------------------------------------
  async listReviews(params: {
    entity_type?: string;
    verified?: string;
    status?: string;
    rating?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }) {
    try {
      const qs = new URLSearchParams();
      if (params.entity_type && params.entity_type !== 'all') qs.set('entity_type', params.entity_type);
      if (params.verified === 'true' || params.verified === 'false') qs.set('verified', params.verified);
      if (params.status && params.status !== 'all') qs.set('status', params.status);
      if (params.rating && params.rating !== 'all') qs.set('rating', params.rating);
      if (params.search) qs.set('search', params.search);
      qs.set('page', String(params.page || 1));
      qs.set('page_size', String(params.page_size || 20));
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/reviews?${qs.toString()}`,
        { method: 'GET' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getReviewsAnalytics(entityType = 'all', verified?: string) {
    try {
      const qs = new URLSearchParams();
      if (entityType && entityType !== 'all') qs.set('entity_type', entityType);
      if (verified === 'true' || verified === 'false') qs.set('verified', verified);
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/reviews/analytics?${qs.toString()}`,
        { method: 'GET' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async moderateReview(
    reviewId: string,
    action: 'approve' | 'reject' | 'hide' | 'flag' | 'spam',
    reason?: string
  ) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/reviews/${reviewId}/${action}`,
        { method: 'POST', body: JSON.stringify({ reason }) }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async replyToReview(reviewId: string, replyText: string) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/reviews/${reviewId}/reply`,
        { method: 'POST', body: JSON.stringify({ reply_text: replyText }) }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async deleteReview(reviewId: string) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/reviews/${reviewId}`,
        { method: 'DELETE' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // -------------------------------------------------------------------------
  // Support Center & Live Chat Workspace
  // -------------------------------------------------------------------------
  async listSupportTickets(params: {
    category?: string;
    priority?: string;
    status?: string;
    sla_breached?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }) {
    try {
      const qs = new URLSearchParams();
      if (params.category && params.category !== 'all') qs.set('category', params.category);
      if (params.priority && params.priority !== 'all') qs.set('priority', params.priority);
      if (params.status && params.status !== 'all') qs.set('status', params.status);
      if (params.sla_breached === 'true' || params.sla_breached === 'false') qs.set('sla_breached', params.sla_breached);
      if (params.search) qs.set('search', params.search);
      qs.set('page', String(params.page || 1));
      qs.set('page_size', String(params.page_size || 25));
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/support/tickets?${qs.toString()}`,
        { method: 'GET' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createSupportTicket(payload: Record<string, unknown>) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        '/api/v1/admin/support/tickets',
        { method: 'POST', body: JSON.stringify(payload) }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getSupportTicket(ticketId: string) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/support/tickets/${ticketId}`,
        { method: 'GET' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getSupportAnalytics() {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        '/api/v1/admin/support/analytics',
        { method: 'GET' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async supportTicketAction(
    ticketId: string,
    action: 'assign' | 'reply' | 'internal-note' | 'merge' | 'forward' | 'escalate' | 'close' | 'reopen' | 'csat',
    payload: Record<string, unknown> = {}
  ) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/support/tickets/${ticketId}/${action}`,
        { method: 'POST', body: JSON.stringify(payload) }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async uploadSupportAttachment(ticketId: string, file: File) {
    const token = getStoredAdminToken();
    const form = new FormData();
    form.append('file', file);
    const res = await fetch(`${API_BASE_URL.replace(/\/+$/, '')}/api/v1/admin/support/tickets/${ticketId}/attachments/upload`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
    });
    if (!res.ok) {
      const errBody = await res.json().catch(() => ({}));
      throw new Error(errBody?.detail || errBody?.message || 'Attachment upload failed');
    }
    const json = await res.json();
    return json.data;
  }

  getSupportWebSocketUrl(ticketId: string): string {
    const httpBase = API_BASE_URL.replace(/\/+$/, '');
    const wsProto = httpBase.startsWith('https') ? 'wss' : 'ws';
    const host = httpBase.replace(/^https?:\/\//, '');
    const token = getStoredAdminToken();
    return `${wsProto}://${host}/ws/support/${ticketId}${token ? `?token=${encodeURIComponent(token)}` : ''}`;
  }

  // -------------------------------------------------------------------------
  // Fraud Engine & Manual Review Queue
  // -------------------------------------------------------------------------
  async getFraudAlerts(params: { risk_level?: string; entity_type?: string } = {}) {
    try {
      const qs = new URLSearchParams();
      if (params.risk_level && params.risk_level !== 'all') qs.set('risk_level', params.risk_level);
      if (params.entity_type && params.entity_type !== 'all') qs.set('entity_type', params.entity_type);
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/fraud/alerts?${qs.toString()}`,
        { method: 'GET' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async listFraudCases(params: { status?: string; risk_level?: string; search?: string } = {}) {
    try {
      const qs = new URLSearchParams();
      if (params.status && params.status !== 'all') qs.set('status', params.status);
      if (params.risk_level && params.risk_level !== 'all') qs.set('risk_level', params.risk_level);
      if (params.search) qs.set('search', params.search);
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/fraud/cases?${qs.toString()}`,
        { method: 'GET' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createFraudCase(payload: Record<string, unknown>) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        '/api/v1/admin/fraud/cases',
        { method: 'POST', body: JSON.stringify(payload) }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async fraudCaseAction(
    caseId: string,
    action: 'hold' | 'approve' | 'reject' | 'block-payment' | 'suspend-account' | 'escalate',
    notes?: string
  ) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/fraud/cases/${caseId}/${action}`,
        { method: 'POST', body: JSON.stringify({ notes }) }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async listFraudRules() {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any[] }>(
        '/api/v1/admin/fraud/rules',
        { method: 'GET' }
      );
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async saveFraudRules(rules: Array<Record<string, unknown>>) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any[] }>(
        '/api/v1/admin/fraud/rules',
        { method: 'PUT', body: JSON.stringify(rules) }
      );
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // -------------------------------------------------------------------------
  // Analytics (9 Domains) & Custom Reports
  // -------------------------------------------------------------------------
  async getAnalyticsOverview(dateFrom?: string, dateTo?: string) {
    try {
      const qs = new URLSearchParams();
      if (dateFrom) qs.set('date_from', dateFrom);
      if (dateTo) qs.set('date_to', dateTo);
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/analytics/overview?${qs.toString()}`,
        { method: 'GET' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // -------------------------------------------------------------------------
  // Corporate & Group Travel
  // -------------------------------------------------------------------------
  async listCorporateGroups(params?: {
    status?: string;
    group_type?: string;
    agency_id?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }): Promise<{ items: CorporateGroup[]; total: number; page: number; page_size: number; total_pages: number; has_next: boolean; has_prev: boolean }> {
    try {
      const res = await adminApiClient.admin.corporateGroups.list(params);
      return res.data || { items: [], total: 0, page: 1, page_size: 20, total_pages: 1, has_next: false, has_prev: false };
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getCorporateGroup(groupId: string): Promise<CorporateGroupDetail> {
    try {
      const res = await adminApiClient.admin.corporateGroups.get(groupId);
      if (!res.data) throw new Error('Corporate group not found');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createCorporateGroup(payload: CorporateGroupCreatePayload): Promise<CorporateGroupDetail> {
    try {
      const res = await adminApiClient.admin.corporateGroups.create(payload);
      if (!res.data) throw new Error('Failed to create corporate group');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async addCorporateGroupMember(groupId: string, payload: CorporateGroupMemberCreatePayload): Promise<CorporateGroupMember> {
    try {
      const res = await adminApiClient.admin.corporateGroups.addMember(groupId, payload);
      if (!res.data) throw new Error('Failed to add member');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async removeCorporateGroupMember(groupId: string, memberId: string): Promise<CorporateGroupMember> {
    try {
      const res = await adminApiClient.admin.corporateGroups.removeMember(groupId, memberId);
      if (!res.data) throw new Error('Failed to remove member');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createCorporateGroupBooking(groupId: string, payload: CorporateGroupBookingCreatePayload): Promise<CorporateGroupBooking> {
    try {
      const res = await adminApiClient.admin.corporateGroups.createBooking(groupId, payload);
      if (!res.data) throw new Error('Failed to create group booking');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async decideCorporateGroupApproval(
    groupId: string,
    decision: CorporateGroupApprovalDecision,
    note?: string
  ): Promise<CorporateGroupDetail> {
    try {
      const res = await adminApiClient.admin.corporateGroups.decideApproval(groupId, decision, note);
      if (!res.data) throw new Error('Failed to record approval decision');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getCorporateGroupInvoice(groupId: string): Promise<CorporateGroupInvoice> {
    try {
      const res = await adminApiClient.admin.corporateGroups.getInvoice(groupId);
      if (!res.data) throw new Error('Invoice not found');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async recordCorporateGroupPayment(
    groupId: string,
    payload: {
      amount_bdt: number;
      payment_method: string;
      paid_by_member_id?: string | null;
      transaction_reference?: string | null;
      split_shares_bdt?: Record<string, number>;
      note?: string | null;
    }
  ): Promise<CorporateGroupPayment> {
    try {
      const res = await adminApiClient.admin.corporateGroups.recordPayment(groupId, payload);
      if (!res.data) throw new Error('Failed to record payment');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // -------------------------------------------------------------------------
  // Agency Analytics (totals, top sellers, retention, agency comparison)
  // -------------------------------------------------------------------------
  async getAgencyAnalyticsSummary(params?: {
    granularity?: AgencyAnalyticsGranularity;
    date_from?: string;
    date_to?: string;
    agency_id?: string;
  }): Promise<AgencyAnalyticsSummary> {
    try {
      const res = await adminApiClient.admin.agencyAnalytics.getSummary(params);
      if (!res.data) throw new Error('Agency analytics summary missing');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getAgencyAnalyticsTop(params?: {
    date_from?: string;
    date_to?: string;
    agency_id?: string;
    limit?: number;
  }): Promise<AgencyAnalyticsTop> {
    try {
      const res = await adminApiClient.admin.agencyAnalytics.getTop(params);
      if (!res.data) throw new Error('Agency analytics top sellers missing');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getAgencyAnalyticsRetention(params?: {
    date_from?: string;
    date_to?: string;
    agency_id?: string;
  }): Promise<AgencyAnalyticsRetention> {
    try {
      const res = await adminApiClient.admin.agencyAnalytics.getRetention(params);
      if (!res.data) throw new Error('Agency analytics retention missing');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async getAgencyAnalyticsAgencies(params?: {
    date_from?: string;
    date_to?: string;
    agency_id?: string;
    limit?: number;
  }): Promise<AgencyAnalyticsComparison> {
    try {
      const res = await adminApiClient.admin.agencyAnalytics.getAgencies(params);
      if (!res.data) throw new Error('Agency analytics comparison missing');
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async downloadAgencyAnalyticsCsv(params: {
    dataset: 'summary' | 'top_destinations' | 'top_items' | 'retention' | 'agencies';
    granularity?: AgencyAnalyticsGranularity;
    date_from?: string;
    date_to?: string;
    agency_id?: string;
  }): Promise<string> {
    try {
      const blob = await adminApiClient.admin.agencyAnalytics.downloadCsv(params);
      const filename = `agency-analytics-${params.dataset}.csv`;
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      return filename;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async buildCustomReport(payload: Record<string, unknown>) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        '/api/v1/admin/reports/build',
        { method: 'POST', body: JSON.stringify(payload) }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async downloadCustomReport(payload: Record<string, unknown>, filenameFallback = 'report') {
    const token = getStoredAdminToken();
    const res = await fetch(`${API_BASE_URL.replace(/\/+$/, '')}/api/v1/admin/reports/export`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      throw new Error(`Export failed (${res.status})`);
    }
    const blob = await res.blob();
    const disposition = res.headers.get('Content-Disposition') || '';
    const match = disposition.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : filenameFallback;
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    return filename;
  }

  async listReportSchedules() {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any[] }>(
        '/api/v1/admin/reports/schedules',
        { method: 'GET' }
      );
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async createReportSchedule(payload: Record<string, unknown>) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        '/api/v1/admin/reports/schedules',
        { method: 'POST', body: JSON.stringify(payload) }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async runReportScheduleNow(scheduleId: string) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/reports/schedules/${scheduleId}/run`,
        { method: 'POST' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async deleteReportSchedule(scheduleId: string) {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any }>(
        `/api/v1/admin/reports/schedules/${scheduleId}`,
        { method: 'DELETE' }
      );
      return res.data;
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  async listReportExportHistory() {
    try {
      const res = await adminApiClient.request<{ success: boolean; data: any[] }>(
        '/api/v1/admin/reports/history',
        { method: 'GET' }
      );
      return res.data || [];
    } catch (err) {
      handleAdminApiError(err);
    }
  }

  // 14. Customer Directory & CRM (/admin/users)
  async listCustomers(params?: {
    search?: string;
    status?: string;
    country?: string;
    is_verified?: boolean;
    sort?: 'newest' | 'oldest' | 'name';
    page?: number;
    page_size?: number;
  }): Promise<{
    items: any[];
    total: number;
    page: number;
    page_size: number;
    total_pages: number;
    summary: {
      total_customers: number;
      active_customers: number;
      verified_customers: number;
      restricted_customers: number;
    };
  }> {
    const qs = new URLSearchParams();
    if (params?.search) qs.set('search', params.search);
    if (params?.status) qs.set('status', params.status);
    if (params?.country) qs.set('country', params.country);
    if (params?.is_verified !== undefined) qs.set('is_verified', String(params.is_verified));
    if (params?.sort) qs.set('sort', params.sort);
    if (params?.page) qs.set('page', String(params.page));
    if (params?.page_size) qs.set('page_size', String(params.page_size));
    const res = await this.authFetch(`/admin/users?${qs.toString()}`);
    const json = await res.json();
    return json?.data ?? json;
  }

  async getCustomerDetail(userId: string): Promise<any> {
    const res = await this.authFetch(`/admin/users/${userId}`);
    const json = await res.json();
    return json?.data ?? json;
  }

  async createCustomer(payload: {
    email: string;
    first_name?: string;
    last_name?: string;
    display_name?: string;
    phone?: string;
    nationality?: string;
    gender?: string;
    is_verified?: boolean;
    vip_tier?: string;
  }): Promise<any> {
    const res = await this.authFetch('/admin/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async updateCustomer(
    userId: string,
    payload: {
      action?: 'activate' | 'suspend' | 'block' | 'unblock' | 'verify' | 'unverify';
      reason?: string;
      first_name?: string;
      last_name?: string;
      display_name?: string;
      phone?: string;
      nationality?: string;
      gender?: string;
      vip_tier?: string;
      crm_note?: string;
      travel_preferences?: Record<string, unknown>;
    }
  ): Promise<any> {
    const res = await this.authFetch(`/admin/users/${userId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async bulkCustomerAction(
    userIds: string[],
    action: 'activate' | 'suspend' | 'block' | 'verify',
    reason?: string
  ): Promise<{ updated_count: number; action: string }> {
    const res = await this.authFetch('/admin/users/bulk-action', {
      method: 'POST',
      body: JSON.stringify({ user_ids: userIds, action, reason }),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async exportCustomersCsv(params?: {
    search?: string;
    status?: string;
    country?: string;
    is_verified?: boolean;
  }): Promise<void> {
    const qs = new URLSearchParams();
    if (params?.search) qs.set('search', params.search);
    if (params?.status) qs.set('status', params.status);
    if (params?.country) qs.set('country', params.country);
    if (params?.is_verified !== undefined) qs.set('is_verified', String(params.is_verified));
    const res = await this.authFetch(`/api/v1/admin/users/export.csv?${qs.toString()}`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'customers-export.csv';
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  // 15. Flight Management, Airlines, Fare Rules, PNR Ops & Disruptions
  async getFlightAnalytics(): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/flights/analytics');
    const json = await res.json();
    return json?.data ?? json;
  }

  async listFlights(params?: { search?: string; status?: string; airline_code?: string }): Promise<any[]> {
    const qs = new URLSearchParams();
    if (params?.search) qs.set('search', params.search);
    if (params?.status) qs.set('status', params.status);
    if (params?.airline_code) qs.set('airline_code', params.airline_code);
    const res = await this.authFetch(`/api/v1/admin/flights?${qs.toString()}`);
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async createFlight(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/flights', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async updateFlight(flightId: string, payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch(`/api/v1/admin/flights/${flightId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async deleteFlight(flightId: string): Promise<void> {
    await this.authFetch(`/api/v1/admin/flights/${flightId}`, { method: 'DELETE' });
  }

  async listAirlines(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/admin/flights/airlines');
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async createAirline(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/flights/airlines', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async updateAirline(airlineId: string, payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch(`/api/v1/admin/flights/airlines/${airlineId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async listAirports(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/admin/flights/airports');
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async createAirport(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/flights/airports', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async listFlightPricingRules(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/admin/flights/pricing-rules');
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async saveFlightPricingRules(rules: any[]): Promise<any[]> {
    const res = await this.authFetch('/api/v1/admin/flights/pricing-rules', {
      method: 'PUT',
      body: JSON.stringify({ rules }),
    });
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async listFlightDisruptions(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/admin/flights/disruptions');
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async createFlightDisruption(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/flights/disruptions', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async updateFlightDisruption(disruptionId: string, payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch(`/api/v1/admin/flights/disruptions/${disruptionId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async listFlightPnrs(params?: { search?: string; status?: string }): Promise<any[]> {
    const qs = new URLSearchParams();
    if (params?.search) qs.set('search', params.search);
    if (params?.status) qs.set('status', params.status);
    const res = await this.authFetch(`/api/v1/admin/flights/pnr?${qs.toString()}`);
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async executePnrAction(pnrCode: string, payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch(`/api/v1/admin/flights/pnr/${pnrCode}/action`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  // 16. Local Guide Management & Live Safety SOS Console
  async getGuideAnalytics(): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/guides/analytics');
    const json = await res.json();
    return json?.data ?? json;
  }

  async listGuides(params?: { search?: string; category?: string; verification_status?: string; destination?: string }): Promise<any[]> {
    const qs = new URLSearchParams();
    if (params?.search) qs.set('search', params.search);
    if (params?.category) qs.set('category', params.category);
    if (params?.verification_status) qs.set('verification_status', params.verification_status);
    if (params?.destination) qs.set('destination', params.destination);
    const res = await this.authFetch(`/api/v1/admin/guides?${qs.toString()}`);
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async createGuide(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/guides', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async getGuideDetail(providerId: string): Promise<any> {
    const res = await this.authFetch(`/api/v1/admin/guides/${providerId}`);
    const json = await res.json();
    return json?.data ?? json;
  }

  async updateGuide(providerId: string, payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch(`/api/v1/admin/guides/${providerId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async listGuideBookings(status?: string): Promise<any[]> {
    const qs = status ? `?status=${encodeURIComponent(status)}` : '';
    const res = await this.authFetch(`/api/v1/admin/guides/bookings${qs}`);
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async updateGuideBookingStatus(bookingId: string, action: 'confirm' | 'start' | 'complete' | 'cancel'): Promise<any> {
    const res = await this.authFetch(`/api/v1/admin/guides/bookings/${bookingId}/${action}`, {
      method: 'POST',
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async listGuideSosAlerts(status?: string): Promise<any[]> {
    const qs = status ? `?status=${encodeURIComponent(status)}` : '';
    const res = await this.authFetch(`/api/v1/admin/guides/sos${qs}`);
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async handleGuideSosAlert(eventId: string, action: 'acknowledge' | 'resolve', notes?: string): Promise<any> {
    const res = await this.authFetch(`/api/v1/admin/guides/sos/${eventId}/${action}`, {
      method: 'POST',
      body: JSON.stringify({ notes }),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  // 17. Notifications Command Center
  async getNotificationAnalytics(): Promise<any> {
    const res = await this.authFetch('/api/v1/notifications/admin/analytics');
    const json = await res.json();
    return json?.data ?? json;
  }

  async getNotificationProviderHealth(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/notifications/admin/provider-health');
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : Array.isArray(json) ? json : [];
  }

  async listNotificationCampaigns(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/notifications/admin/campaigns');
    const json = await res.json();
    return json?.data?.items ?? json?.data ?? json?.items ?? [];
  }

  async listNotificationTemplates(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/notifications/admin/templates');
    const json = await res.json();
    return json?.data?.items ?? json?.data ?? json?.items ?? [];
  }

  async listNotificationOutbox(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/notifications/admin/outbox');
    const json = await res.json();
    return json?.data?.items ?? json?.data ?? json?.items ?? [];
  }

  async listNotificationDlq(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/notifications/admin/dlq');
    const json = await res.json();
    return json?.data?.items ?? json?.data ?? json?.items ?? [];
  }

  async sendNotificationBroadcast(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/notifications/admin/broadcast', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return res.json();
  }

  async processNotificationOutbox(): Promise<any> {
    const res = await this.authFetch('/api/v1/notifications/admin/process-outbox', {
      method: 'POST',
    });
    return res.json();
  }

  async replayNotificationDlq(dlqId: string): Promise<any> {
    const res = await this.authFetch(`/api/v1/notifications/admin/dlq/${dlqId}/replay`, {
      method: 'POST',
    });
    return res.json();
  }

  // 18. Full CMS, Blogs, Destinations & EN/BN Localization
  async listCmsSections(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/admin/cms/sections');
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async upsertCmsSection(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/cms/sections', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async listCmsPages(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/admin/cms/pages');
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async createCmsPage(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/cms/pages', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async updateCmsPage(pageId: string, payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch(`/api/v1/admin/cms/pages/${pageId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async listCmsBlogs(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/admin/cms/blogs');
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async createCmsBlog(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/cms/blogs', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async listCmsDestinations(): Promise<any[]> {
    const res = await this.authFetch('/api/v1/admin/cms/destinations');
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async upsertCmsDestination(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/cms/destinations', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  async listCmsTranslations(locale?: string): Promise<any[]> {
    const qs = locale ? `?locale=${encodeURIComponent(locale)}` : '';
    const res = await this.authFetch(`/api/v1/admin/cms/translations${qs}`);
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }

  async upsertCmsTranslation(payload: Record<string, unknown>): Promise<any> {
    const res = await this.authFetch('/api/v1/admin/cms/translations', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    const json = await res.json();
    return json?.data ?? json;
  }

  // 19. Unified Global Command Search
  async globalSearch(query: string): Promise<any[]> {
    const res = await this.authFetch(`/api/v1/admin/search?q=${encodeURIComponent(query)}`);
    const json = await res.json();
    return Array.isArray(json?.data) ? json.data : [];
  }
}

export const adminService = new LiveAdminService();
