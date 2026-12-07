import React, { useCallback, useEffect, useState } from 'react';
import {
  FileSpreadsheet,
  Download,
  Play,
  Mail,
  Plus,
  Trash2,
  Clock,
  Table as TableIcon,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';

const DATASETS = [
  { id: 'bookings', label: 'Bookings' },
  { id: 'revenue_pnl', label: 'Revenue & P&L' },
  { id: 'financial_statements', label: 'Financial Statements' },
  { id: 'agencies', label: 'Agency Ranking' },
  { id: 'destinations', label: 'Destination Demand' },
  { id: 'marketing', label: 'Marketing & Coupon ROI' },
  { id: 'customers', label: 'Customer LTV / Churn / CAC' },
  { id: 'payments', label: 'Payments' },
  { id: 'fraud', label: 'Fraud Cases' },
  { id: 'support', label: 'Support Tickets' },
  { id: 'reviews', label: 'Reviews' },
];

export const ReportsView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();
  const canExport = hasPermission('reports.export');

  const [dataset, setDataset] = useState('bookings');
  const [reportName, setReportName] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [limit, setLimit] = useState(100);
  const [builtReport, setBuiltReport] = useState<any | null>(null);
  const [building, setBuilding] = useState(false);

  const [schedules, setSchedules] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [schedForm, setSchedForm] = useState({
    name: '',
    report_type: 'revenue_pnl',
    export_format: 'pdf',
    frequency: 'weekly',
    recipients: 'finance@shopnojatra.com',
  });

  const loadMeta = useCallback(async () => {
    try {
      const [sRes, hRes] = await Promise.all([
        adminService.listReportSchedules(),
        adminService.listReportExportHistory(),
      ]);
      setSchedules(sRes || []);
      setHistory(hRes || []);
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load schedules/history' });
    }
  }, [addToast]);

  useEffect(() => {
    loadMeta();
  }, [loadMeta]);

  const handleBuild = async () => {
    setBuilding(true);
    try {
      const res = await adminService.buildCustomReport({
        dataset,
        name: reportName.trim() || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        limit,
      });
      setBuiltReport(res);
      addToast({ type: 'success', title: `Report built (${res?.row_count ?? 0} rows)` });
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to build report' });
    } finally {
      setBuilding(false);
    }
  };

  const handleExport = async (exportFormat: 'csv' | 'excel' | 'pdf') => {
    try {
      const filename = await adminService.downloadCustomReport({
        dataset,
        name: reportName.trim() || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        limit,
        export_format: exportFormat,
      });
      addToast({ type: 'success', title: `Downloaded ${filename}` });
      await loadMeta();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Export failed' });
    }
  };

  const handleCreateSchedule = async () => {
    if (!schedForm.name.trim()) return;
    try {
      const recipients = schedForm.recipients
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      await adminService.createReportSchedule({
        name: schedForm.name.trim(),
        report_type: schedForm.report_type,
        export_format: schedForm.export_format,
        frequency: schedForm.frequency,
        recipients,
      });
      setSchedForm((f) => ({ ...f, name: '' }));
      addToast({ type: 'success', title: 'Scheduled email report created' });
      await loadMeta();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to create schedule' });
    }
  };

  const handleRunNow = async (id: string) => {
    try {
      await adminService.runReportScheduleNow(id);
      addToast({ type: 'success', title: 'Scheduled report emailed immediately' });
      await loadMeta();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Execution failed' });
    }
  };

  const handleDeleteSchedule = async (id: string) => {
    try {
      await adminService.deleteReportSchedule(id);
      addToast({ type: 'success', title: 'Schedule deleted' });
      await loadMeta();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Delete failed' });
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-slate-100 flex items-center gap-2">
          <FileSpreadsheet className="w-5 h-5 text-emerald-400" /> Custom Report Builder & Scheduled Exports
        </h2>
        <p className="text-xs text-slate-400">
          Build ad-hoc reports across 11 datasets, export CSV / Excel (.xlsx) / PDF, and manage Celery scheduled email dispatches
        </p>
      </div>

      {/* Custom Report Builder */}
      <Card className="p-4 space-y-4">
        <h3 className="text-sm font-bold text-slate-100">Custom Report Builder</h3>
        <div className="grid grid-cols-1 md:grid-cols-5 gap-3 text-xs">
          <select
            value={dataset}
            onChange={(e) => setDataset(e.target.value)}
            className="p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          >
            {DATASETS.map((ds) => (
              <option key={ds.id} value={ds.id}>
                Dataset: {ds.label}
              </option>
            ))}
          </select>
          <input
            value={reportName}
            onChange={(e) => setReportName(e.target.value)}
            placeholder="Custom Report Title (optional)"
            className="p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
          <input
            type="number"
            min={1}
            max={2000}
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value) || 100)}
            className="p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-100 font-mono"
            placeholder="Max Rows"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="primary" disabled={building} onClick={handleBuild}>
            <TableIcon className="w-3.5 h-3.5 mr-1.5" /> {building ? 'Building...' : 'Build Preview'}
          </Button>
          {canExport && (
            <>
              <Button size="sm" variant="outline" onClick={() => handleExport('csv')}>
                <Download className="w-3.5 h-3.5 mr-1.5" /> Download CSV
              </Button>
              <Button size="sm" variant="outline" onClick={() => handleExport('excel')}>
                <Download className="w-3.5 h-3.5 mr-1.5" /> Download Excel (.xlsx)
              </Button>
              <Button size="sm" variant="outline" onClick={() => handleExport('pdf')}>
                <Download className="w-3.5 h-3.5 mr-1.5" /> Download PDF
              </Button>
            </>
          )}
        </div>

        {builtReport && (
          <div className="space-y-3 pt-2 border-t border-navy-800">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-bold text-slate-100">
                {builtReport.title} ({builtReport.row_count} rows)
              </span>
              <div className="flex flex-wrap gap-2">
                {Object.entries(builtReport.summary || {}).slice(0, 4).map(([k, v]) => (
                  <Badge key={k} variant="blue" size="sm">
                    {k}: {String(v)}
                  </Badge>
                ))}
              </div>
            </div>
            <div className="overflow-x-auto max-h-80">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-400 border-b border-navy-800 sticky top-0 bg-navy-900">
                  <tr>
                    {(builtReport.columns || []).map((col: string) => (
                      <th key={col} className="py-2 px-2 font-mono">
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800">
                  {(builtReport.rows || []).slice(0, 50).map((row: any, rIdx: number) => (
                    <tr key={rIdx} className="hover:bg-navy-950 text-slate-200">
                      {(builtReport.columns || []).map((col: string) => (
                        <td key={col} className="py-2 px-2 truncate max-w-[200px]">
                          {String(row[col] ?? '')}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Card>

      {/* Scheduled Email Reports */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="p-4 space-y-4">
          <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <Mail className="w-4 h-4 text-blue-400" /> Celery Scheduled Email Reports
          </h3>
          {canExport && (
            <div className="p-3 rounded-lg bg-navy-950 border border-navy-800 space-y-2.5 text-xs">
              <input
                value={schedForm.name}
                onChange={(e) => setSchedForm((f) => ({ ...f, name: e.target.value }))}
                placeholder="Schedule Name (e.g. Weekly Executive P&L)"
                className="w-full p-2 rounded bg-navy-900 border border-navy-800 text-slate-100"
              />
              <div className="grid grid-cols-3 gap-2">
                <select
                  value={schedForm.report_type}
                  onChange={(e) => setSchedForm((f) => ({ ...f, report_type: e.target.value }))}
                  className="p-2 rounded bg-navy-900 border border-navy-800 text-slate-200"
                >
                  {DATASETS.map((ds) => (
                    <option key={ds.id} value={ds.id}>
                      {ds.label}
                    </option>
                  ))}
                </select>
                <select
                  value={schedForm.export_format}
                  onChange={(e) => setSchedForm((f) => ({ ...f, export_format: e.target.value }))}
                  className="p-2 rounded bg-navy-900 border border-navy-800 text-slate-200"
                >
                  <option value="csv">CSV</option>
                  <option value="excel">Excel (.xlsx)</option>
                  <option value="pdf">PDF</option>
                </select>
                <select
                  value={schedForm.frequency}
                  onChange={(e) => setSchedForm((f) => ({ ...f, frequency: e.target.value }))}
                  className="p-2 rounded bg-navy-900 border border-navy-800 text-slate-200"
                >
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </select>
              </div>
              <div className="flex gap-2">
                <input
                  value={schedForm.recipients}
                  onChange={(e) => setSchedForm((f) => ({ ...f, recipients: e.target.value }))}
                  placeholder="Comma-separated recipient emails"
                  className="flex-1 p-2 rounded bg-navy-900 border border-navy-800 text-slate-100"
                />
                <Button size="sm" variant="primary" onClick={handleCreateSchedule}>
                  <Plus className="w-3.5 h-3.5 mr-1" /> Schedule
                </Button>
              </div>
            </div>
          )}

          <div className="space-y-2 max-h-64 overflow-y-auto">
            {schedules.map((s) => (
              <div key={s.id} className="p-3 rounded-lg bg-navy-950 border border-navy-800 flex items-center justify-between gap-2 text-xs">
                <div>
                  <p className="font-semibold text-slate-100">{s.name}</p>
                  <p className="text-slate-400">
                    {s.report_type} • {s.export_format.toUpperCase()} • {s.frequency} • {(s.recipients || []).join(', ')}
                  </p>
                </div>
                {canExport && (
                  <div className="flex gap-1.5">
                    <Button size="sm" variant="outline" onClick={() => handleRunNow(s.id)} title="Send Now">
                      <Play className="w-3 h-3" />
                    </Button>
                    <Button size="sm" variant="danger" onClick={() => handleDeleteSchedule(s.id)} title="Delete">
                      <Trash2 className="w-3 h-3" />
                    </Button>
                  </div>
                )}
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-4 space-y-3">
          <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
            <Clock className="w-4 h-4 text-emerald-400" /> Recent Export Audit Trail
          </h3>
          <div className="space-y-2 max-h-80 overflow-y-auto">
            {history.map((h) => (
              <div key={h.id} className="p-3 rounded-lg bg-navy-950 border border-navy-800 flex items-center justify-between text-xs">
                <div>
                  <p className="font-semibold text-slate-200">{h.report_name}</p>
                  <p className="text-slate-400">
                    {h.row_count} rows • {h.created_at ? new Date(h.created_at).toLocaleString() : ''}
                  </p>
                </div>
                <Badge variant="emerald" size="sm">
                  {String(h.export_format).toUpperCase()}
                </Badge>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
};
