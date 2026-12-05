import React from 'react';
import {
  TrendingUp,
  DollarSign,
  CalendarCheck,
  Users,
  ArrowUpRight,
  Plane,
  Building,
  Compass,
  Palmtree,
  PlusCircle,
  FileSpreadsheet,
  AlertCircle,
  RefreshCw,
} from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import { useAgency } from '../../context/AgencyContext';
import { agencyService } from '../../services/agencyApi';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Skeleton } from '../ui/Skeleton';

export const DashboardView: React.FC = () => {
  const { currentTenant, showToast } = useAgency();

  const {
    data: metrics,
    isLoading: metricsLoading,
    error: metricsError,
    refetch: refetchMetrics,
  } = useQuery({
    queryKey: ['agency', 'dashboard', currentTenant.id],
    queryFn: () => agencyService.getDashboardMetrics(),
    enabled: Boolean(currentTenant.id),
  });

  const {
    data: bookingsData,
    isLoading: bookingsLoading,
    refetch: refetchBookings,
  } = useQuery({
    queryKey: ['agency', 'bookings', 'recent', currentTenant.id],
    queryFn: () => agencyService.listBookings({ page: 1, page_size: 6 }),
    enabled: Boolean(currentTenant.id),
  });

  const recentBookings = bookingsData?.items ?? [];

  const handleExportLedger = () => {
    const rows = [
      ['Reference', 'PNR', 'Customer', 'Service', 'Travel Date', 'Total BDT', 'Commission BDT', 'Status'],
      ...recentBookings.map((b) => [
        b.bookingReference,
        b.pnr,
        b.customerName,
        b.serviceType,
        b.travelDate,
        String(b.totalPriceBDT),
        String(b.commissionBDT),
        b.status,
      ]),
    ];
    const csv = rows.map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `agency-ledger-${currentTenant.slug || 'export'}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    showToast({
      type: 'success',
      title: 'Ledger Exported',
      message: `Exported ${recentBookings.length} agency booking records to CSV.`,
    });
  };

  if (metricsLoading || bookingsLoading) {
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-xl" />
          ))}
        </div>
        <Skeleton className="h-72 rounded-xl" />
        <Skeleton className="h-56 rounded-xl" />
      </div>
    );
  }

  if (metricsError || !metrics) {
    return (
      <div className="max-w-7xl mx-auto p-6 rounded-xl border border-rose-500/30 bg-rose-950/20 text-rose-200 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <AlertCircle className="w-5 h-5 text-rose-400" />
          <div>
            <p className="text-sm font-bold">Unable to load live agency dashboard</p>
            <p className="text-xs text-rose-300">
              {metricsError instanceof Error ? metricsError.message : 'Backend connection error.'}
            </p>
          </div>
        </div>
        <Button
          variant="outline"
          size="sm"
          leftIcon={<RefreshCw className="w-4 h-4" />}
          onClick={() => {
            void refetchMetrics();
            void refetchBookings();
          }}
        >
          Retry
        </Button>
      </div>
    );
  }

  const maxMonthlyVol = Math.max(
    1,
    ...metrics.monthlyRevenueTrend.map((item) => item.volumeBDT)
  );

  const kpis = [
    {
      title: 'Total Bookings',
      value: metrics.totalBookings.toLocaleString(),
      change: `${metrics.totalBookingsGrowthPercent >= 0 ? '+' : ''}${metrics.totalBookingsGrowthPercent}%`,
      subtitle: 'recorded orders',
      icon: CalendarCheck,
      iconColor: 'text-blue-400',
      bgColor: 'bg-blue-500/10',
      borderColor: 'border-blue-500/20',
    },
    {
      title: 'Gross Volume (GMV)',
      value: `৳${metrics.grossVolumeBDT.toLocaleString()}`,
      change: `${metrics.grossVolumeGrowthPercent >= 0 ? '+' : ''}${metrics.grossVolumeGrowthPercent}%`,
      subtitle: 'Confirmed ticket & stay sales',
      icon: TrendingUp,
      iconColor: 'text-emerald-400',
      bgColor: 'bg-emerald-500/10',
      borderColor: 'border-emerald-500/20',
    },
    {
      title: 'Earned Commissions',
      value: `৳${metrics.commissionsEarnedBDT.toLocaleString()}`,
      change: `${metrics.commissionsGrowthPercent >= 0 ? '+' : ''}${metrics.commissionsGrowthPercent}%`,
      subtitle: 'Net agency earnings',
      icon: DollarSign,
      iconColor: 'text-amber-400',
      bgColor: 'bg-amber-500/10',
      borderColor: 'border-amber-500/20',
    },
    {
      title: 'Active Agents',
      value: metrics.activeAgentsCount.toString(),
      change: `${metrics.pendingBookingsCount} pending`,
      subtitle: 'Authorized desk personnel',
      icon: Users,
      iconColor: 'text-purple-400',
      bgColor: 'bg-purple-500/10',
      borderColor: 'border-purple-500/20',
    },
  ];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">Agency Operations Hub</h1>
          <p className="text-sm text-slate-400 mt-1">
            Live multi-service booking and ledger center for {currentTenant.name}
          </p>
        </div>
        <div className="flex items-center gap-2.5 flex-wrap">
          <Button
            variant="outline"
            size="sm"
            leftIcon={<FileSpreadsheet className="w-4 h-4 text-emerald-400" />}
            onClick={handleExportLedger}
          >
            Export Ledger
          </Button>
          <Link to="/bookings">
            <Button variant="primary" size="sm" leftIcon={<PlusCircle className="w-4 h-4" />}>
              Issue New Booking
            </Button>
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map((kpi, idx) => {
          const Icon = kpi.icon;
          return (
            <div
              key={idx}
              className={`p-5 rounded-xl bg-slate-900/70 border ${kpi.borderColor} backdrop-blur-md shadow-lg shadow-black/20 flex flex-col justify-between`}
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                  {kpi.title}
                </span>
                <div className={`p-2 rounded-lg ${kpi.bgColor}`}>
                  <Icon className={`w-4 h-4 ${kpi.iconColor}`} />
                </div>
              </div>
              <div className="mt-3">
                <div className="text-2xl font-bold text-white tracking-tight">{kpi.value}</div>
                <div className="flex items-center gap-1.5 mt-1.5 text-xs">
                  <span className="text-emerald-400 font-semibold flex items-center">
                    <ArrowUpRight className="w-3.5 h-3.5 mr-0.5" />
                    {kpi.change}
                  </span>
                  <span className="text-slate-400">{kpi.subtitle}</span>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card
          className="lg:col-span-2"
          title="Monthly Revenue & Commission Trend"
          subtitle="Gross sales volume (BDT) and corresponding agency commission yields"
        >
          {metrics.monthlyRevenueTrend.length === 0 ? (
            <div className="py-10 text-center text-xs text-slate-400">
              No monthly booking volume recorded yet. Issue your first booking to populate live trends.
            </div>
          ) : (
            <div className="pt-2 pb-4 space-y-4">
              {metrics.monthlyRevenueTrend.map((item, i) => {
                const widthPercent = Math.min(100, Math.max(4, (item.volumeBDT / maxMonthlyVol) * 100));
                return (
                  <div key={i} className="space-y-1.5">
                    <div className="flex justify-between text-xs">
                      <span className="font-medium text-slate-300">{item.month}</span>
                      <div className="space-x-3 text-right">
                        <span className="text-slate-400">
                          GMV: <strong className="text-white">৳{item.volumeBDT.toLocaleString()}</strong>
                        </span>
                        <span className="text-emerald-400 font-semibold">
                          Comm: ৳{item.commissionBDT.toLocaleString()}
                        </span>
                      </div>
                    </div>
                    <div className="w-full h-3 bg-slate-950/80 rounded-full overflow-hidden flex">
                      <div
                        className="bg-gradient-to-r from-emerald-600 to-teal-400 h-full rounded-full transition-all duration-500"
                        style={{ width: `${widthPercent}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Card>

        <Card title="Product Sales Mix" subtitle="Portfolio distribution across agency bookings">
          {metrics.serviceDistribution.length === 0 ? (
            <div className="py-10 text-center text-xs text-slate-400">
              No product distribution data yet.
            </div>
          ) : (
            <div className="space-y-4 pt-2">
              {metrics.serviceDistribution.map((item, idx) => {
                const iconMap: Record<string, React.ReactNode> = {
                  Flight: <Plane className="w-4 h-4 text-blue-400" />,
                  Hotel: <Building className="w-4 h-4 text-purple-400" />,
                  Tour: <Compass className="w-4 h-4 text-amber-400" />,
                  Holiday: <Palmtree className="w-4 h-4 text-emerald-400" />,
                };
                return (
                  <div
                    key={idx}
                    className="p-3 rounded-lg bg-slate-950/50 border border-slate-800/80 flex items-center justify-between"
                  >
                    <div className="flex items-center gap-3">
                      <div className="p-2 rounded-lg bg-slate-900 border border-slate-800">
                        {iconMap[item.service] || <Plane className="w-4 h-4 text-slate-400" />}
                      </div>
                      <div>
                        <h4 className="text-xs font-semibold text-white">{item.service}</h4>
                        <p className="text-[11px] text-slate-400">{item.bookingsCount} orders issued</p>
                      </div>
                    </div>
                    <div className="text-right">
                      <span className="text-sm font-bold text-white">{item.percentage}%</span>
                      <p className="text-[10px] text-emerald-400 font-mono">share</p>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      </div>

      <Card
        title="Recent Travel Orders"
        subtitle="Latest reservations across flights, hotels, tours, and packages"
        headerAction={
          <Link to="/bookings">
            <Button variant="ghost" size="sm" rightIcon={<ArrowUpRight className="w-4 h-4" />}>
              View All Bookings ({metrics.totalBookings})
            </Button>
          </Link>
        }
      >
        {recentBookings.length === 0 ? (
          <div className="py-8 text-center text-xs text-slate-400">
            No bookings recorded for {currentTenant.name} yet.
          </div>
        ) : (
          <div className="overflow-x-auto -mx-5 -my-2">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950/60 text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-3 px-5 font-semibold">Reference / PNR</th>
                  <th className="py-3 px-4 font-semibold">Customer</th>
                  <th className="py-3 px-4 font-semibold">Service</th>
                  <th className="py-3 px-4 font-semibold">Travel Date</th>
                  <th className="py-3 px-4 font-semibold text-right">Amount (BDT)</th>
                  <th className="py-3 px-4 font-semibold text-right">Commission</th>
                  <th className="py-3 px-5 font-semibold text-center">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {recentBookings.map((b) => (
                  <tr key={b.id} className="hover:bg-slate-800/30 transition-colors">
                    <td className="py-3 px-5">
                      <span className="font-mono font-semibold text-white block">{b.bookingReference}</span>
                      <span className="text-[10px] text-emerald-400 font-mono">PNR: {b.pnr}</span>
                    </td>
                    <td className="py-3 px-4">
                      <span className="font-medium text-slate-200 block">{b.customerName}</span>
                      <span className="text-[10px] text-slate-400">{b.customerPhone}</span>
                    </td>
                    <td className="py-3 px-4 text-slate-300 max-w-[220px] truncate" title={b.title}>
                      <span className="capitalize font-medium text-slate-200 mr-1.5">[{b.serviceType}]</span>
                      {b.title}
                    </td>
                    <td className="py-3 px-4 text-slate-300 font-mono">{b.travelDate}</td>
                    <td className="py-3 px-4 text-right font-semibold text-white">
                      ৳{b.totalPriceBDT.toLocaleString()}
                    </td>
                    <td className="py-3 px-4 text-right font-semibold text-emerald-400">
                      ৳{b.commissionBDT.toLocaleString()}
                    </td>
                    <td className="py-3 px-5 text-center">
                      <Badge
                        variant={
                          b.status === 'confirmed'
                            ? 'emerald'
                            : b.status === 'pending'
                            ? 'amber'
                            : b.status === 'cancelled'
                            ? 'rose'
                            : 'blue'
                        }
                        size="sm"
                      >
                        {b.status}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
