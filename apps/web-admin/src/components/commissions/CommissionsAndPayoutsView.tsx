import React, { useCallback, useEffect, useState } from 'react';
import {
  Percent,
  Plus,
  History,
  Calculator,
  Wallet,
  CheckCircle2,
  Download,
  Banknote,
  BarChart3,
  RefreshCw,
  Edit3,
  Eye,
} from 'lucide-react';
import type {
  AdminCommissionReport,
  AdminCommissionRule,
  AdminCommissionRuleVersion,
  PayoutBatchResponse,
} from '@shopnojatra/api-client';
import type { TenantAgency } from '@/types';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';

const SCOPE_OPTIONS = ['all', 'global', 'agency', 'service', 'destination', 'seasonal', 'promotional'] as const;
const SERVICE_OPTIONS = ['', 'flight', 'hotel', 'tour', 'guide', 'vehicle', 'bus', 'train', 'insurance', 'visa'];

export const CommissionsAndPayoutsView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();

  const [activeTab, setActiveTab] = useState<'rules' | 'payouts' | 'reports'>('rules');
  const [agencies, setAgencies] = useState<TenantAgency[]>([]);

  // Commission Rules state
  const [rules, setRules] = useState<AdminCommissionRule[]>([]);
  const [scopeFilter, setScopeFilter] = useState<string>('all');
  const [loadingRules, setLoadingRules] = useState(true);
  const [ruleModalOpen, setRuleModalOpen] = useState(false);
  const [editingRule, setEditingRule] = useState<AdminCommissionRule | null>(null);
  const [savingRule, setSavingRule] = useState(false);
  const [ruleForm, setRuleForm] = useState({
    name: '',
    rule_scope: 'global',
    agency_id: '',
    service_type: '',
    destination: '',
    season_tag: '',
    promo_code: '',
    commission_mode: 'percentage',
    percentage_rate: 5,
    fixed_amount_bdt: 0,
    min_commission_bdt: 0,
    max_commission_bdt: '',
    priority: 100,
    effective_from: '',
    effective_until: '',
    is_active: true,
    notes: '',
    change_reason: '',
  });

  // Version history modal
  const [versionsModal, setVersionsModal] = useState<{
    open: boolean;
    ruleName: string;
    versions: AdminCommissionRuleVersion[];
  }>({ open: false, ruleName: '', versions: [] });

  // Preview calculator
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewForm, setPreviewForm] = useState({
    base_amount_bdt: 10000,
    service_type: 'flight',
    agency_id: '',
    destination: '',
    promo_code: '',
  });
  const [previewResult, setPreviewResult] = useState<Record<string, unknown> | null>(null);

  // Payout batches state
  const [batches, setBatches] = useState<PayoutBatchResponse[]>([]);
  const [loadingBatches, setLoadingBatches] = useState(false);
  const [selectedBatch, setSelectedBatch] = useState<PayoutBatchResponse | null>(null);
  const [minThresholdBdt, setMinThresholdBdt] = useState(500);
  const [busyBatch, setBusyBatch] = useState(false);

  // Reports state
  const [report, setReport] = useState<AdminCommissionReport | null>(null);
  const [loadingReport, setLoadingReport] = useState(false);

  const canUpdateRules = hasPermission('commissions.update') || hasPermission('commissions.edit');
  const canPayout = hasPermission('commissions.payout') || hasPermission('commissions.update');

  const loadRules = useCallback(async () => {
    setLoadingRules(true);
    try {
      const [rList, agList] = await Promise.all([
        adminService.listCommissionRules({
          scope: scopeFilter !== 'all' ? scopeFilter : undefined,
        }),
        adminService.getAgencies().catch(() => [] as TenantAgency[]),
      ]);
      setRules(rList);
      setAgencies(agList);
    } catch (err) {
      addToast({ type: 'error', title: 'Failed to load commission rules', message: err instanceof Error ? err.message : '' });
    } finally {
      setLoadingRules(false);
    }
  }, [scopeFilter, addToast]);

  const loadBatches = useCallback(async () => {
    setLoadingBatches(true);
    try {
      const res = await adminService.fetchLivePayoutBatches({ page: 1, page_size: 25 });
      setBatches(res.items || []);
    } catch (err) {
      addToast({ type: 'error', title: 'Failed to load payout batches', message: err instanceof Error ? err.message : '' });
    } finally {
      setLoadingBatches(false);
    }
  }, [addToast]);

  const loadReports = useCallback(async () => {
    setLoadingReport(true);
    try {
      const rep = await adminService.getCommissionReports();
      setReport(rep);
    } catch (err) {
      addToast({ type: 'error', title: 'Failed to load commission reports', message: err instanceof Error ? err.message : '' });
    } finally {
      setLoadingReport(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadRules();
  }, [loadRules]);

  useEffect(() => {
    if (activeTab === 'payouts') loadBatches();
    if (activeTab === 'reports') loadReports();
  }, [activeTab, loadBatches, loadReports]);

  const openCreateRule = () => {
    setEditingRule(null);
    setRuleForm({
      name: '',
      rule_scope: 'global',
      agency_id: '',
      service_type: '',
      destination: '',
      season_tag: '',
      promo_code: '',
      commission_mode: 'percentage',
      percentage_rate: 5,
      fixed_amount_bdt: 0,
      min_commission_bdt: 0,
      max_commission_bdt: '',
      priority: 100,
      effective_from: '',
      effective_until: '',
      is_active: true,
      notes: '',
      change_reason: '',
    });
    setRuleModalOpen(true);
  };

  const openEditRule = (r: AdminCommissionRule) => {
    setEditingRule(r);
    setRuleForm({
      name: r.name,
      rule_scope: r.rule_scope,
      agency_id: r.agency_id || '',
      service_type: r.service_type || '',
      destination: r.destination || '',
      season_tag: r.season_tag || '',
      promo_code: r.promo_code || '',
      commission_mode: r.commission_mode,
      percentage_rate: r.percentage_rate,
      fixed_amount_bdt: r.fixed_amount_bdt,
      min_commission_bdt: r.min_commission_bdt,
      max_commission_bdt: r.max_commission_bdt != null ? String(r.max_commission_bdt) : '',
      priority: r.priority,
      effective_from: r.effective_from ? r.effective_from.slice(0, 16) : '',
      effective_until: r.effective_until ? r.effective_until.slice(0, 16) : '',
      is_active: r.is_active,
      notes: r.notes || '',
      change_reason: '',
    });
    setRuleModalOpen(true);
  };

  const handleSaveRule = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingRule(true);
    try {
      const payload: Record<string, unknown> = {
        name: ruleForm.name.trim(),
        rule_scope: ruleForm.rule_scope,
        agency_id: ruleForm.agency_id || null,
        service_type: ruleForm.service_type || null,
        destination: ruleForm.destination.trim() || null,
        season_tag: ruleForm.season_tag.trim() || null,
        promo_code: ruleForm.promo_code.trim() || null,
        commission_mode: ruleForm.commission_mode,
        percentage_rate: Number(ruleForm.percentage_rate),
        fixed_amount_paisa: Math.round(Number(ruleForm.fixed_amount_bdt || 0) * 100),
        min_commission_paisa: Math.round(Number(ruleForm.min_commission_bdt || 0) * 100),
        max_commission_paisa:
          ruleForm.max_commission_bdt !== '' ? Math.round(Number(ruleForm.max_commission_bdt) * 100) : null,
        priority: Number(ruleForm.priority),
        effective_from: ruleForm.effective_from ? new Date(ruleForm.effective_from).toISOString() : null,
        effective_until: ruleForm.effective_until ? new Date(ruleForm.effective_until).toISOString() : null,
        is_active: ruleForm.is_active,
        notes: ruleForm.notes.trim() || null,
        change_reason: ruleForm.change_reason.trim() || undefined,
      };
      if (editingRule) {
        await adminService.updateCommissionRule(editingRule.id, payload);
        addToast({ type: 'success', title: 'Commission Rule Updated', message: 'New version snapshot saved.' });
      } else {
        await adminService.createCommissionRule(payload);
        addToast({ type: 'success', title: 'Commission Rule Created', message: 'Rule activated in priority engine.' });
      }
      setRuleModalOpen(false);
      await loadRules();
    } catch (err) {
      addToast({ type: 'error', title: 'Rule Save Failed', message: err instanceof Error ? err.message : 'Error' });
    } finally {
      setSavingRule(false);
    }
  };

  const openVersions = async (r: AdminCommissionRule) => {
    try {
      const vers = await adminService.getCommissionRuleVersions(r.id);
      setVersionsModal({ open: true, ruleName: r.name, versions: vers });
    } catch (err) {
      addToast({ type: 'error', title: 'Unable to fetch versions', message: err instanceof Error ? err.message : '' });
    }
  };

  const handleRunPreview = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await adminService.previewCommissionCalculation({
        base_amount_paisa: Math.round(Number(previewForm.base_amount_bdt) * 100),
        service_type: previewForm.service_type,
        agency_id: previewForm.agency_id || undefined,
        destination: previewForm.destination || undefined,
        promo_code: previewForm.promo_code || undefined,
      });
      setPreviewResult(res);
    } catch (err) {
      addToast({ type: 'error', title: 'Preview failed', message: err instanceof Error ? err.message : '' });
    }
  };

  const handleCreateBatch = async () => {
    setBusyBatch(true);
    try {
      await adminService.createLivePayoutBatch(Math.round(minThresholdBdt * 100));
      addToast({ type: 'success', title: 'Draft Payout Batch Created' });
      await loadBatches();
    } catch (err) {
      addToast({ type: 'error', title: 'Batch Creation Failed', message: err instanceof Error ? err.message : '' });
    } finally {
      setBusyBatch(false);
    }
  };

  const handleApproveBatch = async (batchId: string) => {
    setBusyBatch(true);
    try {
      await adminService.approveLivePayoutBatch(batchId);
      addToast({ type: 'success', title: 'Payout Batch Approved' });
      await loadBatches();
    } catch (err) {
      addToast({ type: 'error', title: 'Approval Failed', message: err instanceof Error ? err.message : '' });
    } finally {
      setBusyBatch(false);
    }
  };

  const handleMarkPaidBatch = async (batchId: string) => {
    setBusyBatch(true);
    try {
      await adminService.markLivePayoutBatchPaid(batchId);
      addToast({ type: 'success', title: 'Payout Batch Marked Paid', message: 'Double-entry ledger entries settled.' });
      await loadBatches();
    } catch (err) {
      addToast({ type: 'error', title: 'Settlement Failed', message: err instanceof Error ? err.message : '' });
    } finally {
      setBusyBatch(false);
    }
  };

  const handleInspectBatch = async (batchId: string) => {
    try {
      const detail = await adminService.getLivePayoutBatch(batchId);
      if (detail) setSelectedBatch(detail);
    } catch (err) {
      addToast({ type: 'error', title: 'Unable to load batch details', message: err instanceof Error ? err.message : '' });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-100 flex items-center gap-2">
            <Percent className="w-5 h-5 text-emerald-400" /> Commissions, Splits & Agency Payout Batches
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Configure versioned commission rules, calculate exact paisa payouts, manage maker-checker payout batches, and audit earnings reports.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => setPreviewOpen(true)}>
            <Calculator className="w-4 h-4" /> Rule Simulator
          </Button>
          {activeTab === 'rules' && canUpdateRules && (
            <Button variant="primary" size="sm" onClick={openCreateRule}>
              <Plus className="w-4 h-4" /> New Commission Rule
            </Button>
          )}
        </div>
      </div>

      {/* Main Sub-Tabs */}
      <div className="flex gap-2 border-b border-navy-800 pb-2">
        {[
          { id: 'rules', label: 'Commission Rules & Versions', icon: Percent },
          { id: 'payouts', label: 'Payout Batches & Settlements', icon: Wallet },
          { id: 'reports', label: 'Commission Analytics & Reports', icon: BarChart3 },
        ].map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id as typeof activeTab)}
              className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold transition-colors ${
                active
                  ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-navy-800/60'
              }`}
            >
              <Icon className="w-4 h-4" /> {t.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: COMMISSION RULES */}
      {activeTab === 'rules' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              {SCOPE_OPTIONS.map((sc) => (
                <button
                  key={sc}
                  onClick={() => setScopeFilter(sc)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold uppercase tracking-wide ${
                    scopeFilter === sc
                      ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                      : 'bg-navy-900 text-slate-400 border border-navy-800 hover:text-slate-200'
                  }`}
                >
                  {sc}
                </button>
              ))}
            </div>
            <Button variant="secondary" size="sm" onClick={loadRules} isLoading={loadingRules}>
              <RefreshCw className="w-3.5 h-3.5" /> Refresh
            </Button>
          </div>

          <div className="bg-navy-900 border border-navy-800 rounded-xl overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-navy-950/70 border-b border-navy-800 text-[11px] uppercase text-slate-400">
                    <th className="p-3">Rule Name</th>
                    <th className="p-3">Scope & Target</th>
                    <th className="p-3">Rate / Fixed</th>
                    <th className="p-3">Min / Max (BDT)</th>
                    <th className="p-3">Priority</th>
                    <th className="p-3">Validity Window</th>
                    <th className="p-3">Version</th>
                    <th className="p-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800/70">
                  {rules.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="p-8 text-center text-slate-400">
                        {loadingRules ? 'Loading commission rules...' : 'No commission rules configured yet.'}
                      </td>
                    </tr>
                  ) : (
                    rules.map((r) => (
                      <tr key={r.id} className="hover:bg-navy-800/40">
                        <td className="p-3">
                          <div className="font-semibold text-slate-100">{r.name}</div>
                          <div className="text-[10px] text-slate-400">{r.notes || 'Standard commission policy'}</div>
                        </td>
                        <td className="p-3">
                          <Badge variant="blue" size="sm">{r.rule_scope}</Badge>
                          <div className="text-[11px] text-slate-300 mt-1">
                            {r.agency_name || r.service_type || r.destination || r.season_tag || r.promo_code || 'All'}
                          </div>
                        </td>
                        <td className="p-3 font-mono font-bold text-emerald-400">
                          {r.commission_mode === 'percentage' ? `${r.percentage_rate}%` : `৳${r.fixed_amount_bdt.toLocaleString()} fixed`}
                        </td>
                        <td className="p-3 font-mono text-slate-300">
                          Min ৳{r.min_commission_bdt} / {r.max_commission_bdt != null ? `Max ৳${r.max_commission_bdt}` : 'No cap'}
                        </td>
                        <td className="p-3 font-mono text-amber-300 font-semibold">{r.priority}</td>
                        <td className="p-3 text-[11px] text-slate-400">
                          <div>{r.effective_from ? new Date(r.effective_from).toLocaleDateString() : 'Immediate'} →</div>
                          <div>{r.effective_until ? new Date(r.effective_until).toLocaleDateString() : 'No expiry'}</div>
                        </td>
                        <td className="p-3">
                          <Badge variant={r.is_active ? 'emerald' : 'slate'} size="sm" dot>
                            v{r.version} ({r.is_active ? 'Active' : 'Paused'})
                          </Badge>
                        </td>
                        <td className="p-3 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <Button size="sm" variant="ghost" title="Version History" onClick={() => openVersions(r)}>
                              <History className="w-3.5 h-3.5" />
                            </Button>
                            {canUpdateRules && (
                              <Button size="sm" variant="ghost" title="Edit Rule" onClick={() => openEditRule(r)}>
                                <Edit3 className="w-3.5 h-3.5" />
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: PAYOUT BATCHES */}
      {activeTab === 'payouts' && (
        <div className="space-y-4">
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div>
                <label className="block text-[10px] text-slate-400 mb-1">Minimum Payout Threshold (BDT)</label>
                <input
                  type="number"
                  min={0}
                  value={minThresholdBdt}
                  onChange={(e) => setMinThresholdBdt(Number(e.target.value))}
                  className="px-3 py-1.5 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100 w-40"
                />
              </div>
              {canPayout && (
                <Button variant="primary" size="sm" onClick={handleCreateBatch} isLoading={busyBatch} className="mt-4">
                  <Plus className="w-4 h-4" /> Aggregate & Create Payout Batch
                </Button>
              )}
            </div>
            <Button variant="secondary" size="sm" onClick={loadBatches} isLoading={loadingBatches}>
              <RefreshCw className="w-3.5 h-3.5" /> Refresh Batches
            </Button>
          </div>

          <div className="bg-navy-900 border border-navy-800 rounded-xl overflow-hidden">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-navy-950/70 border-b border-navy-800 text-[11px] uppercase text-slate-400">
                  <th className="p-3">Batch ID</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Payouts Count</th>
                  <th className="p-3">Total Disbursement</th>
                  <th className="p-3">Created</th>
                  <th className="p-3 text-right">Settlement Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-800/70">
                {batches.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="p-8 text-center text-slate-400">
                      {loadingBatches ? 'Loading payout batches...' : 'No payout batches found.'}
                    </td>
                  </tr>
                ) : (
                  batches.map((b) => (
                    <tr key={b.id} className="hover:bg-navy-800/40">
                      <td className="p-3 font-mono text-emerald-400">{b.id.slice(0, 12)}...</td>
                      <td className="p-3">
                        <Badge
                          variant={b.status === 'paid' ? 'emerald' : b.status === 'approved' ? 'blue' : 'amber'}
                          size="sm"
                          dot
                        >
                          {b.status}
                        </Badge>
                      </td>
                      <td className="p-3 text-slate-200">{b.payout_count} agency payout(s)</td>
                      <td className="p-3 font-mono font-bold text-slate-100">৳{b.total_bdt}</td>
                      <td className="p-3 text-slate-400">{new Date(b.created_at).toLocaleString()}</td>
                      <td className="p-3 text-right">
                        <div className="inline-flex flex-wrap justify-end gap-1.5">
                          <Button size="sm" variant="ghost" onClick={() => handleInspectBatch(b.id)}>
                            <Eye className="w-3.5 h-3.5" /> Details
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => adminService.downloadPayoutBatchCsv(b.id, 'bank')}
                          >
                            <Download className="w-3.5 h-3.5" /> BEFTN CSV
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => adminService.downloadPayoutBatchCsv(b.id, 'bkash')}
                          >
                            <Download className="w-3.5 h-3.5" /> bKash CSV
                          </Button>
                          {canPayout && b.status === 'draft' && (
                            <Button size="sm" variant="emerald" disabled={busyBatch} onClick={() => handleApproveBatch(b.id)}>
                              <CheckCircle2 className="w-3.5 h-3.5" /> Approve
                            </Button>
                          )}
                          {canPayout && (b.status === 'approved' || b.status === 'draft') && (
                            <Button size="sm" variant="primary" disabled={busyBatch} onClick={() => handleMarkPaidBatch(b.id)}>
                              <Banknote className="w-3.5 h-3.5" /> Mark Paid
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: COMMISSION REPORTS */}
      {activeTab === 'reports' && (
        <div className="space-y-6">
          {loadingReport || !report ? (
            <div className="p-8 text-center text-xs text-slate-400">Loading commission reports...</div>
          ) : (
            <>
              <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
                {[
                  { label: 'Total Earned', value: `৳${report.summary.total_earned_bdt.toLocaleString()}`, tone: 'text-emerald-400' },
                  { label: 'Available Balance', value: `৳${report.summary.available_bdt.toLocaleString()}`, tone: 'text-blue-400' },
                  { label: 'Pending Escrow', value: `৳${report.summary.pending_bdt.toLocaleString()}`, tone: 'text-amber-400' },
                  { label: 'Paid Out', value: `৳${report.summary.paid_bdt.toLocaleString()}`, tone: 'text-emerald-300' },
                  { label: 'Reversed / Cancelled', value: `৳${report.summary.reversed_bdt.toLocaleString()}`, tone: 'text-rose-400' },
                ].map((c) => (
                  <div key={c.label} className="bg-navy-900 border border-navy-800 rounded-xl p-4">
                    <div className="text-[11px] text-slate-400">{c.label}</div>
                    <div className={`text-lg font-bold mt-1 ${c.tone}`}>{c.value}</div>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="bg-navy-900 border border-navy-800 rounded-xl p-4">
                  <h3 className="text-sm font-semibold text-slate-100 mb-3">Agency-Wise Commission Breakdown</h3>
                  <div className="space-y-2 text-xs">
                    {report.by_agency.length === 0 ? (
                      <p className="text-slate-400">No agency commission records yet.</p>
                    ) : (
                      report.by_agency.map((row) => (
                        <div key={row.agency_id} className="flex justify-between items-center p-2.5 rounded-lg bg-navy-950 border border-navy-800">
                          <div>
                            <div className="font-semibold text-slate-200">{row.agency_name}</div>
                            <div className="text-[10px] text-slate-400">{row.bookings_count} booking(s) • Paid: ৳{row.paid_out_bdt.toLocaleString()}</div>
                          </div>
                          <div className="text-right font-mono">
                            <div className="font-bold text-emerald-400">৳{row.total_commission_bdt.toLocaleString()}</div>
                            <div className="text-[10px] text-slate-400">Avail: ৳{row.credited_bdt.toLocaleString()}</div>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>

                <div className="bg-navy-900 border border-navy-800 rounded-xl p-4">
                  <h3 className="text-sm font-semibold text-slate-100 mb-3">Service-Wise & Monthly Commission</h3>
                  <div className="space-y-2 text-xs">
                    {report.by_service.map((s) => (
                      <div key={s.service_type} className="flex justify-between items-center p-2.5 rounded-lg bg-navy-950 border border-navy-800">
                        <span className="uppercase font-semibold text-slate-200">{s.service_type} ({s.count})</span>
                        <span className="font-mono font-bold text-emerald-400">৳{s.total_commission_bdt.toLocaleString()}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* Create / Edit Rule Modal */}
      <Modal
        isOpen={ruleModalOpen}
        onClose={() => setRuleModalOpen(false)}
        title={editingRule ? `Edit Rule: ${editingRule.name}` : 'Create Commission Rule'}
        subtitle="Versioned priority rules override default platform percentages"
        maxWidth="2xl"
      >
        <form onSubmit={handleSaveRule} className="p-6 space-y-4 max-h-[75vh] overflow-y-auto">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Rule Name *</label>
              <input
                required
                value={ruleForm.name}
                onChange={(e) => setRuleForm({ ...ruleForm, name: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Rule Scope *</label>
              <select
                value={ruleForm.rule_scope}
                onChange={(e) => setRuleForm({ ...ruleForm, rule_scope: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                {SCOPE_OPTIONS.filter((s) => s !== 'all').map((s) => (
                  <option key={s} value={s}>{s.toUpperCase()}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Target Agency (Optional)</label>
              <select
                value={ruleForm.agency_id}
                onChange={(e) => setRuleForm({ ...ruleForm, agency_id: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                <option value="">All Agencies</option>
                {agencies.map((a) => (
                  <option key={a.id} value={a.id}>{a.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Service Vertical (Optional)</label>
              <select
                value={ruleForm.service_type}
                onChange={(e) => setRuleForm({ ...ruleForm, service_type: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                {SERVICE_OPTIONS.map((sv) => (
                  <option key={sv} value={sv}>{sv ? sv.toUpperCase() : 'All Services'}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Destination (Optional)</label>
              <input
                value={ruleForm.destination}
                onChange={(e) => setRuleForm({ ...ruleForm, destination: e.target.value })}
                placeholder="e.g. Cox's Bazar"
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Season / Promo Tag</label>
              <input
                value={ruleForm.season_tag || ruleForm.promo_code}
                onChange={(e) => setRuleForm({ ...ruleForm, season_tag: e.target.value, promo_code: e.target.value })}
                placeholder="e.g. EID2026"
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Mode</label>
              <select
                value={ruleForm.commission_mode}
                onChange={(e) => setRuleForm({ ...ruleForm, commission_mode: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                <option value="percentage">Percentage (%)</option>
                <option value="fixed">Fixed Amount (BDT)</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">
                {ruleForm.commission_mode === 'percentage' ? 'Percentage Rate (%)' : 'Fixed Commission (BDT)'}
              </label>
              <input
                type="number"
                step="0.01"
                value={ruleForm.commission_mode === 'percentage' ? ruleForm.percentage_rate : ruleForm.fixed_amount_bdt}
                onChange={(e) =>
                  ruleForm.commission_mode === 'percentage'
                    ? setRuleForm({ ...ruleForm, percentage_rate: Number(e.target.value) })
                    : setRuleForm({ ...ruleForm, fixed_amount_bdt: Number(e.target.value) })
                }
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Minimum Commission (BDT)</label>
              <input
                type="number"
                min={0}
                value={ruleForm.min_commission_bdt}
                onChange={(e) => setRuleForm({ ...ruleForm, min_commission_bdt: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Maximum Cap (BDT, blank = none)</label>
              <input
                type="number"
                min={0}
                value={ruleForm.max_commission_bdt}
                onChange={(e) => setRuleForm({ ...ruleForm, max_commission_bdt: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Priority (Higher wins)</label>
              <input
                type="number"
                min={1}
                value={ruleForm.priority}
                onChange={(e) => setRuleForm({ ...ruleForm, priority: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div className="flex items-center gap-2 pt-5">
              <input
                type="checkbox"
                checked={ruleForm.is_active}
                onChange={(e) => setRuleForm({ ...ruleForm, is_active: e.target.checked })}
              />
              <span className="text-slate-200">Rule Active</span>
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Effective From</label>
              <input
                type="datetime-local"
                value={ruleForm.effective_from}
                onChange={(e) => setRuleForm({ ...ruleForm, effective_from: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-300 mb-1">Effective Until</label>
              <input
                type="datetime-local"
                value={ruleForm.effective_until}
                onChange={(e) => setRuleForm({ ...ruleForm, effective_until: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
          </div>
          <div>
            <label className="block text-[11px] text-slate-300 mb-1">Change Reason / Version Note</label>
            <input
              value={ruleForm.change_reason}
              onChange={(e) => setRuleForm({ ...ruleForm, change_reason: e.target.value })}
              placeholder="Explain why this rule version was created or modified..."
              className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setRuleModalOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" isLoading={savingRule}>Save Rule</Button>
          </div>
        </form>
      </Modal>

      {/* Version History Modal */}
      <Modal
        isOpen={versionsModal.open}
        onClose={() => setVersionsModal({ open: false, ruleName: '', versions: [] })}
        title={`Version History — ${versionsModal.ruleName}`}
        maxWidth="xl"
      >
        <div className="p-6 space-y-3 max-h-[70vh] overflow-y-auto text-xs">
          {versionsModal.versions.map((v) => (
            <div key={v.id} className="p-3 rounded-lg bg-navy-950 border border-navy-800 space-y-1">
              <div className="flex justify-between font-semibold text-emerald-400">
                <span>Version {v.version}</span>
                <span className="text-slate-400">{new Date(v.created_at).toLocaleString()}</span>
              </div>
              <div className="text-slate-300">{v.change_reason || 'Snapshot saved'}</div>
              <pre className="text-[10px] text-slate-400 bg-navy-900 p-2 rounded overflow-x-auto">
                {JSON.stringify(v.snapshot, null, 2)}
              </pre>
            </div>
          ))}
        </div>
      </Modal>

      {/* Commission Simulator Modal */}
      <Modal isOpen={previewOpen} onClose={() => setPreviewOpen(false)} title="Commission Rule Simulator" maxWidth="md">
        <form onSubmit={handleRunPreview} className="p-6 space-y-3 text-xs">
          <div>
            <label className="block text-slate-300 mb-1">Booking Base Amount (BDT)</label>
            <input
              type="number"
              value={previewForm.base_amount_bdt}
              onChange={(e) => setPreviewForm({ ...previewForm, base_amount_bdt: Number(e.target.value) })}
              className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            />
          </div>
          <div>
            <label className="block text-slate-300 mb-1">Service Type</label>
            <select
              value={previewForm.service_type}
              onChange={(e) => setPreviewForm({ ...previewForm, service_type: e.target.value })}
              className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            >
              {SERVICE_OPTIONS.filter(Boolean).map((sv) => (
                <option key={sv} value={sv}>{sv.toUpperCase()}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-slate-300 mb-1">Agency (Optional)</label>
            <select
              value={previewForm.agency_id}
              onChange={(e) => setPreviewForm({ ...previewForm, agency_id: e.target.value })}
              className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            >
              <option value="">Any Agency</option>
              {agencies.map((a) => (
                <option key={a.id} value={a.id}>{a.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-slate-300 mb-1">Destination (Optional)</label>
            <input
              value={previewForm.destination}
              onChange={(e) => setPreviewForm({ ...previewForm, destination: e.target.value })}
              className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            />
          </div>
          {previewResult && (
            <div className="p-3 rounded-lg bg-emerald-950/40 border border-emerald-500/30 space-y-1">
              <div className="font-bold text-emerald-300">
                Computed Commission: ৳{String(previewResult.commission_bdt)} ({String(previewResult.effective_rate)}%)
              </div>
              <div className="text-slate-300">
                Matched Rule: {String(previewResult.applied_rule_name)} (v{String(previewResult.applied_rule_version)}, scope: {String(previewResult.rule_scope)})
              </div>
            </div>
          )}
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setPreviewOpen(false)}>Close</Button>
            <Button type="submit" variant="primary">Calculate</Button>
          </div>
        </form>
      </Modal>

      {/* Batch Detail Modal */}
      <Modal
        isOpen={Boolean(selectedBatch)}
        onClose={() => setSelectedBatch(null)}
        title={`Payout Batch ${selectedBatch?.id.slice(0, 12) || ''}`}
        subtitle={`Status: ${selectedBatch?.status} • Total: ৳${selectedBatch?.total_bdt}`}
        maxWidth="2xl"
      >
        <div className="p-6 space-y-3 max-h-[70vh] overflow-y-auto text-xs">
          {(selectedBatch?.payouts || []).map((p) => (
            <div key={p.id} className="flex justify-between items-center p-3 rounded-lg bg-navy-950 border border-navy-800">
              <div>
                <div className="font-semibold text-slate-100">{p.agency_name || p.agency_id}</div>
                <div className="text-[11px] text-slate-400">Ref: {p.reference || p.id.slice(0, 8)}</div>
              </div>
              <div className="text-right">
                <div className="font-mono font-bold text-emerald-400">৳{p.amount_bdt}</div>
                <Badge variant={p.status === 'paid' ? 'emerald' : 'amber'} size="sm">{p.status}</Badge>
              </div>
            </div>
          ))}
        </div>
      </Modal>
    </div>
  );
};
