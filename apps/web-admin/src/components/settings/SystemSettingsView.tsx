import React, { useCallback, useEffect, useState } from 'react';
import { Activity, Database, HardDrive, MemoryStick, RefreshCw, Server, Trash2 } from 'lucide-react';
import { adminService, RuntimeOverview } from '@/services/adminService';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Skeleton } from '@/components/ui/Skeleton';
import { StatCard } from '@/components/ui/StatCard';
import { useAuth } from '@/context/AuthContext';

const percentage = (value: number) => `${Number(value || 0).toFixed(1)}%`;
const bytes = (value: number) => {
  if (!value) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const unit = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return `${(value / Math.pow(1024, unit)).toFixed(1)} ${units[unit]}`;
};

export const SystemSettingsView: React.FC = () => {
  const { hasPermission } = useAuth();
  const [overview, setOverview] = useState<RuntimeOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const loadOverview = useCallback(async (background = false) => {
    if (background) setRefreshing(true);
    else setLoading(true);
    try {
      setOverview(await adminService.getRuntimeOverview());
      setError('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load runtime telemetry.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadOverview();
    const timer = window.setInterval(() => void loadOverview(true), 30000);
    return () => window.clearInterval(timer);
  }, [loadOverview]);

  const clearCache = async () => {
    setClearing(true);
    setNotice('');
    try {
      const result = await adminService.clearApplicationCache();
      setNotice(
        `Cleared ${result.local_entries_cleared} local and ${result.redis_entries_cleared} Redis cache entries.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cache cleanup failed.');
    } finally {
      setClearing(false);
    }
  };

  if (loading && !overview) {
    return <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">{Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-28 rounded-xl" />)}</div>;
  }

  const metrics = overview?.runtime_metrics;
  const server = metrics?.server;
  const api = metrics?.api;
  const redis = metrics?.redis;
  const celery = metrics?.celery;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">System Settings</h2>
          <p className="mt-1 text-sm text-slate-400">Live service capacity, queue health, and API performance.</p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" onClick={() => void loadOverview(true)} isLoading={refreshing}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
          {hasPermission('rbac.manage') && (
            <Button variant="danger" size="sm" onClick={clearCache} isLoading={clearing}>
              <Trash2 className="h-4 w-4" /> Clear application cache
            </Button>
          )}
        </div>
      </div>

      {error && <Card className="border-rose-500/30 text-sm text-rose-300">{error}</Card>}
      {notice && <Card className="border-emerald-500/30 text-sm text-emerald-300">{notice}</Card>}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="CPU Usage" value={percentage(server?.cpu_percent || 0)} icon={<Activity className="h-4 w-4" />} />
        <StatCard
          title="Memory"
          value={percentage(server?.memory_percent || 0)}
          subtitle={`${bytes(server?.memory_used_bytes || 0)} / ${bytes(server?.memory_total_bytes || 0)}`}
          icon={<MemoryStick className="h-4 w-4" />}
        />
        <StatCard
          title="Disk Usage"
          value={percentage(server?.disk_percent || 0)}
          subtitle={`${bytes(server?.disk_used_bytes || 0)} / ${bytes(server?.disk_total_bytes || 0)}`}
          icon={<HardDrive className="h-4 w-4" />}
        />
        <StatCard
          title="API Error Rate"
          value={percentage(api?.error_rate_percent || 0)}
          subtitle={`${api?.error_count || 0} server errors / ${api?.request_count || 0} requests`}
          icon={<Server className="h-4 w-4" />}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="space-y-4">
          <div className="flex items-center gap-2 text-sm font-bold text-slate-100">
            <Activity className="h-4 w-4 text-emerald-400" /> API Performance
          </div>
          <div className="grid grid-cols-2 gap-3 text-sm">
            <div className="rounded-lg bg-navy-950 p-3"><span className="text-slate-400">Average latency</span><p className="mt-1 font-mono text-slate-100">{api?.average_latency_ms || 0} ms</p></div>
            <div className="rounded-lg bg-navy-950 p-3"><span className="text-slate-400">P95 latency</span><p className="mt-1 font-mono text-slate-100">{api?.p95_latency_ms || 0} ms</p></div>
          </div>
        </Card>
        <Card className="space-y-4">
          <div className="flex items-center gap-2 text-sm font-bold text-slate-100">
            <Database className="h-4 w-4 text-blue-400" /> Distributed Services
          </div>
          <div className="space-y-3 text-sm">
            <div className="flex justify-between"><span className="text-slate-400">Redis</span><span className={redis?.status === 'healthy' || redis?.status === 'disabled' ? 'text-emerald-300' : 'text-amber-300'}>{redis?.status || 'unknown'}{redis?.latency_ms ? ` · ${redis.latency_ms} ms` : ''}</span></div>
            <div className="flex justify-between"><span className="text-slate-400">Celery broker</span><span className={celery?.status === 'healthy' ? 'text-emerald-300' : 'text-amber-300'}>{celery?.status || 'unknown'}</span></div>
            <div className="flex justify-between"><span className="text-slate-400">Queued tasks</span><span className="font-mono text-slate-100">{celery?.total_queue_depth || 0}</span></div>
            <div className="flex justify-between"><span className="text-slate-400">Notification DLQ</span><span className="font-mono text-slate-100">{celery?.dead_letter_count || 0}</span></div>
          </div>
        </Card>
      </div>
    </div>
  );
};
