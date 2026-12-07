import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, DatabaseBackup, RefreshCw, ShieldCheck } from 'lucide-react';
import { adminService, BackupRecord } from '@/services/adminService';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';
import { Skeleton } from '@/components/ui/Skeleton';
import { useAuth } from '@/context/AuthContext';

const formatBytes = (value = 0) => {
  if (!value) return '—';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const unit = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return `${(value / Math.pow(1024, unit)).toFixed(1)} ${units[unit]}`;
};

const statusClass = (status: string) => {
  if (status === 'completed' || status === 'verified') return 'text-emerald-300';
  if (status === 'failed') return 'text-rose-300';
  return 'text-amber-300';
};

export const BackupRecoveryView: React.FC = () => {
  const { hasPermission } = useAuth();
  const [backups, setBackups] = useState<BackupRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const loadBackups = useCallback(async () => {
    try {
      setBackups(await adminService.getBackups());
      setError('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load backup history.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBackups();
    const timer = window.setInterval(() => void loadBackups(), 10000);
    return () => window.clearInterval(timer);
  }, [loadBackups]);

  const triggerBackup = async () => {
    setWorking('trigger');
    setNotice('');
    try {
      const result = await adminService.triggerBackup();
      setNotice(`Backup ${result.id} has been queued.`);
      await loadBackups();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to queue a backup.');
    } finally {
      setWorking('');
    }
  };

  const verifyBackup = async (backup: BackupRecord) => {
    setWorking(backup.id);
    setNotice('');
    try {
      await adminService.verifyBackup(backup.id);
      setNotice(`Integrity verification queued for backup ${backup.id}.`);
      await loadBackups();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to queue backup verification.');
    } finally {
      setWorking('');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Backup &amp; Recovery</h2>
          <p className="mt-1 text-sm text-slate-400">Compressed, AES-256-GCM encrypted PostgreSQL dumps in Cloudflare R2.</p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" onClick={() => void loadBackups()} isLoading={loading}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
          {hasPermission('rbac.manage') && (
            <Button size="sm" onClick={triggerBackup} isLoading={working === 'trigger'}>
              <DatabaseBackup className="h-4 w-4" /> Create backup
            </Button>
          )}
        </div>
      </div>

      <Card className="flex items-start gap-3 border-emerald-500/20">
        <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400" />
        <div className="text-sm">
          <p className="font-semibold text-slate-100">Automated recovery protection</p>
          <p className="mt-1 text-slate-400">Celery schedules a daily backup; objects older than the configured retention period are removed. Verification checks the SHA-256 digest and authenticated decryption.</p>
        </div>
      </Card>

      {error && <Card className="border-rose-500/30 text-sm text-rose-300">{error}</Card>}
      {notice && <Card className="border-emerald-500/30 text-sm text-emerald-300">{notice}</Card>}

      <Card className="overflow-hidden p-0">
        <div className="grid grid-cols-[minmax(160px,1.3fr)_100px_100px_minmax(130px,1fr)_140px] gap-3 border-b border-navy-800 px-5 py-3 text-[10px] font-bold uppercase tracking-wider text-slate-400">
          <span>Backup ID / Created</span><span>Status</span><span>Size</span><span>Integrity check</span><span className="text-right">Actions</span>
        </div>
        {loading && backups.length === 0 ? (
          <div className="space-y-3 p-5"><Skeleton className="h-10" /><Skeleton className="h-10" /></div>
        ) : backups.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-400">No backups found in R2.</div>
        ) : (
          backups.map((backup) => (
            <div key={backup.id} className="grid grid-cols-[minmax(160px,1.3fr)_100px_100px_minmax(130px,1fr)_140px] items-center gap-3 border-b border-navy-800/70 px-5 py-4 text-xs last:border-0">
              <div className="min-w-0">
                <p className="truncate font-mono text-slate-200">{backup.id}</p>
                <p className="mt-1 text-slate-500">{new Date(backup.created_at).toLocaleString()}</p>
                {backup.sha256 && <p className="mt-1 truncate font-mono text-[10px] text-slate-500">SHA-256 {backup.sha256.slice(0, 20)}…</p>}
              </div>
              <span className={statusClass(backup.status)}>{backup.status.replace('_', ' ')}</span>
              <span className="text-slate-300">{formatBytes(backup.size_bytes)}</span>
              <span className={statusClass(backup.verification?.status || 'pending')}>
                {backup.verification?.status || 'not verified'}
                {backup.verification?.verified_at && <span className="mt-1 block text-[10px] text-slate-500">{new Date(backup.verification.verified_at).toLocaleString()}</span>}
              </span>
              <div className="flex justify-end">
                {hasPermission('rbac.manage') && backup.status === 'completed' && backup.verification?.status !== 'queued' && backup.verification?.status !== 'in_progress' ? (
                  <Button size="sm" variant="outline" onClick={() => verifyBackup(backup)} isLoading={working === backup.id}>
                    <CheckCircle2 className="h-3.5 w-3.5" /> Verify
                  </Button>
                ) : <span className="text-slate-500">—</span>}
              </div>
            </div>
          ))
        )}
      </Card>
    </div>
  );
};
