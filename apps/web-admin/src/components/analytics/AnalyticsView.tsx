import React, { useCallback, useEffect, useState } from 'react';
import {
  BarChart3,
  TrendingUp,
  Users,
  Building2,
  MapPin,
  Megaphone,
  Activity,
  FileSpreadsheet,
  Filter,
  RefreshCw,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';

const DOMAINS = [
  { id: 'revenue_pnl', label: '1. Revenue & P&L', icon: TrendingUp },
  { id: 'booking_funnel', label: '2. Booking Funnel', icon: Filter },
  { id: 'service_breakdown', label: '3. Service Breakdown', icon: BarChart3 },
  { id: 'customer_metrics', label: '4. Customer LTV/Churn/CAC', icon: Users },
  { id: 'agency_ranking', label: '5. Agency Ranking', icon: Building2 },
  { id: 'destination_demand', label: '6. Destination Demand', icon: MapPin },
  { id: 'marketing_roi', label: '7. Marketing & Coupon ROI', icon: Megaphone },
  { id: 'telemetry', label: '8. Web/App Telemetry', icon: Activity },
  { id: 'financial_statements', label: '9. Financial Statements', icon: FileSpreadsheet },
];

export const AnalyticsView: React.FC = () => {
  const { addToast } = useToast();
  const [activeDomain, setActiveDomain] = useState<string>('revenue_pnl');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [drillItem, setDrillItem] = useState<any | null>(null);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminService.getAnalyticsOverview(dateFrom || undefined, dateTo || undefined);
      setData(res || null);
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load analytics' });
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo, addToast]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  const pnl = data?.revenue_pnl || {};
  const funnel = data?.booking_funnel || {};
  const services = data?.service_breakdown?.services || [];
  const cust = data?.customer_metrics || {};
  const agencies = data?.agency_ranking?.agencies || [];
  const destinations = data?.destination_demand?.destinations || [];
  const marketing = data?.marketing_roi || {};
  const telemetry = data?.telemetry || {};
  const fin = data?.financial_statements || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Enterprise Analytics (9 Domains)</h2>
          <p className="text-xs text-slate-400">
            Real-time PostgreSQL & runtime telemetry across Revenue, Funnel, Services, LTV/CAC, Agencies, Demand, ROI, Telemetry & Statements
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          />
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          />
          <Button size="sm" variant="outline" onClick={loadAnalytics}>
            <RefreshCw className="w-3.5 h-3.5 mr-1" /> Apply
          </Button>
        </div>
      </div>

      {/* Domain Switcher */}
      <div className="flex flex-wrap gap-1.5">
        {DOMAINS.map((d) => {
          const Icon = d.icon;
          const active = activeDomain === d.id;
          return (
            <button
              key={d.id}
              onClick={() => {
                setActiveDomain(d.id);
                setDrillItem(null);
              }}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                active
                  ? 'bg-emerald-600 text-white'
                  : 'bg-navy-900 border border-navy-800 text-slate-400 hover:text-slate-200'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{d.label}</span>
            </button>
          );
        })}
      </div>

      {loading && !data ? (
        <Card className="p-8 text-center text-xs text-slate-400">Loading enterprise analytics...</Card>
      ) : (
        <>
          {/* 1. Revenue & P&L */}
          {activeDomain === 'revenue_pnl' && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
                <Card className="p-3.5">
                  <p className="text-[11px] text-slate-400">Gross Revenue</p>
                  <p className="text-lg font-bold text-slate-100">৳{Number(pnl.gross_revenue_bdt || 0).toLocaleString()}</p>
                </Card>
                <Card className="p-3.5">
                  <p className="text-[11px] text-slate-400">Net Revenue</p>
                  <p className="text-lg font-bold text-emerald-400">৳{Number(pnl.net_revenue_bdt || 0).toLocaleString()}</p>
                </Card>
                <Card className="p-3.5">
                  <p className="text-[11px] text-slate-400">Supplier Cost</p>
                  <p className="text-lg font-bold text-amber-400">৳{Number(pnl.supplier_cost_bdt || 0).toLocaleString()}</p>
                </Card>
                <Card className="p-3.5">
                  <p className="text-[11px] text-slate-400">Tax Collected</p>
                  <p className="text-lg font-bold text-blue-400">৳{Number(pnl.tax_collected_bdt || 0).toLocaleString()}</p>
                </Card>
                <Card className="p-3.5">
                  <p className="text-[11px] text-slate-400">Gross Margin</p>
                  <p className="text-lg font-bold text-emerald-300">{pnl.gross_margin_percent ?? 0}%</p>
                </Card>
              </div>
              <Card className="p-4 space-y-3">
                <h3 className="text-sm font-bold text-slate-100">Daily Revenue vs Net Trajectory</h3>
                <div className="space-y-1.5">
                  {(pnl.daily_series || []).map((pt: any) => {
                    const maxGross = Math.max(...(pnl.daily_series || []).map((x: any) => x.gross_bdt || 1), 1);
                    return (
                      <div key={pt.date} className="flex items-center gap-3 text-xs">
                        <span className="w-24 font-mono text-slate-400">{pt.date}</span>
                        <div className="flex-1 h-2.5 bg-navy-950 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-emerald-500"
                            style={{ width: `${Math.min(100, ((pt.gross_bdt || 0) / maxGross) * 100)}%` }}
                          />
                        </div>
                        <span className="w-28 text-right font-mono text-slate-200">
                          ৳{Number(pt.gross_bdt || 0).toLocaleString()}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </Card>
            </div>
          )}

          {/* 2. Booking Funnel */}
          {activeDomain === 'booking_funnel' && (
            <Card className="p-4 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-100">Conversion Funnel & Abandonment</h3>
                <div className="flex gap-2 text-xs">
                  <Badge variant="emerald">Conversion: {funnel.overall_conversion_percent ?? 0}%</Badge>
                  <Badge variant="rose">Abandonment: {funnel.booking_abandonment_percent ?? 0}%</Badge>
                </div>
              </div>
              <div className="space-y-3">
                {(funnel.steps || []).map((s: any) => (
                  <div key={s.stage} className="space-y-1 text-xs">
                    <div className="flex justify-between">
                      <span className="text-slate-200 font-medium">{s.stage}</span>
                      <span className="font-mono text-slate-400">
                        {s.count} ({s.conversion_pct}%)
                      </span>
                    </div>
                    <div className="h-3 bg-navy-950 rounded-lg overflow-hidden">
                      <div className="h-full bg-blue-500" style={{ width: `${Math.min(100, s.conversion_pct || 0)}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}

          {/* 3. Service Breakdown */}
          {activeDomain === 'service_breakdown' && (
            <Card className="p-4 space-y-3">
              <h3 className="text-sm font-bold text-slate-100">Service Vertical Breakdown (Click Row to Drill Down)</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400 border-b border-navy-800">
                    <tr>
                      <th className="py-2">Service</th>
                      <th className="py-2">Bookings</th>
                      <th className="py-2">Confirmed</th>
                      <th className="py-2">GMV (BDT)</th>
                      <th className="py-2">Avg Ticket</th>
                      <th className="py-2">Share</th>
                      <th className="py-2">Cancel %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-navy-800">
                    {services.map((s: any) => (
                      <tr
                        key={s.service_type}
                        onClick={() => setDrillItem(s)}
                        className="hover:bg-navy-950 cursor-pointer text-slate-200"
                      >
                        <td className="py-2.5 font-semibold uppercase">{s.service_type}</td>
                        <td className="py-2.5 font-mono">{s.bookings_count}</td>
                        <td className="py-2.5 font-mono text-emerald-400">{s.confirmed_count}</td>
                        <td className="py-2.5 font-mono">৳{Number(s.gmv_bdt || 0).toLocaleString()}</td>
                        <td className="py-2.5 font-mono">৳{Number(s.avg_ticket_bdt || 0).toLocaleString()}</td>
                        <td className="py-2.5 font-mono">{s.gmv_share_percent}%</td>
                        <td className="py-2.5 font-mono text-rose-400">{s.cancellation_rate_percent}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {/* 4. Customer LTV / Churn / CAC */}
          {activeDomain === 'customer_metrics' && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {[
                { label: 'Customer LTV', val: `৳${Number(cust.customer_ltv_bdt || 0).toLocaleString()}` },
                { label: 'Customer Acquisition Cost (CAC)', val: `৳${Number(cust.customer_acquisition_cost_bdt || 0).toLocaleString()}` },
                { label: 'LTV : CAC Ratio', val: `${cust.ltv_to_cac_ratio ?? 0}x` },
                { label: '90-Day Churn Rate', val: `${cust.churn_rate_percent ?? 0}%` },
                { label: 'Average Order Value', val: `৳${Number(cust.average_order_value_bdt || 0).toLocaleString()}` },
                { label: 'Repeat Rate', val: `${cust.repeat_rate_percent ?? 0}%` },
                { label: 'Transacting Customers', val: cust.transacting_customers ?? 0 },
                { label: 'Registered Profiles', val: cust.total_registered_users ?? 0 },
              ].map((m) => (
                <Card key={m.label} className="p-4">
                  <p className="text-[11px] text-slate-400">{m.label}</p>
                  <p className="text-lg font-bold text-slate-100 mt-1">{m.val}</p>
                </Card>
              ))}
            </div>
          )}

          {/* 5. Agency Ranking */}
          {activeDomain === 'agency_ranking' && (
            <Card className="p-4 space-y-3">
              <h3 className="text-sm font-bold text-slate-100">B2B Agency Performance Ranking</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400 border-b border-navy-800">
                    <tr>
                      <th className="py-2">Rank</th>
                      <th className="py-2">Agency</th>
                      <th className="py-2">Status</th>
                      <th className="py-2">Bookings</th>
                      <th className="py-2">GMV</th>
                      <th className="py-2">Commission</th>
                      <th className="py-2">Fulfillment</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-navy-800">
                    {agencies.map((ag: any) => (
                      <tr key={ag.agency_id} onClick={() => setDrillItem(ag)} className="hover:bg-navy-950 cursor-pointer text-slate-200">
                        <td className="py-2.5 font-mono font-bold text-emerald-400">#{ag.rank}</td>
                        <td className="py-2.5 font-semibold">{ag.agency_name}</td>
                        <td className="py-2.5 uppercase">{ag.verification_status}</td>
                        <td className="py-2.5 font-mono">{ag.bookings_count}</td>
                        <td className="py-2.5 font-mono">৳{Number(ag.gmv_bdt || 0).toLocaleString()}</td>
                        <td className="py-2.5 font-mono">৳{Number(ag.commission_earned_bdt || 0).toLocaleString()}</td>
                        <td className="py-2.5 font-mono">{ag.fulfillment_rate_percent}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {/* 6. Real Destination Demand */}
          {activeDomain === 'destination_demand' && (
            <Card className="p-4 space-y-3">
              <h3 className="text-sm font-bold text-slate-100">Real Database Destination Demand & Supply</h3>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400 border-b border-navy-800">
                    <tr>
                      <th className="py-2">Destination</th>
                      <th className="py-2">Searches</th>
                      <th className="py-2">Bookings</th>
                      <th className="py-2">Room Supply</th>
                      <th className="py-2">Demand/Supply</th>
                      <th className="py-2">GMV</th>
                      <th className="py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-navy-800">
                    {destinations.map((d: any) => (
                      <tr key={d.destination_name} onClick={() => setDrillItem(d)} className="hover:bg-navy-950 cursor-pointer text-slate-200">
                        <td className="py-2.5 font-semibold">{d.destination_name}</td>
                        <td className="py-2.5 font-mono">{d.search_count}</td>
                        <td className="py-2.5 font-mono">{d.booking_count}</td>
                        <td className="py-2.5 font-mono">{d.room_supply}</td>
                        <td className="py-2.5 font-mono">{d.demand_supply_ratio}x</td>
                        <td className="py-2.5 font-mono">৳{Number(d.gmv_bdt || 0).toLocaleString()}</td>
                        <td className="py-2.5">
                          <Badge
                            variant={
                              d.demand_status === 'high_demand_low_supply'
                                ? 'rose'
                                : d.demand_status === 'balanced'
                                ? 'emerald'
                                : 'blue'
                            }
                            size="sm"
                          >
                            {d.demand_status.replace(/_/g, ' ')}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {/* 7. Marketing & Coupon ROI */}
          {activeDomain === 'marketing_roi' && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <Card className="p-3.5">
                  <p className="text-[11px] text-slate-400">Attributed GMV</p>
                  <p className="text-lg font-bold text-emerald-400">৳{Number(marketing.attributed_gmv_bdt || 0).toLocaleString()}</p>
                </Card>
                <Card className="p-3.5">
                  <p className="text-[11px] text-slate-400">Discount + Ad Spend</p>
                  <p className="text-lg font-bold text-amber-400">
                    ৳{Number((marketing.spent_bdt || 0) + (marketing.discount_given_bdt || 0)).toLocaleString()}
                  </p>
                </Card>
                <Card className="p-3.5">
                  <p className="text-[11px] text-slate-400">Campaign ROI</p>
                  <p className="text-lg font-bold text-slate-100">{marketing.roi_percent ?? 0}%</p>
                </Card>
                <Card className="p-3.5">
                  <p className="text-[11px] text-slate-400">ROAS</p>
                  <p className="text-lg font-bold text-blue-400">{marketing.roas ?? 0}x</p>
                </Card>
              </div>
              <Card className="p-4">
                <h3 className="text-sm font-bold text-slate-100 mb-3">Top Promo Codes</h3>
                <div className="space-y-2 text-xs">
                  {(marketing.top_promo_codes || []).map((pc: any) => (
                    <div key={pc.code} className="flex items-center justify-between p-2.5 rounded bg-navy-950 border border-navy-800">
                      <span className="font-mono font-bold text-emerald-400">{pc.code}</span>
                      <span className="text-slate-300">{pc.redemptions} redemptions</span>
                      <span className="font-mono text-slate-200">GMV ৳{Number(pc.attributed_gmv_bdt || 0).toLocaleString()}</span>
                    </div>
                  ))}
                </div>
              </Card>
            </div>
          )}

          {/* 8. Website / App Telemetry */}
          {activeDomain === 'telemetry' && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {[
                { label: 'API Requests', val: telemetry.api_telemetry?.request_count ?? 0 },
                { label: 'API Error Rate', val: `${telemetry.api_telemetry?.error_rate_percent ?? 0}%` },
                { label: 'P95 Latency', val: `${telemetry.api_telemetry?.p95_latency_ms ?? 0} ms` },
                { label: 'CPU / Memory', val: `${telemetry.server_telemetry?.cpu_percent ?? 0}% / ${telemetry.server_telemetry?.memory_percent ?? 0}%` },
                { label: 'Open Incidents', val: telemetry.open_incidents ?? 0 },
                { label: 'Search Events', val: telemetry.total_search_events ?? 0 },
                { label: 'Behavioral Signals', val: telemetry.behavioral_signals_count ?? 0 },
                { label: 'Redis Status', val: telemetry.redis_telemetry?.status ?? 'unknown' },
              ].map((m) => (
                <Card key={m.label} className="p-4">
                  <p className="text-[11px] text-slate-400">{m.label}</p>
                  <p className="text-lg font-bold text-slate-100 mt-1">{m.val}</p>
                </Card>
              ))}
            </div>
          )}

          {/* 9. Financial Statements */}
          {activeDomain === 'financial_statements' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {[
                { title: 'Profit & Loss Statement', block: fin.profit_and_loss || {} },
                { title: 'Cash Flow Statement', block: fin.cash_flow_statement || {} },
                { title: 'Receivables & Payables', block: fin.receivables_and_payables || {} },
              ].map((st) => (
                <Card key={st.title} className="p-4 space-y-2.5">
                  <h3 className="text-sm font-bold text-slate-100 border-b border-navy-800 pb-2">{st.title}</h3>
                  {Object.entries(st.block).map(([k, v]) => (
                    <div key={k} className="flex items-center justify-between text-xs">
                      <span className="text-slate-400 capitalize">{k.replace(/_/g, ' ')}</span>
                      <span className="font-mono font-semibold text-slate-100">
                        {typeof v === 'boolean' ? (v ? 'YES' : 'NO') : typeof v === 'number' ? v.toLocaleString() : String(v)}
                      </span>
                    </div>
                  ))}
                </Card>
              ))}
            </div>
          )}

          {drillItem && (
            <Card className="p-4 border-emerald-500/30 space-y-2">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-emerald-400">Drill-Down Inspector</h4>
                <button onClick={() => setDrillItem(null)} className="text-xs text-slate-400 hover:text-slate-200">
                  Close
                </button>
              </div>
              <pre className="text-[11px] font-mono text-slate-300 overflow-x-auto bg-navy-950 p-3 rounded-lg">
                {JSON.stringify(drillItem, null, 2)}
              </pre>
            </Card>
          )}
        </>
      )}
    </div>
  );
};
