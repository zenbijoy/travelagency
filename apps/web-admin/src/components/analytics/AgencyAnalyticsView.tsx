import React, { useCallback, useEffect, useState } from 'react';
import {
  BarChart3,
  TrendingUp,
  Users,
  Building2,
  MapPin,
  Download,
  RefreshCw,
  Repeat,
  UserPlus,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import type {
  AgencyAnalyticsSummary,
  AgencyAnalyticsTop,
  AgencyAnalyticsRetention,
  AgencyAnalyticsComparison,
  AgencyAnalyticsGranularity,
} from '@shopnojatra/api-client';

type Dataset = 'summary' | 'top_destinations' | 'top_items' | 'retention' | 'agencies';

export const AgencyAnalyticsView: React.FC = () => {
  const { addToast } = useToast();
  const [granularity, setGranularity] = useState<AgencyAnalyticsGranularity>('daily');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [agencyId, setAgencyId] = useState('');
  const [summary, setSummary] = useState<AgencyAnalyticsSummary | null>(null);
  const [top, setTop] = useState<AgencyAnalyticsTop | null>(null);
  const [retention, setRetention] = useState<AgencyAnalyticsRetention | null>(null);
  const [comparison, setComparison] = useState<AgencyAnalyticsComparison | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState<Dataset | null>(null);

  const params = {
    granularity,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
    agency_id: agencyId || undefined,
  };

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [s, t, r, c] = await Promise.all([
        adminService.getAgencyAnalyticsSummary(params),
        adminService.getAgencyAnalyticsTop({ date_from: params.date_from, date_to: params.date_to, agency_id: params.agency_id }),
        adminService.getAgencyAnalyticsRetention({ date_from: params.date_from, date_to: params.date_to, agency_id: params.agency_id }),
        adminService.getAgencyAnalyticsAgencies({ date_from: params.date_from, date_to: params.date_to, agency_id: params.agency_id }),
      ]);
      setSummary(s);
      setTop(t);
      setRetention(r);
      setComparison(c);
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load agency analytics' });
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [granularity, dateFrom, dateTo, agencyId, addToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleExport = async (dataset: Dataset) => {
    setExporting(dataset);
    try {
      const filename = await adminService.downloadAgencyAnalyticsCsv({
        dataset,
        granularity,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        agency_id: agencyId || undefined,
      });
      addToast({ type: 'success', title: `Downloaded ${filename}` });
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'CSV export failed' });
    } finally {
      setExporting(null);
    }
  };

  const series = summary?.series || [];
  const maxRevenue = Math.max(0, ...series.map((p) => p.revenue_bdt || 0));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Agency Analytics</h2>
          <p className="text-xs text-slate-400">
            Sales, top sellers, customer retention and agency comparison — computed live from bookings and commissions.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            aria-label="Time granularity"
            value={granularity}
            onChange={(e) => setGranularity(e.target.value as AgencyAnalyticsGranularity)}
            className="px-2.5 py-1.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          >
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
          </select>
          <input
            type="date"
            aria-label="From date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          />
          <input
            type="date"
            aria-label="To date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          />
          <input
            type="text"
            aria-label="Filter by agency ID"
            placeholder="Agency ID (optional)"
            value={agencyId}
            onChange={(e) => setAgencyId(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          />
          <Button size="sm" variant="outline" onClick={loadAll}>
            <RefreshCw className="w-3.5 h-3.5 mr-1" /> Apply
          </Button>
          <Button size="sm" disabled={exporting !== null} onClick={() => handleExport('summary')}>
            <Download className="w-3.5 h-3.5 mr-1" /> {exporting === 'summary' ? 'Exporting…' : 'Export CSV'}
          </Button>
        </div>
      </div>

      {loading && !summary ? (
        <Card className="p-8 text-center text-xs text-slate-400">Loading agency analytics…</Card>
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <Card className="p-3.5">
              <p className="text-[11px] text-slate-400">Bookings</p>
              <p className="text-lg font-bold text-slate-100">{summary?.total_bookings ?? 0}</p>
            </Card>
            <Card className="p-3.5">
              <p className="text-[11px] text-slate-400">Gross Revenue</p>
              <p className="text-lg font-bold text-slate-100">৳{Number(summary?.gross_revenue_bdt || 0).toLocaleString()}</p>
            </Card>
            <Card className="p-3.5">
              <p className="text-[11px] text-slate-400">Commission</p>
              <p className="text-lg font-bold text-amber-400">৳{Number(summary?.total_commission_bdt || 0).toLocaleString()}</p>
            </Card>
            <Card className="p-3.5">
              <p className="text-[11px] text-slate-400">Net Revenue</p>
              <p className="text-lg font-bold text-emerald-400">৳{Number(summary?.net_revenue_bdt || 0).toLocaleString()}</p>
            </Card>
            <Card className="p-3.5">
              <p className="text-[11px] text-slate-400">Avg. Booking Value</p>
              <p className="text-lg font-bold text-blue-400">৳{Number(summary?.average_booking_value_bdt || 0).toLocaleString()}</p>
            </Card>
          </div>

          <Card className="p-4 space-y-3">
            <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
              <TrendingUp className="w-4 h-4" /> Revenue over time ({granularity})
            </h3>
            {series.length === 0 ? (
              <p className="text-xs text-slate-400">No bookings in this range yet.</p>
            ) : (
              <div className="space-y-1.5" role="img" aria-label={`Revenue chart with ${series.length} periods`}>
                {series.map((pt) => (
                  <div key={pt.period} className="flex items-center gap-2 text-xs">
                    <span className="w-24 shrink-0 text-slate-400">{pt.period}</span>
                    <div className="flex-1 h-4 rounded bg-navy-950 overflow-hidden">
                      <div
                        className="h-full bg-emerald-600"
                        style={{ width: `${maxRevenue > 0 ? Math.max(2, (pt.revenue_bdt / maxRevenue) * 100) : 0}%` }}
                      />
                    </div>
                    <span className="w-28 shrink-0 text-right text-slate-200">৳{Number(pt.revenue_bdt).toLocaleString()}</span>
                    <span className="w-20 shrink-0 text-right text-slate-400">{pt.bookings} bookings</span>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Card className="p-4">
              <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                <MapPin className="w-4 h-4" /> Top destinations
              </h3>
              <ol className="mt-3 space-y-2">
                {(top?.top_destinations || []).map((item, i) => (
                  <li key={item.name} className="flex items-center justify-between gap-2 text-xs">
                    <span className="text-slate-200">{i + 1}. {item.name}</span>
                    <span className="text-slate-400">{item.bookings} bookings · ৳{Number(item.revenue_bdt).toLocaleString()}</span>
                  </li>
                ))}
                {(top?.top_destinations || []).length === 0 && <li className="text-xs text-slate-400">No data in this range.</li>}
              </ol>
            </Card>
            <Card className="p-4">
              <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                <BarChart3 className="w-4 h-4" /> Top packages &amp; items
              </h3>
              <ol className="mt-3 space-y-2">
                {(top?.top_items || []).map((item, i) => (
                  <li key={item.name} className="flex items-center justify-between gap-2 text-xs">
                    <span className="text-slate-200">{i + 1}. {item.name}</span>
                    <span className="text-slate-400">{item.bookings} × · ৳{Number(item.revenue_bdt).toLocaleString()}</span>
                  </li>
                ))}
                {(top?.top_items || []).length === 0 && <li className="text-xs text-slate-400">No data in this range.</li>}
              </ol>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button size="sm" variant="outline" disabled={exporting !== null} onClick={() => handleExport('top_destinations')}>
                  <Download className="w-3.5 h-3.5 mr-1" /> Destinations CSV
                </Button>
                <Button size="sm" variant="outline" disabled={exporting !== null} onClick={() => handleExport('top_items')}>
                  <Download className="w-3.5 h-3.5 mr-1" /> Items CSV
                </Button>
              </div>
            </Card>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <Card className="p-3.5">
              <p className="text-[11px] text-slate-400 flex items-center gap-1"><UserPlus className="w-3.5 h-3.5" /> New customers</p>
              <p className="text-lg font-bold text-slate-100">{retention?.new_customers ?? 0} <span className="text-xs font-normal text-slate-400">({retention?.new_customer_share_pct ?? 0}%)</span></p>
            </Card>
            <Card className="p-3.5">
              <p className="text-[11px] text-slate-400 flex items-center gap-1"><Users className="w-3.5 h-3.5" /> Returning customers</p>
              <p className="text-lg font-bold text-slate-100">{retention?.returning_customers ?? 0} <span className="text-xs font-normal text-slate-400">({retention?.returning_customer_share_pct ?? 0}%)</span></p>
            </Card>
            <Card className="p-3.5">
              <p className="text-[11px] text-slate-400 flex items-center gap-1"><Repeat className="w-3.5 h-3.5" /> Repeat-booking rate</p>
              <p className="text-lg font-bold text-emerald-400">{retention?.repeat_booking_rate_pct ?? 0}%</p>
              <p className="text-[11px] text-slate-400">{retention?.repeat_customers_in_range ?? 0} of {retention?.total_customers ?? 0} customers booked more than once</p>
            </Card>
          </div>

          <Card className="p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-bold text-slate-100 flex items-center gap-2">
                <Building2 className="w-4 h-4" /> Agency comparison
                {comparison?.best_performer && (
                  <Badge variant="emerald">Best: {comparison.best_performer.agency_name}</Badge>
                )}
              </h3>
              <Button size="sm" variant="outline" disabled={exporting !== null} onClick={() => handleExport('agencies')}>
                <Download className="w-3.5 h-3.5 mr-1" /> Agencies CSV
              </Button>
            </div>
            {(comparison?.agencies || []).length === 0 ? (
              <p className="mt-3 text-xs text-slate-400">No agency bookings in this range.</p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-slate-400 border-b border-navy-800">
                      <th scope="col" className="py-2 pr-2">#</th>
                      <th scope="col" className="py-2 pr-2">Agency</th>
                      <th scope="col" className="py-2 pr-2 text-right">Bookings</th>
                      <th scope="col" className="py-2 pr-2 text-right">Revenue</th>
                      <th scope="col" className="py-2 pr-2 text-right">Commission</th>
                      <th scope="col" className="py-2 pr-2 text-right">Customers</th>
                      <th scope="col" className="py-2 text-right">Repeat</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparison!.agencies.map((a) => (
                      <tr key={a.agency_id || a.agency_name} className="border-b border-navy-900 text-slate-200">
                        <td className="py-2 pr-2">{a.rank}</td>
                        <td className="py-2 pr-2 font-medium">{a.agency_name}</td>
                        <td className="py-2 pr-2 text-right">{a.bookings}</td>
                        <td className="py-2 pr-2 text-right">৳{Number(a.revenue_bdt).toLocaleString()}</td>
                        <td className="py-2 pr-2 text-right">৳{Number(a.commission_bdt).toLocaleString()}</td>
                        <td className="py-2 pr-2 text-right">{a.unique_customers}</td>
                        <td className="py-2 text-right">{a.repeat_customers}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
};
