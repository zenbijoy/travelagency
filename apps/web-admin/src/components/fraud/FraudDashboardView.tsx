import React, { useCallback, useEffect, useState } from 'react';
import {
  ShieldAlert,
  AlertTriangle,
  CheckCircle2,
  PauseCircle,
  XCircle,
  Ban,
  UserX,
  ArrowUpRight,
  Sliders,
  Plus,
  RefreshCw,
  Save,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';

function riskBadge(level: string): 'rose' | 'amber' | 'blue' | 'emerald' | 'slate' {
  switch (level) {
    case 'critical':
      return 'rose';
    case 'high':
      return 'amber';
    case 'medium':
      return 'blue';
    case 'low':
      return 'emerald';
    default:
      return 'slate';
  }
}

export const FraudDashboardView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();
  const canManage = hasPermission('fraud.manage');

  const [activeTab, setActiveTab] = useState<'alerts' | 'queue' | 'rules'>('queue');
  const [alertsData, setAlertsData] = useState<any>(null);
  const [cases, setCases] = useState<any[]>([]);
  const [selectedCase, setSelectedCase] = useState<any | null>(null);
  const [rules, setRules] = useState<any[]>([]);
  const [caseNotes, setCaseNotes] = useState('');
  const [loading, setLoading] = useState(true);
  const [savingRules, setSavingRules] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [alertsRes, casesRes, rulesRes] = await Promise.all([
        adminService.getFraudAlerts(),
        adminService.listFraudCases(),
        adminService.listFraudRules(),
      ]);
      setAlertsData(alertsRes || null);
      const caseItems = casesRes?.items || [];
      setCases(caseItems);
      setRules(rulesRes || []);
      if (selectedCase) {
        const refreshed = caseItems.find((c: any) => c.id === selectedCase.id);
        if (refreshed) setSelectedCase(refreshed);
      } else if (caseItems.length > 0) {
        setSelectedCase(caseItems[0]);
      }
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load fraud data' });
    } finally {
      setLoading(false);
    }
  }, [selectedCase?.id, addToast]);

  useEffect(() => {
    loadAll();
  }, []);

  const handleCaseAction = async (
    action: 'hold' | 'approve' | 'reject' | 'block-payment' | 'suspend-account' | 'escalate'
  ) => {
    if (!selectedCase) return;
    try {
      const updated = await adminService.fraudCaseAction(selectedCase.id, action, caseNotes.trim() || undefined);
      setSelectedCase(updated);
      setCaseNotes('');
      addToast({ type: 'success', title: `Fraud case ${action} executed` });
      await loadAll();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || `Action ${action} failed` });
    }
  };

  const handleRuleChange = (idx: number, field: string, value: unknown) => {
    setRules((prev) => prev.map((r, i) => (i === idx ? { ...r, [field]: value } : r)));
  };

  const handleAddRule = () => {
    setRules((prev) => [
      ...prev,
      {
        code: `CUSTOM_RULE_${prev.length + 1}`,
        name: 'New Custom Fraud Rule',
        category: 'booking',
        description: 'Custom anomaly detection threshold',
        condition_config: { threshold: 100000 },
        weight: 20,
        severity: 'high',
        action_on_trigger: 'on_hold',
        is_active: true,
      },
    ]);
  };

  const handleSaveRules = async () => {
    setSavingRules(true);
    try {
      const saved = await adminService.saveFraudRules(rules);
      setRules(saved);
      addToast({ type: 'success', title: 'Fraud rules saved successfully' });
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to save rules' });
    } finally {
      setSavingRules(false);
    }
  };

  const summary = alertsData?.summary || {};
  const breakdown = selectedCase?.score_breakdown || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100 flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 text-rose-400" /> Fraud Risk Engine & Manual Review Queue
          </h2>
          <p className="text-xs text-slate-400">
            0-100 Risk Scoring across Booking, Payment & Account/Agency vectors • High-risk bookings route to On Hold automatically
          </p>
        </div>
        <Button size="sm" variant="outline" onClick={loadAll}>
          <RefreshCw className="w-3.5 h-3.5 mr-1.5" /> Refresh
        </Button>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <Card className="p-3">
          <p className="text-[11px] text-slate-400">On-Hold Manual Queue</p>
          <p className="text-lg font-bold text-amber-400">{summary.on_hold_queue ?? 0}</p>
        </Card>
        <Card className="p-3">
          <p className="text-[11px] text-slate-400">Open Cases</p>
          <p className="text-lg font-bold text-slate-100">{summary.open_cases ?? 0}</p>
        </Card>
        <Card className="p-3">
          <p className="text-[11px] text-slate-400">Critical Alerts</p>
          <p className="text-lg font-bold text-rose-400">{summary.critical_alerts ?? 0}</p>
        </Card>
        <Card className="p-3">
          <p className="text-[11px] text-slate-400">Flagged Detection Logs</p>
          <p className="text-lg font-bold text-blue-400">{summary.flagged_logs ?? 0}</p>
        </Card>
        <Card className="p-3">
          <p className="text-[11px] text-slate-400">Suspicious Activities</p>
          <p className="text-lg font-bold text-purple-400">{summary.suspicious_activities ?? 0}</p>
        </Card>
      </div>

      {/* Sub-Tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'queue', label: 'Manual Review Queue & Investigation' },
          { id: 'alerts', label: 'Live Fraud Alerts & Logs' },
          { id: 'rules', label: 'Fraud Rule Builder' },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setActiveTab(t.id as any)}
            className={`px-3.5 py-2 rounded-lg text-xs font-semibold transition-colors ${
              activeTab === t.id
                ? 'bg-emerald-600 text-white'
                : 'bg-navy-900 border border-navy-800 text-slate-400 hover:text-slate-200'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* TAB 1: Manual Review Queue & Case Investigation */}
      {activeTab === 'queue' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <Card className="lg:col-span-5 p-3 space-y-2 max-h-[600px] overflow-y-auto">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-400 px-1">
              Cases Queue ({cases.length})
            </p>
            {loading && cases.length === 0 ? (
              <p className="text-xs text-slate-400 p-4 text-center">Loading fraud cases...</p>
            ) : cases.length === 0 ? (
              <p className="text-xs text-slate-400 p-4 text-center">No fraud cases recorded yet.</p>
            ) : (
              cases.map((c) => (
                <button
                  key={c.id}
                  onClick={() => setSelectedCase(c)}
                  className={`w-full text-left p-3 rounded-lg border space-y-1.5 ${
                    selectedCase?.id === c.id
                      ? 'bg-rose-500/10 border-rose-500/40'
                      : 'bg-navy-950/70 border-navy-800 hover:border-navy-700'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold text-slate-100">{c.case_number}</span>
                    <div className="flex items-center gap-1.5">
                      <Badge variant={riskBadge(c.risk_level)} size="sm">
                        {c.risk_score}/100 ({c.risk_level.toUpperCase()})
                      </Badge>
                    </div>
                  </div>
                  <p className="text-xs text-slate-300 truncate">{c.summary}</p>
                  <div className="flex items-center justify-between text-[11px] text-slate-400">
                    <span className="uppercase">{c.entity_type}</span>
                    <span className="uppercase font-semibold text-amber-300">{c.status.replace(/_/g, ' ')}</span>
                  </div>
                </button>
              ))
            )}
          </Card>

          <Card className="lg:col-span-7 p-4 space-y-4">
            {!selectedCase ? (
              <p className="text-xs text-slate-400 text-center py-12">Select a fraud case to investigate.</p>
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-navy-800 pb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-base font-bold text-slate-100 font-mono">{selectedCase.case_number}</h3>
                      <Badge variant={riskBadge(selectedCase.risk_level)} size="sm">
                        {selectedCase.risk_level.toUpperCase()} ({selectedCase.risk_score}/100)
                      </Badge>
                      <Badge variant="amber" size="sm">
                        {selectedCase.status.replace(/_/g, ' ').toUpperCase()}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-400 mt-1">{selectedCase.summary}</p>
                  </div>
                </div>

                {/* Risk Score Breakdown */}
                <div className="space-y-2.5">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Risk Score Breakdown (0-100)
                  </p>
                  {[
                    { label: 'Booking Risk', value: breakdown.booking_risk ?? 0, color: 'bg-amber-400' },
                    { label: 'Payment Risk', value: breakdown.payment_risk ?? 0, color: 'bg-rose-400' },
                    { label: 'Account / Agency Risk', value: breakdown.account_agency_risk ?? 0, color: 'bg-purple-400' },
                  ].map((bar) => (
                    <div key={bar.label} className="space-y-1 text-xs">
                      <div className="flex justify-between text-slate-300">
                        <span>{bar.label}</span>
                        <span className="font-mono">{Number(bar.value).toFixed(1)} pts</span>
                      </div>
                      <div className="h-2 bg-navy-950 rounded-full overflow-hidden">
                        <div
                          className={`h-full ${bar.color}`}
                          style={{ width: `${Math.min(100, Number(bar.value) * 2)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>

                {/* Triggered Indicators */}
                <div className="space-y-2">
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Triggered Signals</p>
                  <div className="space-y-1.5 max-h-40 overflow-y-auto">
                    {(breakdown.triggered_rules || []).length === 0 ? (
                      <p className="text-xs text-slate-500">No individual rule breakdown recorded.</p>
                    ) : (
                      (breakdown.triggered_rules || []).map((ind: any, idx: number) => (
                        <div
                          key={idx}
                          className="p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-xs flex items-center justify-between gap-2"
                        >
                          <div>
                            <p className="font-semibold text-slate-200">{ind.name || ind.code}</p>
                            <p className="text-slate-400">{ind.reason}</p>
                          </div>
                          <Badge variant={riskBadge(ind.severity)} size="sm">
                            +{ind.weight} pts
                          </Badge>
                        </div>
                      ))
                    )}
                  </div>
                </div>

                {/* Investigation Decision Actions */}
                {canManage && (
                  <div className="space-y-3 pt-3 border-t border-navy-800">
                    <textarea
                      rows={2}
                      value={caseNotes}
                      onChange={(e) => setCaseNotes(e.target.value)}
                      placeholder="Analyst investigation notes / justification..."
                      className="w-full p-2.5 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
                    />
                    <div className="flex flex-wrap gap-2">
                      <Button size="sm" variant="outline" onClick={() => handleCaseAction('hold')}>
                        <PauseCircle className="w-3.5 h-3.5 mr-1" /> Hold
                      </Button>
                      <Button size="sm" variant="primary" onClick={() => handleCaseAction('approve')}>
                        <CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Approve
                      </Button>
                      <Button size="sm" variant="danger" onClick={() => handleCaseAction('reject')}>
                        <XCircle className="w-3.5 h-3.5 mr-1" /> Reject
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => handleCaseAction('block-payment')}>
                        <Ban className="w-3.5 h-3.5 mr-1" /> Block Payment
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => handleCaseAction('suspend-account')}>
                        <UserX className="w-3.5 h-3.5 mr-1" /> Suspend Account
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => handleCaseAction('escalate')}>
                        <ArrowUpRight className="w-3.5 h-3.5 mr-1" /> Escalate
                      </Button>
                    </div>
                  </div>
                )}
              </>
            )}
          </Card>
        </div>
      )}

      {/* TAB 2: Live Fraud Alerts */}
      {activeTab === 'alerts' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card className="p-4 space-y-3">
            <h3 className="text-sm font-bold text-slate-100">Fraud Detection Logs</h3>
            <div className="space-y-2 max-h-[520px] overflow-y-auto">
              {(alertsData?.detection_logs || []).map((l: any) => (
                <div key={l.id} className="p-3 rounded-lg bg-navy-950 border border-navy-800 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-slate-200 uppercase">
                      {l.entity_type} • {String(l.entity_id).slice(0, 8)}
                    </span>
                    <Badge variant={riskBadge(l.risk_level)} size="sm">
                      Score {l.fraud_score} ({l.risk_level})
                    </Badge>
                  </div>
                  <p className="text-slate-400">
                    Action: <span className="text-slate-200">{l.action_taken}</span> • IP: {l.ip_address || 'N/A'}
                  </p>
                </div>
              ))}
            </div>
          </Card>

          <Card className="p-4 space-y-3">
            <h3 className="text-sm font-bold text-slate-100 flex items-center gap-1.5">
              <AlertTriangle className="w-4 h-4 text-amber-400" /> Suspicious Activities Feed
            </h3>
            <div className="space-y-2 max-h-[520px] overflow-y-auto">
              {(alertsData?.suspicious_activities || []).map((a: any) => (
                <div key={a.id} className="p-3 rounded-lg bg-navy-950 border border-navy-800 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-slate-200">{a.activity_type}</span>
                    <Badge variant={riskBadge(a.severity)} size="sm">
                      {a.severity.toUpperCase()} ({a.risk_score})
                    </Badge>
                  </div>
                  <p className="text-slate-400">{a.description}</p>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}

      {/* TAB 3: Fraud Rule Builder */}
      {activeTab === 'rules' && (
        <Card className="p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Sliders className="w-4 h-4 text-emerald-400" />
              <h3 className="text-sm font-bold text-slate-100">Fraud Rule Builder</h3>
            </div>
            {canManage && (
              <div className="flex gap-2">
                <Button size="sm" variant="outline" onClick={handleAddRule}>
                  <Plus className="w-3.5 h-3.5 mr-1" /> Add Rule
                </Button>
                <Button size="sm" variant="primary" disabled={savingRules} onClick={handleSaveRules}>
                  <Save className="w-3.5 h-3.5 mr-1" /> {savingRules ? 'Saving...' : 'Save Ruleset'}
                </Button>
              </div>
            )}
          </div>

          <div className="space-y-3">
            {rules.map((r, idx) => (
              <div key={r.code + idx} className="p-3 rounded-lg bg-navy-950 border border-navy-800 grid grid-cols-1 md:grid-cols-6 gap-2.5 items-center text-xs">
                <input
                  value={r.code}
                  onChange={(e) => handleRuleChange(idx, 'code', e.target.value)}
                  className="p-2 rounded bg-navy-900 border border-navy-800 text-slate-200 font-mono"
                />
                <input
                  value={r.name}
                  onChange={(e) => handleRuleChange(idx, 'name', e.target.value)}
                  className="md:col-span-2 p-2 rounded bg-navy-900 border border-navy-800 text-slate-100"
                />
                <select
                  value={r.category}
                  onChange={(e) => handleRuleChange(idx, 'category', e.target.value)}
                  className="p-2 rounded bg-navy-900 border border-navy-800 text-slate-200"
                >
                  <option value="booking">booking</option>
                  <option value="payment">payment</option>
                  <option value="account">account</option>
                  <option value="agency">agency</option>
                </select>
                <input
                  type="number"
                  value={r.weight}
                  onChange={(e) => handleRuleChange(idx, 'weight', Number(e.target.value))}
                  className="p-2 rounded bg-navy-900 border border-navy-800 text-slate-200 font-mono"
                  placeholder="Weight"
                />
                <div className="flex items-center justify-between gap-2">
                  <select
                    value={r.severity}
                    onChange={(e) => handleRuleChange(idx, 'severity', e.target.value)}
                    className="p-2 rounded bg-navy-900 border border-navy-800 text-slate-200"
                  >
                    <option value="low">low</option>
                    <option value="medium">medium</option>
                    <option value="high">high</option>
                    <option value="critical">critical</option>
                  </select>
                  <label className="flex items-center gap-1 text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={Boolean(r.is_active)}
                      onChange={(e) => handleRuleChange(idx, 'is_active', e.target.checked)}
                    />
                    Active
                  </label>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
};
